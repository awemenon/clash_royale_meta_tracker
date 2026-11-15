"""T22 — déduplication tolérante ±2 s (M9, M10, M11, M12, M16, M19 ; spec §9.3, ARCHITECTURE §3.1).

Chaque cas est joué **deux fois** sur FileStorage, logs lus dans l'ordre direct puis inverse
(classement servi dans l'ordre inverse, mêmes rangs) : résultat identique exigé (lignes, compteurs,
`notes.dedup`). Les passages passent par `collect._run_pass` (mêmes étapes que la collecte) avec une
lecture simulée : aucun réseau.
"""

from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone

import pytest

from conftest import TAG_A, TAG_B, TAG_D, load_fixture
from test_collect import FakeClock
from tracker import collect, config
from tracker.fetch import FetchResult, RankingResult, fetch_ranking
from tracker.ids import battle_id
from tracker.models import ApiResult, CallOutcome, RunStatus
from tracker.storage.files import FileStorage

TYPE = config.RETAINED_BATTLE_TYPES[0]
OTHER_TYPE = "pathOfLegendBis"  # second type retenu, ajouté par monkeypatch pour le cas « clé »
T = datetime(2026, 11, 13, 11, 0, 0, tzinfo=timezone.utc)  # heure du combat
RUN_AT = datetime(2026, 11, 13, 12, 17, 30, tzinfo=timezone.utc)  # heure des passages
RANKS = {TAG_A: 1, TAG_B: 2, TAG_D: 3}
DIRECT = [TAG_A, TAG_B, TAG_D]
ORDERS = {"direct": DIRECT, "inverse": DIRECT[::-1]}
TEMPLATE = load_fixture("battlelog_20RQJ8PY.json")[0]  # pathOfLegend, A contre B
COUNTERS = ("retained_seen", "battles_new", "battles_dup_intra_run", "battles_dup_prev_runs",
            "cross_seen", "merge_conflicts", "quasi_duplicates")


def s(seconds: int) -> timedelta:
    return timedelta(seconds=seconds)


def bid(at: datetime, kind: str = TYPE) -> int:
    return battle_id(at, kind, TAG_A, TAG_B)


def view(at: datetime, observer: str, *, kind: str = TYPE, alt_deck: bool = False) -> dict:
    """Entrée du battlelog de `observer` (A ou B) pour le combat A contre B à `at`."""
    assert TEMPLATE["team"][0]["tag"] == TAG_A and TEMPLATE["opponent"][0]["tag"] == TAG_B
    entry = copy.deepcopy(TEMPLATE)
    side_a, side_b = entry["team"][0], entry["opponent"][0]
    if alt_deck:
        side_a["cards"][0]["id"] = 26000001  # deck différent (carte absente du deck d'origine)
    entry["type"] = kind
    entry["battleTime"] = at.strftime("%Y%m%dT%H%M%S.000Z")
    entry["team"], entry["opponent"] = ([side_a], [side_b]) if observer == TAG_A else ([side_b], [side_a])
    return entry


def ranking_page(order: list[str]) -> dict:
    return {"items": [{"tag": tag, "rank": RANKS[tag], "eloRating": 3000 - RANKS[tag]} for tag in order]}


def play(storage, logs: dict[str, list[dict]], order: list[str], *, at: datetime = RUN_AT, out=None):
    """Un passage : classement dans l'ordre `order`, logs lus dans cet ordre (entrées aussi)."""

    async def read(m, deadline):
        ranking = RankingResult(entries=[], raw_pages=[], readable=True)
        await fetch_ranking(collect._ArchivedRankingApi([ranking_page(order)]), ranking)  # type: ignore[arg-type]
        fetch = FetchResult(ranking)
        for tag in order:
            log = list(logs.get(tag, []))
            fetch.battlelogs[tag] = ApiResult(CallOutcome.OK, 200, payload=log if order == DIRECT else log[::-1])
        return fetch

    clock = FakeClock(at)
    return asyncio.run(collect._run_pass(storage, read, collect.process_fetch, out, trigger="manual",
                                         now=clock.utc, monotonic=clock, env={}, secrets=()))


def assert_m9(storage: FileStorage) -> None:
    """Invariant M9 : `battle_id = id(battle_time, battle_type, tag_a, tag_b)` sur toute ligne."""
    for row in storage.all_battles():
        assert row.battle_id == battle_id(row.battle_time, row.battle_type, row.tag_a, row.tag_b)


def summary(outcome) -> dict:
    m = outcome.metrics
    return {**{name: getattr(m, name) for name in COUNTERS}, "dedup": m.notes["dedup"], "status": m.status}


def scenario(tmp_path, passes, *, name: str = "s"):
    """Joue `passes` (liste de dicts tag → entrées) dans les deux ordres ; vérifie que lignes,
    compteurs et `notes.dedup` sont identiques et M9 ; renvoie (lignes, résumés, stockage direct)."""
    results = {}
    for label, order in ORDERS.items():
        storage = FileStorage(tmp_path / f"{name}-{label}")
        outcomes = [play(storage, logs, order, at=RUN_AT + i * timedelta(hours=config.COLLECT_INTERVAL_H))
                    for i, logs in enumerate(passes)]
        assert_m9(storage)
        results[label] = (storage.all_battles(), [summary(o) for o in outcomes], storage)
    assert results["direct"][:2] == results["inverse"][:2]
    return results["direct"]


@pytest.fixture(autouse=True)
def relaxed(monkeypatch):
    """Petit classement (3 joueurs) accepté : seul M12 fait varier le statut."""
    monkeypatch.setattr(config, "RANKING_MIN_SIZE", 1)


# ---------------------------------------------------------------------------
# Critères §9.3 / T22
# ---------------------------------------------------------------------------


def test_same_pass_one_second_apart_is_one_battle(tmp_path):
    rows, (m,), _ = scenario(tmp_path, [{TAG_A: [view(T + s(1), TAG_A)], TAG_B: [view(T, TAG_B)]}])
    (row,) = rows
    assert (row.battle_time, row.battle_id) == (T, bid(T))
    assert row.seen_by_a and row.seen_by_b
    assert (m["battles_new"], m["battles_dup_intra_run"], m["cross_seen"]) == (1, 1, 1)
    assert m["dedup"] == {"time_shift_merges": 1, "dt_hist": {"1": 1}, "ambiguous": 0}
    assert m["merge_conflicts"] == 0 and m["quasi_duplicates"] == 0 and m["status"] == RunStatus.OK


def test_tolerance_bound_two_seconds_is_one_battle(tmp_path):
    rows, (m,), _ = scenario(tmp_path, [{TAG_A: [view(T + s(2), TAG_A)], TAG_B: [view(T, TAG_B)]}])
    assert [r.battle_time for r in rows] == [T]
    assert m["dedup"]["dt_hist"] == {"2": 1} and m["battles_new"] == 1


def test_three_seconds_are_two_battles_and_a_quasi_duplicate(tmp_path):
    rows, (m,), _ = scenario(tmp_path, [{TAG_A: [view(T + s(3), TAG_A)], TAG_B: [view(T, TAG_B)]}])
    assert [r.battle_time for r in rows] == [T, T + s(3)]
    assert m["battles_new"] == 2 and m["dedup"]["time_shift_merges"] == 0
    assert m["quasi_duplicates"] == 1 and m["status"] == RunStatus.DEGRADED


def test_late_side_older_in_later_pass_keeps_row(tmp_path):
    """Passage 1 : A seul à t + 1 → ligne id(t + 1) ; passage 2 : B à t → 0 insertion, ligne
    inchangée (battle_id, battle_time = t + 1), seen_by_b = true."""
    rows, (m1, m2), _ = scenario(tmp_path, [{TAG_A: [view(T + s(1), TAG_A)]}, {TAG_B: [view(T, TAG_B)]}])
    (row,) = rows
    assert (row.battle_id, row.battle_time) == (bid(T + s(1)), T + s(1))
    assert row.seen_by_a and row.seen_by_b
    assert m1["battles_new"] == 1
    assert (m2["battles_new"], m2["battles_dup_prev_runs"]) == (0, 1)
    assert m2["dedup"] == {"time_shift_merges": 1, "dt_hist": {"1": 1}, "ambiguous": 0}


def test_late_side_newer_in_later_pass_keeps_row(tmp_path):
    rows, (_, m2), _ = scenario(tmp_path, [{TAG_A: [view(T, TAG_A)]}, {TAG_B: [view(T + s(2), TAG_B)]}])
    (row,) = rows
    assert (row.battle_id, row.battle_time) == (bid(T), T) and row.seen_by_b
    assert (m2["battles_new"], m2["battles_dup_prev_runs"]) == (0, 1)
    assert m2["dedup"]["dt_hist"] == {"2": 1}


@pytest.mark.parametrize("delta, alt_deck", [(90, False), (60, True)])
def test_quick_rematch_is_two_battles(tmp_path, delta, alt_deck):
    logs = {
        TAG_A: [view(T, TAG_A), view(T + s(delta), TAG_A, alt_deck=alt_deck)],
        TAG_B: [view(T, TAG_B), view(T + s(delta), TAG_B, alt_deck=alt_deck)],
    }
    rows, (m,), _ = scenario(tmp_path, [logs])
    assert [r.battle_time for r in rows] == [T, T + s(delta)]
    assert all(r.seen_by_a and r.seen_by_b for r in rows)
    assert m["battles_new"] == 2 and m["battles_dup_intra_run"] == 2 and m["cross_seen"] == 2
    assert m["dedup"] == {"time_shift_merges": 0, "dt_hist": {}, "ambiguous": 0}
    assert m["merge_conflicts"] == 0


def test_type_is_part_of_the_key(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RETAINED_BATTLE_TYPES", (TYPE, OTHER_TYPE))
    rows, (m,), _ = scenario(tmp_path, [{TAG_A: [view(T, TAG_A)], TAG_B: [view(T, TAG_B, kind=OTHER_TYPE)]}])
    assert sorted(r.battle_type for r in rows) == sorted([TYPE, OTHER_TYPE])
    assert m["battles_new"] == 2 and m["cross_seen"] == 0


def test_deck_difference_within_tolerance_is_a_merge_conflict(tmp_path):
    rows, (m,), _ = scenario(
        tmp_path, [{TAG_A: [view(T + s(1), TAG_A, alt_deck=True)], TAG_B: [view(T, TAG_B)]}]
    )
    (row,) = rows
    anchor = collect.normalize_battle(view(T, TAG_B), TAG_B, {}, None)
    assert (row.battle_time, row.deck_a, row.deck_b) == (T, anchor.deck_a, anchor.deck_b)  # version de l'ancre
    assert m["merge_conflicts"] == 1 and m["battles_new"] == 1


def test_ambiguous_attaches_to_earliest_nearest_row(tmp_path):
    """Lignes à t − 2 et t + 2 (passage 1), observation à t (passage 2) → rattachement à t − 2."""
    first = {TAG_A: [view(T - s(2), TAG_A)], TAG_B: [view(T + s(2), TAG_B)]}
    rows, (m1, m2), _ = scenario(tmp_path, [first, {TAG_D: [], TAG_A: [view(T, TAG_A)]}])
    assert [r.battle_time for r in rows] == [T - s(2), T + s(2)]
    assert m1["battles_new"] == 2 and m1["quasi_duplicates"] == 1  # 4 s d'écart : M12 le signale
    assert (m2["battles_new"], m2["battles_dup_prev_runs"]) == (0, 1)
    assert m2["dedup"] == {"time_shift_merges": 1, "dt_hist": {"2": 1}, "ambiguous": 1}
    early, late = rows
    assert early.seen_by_a and not early.seen_by_b  # A est le côté qui l'avait déjà vu
    assert late.seen_by_b and not late.seen_by_a  # inchangée


class SpyStorage(FileStorage):
    def __init__(self, root) -> None:
        super().__init__(root)
        self.calls: list[tuple[str, object]] = []

    def get_battles(self, ids):
        ids = set(ids)
        self.calls.append(("get_battles", ids))
        return super().get_battles(ids)

    def upsert_battles(self, rows):
        rows = list(rows)
        self.calls.append(("upsert_battles", [r.battle_id for r in rows]))
        return super().upsert_battles(rows)

    def count_quasi_duplicates(self, since, until=None):
        self.calls.append(("count_quasi_duplicates", since))
        return super().count_quasi_duplicates(since, until)


def test_base_lookup_only_by_candidate_primary_keys(tmp_path):
    """Une seule lecture `get_battles` des 5 candidats par heure distincte, avant toute écriture."""
    for order in ORDERS.values():
        storage = SpyStorage(tmp_path / f"spy-{order[0][1:]}")
        play(storage, {TAG_A: [view(T + s(1), TAG_A)], TAG_B: [view(T, TAG_B)]}, order)
        names = [name for name, _ in storage.calls]
        assert names == ["get_battles", "upsert_battles", "count_quasi_duplicates"]
        expected = {bid(t + s(k)) for t in (T, T + s(1)) for k in range(-2, 3)}
        assert storage.calls[0][1] == expected and len(expected) == 6
        assert storage.calls[1][1] == [bid(T)]


def test_candidate_ids_are_five_per_distinct_time():
    obs = []
    read = collect.PlayerRead(TAG_A, 1, "ok")
    for i, at in enumerate((T, T + s(1), T + s(1))):
        read.battle_ids.append(0)
        obs.append(collect.Observation(read, i, collect.normalize_battle(view(at, TAG_A), TAG_A, {}, None)))
    (group,) = collect.group_observations(obs)
    assert group.times == [T, T + s(1)]
    assert collect.candidate_ids([group]) == {bid(T + s(k)) for k in range(-2, 4)}
    assert len(collect.candidate_ids([group])) == 2 * config.DEDUP_TIME_TOLERANCE_S + 2


# ---------------------------------------------------------------------------
# Archive et rejeu (M16)
# ---------------------------------------------------------------------------


def _replay(storage, *archives, at=RUN_AT + timedelta(days=1)):
    cache: dict = {}
    outcomes = []
    for i, archived in enumerate(collect.find_archives(archives)):
        clock = FakeClock(at + timedelta(minutes=i))
        outcomes.append(asyncio.run(collect.run_replay(storage, archived, cache, now=clock.utc, env={})))
    return outcomes


def _archive(out, outcome):
    return out / outcome.metrics.archive_ref.split("/", 1)[1]


@pytest.mark.parametrize("label", sorted(ORDERS))
def test_archive_keeps_both_sides_and_replay_rebuilds_same_row(tmp_path, label):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original = play(storage, {TAG_A: [view(T + s(1), TAG_A)], TAG_B: [view(T, TAG_B)]}, ORDERS[label], out=out)
    archive = _archive(out, original)
    records = [r for r in collect.read_archive(archive) if r["kind"] == "battle"]
    assert sorted(r["observer"] for r in records) == sorted([TAG_A, TAG_B])  # deux JSON
    assert {r["battle_id"] for r in records} == {bid(T)}
    manifests = {r["tag"]: r["battle_ids"] for r in collect.read_archive(archive) if r["kind"] == "player"}
    assert manifests[TAG_A] == manifests[TAG_B] == [bid(T)]  # identifiants rattachés

    rebuilt = FileStorage(tmp_path / "rebuilt")
    (replayed,) = _replay(rebuilt, archive)
    assert rebuilt.all_battles() == storage.all_battles()
    (row,) = rebuilt.all_battles()
    assert (row.battle_id, row.battle_time, row.seen_by_a, row.seen_by_b) == (bid(T), T, True, True)
    assert summary(replayed)["dedup"] == summary(original)["dedup"]
    for name in COUNTERS:
        assert getattr(replayed.metrics, name) == getattr(original.metrics, name), name
    assert_m9(rebuilt)

    (again,) = _replay(storage, archive)  # base remplie
    assert again.metrics.battles_new == 0 and again.metrics.battles_dup_prev_runs == 1
    assert storage.all_battles() == rebuilt.all_battles()


def test_same_content_both_sides_archives_one_json(tmp_path):
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    original = play(storage, {TAG_A: [view(T, TAG_A)], TAG_B: [view(T, TAG_B)]}, DIRECT, out=out)
    records = [r for r in collect.read_archive(_archive(out, original)) if r["kind"] == "battle"]
    assert len(records) == 1
    rebuilt = FileStorage(tmp_path / "rebuilt")
    _replay(rebuilt, _archive(out, original))
    assert rebuilt.all_battles() == storage.all_battles()


def test_replay_of_two_passes_with_late_older_side(tmp_path):
    """Passage 1 : A à t + 1 ; passage 2 : B à t (aucun JSON archivé, combat déjà en base). Le
    rejeu des deux archives sur base vide redonne la ligne id(t + 1), vue des deux côtés."""
    storage, out = FileStorage(tmp_path / "orig"), tmp_path / "out"
    first = play(storage, {TAG_A: [view(T + s(1), TAG_A)]}, DIRECT, out=out)
    second = play(storage, {TAG_B: [view(T, TAG_B)]}, DIRECT, out=out, at=RUN_AT + timedelta(hours=3))
    assert not [r for r in collect.read_archive(_archive(out, second)) if r["kind"] == "battle"]
    rebuilt = FileStorage(tmp_path / "rebuilt")
    outcomes = _replay(rebuilt, _archive(out, first), _archive(out, second))
    assert rebuilt.all_battles() == storage.all_battles()
    assert [o.metrics.battles_new for o in outcomes] == [1, 0]
    assert outcomes[1].metrics.battles_dup_prev_runs == 1
    assert_m9(rebuilt)


# ---------------------------------------------------------------------------
# Mêmes résultats sur PostgresStorage (contrat T14 : sauté sans TEST_DATABASE_URL)
# ---------------------------------------------------------------------------

POSTGRES_CASES = {
    "same_pass_1s": [{TAG_A: [view(T + s(1), TAG_A)], TAG_B: [view(T, TAG_B)]}],
    "later_pass_older_side": [{TAG_A: [view(T + s(1), TAG_A)]}, {TAG_B: [view(T, TAG_B)]}],
    "ambiguous": [{TAG_A: [view(T - s(2), TAG_A)], TAG_B: [view(T + s(2), TAG_B)]}, {TAG_A: [view(T, TAG_A)]}],
    "conflict": [{TAG_A: [view(T + s(1), TAG_A, alt_deck=True)], TAG_B: [view(T, TAG_B)]}],
}


@pytest.mark.parametrize("case", sorted(POSTGRES_CASES))
def test_postgres_storage_gives_same_result(tmp_path, case):
    from test_storage_contract import _postgres_storage

    passes = POSTGRES_CASES[case]
    rows, summaries, _ = scenario(tmp_path, passes, name=case)
    pg = _postgres_storage(tmp_path)  # saute le test sans TEST_DATABASE_URL
    try:
        outcomes = [play(pg, logs, DIRECT, at=RUN_AT + i * timedelta(hours=config.COLLECT_INTERVAL_H))
                    for i, logs in enumerate(passes)]
        assert [summary(o) for o in outcomes] == summaries
        found = pg.get_battles(r.battle_id for r in rows)
        assert [found[r.battle_id] for r in rows] == rows
        for row in found.values():
            assert row.battle_id == battle_id(row.battle_time, row.battle_type, row.tag_a, row.tag_b)
    finally:
        pg.close()
