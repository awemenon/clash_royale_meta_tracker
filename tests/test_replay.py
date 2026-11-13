"""T17 — rejeu et reconstruction depuis l'archive (M10, M16, §9.2 reproductibilité).

Aucun réseau : les passages d'origine sont des collectes hors ligne (transport simulé de
`tracker.fake_api`, mêmes outils que `tests/test_collect.py`) ; le rejeu n'utilise que
l'archive `run-<id>-<horodatage>.jsonl.gz`. Fixtures : `tests/fixtures/` (1er passage) et
`tests/fixtures/t15_run2/` (2e passage : un combat nouveau, un trou probable).

Sur une base vide, les `run_id` attribués au rejeu sont ceux d'origine (1, 2, …) : les colonnes
qui les référencent (`first_run_id`, `first_seen_run_id`, `last_fetch_run_id`) sont donc
comparées telles quelles.
"""

import asyncio
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FIXTURES, TAG_A, TAG_B, load_fixture
from test_collect import ENV, RANKED, RUN2, T0, FakeClock, SizedStorage, make_client, run
from tracker import collect, config, fetch
from tracker.archive import ArchiveWriter
from tracker.models import RunMetrics, RunStatus
from tracker.storage.files import FileStorage

REPLAY_AT = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)  # bien après les passages d'origine

# Compteurs M19 et M20 (et ceux qui en dépendent) que le rejeu doit reproduire à l'identique.
M19_M20 = (
    "retained_seen", "battles_new", "battles_dup_intra_run", "battles_dup_prev_runs", "cross_seen",
    "players_new", "players_log_full", "players_gap_probable", "missed_battles_est",
)
# Autres compteurs de `collection_runs` reconstruits depuis l'archive.
REBUILT = (
    "season_id", "ranking_size", "players_targeted", "players_ok", "players_404", "players_error",
    "players_entered", "players_left", "entries_seen", "rejected_other_mode", "rejected_not_1v1",
    "rejected_malformed", "merge_conflicts", "quasi_duplicates",
)
HTTP = ("requests_total", "http_attempts", "http_429", "http_5xx", "http_timeout", "retries_total")


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


def all_runs(storage: FileStorage) -> list[RunMetrics]:
    far = timedelta(days=3650)
    return storage.list_runs(T0 - far, REPLAY_AT + far)


def archive_path(out: Path, outcome) -> Path:
    return out / outcome.metrics.archive_ref.split("/", 1)[1]


def replay(storage, *paths, at=REPLAY_AT, cache=None):
    """Rejoue les archives (ordre chronologique) ; une horloge par archive, `at` + 1 min chacune."""
    outcomes = []
    cache = {} if cache is None else cache
    for i, archived in enumerate(collect.find_archives(paths)):
        clock = FakeClock(at + timedelta(minutes=i))
        outcomes.append(asyncio.run(collect.run_replay(storage, archived, cache, now=clock.utc, env={})))
    return outcomes


def counters(m: RunMetrics, names=M19_M20 + REBUILT) -> dict:
    return {name: getattr(m, name) for name in names}


def players_of(storage: FileStorage, tags=None) -> dict:
    return storage.get_players(RANKED if tags is None else tags)


@pytest.fixture
def two_runs(tmp_path):
    """Base d'origine : passage 1 (fixtures), passage 2 (t15_run2) 6 h plus tard."""
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    first, _ = run(storage, out)
    second, _ = run(storage, out, RUN2, at=T0 + timedelta(hours=6))
    return storage, out, first, second


# ---------------------------------------------------------------------------
# Critères de fin de la fiche T17
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_client(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(collect, "_make_client", lambda token, transport: make_client(transport, clock, token))
    return clock


def test_cli_offline_collect_then_replay_on_empty_base(tmp_path, monkeypatch, fake_client, capsys):
    """Collecte hors réseau → archive ; rejeu CLI sur une base vide → mêmes `battle_id`, mêmes
    colonnes, même classement, mêmes joueurs ; aucun appel API, aucune nouvelle archive."""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CR_API_TOKEN", raising=False)
    out, orig_db, new_db = tmp_path / "out", tmp_path / "orig", tmp_path / "rebuilt"
    assert collect.main(["--storage", "files", "--data-dir", str(orig_db), "--offline", str(FIXTURES),
                         "--archive-dir", str(out), "--trigger", "schedule"]) == 0
    ref = (out / collect.ARCHIVE_REF_FILE).read_text(encoding="utf-8").strip()
    archive = out / ref.split("/", 1)[1]
    before = sorted(p.name for p in out.iterdir())
    capsys.readouterr()

    monkeypatch.setattr(collect, "_make_client", lambda *a: pytest.fail("aucun client au rejeu"))
    monkeypatch.setattr(collect, "run_fetch", lambda *a, **k: pytest.fail("aucune lecture API au rejeu"))
    code = collect.main(["--replay", str(archive), "--storage", "files", "--data-dir", str(new_db)])
    assert code == 0  # passage d'origine `degraded` (petit classement) → rejeu `degraded`, code 0
    assert sorted(p.name for p in out.iterdir()) == before  # ni archive ni archive_ref.txt réécrits
    stdout = capsys.readouterr().out
    assert "tracker.collect --replay: " + archive.name in stdout and "status=degraded" in stdout

    orig, rebuilt = FileStorage(orig_db), FileStorage(new_db)
    assert [b.battle_id for b in rebuilt.all_battles()] == [b.battle_id for b in orig.all_battles()]
    assert rebuilt.all_battles() == orig.all_battles()  # toutes les colonnes
    assert rebuilt.ranking(1) == orig.ranking(1)
    assert players_of(rebuilt) == players_of(orig)
    (o,), (r,) = all_runs(orig), all_runs(rebuilt)
    assert counters(r) == counters(o)
    assert r.status == o.status == RunStatus.DEGRADED


def test_replay_row_is_identifiable(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out)
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    (m,) = all_runs(rebuilt)
    assert m.trigger == "manual" and m.scheduled_at is None and m.cron_delay_s is None
    assert m.started_at == REPLAY_AT
    replay_of = m.notes["replay_of"]
    assert replay_of["run_id"] == original.metrics.run_id == 1
    assert replay_of["started_at"] == "2026-11-13T12:17:30Z"
    assert replay_of["trigger"] == "schedule"
    assert replay_of["archive"] == "run-1-20261113T121730Z.jsonl.gz"
    assert replay_of["config_hash"] == config.config_hash() and replay_of["config_hash_matches"] is True
    # aucune requête : compteurs HTTP à 0, pas d'archive propre au rejeu
    assert all(getattr(m, name) == 0 for name in HTTP)
    assert m.archive_ref is None and m.archive_bytes is None
    assert outcome.metrics.run_id == m.run_id


def test_replay_on_filled_base_inserts_nothing(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    original, _ = run(storage, out)
    battles, players = storage.all_battles(), players_of(storage)
    (outcome,) = replay(storage, archive_path(out, original))
    m = outcome.metrics
    assert m.battles_new == 0
    assert m.battles_dup_prev_runs == original.metrics.battles_new == 25
    assert m.battles_dup_intra_run == original.metrics.battles_dup_intra_run
    assert m.merge_conflicts == 0 and m.quasi_duplicates == 0
    assert m.players_new == 0 and m.players_gap_probable == 0
    assert storage.all_battles() == battles  # rien d'écrasé
    after = players_of(storage)
    assert {t: p.last_battle_time_seen for t, p in after.items()} == {
        t: p.last_battle_time_seen for t, p in players.items()
    }


def test_two_archives_replayed_in_order_same_m19_m20(two_runs, tmp_path):
    """Deux passages archivés rejoués dans l'ordre → mêmes compteurs M19 et M20 (et mêmes
    tables) que les passages d'origine, quel que soit l'ordre des arguments."""
    orig, out, first, second = two_runs
    rebuilt = FileStorage(tmp_path / "rebuilt")
    outcomes = replay(rebuilt, archive_path(out, second), archive_path(out, first))  # ordre inversé
    assert [o.metrics.notes["replay_of"]["run_id"] for o in outcomes] == [1, 2]
    for original, replayed in zip((first, second), outcomes, strict=True):
        assert counters(replayed.metrics) == counters(original.metrics)
        assert replayed.status == original.status
        assert replayed.metrics.notes.get("players_gap_tags") == original.metrics.notes.get("players_gap_tags")
        assert (replayed.metrics.notes["rejected_other_mode_types"]
                == original.metrics.notes["rejected_other_mode_types"])
        assert replayed.metrics.notes["retained_per_player"] == original.metrics.notes["retained_per_player"]
        assert "battles_unresolved" not in replayed.metrics.notes
    assert outcomes[1].metrics.battles_new == 27 and outcomes[1].metrics.battles_dup_prev_runs == 4
    assert outcomes[1].metrics.missed_battles_est == pytest.approx(second.metrics.missed_battles_est)
    assert rebuilt.all_battles() == orig.all_battles()
    assert rebuilt.ranking(1) == orig.ranking(1) and rebuilt.ranking(2) == orig.ranking(2)
    assert players_of(rebuilt) == players_of(orig)


def test_replay_directory_on_empty_base(two_runs, tmp_path):
    orig, out, first, second = two_runs
    rebuilt = tmp_path / "rebuilt"
    code = collect.main(["--replay", str(out), "--storage", "files", "--data-dir", str(rebuilt)])
    assert code == 0
    db = FileStorage(rebuilt)
    assert db.all_battles() == orig.all_battles()
    replayed = all_runs(db)
    assert [r.notes["replay_of"]["run_id"] for r in replayed] == [1, 2]
    assert [counters(r) for r in replayed] == [counters(first.metrics), counters(second.metrics)]


def test_second_archive_alone_on_base_with_first_run(two_runs, tmp_path):
    """Les combats déjà en base (vus au 1er passage, absents de la 2e archive) sont repris de la
    base : seen_by_* et rangs fusionnés comme au passage d'origine."""
    orig, out, first, second = two_runs
    storage = FileStorage(tmp_path / "partial")
    run(storage, tmp_path / "out_bis")  # 1er passage seulement
    (outcome,) = replay(storage, archive_path(out, second))
    assert counters(outcome.metrics) == counters(second.metrics)
    assert "battles_unresolved" not in outcome.metrics.notes
    assert storage.all_battles() == orig.all_battles()


def test_second_archive_alone_on_empty_base_counts_unresolved(two_runs, tmp_path):
    """Sans la 1re archive ni la base, les 4 combats déjà vus ne peuvent pas être réécrits :
    comptés dans M19 (`retained_seen`) et signalés, pas inventés."""
    orig, out, first, second = two_runs
    storage = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(storage, archive_path(out, second))
    m = outcome.metrics
    assert m.notes["battles_unresolved"] == 4
    assert m.retained_seen == second.metrics.retained_seen
    assert m.battles_new == 27 and m.battles_dup_prev_runs == 0
    assert {b.battle_id for b in storage.all_battles()} == {
        b.battle_id for b in orig.all_battles() if b.first_run_id == second.metrics.run_id
    }


# ---------------------------------------------------------------------------
# Passages d'origine en échec, garde M25, limites connues
# ---------------------------------------------------------------------------


def test_forbidden_run_replays_as_failed_with_same_counters(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, script={TAG_B: [403]})
    assert original.status == RunStatus.FAILED
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    assert outcome.status == RunStatus.FAILED and outcome.exit_code == 1
    assert outcome.metrics.notes["fatal"] == fetch.FATAL_FORBIDDEN
    assert counters(outcome.metrics) == counters(original.metrics)
    assert rebuilt.all_battles() == storage.all_battles()


def test_unreadable_ranking_replays_without_ranking(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, script={"ranking": [503] * config.RETRY_MAX_ATTEMPTS})
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    assert outcome.status == RunStatus.FAILED
    assert outcome.metrics.notes["fatal"] == fetch.FATAL_RANKING_UNREADABLE
    assert rebuilt.ranking(outcome.metrics.run_id) == [] and rebuilt.all_battles() == []
    assert counters(outcome.metrics) == counters(original.metrics)


def test_replay_respects_db_size_guard(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out)
    full = SizedStorage(tmp_path / "full", int(config.DB_SIZE_FAIL_RATIO * config.DB_QUOTA_BYTES))
    (outcome,) = replay(full, archive_path(out, original))
    assert outcome.status == RunStatus.FAILED and outcome.metrics.notes["db_size_guard"] is True
    assert full.all_battles() == [] and full.ranking(outcome.metrics.run_id) == []


def test_intra_run_merge_conflict_not_replayable(tmp_path):
    """Limite connue : seule la 1re version d'un combat est archivée (M16), le conflit de
    fusion du passage d'origine n'est donc pas recompté ; les lignes restent identiques."""
    world = tmp_path / "world"
    world.mkdir()
    for path in FIXTURES.glob("*.json"):
        (world / path.name).write_bytes(path.read_bytes())
    log_b = load_fixture("battlelog_9CYV2L0G.json")
    log_b[0]["team"][0]["crowns"] = log_b[0]["team"][0]["crowns"] + 1
    (world / "battlelog_9CYV2L0G.json").write_text(json.dumps(log_b), encoding="utf-8")
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, world)
    assert original.metrics.merge_conflicts == 1
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    assert outcome.metrics.merge_conflicts == 0
    assert rebuilt.all_battles() == storage.all_battles()


# ---------------------------------------------------------------------------
# Lecture des archives et erreurs de la CLI
# ---------------------------------------------------------------------------


def test_find_archives_sorts_chronologically_and_ignores_other_files(two_runs, tmp_path):
    orig, out, first, second = two_runs
    (out / "notes.txt").write_text("x", encoding="utf-8")
    runs = collect.find_archives([out])
    assert [r.run_id for r in runs] == [1, 2]
    assert runs[0].started_at == T0 and len(runs[0].battles) == 25
    assert list(runs[0].manifests) == RANKED
    assert [r.run_id for r in collect.find_archives([archive_path(out, second), out])] == [1, 2]


def test_manifest_times_reproduce_m20_inputs(tmp_path):
    times = collect._manifest_times({"times_n": 3, "t_old": "2026-11-10T18:00:00Z",
                                     "t_new": "2026-11-10T19:00:00Z"})
    assert len(times) == 3 and min(times) < max(times)
    assert collect._manifest_times({"times_n": 0, "t_old": None, "t_new": None}) == []


@pytest.mark.parametrize("case", ["missing", "empty_dir", "no_meta", "j0"])
def test_cli_unreadable_archive_writes_nothing(tmp_path, capsys, case):
    target = tmp_path / "in"
    if case == "empty_dir":
        target.mkdir()
    elif case == "no_meta":
        target = tmp_path / "run-1-x.jsonl.gz"
        with ArchiveWriter(target) as writer:
            writer.write("ranking_page", page=1, body={})
    elif case == "j0":
        target = tmp_path / "run-1-x.jsonl.gz"
        with ArchiveWriter(target) as writer:
            writer.write("meta", run_id=1, started_at=T0)
            writer.write("battlelog", tag=TAG_A, status=200, body=[])
    db = tmp_path / "db"
    code = collect.main(["--replay", str(target), "--storage", "files", "--data-dir", str(db)])
    assert code == 1
    assert "::error::" in capsys.readouterr().out
    assert all_runs(FileStorage(db)) == []


def test_replay_archive_battle_id_mismatch_is_internal_error(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out)
    records = [json.loads(line) for line in gzip.open(archive_path(out, original), "rt", encoding="utf-8")]
    battle = next(r for r in records if r["kind"] == "battle")
    battle["body"]["battleTime"] = "20200101T000000.000Z"  # JSON altéré
    bad = tmp_path / "bad" / "run-1-20261113T121730Z.jsonl.gz"
    with ArchiveWriter(bad) as writer:
        for record in records:
            writer.write(record.pop("kind"), **record)
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, bad)
    assert outcome.status == RunStatus.FAILED
    assert outcome.metrics.notes["fatal"] == collect.FATAL_INTERNAL
    assert "battle_id" in outcome.metrics.notes["fatal_detail"]
    assert rebuilt.all_battles() == []


def test_replay_source_does_not_touch_api(tmp_path, monkeypatch):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, transport = run(storage, out)
    calls = len(transport.calls)
    monkeypatch.setattr(collect, "run_fetch", lambda *a, **k: pytest.fail("aucune lecture API"))
    replay(FileStorage(tmp_path / "rebuilt"), archive_path(out, original))
    assert len(transport.calls) == calls
    assert TAG_B in collect.load_archive(archive_path(out, original)).manifests
