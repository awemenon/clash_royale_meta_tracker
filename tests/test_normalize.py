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
from tracker.normalize import (
    card_variant,
    classify_entry,
    normalize_battle,
    normalize_ranks,
    normalized_level,
    pack_levels,
    pack_variants,
    unpack_levels,
    unpack_variants,
)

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
    # M14 : renseignés depuis les cartes triées de chaque côté (voir tests T2 ci-dessous).
    cards_a = sorted(log_b[1]["opponent"][0]["cards"], key=lambda c: c["id"])
    cards_b = sorted(log_b[1]["team"][0]["cards"], key=lambda c: c["id"])
    assert row.levels_a == pack_levels(cards_a) is not None
    assert row.levels_b == pack_levels(cards_b) is not None
    assert row.variants_a == pack_variants(cards_a) is not None
    assert row.variants_b == pack_variants(cards_b) is not None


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


def test_normalize_ranks_matches_per_call_normalization():
    raw = {"20rq j8py": 1, TAG_B: 2, "8qvu2cgl": 4, "#8QVU2CGL": 9}  # collision : la dernière gagne
    assert normalize_ranks(raw) == {TAG_A: 1, TAG_B: 2, TAG_D: 9}


@pytest.mark.parametrize("ranks", [RANKS, {}, {"20rqj8py": 1, " 9cyv2l0g ": 2, "8QVU2CGL": 4}])
def test_prenormalized_ranks_give_identical_rows(fixture, ranks):
    """D32 (6) : rangs normalisés une fois ⇒ mêmes `BattleRow` (donc mêmes `battle_id`)."""
    once = normalize_ranks(ranks)
    rows = 0
    for name, observer in (("battlelog_20RQJ8PY.json", TAG_A), ("battlelog_9CYV2L0G.json", TAG_B),
                           ("battlelog_8QVU2CGL.json", TAG_D)):
        for entry in _retained(fixture(name)):
            expected = normalize_battle(entry, observer, ranks, run_id=5)
            assert normalize_battle(entry, observer, once, run_id=5, ranks_normalized=True) == expected
            rows += 1
    assert rows == 3 + 3 + 21


def test_normalized_ranks_are_used_as_is(log_a):
    """`ranks_normalized=True` : aucune renormalisation, une clé brute n'est pas retrouvée."""
    row = normalize_battle(log_a[0], TAG_A, {"20rqj8py": 1}, None, ranks_normalized=True)
    assert row.rank_a is None


def test_rematch_has_distinct_id(log_a):
    first = normalize_battle(log_a[0], TAG_A, RANKS, None)
    second = normalize_battle(log_a[1], TAG_A, RANKS, None)
    assert first.battle_id != second.battle_id


# ---------------------------------------------------------------------------
# M14 — niveaux et variantes compactés (T2)
# ---------------------------------------------------------------------------


def _card(card_id, level=None, max_level=None, evolution=None):
    card = {"id": card_id}
    if level is not None:
        card["level"] = level
    if max_level is not None:
        card["maxLevel"] = max_level
    if evolution is not None:
        card["evolutionLevel"] = evolution
    return card


def _sorted_cards(player):
    return sorted(player["cards"], key=lambda c: c["id"])


USEFUL_LEVEL_BITS = config.LEVEL_BITS * config.DECK_SIZE
USEFUL_VARIANT_BITS = config.VARIANT_BITS * config.DECK_SIZE


def test_level_bits_budget_is_40():
    assert USEFUL_LEVEL_BITS == 40
    assert USEFUL_VARIANT_BITS == 16


@pytest.mark.parametrize(
    "level,max_level,expected",
    [(14, 14, 16), (16, 16, 16), (11, 14, 13), (9, 11, 14), (1, 16, 1), (6, 9, 13)],
)
def test_normalized_level_scale(level, max_level, expected):
    assert normalized_level(_card(1, level, max_level)) == expected


def test_normalized_level_follows_config(monkeypatch):
    monkeypatch.setattr(config, "MAX_CARD_LEVEL", 15)
    assert normalized_level(_card(1, 14, 14)) == 15


@pytest.mark.parametrize(
    "card",
    [
        _card(1, max_level=14),  # pas de level
        _card(1, level=14),  # pas de maxLevel
        {"id": 1, "level": "14", "maxLevel": 14},
        {"id": 1, "level": 14.0, "maxLevel": 14},
        {"id": 1, "level": True, "maxLevel": 14},
        _card(1, 40, 14),  # hors des LEVEL_BITS : pas de troncature silencieuse
        _card(1, 0, 40),  # négatif
    ],
    ids=["no-level", "no-max", "str-level", "float-level", "bool-level", "too-high", "negative"],
)
def test_normalized_level_missing_or_unusable_is_none(card):
    assert normalized_level(card) is None


def test_pack_levels_none_when_one_card_has_no_level(log_a):
    cards = copy.deepcopy(_sorted_cards(log_a[0]["team"][0]))
    assert pack_levels(cards) is not None
    del cards[5]["level"]
    assert pack_levels(cards) is None


@pytest.mark.parametrize(
    "levels",
    [
        (16,) * 8,
        (0,) * 8,
        (31,) * 8,
        (1, 2, 3, 4, 5, 6, 7, 8),
        (31, 0, 31, 0, 16, 15, 14, 13),
    ],
)
def test_pack_unpack_levels_round_trip(levels):
    cards = [_card(26_000_000 + i, lvl, config.MAX_CARD_LEVEL) for i, lvl in enumerate(levels)]
    packed = pack_levels(cards)
    assert packed is not None
    assert 0 <= packed < 1 << USEFUL_LEVEL_BITS
    assert packed.bit_length() <= 40
    assert unpack_levels(packed) == levels


def test_pack_levels_max_uses_exactly_40_bits():
    cards = [_card(i, (1 << config.LEVEL_BITS) - 1, config.MAX_CARD_LEVEL) for i in range(config.DECK_SIZE)]
    assert pack_levels(cards) == (1 << USEFUL_LEVEL_BITS) - 1


def test_pack_levels_order_card_zero_in_low_bits():
    cards = [_card(i, 16 if i == 0 else 0, 16) for i in range(config.DECK_SIZE)]
    assert pack_levels(cards) == 16
    cards = [_card(i, 1 if i == config.DECK_SIZE - 1 else 0, 16) for i in range(config.DECK_SIZE)]
    assert pack_levels(cards) == 1 << (config.LEVEL_BITS * (config.DECK_SIZE - 1))


@pytest.mark.parametrize("bad", [-1, 1 << 40])
def test_unpack_levels_rejects_out_of_range(bad):
    with pytest.raises(ValueError):
        unpack_levels(bad)


@pytest.mark.parametrize(
    "card,expected",
    [
        (_card(1), 0),
        (_card(1, evolution=0), 0),
        (_card(1, evolution=1), 1),
        (_card(1, evolution=2), 2),  # M14 v2.12 (D99) : 2 = héros
        (_card(1, evolution=3), None),  # vu seulement en boatBattle : inconnu
        (_card(1, evolution=4), None),
        ({"id": 1, "maxEvolutionLevel": 1}, 0),  # évolution possible mais non jouée
        ({"id": 1, "maxEvolutionLevel": 3}, 0),  # champ de bits du référentiel : ignoré
        ({"id": 1, "evolutionLevel": 1, "maxEvolutionLevel": 2}, 1),  # seul evolutionLevel compte
        ({"id": 1, "evolutionLevel": "1"}, None),
        ({"id": 1, "evolutionLevel": "2"}, None),
        ({"id": 1, "evolutionLevel": 1.5}, None),
        ({"id": 1, "evolutionLevel": 2.0}, None),
        ({"id": 1, "evolutionLevel": True}, None),
        ({"id": 1, "evolutionLevel": -1}, None),
    ],
    ids=["absent", "zero", "one", "two-hero", "three", "four", "max-only", "max-3-only",
         "max-ignored", "str", "str-2", "float", "float-int", "bool", "negative"],
)
def test_card_variant(card, expected):
    assert card_variant(card) == expected


@pytest.mark.parametrize(
    "variants",
    [(0,) * 8, (1,) * 8, (3,) * 8, (0, 1, 0, 1, 2, 0, 0, 3), (2, 2, 1, 1, 0, 0, 3, 3)],
)
def test_pack_unpack_variants_round_trip(variants):
    packed = 0
    for i, v in enumerate(variants):
        packed |= v << (i * config.VARIANT_BITS)
    assert 0 <= packed < 1 << USEFUL_VARIANT_BITS
    assert unpack_variants(packed) == variants
    # Valeurs produisibles depuis l'API : 0, 1 et 2 (`evolutionLevel` = variante) ; 3 réservé.
    if set(variants) <= {0, 1, 2}:
        cards = [_card(i, evolution=v) for i, v in enumerate(variants)]
        assert pack_variants(cards) == packed


def test_pack_variants_none_when_unreadable():
    cards = [_card(i) for i in range(config.DECK_SIZE)]
    assert pack_variants(cards) == 0
    cards[3]["evolutionLevel"] = "oui"
    assert pack_variants(cards) is None


@pytest.mark.parametrize("bad", [3, -1, "2", 1.5])
def test_pack_variants_one_unknown_card_empties_side(bad):
    cards = [_card(i, evolution=v) for i, v in enumerate((2, 1, 0, 0, 0, 0, 0, 0))]
    assert unpack_variants(pack_variants(cards)) == (2, 1, 0, 0, 0, 0, 0, 0)
    cards[7]["evolutionLevel"] = bad
    assert pack_variants(cards) is None


def test_pack_variants_never_writes_reserved_3():
    for a in (None, 0, 1, 2):
        for b in (None, 0, 1, 2):
            cards = [_card(0, evolution=a), _card(1, evolution=b)] + [_card(i) for i in range(2, 8)]
            assert 3 not in unpack_variants(pack_variants(cards))


def test_fixture_levels_and_variants(log_a):
    # log_a[0], côté A : Hog Rider (rare 14/14), Musketeer évoluée, Ice Spirit (commune 16/16)…
    cards = _sorted_cards(log_a[0]["team"][0])
    levels = unpack_levels(pack_levels(cards))
    assert levels == tuple(normalized_level(c) for c in cards)
    assert all(lvl == config.MAX_CARD_LEVEL for lvl in levels)
    variants = unpack_variants(pack_variants(cards))
    assert 26000014 in {c["id"] for c in cards if c.get("evolutionLevel") == 1}
    assert variants == tuple(c.get("evolutionLevel", 0) for c in cards)


def test_normalize_battle_levels_follow_sorted_deck(log_a):
    entry = _base(log_a)
    entry["team"][0]["cards"].reverse()  # l'ordre de l'API ne change rien
    row = normalize_battle(entry, TAG_A, RANKS, None)
    ref = normalize_battle(log_a[0], TAG_A, RANKS, None)
    assert (row.levels_a, row.variants_a) == (ref.levels_a, ref.variants_a)
    me = next(p for p in (entry["team"][0], entry["opponent"][0]) if p["tag"] == row.tag_a)
    by_id = {c["id"]: c for c in me["cards"]}
    assert unpack_levels(row.levels_a) == tuple(normalized_level(by_id[i]) for i in row.deck_a)


def test_normalize_battle_missing_level_gives_none_one_side(log_a):
    entry = _base(log_a)
    del entry["team"][0]["cards"][2]["level"]
    row = normalize_battle(entry, TAG_A, RANKS, None)
    side_a_is_team = row.tag_a == TAG_A
    levels_team, levels_opp = (row.levels_a, row.levels_b) if side_a_is_team else (row.levels_b, row.levels_a)
    assert levels_team is None
    assert levels_opp is not None
    assert row.variants_a is not None and row.variants_b is not None
