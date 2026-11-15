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
from tracker import analyze, config, quality, retention
from tracker.models import RankingEntry, RunStatus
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


def _simulate(tmp_path, missed: frozenset[datetime]):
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
    analyze_times = [datetime(2026, 12, d, 3, 50, tzinfo=UTC) for d in range(5, 12)]
    events = sorted([(p, "pass") for p in passes] + [(a, "analyze") for a in analyze_times])
    before_purge = None
    purge_run = None
    for at, kind in events:
        store = FileStorage(data)
        if kind == "analyze":
            analyze.run_collect(store, at)
            store.close()
            continue
        if before_purge is None and at >= PURGE_AT:
            before_purge = _frozen_rows(store)  # état juste avant le premier passage qui peut purger
        cutoff = config.season_purge_cutoff(at)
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
            purge_run = at
        store.close()
    return battles, seen_at, before_purge, purge_run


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
    battles, seen_at, before, purge_run = _simulate(tmp_path, missed)
    store = FileStorage(tmp_path / "db")

    # la purge a bien eu lieu, au premier passage après 08:00 le 10/12
    expected_purge = (datetime(2026, 12, 10, 10, 17, tzinfo=UTC) if datetime(2026, 12, 10, 8, 17, tzinfo=UTC)
                      in missed else datetime(2026, 12, 10, 8, 17, tzinfo=UTC))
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
    assert (stats, totals) == before[:2]  # rien n'a bougé depuis la veille de la purge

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
