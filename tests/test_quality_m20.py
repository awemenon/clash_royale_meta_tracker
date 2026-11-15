"""L57 — Q25 fermée (spec v2.7, M26, §4.6, §4.7, §9.2, D65 (2)) : un passage `degraded` par les seules
bornes M20 (`GAP_PLAYER_RATE_MAX`, `MISSED_BATTLE_RATE_MAX`, lues dans `notes.thresholds`) compte pour le
jour valide : `runs_ok + runs_degraded_m20 ≥ COLLECT_RUNS_PER_DAY_MIN`.

Cas A à F du §4.7 sur stockage simulé (fichiers, et Postgres si `TEST_DATABASE_URL`) : chaque passage a
le statut et la liste `notes.thresholds` que lui donne `quality.run_status`, comme dans `tracker.collect`.
Volumes du §4.7 : ≈ 1 683 combats par intervalle de 2 h, 0,26 % de manqués à 2 h (4,4 par passage),
9,9 % à 4 h (333,2), 19,4 % à 6 h (979,6).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from test_storage_contract import STORAGE_FACTORIES
from tracker import config, quality
from tracker.models import RunMetrics, RunStatus

UTC = timezone.utc
DAY = date(2026, 11, 10)
SLOTS = [datetime(2026, 11, 10, h, 17, tzinfo=UTC) for h in range(0, 24, config.COLLECT_INTERVAL_H)]
NOW = datetime(2026, 11, 11, 0, 30, tzinfo=UTC)
PER_2H = 1683
MISSED_2H = 4.4
MISSED_4H = 333.2
MISSED_6H = 979.6
MISSED_4H_INCIDENT = 1346.4  # cas F : 40 % des combats de l'intervalle manqués


@pytest.fixture(params=sorted(STORAGE_FACTORIES))
def storage(request, tmp_path):
    store = STORAGE_FACTORIES[request.param](tmp_path)
    try:
        yield store
    finally:
        store.close()


def mk(started_at: datetime, *, battles: int = PER_2H, missed: float = MISSED_2H, players_ok: int = 1000,
       gap: int = 0, ranking_size: int = 1000, thresholds: bool = True) -> RunMetrics:
    """Passage planifié ; statut et `notes.thresholds` calculés par `run_status` (M21)."""
    m = RunMetrics(trigger="schedule", started_at=started_at, finished_at=started_at + timedelta(minutes=2),
                   ranking_size=ranking_size, players_targeted=1000, players_ok=players_ok,
                   players_gap_probable=gap, battles_new=battles, missed_battles_est=missed)
    status, crossed = quality.run_status(m)
    m.status = status
    if thresholds:
        m.notes["thresholds"] = crossed
    return m


def day_runs(overrides: dict[int, RunMetrics | None]) -> list[RunMetrics]:
    """Veille complète, jour (créneau `h` remplacé ou supprimé si `None`), passage du lendemain 00:17."""
    runs = [mk(s - timedelta(days=1) + timedelta(minutes=2)) for s in SLOTS]
    for s in SLOTS:
        if s.hour in overrides:
            if overrides[s.hour] is not None:
                runs.append(overrides[s.hour])
        else:
            runs.append(mk(s + timedelta(minutes=2)))
    runs.append(mk(SLOTS[0] + timedelta(days=1, minutes=2)))
    return runs


def store_and_compute(storage, runs: list[RunMetrics]) -> dict:
    for m in runs:
        run_id = storage.begin_run(replace(m, status=RunStatus.RUNNING))
        storage.finish_run(replace(m, run_id=run_id))
    row = quality.compute_day(storage, DAY, NOW)
    storage.upsert_quality_daily(DAY, row)
    stored = storage.get_quality_daily(DAY)
    assert stored["runs_degraded_m20"] == row["runs_degraded_m20"]  # colonne relue sur les deux stockages
    assert stored["is_valid"] == row["is_valid"]
    return row


def at(hour: int) -> datetime:
    return datetime(2026, 11, 10, hour, 17 + 2, tzinfo=UTC)


def codes(row: dict) -> list[str]:
    return [r.split(":")[0] for r in row["reasons"]]


def test_case_a_isolated_missed_slot_is_valid(storage):
    """A : créneau de 10:17 manqué ; 12:17 évalue 4 h, `degraded` par `MISSED_BATTLE_RATE_MAX` seul."""
    late = mk(at(12), battles=2 * PER_2H, missed=MISSED_4H)
    assert late.status == RunStatus.DEGRADED and [c.split(":")[0] for c in late.notes["thresholds"]] == [
        "MISSED_BATTLE_RATE_MAX"]
    row = store_and_compute(storage, day_runs({10: None, 12: late}))
    assert (row["runs_ok"], row["runs_degraded"], row["runs_degraded_m20"]) == (10, 1, 1)
    assert (row["slots_missed"], row["calendar_gaps"]) == (1, 0)
    assert row["missed_battle_rate"] == pytest.approx((10 * MISSED_2H + MISSED_4H) / (
        10 * PER_2H + 2 * PER_2H + 10 * MISSED_2H + MISSED_4H))
    assert row["missed_battle_rate"] <= config.MISSED_BATTLE_RATE_MAX
    assert row["is_valid"] is True and row["reasons"] == []


def test_case_b_coverage_too_low_not_counted(storage):
    """B : comme A, mais `coverage` = 0,88 au passage de 12:17 : `COVERAGE_MIN` en plus, non compté."""
    late = mk(at(12), battles=2 * PER_2H, missed=MISSED_4H, players_ok=880)
    row = store_and_compute(storage, day_runs({10: None, 12: late}))
    assert (row["runs_ok"], row["runs_degraded"], row["runs_degraded_m20"]) == (10, 1, 0)
    assert row["is_valid"] is False
    assert codes(row) == ["COLLECT_RUNS_PER_DAY_MIN", "COVERAGE_MIN"]
    assert row["reasons"][0] == "COLLECT_RUNS_PER_DAY_MIN: runs_ok + runs_degraded_m20 = 10 < 11"


def test_case_c_two_consecutive_missed_slots_invalid(storage):
    """C : 10:17 et 12:17 manqués ; 14:17 évalue 6 h (`degraded` M20) : 9 + 1 = 10, écart 6 h, 4,8 %."""
    late = mk(at(14), battles=3 * PER_2H, missed=MISSED_6H)
    row = store_and_compute(storage, day_runs({10: None, 12: None, 14: late}))
    assert (row["runs_ok"], row["runs_degraded_m20"]) == (9, 1)
    assert row["calendar_gaps"] == 1
    assert row["missed_battle_rate"] > config.MISSED_BATTLE_RATE_MAX
    assert row["is_valid"] is False
    assert codes(row) == ["COLLECT_RUNS_PER_DAY_MIN", "COLLECT_MAX_GAP_H", "MISSED_BATTLE_RATE_MAX"]


def test_case_d_two_gap_peaks_valid_under_day_rates(storage):
    """D : 12 passages, 2 `degraded` par `GAP_PLAYER_RATE_MAX` seul (6 % chacun) ; taux du jour 1 % ≤ 5 %."""
    peaks = {h: mk(at(h), gap=60) for h in (8, 18)}
    row = store_and_compute(storage, day_runs(peaks))
    assert (row["runs_ok"], row["runs_degraded"], row["runs_degraded_m20"]) == (10, 2, 2)
    assert row["gap_player_rate"] == pytest.approx(120 / 12_000)
    assert row["is_valid"] is True
    # même jour, mais les pics font dépasser le taux du jour : invalide malgré 12 passages comptés
    storage_peaks = {h: mk(at(h), gap=400) for h in (8, 18)}
    rate = quality.aggregate_day(DAY, day_runs(storage_peaks), NOW, battles_by_battle_day=0, quasi_duplicates=0)
    assert rate["runs_degraded_m20"] == 2 and rate["gap_player_rate"] > config.GAP_PLAYER_RATE_MAX
    assert codes(rate) == ["GAP_PLAYER_RATE_MAX"]


def test_case_e_short_ranking_not_counted(storage):
    """E : 2 passages `degraded` par `RANKING_MIN_SIZE` (début de saison, Q3) : 10 + 0 = 10, invalide."""
    short = {h: mk(at(h), ranking_size=config.RANKING_MIN_SIZE - 50) for h in (8, 10)}
    row = store_and_compute(storage, day_runs(short))
    assert (row["runs_ok"], row["runs_degraded"], row["runs_degraded_m20"]) == (10, 2, 0)
    assert row["is_valid"] is False and codes(row) == ["COLLECT_RUNS_PER_DAY_MIN"]


def test_case_f_api_incident_invalid_by_day_rate(storage):
    """F : comme A, mais 12:17 a manqué 40 % de ses combats : compté (11), invalide par le taux du jour."""
    late = mk(at(12), battles=2 * PER_2H, missed=MISSED_4H_INCIDENT)
    row = store_and_compute(storage, day_runs({10: None, 12: late}))
    assert (row["runs_ok"], row["runs_degraded_m20"]) == (10, 1)
    assert row["missed_battle_rate"] > config.MISSED_BATTLE_RATE_MAX
    assert row["is_valid"] is False and codes(row) == ["MISSED_BATTLE_RATE_MAX"]


# --------------------------------------------------------------------------- compléments du §9.2


def _degraded(thresholds) -> RunMetrics:
    m = RunMetrics(trigger="schedule", started_at=at(12), status=RunStatus.DEGRADED)
    if thresholds is not None:
        m.notes["thresholds"] = thresholds
    return m


@pytest.mark.parametrize(("thresholds", "counted"), [
    (["MISSED_BATTLE_RATE_MAX: missed_battle_rate=0.090 > 0.03"], True),
    (["GAP_PLAYER_RATE_MAX: gap_player_rate=0.060 > 0.05", "MISSED_BATTLE_RATE_MAX: x"], True),
    (["MISSED_BATTLE_RATE_MAX: x", "COVERAGE_TARGET: coverage=0.950 < 0.98"], True),  # avertissement ignoré
    (["MISSED_BATTLE_RATE_MAX: x", "CRON_DELAY_WARN_MIN: x", "HTTP_429_RATE_WARN: x"], True),
    (None, False),  # sans liste
    ([], False),  # liste sans borne degraded
    (["COVERAGE_TARGET: x"], False),
    (["MISSED_BATTLE_RATE_MAX: x", "COVERAGE_MIN: x"], False),
    (["MISSED_BATTLE_RATE_MAX: x", "DB_SIZE_WARN_RATIO: x"], False),
    (["MISSED_BATTLE_RATE_MAX: x", "QUASI_DUPLICATES: x"], False),
    (["MISSED_BATTLE_RATE_MAX: x", "SOMETHING_NEW: x"], False),  # code inconnu : prudence (P1)
    (["MISSED_BATTLE_RATE_MAX: x", "FATAL: x"], False),
    ("MISSED_BATTLE_RATE_MAX: x", False),  # pas une liste
])
def test_degraded_by_m20_only(thresholds, counted):
    assert quality.degraded_by_m20_only(_degraded(thresholds)) is counted


def test_ok_failed_and_replay_never_counted():
    ok = _degraded(["MISSED_BATTLE_RATE_MAX: x"])
    assert not quality.degraded_by_m20_only(replace(ok, status=RunStatus.OK))
    assert not quality.degraded_by_m20_only(replace(ok, status=RunStatus.FAILED))
    replay = _degraded(["MISSED_BATTLE_RATE_MAX: x"])
    replay.notes["replay_of"] = {"run_id": 1}
    assert not quality.degraded_by_m20_only(replay)


def test_replay_and_missing_list_not_counted_in_day(storage):
    """Un rejeu n'est jamais compté ; un passage `degraded` sans `notes.thresholds` non plus ;
    `runs_ok` et `runs_degraded` restent les comptes par statut de `collection_runs`."""
    late = mk(at(12), battles=2 * PER_2H, missed=MISSED_4H, thresholds=False)
    replay = mk(at(10) + timedelta(minutes=30), battles=2 * PER_2H, missed=MISSED_4H)
    replay.notes["replay_of"] = {"run_id": 1}
    row = store_and_compute(storage, day_runs({10: None, 12: late}) + [replay])
    assert (row["runs_ok"], row["runs_degraded"], row["runs_degraded_m20"]) == (10, 1, 0)
    assert row["is_valid"] is False and codes(row) == ["COLLECT_RUNS_PER_DAY_MIN"]


def test_day_reason_counts_both():
    row = {"runs_ok": 10, "runs_degraded_m20": 1, "calendar_gaps": 0, "coverage_min": 1.0,
           "gap_player_rate": 0.0, "missed_battle_rate": 0.0, "quasi_duplicates": 0}
    assert quality.day_reasons(row) == []
    row["runs_degraded_m20"] = 0
    assert quality.day_reasons(row) == ["COLLECT_RUNS_PER_DAY_MIN: runs_ok + runs_degraded_m20 = 10 < 11"]


def test_warning_codes_are_those_of_the_spec():
    """§4.6, second tableau : codes d'avertissement ; aucun n'est une borne `degraded`."""
    assert set(quality.THRESHOLD_WARNING_CODES) == {
        "COVERAGE_TARGET", "API_ERROR_RATE_WARN", "HTTP_429_RATE_WARN", "CRON_DELAY_WARN_MIN",
        "RUN_DURATION_WARN_MIN", "ACTIONS_MINUTES_WARN_RATIO", "DB_DAYS_TO_WARN_MIN", "ARCHIVE_DAILY_WARN_MB"}
    assert not set(quality.THRESHOLD_WARNING_CODES) & set(quality.DEGRADING_KEYS)
    assert set(quality.M20_DEGRADING_KEYS) <= set(quality.DEGRADING_KEYS)
    assert all(hasattr(config, k) for k in quality.M20_DEGRADING_KEYS + quality.THRESHOLD_WARNING_CODES)


@pytest.mark.parametrize("bad", [-1, 3])
def test_runs_degraded_m20_range_refused_by_both_storages(storage, bad):
    """Même refus sur les deux stockages (contrainte de la migration v2.7) : 0 ≤ m20 ≤ runs_degraded."""
    row = quality.aggregate_day(DAY, day_runs({}), NOW, battles_by_battle_day=0, quasi_duplicates=0)
    row.update(runs_degraded=2, runs_degraded_m20=bad)
    with pytest.raises(ValueError):
        storage.upsert_quality_daily(DAY, row)
    assert storage.get_quality_daily(DAY) is None
