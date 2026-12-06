"""T26 — conservation et purge par saison (M27, ARCHITECTURE §5.2, D47, D48, D49, D62 : grâce 3 j).

`run_retention` et `main` sur les deux stockages (fichiers, et Postgres si `TEST_DATABASE_URL`) ;
la collecte (observations antérieures à la coupure) et `tracker.quality --day` sur un jour figé.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from conftest import TAG_A, TAG_B, TAG_D
from test_collect import FIXTURES, run as collect_run
from test_storage_contract import STORAGE_FACTORIES, battle, run_metrics
from tracker import analyze, config, quality, retention, season_cutoff
from tracker.models import PurgeResult, RankingEntry, RunStatus
from tracker.normalize import classify_entry, normalize_battle
from tracker.storage.files import FileStorage

UTC = timezone.utc
C_OCT = datetime(2026, 10, 5, 8, tzinfo=UTC)
C_NOV = datetime(2026, 11, 2, 8, tzinfo=UTC)
NIGHT = datetime(2026, 11, 5, 0, 17, tzinfo=UTC)  # premier passage du jeudi 5/11 (reset du 2/11 + 3 j)
MORNING = datetime(2026, 11, 5, 8, 17, tzinfo=UTC)  # premier passage après le changement de coupure (08:00)
STEP = timedelta(hours=config.COLLECT_INTERVAL_H)  # passage suivant de la grille (2 h)


@pytest.fixture(params=sorted(STORAGE_FACTORIES))
def storage(request, tmp_path):
    store = STORAGE_FACTORIES[request.param](tmp_path)
    try:
        yield store
    finally:
        store.close()


def _run(storage, started_at: datetime, *, gh: int | None = None, archived: bool = True) -> int:
    ref = f"archive-{started_at:%Y-%m}/run.jsonl.gz" if archived else None
    m = run_metrics(started_at, archive_ref=ref, gh_run_id=gh, gh_run_attempt=1 if gh else None)
    run_id = storage.begin_run(m)
    storage.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    storage.save_rankings(run_id, [RankingEntry(rank=1, tag=TAG_A, rating=3000)])
    return run_id


def _notes(storage, gh: int) -> dict:
    far = timedelta(days=400)
    run = next(r for r in storage.list_runs(NIGHT - far, NIGHT + far) if r.gh_run_id == gh)
    return run.notes or {}


def test_cutoffs_of_the_t26_example():
    assert config.season_purge_cutoff(NIGHT) == C_OCT  # saison de novembre < 3 j : octobre gardé
    assert config.season_purge_cutoff(MORNING) == C_NOV


def test_t26_example_two_purges_the_same_day(storage, capsys):
    """Le 5/11/2026 à 00:17 octobre est gardé ; à 08:17 la coupure change et octobre part d'un bloc ;
    entre les deux et après, la purge s'arrête sans rien écrire."""
    september = _run(storage, datetime(2026, 10, 4, 12, 17, tzinfo=UTC))
    october = _run(storage, datetime(2026, 10, 20, 12, 17, tzinfo=UTC))
    orphan = _run(storage, datetime(2026, 10, 25, 12, 17, tzinfo=UTC), archived=False)
    november = _run(storage, datetime(2026, 11, 3, 12, 17, tzinfo=UTC))
    old_sept = battle(september, at=C_OCT - timedelta(seconds=1))
    oct_1 = battle(october, at=datetime(2026, 10, 15, 20, tzinfo=UTC), tags=(TAG_A, TAG_D))
    oct_last = battle(october, at=C_NOV - timedelta(seconds=1))  # C − 1 s : supprimée à 08:17
    no_archive = battle(orphan, at=datetime(2026, 10, 25, 11, tzinfo=UTC))
    nov_first = battle(november, at=C_NOV, tags=(TAG_D, TAG_B) if TAG_D < TAG_B else (TAG_B, TAG_D))  # à C : gardée
    storage.upsert_battles([old_sept, oct_1, oct_last, no_archive, nov_first])

    # 00:17 : coupure 2026-10-05T08:00Z, seule la saison de septembre part
    _run(storage, NIGHT, gh=101)
    first = retention.run_retention(storage, NIGHT + timedelta(minutes=2), 101, 1)
    assert first.ran and first.traced and first.cutoff == C_OCT
    assert _notes(storage, 101)["retention"] == {"cutoff": "2026-10-05T08:00:00Z", "battles_deleted": 1,
                                                 "rankings_deleted": 1, "kept_no_archive": 0}
    left = storage.get_battles(b.battle_id for b in (old_sept, oct_1, oct_last, no_archive, nov_first))
    assert set(left) == {oct_1.battle_id, oct_last.battle_id, no_archive.battle_id, nov_first.battle_id}

    # 02:17 : même coupure, déjà appliquée aujourd'hui → rien
    _run(storage, NIGHT + STEP, gh=102)
    second = retention.run_retention(storage, NIGHT + STEP + timedelta(minutes=2), 102, 1)
    assert not second.ran and second.result is None
    assert "retention" not in _notes(storage, 102)

    # 08:17 : coupure 2026-11-02T08:00Z, toute la saison d'octobre part ; garde P1 sur l'orphelin
    _run(storage, MORNING, gh=103)
    third = retention.run_retention(storage, MORNING + timedelta(minutes=2), 103, 1)
    assert third.ran and third.cutoff == C_NOV
    assert _notes(storage, 103)["retention"] == {"cutoff": "2026-11-02T08:00:00Z", "battles_deleted": 2,
                                                 "rankings_deleted": 2, "kept_no_archive": 1}
    left = storage.get_battles(b.battle_id for b in (oct_1, oct_last, no_archive, nov_first))
    assert set(left) == {no_archive.battle_id, nov_first.battle_id}
    assert storage.previous_ranking_tags(november) == set()  # classements d'octobre supprimés
    assert storage.previous_ranking_tags(november + 1) == {TAG_A}  # novembre gardé
    retention.report(third)
    out = capsys.readouterr().out
    assert "::warning::M27 : 1 ligne(s) battles" in out

    # 10:17 : déjà fait à cette coupure ; collection_runs intactes (8 lignes)
    _run(storage, MORNING + STEP, gh=104)
    assert not retention.run_retention(storage, MORNING + STEP + timedelta(minutes=2), 104, 1).ran
    far = timedelta(days=400)
    assert len(storage.list_runs(NIGHT - far, NIGHT + far)) == 8

    # lendemain 00:17 : nouveau jour, la purge retourne (rien à supprimer hors garde)
    next_day = NIGHT + timedelta(days=1)
    _run(storage, next_day, gh=105)
    fourth = retention.run_retention(storage, next_day + timedelta(minutes=2), 105, 1)
    assert fourth.ran and (fourth.result.battles_deleted, fourth.result.rankings_deleted) == (0, 0)
    assert fourth.result.kept_no_archive == 1


def test_already_done_ignores_other_cutoffs():
    m = run_metrics(NIGHT, notes={"retention": {"cutoff": "2026-10-05T08:00:00Z"}})
    assert retention.already_done([m], C_OCT)
    assert not retention.already_done([m], C_NOV)
    assert not retention.already_done([run_metrics(NIGHT, notes={})], C_OCT)


def test_main_files_cli(tmp_path, capsys):
    data = tmp_path / "db"
    store = FileStorage(data)
    october = _run(store, datetime(2026, 10, 20, 12, 17, tzinfo=UTC))
    store.upsert_battles([battle(october, at=datetime(2026, 10, 15, 20, tzinfo=UTC))])
    _run(store, MORNING, gh=777)
    store.close()
    args = ["--storage", "files", "--data-dir", str(data), "--gh-run-id", "777", "--gh-run-attempt", "1"]
    assert retention.main(args, now=MORNING + timedelta(minutes=2)) == 0
    assert "battles supprimées=1" in capsys.readouterr().out
    assert retention.main(args, now=MORNING + timedelta(minutes=5)) == 0  # 2e exécution : rien, code 0
    assert "déjà appliquée" in capsys.readouterr().out
    store = FileStorage(data)
    assert _notes(store, 777)["retention"]["battles_deleted"] == 1


def test_main_without_matching_run_warns(tmp_path, capsys):
    args = ["--storage", "files", "--data-dir", str(tmp_path / "db"), "--gh-run-id", "5", "--gh-run-attempt", "1"]
    assert retention.main(args, now=MORNING) == 0
    assert "::warning::M27 : notes.retention non écrit" in capsys.readouterr().out


# --------------------------------------------------------------------------- collecte : observations < C


def _fixture_times() -> dict[int, datetime]:
    times = {}
    for path in sorted(FIXTURES.glob("battlelog_*.json")):
        tag = "#" + path.stem.split("_", 1)[1]
        for entry in json.loads(path.read_text(encoding="utf-8")):
            if classify_entry(entry) is None:
                row = normalize_battle(entry, tag, {}, None)
                times[row.battle_id] = row.battle_time
    return times


def test_collect_ignores_observations_before_cutoff(tmp_path, monkeypatch):
    """M27 : une observation retenue d'heure < C n'est ni insérée ni fusionnée ; comptée dans
    `notes.retention_skipped` et dans `retained_seen`. Une ligne à C exactement est gardée."""
    times = _fixture_times()
    cutoff = datetime(2026, 11, 10, 17, 5, 45, tzinfo=UTC)  # heure exacte d'un combat des fixtures
    assert cutoff in times.values()
    monkeypatch.setattr(config, "season_purge_cutoff", lambda now: cutoff)
    storage = FileStorage(tmp_path / "db")
    outcome, _ = collect_run(storage, tmp_path / "out")
    m = outcome.metrics
    kept = {i for i, t in times.items() if t >= cutoff}
    assert {b.battle_id for b in storage.all_battles()} == kept
    assert m.battles_new == len(kept) < len(times)
    assert m.retained_seen == 27  # inchangé : les observations ignorées restent comptées
    assert m.notes["retention_skipped"] > 0
    assert m.notes["retention_skipped"] + m.battles_new + m.battles_dup_intra_run == m.retained_seen


def test_collect_after_the_season_purge_skips_everything(tmp_path):
    """Calendrier réel : le 14/12/2026 à 09:17 la coupure est le 7/12 08:00, les combats du 10/11
    (saison de novembre, purgée) ne reviennent pas."""
    storage = FileStorage(tmp_path / "db")
    outcome, _ = collect_run(storage, tmp_path / "out", at=datetime(2026, 12, 14, 9, 17, 30, tzinfo=UTC))
    m = outcome.metrics
    assert m.battles_new == 0 and storage.all_battles() == []
    assert m.notes["retention_skipped"] == m.retained_seen == 27


def test_collect_records_zero_skipped(tmp_path):
    outcome, _ = collect_run(FileStorage(tmp_path / "db"), tmp_path / "out")
    assert outcome.metrics.notes["retention_skipped"] == 0


# --------------------------------------------------------------------------- qualité : jour figé


def test_quality_day_before_cutoff_writes_nothing(tmp_path, capsys):
    data = tmp_path / "db"
    args = ["--storage", "files", "--data-dir", str(data)]
    assert quality.main([*args, "--day", "2026-11-01"], now=MORNING) == 0
    assert "figée" in capsys.readouterr().out
    store = FileStorage(data)
    assert store.get_quality_daily(date(2026, 11, 1)) is None
    # D51 (1) : jour du reset (C = 02/11 08:00), commencé avant C : figé aussi
    assert quality.main([*args, "--day", "2026-11-02"], now=MORNING) == 0
    assert "figée" in capsys.readouterr().out
    assert FileStorage(data).get_quality_daily(date(2026, 11, 2)) is None
    assert quality.main([*args, "--day", "2026-11-03"], now=MORNING) == 0  # lendemain : recalculé
    assert FileStorage(data).get_quality_daily(date(2026, 11, 3)) is not None


@pytest.mark.parametrize(("day", "cutoff", "frozen"), [
    (date(2026, 11, 1), C_NOV, True),
    (date(2026, 11, 2), C_NOV, True),  # jour du reset : 00:00 < 08:00
    (date(2026, 11, 3), C_NOV, False),
    (date(2026, 11, 2), datetime(2026, 11, 2, tzinfo=UTC), False),  # coupure à 00:00 pile : jour gardé
    (date(2026, 11, 1), datetime(2026, 11, 2, tzinfo=UTC), True),
])
def test_frozen_day_starts_before_cutoff(day, cutoff, frozen):
    assert quality.is_frozen_day(day, cutoff) is frozen


# --------------------------------------------------------------------------- gel avant purge (L54, D62)
#
# Calendrier réel : la saison de novembre finit au reset du lundi 2026-12-07 08:00 UTC ; avec
# SEASON_PURGE_GRACE_DAYS = 3, la coupure passe au 2026-12-07T08:00Z le jeudi 2026-12-10 à 08:00 et le
# premier passage qui suit (08:17 sur la grille de 2 h) purge la saison. Les derniers jours de la saison
# (le 6 et le jour du reset, le 7) doivent avoir leurs lignes `card_daily_stats` / `card_daily_totals`
# (M41) et `quality_daily` (M26) calculées sur des combats complets, puis figées, avant cette purge.
#
# Simulation (stockage fichiers, horloge injectée, aucune fonction remplacée) : un passage `ok` à chaque
# créneau de COLLECT_CRON du 4/12 00:17 au 11/12 10:17 (sauf un créneau manqué selon le cas), un combat
# par heure vu au premier passage qui suit, deux combats tardifs (joueurs peu actifs) vus deux jours plus
# tard ; chaque passage enchaîne collecte (combats < C ignorés, M27), `tracker.quality` (`main`) et
# `tracker.retention` ; `tracker.analyze` (`run_collect`) tourne chaque jour à 03:50 (site-data.yml).

RESET_DEC = datetime(2026, 12, 7, 8, tzinfo=UTC)
PURGE_AT = datetime(2026, 12, 10, 8, tzinfo=UTC)
SIM_START = datetime(2026, 12, 4, 0, 17, tzinfo=UTC)
SIM_END = datetime(2026, 12, 11, 10, 17, tzinfo=UTC)
LAST_DAYS = (date(2026, 12, 6), date(2026, 12, 7))  # derniers jours de la saison de novembre
# combats tardifs : (heure du combat, passage qui le voit)
LATE = ((datetime(2026, 12, 6, 22, 30, tzinfo=UTC), datetime(2026, 12, 8, 14, 17, tzinfo=UTC)),
        (datetime(2026, 12, 7, 7, 30, tzinfo=UTC), datetime(2026, 12, 9, 12, 17, tzinfo=UTC)))


def _sim_battles():
    """Un combat par heure du 3/12 au 11/12 (paires toutes distinctes : aucun quasi-doublon), plus LATE."""
    from test_analyze_daily import DECK_1, DECK_2, mk, tag

    out = []
    t, n = datetime(2026, 12, 3, 23, 30, tzinfo=UTC), 0
    late_times = {b for b, _ in LATE}
    while t < SIM_END:
        if t not in late_times:
            out.append((t, None, mk(t, (tag(2 * n + 1), 10 + n % 80, DECK_1), (tag(2 * n + 2), 600, DECK_2))))
            n += 1
        t += timedelta(hours=1)
    for k, (t, seen_at) in enumerate(LATE):
        out.append((t, seen_at, mk(t, (tag(10_000 + 2 * k), 20, DECK_2), (tag(10_001 + 2 * k), 700, DECK_1),
                                   False)))
    return out


ANALYZE_DAYS = tuple(range(5, 12))  # analyse quotidienne à 03:50, du 5/12 au 11/12


def _simulate(tmp_path, missed: frozenset[datetime], analyze_days: tuple[int, ...] = ANALYZE_DAYS):
    from test_quality_daily import run as quality_run

    data = tmp_path / "db"
    battles = _sim_battles()
    slots = []
    t = SIM_START
    while t <= SIM_END:
        slots.append(t)
        t += timedelta(hours=config.COLLECT_INTERVAL_H)
    assert set(missed) <= set(slots)
    passes = [s for s in slots if s not in missed]
    # 1er passage dont le départ suit l'heure du combat (ou passage imposé pour un combat tardif)
    seen_at = {b.battle_id: forced or next(p for p in passes if p > t) for t, forced, b in battles}
    analyze_times = [datetime(2026, 12, d, 3, 50, tzinfo=UTC) for d in analyze_days]
    events = sorted([(p, "pass") for p in passes] + [(a, "analyze") for a in analyze_times])
    before_purge = None
    purge_run = None
    deferred_runs = []
    for at, kind in events:
        store = FileStorage(data)
        if kind == "analyze":
            analyze.run_collect(store, at)
            store.close()
            continue
        state_before = _frozen_rows(store)
        cutoff = season_cutoff.effective_cutoff(store, at).effective  # coupure effective C (garde de gel)
        m = replace(quality_run(at + timedelta(minutes=1)), archive_ref=f"archive-{at:%Y-%m}/run.jsonl.gz",
                    gh_run_id=int(at.strftime("%m%d%H")), gh_run_attempt=1)
        run_id = store.begin_run(m)
        store.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
        rows = [b for _, _, b in battles if seen_at[b.battle_id] == at and b.battle_time >= cutoff]  # M27
        for b in rows:
            b.first_run_id = run_id
        store.upsert_battles(rows)
        store.close()
        assert quality.main(["--storage", "files", "--data-dir", str(data)], now=at + timedelta(minutes=4)) == 0
        store = FileStorage(data)
        outcome = retention.run_retention(store, at + timedelta(minutes=5), m.gh_run_id, 1)
        if outcome.ran and outcome.cutoff == RESET_DEC and outcome.result.battles_deleted:
            purge_run, before_purge = at, state_before  # état juste avant le passage qui purge
        if outcome.deferred:
            deferred_runs.append(at)
        store.close()
    return battles, seen_at, before_purge, purge_run, deferred_runs


def _frozen_rows(store):
    stats, totals = store.get_card_daily(LAST_DAYS[0], LAST_DAYS[-1] + timedelta(days=1))
    quality_rows = {d: store.get_quality_daily(d) for d in LAST_DAYS}
    return stats, totals, quality_rows


def _strip(rows):
    """Lignes comparables : sans `computed_at`, jour en texte (le stockage fichiers rend des chaînes)."""
    out = [{k: str(v) if k == "day" else v for k, v in r.items() if k != "computed_at"} for r in rows]
    return sorted(out, key=lambda r: json.dumps(r, sort_keys=True, default=str))


@pytest.mark.parametrize("missed", [
    frozenset(),
    frozenset({datetime(2026, 12, 7, 8, 17, tzinfo=UTC)}),  # passage manqué juste après le reset
    frozenset({datetime(2026, 12, 10, 2, 17, tzinfo=UTC)}),  # celui qui clôt le 9/12 avant 03:50
    frozenset({datetime(2026, 12, 10, 8, 17, tzinfo=UTC)}),  # 1er après le changement de coupure
], ids=["nominal", "missed-0817-after-reset", "missed-0217-purge-day", "missed-0817-purge-day"])
def test_last_season_days_frozen_before_purge(tmp_path, missed):
    assert config.SEASON_PURGE_GRACE_DAYS == 3 and config.season_of(PURGE_AT)[0] == RESET_DEC
    assert config.season_purge_cutoff(PURGE_AT - timedelta(microseconds=1)) == C_NOV
    assert config.season_purge_cutoff(PURGE_AT) == RESET_DEC
    battles, seen_at, before, purge_run, deferred = _simulate(tmp_path, missed)
    store = FileStorage(tmp_path / "db")

    # la purge a bien eu lieu, au premier passage après 08:00 le 10/12 ; si le passage de 02:17 du 10 est
    # manqué, l'analyse de 03:50 a D = 08/12 < d_R + 2 : garde de gel (§9.2 (a)), purge différée jusqu'au
    # premier passage qui suit l'analyse du 11 (D = 10/12), à 04:17
    if datetime(2026, 12, 10, 2, 17, tzinfo=UTC) in missed:
        expected_purge = datetime(2026, 12, 11, 4, 17, tzinfo=UTC)
        assert deferred == [datetime(2026, 12, 10, h, 17, tzinfo=UTC) for h in range(8, 24, 2)] + [
            datetime(2026, 12, 11, h, 17, tzinfo=UTC) for h in (0, 2)]
    elif datetime(2026, 12, 10, 8, 17, tzinfo=UTC) in missed:
        expected_purge = datetime(2026, 12, 10, 10, 17, tzinfo=UTC)
    else:
        expected_purge = datetime(2026, 12, 10, 8, 17, tzinfo=UTC)
    if expected_purge.date() == PURGE_AT.date():
        assert deferred == []
    assert purge_run == expected_purge
    assert min(b.battle_time for b in store.all_battles()) >= RESET_DEC

    # M41 : lignes des derniers jours = calcul sur tous leurs combats (combats tardifs compris), figées
    stats, totals, quality_rows = _frozen_rows(store)
    days = set(LAST_DAYS)
    truth_battles = [b for t, _, b in battles if t.date() in days]
    t_stats, t_totals = analyze.daily_rows(analyze.compute_daily(truth_battles), config.config_hash(), RESET_DEC)
    assert _strip(stats) == _strip(t_stats) and _strip(totals) == _strip(t_totals)
    assert {(r["season_id"], str(r["day"])) for r in totals} == {
        ("2026-11", "2026-12-06"), ("2026-11", "2026-12-07"), ("2026-12", "2026-12-07")}
    assert (stats, totals) == before[:2]  # rien n'a bougé depuis le passage qui précède la purge

    # M26 : lignes `quality_daily` des derniers jours calculées avant la purge, puis inchangées
    assert quality_rows == before[2]
    for d in LAST_DAYS:
        row = quality_rows[d]
        assert row is not None and row["is_valid"] is True, (d, row and row["reasons"])
        seen_by_end_of_next_day = [b for t, _, b in battles
                                   if t.date() == d and seen_at[b.battle_id] < analyze.day_start(d + timedelta(days=2))]
        assert row["battles_by_battle_day"] == len(seen_by_end_of_next_day)
    assert quality_rows[RESET_DEC.date()]["runs_ok"] == config.COLLECT_SLOTS_PER_DAY - len(
        [m for m in missed if m.date() == RESET_DEC.date()])

    # après la purge, un recalcul explicite du 7 est refusé (jour figé), la ligne reste la même
    assert quality.main(["--storage", "files", "--data-dir", str(tmp_path / "db"), "--day", "2026-12-07"],
                        now=SIM_END + timedelta(minutes=30)) == 0
    assert FileStorage(tmp_path / "db").get_quality_daily(RESET_DEC.date()) == quality_rows[RESET_DEC.date()]


def test_new_scenario_days_of_the_reset_exact_and_frozen_without_analyses_8_to_10(tmp_path):
    """Garde de gel (M27, D65 (1)) : `analyze` ne tourne pas les 8, 9 et 10/12 (dernière analyse le 7 à
    03:50, D = 06/12). La purge est différée à chaque passage à partir du 10 à 08:17 ; l'analyse du 11 à
    03:50 (D = 10/12 ≥ d_R + 2) lève la garde et refait le dernier recalcul du jour du reset (la fenêtre
    08…10 ne le contient pas : rattrapage `recompute_days(pending_reset=d_R)`) ; le passage de 04:17
    purge novembre. Les deux lignes de saison du 7/12 sont alors exactes (combat tardif de 07:30 vu le
    9 compris) et figées : une analyse ultérieure ne les réécrit plus, `quality_daily` non plus."""
    battles, seen_at, before, purge_run, deferred = _simulate(tmp_path, frozenset(), analyze_days=(5, 6, 7, 11))
    assert purge_run == datetime(2026, 12, 11, 4, 17, tzinfo=UTC)
    assert deferred == [datetime(2026, 12, 10, h, 17, tzinfo=UTC) for h in range(8, 24, 2)] + [
        datetime(2026, 12, 11, h, 17, tzinfo=UTC) for h in (0, 2)]
    store = FileStorage(tmp_path / "db")
    assert min(b.battle_time for b in store.all_battles()) >= RESET_DEC
    reset = RESET_DEC.date()

    def rows_of(day):
        return store.get_card_daily(day, day + timedelta(days=1))

    stats, totals = rows_of(reset)
    truth = [b for t, _, b in battles if t.date() == reset]
    t_stats, t_totals = analyze.daily_rows(analyze.compute_daily(truth), config.config_hash(), RESET_DEC)
    assert _strip(stats) == _strip(t_stats) and _strip(totals) == _strip(t_totals)
    assert {r["season_id"] for r in totals} == {"2026-11", "2026-12"}
    # (d) computed_at = celui de la dernière analyse antérieure à la purge (11/12 03:50)
    last_analysis = datetime(2026, 12, 11, 3, 50, tzinfo=UTC)
    assert {r["computed_at"] for r in stats + totals} == {last_analysis.isoformat()}
    b_stats = [r for r in before[0] if r["day"] == reset.isoformat()]
    b_totals = [r for r in before[1] if r["day"] == reset.isoformat()]
    assert (stats, totals) == (b_stats, b_totals)

    # figés après purge : une nouvelle analyse (D = 10/12) ne réécrit pas le 7, quality.main non plus
    q_reset = store.get_quality_daily(reset)
    later = SIM_END + timedelta(minutes=30)
    summary = analyze.run_collect(store, later)
    assert reset.isoformat() not in summary["days"]
    assert rows_of(reset) == (stats, totals)
    assert quality.main(["--storage", "files", "--data-dir", str(tmp_path / "db"), "--day", "2026-12-07"],
                        now=later) == 0
    assert FileStorage(tmp_path / "db").get_quality_daily(reset) == q_reset

    # le 6/12 suit la règle ordinaire de M41 : figé à son calcul de D = 06/12 (analyse du 7, avant le
    # combat tardif du 6 vu le 8) ; la garde ne protège que le jour du reset
    d6 = date(2026, 12, 6)
    seen_by_analysis = [b for t, _, b in battles if t.date() == d6 and seen_at[b.battle_id] < datetime(
        2026, 12, 7, 3, 50, tzinfo=UTC)]
    e_stats, e_totals = analyze.daily_rows(analyze.compute_daily(seen_by_analysis), config.config_hash(), RESET_DEC)
    stats6, totals6 = rows_of(d6)
    assert _strip(stats6) == _strip(e_stats) and _strip(totals6) == _strip(e_totals)


# --------------------------------------------------------------------------- garde de gel, cas (a) à (d) de §9.2

NOV_SEASON, DEC_SEASON = "2026-11", "2026-12"
AT_0817 = datetime(2026, 12, 10, 8, 17, tzinfo=UTC)


def _totals(store, season: str, day: date) -> None:
    """Une ligne `card_daily_totals` (et une `card_daily_stats`) de `season` pour `day`, comme si
    `tracker.analyze` l'avait écrite (le jour d'une telle ligne est ≤ au `D` de l'analyse)."""
    from test_storage_contract import _card_rows

    stats, totals = _card_rows(day)
    for r in stats + totals:
        r["season_id"] = season
    old_stats, old_totals = store.get_card_daily(day, day + timedelta(days=1))

    def keep(rows):  # lignes des autres saisons du jour, relues au format JSON
        return [{**r, "day": date.fromisoformat(str(r["day"])),
                 "computed_at": datetime.fromisoformat(str(r["computed_at"]))}
                for r in rows if r["season_id"] != season]

    store.upsert_card_daily([day], keep(old_stats) + stats, keep(old_totals) + totals)


def _november_world(store):
    """Un passage et un combat archivés de novembre, un combat de décembre."""
    nov = _run(store, datetime(2026, 11, 20, 12, 17, tzinfo=UTC))
    dec = _run(store, datetime(2026, 12, 8, 12, 17, tzinfo=UTC))
    nov_b = battle(nov, at=datetime(2026, 11, 20, 12, tzinfo=UTC))
    dec_b = battle(dec, at=datetime(2026, 12, 8, 12, tzinfo=UTC), tags=(TAG_A, TAG_D))
    store.upsert_battles([nov_b, dec_b])
    return nov_b, dec_b


def test_freeze_guard_case_a_deferred(storage, capsys):
    """(a) dernière analyse avec D = 08/12 : à 08:17 le 10, C_cal = 07/12 08:00 mais C = 02/11 08:00 ;
    0 suppression, `::warning::M27 purge différée` à chaque passage, trace `deferred` une fois par jour."""
    nov_b, dec_b = _november_world(storage)
    _totals(storage, NOV_SEASON, date(2026, 12, 6))
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    _totals(storage, DEC_SEASON, date(2026, 12, 8))  # analyse du 9 ou du 10 avec D = 08/12
    state = season_cutoff.effective_cutoff(storage, AT_0817)
    assert (state.calendar, state.effective, state.deferred) == (RESET_DEC, C_NOV, True)
    assert state.guard_day == date(2026, 12, 9)

    _run(storage, datetime(2026, 12, 10, 0, 17, tzinfo=UTC), gh=200)  # 00:17 : purge du jour à C_NOV
    night = retention.run_retention(storage, datetime(2026, 12, 10, 0, 19, tzinfo=UTC), 200, 1)
    assert night.ran and not night.deferred and night.cutoff == C_NOV
    assert "deferred" not in _notes(storage, 200)["retention"]

    _run(storage, AT_0817, gh=201)
    first = retention.run_retention(storage, AT_0817 + timedelta(minutes=2), 201, 1)
    assert first.ran and first.deferred and first.cutoff == C_NOV
    assert _notes(storage, 201)["retention"] == {
        "cutoff": "2026-11-02T08:00:00Z", "battles_deleted": 0, "rankings_deleted": 0, "kept_no_archive": 0,
        "deferred": "freeze", "cutoff_calendar": "2026-12-07T08:00:00Z"}
    retention.report(first)
    assert "::warning::M27 purge différée" in capsys.readouterr().out

    _run(storage, AT_0817 + STEP, gh=202)  # 10:17 : déjà tracé aujourd'hui, avertissement quand même
    second = retention.run_retention(storage, AT_0817 + STEP + timedelta(minutes=2), 202, 1)
    assert not second.ran and second.deferred
    assert "retention" not in _notes(storage, 202)
    retention.report(second)
    assert "::warning::M27 purge différée" in capsys.readouterr().out
    assert set(storage.get_battles([nov_b.battle_id, dec_b.battle_id])) == {nov_b.battle_id, dec_b.battle_id}

    # le lendemain, toujours différée : une nouvelle trace (une par jour UTC)
    _run(storage, datetime(2026, 12, 11, 0, 17, tzinfo=UTC), gh=203)
    third = retention.run_retention(storage, datetime(2026, 12, 11, 0, 19, tzinfo=UTC), 203, 1)
    assert third.ran and third.deferred and _notes(storage, 203)["retention"]["deferred"] == "freeze"

    # le jour figé de quality_daily suit C : le 07/12 n'est pas figé tant que la purge est différée
    assert not quality.is_frozen_day(RESET_DEC.date(), state.effective)


def test_freeze_guard_case_a_collect_still_inserts_old_season(tmp_path):
    """(a), collecte : purge différée, une observation de la saison de novembre est encore insérée
    (les combats des fixtures datent du 10/11 ; sans garde, ils seraient ignorés à 10:17 le 10/12)."""
    storage = FileStorage(tmp_path / "db")
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    at = datetime(2026, 12, 10, 10, 17, 30, tzinfo=UTC)
    assert season_cutoff.effective_cutoff(storage, at).effective == C_NOV
    outcome, _ = collect_run(storage, tmp_path / "out", at=at)
    assert outcome.metrics.notes["retention_skipped"] == 0
    assert outcome.metrics.battles_new == len(storage.all_battles()) > 0


def test_freeze_guard_case_b_lifted_then_purge(storage, capsys):
    """(b) une analyse avec D = 09/12 lève la garde : le passage suivant purge novembre, y compris le
    même jour qu'une trace différée (« déjà fait » ne la confond pas avec la purge à la nouvelle coupure)."""
    nov_b, dec_b = _november_world(storage)
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    _run(storage, AT_0817, gh=301)
    assert retention.run_retention(storage, AT_0817 + timedelta(minutes=2), 301, 1).deferred
    _totals(storage, DEC_SEASON, date(2026, 12, 9))  # analyse relancée à la main, D = 09/12
    _run(storage, AT_0817 + STEP, gh=302)
    after = retention.run_retention(storage, AT_0817 + STEP + timedelta(minutes=2), 302, 1)
    assert after.ran and not after.deferred and after.cutoff == RESET_DEC
    assert _notes(storage, 302)["retention"] == {"cutoff": "2026-12-07T08:00:00Z", "battles_deleted": 1,
                                                 "rankings_deleted": 1, "kept_no_archive": 0}
    assert set(storage.get_battles([nov_b.battle_id, dec_b.battle_id])) == {dec_b.battle_id}
    retention.report(after)
    assert "purge différée" not in capsys.readouterr().out
    _run(storage, AT_0817 + 2 * STEP, gh=303)  # puis déjà fait à cette coupure
    assert not retention.run_retention(storage, AT_0817 + 2 * STEP + timedelta(minutes=2), 303, 1).ran


def test_freeze_guard_case_c_no_old_season_rows(storage):
    """(c) sans aucune ligne `2026-11` dans `card_daily_totals`, la purge a lieu à 08:17 le 10/12, même
    sans aucune analyse (ou avec seulement des lignes de décembre)."""
    nov_b, dec_b = _november_world(storage)
    _totals(storage, DEC_SEASON, date(2026, 12, 8))
    _run(storage, AT_0817, gh=401)
    out = retention.run_retention(storage, AT_0817 + timedelta(minutes=2), 401, 1)
    assert out.ran and not out.deferred and out.cutoff == RESET_DEC
    assert set(storage.get_battles([nov_b.battle_id, dec_b.battle_id])) == {dec_b.battle_id}


def test_freeze_guard_only_after_grace(storage):
    """Avant le 10/12 08:00 (délai de grâce) la garde n'a pas d'effet : C = C_cal = 02/11 ; le 10 à
    07:59:59 aussi ; à 08:00 la garde s'applique."""
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    for t in (datetime(2026, 12, 8, 12, tzinfo=UTC), PURGE_AT - timedelta(seconds=1)):
        state = season_cutoff.effective_cutoff(storage, t)
        assert (state.effective, state.deferred) == (C_NOV, False)
    assert season_cutoff.effective_cutoff(storage, PURGE_AT).deferred


@pytest.mark.parametrize(("prev", "last", "expected"), [
    (False, None, RESET_DEC),
    (True, None, C_NOV),
    (True, date(2026, 12, 8), C_NOV),
    (True, date(2026, 12, 9), RESET_DEC),  # D ≥ d_R + CARD_STATS_RECOMPUTE_DAYS
    (True, date(2026, 12, 20), RESET_DEC),
])
def test_resolve_pure(prev, last, expected):
    state = season_cutoff.resolve(AT_0817, prev, last)
    assert state.effective == expected and state.calendar == RESET_DEC
    assert state.deferred is (expected != RESET_DEC)
    assert state.reset_day == RESET_DEC.date()
    assert state.guard_day == RESET_DEC.date() + timedelta(days=config.CARD_STATS_RECOMPUTE_DAYS)


def test_resolve_refuses_naive():
    with pytest.raises(ValueError):
        season_cutoff.resolve(AT_0817.replace(tzinfo=None), False, None)


def test_season_id_matches_analyze():
    for t in (C_OCT, C_NOV, RESET_DEC, datetime(2027, 1, 4, 8, tzinfo=UTC)):
        assert season_cutoff.season_id(t) == analyze.season_id_of(t)
    assert season_cutoff.previous_season_start(RESET_DEC) == C_NOV


def test_pending_reset_day():
    pending = season_cutoff.resolve(datetime(2026, 12, 11, 3, 50, tzinfo=UTC), True, date(2026, 12, 8))
    assert season_cutoff.pending_reset_day(pending, datetime(2026, 12, 11, 3, 50, tzinfo=UTC)) == RESET_DEC.date()
    grace = season_cutoff.resolve(datetime(2026, 12, 9, 3, 50, tzinfo=UTC), True, None)
    assert season_cutoff.pending_reset_day(grace, datetime(2026, 12, 9, 3, 50, tzinfo=UTC)) == RESET_DEC.date()
    lifted = season_cutoff.resolve(AT_0817, True, date(2026, 12, 9))
    assert season_cutoff.pending_reset_day(lifted, AT_0817) is None
    monday_night = datetime(2026, 12, 7, 3, 50, tzinfo=UTC)  # avant le reset : novembre en cours
    assert season_cutoff.pending_reset_day(season_cutoff.resolve(monday_night, False, None), monday_night) is None


@pytest.mark.parametrize(("reference", "pending", "expected"), [
    (date(2026, 12, 9), None, [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)]),
    (date(2026, 12, 10), None, [date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)]),
    (date(2026, 12, 10), date(2026, 12, 7),
     [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)]),
    (date(2026, 12, 8), date(2026, 12, 7), [date(2026, 12, 6), date(2026, 12, 7), date(2026, 12, 8)]),
])
def test_recompute_days_catch_up_reset_day(reference, pending, expected):
    assert analyze.recompute_days(reference, C_NOV, pending_reset=pending) == expected


def test_already_done_deferred_states():
    deferred = run_metrics(AT_0817, notes={"retention": {"cutoff": "2026-11-02T08:00:00Z", "deferred": "freeze",
                                                         "cutoff_calendar": "2026-12-07T08:00:00Z"}})
    plain = run_metrics(AT_0817, notes={"retention": {"cutoff": "2026-11-02T08:00:00Z"}})
    assert retention.already_done([deferred], C_NOV, RESET_DEC)
    assert not retention.already_done([plain], C_NOV, RESET_DEC)  # purge de 00:17 : le report reste à tracer
    assert not retention.already_done([deferred], C_NOV)  # une trace différée n'est pas la purge non différée
    assert not retention.already_done([deferred], RESET_DEC)  # garde levée : la purge à la nouvelle coupure tourne


# --------------------------------------------------------------------------- garde de bilan de saison (M59, T65)
#
# ARCHITECTURE §5.5, GDD M27 / M59, critère « Garde » de §10 bis.7 et cas « Garde » de §10 bis.5 :
# saison `2026-12` (reset suivant le lundi 2027-01-04 08:00, C_cal = 2027-01-04T08:00Z le jeudi 07/01 à
# 08:00) ; garde de gel levée par l'analyse du 2027-01-07 03:50 (D = 06/01 = d_R + 2).

JAN_SEASON = "2027-01"
RESET_JAN = datetime(2027, 1, 4, 8, tzinfo=UTC)
AT_JAN_0817 = datetime(2027, 1, 7, 8, 17, tzinfo=UTC)  # cas « Garde » de §10 bis.5


class _CountingStorage:
    """Délègue au stockage réel et compte les lectures de `season_summary`."""

    def __init__(self, inner):
        self._inner = inner
        self.summary_reads: list[str] = []

    def get_season_summary(self, season_id):
        self.summary_reads.append(season_id)
        return self._inner.get_season_summary(season_id)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _witness(store, season: str = DEC_SEASON) -> None:
    from test_storage_contract import season_summary

    store.upsert_season_summary(season_summary(season_id=season))


def _december_world(store):
    """Un passage archivé et un orphelin (sans `archive_ref`) de décembre, un passage de janvier, un
    combat chacun ; lignes `card_daily_totals` de `2026-12` (gel actif) et de `2027-01` au 06/01 (analyse
    du 07/01 03:50 : garde de gel levée)."""
    dec = _run(store, datetime(2026, 12, 20, 12, 17, tzinfo=UTC))
    orphan = _run(store, datetime(2026, 12, 21, 12, 17, tzinfo=UTC), archived=False)
    jan = _run(store, datetime(2027, 1, 5, 12, 17, tzinfo=UTC))
    dec_b = battle(dec, at=datetime(2026, 12, 20, 12, tzinfo=UTC))
    orphan_b = battle(orphan, at=datetime(2026, 12, 21, 11, tzinfo=UTC), tags=(TAG_A, TAG_D))
    jan_b = battle(jan, at=datetime(2027, 1, 5, 12, tzinfo=UTC), tags=tuple(sorted((TAG_B, TAG_D))))
    store.upsert_battles([dec_b, orphan_b, jan_b])
    _totals(store, DEC_SEASON, date(2027, 1, 4))
    return dec_b, orphan_b, jan_b


@pytest.mark.parametrize(("now", "prev", "last", "summary", "effective", "reason"), [
    # 2026-12 gardée : gel levé, pas de témoin → report « season_summary » ; témoin → purge
    (AT_JAN_0817, True, date(2027, 1, 6), False, RESET_DEC, "season_summary"),
    (AT_JAN_0817, True, date(2027, 1, 6), None, RESET_DEC, "season_summary"),  # non lu = absent (P1)
    (AT_JAN_0817, True, date(2027, 1, 6), True, RESET_JAN, None),
    (AT_JAN_0817, False, None, False, RESET_DEC, "season_summary"),  # sans agrégats : seule la garde de bilan
    (AT_JAN_0817, False, None, True, RESET_JAN, None),
    # garde de gel active : prioritaire, avec ou sans témoin
    (AT_JAN_0817, True, date(2027, 1, 5), False, RESET_DEC, "freeze"),
    (AT_JAN_0817, True, None, True, RESET_DEC, "freeze"),
    # délai de grâce : aucune garde
    (datetime(2027, 1, 7, 7, 59, 59, tzinfo=UTC), True, date(2027, 1, 6), False, RESET_DEC, None),
    # 2026-11 hors garde (D139) : purge du 10/12 08:17 sans témoin
    (AT_0817, True, date(2026, 12, 9), False, RESET_DEC, None),
    (AT_0817, False, None, None, RESET_DEC, None),
    (AT_0817, True, date(2026, 12, 8), False, C_NOV, "freeze"),
])
def test_resolve_season_summary_guard(now, prev, last, summary, effective, reason):
    state = season_cutoff.resolve(now, prev, last, summary)
    assert (state.effective, state.reason, state.deferred) == (effective, reason, reason is not None)
    assert state.deferred is (state.effective != state.calendar)


def test_summary_guard_from_is_a_string_comparison():
    assert config.SEASON_SUMMARY_GUARD_FROM == "2026-12"
    assert not season_cutoff.summary_guarded("2026-11")
    assert season_cutoff.summary_guarded("2026-12") and season_cutoff.summary_guarded("2027-01")


def test_effective_cutoff_reads_season_summary_only_in_guard_period(storage):
    """Aucune lecture de `season_summary` hors période de garde : délai de grâce, saison hors garde
    (`2026-11`), garde de gel active ; une seule lecture par clé primaire quand elle s'applique."""
    counting = _CountingStorage(storage)
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    _totals(storage, DEC_SEASON, date(2026, 12, 9))
    _totals(storage, DEC_SEASON, date(2027, 1, 4))
    for t in (datetime(2026, 12, 9, 12, tzinfo=UTC), AT_0817, datetime(2026, 12, 20, 8, 17, tzinfo=UTC),
              datetime(2027, 1, 7, 7, 59, 59, tzinfo=UTC)):
        season_cutoff.effective_cutoff(counting, t)
    assert counting.summary_reads == []
    _totals(storage, JAN_SEASON, date(2027, 1, 5))  # gel actif (D = 05/01) : garde de bilan non évaluée
    assert season_cutoff.effective_cutoff(counting, AT_JAN_0817).reason == "freeze"
    assert counting.summary_reads == []
    _totals(storage, JAN_SEASON, date(2027, 1, 6))
    assert season_cutoff.effective_cutoff(counting, AT_JAN_0817).reason == "season_summary"
    assert counting.summary_reads == [DEC_SEASON]


def test_season_summary_guard_case_of_10bis5(storage, capsys):
    """Cas « Garde » (§10 bis.5) : à 2027-01-07T08:17Z, gel levé (D = 06/01), bilan absent → `C` reste
    2026-12-07T08:00Z, `deferred = "season_summary"`, avertissement à chaque passage, trace une fois par
    jour ; le 08/01 toujours différée ; dès le témoin écrit, le passage suivant purge `2026-12` (garde P1
    `archive_ref` inchangée : l'orphelin reste)."""
    dec_b, orphan_b, jan_b = _december_world(storage)
    _totals(storage, JAN_SEASON, date(2027, 1, 6))
    ids = [dec_b.battle_id, orphan_b.battle_id, jan_b.battle_id]

    _run(storage, datetime(2027, 1, 7, 0, 17, tzinfo=UTC), gh=500)  # délai de grâce : purge à C_cal = C
    night = retention.run_retention(storage, datetime(2027, 1, 7, 0, 19, tzinfo=UTC), 500, 1)
    assert night.ran and not night.deferred and night.cutoff == RESET_DEC
    assert "deferred" not in _notes(storage, 500)["retention"]

    _run(storage, AT_JAN_0817, gh=501)
    first = retention.run_retention(storage, AT_JAN_0817 + timedelta(minutes=2), 501, 1)
    assert first.ran and first.deferred and first.cutoff == RESET_DEC
    assert first.state.reason == "season_summary" and first.state.calendar == RESET_JAN
    assert _notes(storage, 501)["retention"] == {
        "cutoff": "2026-12-07T08:00:00Z", "battles_deleted": 0, "rankings_deleted": 0, "kept_no_archive": 0,
        "deferred": "season_summary", "cutoff_calendar": "2027-01-04T08:00:00Z"}
    retention.report(first)
    out = capsys.readouterr().out
    assert "::warning::M27 purge différée : bilan de saison 2026-12 non validé" in out
    assert "garde de gel" not in out

    _run(storage, AT_JAN_0817 + STEP, gh=502)  # 10:17 : déjà tracé, avertissement quand même
    second = retention.run_retention(storage, AT_JAN_0817 + STEP + timedelta(minutes=2), 502, 1)
    assert not second.ran and second.deferred and second.state.reason == "season_summary"
    assert "retention" not in _notes(storage, 502)
    retention.report(second)
    assert "::warning::M27 purge différée : bilan de saison 2026-12 non validé" in capsys.readouterr().out
    assert set(storage.get_battles(ids)) == set(ids)

    # 08/01 : l'analyse de 03:50 réessaie le bilan (en échec) ; toujours différée, nouvelle trace du jour
    _totals(storage, JAN_SEASON, date(2027, 1, 7))
    _run(storage, datetime(2027, 1, 8, 0, 17, tzinfo=UTC), gh=503)
    third = retention.run_retention(storage, datetime(2027, 1, 8, 0, 19, tzinfo=UTC), 503, 1)
    assert third.ran and third.deferred and _notes(storage, 503)["retention"]["deferred"] == "season_summary"
    pending = season_cutoff.pending_reset_day(third.state, datetime(2027, 1, 8, 0, 19, tzinfo=UTC))
    assert pending == RESET_JAN.date()  # effets de bord identiques à un report « freeze »
    assert not quality.is_frozen_day(RESET_JAN.date(), third.state.effective)

    # témoin écrit (bilan validé) : le passage suivant purge 2026-12 ; l'orphelin reste (garde P1)
    _witness(storage)
    _run(storage, datetime(2027, 1, 8, 4, 17, tzinfo=UTC), gh=504)
    after = retention.run_retention(storage, datetime(2027, 1, 8, 4, 19, tzinfo=UTC), 504, 1)
    assert after.ran and not after.deferred and after.cutoff == RESET_JAN
    assert _notes(storage, 504)["retention"] == {"cutoff": "2027-01-04T08:00:00Z", "battles_deleted": 1,
                                                 "rankings_deleted": 2, "kept_no_archive": 1}
    assert set(storage.get_battles(ids)) == {orphan_b.battle_id, jan_b.battle_id}
    retention.report(after)
    out = capsys.readouterr().out
    assert "purge différée" not in out and "::warning::M27 : 1 ligne(s) battles" in out
    _run(storage, datetime(2027, 1, 8, 6, 17, tzinfo=UTC), gh=505)  # puis déjà fait à cette coupure
    assert not retention.run_retention(storage, datetime(2027, 1, 8, 6, 19, tzinfo=UTC), 505, 1).ran


def test_season_summary_guard_freeze_first_then_summary_same_day(storage, capsys):
    """Gel actif et bilan absent → `deferred = "freeze"` ; gel levé le même jour, bilan toujours absent →
    nouvelle trace `"season_summary"` (`already_done` compare la raison) ; un témoin présent pendant le
    gel ne lève pas la garde de gel."""
    dec_b, orphan_b, jan_b = _december_world(storage)
    _totals(storage, JAN_SEASON, date(2027, 1, 5))  # analyse avec D = 05/01 seulement
    _run(storage, AT_JAN_0817, gh=601)
    first = retention.run_retention(storage, AT_JAN_0817 + timedelta(minutes=2), 601, 1)
    assert first.ran and first.state.reason == "freeze" and first.cutoff == RESET_DEC
    assert _notes(storage, 601)["retention"]["deferred"] == "freeze"
    retention.report(first)
    out = capsys.readouterr().out
    assert "::warning::M27 purge différée (garde de gel)" in out and "bilan de saison" not in out

    _totals(storage, JAN_SEASON, date(2027, 1, 6))  # analyse relancée à la main : gel levé
    _run(storage, AT_JAN_0817 + STEP, gh=602)
    second = retention.run_retention(storage, AT_JAN_0817 + STEP + timedelta(minutes=2), 602, 1)
    assert second.ran and second.state.reason == "season_summary" and second.cutoff == RESET_DEC
    assert _notes(storage, 602)["retention"]["deferred"] == "season_summary"
    _run(storage, AT_JAN_0817 + 2 * STEP, gh=603)
    assert not retention.run_retention(storage, AT_JAN_0817 + 2 * STEP + timedelta(minutes=2), 603, 1).ran

    # un témoin ne lève pas la garde de gel (partie pure) ; gel levé + témoin : plus de report
    assert season_cutoff.resolve(AT_JAN_0817, True, date(2027, 1, 5), True).reason == "freeze"
    _witness(storage)
    counting = _CountingStorage(storage)
    assert season_cutoff.effective_cutoff(counting, AT_JAN_0817 + 3 * STEP).reason is None
    assert counting.summary_reads == [DEC_SEASON]


def test_november_without_witness_purged_on_2026_12_10_0817(storage):
    """`2026-11` sans témoin (hors garde, D139) : purgée le 2026-12-10 à 08:17 ; `season_summary` n'est
    pas lu."""
    nov_b, dec_b = _november_world(storage)
    _totals(storage, NOV_SEASON, date(2026, 12, 7))
    _totals(storage, DEC_SEASON, date(2026, 12, 9))
    counting = _CountingStorage(storage)
    _run(storage, AT_0817, gh=701)
    out = retention.run_retention(counting, AT_0817 + timedelta(minutes=2), 701, 1)
    assert out.ran and not out.deferred and out.cutoff == RESET_DEC and out.state.reason is None
    assert "deferred" not in _notes(storage, 701)["retention"]
    assert set(storage.get_battles([nov_b.battle_id, dec_b.battle_id])) == {dec_b.battle_id}
    assert counting.summary_reads == []


def test_already_done_compares_the_reason():
    def trace(reason):
        return run_metrics(AT_JAN_0817, notes={"retention": {
            "cutoff": "2026-12-07T08:00:00Z", "deferred": reason, "cutoff_calendar": "2027-01-04T08:00:00Z"}})

    assert retention.already_done([trace("season_summary")], RESET_DEC, RESET_JAN, "season_summary")
    assert not retention.already_done([trace("freeze")], RESET_DEC, RESET_JAN, "season_summary")
    assert not retention.already_done([trace("season_summary")], RESET_DEC, RESET_JAN, "freeze")
    assert not retention.already_done([trace("season_summary")], RESET_DEC, RESET_JAN)  # défaut : "freeze"
    assert not retention.already_done([trace("season_summary")], RESET_DEC)
    note = retention.retention_note(RESET_DEC, PurgeResult(0, 0, 0), RESET_JAN, "season_summary")
    assert note["deferred"] == "season_summary" and note["cutoff_calendar"] == "2027-01-04T08:00:00Z"
