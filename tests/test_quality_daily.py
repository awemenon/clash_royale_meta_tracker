"""T16 — agrégat de qualité quotidien (M22, M23, M25, M26)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from tracker import config, quality
from tracker.models import BattleRow, RunMetrics, RunStatus
from tracker.storage.files import FileStorage

DAY = date(2026, 11, 10)
UTC = timezone.utc
# Créneaux de COLLECT_CRON (« 17 */6 * * * ») pour DAY.
SLOTS = [datetime(2026, 11, 10, h, 17, tzinfo=UTC) for h in (0, 6, 12, 18)]
AFTER_DAY = datetime(2026, 11, 11, 0, 30, tzinfo=UTC)  # « now » : jour clos, créneau 00:17 du lendemain honoré


def at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 10, hour, minute, tzinfo=UTC) + timedelta(days=day_offset)


def run(
    started_at: datetime,
    status: RunStatus = RunStatus.OK,
    *,
    players_targeted: int = 1000,
    players_ok: int = 1000,
    gap: int = 0,
    battles_new: int = 100,
    missed: float = 0.0,
    merge_conflicts: int = 0,
    db_size: int | None = None,
    script_min: float | None = 3.0,
    job_started_offset_min: float | None = -1.0,
) -> RunMetrics:
    m = RunMetrics(
        trigger="schedule",
        started_at=started_at,
        finished_at=None if script_min is None else started_at + timedelta(minutes=script_min),
        status=status,
        ranking_size=1000,
        players_targeted=players_targeted,
        players_ok=players_ok,
        players_gap_probable=gap,
        battles_new=battles_new,
        missed_battles_est=missed,
        merge_conflicts=merge_conflicts,
        db_size_bytes=db_size,
        job_started_at=None
        if job_started_offset_min is None
        else started_at + timedelta(minutes=job_started_offset_min),
    )
    return m


def good_day(day_offset: int = 0) -> list[RunMetrics]:
    return [run(s + timedelta(days=day_offset, minutes=5)) for s in SLOTS]


def aggregate(runs, now=AFTER_DAY, battles=0, quasi=0):
    return quality.aggregate_day(DAY, runs, now, battles_by_battle_day=battles, quasi_duplicates=quasi)


# --------------------------------------------------------------------------- critères de fin T16


def test_replay_rows_ignored_by_aggregate():
    """D35 (1) : une ligne `notes.replay_of` n'honore aucun créneau et ne compte nulle part."""
    base = good_day(-1) + good_day() + [run(at(1, 0, 20))]
    replays = []
    for s in SLOTS:
        r = run(s + timedelta(minutes=10), merge_conflicts=3, battles_new=7)
        r.notes = {"replay_of": {"run_id": 1}}
        replays.append(r)
    assert aggregate(base + replays) == {**aggregate(base), "computed_at": AFTER_DAY}
    # sans les passages normaux du jour, les rejeux ne comblent pas les créneaux
    only = aggregate(good_day(-1) + replays + [run(at(1, 0, 20))])
    assert only["runs_ok"] == 0 and only["slots_missed"] == 4 and only["merge_conflicts"] == 0
    assert only["is_valid"] is False



def test_four_ok_runs_make_a_valid_day():
    row = aggregate(good_day(-1) + good_day() + [run(at(1, 0, 20))])
    assert row["runs_expected"] == 24 // config.COLLECT_INTERVAL_H == 4
    assert row["runs_ok"] == 4
    assert row["slots_missed"] == 0
    assert row["calendar_gaps"] == 0
    assert row["is_valid"] is True
    assert row["reasons"] == []
    assert quality.day_is_valid(row)


def test_four_ok_runs_valid_on_first_day_of_service():
    """Sans succès antérieur, aucun écart n'est compté avant le premier passage."""
    row = aggregate(good_day(), now=AFTER_DAY)
    assert row["calendar_gaps"] == 0
    assert row["is_valid"] is True


def test_nine_hour_gap_invalidates_day_with_reason():
    runs = [run(at(-1, 18, 20)), run(at(0, 0, 20)), run(at(0, 6, 20)), run(at(0, 15, 20)), run(at(0, 18, 20))]
    runs.append(run(at(1, 0, 20)))
    row = aggregate(runs)
    assert row["runs_ok"] == 4
    assert row["calendar_gaps"] == 1  # 06:20 → 15:20 = 9 h
    assert row["is_valid"] is False
    assert any(r.startswith("COLLECT_MAX_GAP_H:") for r in row["reasons"])
    assert not quality.day_is_valid(row)


def test_slot_without_run_within_tolerance_is_missed():
    runs = good_day(-1) + good_day() + [run(at(1, 0, 20))]
    runs[5] = run(SLOTS[1] + timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN + 1))  # 06:17 + 121 min
    row = aggregate(runs)
    assert row["slots_missed"] == 1


def test_slot_honoured_at_tolerance_bound():
    starts = [s for s in SLOTS]
    starts[2] = SLOTS[2] + timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    assert quality.missed_slots(DAY, starts, AFTER_DAY) == 0


def test_main_writes_one_quality_daily_row(tmp_path, capsys):
    data = tmp_path / "db"
    assert quality.main(["--storage", "files", "--data-dir", str(data), "--day", DAY.isoformat()]) == 0
    table = json.loads((data / "quality_daily.json").read_text("utf-8"))
    assert list(table) == [DAY.isoformat()]
    row = table[DAY.isoformat()]
    assert row["day"] == DAY.isoformat()
    assert row["is_valid"] is False  # jour invalide = donnée, code 0
    assert row["reasons"]
    assert "quality_daily 2026-11-10" in capsys.readouterr().out


# --------------------------------------------------------------------------- M22 : minuit


def test_missed_slot_at_2317_caught_up_after_midnight():
    starts = [s + timedelta(minutes=5) for s in SLOTS[:3]] + [at(1, 0, 40)]
    # 18:17 → fenêtre [18:17, 20:17] : 00:40 n'en fait pas partie.
    assert quality.missed_slots(DAY, starts, AFTER_DAY + timedelta(hours=3)) == 1
    cron = "17 23 * * *"
    assert quality.missed_slots(DAY, [at(1, 1, 0)], at(1, 3), cron=cron) == 0  # 23:17 rattrapé à 01:00
    assert quality.missed_slots(DAY, [at(1, 1, 30)], at(1, 3), cron=cron) == 1  # au-delà de 01:17


def test_slot_window_still_open_is_not_missed():
    now = SLOTS[3] + timedelta(minutes=30)  # 18:47, aucun passage pour 18:17 encore
    starts = [s + timedelta(minutes=5) for s in SLOTS[:3]]
    assert quality.missed_slots(DAY, starts, now) == 0
    assert quality.missed_slots(DAY, starts, SLOTS[3] + timedelta(minutes=121)) == 1


def test_gap_across_midnight_counts_for_both_days():
    successes = [at(0, 6), at(0, 12), at(0, 20), at(1, 5), at(1, 11), at(1, 17), at(1, 23)]
    now = at(2, 0)
    assert quality.calendar_gaps(DAY, successes, now) == 1  # 20:00 → 05:00 = 9 h
    assert quality.calendar_gaps(DAY + timedelta(days=1), successes, now) == 1


def test_gap_from_previous_day_counts():
    successes = [at(-1, 14), at(0, 1), at(0, 7), at(0, 13), at(0, 19)]
    assert quality.calendar_gaps(DAY, successes, AFTER_DAY) == 1  # 14:00 → 01:00 = 11 h


def test_open_gap_until_now_counts():
    successes = [at(0, 0, 20), at(0, 6, 20), at(0, 12, 20)]
    assert quality.calendar_gaps(DAY, successes, at(0, 20, 0)) == 0  # 7 h 40 en cours
    assert quality.calendar_gaps(DAY, successes, at(0, 20, 21)) == 1  # 8 h 01


def test_gap_exactly_max_is_not_a_gap():
    successes = [at(0, 0), at(0, 8), at(0, 16), at(1, 0)]
    assert quality.calendar_gaps(DAY, successes, at(1, 1)) == 0


def test_failed_runs_do_not_close_a_gap():
    runs = good_day(-1) + good_day() + [run(at(1, 0, 20))]
    runs[5] = run(runs[5].started_at, RunStatus.FAILED)
    runs[6] = run(runs[6].started_at, RunStatus.FAILED)  # 00:22 → 18:22 sans succès
    row = aggregate(runs)
    assert row["runs_failed"] == 2 and row["runs_ok"] == 2
    assert row["calendar_gaps"] == 1
    assert row["slots_missed"] == 0  # un passage `failed` a bien démarré dans le créneau


def test_future_day_has_no_gap_nor_missed_slot():
    assert quality.calendar_gaps(DAY, [], at(-1, 12)) == 0
    assert quality.missed_slots(DAY, [], at(-1, 12)) == 0


# --------------------------------------------------------------------------- compteurs et critères


def test_status_counts_and_collect_day_battles():
    runs = good_day(-1) + [
        run(at(0, 0, 20), battles_new=10, merge_conflicts=1),
        run(at(0, 6, 20), RunStatus.DEGRADED, battles_new=20),
        run(at(0, 12, 20), RunStatus.FAILED, battles_new=5, players_ok=0),
        run(at(0, 18, 20), RunStatus.ABANDONED, battles_new=0, script_min=None),
        run(at(1, 0, 20), battles_new=999),
    ]
    row = aggregate(runs, battles=42)
    assert (row["runs_ok"], row["runs_degraded"], row["runs_failed"], row["runs_abandoned"]) == (1, 1, 1, 1)
    assert row["battles_by_collect_day"] == 35
    assert row["battles_by_battle_day"] == 42
    assert row["merge_conflicts"] == 1


def test_coverage_min_and_avg_over_ok_and_degraded_runs():
    runs = good_day(-1) + good_day()
    runs[4] = run(runs[4].started_at, RunStatus.DEGRADED, players_ok=890)
    runs.append(run(at(0, 20), RunStatus.FAILED, players_ok=0))  # exclu de la couverture
    row = aggregate(runs + [run(at(1, 0, 20))])
    assert row["coverage_min"] == pytest.approx(0.89)
    assert row["coverage_avg"] == pytest.approx((0.89 + 3 * 1.0) / 4)
    assert row["runs_ok"] == 3
    assert any(r.startswith("COVERAGE_MIN:") for r in row["reasons"])


def test_gap_and_missed_rates_are_day_ratios():
    runs = good_day(-1) + [
        run(s + timedelta(minutes=5), players_ok=1000, gap=30, battles_new=1000, missed=20.0) for s in SLOTS
    ]
    row = aggregate(runs + [run(at(1, 0, 20))])
    assert row["gap_player_rate"] == pytest.approx(120 / 4000)
    assert row["missed_battles_est"] == pytest.approx(80.0)
    assert row["missed_battle_rate"] == pytest.approx(80 / (4000 + 80))
    assert row["is_valid"] is True


def _base_row(**overrides):
    row = {
        "runs_ok": config.COLLECT_RUNS_PER_DAY_MIN,
        "calendar_gaps": 0,
        "coverage_min": config.COVERAGE_MIN,
        "gap_player_rate": config.GAP_PLAYER_RATE_MAX,
        "missed_battle_rate": config.MISSED_BATTLE_RATE_MAX,
        "quasi_duplicates": 0,
    }
    row.update(overrides)
    return row


def test_day_is_valid_at_exact_bounds():
    """D23 : coverage < MIN, taux > MAX ; les valeurs aux bornes sont valides."""
    assert quality.day_is_valid(_base_row())


@pytest.mark.parametrize(
    ("override", "key"),
    [
        ({"runs_ok": config.COLLECT_RUNS_PER_DAY_MIN - 1}, "COLLECT_RUNS_PER_DAY_MIN"),
        ({"calendar_gaps": 1}, "COLLECT_MAX_GAP_H"),
        ({"coverage_min": config.COVERAGE_MIN - 0.001}, "COVERAGE_MIN"),
        ({"coverage_min": None}, "COVERAGE_MIN"),
        ({"gap_player_rate": config.GAP_PLAYER_RATE_MAX + 0.001}, "GAP_PLAYER_RATE_MAX"),
        ({"missed_battle_rate": config.MISSED_BATTLE_RATE_MAX + 0.001}, "MISSED_BATTLE_RATE_MAX"),
        ({"quasi_duplicates": 1}, "QUASI_DUPLICATES"),
    ],
)
def test_each_criterion_invalidates(override, key):
    row = _base_row(**override)
    assert not quality.day_is_valid(row)
    reasons = quality.day_reasons(row)
    assert len(reasons) == 1 and reasons[0].startswith(f"{key}:")


def test_missed_slots_do_not_invalidate_by_themselves():
    """M26 ne liste pas les créneaux manqués parmi les critères : un rattrapage manuel suffit."""
    runs = good_day(-1) + [run(at(0, 0, 20)), run(at(0, 3, 0)), run(at(0, 9, 0)), run(at(0, 14, 0))]
    runs += [run(at(0, 20, 0)), run(at(1, 0, 20))]
    row = aggregate(runs)
    assert row["slots_missed"] == 1  # 06:17 (09:00 hors tolérance) ; 12:17 et 18:17 honorés
    assert row["calendar_gaps"] == 0
    assert row["is_valid"] is True


# --------------------------------------------------------------------------- M23 : minutes Actions


def test_job_minutes_uses_job_finished_at_when_present():
    m = run(at(0, 0, 20), script_min=3.0, job_started_offset_min=-1.0)
    m.job_finished_at = m.started_at + timedelta(minutes=4, seconds=1)  # attribut D20
    assert quality.job_minutes(m) == 6  # 5 min 01 s → 6


def test_job_minutes_falls_back_to_script_end():
    m = run(at(0, 0, 20), script_min=3.0, job_started_offset_min=-1.5)
    assert quality.job_minutes(m) == 5  # 4 min 30 s → 5
    m = run(at(0, 0, 20), script_min=2.0, job_started_offset_min=None)
    assert quality.job_minutes(m) == 2  # ni job_started_at ni job_finished_at : temps du script
    m = run(at(0, 0, 20), script_min=None)
    assert quality.job_minutes(m) == 0  # fin inconnue (abandoned)


def test_actions_minutes_projected_over_seven_rolling_days():
    runs = []
    for d in range(-8, 1):  # 9 jours : seuls les 7 derniers (‑6 … 0) comptent
        runs += [run(s + timedelta(days=d, minutes=5), script_min=3.0, job_started_offset_min=-1.0) for s in SLOTS]
    row = aggregate(runs + [run(at(1, 0, 20))])
    assert row["actions_minutes_projected"] == pytest.approx(7 * 4 * 4 * 30 / 7)


# --------------------------------------------------------------------------- M25


def test_db_size_and_days_to_warn():
    runs = [run(s + timedelta(days=-6, minutes=5), db_size=100_000_000) for s in SLOTS[:1]]
    runs += [run(s + timedelta(minutes=5), db_size=100_000_000 + i) for i, s in enumerate(SLOTS[:3])]
    runs[-1] = run(runs[-1].started_at, db_size=106_000_000)
    row = aggregate(runs)
    assert row["db_size_bytes"] == 106_000_000
    span_days = (runs[-1].started_at - runs[0].started_at).total_seconds() / 86400
    growth = 6_000_000 / span_days
    expected = (config.DB_SIZE_WARN_RATIO * config.DB_QUOTA_BYTES - 106_000_000) / growth
    assert row["days_to_warn"] == pytest.approx(expected)


def test_db_size_unknown_for_file_storage():
    row = aggregate(good_day())
    assert row["db_size_bytes"] is None and row["days_to_warn"] is None


# --------------------------------------------------------------------------- lecture du stockage


class FakeStorage:
    """Stockage minimal : runs en mémoire, autres lectures fixées."""

    def __init__(self, runs, battles=0, quasi_by_since=None):
        self.runs = sorted(runs, key=lambda r: r.started_at)
        self.battles = battles
        self.quasi_by_since = quasi_by_since or {}
        self.list_calls: list[tuple[datetime, datetime]] = []
        self.written: dict[date, dict] = {}

    def list_runs(self, since, until):
        self.list_calls.append((since, until))
        return [r for r in self.runs if since <= r.started_at < until]

    def battles_per_day(self, day):
        return self.battles

    def count_quasi_duplicates(self, since):
        return self.quasi_by_since.get(since, 0)

    def upsert_quality_daily(self, day, row):
        self.written[day] = row

    def close(self):
        pass


def test_compute_day_finds_last_success_before_window():
    """Écart remontant à plus de 7 jours : le dernier succès antérieur est relu."""
    old = run(at(-10, 18))
    storage = FakeStorage([old] + good_day())
    row = quality.compute_day(storage, DAY, AFTER_DAY)
    assert row["calendar_gaps"] == 1
    assert len(storage.list_calls) == 2


def test_compute_day_quasi_duplicates_by_battle_day():
    start, end = quality.day_bounds(DAY)
    storage = FakeStorage(good_day(), battles=7, quasi_by_since={start: 3, end: 1})
    row = quality.compute_day(storage, DAY, AFTER_DAY)
    assert row["quasi_duplicates"] == 2
    assert row["battles_by_battle_day"] == 7
    assert "QUASI_DUPLICATES: quasi_duplicates=2 > 0" in row["reasons"]


def _battle(battle_id: int, t: datetime, deck=(1, 2, 3, 4, 5, 6, 7, 8)) -> BattleRow:
    return BattleRow(
        battle_id=battle_id,
        battle_time=t,
        battle_type="pathOfLegend",
        tag_a="#A",
        tag_b="#B",
        crowns_a=1,
        crowns_b=0,
        winner=1,
        deck_a=deck,
        deck_b=deck,
        deck_hash_a=1,
        deck_hash_b=1,
    )


def test_main_on_file_storage_end_to_end(tmp_path, capsys):
    data = tmp_path / "db"
    fs = FileStorage(data)
    for m in good_day(-1) + good_day() + [run(at(1, 0, 20))]:
        status = m.status
        fs.begin_run(m)
        m.status = status
        fs.finish_run(m)
    fs.upsert_battles([_battle(1, at(0, 10)), _battle(2, at(0, 10, 1)), _battle(3, at(-1, 23, 59))])
    fs.close()
    code = quality.main(
        ["--storage", "files", "--data-dir", str(data), "--day", DAY.isoformat()], now=AFTER_DAY
    )
    assert code == 0
    row = FileStorage(data).get_quality_daily(DAY)
    assert row["runs_ok"] == 4
    assert row["battles_by_battle_day"] == 2
    assert row["battles_by_collect_day"] == 400
    assert row["quasi_duplicates"] == 1  # 1 et 2 : même paire, mêmes decks, 60 s d'écart
    assert row["is_valid"] is False
    assert row["reasons"] == ["QUASI_DUPLICATES: quasi_duplicates=1 > 0"]
    assert "::warning::2026-11-10 QUASI_DUPLICATES" in capsys.readouterr().out


def test_main_default_days_are_yesterday_and_today(tmp_path):
    data = tmp_path / "db"
    assert quality.main(["--storage", "files", "--data-dir", str(data)], now=at(1, 3)) == 0
    assert sorted(json.loads((data / "quality_daily.json").read_text("utf-8"))) == ["2026-11-10", "2026-11-11"]


def test_main_returns_nonzero_when_computation_fails(tmp_path, monkeypatch, capsys):
    def boom(*_args, **_kwargs):
        raise RuntimeError("panne de lecture")

    monkeypatch.setattr(quality, "compute_day", boom)
    assert quality.main(["--storage", "files", "--data-dir", str(tmp_path), "--day", "2026-11-10"]) == 1
    assert "::error::" in capsys.readouterr().out


def test_main_requires_data_dir_for_files():
    with pytest.raises(SystemExit):
        quality.main(["--storage", "files"])


def test_check_still_works(capsys):
    assert quality.main(["--check"]) == 0
