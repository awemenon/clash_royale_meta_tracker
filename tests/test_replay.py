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
    return storage.list_runs(T0 - far, REPLAY_AT + far, include_replays=True)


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
    # Horloge figée (passage d'origine à T0) : sinon la coupure M27 de la saison réelle écarte les
    # combats des fixtures (novembre 2026).
    monkeypatch.setattr(collect, "_utcnow", lambda: T0)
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
    monkeypatch.setattr(collect, "_utcnow", lambda: REPLAY_AT)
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
    # compteurs HTTP relus dans `meta` (D35 (2)), pas d'archive propre au rejeu
    assert counters(m, HTTP) == counters(original.metrics, HTTP)
    assert m.requests_total > 0
    assert m.notes["requests_failed"] == original.metrics.notes["requests_failed"]
    assert collect.REPLAY_META_MISSING not in m.notes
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


def test_replay_directory_on_empty_base(two_runs, tmp_path, monkeypatch):
    orig, out, first, second = two_runs
    # Horloge qui avance depuis REPLAY_AT (coupure M27 de l'époque des fixtures) : comme l'heure
    # réelle, chaque archive rejouée part après la précédente.
    ticks = iter(range(10**6))
    monkeypatch.setattr(collect, "_utcnow", lambda: REPLAY_AT + timedelta(seconds=next(ticks)))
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


def _conflict_world(tmp_path):
    """Fixtures où les deux joueurs voient le même combat avec des couronnes différentes."""
    world = tmp_path / "world"
    world.mkdir()
    for path in FIXTURES.glob("*.json"):
        (world / path.name).write_bytes(path.read_bytes())
    log_b = load_fixture("battlelog_9CYV2L0G.json")
    log_b[0]["team"][0]["crowns"] = log_b[0]["team"][0]["crowns"] + 1
    (world / "battlelog_9CYV2L0G.json").write_text(json.dumps(log_b), encoding="utf-8")
    return world


def test_intra_run_merge_conflict_replayed_from_meta(tmp_path):
    """D35 (2) : seule la 1re version d'un combat est archivée (M16) ; le conflit de fusion du
    passage d'origine est relu dans `meta.merge_conflicts_intra_run`."""
    world = _conflict_world(tmp_path)
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, world)
    assert original.metrics.merge_conflicts == 1
    meta = next(collect.read_archive(archive_path(out, original)))
    assert meta[collect.META_MERGE_CONFLICTS] == 1
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    assert outcome.metrics.merge_conflicts == 1
    assert outcome.metrics.notes["merge_conflicts_intra_run"] == 1
    assert rebuilt.all_battles() == storage.all_battles()


def _strip_meta(src: Path, dst: Path, *names: str) -> Path:
    """Copie d'archive sans certains champs de `meta` (archive antérieure à D35)."""
    records = list(collect.read_archive(src))
    with ArchiveWriter(dst) as writer:
        for record in records:
            kind = record.pop("kind")
            if kind == "meta":
                record = {k: v for k, v in record.items() if k not in names}
            writer.write(kind, **record)
    return dst


def test_merge_conflict_from_archive_without_meta_counter(tmp_path):
    """T25, D45 (2) : sans `meta.merge_conflicts_intra_run`, `merge_conflicts` vaut `null` (non
    mesuré, jamais 0) sur la ligne de rejeu, et le champ est listé dans la note."""
    world = _conflict_world(tmp_path)
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, world)
    old = _strip_meta(archive_path(out, original), tmp_path / "old" / "run-1-old.jsonl.gz",
                      collect.META_MERGE_CONFLICTS)
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, old)
    assert outcome.metrics.merge_conflicts is None
    assert outcome.metrics.notes[collect.REPLAY_META_MISSING] == [collect.META_MERGE_CONFLICTS]
    (stored,) = all_runs(rebuilt)
    assert stored.merge_conflicts is None
    assert all(getattr(stored, name) is not None for name in HTTP)  # `meta.http` présent : repris
    assert rebuilt.all_battles() == storage.all_battles()


# ---------------------------------------------------------------------------
# D35 (2) : compteurs HTTP dans `meta`, relus au rejeu
# ---------------------------------------------------------------------------


def test_archive_meta_carries_http_counters(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, script={TAG_B: [503, 429]})
    m = original.metrics
    assert m.http_5xx == 1 and m.http_429 == 1 and m.retries_total == 2
    meta = next(collect.read_archive(archive_path(out, original)))
    assert meta[collect.META_HTTP] == {**counters(m, HTTP), "requests_failed": m.notes["requests_failed"]}
    assert meta[collect.META_MERGE_CONFLICTS] == 0


def test_replay_rebuilds_collection_run_identically(tmp_path):
    """M16 : sur base vide, toutes les colonnes de comptage de `collection_runs` (HTTP comprises)
    et le statut sont ceux d'origine."""
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, script={TAG_B: [503, 429]})
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    (o,), (r,) = all_runs(storage), all_runs(rebuilt)
    names = M19_M20 + REBUILT + HTTP
    assert counters(r, names) == counters(o, names)
    assert r.status == o.status and r.notes["thresholds"] == o.notes["thresholds"]
    assert r.notes["requests_failed"] == o.notes["requests_failed"]


def test_replay_old_archive_without_http_counters(tmp_path):
    """T25, D45 (2) : archive sans `meta.http` → colonnes HTTP, `requests_failed` et (sans
    `meta.merge_conflicts_intra_run`) `merge_conflicts` à `null`, jamais 0, sur la ligne de rejeu
    écrite ; champs absents listés dans `notes.replay_meta_missing`."""
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out)
    old = _strip_meta(archive_path(out, original), tmp_path / "old" / "run-1-old.jsonl.gz",
                      collect.META_HTTP, collect.META_MERGE_CONFLICTS)
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, old)
    for m in (outcome.metrics, all_runs(rebuilt)[0]):
        assert all(getattr(m, name) is None for name in HTTP)
        assert m.merge_conflicts is None
        assert m.notes["requests_failed"] is None
        missing = m.notes[collect.REPLAY_META_MISSING]
        assert missing == [f"http.{n}" for n in HTTP] + ["http.requests_failed", collect.META_MERGE_CONFLICTS]
        others = tuple(n for n in M19_M20 + REBUILT if n != "merge_conflicts")
        assert counters(m, others) == counters(original.metrics, others)  # le reste est reconstruit
    assert outcome.status == original.status  # seuils M18 non évalués sur des compteurs absents


def test_replay_complete_archive_keeps_counters(tmp_path):
    """T25 : archive complète → compteurs HTTP et `merge_conflicts` repris (aucun `null`)."""
    world = _conflict_world(tmp_path)
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original, _ = run(storage, out, world, script={TAG_B: [503]})
    rebuilt = FileStorage(tmp_path / "rebuilt")
    (outcome,) = replay(rebuilt, archive_path(out, original))
    (m,) = all_runs(rebuilt)
    assert counters(m, HTTP + ("merge_conflicts",)) == counters(original.metrics, HTTP + ("merge_conflicts",))
    assert m.merge_conflicts == 1 and m.http_5xx == 1
    assert collect.REPLAY_META_MISSING not in m.notes


@pytest.mark.parametrize("meta", [
    {"http": [1, 2]},
    {"http": {"requests_total": -1}},
    {"http": {"http_429": "3"}},
    {"http": {"requests_failed": 1.5}},
    {"merge_conflicts_intra_run": True},
])
def test_load_archive_rejects_invalid_meta_counters(tmp_path, meta):
    path = tmp_path / "run-1-x.jsonl.gz"
    with ArchiveWriter(path) as writer:
        writer.write("meta", run_id=1, started_at="2026-11-13T12:00:00Z", **meta)
    with pytest.raises(ValueError, match="meta"):
        collect.load_archive(path)


# ---------------------------------------------------------------------------
# D35 (1) : un rejeu n'honore aucun créneau (M22, M26)
# ---------------------------------------------------------------------------


def test_replay_rows_ignored_by_calendar_of_next_pass(tmp_path):
    """Le rejeu d'un passage ne ferme pas d'écart de calendrier pour le passage suivant."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    original, _ = run(storage, out)
    later = T0 + timedelta(hours=6)
    (rep,) = replay(storage, archive_path(out, original), at=later - timedelta(hours=1))
    assert rep.metrics.notes["calendar"]["previous_run_started_at"] == "2026-11-13T12:17:30Z"
    nxt, _ = run(storage, tmp_path / "out2", RUN2, at=later)
    calendar = nxt.metrics.notes["calendar"]
    assert calendar["previous_run_started_at"] == "2026-11-13T12:17:30Z"  # pas le rejeu
    assert calendar["last_success_started_at"] == "2026-11-13T12:17:30Z"
    assert storage.list_runs(T0, later + timedelta(hours=1)) == [all_runs(storage)[0], all_runs(storage)[2]]
    assert len(all_runs(storage)) == 3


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


def test_replay_then_analyze_gives_same_weighted_rows(two_runs, tmp_path):
    """T55 (D108) : archives rejouées (`collect --replay`) puis comptes pondérés de `analyze` → lignes
    identiques à celles calculées sur la base d'origine ; chaque ligne porte `method`."""
    from tracker import analyze

    orig, out, first, second = two_runs
    rebuilt = FileStorage(tmp_path / "rebuilt")
    replay(rebuilt, out)
    days = sorted({b.battle_time.date() for b in orig.all_battles()})
    now = REPLAY_AT
    direct = analyze.daily_rows(analyze.compute_days(orig, days), "h", now)
    counts = analyze.compute_days(rebuilt, days)
    replayed = analyze.daily_rows(counts, "h", now)
    assert replayed == direct and direct[1]
    assert analyze.row_invariants(counts, *replayed) == []
    assert all(r["method"] == config.CARD_STATS_METHOD for r in (*replayed[0], *replayed[1]))
    rebuilt.upsert_card_daily(days, *replayed)
    stats, totals = rebuilt.get_card_daily(days[0], days[-1] + timedelta(days=1))
    assert [r["decks"] for r in totals] == [r["decks"] for r in direct[1]]


# ---------------------------------------------------------------------------
# T60 : horloge du passage (ARCHITECTURE §5.2, D143 (1))
# ---------------------------------------------------------------------------

AFTER_NOV_PURGE = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)  # novembre purgé (10/12 08:00)


def test_replay_passage_clock_rebuilds_purged_season(two_runs, tmp_path):
    """Heure réelle après la purge de novembre : `passage_clock=True` reconstruit la base d'origine à
    l'identique (coupure de l'époque de chaque passage) ; sans l'option, la coupure actuelle écarte
    tout et chaque passage le signale en nommant `--passage-clock`."""
    orig, out, first, second = two_runs
    clock_db = FileStorage(tmp_path / "clock")
    outcomes = []
    for i, archived in enumerate(collect.find_archives([out])):
        clock = FakeClock(AFTER_NOV_PURGE + timedelta(minutes=i))
        outcomes.append(asyncio.run(collect.run_replay(clock_db, archived, {}, now=clock.utc, env={},
                                                       passage_clock=True)))
    assert clock_db.all_battles() == orig.all_battles()
    for outcome in outcomes:
        notes = outcome.metrics.notes
        assert notes["retention_skipped"] == 0 and collect.NOTE_SKIPPED_REAL_CLOCK not in notes
        assert notes[collect.NOTE_PASSAGE_CLOCK] == "2026-11-02T08:00:00Z"
        assert outcome.metrics.started_at >= AFTER_NOV_PURGE  # la ligne garde l'heure réelle
        assert not any("--passage-clock" in w for w in outcome.warnings)

    real_db = FileStorage(tmp_path / "real")
    real = replay(real_db, out, at=AFTER_NOV_PURGE)
    assert real_db.all_battles() == []
    for outcome, original in zip(real, (first, second), strict=True):
        notes = outcome.metrics.notes
        assert notes["retention_skipped"] == notes[collect.NOTE_SKIPPED_REAL_CLOCK] > 0
        assert any("--passage-clock" in w for w in outcome.warnings)
        assert "calendar_warnings" not in notes or not any("M27" in w for w in notes["calendar_warnings"])
        assert collect.NOTE_PASSAGE_CLOCK not in notes


def test_replay_without_passage_clock_before_purge_unchanged(two_runs, tmp_path):
    """Mode de réparation (T17) avant toute purge : aucune observation écartée, aucun avertissement."""
    orig, out, first, second = two_runs
    rebuilt = FileStorage(tmp_path / "rebuilt")
    outcomes = replay(rebuilt, out)
    assert rebuilt.all_battles() == orig.all_battles()
    for outcome in outcomes:
        assert outcome.metrics.notes["retention_skipped"] == 0
        assert collect.NOTE_SKIPPED_REAL_CLOCK not in outcome.metrics.notes
        assert collect.NOTE_PASSAGE_CLOCK not in outcome.metrics.notes
        assert outcome.warnings == []
