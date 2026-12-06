"""T13 : tests de contrat de l'interface `Storage` (M10, M12, M19, M21, M24).

Chaque test reçoit la fixture `storage`, paramétrée sur toutes les implémentations
de `STORAGE_FACTORIES`. Les tests n'utilisent que les méthodes du Protocol
`tracker.storage.base.Storage`, et respectent les contraintes du schéma SQL
(`first_run_id` et `run_id` issus de `begin_run`, `tag_a < tag_b`, winner cohérent,
8 cartes), pour tourner tels quels sur PostgresStorage.

T14 : la variante Postgres tourne sur la base `TEST_DATABASE_URL` (migration MVP
appliquée), vidée avant chaque test (TRUNCATE … RESTART IDENTITY CASCADE). Elle est
sautée seulement si la variable est absente ; si elle est fournie, rien n'est sauté
(psycopg manquant = erreur, pas saut). Le contenu fusionné (M10) se lit par
`Storage.get_battles` et `Storage.get_quality_daily` (D23), sans test de type.
"""

from __future__ import annotations

import os
import re
import traceback
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

import pytest

from conftest import TAG_A, TAG_B, TAG_D
from tracker import config, quality
from tracker.ids import battle_id, deck_hash
from tracker.models import BattleRow, PlayerState, RankingEntry, RunMetrics, RunStatus, VariantFix
from tracker.storage.base import (
    CARD_DAILY_STATS_COLUMNS,
    CARD_DAILY_TOTALS_COLUMNS,
    QUALITY_DAILY_COLUMNS,
    SEASON_SUMMARY_COLUMNS,
    Storage,
)
from tracker.storage.files import FileStorage

T0 = datetime(2026, 11, 10, 18, 32, 45, tzinfo=timezone.utc)
TYPE = config.RETAINED_BATTLE_TYPES[0]
DECK_1 = tuple(range(26000000, 26000000 + config.DECK_SIZE))
DECK_2 = tuple(range(27000000, 27000000 + config.DECK_SIZE))


# --------------------------------------------------------------------------- implémentations


def _file_storage(tmp_path: Path) -> Storage:
    return FileStorage(tmp_path / "db")


def _postgres_storage(tmp_path: Path) -> Storage:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL absent : contrat Postgres non exécuté")
    import psycopg

    from tracker.storage.postgres import PostgresStorage

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE collection_runs, players, player_rankings, battles, quality_daily, "
            "card_daily_stats, card_daily_totals, season_summary RESTART IDENTITY CASCADE"
        )
    return PostgresStorage(url)


STORAGE_FACTORIES: dict[str, Callable[[Path], Storage]] = {
    "files": _file_storage,
    "postgres": _postgres_storage,
}


@pytest.fixture(params=sorted(STORAGE_FACTORIES))
def storage(request, tmp_path) -> Iterator[Storage]:
    store = STORAGE_FACTORIES[request.param](tmp_path)
    try:
        yield store
    finally:
        store.close()


# --------------------------------------------------------------------------- aides


def run_metrics(started_at: datetime = T0, **kw) -> RunMetrics:
    return RunMetrics(started_at=started_at, **{"trigger": "manual", **kw})


def battle(
    run_id: int,
    *,
    at: datetime = T0,
    crowns: tuple[int, int] = (3, 1),
    decks: tuple[tuple[int, ...], tuple[int, ...]] = (DECK_1, DECK_2),
    tags: tuple[str, str] = (TAG_A, TAG_B),
    seen: tuple[bool, bool] = (True, False),
    ranks: tuple[int | None, int | None] = (1, None),
) -> BattleRow:
    tag_a, tag_b = sorted(tags)
    assert (tag_a, tag_b) == tags, "les aides construisent des lignes déjà orientées (M8)"
    crowns_a, crowns_b = crowns
    winner = 0 if crowns_a == crowns_b else (1 if crowns_a > crowns_b else 2)
    return BattleRow(
        battle_id=battle_id(at, TYPE, tag_a, tag_b),
        battle_time=at,
        battle_type=TYPE,
        tag_a=tag_a,
        tag_b=tag_b,
        crowns_a=crowns_a,
        crowns_b=crowns_b,
        winner=winner,
        deck_a=decks[0],
        deck_b=decks[1],
        deck_hash_a=deck_hash(decks[0]),
        deck_hash_b=deck_hash(decks[1]),
        rank_a=ranks[0],
        rank_b=ranks[1],
        seen_by_a=seen[0],
        seen_by_b=seen[1],
        first_run_id=run_id,
    )


def runs_by_id(storage: Storage, *, include_replays: bool = False) -> dict[int, RunMetrics]:
    window = timedelta(days=365)
    runs = storage.list_runs(T0 - window, T0 + window, include_replays=include_replays)
    return {r.run_id: r for r in runs}


# --------------------------------------------------------------------------- M21 : cycle de vie


def test_begin_run_writes_running_row(storage):
    run_id = storage.begin_run(run_metrics())
    runs = runs_by_id(storage)
    assert list(runs) == [run_id]
    assert runs[run_id].status == RunStatus.RUNNING
    assert runs[run_id].started_at == T0


def test_begin_run_abandons_previous_running(storage):
    first = storage.begin_run(run_metrics(T0))
    second = storage.begin_run(run_metrics(T0 + timedelta(hours=6)))
    assert second != first
    runs = runs_by_id(storage)
    assert runs[first].status == RunStatus.ABANDONED
    assert runs[second].status == RunStatus.RUNNING


def test_begin_run_does_not_touch_finished_runs(storage):
    m = run_metrics(T0)
    first = storage.begin_run(m)
    storage.finish_run(replace(m, run_id=first, status=RunStatus.OK, finished_at=T0 + timedelta(minutes=3)))
    storage.begin_run(run_metrics(T0 + timedelta(hours=6)))
    assert runs_by_id(storage)[first].status == RunStatus.OK


def test_finish_run_writes_final_columns(storage):
    m = run_metrics(T0)
    run_id = storage.begin_run(m)
    final = replace(
        m,
        run_id=run_id,
        status=RunStatus.DEGRADED,
        finished_at=T0 + timedelta(minutes=4),
        players_targeted=5,
        players_ok=3,
        players_404=2,
        battles_new=4,
        merge_conflicts=1,
        missed_battles_est=4.25,
        db_size_pct=0.5,
        notes={"thresholds": ["RANKING_MIN_SIZE: ranking_size=5 < 900"]},
    )
    storage.finish_run(final)
    got = runs_by_id(storage)[run_id]
    assert got.status == RunStatus.DEGRADED
    assert got.finished_at == final.finished_at
    assert (got.players_targeted, got.players_ok, got.players_404) == (5, 3, 2)
    assert (got.battles_new, got.merge_conflicts) == (4, 1)
    assert got.missed_battles_est == pytest.approx(4.25)
    assert got.notes == final.notes


def test_list_runs_half_open_interval(storage):
    ids = [storage.begin_run(run_metrics(T0 + timedelta(hours=6 * i))) for i in range(3)]
    got = storage.list_runs(T0, T0 + timedelta(hours=12))
    assert [r.run_id for r in got] == ids[:2]


def test_list_runs_excludes_replay_rows_by_default(storage):
    """D35 (1) : les lignes `notes.replay_of` sont ignorées de M22 / M26 (lecture par défaut)."""
    normal = storage.begin_run(run_metrics(T0))
    rep = storage.begin_run(run_metrics(T0 + timedelta(hours=1), notes={"replay_of": {"run_id": 1}}))
    other = storage.begin_run(run_metrics(T0 + timedelta(hours=2), notes={"calendar": {}}))
    m = run_metrics(T0 + timedelta(hours=1), notes={"replay_of": {"run_id": 1}, "thresholds": []})
    storage.finish_run(replace(m, run_id=rep, status=RunStatus.OK))  # aussi après finish_run
    window = (T0 - timedelta(days=1), T0 + timedelta(days=1))
    assert [r.run_id for r in storage.list_runs(*window)] == [normal, other]
    assert [r.run_id for r in storage.list_runs(*window, include_replays=True)] == [normal, rep, other]


# --------------------------------------------------------------------------- M1, M24 : classement


def test_previous_ranking_tags(storage):
    r1 = storage.begin_run(run_metrics(T0))
    storage.save_rankings(r1, [RankingEntry(1, TAG_A, 2000), RankingEntry(2, TAG_B, 1990)])
    r2 = storage.begin_run(run_metrics(T0 + timedelta(hours=6)))
    storage.save_rankings(r2, [RankingEntry(1, TAG_B, 2010), RankingEntry(2, TAG_D, 2005)])
    r3 = storage.begin_run(run_metrics(T0 + timedelta(hours=12)))  # classement illisible
    r4 = storage.begin_run(run_metrics(T0 + timedelta(hours=18)))
    assert storage.previous_ranking_tags(r1) == set()
    assert storage.previous_ranking_tags(r2) == {TAG_A, TAG_B}
    # r3 n'a pas de classement : le précédent lisible de r4 est r2.
    assert storage.previous_ranking_tags(r4) == {TAG_B, TAG_D}
    assert storage.previous_ranking_tags(r3) == {TAG_B, TAG_D}


def test_save_rankings_is_idempotent(storage):
    r1 = storage.begin_run(run_metrics(T0))
    entries = [RankingEntry(1, TAG_A, 2000), RankingEntry(2, TAG_B, None)]
    storage.save_rankings(r1, entries)
    storage.save_rankings(r1, entries)
    r2 = storage.begin_run(run_metrics(T0 + timedelta(hours=6)))
    assert storage.previous_ranking_tags(r2) == {TAG_A, TAG_B}


# --------------------------------------------------------------------------- M20 : joueurs


def test_players_roundtrip(storage):
    r1 = storage.begin_run(run_metrics(T0))
    assert storage.get_players([TAG_A]) == {}
    state = PlayerState(TAG_A, last_battle_time_seen=T0, last_fetch_run_id=r1, first_seen_run_id=r1)
    storage.save_players([state])
    assert storage.get_players([TAG_A, TAG_B]) == {TAG_A: state}
    later = replace(state, last_battle_time_seen=T0 + timedelta(hours=1))
    storage.save_players([later])
    assert storage.get_players([TAG_A])[TAG_A].last_battle_time_seen == T0 + timedelta(hours=1)


# --------------------------------------------------------------------------- M10 : upsert


def test_upsert_inserts_new_battles(storage):
    run_id = storage.begin_run(run_metrics())
    rows = [battle(run_id), battle(run_id, at=T0 + timedelta(minutes=5), crowns=(1, 1))]
    result = storage.upsert_battles(rows)
    assert (result.inserted, result.already_present, result.merge_conflicts) == (2, 0, 0)
    assert storage.battles_per_day(T0.date()) == 2


def test_replay_inserts_nothing(storage):
    """M10 : rejouer un passage sur les mêmes réponses produit 0 nouvelle ligne."""
    run_id = storage.begin_run(run_metrics())
    rows = [battle(run_id), battle(run_id, at=T0 + timedelta(minutes=5), crowns=(1, 1))]
    storage.upsert_battles(rows)
    replay = storage.upsert_battles(rows)
    assert (replay.inserted, replay.already_present, replay.merge_conflicts) == (0, 2, 0)
    assert storage.battles_per_day(T0.date()) == 2


def test_upsert_merges_seen_by_and_fills_empty_ranks(storage):
    r1 = storage.begin_run(run_metrics(T0))
    storage.upsert_battles([battle(r1, seen=(True, False), ranks=(1, None))])
    r2 = storage.begin_run(run_metrics(T0 + timedelta(hours=6)))
    result = storage.upsert_battles([battle(r2, seen=(False, True), ranks=(7, 2))])
    assert (result.inserted, result.already_present, result.merge_conflicts) == (0, 1, 0)
    got = storage.get_battles([battle(r1).battle_id])[battle(r1).battle_id]
    assert (got.seen_by_a, got.seen_by_b) == (True, True)  # OR, jamais remis à faux
    assert (got.rank_a, got.rank_b) == (1, 2)  # rang existant conservé, rang vide rempli
    assert got.first_run_id == r1


def test_upsert_never_unsets_seen_by(storage):
    r1 = storage.begin_run(run_metrics(T0))
    storage.upsert_battles([battle(r1, seen=(True, True), ranks=(1, 2))])
    storage.upsert_battles([battle(r1, seen=(False, False), ranks=(None, None))])
    got = storage.get_battles([battle(r1).battle_id])[battle(r1).battle_id]
    assert (got.seen_by_a, got.seen_by_b, got.rank_a, got.rank_b) == (True, True, 1, 2)


@pytest.mark.parametrize(
    "changes",
    [{"crowns": (1, 3)}, {"decks": (DECK_2, DECK_1)}],
    ids=["couronnes", "decks"],
)
def test_upsert_conflict_counts_and_keeps_first_version(storage, changes):
    run_id = storage.begin_run(run_metrics())
    first = battle(run_id)
    storage.upsert_battles([first])
    result = storage.upsert_battles([battle(run_id, seen=(False, True), **changes)])
    assert (result.inserted, result.already_present, result.merge_conflicts) == (0, 1, 1)
    got = storage.get_battles([first.battle_id])[first.battle_id]
    assert (got.crowns_a, got.crowns_b, got.winner) == (3, 1, 1)
    assert (got.deck_a, got.deck_b) == (DECK_1, DECK_2)
    assert got.seen_by_b is True


def test_upsert_duplicate_inside_batch_counts_like_two_calls(storage):
    """Robustesse : un id répété dans le même lot est traité comme deux appels successifs."""
    run_id = storage.begin_run(run_metrics())
    first = battle(run_id)
    result = storage.upsert_battles([first, battle(run_id, crowns=(1, 3), seen=(False, True))])
    assert (result.inserted, result.already_present, result.merge_conflicts) == (1, 1, 1)
    got = storage.get_battles([first.battle_id])[first.battle_id]
    assert (got.crowns_a, got.crowns_b, got.seen_by_a, got.seen_by_b) == (3, 1, True, True)


# --------------------------------------------------------------------------- D23 : lectures


def test_repair_battle_variants_compare_and_set(storage):
    """D99 : seules `variants_a/b` changent, et seulement si la ligne a encore l'ancienne valeur."""
    run_id = storage.begin_run(run_metrics())
    rows = [replace(battle(run_id, at=T0 + timedelta(minutes=k)), variants_a=1, variants_b=None) for k in range(3)]
    storage.upsert_battles(rows)
    before = storage.get_battles(r.battle_id for r in rows)
    fixes = [
        VariantFix(rows[0].battle_id, 1, None, 2, 0),  # appliquée
        VariantFix(rows[1].battle_id, 0, None, 2, 2),  # ancienne valeur fausse : ignorée
        VariantFix(rows[2].battle_id, 1, None, 1, None),  # rien à changer
        VariantFix(battle_id(T0 - timedelta(days=1), TYPE, TAG_A, TAG_B), 1, 1, 2, 2),  # absent
    ]
    assert storage.repair_battle_variants(fixes) == 1
    after = storage.get_battles(r.battle_id for r in rows)
    assert (after[rows[0].battle_id].variants_a, after[rows[0].battle_id].variants_b) == (2, 0)
    assert replace(after[rows[0].battle_id], variants_a=1, variants_b=None) == before[rows[0].battle_id]
    assert after[rows[1].battle_id] == before[rows[1].battle_id]
    assert after[rows[2].battle_id] == before[rows[2].battle_id]
    assert storage.repair_battle_variants(fixes) == 0  # idempotent
    assert storage.repair_battle_variants([VariantFix(rows[0].battle_id, 2, 0, None, None)]) == 1
    assert storage.get_battles([rows[0].battle_id])[rows[0].battle_id].variants_a is None
    assert storage.repair_battle_variants([]) == 0


def test_get_battles_roundtrip_and_missing_ids(storage):
    run_id = storage.begin_run(run_metrics())
    full = replace(
        battle(run_id, at=T0 + timedelta(minutes=1), ranks=(3, 4)),
        levels_a=(1 << 40) - 1,
        levels_b=0,
        variants_a=0xFFFF,
        variants_b=1,
        tower_a=159000000,
        tower_b=159000001,
    )
    bare = battle(run_id)
    assert storage.get_battles([]) == {}
    storage.upsert_battles([full, bare])
    got = storage.get_battles([full.battle_id, bare.battle_id, 12345])
    assert got == {full.battle_id: full, bare.battle_id: bare}
    assert got[full.battle_id].battle_time.utcoffset() == timedelta(0)
    assert isinstance(got[full.battle_id].deck_a, tuple)


# --------------------------------------------------------------------------- M12 : quasi-doublons


@pytest.mark.parametrize(
    ("delta_s", "expected"),
    [(90, 1), (config.QUASI_DUP_WINDOW_S, 1), (config.QUASI_DUP_WINDOW_S + 1, 0)],
)
def test_quasi_duplicates_window(storage, delta_s, expected):
    run_id = storage.begin_run(run_metrics())
    storage.upsert_battles([battle(run_id), battle(run_id, at=T0 + timedelta(seconds=delta_s))])
    assert storage.count_quasi_duplicates(T0 - timedelta(days=1)) == expected


def test_quasi_duplicates_require_same_pair_type_and_decks(storage):
    run_id = storage.begin_run(run_metrics())
    near = T0 + timedelta(seconds=30)
    storage.upsert_battles(
        [
            battle(run_id),
            battle(run_id, at=near, decks=(DECK_1, DECK_1)),  # autre deck b
            battle(run_id, at=near + timedelta(seconds=1), tags=(TAG_A, TAG_D)),  # autre paire
        ]
    )
    assert storage.count_quasi_duplicates(T0 - timedelta(days=1)) == 0


def test_quasi_duplicates_since_bound(storage):
    run_id = storage.begin_run(run_metrics())
    storage.upsert_battles([battle(run_id), battle(run_id, at=T0 + timedelta(seconds=90))])
    # Au moins une des deux lignes a battle_time ≥ since.
    assert storage.count_quasi_duplicates(T0 + timedelta(seconds=90)) == 1
    assert storage.count_quasi_duplicates(T0 + timedelta(seconds=91)) == 0


def test_quasi_duplicates_until_bound(storage):
    """D26 (1, 4) : paire rattachée à sa ligne la plus récente, comptée si celle-ci ∈ [since, until)."""
    run_id = storage.begin_run(run_metrics())
    later = T0 + timedelta(seconds=90)
    storage.upsert_battles([battle(run_id), battle(run_id, at=later)])
    since = T0 - timedelta(days=1)
    assert storage.count_quasi_duplicates(since, None) == storage.count_quasi_duplicates(since) == 1
    assert storage.count_quasi_duplicates(since, later + timedelta(seconds=1)) == 1
    assert storage.count_quasi_duplicates(since, later) == 0  # borne haute exclue
    assert storage.count_quasi_duplicates(T0, T0 + timedelta(seconds=1)) == 0  # seule la plus ancienne
    assert storage.count_quasi_duplicates(later, later + timedelta(days=1)) == 1


def test_quasi_duplicates_counts_pairs(storage):
    run_id = storage.begin_run(run_metrics())
    rows = [battle(run_id, at=T0 + timedelta(seconds=s)) for s in (0, 40, 80)]
    storage.upsert_battles(rows)
    assert storage.count_quasi_duplicates(T0 - timedelta(days=1)) == 3


# --------------------------------------------------------------------------- M26, M25


def test_battles_per_day_uses_utc_date(storage):
    run_id = storage.begin_run(run_metrics())
    late = datetime(2026, 11, 10, 23, 59, 59, tzinfo=timezone.utc)
    early = datetime(2026, 11, 11, 0, 0, 0, tzinfo=timezone.utc)
    storage.upsert_battles([battle(run_id, at=late), battle(run_id, at=early)])
    assert storage.battles_per_day(date(2026, 11, 10)) == 1
    assert storage.battles_per_day(date(2026, 11, 11)) == 1
    assert storage.battles_per_day(date(2026, 11, 12)) == 0


def test_db_size_bytes_type(storage):
    size = storage.db_size_bytes()
    if isinstance(storage, FileStorage):
        assert size is None
    else:
        assert isinstance(size, int) and size > 0


def quality_row(**kw) -> dict[str, object]:
    """Ligne `quality_daily` minimale valide pour le schéma (colonnes NOT NULL sans défaut)."""
    row: dict[str, object] = {
        "runs_expected": 4,
        "runs_ok": 3,
        "runs_degraded": 1,
        "runs_failed": 0,
        "runs_abandoned": 0,
        "slots_missed": 0,
        "calendar_gaps": 0,
        "is_valid": False,
    }
    row.update(kw)
    return row


def test_upsert_quality_daily_replaces_row(storage):
    day = date(2026, 11, 10)
    assert storage.get_quality_daily(day) is None
    storage.upsert_quality_daily(day, quality_row(coverage_min=0.5, reasons=["coverage_min"]))
    second = quality_row(runs_ok=4, runs_degraded=0, is_valid=True, coverage_avg=0.75, db_size_bytes=10**9)
    storage.upsert_quality_daily(day, second)
    got = storage.get_quality_daily(day)
    assert got is not None and got["day"] == "2026-11-10"
    assert {k: got[k] for k in second} == second
    # Remplacement complet : rien ne reste de la première ligne.
    assert got.get("coverage_min") is None
    assert got.get("reasons", []) == []
    assert storage.get_quality_daily(date(2026, 11, 11)) is None


def test_quality_daily_json_values(storage):
    day = date(2026, 11, 10)
    row = quality_row(reasons=["slots_missed: 1", "calendar_gaps: 1"], missed_battle_rate=0.25)
    storage.upsert_quality_daily(day, {"day": day, **row})  # clé `day` ignorée
    got = storage.get_quality_daily(day)
    assert got["reasons"] == ["slots_missed: 1", "calendar_gaps: 1"]
    assert got["missed_battle_rate"] == pytest.approx(0.25)


@pytest.mark.parametrize("bad", [{"coverage": 0.5}, {"runs_ok": 3, "unknown_col": 1}], ids=["seule", "melee"])
def test_upsert_quality_daily_rejects_unknown_keys(storage, bad):
    """T16b, D25 (2) : une clé hors schéma lève `ValueError` et n'écrit rien."""
    day, other = date(2026, 11, 10), date(2026, 11, 11)
    with pytest.raises(ValueError, match="quality_daily"):
        storage.upsert_quality_daily(day, quality_row(**bad))
    assert storage.get_quality_daily(day) is None
    # Ligne existante : ni remplacée, ni effacée.
    storage.upsert_quality_daily(other, quality_row(coverage_min=0.5))
    before = storage.get_quality_daily(other)
    with pytest.raises(ValueError, match="quality_daily"):
        storage.upsert_quality_daily(other, quality_row(**{"runs_failed": 1, **bad}))
    assert storage.get_quality_daily(other) == before
    assert storage.get_quality_daily(day) is None


def test_aggregate_day_row_fits_storage(storage):
    """La ligne produite par `quality.aggregate_day` passe telle quelle dans le stockage."""
    day = T0.date()
    run_id = storage.begin_run(run_metrics(T0, trigger="schedule"))
    finished = replace(
        run_metrics(T0, trigger="schedule"),
        run_id=run_id,
        status=RunStatus.OK,
        finished_at=T0 + timedelta(minutes=5),
        players_targeted=10,
        players_ok=9,
        players_gap_probable=1,
        battles_new=40,
        missed_battles_est=2.0,
        db_size_bytes=10**8,
    )
    storage.finish_run(finished)
    runs = storage.list_runs(T0 - timedelta(days=config.ROLLING_DAYS), T0 + timedelta(days=1))
    now = T0 + timedelta(days=1)
    row = quality.aggregate_day(day, runs, now, battles_by_battle_day=40, quasi_duplicates=0)
    assert set(row) <= QUALITY_DAILY_COLUMNS
    storage.upsert_quality_daily(day, row)
    got = storage.get_quality_daily(day)
    assert got is not None and got["day"] == day.isoformat()
    assert datetime.fromisoformat(got["computed_at"]) == now
    assert got["reasons"] == row["reasons"]
    for key, value in row.items():
        if key in ("computed_at", "reasons"):
            continue
        assert got[key] == (pytest.approx(value) if isinstance(value, float) else value), key


def test_compute_day_ignores_replay_rows(storage):
    """D35 (1) : un rejeu démarré sur un créneau ne l'honore pas et n'entre pas dans M26."""
    day = T0.date()
    slots = quality.cron_slots(day)
    rep = storage.begin_run(run_metrics(slots[0], notes={"replay_of": {"run_id": 7}}))
    storage.finish_run(replace(run_metrics(slots[0], notes={"replay_of": {"run_id": 7}}),
                               run_id=rep, status=RunStatus.OK, players_targeted=10, players_ok=10,
                               battles_new=5, merge_conflicts=2))
    now = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc) + timedelta(days=1)
    row = quality.compute_day(storage, day, now)
    assert row["runs_ok"] == 0 and row["slots_missed"] == len(slots)
    assert row["battles_by_collect_day"] == 0 and row["merge_conflicts"] == 0
    assert row["coverage_min"] is None


MIGRATIONS = Path(__file__).resolve().parents[1] / "supabase" / "migrations"
_TABLE_RE = re.compile(
    r"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?quality_daily\s*\((.*?)\n\);", re.I | re.S
)
_CONSTRAINT_WORDS = {"primary", "unique", "check", "constraint", "foreign", "exclude"}


_ADD_COLUMN_RE = re.compile(
    r"alter\s+table\s+(?:public\.)?quality_daily\s+add\s+column\s+(?:if\s+not\s+exists\s+)?([a-z_0-9]+)", re.I)


def migration_quality_columns() -> set[str]:
    """Colonnes de `quality_daily` déclarées dans les migrations (une colonne par ligne)."""
    bodies = [m.group(1) for f in sorted(MIGRATIONS.glob("*.sql")) for m in _TABLE_RE.finditer(f.read_text())]
    assert len(bodies) == 1, "quality_daily doit être créée par une seule migration"
    columns: set[str] = set()
    for line in bodies[0].splitlines():
        line = line.split("--", 1)[0].strip()
        if not line:
            continue
        name = line.split()[0].strip('",').lower()
        if name not in _CONSTRAINT_WORDS:
            columns.add(name)
    # colonnes ajoutées par une migration ultérieure (v2.7 : `runs_degraded_m20`), jamais en modifiant
    # la migration de création
    for f in sorted(MIGRATIONS.glob("*.sql")):
        columns.update(m.lower() for m in _ADD_COLUMN_RE.findall(f.read_text()))
    return columns


def test_runs_degraded_m20_added_by_a_later_migration():
    """v2.7 (D65 (2)) : `runs_degraded_m20` vient d'une migration postérieure à la migration MVP."""
    mvp = (MIGRATIONS / "20261112000000_mvp_schema.sql").read_text()
    assert "runs_degraded_m20" not in mvp
    files = [f.name for f in sorted(MIGRATIONS.glob("*.sql")) if _ADD_COLUMN_RE.search(f.read_text())]
    assert files == ["20261115000000_quality_daily_runs_degraded_m20.sql"]
    assert "runs_degraded_m20" in QUALITY_DAILY_COLUMNS


def test_quality_daily_columns_match_migration():
    """T16b : la liste blanche partagée est exactement le schéma, hors clé `day`."""
    columns = migration_quality_columns()
    assert "day" in columns
    assert QUALITY_DAILY_COLUMNS == columns - {"day"}


# --------------------------------------------------------------------------- UTC


def test_rejects_naive_datetime(storage):
    with pytest.raises(ValueError):
        storage.begin_run(RunMetrics(started_at=datetime(2026, 11, 10, 18, 0)))


def test_run_metrics_roundtrip(storage):
    m = run_metrics(T0, trigger="schedule", scheduled_at=T0 - timedelta(minutes=2))
    run_id = storage.begin_run(m)
    final = replace(
        m,
        run_id=run_id,
        status=RunStatus.OK,
        finished_at=T0 + timedelta(minutes=5),
        git_sha="0123abcd",
        config_hash="0123456789abcdef",
        season_id="2026-11",
        ranking_size=1000,
        cron_delay_s=120,
        duration_s=12.5,
        db_size_bytes=123456789,
        db_size_pct=0.5,
        archive_ref="runs/2026-11-10.jsonl.gz",
        archive_bytes=4096,
        gh_run_id=9876543210,
        gh_run_attempt=2,
        job_started_at=T0 - timedelta(seconds=30),
        job_finished_at=T0 + timedelta(minutes=6),
        notes={"k": [1, 2]},
    )
    storage.finish_run(final)
    assert runs_by_id(storage)[run_id] == final


def test_replay_counters_accept_null(storage):
    """T25, D45 (2) : compteurs HTTP et `merge_conflicts` non mesurés (rejeu d'une archive
    ancienne) écrits et relus à `null`, jamais 0 (colonnes sans `not null` dans la migration)."""
    m = run_metrics(T0)
    run_id = storage.begin_run(m)
    names = ("requests_total", "http_attempts", "http_429", "http_5xx", "http_timeout",
             "retries_total", "merge_conflicts")
    final = replace(m, run_id=run_id, status=RunStatus.OK, **{name: None for name in names},
                    notes={"replay_of": {"run_id": 1}, "replay_meta_missing": ["http.requests_total"]})
    storage.finish_run(final)
    stored = runs_by_id(storage, include_replays=True)[run_id]
    assert all(getattr(stored, name) is None for name in names)


def test_begin_run_writes_job_finished_at(storage):
    """D26 (1) : `job_finished_at` est écrit dès `begin_run` s'il est fourni, et relu en UTC."""
    paris = timezone(timedelta(hours=1))
    run_id = storage.begin_run(run_metrics(job_finished_at=(T0 + timedelta(minutes=7)).astimezone(paris)))
    stored = runs_by_id(storage)[run_id].job_finished_at
    assert stored == T0 + timedelta(minutes=7)
    assert stored.utcoffset() == timedelta(0)
    bare = storage.begin_run(run_metrics())
    assert runs_by_id(storage)[bare].job_finished_at is None


# --------------------------------------------------------------------------- D20 : finish_job


def test_finish_job_writes_matching_row_only(storage):
    run_id = storage.begin_run(run_metrics(gh_run_id=111, gh_run_attempt=1))
    other = storage.begin_run(run_metrics(T0 + timedelta(hours=6), gh_run_id=222, gh_run_attempt=1))
    before = runs_by_id(storage)
    end = T0 + timedelta(minutes=4, seconds=1)
    assert storage.finish_job(111, 1, end) is True
    after = runs_by_id(storage)
    assert after[run_id] == replace(before[run_id], job_finished_at=end)  # rien d'autre ne bouge
    assert after[other] == before[other]


def test_finish_job_without_matching_row(storage):
    run_id = storage.begin_run(run_metrics(gh_run_id=111, gh_run_attempt=1))
    before = runs_by_id(storage)
    assert storage.finish_job(999, 1, T0) is False
    assert storage.finish_job(111, 2, T0) is False
    assert runs_by_id(storage) == before
    assert before[run_id].job_finished_at is None


def test_finish_job_on_empty_storage(storage):
    assert storage.finish_job(111, 1, T0) is False


def test_finish_job_touches_only_the_right_attempt(storage):
    first = storage.begin_run(run_metrics(gh_run_id=111, gh_run_attempt=1))
    second = storage.begin_run(run_metrics(T0 + timedelta(minutes=30), gh_run_id=111, gh_run_attempt=2))
    end = T0 + timedelta(minutes=45)
    assert storage.finish_job(111, 2, end) is True
    runs = runs_by_id(storage)
    assert runs[first].job_finished_at is None
    assert runs[second].job_finished_at == end
    assert runs[first].status == RunStatus.ABANDONED  # statut laissé à begin_run


def test_finish_job_survives_finish_run(storage):
    """`finish_run` écrit toutes les colonnes : il doit être appelé avant `finish_job` (le
    workflow l'exécute en dernier) ; ce test fixe l'ordre attendu."""
    m = run_metrics(gh_run_id=111, gh_run_attempt=1)
    run_id = storage.begin_run(m)
    storage.finish_run(replace(m, run_id=run_id, status=RunStatus.OK, finished_at=T0 + timedelta(minutes=3)))
    end = T0 + timedelta(minutes=4)
    assert storage.finish_job(111, 1, end) is True
    run = runs_by_id(storage)[run_id]
    assert (run.status, run.finished_at, run.job_finished_at) == (RunStatus.OK, T0 + timedelta(minutes=3), end)


def test_finish_job_rejects_naive_datetime(storage):
    run_id = storage.begin_run(run_metrics(gh_run_id=111, gh_run_attempt=1))
    with pytest.raises(ValueError):
        storage.finish_job(111, 1, datetime(2026, 11, 10, 18, 40))
    assert runs_by_id(storage)[run_id].job_finished_at is None


def test_finish_run_unknown_run_raises(storage):
    with pytest.raises(KeyError):
        storage.finish_run(run_metrics(run_id=999))


# --------------------------------------------------------------------------- spécifique fichiers


def test_file_storage_persists_across_instances(tmp_path):
    root = tmp_path / "db"
    first = FileStorage(root)
    run_id = first.begin_run(run_metrics())
    row = battle(run_id)
    first.upsert_battles([row])
    first.save_players([PlayerState(TAG_A, last_battle_time_seen=T0, first_seen_run_id=run_id)])
    first.close()

    second = FileStorage(root)
    assert second.get_battle(row.battle_id) == row
    assert second.get_players([TAG_A])[TAG_A].last_battle_time_seen == T0
    assert second.upsert_battles([row]).inserted == 0
    assert runs_by_id(second)[run_id].status == RunStatus.RUNNING


def test_file_storage_creates_directory_lazily(tmp_path):
    root = tmp_path / "absent"
    store = FileStorage(root)
    assert store.get_players([TAG_A]) == {}
    assert not root.exists()
    store.begin_run(run_metrics())
    assert (root / "collection_runs.json").exists()


# --------------------------------------------------------------------------- spécifique Postgres (T14)

SECRET = "s3cr3t-Pa55w0rd"


@pytest.mark.parametrize(
    "dsn",
    [
        f"postgresql://tracker:{SECRET}@127.0.0.1:1/tracker",  # serveur injoignable
        f"postgresql://tracker:{SECRET}@127.0.0.1:notaport/tracker",  # URL invalide
        f"host=127.0.0.1 port=1 user=tracker password={SECRET} dbname=tracker",  # clé=valeur
        f"host=127.0.0.1 port=1 password={SECRET} dbname",  # clé=valeur illisible
        f"postgresql://tracker:{SECRET}@127.0.0.1:1/tracker?sslmode={SECRET}",  # libpq cite la valeur
    ],
    ids=["injoignable", "url-invalide", "conninfo", "conninfo-illisible", "message-masque"],
)
def test_postgres_errors_never_contain_password(dsn):
    pytest.importorskip("psycopg")
    from tracker.storage.postgres import PostgresStorage, StorageConnectionError

    store = PostgresStorage(dsn)
    assert SECRET not in repr(store)
    with pytest.raises(StorageConnectionError) as info:
        store.db_size_bytes()
    text = "".join(traceback.format_exception(info.value))
    assert SECRET not in text
    assert SECRET not in str(info.value) and SECRET not in repr(info.value)
    assert info.value.__cause__ is None and info.value.__context__ is None


# --------------------------------------------------------------------------- M27 : purge par saison (T26)

C_NOV = datetime(2026, 11, 2, 8, tzinfo=timezone.utc)  # début de la saison de novembre (D49)


def _run(storage: Storage, started_at: datetime, *, archived: bool, gh: int | None = None) -> int:
    ref = f"archive-{started_at:%Y-%m}/run.jsonl.gz" if archived else None
    m = run_metrics(started_at, archive_ref=ref, gh_run_id=gh, gh_run_attempt=1 if gh else None)
    run_id = storage.begin_run(m)
    storage.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    return run_id


def _rank(storage: Storage, run_id: int) -> None:
    storage.save_rankings(run_id, [RankingEntry(rank=1, tag=TAG_A, rating=3000),
                                   RankingEntry(rank=2, tag=TAG_B, rating=2990)])


def test_purge_before_removes_whole_season_with_guards(storage):
    """M27 : `battles` < C supprimées si le passage créateur est archivé ; à C exactement gardée ;
    sans `archive_ref` gardée et comptée ; `player_rankings` des passages `started_at < C`
    supprimées ; `collection_runs`, `players`, `quality_daily` intactes ; idempotente."""
    october = _run(storage, datetime(2026, 10, 20, 12, 17, tzinfo=timezone.utc), archived=True)
    no_archive = _run(storage, datetime(2026, 10, 21, 12, 17, tzinfo=timezone.utc), archived=False)
    november = _run(storage, datetime(2026, 11, 3, 12, 17, tzinfo=timezone.utc), archived=True)
    for run_id in (october, no_archive, november):
        _rank(storage, run_id)
    one_s_before = battle(october, at=C_NOV - timedelta(seconds=1))
    mid_october = battle(october, at=datetime(2026, 10, 15, 20, tzinfo=timezone.utc), tags=(TAG_A, TAG_D))
    at_cutoff = battle(october, at=C_NOV, tags=(TAG_B, TAG_D) if TAG_B < TAG_D else (TAG_D, TAG_B))
    unarchived = battle(no_archive, at=datetime(2026, 10, 21, 10, tzinfo=timezone.utc))
    later = battle(november, at=datetime(2026, 11, 3, 11, tzinfo=timezone.utc))
    storage.upsert_battles([one_s_before, mid_october, at_cutoff, unarchived, later])
    storage.save_players([PlayerState(tag=TAG_A, last_battle_time_seen=C_NOV, last_fetch_run_id=october,
                                      first_seen_run_id=october)])
    storage.upsert_quality_daily(date(2026, 10, 20), quality_row(runs_ok=1))
    runs_before = runs_by_id(storage)

    result = storage.purge_before(C_NOV)
    assert (result.battles_deleted, result.rankings_deleted, result.kept_no_archive) == (2, 4, 1)
    ids = [one_s_before, mid_october, at_cutoff, unarchived, later]
    kept = storage.get_battles(b.battle_id for b in ids)
    assert set(kept) == {at_cutoff.battle_id, unarchived.battle_id, later.battle_id}
    assert storage.previous_ranking_tags(november + 1) == {TAG_A, TAG_B}  # classement de novembre gardé
    assert storage.previous_ranking_tags(november) == set()  # ceux d'octobre supprimés
    assert runs_by_id(storage) == runs_before
    assert set(storage.get_players([TAG_A])) == {TAG_A}
    assert storage.get_quality_daily(date(2026, 10, 20))["runs_ok"] == 1

    again = storage.purge_before(C_NOV)  # idempotente : rien de plus, la garde compte toujours
    assert (again.battles_deleted, again.rankings_deleted, again.kept_no_archive) == (0, 0, 1)


def test_purge_before_refuses_naive_cutoff(storage):
    with pytest.raises(ValueError):
        storage.purge_before(C_NOV.replace(tzinfo=None))


def test_merge_run_notes_targets_one_run(storage):
    """M27 : `notes.retention` fusionné dans les `notes` du passage (gh_run_id, gh_run_attempt)."""
    mine = storage.begin_run(run_metrics(T0, gh_run_id=41, gh_run_attempt=2, notes={"calendar": {"x": 1}}))
    other = storage.begin_run(run_metrics(T0 + timedelta(hours=3), gh_run_id=41, gh_run_attempt=1))
    trace = {"retention": {"cutoff": "2026-11-02T08:00:00Z", "battles_deleted": 3, "rankings_deleted": 0,
                           "kept_no_archive": 0}}
    assert storage.merge_run_notes(41, 2, trace) is True
    runs = runs_by_id(storage)
    assert runs[mine].notes == {"calendar": {"x": 1}, **trace}
    assert "retention" not in (runs[other].notes or {})
    assert runs[mine].status == RunStatus.ABANDONED  # aucune autre colonne touchée
    assert storage.merge_run_notes(99, 1, trace) is False


# --------------------------------------------------------------------------- T28, T29 : agrégats de cartes


def test_battles_between_half_open_and_sorted(storage):
    run_id = storage.begin_run(run_metrics())
    first = battle(run_id, at=T0)
    second = battle(run_id, at=T0 + timedelta(hours=1), tags=(TAG_A, TAG_D))
    at_end = battle(run_id, at=T0 + timedelta(hours=2))
    storage.upsert_battles([at_end, second, first])
    got = storage.battles_between(T0, T0 + timedelta(hours=2))
    assert [b.battle_id for b in got] == [first.battle_id, second.battle_id]
    assert got[0] == storage.get_battles([first.battle_id])[first.battle_id]
    with pytest.raises(ValueError):
        storage.battles_between(T0.replace(tzinfo=None), T0)


def _card_rows(day: date, cards: tuple[int, ...] = (26000000, 26000001), segment: int = 100,
               method: str = config.CARD_STATS_METHOD):
    meta = {"partial_day": False, "hours": 24, "config_hash": "abc", "computed_at": T0, "method": method}
    stats = [{"season_id": "2026-11", "day": day, "segment": segment, "card_id": c, "appearances": 3,
              "mirror_appearances": 1, "wins": 1, "losses": 1, "draws": 0, "wins_opp_out": 1,
              "losses_opp_out": 0, "evo_appearances": 1, "hero_appearances": 0, "variant_known": 2,
              "games_wr_w2": 2, "games_opp_out_w2": 1, **meta}
             for c in cards]
    totals = [{"season_id": "2026-11", "day": day, "segment": segment, "decks": 3, "sides_raw": 3,
               "sides_unranked": 1, "wins": 2, "losses": 1, "draws": 0, "wins_opp_out": 1,
               "losses_opp_out": 0, "variant_known": 2, "decks_w2": 3, "games_w2": 3, "games_opp_out_w2": 1,
               **meta}]
    return stats, totals


def _weighted_rows(day: date):
    """D108 : poids non dyadiques 10/12 (joueur à 12 parties, gagne hors segment) et 10/14 = 5/7 (joueur à
    14 parties, perd dans le segment), sommes exactes arrondies à 6 décimales comme les écrit `analyze`."""
    from decimal import Decimal

    from tracker.analyze import round_weight

    w12, w14 = Fraction(10, 12), Fraction(10, 14)
    r = round_weight
    stats, totals = _card_rows(day, cards=(26000000,))
    stats[0].update(appearances=r(w12 + w14), mirror_appearances=Decimal(0), wins=r(w12), losses=r(w14),
                    draws=Decimal(0), wins_opp_out=r(w12), losses_opp_out=Decimal(0), evo_appearances=Decimal(0),
                    hero_appearances=Decimal(0), variant_known=r(w14), games_wr_w2=r(w12 ** 2 + w14 ** 2),
                    games_opp_out_w2=r(w12 ** 2))
    totals[0].update(decks=r(w12 + w14), sides_raw=2, sides_unranked=r(w12), wins=r(w12), losses=r(w14),
                     draws=Decimal(0), wins_opp_out=r(w12), losses_opp_out=Decimal(0), variant_known=r(w14),
                     decks_w2=r(w12 ** 2 + w14 ** 2), games_w2=r(w12 ** 2 + w14 ** 2), games_opp_out_w2=r(w12 ** 2))
    assert str(totals[0]["decks"]) == "1.547619" and str(totals[0]["decks_w2"]) == "1.204649"
    return stats, totals


def test_card_daily_weighted_counts_roundtrip(storage):
    """D108, ARCHITECTURE §5.4 : comptes pondérés relus en `Decimal` à 6 décimales, égaux dans les deux
    stockages ; `sides_raw` entier ; `method` relue."""
    from decimal import Decimal

    from tracker.storage.base import CARD_DAILY_STATS_DECIMALS, CARD_DAILY_TOTALS_DECIMALS

    d1 = date(2026, 11, 13)
    stats, totals = _weighted_rows(d1)
    storage.upsert_card_daily([d1], stats, totals)
    got_s, got_t = storage.get_card_daily(d1, d1 + timedelta(days=1))
    for got, want, cols in ((got_s[0], stats[0], CARD_DAILY_STATS_DECIMALS),
                            (got_t[0], totals[0], CARD_DAILY_TOTALS_DECIMALS)):
        for col in cols:
            assert isinstance(got[col], Decimal) and got[col] == want[col], col
            assert got[col].as_tuple().exponent == -6, col
        assert got["method"] == config.CARD_STATS_METHOD
    assert got_t[0]["sides_raw"] == 2 and type(got_t[0]["sides_raw"]) is int
    assert str(got_t[0]["decks"]) == "1.547619" and str(got_s[0]["mirror_appearances"]) == "0.000000"


def test_card_daily_methods(storage):
    """M41 v2.13 : méthodes distinctes des lignes d'une saison, à partir d'un jour."""
    assert storage.card_daily_methods("2026-11") == set()
    d1, d2 = date(2026, 11, 13), date(2026, 11, 14)
    s1, t1 = _card_rows(d1, method="recent_cap_v1")
    s2, t2 = _card_rows(d2)
    storage.upsert_card_daily([d1, d2], s1 + s2, t1 + t2)
    assert storage.card_daily_methods("2026-11") == {"recent_cap_v1", config.CARD_STATS_METHOD}
    assert storage.card_daily_methods("2026-11", d2) == {config.CARD_STATS_METHOD}
    assert storage.card_daily_methods("2026-12") == set()
    s3, _ = _card_rows(d2, method="recent_cap_v1")
    storage.upsert_card_daily([d2], s3, t2)  # stats seules d'une autre méthode : vues aussi
    assert storage.card_daily_methods("2026-11", d2) == {"recent_cap_v1", config.CARD_STATS_METHOD}


def test_upsert_card_daily_replaces_whole_days(storage):
    d1, d2 = date(2026, 11, 13), date(2026, 11, 14)
    s1, t1 = _card_rows(d1)
    s2, t2 = _card_rows(d2)
    storage.upsert_card_daily([d1, d2], s1 + s2, t1 + t2)
    s2b, t2b = _card_rows(d2, cards=(26000005,))
    storage.upsert_card_daily([d2], s2b, t2b)  # la carte 26000000 du 14 disparaît
    stats, totals = storage.get_card_daily(d1, d2 + timedelta(days=1))
    assert [(r["day"], r["card_id"]) for r in stats] == [
        ("2026-11-13", 26000000), ("2026-11-13", 26000001), ("2026-11-14", 26000005)]
    assert [r["day"] for r in totals] == ["2026-11-13", "2026-11-14"]
    assert stats[0] == {**s1[0], "day": "2026-11-13", "computed_at": T0.isoformat()}
    assert set(totals[0]) == set(CARD_DAILY_TOTALS_COLUMNS)
    assert storage.get_card_daily(d2, d2 + timedelta(days=1))[0] == [stats[2]]
    storage.upsert_card_daily([d2], [], [])  # jour vidé
    assert storage.get_card_daily(d2, d2 + timedelta(days=1)) == ([], [])


def test_card_totals_last_day(storage):
    """M27 (garde de gel) : dernier jour des lignes `card_daily_totals` d'une saison, `None` sans ligne ;
    les lignes `card_daily_stats` seules ne comptent pas ; suit les remplacements de jours."""
    assert storage.card_totals_last_day("2026-11") is None
    d1, d2, d3 = date(2026, 11, 13), date(2026, 11, 14), date(2026, 11, 15)
    s1, t1 = _card_rows(d1)
    s2, t2 = _card_rows(d2)
    storage.upsert_card_daily([d1, d2], s1 + s2, t1 + t2)
    s3, _ = _card_rows(d3)
    storage.upsert_card_daily([d3], s3, [])  # stats sans totaux : ignorées
    other = [{**r, "season_id": "2026-12", "day": date(2026, 12, 8)} for r in _card_rows(d1)[1]]
    storage.upsert_card_daily([date(2026, 12, 8)], [], other)
    assert storage.card_totals_last_day("2026-11") == d2
    assert storage.card_totals_last_day("2026-12") == date(2026, 12, 8)
    assert storage.card_totals_last_day("2026-10") is None
    storage.upsert_card_daily([d2], [], [])  # jour vidé
    assert storage.card_totals_last_day("2026-11") == d1


@pytest.mark.parametrize("bad", ["unknown_column", "missing_column", "day_outside", "sides_capped",
                                 "no_method", "bad_method", "m33", "w2_above_w", "decks_above_raw",
                                 "raw_not_int", "results"])
def test_upsert_card_daily_rejects_bad_rows(storage, bad):
    """Colonnes exactes (`sides_capped` est refusée) et contraintes de ligne de la migration 4, même refus
    sans écriture par les deux stockages (D25)."""
    from decimal import Decimal

    d1 = date(2026, 11, 13)
    stats, totals = _card_rows(d1)
    storage.upsert_card_daily([d1], stats, totals)
    new_stats, new_totals = _card_rows(d1, cards=(26000009,))
    if bad == "unknown_column":
        new_stats[0]["usage"] = 0.5
    elif bad == "missing_column":
        del new_totals[0]["sides_unranked"]
    elif bad == "sides_capped":
        new_totals[0]["sides_capped"] = 0
    elif bad == "no_method":
        del new_stats[0]["method"]
    elif bad == "bad_method":
        new_totals[0]["method"] = "Player-Weight"
    elif bad == "m33":  # wins + losses + draws + Mi = A à 5 × 10⁻⁶ près : 10⁻⁵ refusé
        new_stats[0]["wins"] = Decimal("1.00001")
    elif bad == "w2_above_w":
        new_totals[0]["decks_w2"] = Decimal("3.1")
    elif bad == "decks_above_raw":
        new_totals[0]["sides_raw"] = 2
    elif bad == "raw_not_int":
        new_totals[0]["sides_raw"] = Decimal("3.5")
    elif bad == "results":
        new_totals[0]["draws"] = Decimal("0.5")
    days = [date(2026, 11, 14)] if bad == "day_outside" else [d1]
    with pytest.raises(ValueError):
        storage.upsert_card_daily(days, new_stats, new_totals)
    got, _ = storage.get_card_daily(d1, d1 + timedelta(days=1))
    assert [r["card_id"] for r in got] == [26000000, 26000001]  # rien n'a été écrit


def _migration_columns(table: str) -> list[str]:
    """Colonnes de `table` dans l'ordre du schéma : `create table` (une seule migration), puis, migration
    par migration dans l'ordre des noms, les `add column` (en fin de table) et `drop column` (D108,
    migration 4)."""
    pattern = re.compile(
        rf"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?{table}\s*\((.*?)\n\);", re.I | re.S)
    bodies = [m.group(1) for f in sorted(MIGRATIONS.glob("*.sql")) for m in pattern.finditer(f.read_text())]
    assert len(bodies) == 1, f"{table} doit être créée par une seule migration"
    columns = []
    for line in bodies[0].splitlines():
        line = line.split("--", 1)[0].strip()
        if line and line.split()[0].strip('",').lower() not in _CONSTRAINT_WORDS and not line.startswith(")"):
            if re.match(r"^[a-z_][a-z_0-9]*\s+(text|date|smallint|integer|bigint|boolean|timestamptz)\b", line):
                columns.append(line.split()[0])
    alter = re.compile(
        rf"alter\s+table\s+(?:public\.)?{table}\s+(add|drop)\s+column\s+(?:if\s+(?:not\s+)?exists\s+)?([a-z_0-9]+)",
        re.I)
    for f in sorted(MIGRATIONS.glob("*.sql")):
        text = "\n".join(line.split("--", 1)[0] for line in f.read_text().splitlines())
        for action, name in alter.findall(text):
            if action.lower() == "add" and name not in columns:
                columns.append(name)
            elif action.lower() == "drop" and name in columns:
                columns.remove(name)
    return columns


def test_card_daily_columns_match_migration():
    assert tuple(_migration_columns("card_daily_stats")) == CARD_DAILY_STATS_COLUMNS
    assert tuple(_migration_columns("card_daily_totals")) == CARD_DAILY_TOTALS_COLUMNS


def test_previous_migration_untouched():
    """La migration MVP n'est pas modifiée : les droits `anon` changent dans une migration à part ; une
    seule migration **crée** `card_daily_stats` (la migration 4, D108, la modifie sans la recréer)."""
    text = (MIGRATIONS / "20261112000000_mvp_schema.sql").read_text()
    assert "anon_read_battles" in text and "card_daily" not in text
    create = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?card_daily_stats\b", re.I)
    later = [f for f in sorted(MIGRATIONS.glob("*.sql")) if create.search(f.read_text())]
    assert len(later) == 1 and later[0].name > "20261112000000_mvp_schema.sql"


def test_card_daily_sides_capped_dropped_by_migration_4():
    """D108 : `sides_capped` retirée, `sides_raw` et `method` ajoutées par la migration 4."""
    assert "sides_capped" not in _migration_columns("card_daily_totals")
    assert _migration_columns("card_daily_totals")[-2:] == ["sides_raw", "method"]
    assert _migration_columns("card_daily_stats")[-3:] == ["games_wr_w2", "games_opp_out_w2", "method"]


ANON_READABLE = ("card_daily_stats", "card_daily_totals", "quality_daily")
ANON_FORBIDDEN = ("battles", "players", "player_rankings", "collection_runs", "season_summary")


def test_anon_reads_only_aggregates():
    """§10.9, Q20 : en `set role anon`, lecture des agrégats seulement, aucune écriture."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL absent : droits anon non vérifiés")
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SET ROLE anon")
        try:
            for table in ANON_READABLE:
                conn.execute(f"SELECT count(*) FROM {table}").fetchone()
            for table in ANON_FORBIDDEN:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(f"SELECT 1 FROM {table} LIMIT 1")
            writes = [
                "INSERT INTO card_daily_totals (season_id, day, segment, decks, sides_raw, sides_unranked, "
                "wins, losses, draws, wins_opp_out, losses_opp_out, variant_known, partial_day, hours, "
                "config_hash, computed_at, decks_w2, games_w2, games_opp_out_w2, method) VALUES ('2026-11', "
                "'2026-11-13', 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, false, 24, 'x', now(), 0, 0, 0, 'player_weight_v1')",
                "UPDATE card_daily_stats SET wins = 0",
                "DELETE FROM card_daily_totals",
                "DELETE FROM quality_daily",
                "INSERT INTO battles (battle_id) VALUES (1)",
                "TRUNCATE card_daily_stats",
                "INSERT INTO season_summary (season_id) VALUES ('2026-12')",
                "DELETE FROM season_summary",
            ]
            for sql in writes:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(sql)
        finally:
            conn.execute("RESET ROLE")


# --------------------------------------------------------------------------- T64 : bilan de saison (M49, M59)


def test_get_card_totals_one_season_sorted(storage):
    """M59 (4a) : lignes `card_daily_totals` d'une seule saison, triées par (`day`, `segment`), au format de
    `get_card_daily` (`computed_at`, `method` et `sides_raw` compris) ; `card_daily_stats` n'est pas lue."""
    assert storage.get_card_totals("2026-11") == []
    d1, d2 = date(2026, 11, 13), date(2026, 11, 14)
    s2, t2a = _card_rows(d2, segment=500)
    _, t2b = _card_rows(d2, segment=100, method="recent_cap_v1")
    s1, t1 = _card_rows(d1, segment=1000)
    other = [{**r, "season_id": "2026-12", "day": date(2026, 12, 8)} for r in _card_rows(d1)[1]]
    storage.upsert_card_daily([d1, d2, date(2026, 12, 8)], s1 + s2, t2a + t1 + t2b + other)
    storage.upsert_card_daily([date(2026, 11, 15)], _card_rows(date(2026, 11, 15))[0], [])  # stats seules
    got = storage.get_card_totals("2026-11")
    assert [(r["day"], r["segment"]) for r in got] == [("2026-11-13", 1000), ("2026-11-14", 100),
                                                       ("2026-11-14", 500)]
    assert got == [r for r in storage.get_card_daily(d1, date(2026, 11, 16))[1]
                   if r["season_id"] == "2026-11"]
    assert set(got[0]) == set(CARD_DAILY_TOTALS_COLUMNS)
    assert [r["method"] for r in got] == [config.CARD_STATS_METHOD, "recent_cap_v1", config.CARD_STATS_METHOD]
    assert datetime.fromisoformat(got[0]["computed_at"]) == T0 and got[0]["sides_raw"] == 3
    assert [r["day"] for r in storage.get_card_totals("2026-12")] == ["2026-12-08"]
    assert storage.get_card_totals("2026-10") == []


def test_quality_daily_between_half_open(storage):
    """M49 : lignes `quality_daily` de [since, until), indexées par `date`, comme `get_quality_daily`."""
    days = [date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 4), date(2026, 11, 5)]
    assert storage.quality_daily_between(days[0], days[-1]) == {}
    for i, day in enumerate(days):
        storage.upsert_quality_daily(day, quality_row(is_valid=bool(i % 2), reasons=[f"r{i}"]))
    got = storage.quality_daily_between(days[1], days[3])
    assert list(got) == [days[1], days[2]]  # 03/11 sans ligne : absent ; 05/11 = borne haute exclue
    for day, row in got.items():
        assert row == storage.get_quality_daily(day)
    assert got[days[2]]["is_valid"] is False and got[days[2]]["reasons"] == ["r2"]
    assert storage.quality_daily_between(days[3], days[3]) == {}


def season_summary(**kw) -> dict[str, object]:
    """Témoin valide (migration 5) ; horodatages aware, relus en ISO 8601 UTC."""
    row: dict[str, object] = {
        "season_id": "2026-12",
        "schema": config.SEASON_SUMMARY_SCHEMA,
        "content_sha256": "0123456789abcdef" * 4,
        "bytes": 812_345,
        "source": "archive_replay",
        "last_run_id": 4321,
        "last_run_started_at": datetime(2027, 1, 7, 2, 17, 5, 123456, tzinfo=timezone.utc),
        "validated_at": datetime(2027, 1, 7, 4, 1, 30, tzinfo=timezone(timedelta(hours=1))),
        "git_commit": "89abcdef" * 5,
    }
    row.update(kw)
    return row


def _iso(row: dict[str, object]) -> dict[str, object]:
    out = dict(row)
    for name in ("last_run_started_at", "validated_at"):
        value = out[name]
        if isinstance(value, datetime):
            out[name] = value.astimezone(timezone.utc).isoformat()
    return out


def test_season_summary_roundtrip(storage):
    """M59 (7), ARCHITECTURE §6.3 : aller-retour du témoin, toutes colonnes, horodatages en ISO 8601 UTC."""
    assert storage.get_season_summary("2026-12") is None
    row = season_summary()
    storage.upsert_season_summary(row)
    got = storage.get_season_summary("2026-12")
    assert got == _iso(row)
    assert set(got) == set(SEASON_SUMMARY_COLUMNS)
    assert got["validated_at"] == "2027-01-07T03:01:30+00:00"
    assert type(got["bytes"]) is int and type(got["last_run_id"]) is int
    assert storage.get_season_summary("2026-11") is None
    # Une ligne relue se réécrit telle quelle (horodatages ISO acceptés).
    storage.upsert_season_summary(got)
    assert storage.get_season_summary("2026-12") == got


def test_season_summary_upsert_replaces(storage):
    """Remplacement d'un bilan validé (décision `D…`) : la ligne de la saison est remplacée, les autres
    saisons ne bougent pas."""
    first = season_summary(season_id="2026-11", last_run_id=10)
    storage.upsert_season_summary(first)
    storage.upsert_season_summary(season_summary())
    new = season_summary(content_sha256="f" * 64, bytes=900_000, last_run_id=4400, git_commit="1" * 40,
                         validated_at=datetime(2027, 1, 9, 4, 0, tzinfo=timezone.utc),
                         last_run_started_at="2027-01-08T02:17:00+00:00", schema="season_summary/2")
    storage.upsert_season_summary(new)
    assert storage.get_season_summary("2026-12") == _iso(new)
    assert storage.get_season_summary("2026-11") == _iso(first)


# Lignes refusées : chaque contrainte `check` de la migration 5 (et les colonnes exactes). Les mêmes
# valeurs sont refusées par Postgres lui-même (`test_season_summary_checks_match_migration`).
SEASON_SUMMARY_BAD = {
    "season_13": {"season_id": "2026-13"},
    "season_00": {"season_id": "2026-00"},
    "season_short": {"season_id": "2026-1"},
    "season_newline": {"season_id": "2026-12\n"},
    "schema_other": {"schema": "season-summary/1"},
    "schema_no_version": {"schema": "season_summary/"},
    "sha_upper": {"content_sha256": "0123456789ABCDEF" * 4},
    "sha_short": {"content_sha256": "0" * 63},
    "sha_not_hex": {"content_sha256": "g" * 64},
    "bytes_zero": {"bytes": 0},
    "bytes_negative": {"bytes": -1},
    "bytes_overflow": {"bytes": 2**31},
    "source_db": {"source": "db"},
    "run_zero": {"last_run_id": 0},
    "commit_short": {"git_commit": "a" * 39},
    "commit_upper": {"git_commit": "A" * 40},
    "started_null": {"last_run_started_at": None},
    "validated_null": {"validated_at": None},
}
SEASON_SUMMARY_PY_ONLY = {  # refusés par le code seulement (types et colonnes, pas des `check` SQL)
    "naive": {"validated_at": datetime(2027, 1, 7, 4, 0)},
    "naive_iso": {"last_run_started_at": "2027-01-07T02:17:00"},
    "bytes_bool": {"bytes": True},
    "bytes_str": {"bytes": "812345"},
    "unknown_column": {"computed_at": T0},
    "missing_column": None,
}


@pytest.mark.parametrize("bad", sorted(SEASON_SUMMARY_BAD) + sorted(SEASON_SUMMARY_PY_ONLY))
def test_upsert_season_summary_rejects_bad_rows(storage, bad):
    """Mêmes refus que la migration 5 sur les deux stockages, sans rien écrire (D25) : ni ligne créée, ni
    témoin existant remplacé."""
    if bad == "missing_column":
        row = season_summary()
        del row["git_commit"]
    else:
        row = season_summary(**{**SEASON_SUMMARY_BAD, **SEASON_SUMMARY_PY_ONLY}[bad])
    with pytest.raises(ValueError, match="season_summary"):
        storage.upsert_season_summary(row)
    assert storage.get_season_summary(row.get("season_id", "2026-12")) is None
    good = season_summary(season_id="2026-11")
    storage.upsert_season_summary(good)
    with pytest.raises(ValueError, match="season_summary"):
        storage.upsert_season_summary({**row, "season_id": "2026-11"} if "season_id" not in
                                      SEASON_SUMMARY_BAD.get(bad, {}) else row)
    assert storage.get_season_summary("2026-11") == _iso(good)


@pytest.mark.parametrize("bad", sorted(SEASON_SUMMARY_BAD))
def test_season_summary_checks_match_migration(bad):
    """Les refus du code sont ceux de la base : la même ligne, insérée en SQL sans passer par le code, est
    refusée par Postgres (contrainte `check`, `not null` ou dépassement d'`integer`) ; la ligne valide passe."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL absent : contraintes SQL de season_summary non vérifiées")
    import psycopg

    cols = ", ".join(SEASON_SUMMARY_COLUMNS)
    sql = f"INSERT INTO season_summary ({cols}) VALUES ({', '.join(['%s'] * len(SEASON_SUMMARY_COLUMNS))})"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("TRUNCATE season_summary")
        row = season_summary(**SEASON_SUMMARY_BAD[bad])
        with pytest.raises((psycopg.IntegrityError, psycopg.DataError)):
            conn.execute(sql, tuple(row[c] for c in SEASON_SUMMARY_COLUMNS))
        good = season_summary()
        conn.execute(sql, tuple(good[c] for c in SEASON_SUMMARY_COLUMNS))
        conn.execute("TRUNCATE season_summary")


def test_season_summary_columns_match_migration():
    """Colonnes du témoin = celles de la migration 5, dans l'ordre du schéma ; table créée par une seule
    migration ; la valeur `source` admise par le code est celle du `check` SQL."""
    from tracker.storage.base import SEASON_SUMMARY_SOURCE

    assert tuple(_migration_columns("season_summary")) == SEASON_SUMMARY_COLUMNS
    text = (MIGRATIONS / "20261206000000_season_summary.sql").read_text()
    assert f"check (source = '{SEASON_SUMMARY_SOURCE}')" in text
