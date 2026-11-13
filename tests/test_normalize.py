"""M7 (filtre), M8 (normalisation), M9/M13 (ids), M10 (seen_by), M15 (rang) — T1."""

import copy
import dataclasses
from collections import Counter
from datetime import datetime, timezone

import pytest

from conftest import TAG_A, TAG_B, TAG_D
from tracker import config
from tracker.ids import battle_id, deck_hash
from tracker.models import Rejection
from tracker.normalize import classify_entry, normalize_battle

RANKS = {TAG_A: 1, TAG_B: 2, TAG_D: 4}


def _retained(log):
    return [e for e in log if classify_entry(e) is None]


# ---------------------------------------------------------------------------
# M7 — classify_entry
# ---------------------------------------------------------------------------


def test_classify_fixture_a_counts(log_a):
    counts = Counter(classify_entry(e) for e in log_a)
    assert counts[None] == 3
    assert counts[Rejection.OTHER_MODE] == 2
    assert counts[Rejection.NOT_1V1] == 1
    assert counts[Rejection.MALFORMED] == 2
    assert sum(counts.values()) == len(log_a)


def test_other_mode_types_are_river_race_and_friendly(log_a):
    types = sorted(e["type"] for e in log_a if classify_entry(e) == Rejection.OTHER_MODE)
    assert types == ["friendly", "riverRacePvP"]


def test_classify_fixture_b_all_retained(log_b):
    assert all(classify_entry(e) is None for e in log_b)


def _base(log_a):
    entry = copy.deepcopy(log_a[0])
    assert classify_entry(entry) is None
    return entry


def test_order_type_checked_before_1v1(log_a):
    entry = _base(log_a)
    entry["type"] = "friendly"
    entry["team"].append(copy.deepcopy(entry["team"][0]))
    assert classify_entry(entry) == Rejection.OTHER_MODE


def test_order_1v1_checked_before_malformed(log_a):
    entry = _base(log_a)
    entry["opponent"] = []
    entry["battleTime"] = "illisible"
    assert classify_entry(entry) == Rejection.NOT_1V1


def test_missing_type_is_other_mode(log_a):
    entry = _base(log_a)
    del entry["type"]
    assert classify_entry(entry) == Rejection.OTHER_MODE


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e["team"][0].pop("tag"),
        lambda e: e["opponent"][0].__setitem__("tag", "   "),
        lambda e: e["opponent"][0].__setitem__("tag", 123),
        lambda e: e["team"][0]["cards"].pop(),
        lambda e: e["team"][0]["cards"].append(copy.deepcopy(e["team"][0]["cards"][0])),
        lambda e: e["opponent"][0].pop("cards"),
        lambda e: e["team"][0]["cards"][3].__setitem__("id", "26000030"),
        lambda e: e["team"][0]["cards"][3].__setitem__("id", 2.5),
        lambda e: e["team"][0]["cards"][3].__setitem__("id", True),
        lambda e: e["team"][0]["cards"][3].pop("id"),
        lambda e: e["team"][0].pop("crowns"),
        lambda e: e.pop("battleTime"),
        lambda e: e.__setitem__("battleTime", "2026-11-10 12:00"),
        lambda e: e["opponent"][0].__setitem__("tag", e["team"][0]["tag"].lower()),
    ],
    ids=[
        "no-tag",
        "blank-tag",
        "int-tag",
        "7-cards",
        "9-cards",
        "no-cards",
        "str-id",
        "float-id",
        "bool-id",
        "missing-id",
        "no-crowns",
        "no-time",
        "bad-time",
        "same-tags",
    ],
)
def test_malformed_variants(log_a, mutate):
    entry = _base(log_a)
    mutate(entry)
    assert classify_entry(entry) == Rejection.MALFORMED


def test_not_1v1_variants(log_a):
    entry = _base(log_a)
    entry["opponent"].append(copy.deepcopy(entry["opponent"][0]))
    assert classify_entry(entry) == Rejection.NOT_1V1


def test_retained_types_come_from_config(log_a, monkeypatch):
    entry = _base(log_a)
    monkeypatch.setattr(config, "RETAINED_BATTLE_TYPES", ("autreMode",))
    assert classify_entry(entry) == Rejection.OTHER_MODE
    entry["type"] = "autreMode"
    assert classify_entry(entry) is None


# ---------------------------------------------------------------------------
# M8 — normalize_battle
# ---------------------------------------------------------------------------


def test_cross_side_rows_equal_except_seen_by(log_a, log_b):
    for entry_a, entry_b in zip(log_a[:2], log_b[:2], strict=True):
        assert entry_a["battleTime"] == entry_b["battleTime"]
        row_a = normalize_battle(entry_a, TAG_A, RANKS, run_id=7)
        row_b = normalize_battle(entry_b, TAG_B, RANKS, run_id=7)
        assert row_a.seen_by_a and not row_a.seen_by_b
        assert row_b.seen_by_b and not row_b.seen_by_a
        assert dataclasses.replace(row_a, seen_by_a=False, seen_by_b=False) == dataclasses.replace(
            row_b, seen_by_a=False, seen_by_b=False
        )


def test_canonical_orientation_and_fields(log_a, log_b):
    # log_b[1] : B (team, 1 couronne) contre A (opponent, 2 couronnes), vu par B.
    row = normalize_battle(log_b[1], TAG_B, RANKS, run_id=3)
    assert TAG_A < TAG_B
    assert (row.tag_a, row.tag_b) == (TAG_A, TAG_B)
    assert (row.crowns_a, row.crowns_b) == (2, 1)
    assert row.winner == 1
    assert row.battle_time == datetime(2026, 11, 10, 18, 32, 45, tzinfo=timezone.utc)
    assert row.battle_type == "pathOfLegend"
    assert row.battle_id == battle_id(row.battle_time, "pathOfLegend", TAG_A, TAG_B)
    deck_a = tuple(sorted(c["id"] for c in log_b[1]["opponent"][0]["cards"]))
    assert row.deck_a == deck_a
    assert list(row.deck_a) == sorted(row.deck_a) and list(row.deck_b) == sorted(row.deck_b)
    assert len(row.deck_a) == config.DECK_SIZE
    assert row.deck_hash_a == deck_hash(row.deck_a)
    assert row.deck_hash_b == deck_hash(row.deck_b)
    assert row.tower_a == log_b[1]["opponent"][0]["supportCards"][0]["id"]
    assert row.tower_b == log_b[1]["team"][0]["supportCards"][0]["id"]
    assert (row.rank_a, row.rank_b) == (1, 2)
    assert row.first_run_id == 3
    assert (row.levels_a, row.levels_b, row.variants_a, row.variants_b) == (None,) * 4


def test_draw_and_winner_b(log_a):
    draw = normalize_battle(log_a[0], TAG_A, RANKS, None)
    assert (draw.crowns_a, draw.crowns_b, draw.winner) == (1, 1, 0)
    entry = _base(log_a)
    entry["team"][0]["crowns"], entry["opponent"][0]["crowns"] = 0, 3
    row = normalize_battle(entry, TAG_A, RANKS, None)
    assert (row.crowns_a, row.crowns_b, row.winner) == (0, 3, 2)


def test_opponent_out_of_ranking(log_a):
    # log_a[2] : A contre #P0LYUQ8R, hors classement.
    row = normalize_battle(log_a[2], TAG_A, RANKS, None)
    assert (row.tag_a, row.tag_b) == (TAG_A, "#P0LYUQ8R")  # "#2…" < "#P…"
    assert (row.rank_a, row.rank_b) == (1, None)
    assert row.seen_by_a and not row.seen_by_b


def test_tags_are_normalized(log_a):
    entry = _base(log_a)
    entry["team"][0]["tag"] = " 20rq j8py "
    entry["opponent"][0]["tag"] = "9cyv2l0g"
    row = normalize_battle(entry, "20rqj8py", {"20RQJ8PY": 1}, None)
    assert (row.tag_a, row.tag_b) == (TAG_A, TAG_B)
    assert row.seen_by_a and not row.seen_by_b
    assert row.rank_a == 1
    assert row.battle_id == normalize_battle(log_a[0], TAG_A, RANKS, None).battle_id


def test_tower_missing_is_none(log_a):
    entry = _base(log_a)
    del entry["team"][0]["supportCards"]
    entry["opponent"][0]["supportCards"] = []
    row = normalize_battle(entry, TAG_A, RANKS, None)
    assert row.tower_a is None and row.tower_b is None


def test_observer_not_in_battle_sees_neither(log_a):
    row = normalize_battle(log_a[0], TAG_D, RANKS, None)
    assert not row.seen_by_a and not row.seen_by_b


def test_normalize_rejects_non_retained(log_a):
    for entry in log_a:
        if classify_entry(entry) is not None:
            with pytest.raises(ValueError):
                normalize_battle(entry, TAG_A, RANKS, None)


def test_normalize_does_not_mutate_entry(log_a):
    entry = _base(log_a)
    before = copy.deepcopy(entry)
    normalize_battle(entry, TAG_A, RANKS, None)
    assert entry == before


def test_rematch_has_distinct_id(log_a):
    first = normalize_battle(log_a[0], TAG_A, RANKS, None)
    second = normalize_battle(log_a[1], TAG_A, RANKS, None)
    assert first.battle_id != second.battle_id
