"""T8 : métriques de qualité pures (M17–M25)."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from tracker import config
from tracker.models import RunMetrics, RunStatus
from tracker.normalize import parse_battle_time
from tracker.quality import (
    api_error_rate,
    coverage,
    cron_delay_s,
    cross_seen_rate,
    days_to_warn,
    db_size_pct,
    distribution,
    dup_rate,
    gap_player_rate,
    http_rate,
    last_cron_slot,
    log_is_full,
    missed_battle_rate,
    missed_battles_for_player,
    ranking_rotation,
    run_status,
)


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


# --------------------------------------------------------------------------- M17, M18, M19


def test_coverage_keeps_404_in_denominator():
    assert coverage(3, 5) == pytest.approx(0.6)
    assert coverage(0, 0) == 0.0


def test_api_error_rate_and_http_rates():
    assert api_error_rate(5, 100) == pytest.approx(0.05)
    assert api_error_rate(0, 0) == 0.0
    assert http_rate(2, 200) == pytest.approx(0.01)


def test_dup_and_cross_seen_rates():
    assert dup_rate(2, 3, 10) == pytest.approx(0.5)
    assert cross_seen_rate(2, 8) == pytest.approx(0.25)
    assert dup_rate(0, 0, 0) == 0.0


# --------------------------------------------------------------------------- M20


@pytest.fixture
def log_d(fixture):
    log = fixture("t27_full30.json")  # D33 : log plein de 30 entrées espacées de 14 min
    times = [parse_battle_time(e["battleTime"]) for e in log]
    retained = sum(e["type"] in config.RETAINED_BATTLE_TYPES for e in log)
    return times, retained


def test_fixture_log_is_full(log_d):
    times, retained = log_d
    assert len(times) == config.BATTLELOG_CAPACITY
    assert log_is_full(len(times))
    assert retained == 26


@pytest.mark.parametrize("n, full", [(0, False), (29, False), (30, True), (38, True), (40, True), (41, True)])
def test_log_is_full_threshold(n, full):
    """D33 : plein = `n ≥ BATTLELOG_CAPACITY` (30) ; 38 et 40 entrées observées restent pleines."""
    assert log_is_full(n) is full


def test_gap_estimate_with_log_longer_than_capacity(log_d):
    """D33 : un log de 40 entrées (au-delà de la capacité) est plein et l'estimation garde son sens."""
    times, retained = log_d
    step = timedelta(minutes=14)
    longer = times + [min(times) - step * k for k in range(1, 11)]  # 40 entrées, même cadence
    assert len(longer) == 40
    last_seen = min(longer) - timedelta(minutes=70)
    gap, missed = missed_battles_for_player(last_seen, longer, 40)
    assert gap is True
    assert missed == pytest.approx(5.0)  # 70 min / 14 min, part_pol = 1
    inside = min(longer) + step
    assert missed_battles_for_player(inside, longer, 40) == (False, 0.0)


def test_gap_when_last_seen_older_than_oldest_entry(log_d):
    times, retained = log_d
    t_old, t_new = min(times), max(times)
    last_seen = t_old - timedelta(minutes=70)
    gap, missed = missed_battles_for_player(last_seen, times, retained)
    assert gap is True
    # (t_old − L) × (n − 1) / (t_new − t_old) × part_pol = 70 × 29 / 406 × 26/30 = 13/3
    expected = (70 * 60) * (len(times) - 1) / (t_new - t_old).total_seconds() * retained / len(times)
    assert missed == pytest.approx(expected)
    assert missed == pytest.approx(13 / 3)


def test_no_gap_when_last_seen_inside_log(log_d):
    times, retained = log_d
    last_seen = sorted(times)[5]
    assert missed_battles_for_player(last_seen, times, retained) == (False, 0.0)


def test_overlap_is_inclusive(log_d):
    times, retained = log_d
    assert missed_battles_for_player(min(times), times, retained) == (False, 0.0)


def test_no_gap_for_new_player(log_d):
    times, retained = log_d
    assert missed_battles_for_player(None, times, retained) == (False, 0.0)


def test_no_gap_when_log_not_full(log_d):
    times, retained = log_d
    partial = sorted(times)[1:]  # 29 entrées
    last_seen = min(times) - timedelta(days=1)
    assert missed_battles_for_player(last_seen, partial, retained) == (False, 0.0)


def test_gap_with_zero_span_has_zero_estimate():
    t = utc(2026, 11, 10, 12, 0, 0)
    times = [t] * config.BATTLELOG_CAPACITY
    assert missed_battles_for_player(t - timedelta(hours=1), times, 10) == (True, 0.0)


def test_gap_and_missed_rates():
    assert gap_player_rate(5, 100) == pytest.approx(0.05)
    assert missed_battle_rate(3.0, 97) == pytest.approx(0.03)
    assert missed_battle_rate(0.0, 0) == 0.0


# --------------------------------------------------------------------------- M22


def test_last_cron_slot_step_hours():
    assert last_cron_slot("17 */6 * * *", utc(2026, 11, 10, 7, 5)) == utc(2026, 11, 10, 6, 17)


def test_last_cron_slot_exact_and_inside_minute():
    assert last_cron_slot("17 */6 * * *", utc(2026, 11, 10, 6, 17)) == utc(2026, 11, 10, 6, 17)
    assert last_cron_slot("17 */6 * * *", utc(2026, 11, 10, 6, 17, 59)) == utc(2026, 11, 10, 6, 17)


def test_last_cron_slot_crosses_midnight_and_month():
    assert last_cron_slot("17 */6 * * *", utc(2026, 12, 1, 0, 10)) == utc(2026, 11, 30, 18, 17)


def test_last_cron_slot_star_hour_and_fixed_hour():
    assert last_cron_slot(config.PROBE_CRON, utc(2026, 11, 10, 7, 5)) == utc(2026, 11, 10, 6, 17)
    assert last_cron_slot("0 3 * * *", utc(2026, 11, 10, 2, 59)) == utc(2026, 11, 9, 3, 0)
    assert last_cron_slot("*/15 * * * *", utc(2026, 11, 10, 7, 44)) == utc(2026, 11, 10, 7, 30)


def test_last_cron_slot_rejects_unsupported():
    with pytest.raises(ValueError):
        last_cron_slot("17 */6 * * 1", utc(2026, 11, 10, 7, 5))
    with pytest.raises(ValueError):
        last_cron_slot("17 */6 * *", utc(2026, 11, 10, 7, 5))
    with pytest.raises(ValueError):
        last_cron_slot("17 */6 * * *", datetime(2026, 11, 10, 7, 5))


def test_cron_delay_uses_collect_cron():
    assert cron_delay_s(utc(2026, 11, 10, 7, 5, 30)) == 48 * 60 + 30


# --------------------------------------------------------------------------- M23, M24


def test_distribution_nearest_rank():
    assert distribution(range(1, 101)) == {"p50": 50, "p90": 90, "p99": 99, "max": 100}
    assert distribution([]) == {"p50": 0, "p90": 0, "p99": 0, "max": 0}
    assert distribution([7]) == {"p50": 7, "p90": 7, "p99": 7, "max": 7}


def test_ranking_rotation():
    assert ranking_rotation({"#A", "#B", "#C"}, {"#B", "#C", "#D", "#E"}) == (1, 2)
    assert ranking_rotation({"#A"}, set()) == (0, 0)


# --------------------------------------------------------------------------- M25


def test_db_size_pct_and_days_to_warn():
    assert db_size_pct(None) is None
    assert db_size_pct(250_000_000) == pytest.approx(0.5)
    warn_bytes = config.DB_SIZE_WARN_RATIO * config.DB_QUOTA_BYTES
    assert days_to_warn(250_000_000, 1_000_000) == pytest.approx((warn_bytes - 250_000_000) / 1_000_000)
    assert days_to_warn(250_000_000, 0) is None
    assert days_to_warn(250_000_000, -5) is None


# --------------------------------------------------------------------------- M21


def healthy() -> RunMetrics:
    """Passage nominal : aucun seuil franchi."""
    return RunMetrics(
        ranking_size=1000,
        players_targeted=1000,
        players_ok=990,
        players_404=10,
        requests_total=1001,
        http_attempts=1010,
        http_429=0,
        battles_new=5000,
        players_gap_probable=0,
        missed_battles_est=0.0,
        quasi_duplicates=0,
        db_size_pct=0.2,
        cron_delay_s=600,
        duration_s=300.0,
    )


def test_run_status_ok():
    assert run_status(healthy()) == (RunStatus.OK, [])


def test_run_status_ok_without_db_size():
    assert run_status(replace(healthy(), db_size_pct=None)) == (RunStatus.OK, [])


@pytest.mark.parametrize(
    ("pct", "status"),
    [(0.69, RunStatus.OK), (0.70, RunStatus.DEGRADED), (0.71, RunStatus.DEGRADED),
     (0.90, RunStatus.FAILED), (0.91, RunStatus.FAILED)],
)
def test_run_status_db_size(pct, status):
    got, crossed = run_status(replace(healthy(), db_size_pct=pct))
    assert got == status
    if status == RunStatus.DEGRADED:
        assert [c.split(":")[0] for c in crossed] == ["DB_SIZE_WARN_RATIO"]
    if status == RunStatus.FAILED:
        assert [c.split(":")[0] for c in crossed] == ["DB_SIZE_FAIL_RATIO"]


@pytest.mark.parametrize(
    ("changes", "key"),
    [
        ({"ranking_size": 899}, "RANKING_MIN_SIZE"),
        ({"quasi_duplicates": 1}, "QUASI_DUPLICATES"),
        ({"players_ok": 899, "players_error": 0}, "COVERAGE_MIN"),
        ({"players_ok": 889, "players_error": 101}, "API_ERROR_RATE_MAX"),
        ({"players_gap_probable": 50}, "GAP_PLAYER_RATE_MAX"),
        ({"missed_battles_est": 160.0}, "MISSED_BATTLE_RATE_MAX"),
    ],
)
def test_run_status_degraded_thresholds(changes, key):
    status, crossed = run_status(replace(healthy(), **changes))
    assert status == RunStatus.DEGRADED
    assert key in [c.split(":")[0] for c in crossed]


def test_run_status_boundaries_not_crossed():
    # Égalité au seuil : M17 « ≥ COVERAGE_MIN », M18/M20 « ≤ MAX » restent acceptables.
    m = replace(
        healthy(),
        ranking_size=config.RANKING_MIN_SIZE,
        players_targeted=1000,
        players_ok=980,
        players_error=0,
        players_gap_probable=49,  # 49 / 980 = 0,05
        missed_battles_est=3.0,
        battles_new=97,  # 3 / 100 = 0,03
    )
    assert run_status(m)[0] == RunStatus.OK


def test_run_status_warnings_do_not_degrade():
    m = replace(
        healthy(),
        players_ok=950,  # < COVERAGE_TARGET mais ≥ COVERAGE_MIN
        players_error=30,  # 30 / 1001 ≈ 0,03 > API_ERROR_RATE_WARN
        players_404=20,
        http_429=20,  # 20 / 1010 > HTTP_429_RATE_WARN
        cron_delay_s=config.CRON_DELAY_WARN_MIN * 60 + 1,
        duration_s=config.RUN_DURATION_WARN_MIN * 60 + 1.0,
    )
    status, crossed = run_status(m)
    assert status == RunStatus.OK
    assert [c.split(":")[0] for c in crossed] == [
        "COVERAGE_TARGET",
        "API_ERROR_RATE_WARN",
        "HTTP_429_RATE_WARN",
        "CRON_DELAY_WARN_MIN",
        "RUN_DURATION_WARN_MIN",
    ]


def test_404_are_not_api_errors():
    m = replace(healthy(), players_ok=900, players_404=100, players_error=0)
    assert [c for c in run_status(m)[1] if c.startswith("API_ERROR")] == []


@pytest.mark.parametrize("cause", ["classement illisible", "403", "coupe-circuit"])
def test_run_status_fatal_causes(cause):
    status, crossed = run_status(healthy(), fatal=cause)
    assert status == RunStatus.FAILED
    assert crossed[0] == f"FATAL: {cause}"


def test_run_status_keeps_failed_status_and_lists_other_thresholds():
    m = replace(healthy(), status=RunStatus.FAILED, notes={"fatal": "403"}, ranking_size=0, players_targeted=0, players_ok=0)
    status, crossed = run_status(m)
    assert status == RunStatus.FAILED
    assert crossed[0] == "FATAL: 403"
    assert "RANKING_MIN_SIZE" in [c.split(":")[0] for c in crossed]


def test_run_status_timeout():
    status, crossed = run_status(replace(healthy(), duration_s=config.RUN_TIMEOUT_MIN * 60 + 1.0))
    assert status == RunStatus.FAILED
    assert [c.split(":")[0] for c in crossed] == ["RUN_TIMEOUT_MIN"]


def test_fixture_sized_run_is_degraded_by_ranking_size():
    """Les fixtures (5 joueurs, 3 lus) franchissent M1 et M17 : `degraded`, pas `failed`."""
    m = RunMetrics(ranking_size=5, players_targeted=5, players_ok=3, players_404=2, requests_total=7)
    status, crossed = run_status(m)
    assert status == RunStatus.DEGRADED
    assert {c.split(":")[0] for c in crossed} == {"RANKING_MIN_SIZE", "COVERAGE_MIN"}
