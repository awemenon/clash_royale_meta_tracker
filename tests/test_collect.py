"""T15 — pipeline de collecte MVP (`python -m tracker.collect`) : M1–M5, M7–M12, M15–M25, D20, D27 (3).

Aucun réseau, aucune vraie attente : FileStorage dans `tmp_path`, transport simulé
(`tracker.fake_api`), seau à jetons et backoffs sur une horloge simulée. Le 2e passage avec
un combat nouveau et un trou provoqué utilise `tests/fixtures/t15_run2/` (log plein de 30
entrées sans recouvrement, D33).
"""

import asyncio
import gzip
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FIXTURES, TAG_A, TAG_B, TAG_D, load_fixture
from tracker import collect, config, fetch
from tracker.api import ApiClient, TokenBucket
from tracker.archive import read_archive
from tracker.fake_api import fixture_transport
from tracker.models import CallOutcome, RunMetrics, RunStatus
from tracker.normalize import classify_entry, normalize_battle, parse_battle_time
from tracker.storage.files import FileStorage

RUN2 = FIXTURES / "t15_run2"
FAKE_TOKEN = "tok-T15-FAKE-SECRET-4b1e77"  # reconnaissable, jamais un vrai jeton
FAKE_DB_PASSWORD = "pw-T15-FAKE-SECRET-91ac3d"
FAKE_DSN = f"postgresql://collector:{FAKE_DB_PASSWORD}@127.0.0.1:1/meta?connect_timeout=1"
BASE_URL = "https://api.example.test/v1"
T0 = datetime(2026, 11, 13, 12, 17, 30, tzinfo=timezone.utc)  # 30 s après le créneau de 12 h 17
INTERVAL = timedelta(hours=config.COLLECT_INTERVAL_H)  # créneau suivant (2 h, D62)
ENV = {"GH_RUN_ID": "777", "GH_RUN_ATTEMPT": "1", "JOB_STARTED_AT": "2026-11-13T12:16:00Z",
       "GITHUB_SHA": "abc123"}
TAG_C = "#YVJ2C8Q0"
TAG_E = "#LQ8CVPJ2"
RANKED = [TAG_A, TAG_B, TAG_C, TAG_D, TAG_E]


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


class FakeClock:
    """Horloge simulée du seau et des backoffs ; `utc()` donne l'heure du passage."""

    def __init__(self, at: datetime = T0) -> None:
        self.at = at
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def utc(self) -> datetime:
        return self.at + timedelta(seconds=self.now - 1000.0)

    async def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


class SizedStorage(FileStorage):
    """FileStorage avec une taille de base simulée (M25)."""

    def __init__(self, root, size: int | None = None) -> None:
        super().__init__(root)
        self.size = size

    def db_size_bytes(self):
        return self.size


def make_client(transport, clock: FakeClock, token: str = FAKE_TOKEN) -> ApiClient:
    bucket = TokenBucket(config.MAX_REQUESTS_PER_SECOND, clock=clock, sleep=clock.sleep)
    return ApiClient(token, base_url=BASE_URL, transport=transport, bucket=bucket,
                     sleep=clock.sleep, rand=lambda: 0.5)


def run(storage, out, fixtures=FIXTURES, *, at=T0, script=None, trigger="schedule", env=None,
        transport=None, **kwargs):
    clock = FakeClock(at)
    transport = transport or fixture_transport(fixtures, script)

    async def go():
        async with make_client(transport, clock) as api:
            return await collect.run_collect(api, storage, out, trigger=trigger, now=clock.utc,
                                             env=ENV if env is None else env, **kwargs)

    outcome = asyncio.run(go())
    return outcome, transport


def rows(storage: FileStorage) -> list[RunMetrics]:
    far = timedelta(days=3650)
    return storage.list_runs(T0 - far, T0 + far)


def row(storage: FileStorage, run_id: int) -> RunMetrics:
    return next(r for r in rows(storage) if r.run_id == run_id)


def archive_records(out: Path, outcome) -> list[dict]:
    name = outcome.metrics.archive_ref.split("/", 1)[1]
    return list(read_archive(out / name))


def unique_retained_ids(fixtures: Path) -> set[int]:
    """Combats retenus uniques des fixtures, recalculés sans `tracker.collect`."""
    ids = set()
    for tag in RANKED:
        path = fixtures / f"battlelog_{tag[1:]}.json"
        if not path.exists():
            continue
        for entry in json.loads(path.read_text(encoding="utf-8")):
            if classify_entry(entry) is None:
                ids.add(normalize_battle(entry, tag, {}, None).battle_id)
    return ids


@pytest.fixture
def relaxed(monkeypatch):
    """Petit classement des fixtures (5 joueurs, 2 en 404) accepté comme `ok` : seules les
    bornes testées font alors varier le statut."""
    monkeypatch.setattr(config, "RANKING_MIN_SIZE", 1)
    monkeypatch.setattr(config, "COVERAGE_MIN", 0.5)


# ---------------------------------------------------------------------------
# 1er et 2e passage (M10, M15, M19, M20, M24)
# ---------------------------------------------------------------------------


def test_first_run_counts_and_writes(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    outcome, transport = run(storage, out)
    m = outcome.metrics
    expected = unique_retained_ids(FIXTURES)
    assert m.battles_new == len(expected) == 25
    assert m.battles_dup_intra_run == 2  # A–B et sa revanche, vus des deux côtés
    assert m.cross_seen == 2
    assert m.battles_dup_prev_runs == 0
    assert m.retained_seen == 27 and m.entries_seen == 36
    assert (m.rejected_other_mode, m.rejected_not_1v1, m.rejected_malformed) == (6, 1, 2)
    assert (m.players_targeted, m.players_ok, m.players_404, m.players_error) == (5, 3, 2, 0)
    assert m.players_new == 5 and m.players_gap_probable == 0 and m.missed_battles_est == 0
    assert (m.players_entered, m.players_left) == (0, 0)  # pas de classement précédent
    assert m.merge_conflicts == 0 and m.quasi_duplicates == 0
    assert m.notes["rejected_other_mode_types"] == {"friendly": 1, "riverRacePvP": 5}
    # étape 1 : identifiants GitHub et M22
    assert (m.gh_run_id, m.gh_run_attempt) == (777, 1)
    assert m.job_started_at == datetime(2026, 11, 13, 12, 16, tzinfo=timezone.utc)
    assert m.scheduled_at == datetime(2026, 11, 13, 12, 17, tzinfo=timezone.utc)
    assert m.cron_delay_s == 30
    assert m.db_size_bytes is None  # FileStorage : pas de quota
    # statut : petit classement → degraded (M1, M17), pas failed
    assert outcome.status == RunStatus.DEGRADED and outcome.exit_code == 0
    assert any(c.startswith("RANKING_MIN_SIZE") for c in outcome.crossed)
    # ligne finale en base
    stored = row(storage, m.run_id)
    assert stored.status == RunStatus.DEGRADED and stored.battles_new == 25
    assert stored.finished_at is not None and stored.duration_s is not None
    # combats : fusion seen_by_* du combat A–B, rangs du passage (M10, M15)
    battles = {b.battle_id: b for b in storage.all_battles()}
    assert set(battles) == expected
    both = [b for b in battles.values() if b.seen_by_a and b.seen_by_b]
    assert len(both) == 2
    assert {b.rank_a for b in both} | {b.rank_b for b in both} == {1, 2}
    assert all(b.first_run_id == m.run_id for b in battles.values())
    # classement historisé (M15) et joueurs (M20)
    assert [e.tag for e in storage.ranking(m.run_id)] == RANKED
    players = storage.get_players(RANKED)
    assert set(players) == set(RANKED)
    assert players[TAG_D].last_battle_time_seen == datetime(2026, 11, 10, 18, 29, 45, tzinfo=timezone.utc)
    assert players[TAG_C].last_battle_time_seen is None and players[TAG_C].last_fetch_run_id is None
    assert players[TAG_A].last_fetch_run_id == m.run_id
    # requêtes : 2 pages + 5 battlelogs
    assert m.requests_total == len(transport.calls) == 7


def test_archive_and_ref_file(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    outcome, _ = run(storage, out)
    m = outcome.metrics
    assert m.archive_ref == "archive-2026-11/run-1-20261113T121730Z.jsonl.gz"
    assert (out / collect.ARCHIVE_REF_FILE).read_text(encoding="utf-8").strip() == m.archive_ref
    path = out / "run-1-20261113T121730Z.jsonl.gz"
    assert m.archive_bytes == path.stat().st_size > 0
    records = archive_records(out, outcome)
    kinds = [r["kind"] for r in records]
    assert kinds[0] == "meta" and records[0]["run_id"] == 1 and records[0]["gh_run_id"] == 777
    assert kinds.count("ranking_page") == 2
    battles = [r for r in records if r["kind"] == "battle"]
    assert len(battles) == 25 == len({r["battle_id"] for r in battles})  # nouveaux, une fois
    manifest = {r["tag"]: r for r in records if r["kind"] == "player"}
    assert list(manifest) == RANKED
    assert manifest[TAG_A]["entries"] == 8 and len(manifest[TAG_A]["battle_ids"]) == 3
    assert manifest[TAG_A]["ignored_types"] == {"friendly": 1, "riverRacePvP": 1}
    assert manifest[TAG_C]["outcome"] == CallOutcome.NOT_FOUND and manifest[TAG_C]["entries"] is None
    assert manifest[TAG_D]["t_new"] == "2026-11-10T18:29:45Z"


def test_second_identical_run_inserts_nothing(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    run(storage, out)
    outcome, _ = run(storage, out, at=T0 + INTERVAL)
    m = outcome.metrics
    assert m.run_id == 2
    assert m.battles_new == 0
    assert m.battles_dup_prev_runs == 25 and m.battles_dup_intra_run == 2
    assert m.players_new == 0 and m.players_gap_probable == 0
    assert (m.players_entered, m.players_left) == (0, 0)
    assert m.merge_conflicts == 0 and m.quasi_duplicates == 0
    assert len(storage.all_battles()) == 25
    assert not [r for r in archive_records(out, outcome) if r["kind"] == "battle"]
    assert outcome.warnings == []  # créneau suivant honoré, pas d'écart
    assert row(storage, 1).status == RunStatus.DEGRADED  # le 1er passage n'est pas touché


FIRST_AT = datetime(2026, 11, 10, 18, 30, tzinfo=timezone.utc)  # 15 s après le dernier combat de D


def test_second_run_new_battle_and_gap(tmp_path):
    """2e passage : un combat nouveau dans le log de A ; le log de D est plein (30 entrées,
    D33) et ne recouvre pas le dernier combat vu au 1er passage → trou probable (M20). Le 1er
    passage démarre 15 s après le dernier combat de D : W = max(L, P) = P (D52)."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    first, _ = run(storage, out, at=FIRST_AT)
    outcome, _ = run(storage, out, RUN2, at=T0 + INTERVAL)
    m = outcome.metrics
    new_ids = unique_retained_ids(RUN2) - unique_retained_ids(FIXTURES)
    assert m.battles_new == len(new_ids) == 27  # 1 (A) + 26 retenues du log de D
    assert m.battles_dup_prev_runs == 4  # A–B, revanche, A–hors classement, B–D
    assert m.players_log_full == 1
    assert m.players_gap_probable == 1 and m.notes["players_gap_tags"] == [TAG_D]
    log_d = load_fixture("t15_run2/battlelog_8QVU2CGL.json")
    times = [parse_battle_time(e["battleTime"]) for e in log_d]
    span = (max(times) - min(times)).total_seconds()
    retained = sum(1 for e in log_d if classify_entry(e) is None)
    expected = (min(times) - FIRST_AT).total_seconds() * (len(times) - 1) / span * retained / len(times)
    assert m.missed_battles_est == pytest.approx(expected)
    assert m.missed_battles_est == pytest.approx(2.7702, abs=1e-3)  # 2,7857 depuis L
    assert outcome.status == RunStatus.DEGRADED
    assert any(c.startswith("GAP_PLAYER_RATE_MAX") for c in outcome.crossed)
    assert any(c.startswith("MISSED_BATTLE_RATE_MAX") for c in outcome.crossed)
    players = storage.get_players([TAG_A, TAG_D])
    assert players[TAG_D].last_battle_time_seen == max(times)
    assert players[TAG_A].last_battle_time_seen == datetime(2026, 11, 11, 1, 0, tzinfo=timezone.utc)
    assert players[TAG_D].first_seen_run_id == first.metrics.run_id
    assert len(storage.all_battles()) == 25 + 27
    battles = [r for r in archive_records(out, outcome) if r["kind"] == "battle"]
    assert {r["battle_id"] for r in battles} == new_ids


def _shifted_run2(dest: Path, first_at: datetime) -> Path:
    """Copie de `t15_run2` où les 30 combats de D commencent à `first_at`, un toutes les 5 min."""
    dest.mkdir()
    for f in RUN2.iterdir():
        (dest / f.name).write_bytes(f.read_bytes())
    name = f"battlelog_{TAG_D.lstrip('#')}.json"
    log_d = json.loads((dest / name).read_text(encoding="utf-8"))
    for k, entry in enumerate(sorted(log_d, key=lambda e: e["battleTime"])):
        entry["battleTime"] = (first_at + timedelta(minutes=5 * k)).strftime("%Y%m%dT%H%M%S.000Z")
    (dest / name).write_text(json.dumps(log_d), encoding="utf-8")
    return dest


def test_idle_player_read_twice_has_no_missed_battle(tmp_path):
    """D52 : D est inactif depuis 3 jours (L = 2026-11-10 18:29:45) et lu au 1er passage, puis
    joue 30 combats à partir du départ de ce passage et est relu au suivant. Log plein sans
    recouvrement : trou probable, mais aucun combat n'a pu être manqué (W = P = t_old). La
    fenêtre depuis L aurait appliqué la cadence de session (12/h) aux 3 jours d'inactivité."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    first_at = datetime(2026, 11, 10, 18, 29, 45, tzinfo=timezone.utc) + timedelta(days=3)
    run(storage, out, at=first_at)
    assert storage.get_players([TAG_D])[TAG_D].last_battle_time_seen == first_at - timedelta(days=3)
    outcome, _ = run(storage, out, _shifted_run2(tmp_path / "run2", first_at), at=first_at + INTERVAL)
    m = outcome.metrics
    assert m.players_gap_probable == 1 and m.notes["players_gap_tags"] == [TAG_D]
    assert m.missed_battles_est == 0.0
    assert not any(c.startswith("MISSED_BATTLE_RATE_MAX") for c in outcome.crossed)


def test_previous_exploited_start_skips_failed_and_replays():
    """D52 : P = départ du passage `ok` / `degraded` non rejoué qui précède ; au rejeu, ordre
    chronologique d'origine (`notes.replay_of.started_at` pour les lignes de rejeu)."""
    def rm(at, status, replay_of=None):
        notes = {} if replay_of is None else {"replay_of": {"started_at": replay_of}}
        return RunMetrics(started_at=at, status=status, trigger="schedule", notes=notes)

    runs = [rm(T0, RunStatus.OK), rm(T0 + INTERVAL, RunStatus.FAILED),
            rm(T0 + 2 * INTERVAL, RunStatus.DEGRADED, replay_of="2026-11-01T00:17:00Z")]
    later = T0 + 3 * INTERVAL
    assert collect.previous_exploited_start(runs, later) == T0
    assert collect.previous_exploited_start(runs, T0) is None
    origin = datetime(2026, 11, 2, 0, 17, tzinfo=timezone.utc)
    assert collect.previous_exploited_start(runs, origin, replay=True) == datetime(
        2026, 11, 1, 0, 17, tzinfo=timezone.utc)
    assert collect.previous_exploited_start(runs, later, replay=True) == T0


def test_new_player_with_full_log_is_new_not_gap(tmp_path):
    """M20 : `L` inconnu → `players_new`, pas de trou, même avec un log plein."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    outcome, _ = run(storage, out, RUN2)
    m = outcome.metrics
    assert m.players_log_full == 1 and m.players_gap_probable == 0 and m.players_new == 5
    assert m.missed_battles_est == 0


def test_rotation_m24(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    run(storage, out)
    world = tmp_path / "world"
    world.mkdir()
    for path in FIXTURES.glob("battlelog_*.json"):
        (world / path.name).write_bytes(path.read_bytes())
    page1 = load_fixture("ranking_page_1.json")
    page1["paging"] = {"cursors": {}}
    page1["items"] = page1["items"][:2] + [dict(page1["items"][2], tag="#2PP0QQ8R")]
    (world / "ranking_page_1.json").write_text(json.dumps(page1), encoding="utf-8")
    outcome, _ = run(storage, out, world, at=T0 + INTERVAL)
    m = outcome.metrics
    assert (m.players_entered, m.players_left) == (1, 3)  # + #2PP0QQ8R ; − C, D, E
    assert m.players_new == 1


def test_intra_run_merge_conflict(tmp_path):
    """M10 : couronnes différentes entre les deux côtés → `merge_conflicts`, 1re version gardée."""
    world = tmp_path / "world"
    world.mkdir()
    for path in FIXTURES.glob("*.json"):
        (world / path.name).write_bytes(path.read_bytes())
    log_b = load_fixture("battlelog_9CYV2L0G.json")
    log_b[0]["team"][0]["crowns"] = log_b[0]["team"][0]["crowns"] + 1
    (world / "battlelog_9CYV2L0G.json").write_text(json.dumps(log_b), encoding="utf-8")
    storage = FileStorage(tmp_path / "db")
    outcome, _ = run(storage, tmp_path / "out", world)
    assert outcome.metrics.merge_conflicts == 1
    assert outcome.metrics.notes["merge_conflicts_intra_run"] == 1


def test_previous_running_row_becomes_abandoned(tmp_path):
    storage = FileStorage(tmp_path / "db")
    stale = storage.begin_run(RunMetrics(started_at=T0 - INTERVAL))
    outcome, _ = run(storage, tmp_path / "out")
    assert row(storage, stale).status == RunStatus.ABANDONED
    assert outcome.metrics.run_id == stale + 1


# ---------------------------------------------------------------------------
# M25 : garde de taille avant écriture
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ratio", "status"),
    [(0.69, RunStatus.OK), (0.70, RunStatus.DEGRADED), (0.71, RunStatus.DEGRADED)],
)
def test_db_size_warn(tmp_path, relaxed, ratio, status):
    storage = SizedStorage(tmp_path / "db", int(ratio * config.DB_QUOTA_BYTES))
    outcome, _ = run(storage, tmp_path / "out")
    m = outcome.metrics
    assert outcome.status == status and outcome.exit_code == 0
    assert m.db_size_pct == pytest.approx(ratio)
    assert any(c.startswith("DB_SIZE_WARN_RATIO") for c in outcome.crossed) == (ratio >= 0.70)
    assert m.battles_new == 25 and len(storage.all_battles()) == 25


@pytest.mark.parametrize("ratio", [0.90, 0.91])
def test_db_size_fail_before_any_write(tmp_path, relaxed, ratio):
    storage, out = SizedStorage(tmp_path / "db", int(ratio * config.DB_QUOTA_BYTES)), tmp_path / "out"
    outcome, transport = run(storage, out)
    assert outcome.status == RunStatus.FAILED and outcome.exit_code == 1
    assert any(c.startswith("DB_SIZE_FAIL_RATIO") for c in outcome.crossed)
    assert transport.calls == []  # aucun appel API
    assert storage.all_battles() == [] and storage.ranking(outcome.metrics.run_id) == []
    assert storage.get_players(RANKED) == {}
    assert not (out / collect.ARCHIVE_REF_FILE).exists()
    stored = row(storage, outcome.metrics.run_id)
    assert stored.status == RunStatus.FAILED and stored.notes["db_size_guard"] is True


# ---------------------------------------------------------------------------
# M21 : causes fatales, échéance, codes de sortie
# ---------------------------------------------------------------------------


def test_forbidden_exits_1_with_failed_row(tmp_path, capsys):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    outcome, _ = run(storage, out, script={TAG_B: [403]})
    assert outcome.status == RunStatus.FAILED
    assert collect.report(outcome) == 1
    stored = row(storage, outcome.metrics.run_id)
    assert stored.status == RunStatus.FAILED and stored.notes["fatal"] == fetch.FATAL_FORBIDDEN
    assert "::error::" in capsys.readouterr().out
    # ce qui a été lu avant le 403 est archivé (le fichier de référence existe)
    assert (out / collect.ARCHIVE_REF_FILE).exists()


def test_ranking_unreadable_failed_without_ranking(tmp_path):
    storage = FileStorage(tmp_path / "db")
    outcome, _ = run(storage, tmp_path / "out", script={"ranking": [503] * config.RETRY_MAX_ATTEMPTS})
    assert outcome.status == RunStatus.FAILED and outcome.exit_code == 1
    assert outcome.metrics.notes["fatal"] == fetch.FATAL_RANKING_UNREADABLE
    assert storage.ranking(outcome.metrics.run_id) == []


def test_run_timeout_partial_responses_archived_and_counted(tmp_path, monkeypatch):
    """D27 (3) : `run_fetch` reçoit l'échéance `RUN_TIMEOUT_MIN` ; ses réponses partielles sont
    écrites, archivées et comptées, et le passage est `failed` (`run_timeout`)."""
    seen = {}

    async def partial_fetch(api, *, deadline=None):
        seen["deadline"] = deadline
        result = await fetch.run_fetch(api)
        del result.battlelogs[TAG_D]  # D n'a pas été lu avant l'échéance
        result.fatal, result.fatal_detail = fetch.FATAL_RUN_TIMEOUT, "échéance (simulée)"
        return result

    monkeypatch.setattr(collect, "run_fetch", partial_fetch)
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    outcome, _ = run(storage, out, monotonic=lambda: 5000.0)
    assert seen["deadline"] == 5000.0 + config.RUN_TIMEOUT_MIN * 60
    m = outcome.metrics
    assert outcome.status == RunStatus.FAILED and outcome.exit_code == 1
    assert m.notes["fatal"] == fetch.FATAL_RUN_TIMEOUT
    assert m.battles_new == 4 == len(storage.all_battles())  # combats de A et B
    assert m.notes["players_not_fetched"] == 1
    manifest = {r["tag"]: r for r in archive_records(out, outcome) if r["kind"] == "player"}
    assert manifest[TAG_D]["outcome"] == collect.NOT_FETCHED


def test_deadline_checked_between_steps(tmp_path):
    """Étape 10 : échéance dépassée après la lecture → `failed`, les données lues restent écrites."""
    calls = []

    def monotonic():
        calls.append(None)
        base = time.monotonic()
        return base if len(calls) == 1 else base + config.RUN_TIMEOUT_MIN * 60 + 1

    storage = FileStorage(tmp_path / "db")
    outcome, _ = run(storage, tmp_path / "out", monotonic=monotonic)
    assert outcome.status == RunStatus.FAILED
    assert outcome.metrics.notes["fatal"] == fetch.FATAL_RUN_TIMEOUT
    assert outcome.metrics.battles_new == 25


def test_internal_error_still_finishes_row(tmp_path):
    class Broken(FileStorage):
        def upsert_battles(self, rows):
            raise RuntimeError("disque plein")

    storage = Broken(tmp_path / "db")
    outcome, _ = run(storage, tmp_path / "out")
    stored = row(storage, outcome.metrics.run_id)
    assert stored.status == RunStatus.FAILED and stored.notes["fatal"] == collect.FATAL_INTERNAL
    assert "disque plein" in stored.notes["fatal_detail"]


# ---------------------------------------------------------------------------
# M22 : retard, créneaux manqués, écart depuis le dernier succès
# ---------------------------------------------------------------------------


def test_missed_slot_and_calendar_gap_are_signalled(tmp_path, capsys):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    run(storage, out)
    # à 2 h : 18 h 47 ; 14 h 17 et 16 h 17 manqués, écart 6 h 30 (> 4 h 40)
    later = T0 + 3 * INTERVAL + timedelta(minutes=30)
    outcome, _ = run(storage, out, at=later)
    calendar = outcome.metrics.notes["calendar"]
    assert calendar["slots_missed_since_prev"] == 2  # 18 h 17 : fenêtre encore ouverte, et honorée
    assert calendar["gap_since_success_h"] == pytest.approx(3 * config.COLLECT_INTERVAL_H + 0.5)
    assert calendar["gap_since_success_h"] > config.COLLECT_MAX_GAP_H
    assert outcome.metrics.cron_delay_s == 1830  # créneau de 18 h 17, 30 min 30 s plus tôt
    assert config.CRON_DELAY_WARN_MIN * 60 < 1830 <= config.COLLECT_SLOT_TOLERANCE_MIN * 60
    collect.report(outcome)
    stdout = capsys.readouterr().out
    assert "::warning::COLLECT_SLOT_TOLERANCE_MIN" in stdout
    assert "::warning::COLLECT_MAX_GAP_H" in stdout
    assert "::warning::CRON_DELAY_WARN_MIN" in stdout  # 1830 s > 20 min (avertissement seul)


def test_failed_run_does_not_close_gap(tmp_path):
    """D26 (4) : un passage `failed` ne ferme pas un écart de calendrier. D45 (1) : un seul
    créneau sans succès (écart 2 I = 4 h ≤ 4 h 40 à 2 h) ne déclenche pas d'avertissement, deux oui."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    run(storage, out)
    run(storage, out, at=T0 + INTERVAL, script={"ranking": [403]})
    run(storage, out, at=T0 + 2 * INTERVAL, script={"ranking": [403]})
    outcome, _ = run(storage, out, at=T0 + 3 * INTERVAL)
    calendar = outcome.metrics.notes["calendar"]
    assert calendar["slots_missed_since_prev"] == 0
    assert calendar["gap_since_success_h"] == pytest.approx(3 * config.COLLECT_INTERVAL_H)
    assert any(w.startswith("COLLECT_MAX_GAP_H") for w in outcome.warnings)

    storage, out = FileStorage(tmp_path / "db2"), tmp_path / "out2"
    run(storage, out)
    run(storage, out, at=T0 + INTERVAL, script={"ranking": [403]})
    outcome, _ = run(storage, out, at=T0 + 2 * INTERVAL)
    assert outcome.metrics.notes["calendar"]["gap_since_success_h"] == pytest.approx(
        2 * config.COLLECT_INTERVAL_H
    )
    assert not any(w.startswith("COLLECT_MAX_GAP_H") for w in outcome.warnings)


def test_manual_run_has_no_schedule(tmp_path):
    outcome, _ = run(FileStorage(tmp_path / "db"), tmp_path / "out", trigger="manual")
    assert outcome.metrics.trigger == "manual"
    assert outcome.metrics.scheduled_at is None and outcome.metrics.cron_delay_s is None


# ---------------------------------------------------------------------------
# --finalize-job (D20, M23)
# ---------------------------------------------------------------------------


def test_finalize_job_updates_only_its_row(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    first, _ = run(storage, out)
    second, _ = run(storage, out, at=T0 + INTERVAL, env={**ENV, "GH_RUN_ID": "778"})
    db = str(tmp_path / "db")
    code = collect.main(["--storage", "files", "--data-dir", db, "--finalize-job",
                         "--gh-run-id", "777", "--gh-run-attempt", "1"])
    assert code == 0
    reread = FileStorage(db)
    assert row(reread, first.metrics.run_id).job_finished_at is not None
    assert row(reread, second.metrics.run_id).job_finished_at is None


def test_finalize_job_without_row_warns_and_exits_0(tmp_path, capsys):
    storage = FileStorage(tmp_path / "db")
    run(storage, tmp_path / "out")
    code = collect.main(["--storage", "files", "--data-dir", str(tmp_path / "db"), "--finalize-job",
                         "--gh-run-id", "999", "--gh-run-attempt", "1"])
    assert code == 0
    assert "::warning::" in capsys.readouterr().out
    assert all(r.job_finished_at is None for r in rows(FileStorage(tmp_path / "db")))


def test_finalize_job_function(tmp_path):
    storage = FileStorage(tmp_path / "db")
    run(storage, tmp_path / "out")
    at = datetime(2026, 11, 13, 12, 25, tzinfo=timezone.utc)
    assert collect.finalize_job(storage, 777, 1, at) is True
    assert collect.finalize_job(storage, 777, 2, at) is False  # relance : autre tentative
    with pytest.raises(ValueError):
        collect.finalize_job(storage, 777, 1, datetime(2026, 11, 13, 12, 25))


# ---------------------------------------------------------------------------
# CLI et secrets
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_client(monkeypatch):
    """`main` construit son client sur l'horloge simulée (aucune vraie attente)."""
    clock = FakeClock()
    monkeypatch.setattr(collect, "_make_client", lambda token, transport: make_client(transport, clock, token))
    # Horloge du passage figée à T0 : sinon la coupure M27 de la saison réelle écarte les combats
    # des fixtures (novembre 2026) dès que la saison suivante a SEASON_PURGE_GRACE_DAYS jours.
    monkeypatch.setattr(collect, "_utcnow", lambda: T0)
    return clock


def test_cli_offline_files(tmp_path, monkeypatch, fake_client, capsys):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CR_API_TOKEN", raising=False)
    out, db = tmp_path / "out", tmp_path / "db"
    code = collect.main(["--storage", "files", "--data-dir", str(db), "--offline", str(FIXTURES),
                         "--archive-dir", str(out), "--trigger", "schedule"])
    assert code == 0
    ref = (out / collect.ARCHIVE_REF_FILE).read_text(encoding="utf-8").strip()
    assert ref.startswith("archive-") and (out / ref.split("/", 1)[1]).is_file()
    stored = rows(FileStorage(db))
    assert len(stored) == 1 and stored[0].gh_run_id == 777 and stored[0].trigger == "schedule"
    stdout = capsys.readouterr().out
    assert "status=degraded" in stdout and "::warning::RANKING_MIN_SIZE" in stdout


def test_cli_missing_token_leaves_failed_row(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("CR_API_TOKEN", raising=False)
    monkeypatch.setattr(collect, "_make_client", lambda *a: pytest.fail("aucun client sans jeton"))
    db = tmp_path / "db"
    code = collect.main(["--storage", "files", "--data-dir", str(db), "--archive-dir", str(tmp_path / "out")])
    assert code == 1
    (stored,) = rows(FileStorage(db))
    assert stored.status == RunStatus.FAILED and stored.notes["fatal"] == collect.FATAL_NO_TOKEN
    assert "::error::" in capsys.readouterr().out


def test_cli_files_requires_data_dir():
    with pytest.raises(SystemExit):
        collect.main(["--storage", "files"])


def _assert_no_secret(text: str) -> None:
    for secret in (FAKE_TOKEN, FAKE_DB_PASSWORD, FAKE_DSN, "collector:pw-"):
        assert secret not in text


def test_postgres_secret_never_printed(tmp_path, monkeypatch, capsys, caplog, fake_client):
    """`SUPABASE_DB_URL` injoignable : code 1, ni l'URL ni le mot de passe dans la sortie."""
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("SUPABASE_DB_URL", FAKE_DSN)
    monkeypatch.setenv("CR_API_TOKEN", FAKE_TOKEN)
    code = collect.main(["--storage", "postgres", "--offline", str(FIXTURES),
                         "--archive-dir", str(tmp_path / "out")])
    assert code == 1
    captured = capsys.readouterr()
    assert "::error::" in captured.out
    _assert_no_secret(captured.out + captured.err + caplog.text)
    code = collect.main(["--storage", "postgres", "--finalize-job", "--gh-run-id", "1", "--gh-run-attempt", "1"])
    assert code == 1
    captured = capsys.readouterr()
    _assert_no_secret(captured.out + captured.err + caplog.text)


def test_secrets_scrubbed_from_notes_and_output(tmp_path, monkeypatch, capsys, caplog, fake_client):
    """Une exception qui cite les secrets ne les fait sortir ni dans `notes` ni à l'écran."""
    caplog.set_level(logging.DEBUG)

    class Leaky(FileStorage):
        def upsert_battles(self, rows):
            raise RuntimeError(f"échec {FAKE_DSN} avec {FAKE_TOKEN} / {FAKE_DB_PASSWORD}")

    db = tmp_path / "db"
    monkeypatch.setattr(collect, "_open", lambda kind, data_dir: Leaky(db))
    monkeypatch.setenv("SUPABASE_DB_URL", FAKE_DSN)
    monkeypatch.setenv("CR_API_TOKEN", FAKE_TOKEN)
    code = collect.main(["--storage", "postgres", "--offline", str(FIXTURES),
                         "--archive-dir", str(tmp_path / "out")])
    assert code == 1
    captured = capsys.readouterr()
    _assert_no_secret(captured.out + captured.err + caplog.text)
    files = "".join(p.read_text(encoding="utf-8") for p in db.glob("*.json"))
    files += "".join(gzip.decompress(p.read_bytes()).decode("utf-8") for p in (tmp_path / "out").glob("*.gz"))
    _assert_no_secret(files)
    (stored,) = rows(FileStorage(db))
    assert stored.notes["fatal"] == collect.FATAL_INTERNAL and "<redacted>" in stored.notes["fatal_detail"]


def test_secrets_from_env_includes_password():
    secrets = collect.secrets_from_env({"SUPABASE_DB_URL": FAKE_DSN, "CR_API_TOKEN": FAKE_TOKEN})
    assert {FAKE_DSN, FAKE_TOKEN, FAKE_DB_PASSWORD} <= set(secrets)
    assert secrets[0] == FAKE_DSN  # le plus long d'abord


# ---------------------------------------------------------------------------
# T24 : étape 0, créneau déjà honoré (M3, M22, D45 (3), D48)
# ---------------------------------------------------------------------------

SECOND = T0.replace(minute=20, second=0)  # 12:20, même créneau (12:17) que T0 = 12:17:30


def test_second_schedule_run_on_honoured_slot_stops_at_step_0(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    first, _ = run(storage, out)
    (out / collect.ARCHIVE_REF_FILE).unlink()
    second, transport = run(storage, out, at=SECOND)
    assert isinstance(second, collect.SkippedPass)
    assert len(transport.calls) == 0  # aucun appel API
    assert [r.run_id for r in rows(storage)] == [first.metrics.run_id]  # aucune ligne collection_runs
    assert not (out / collect.ARCHIVE_REF_FILE).exists()  # aucune archive
    assert second.slot == T0.replace(second=0) and second.by_run_id == first.metrics.run_id
    assert second.exit_code == 0


def test_manual_run_on_honoured_slot_runs(tmp_path):
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    run(storage, out)
    second, transport = run(storage, out, at=SECOND, trigger="manual")
    assert isinstance(second, collect.CollectOutcome) and len(transport.calls) > 0
    assert len(rows(storage)) == 2


def test_schedule_run_on_slot_honoured_only_by_replay_runs(tmp_path):
    """D35 (1) : un rejeu n'honore aucun créneau, le passage planifié tourne."""
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    first, _ = run(storage, out)
    archive = out / first.metrics.archive_ref.split("/", 1)[1]
    other = FileStorage(tmp_path / "db2")
    clock = FakeClock(T0)
    asyncio.run(collect.run_replay(other, collect.load_archive(archive), {}, now=clock.utc, env={}))
    second, transport = run(other, tmp_path / "out2", at=SECOND)
    assert isinstance(second, collect.CollectOutcome) and len(transport.calls) > 0


def test_late_schedule_run_catching_up_free_slot_runs(tmp_path, monkeypatch):
    """Un passage `schedule` en retard dont le créneau est pris mais qui rattrape un créneau libre
    de sa fenêtre (tolérance > I) tourne ; une fois tout rattrapé, le suivant s'arrête."""
    monkeypatch.setattr(config, "COLLECT_SLOT_TOLERANCE_MIN", config.COLLECT_INTERVAL_H * 60 + 20)
    storage, out = FileStorage(tmp_path / "db"), tmp_path / "out"
    at = T0 + INTERVAL  # 15:17:30, le créneau 12:17 (fenêtre → 15:37) est libre
    run(storage, out, at=at)
    late, transport = run(storage, out, at=at + timedelta(minutes=5))
    assert isinstance(late, collect.CollectOutcome) and len(transport.calls) > 0
    third, transport = run(storage, out, at=at + timedelta(minutes=10))
    assert isinstance(third, collect.SkippedPass) and len(transport.calls) == 0


def test_redundant_slot_is_pure_and_ignores_replays():
    first = RunMetrics(run_id=4, trigger="schedule", started_at=T0, status=RunStatus.FAILED)
    assert collect.redundant_slot([first], SECOND) == (T0.replace(second=0), first)  # statut quelconque
    replayed = RunMetrics(run_id=5, started_at=T0, notes={"replay_of": {"run_id": 4}})
    assert collect.redundant_slot([replayed], SECOND) is None
    assert collect.redundant_slot([], SECOND) is None
    # le créneau suivant n'est pas honoré par le passage de 12:17:30
    assert collect.redundant_slot([first], T0 + INTERVAL) is None


def test_cli_skipped_pass_notice_and_github_output(tmp_path, monkeypatch, capsys):
    """CLI : code 0, `::notice::slot_already_honoured`, `skipped=true` dans $GITHUB_OUTPUT ; aucun
    appel API ; un passage normal écrit `skipped=false`."""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CR_API_TOKEN", raising=False)
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    clock = FakeClock()
    transports = []

    def client(token, transport):
        transports.append(transport)
        return make_client(transport, clock, token)

    monkeypatch.setattr(collect, "_make_client", client)
    out, db = tmp_path / "out", tmp_path / "db"
    args = ["--storage", "files", "--data-dir", str(db), "--offline", str(FIXTURES),
            "--archive-dir", str(out), "--trigger", "schedule"]
    monkeypatch.setattr(collect, "_utcnow", lambda: T0)
    assert collect.main(args) == 0
    assert output.read_text(encoding="utf-8") == "skipped=false\n"
    capsys.readouterr()
    monkeypatch.setattr(collect, "_utcnow", lambda: SECOND)
    assert collect.main(args) == 0
    assert output.read_text(encoding="utf-8") == "skipped=false\nskipped=true\n"
    stdout = capsys.readouterr().out
    assert "::notice::slot_already_honoured slot=2026-11-13T12:17:00Z by_run_id=1" in stdout
    assert len(transports[-1].calls) == 0
    assert len(rows(FileStorage(db))) == 1
