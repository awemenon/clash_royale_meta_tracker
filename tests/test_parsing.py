import random

from crmeta.parsing import deck_hash, parse_battle

from factories import DECK_A, DECK_B, T0, battle, mirrored, player


def _alice_vs_bob(alice_crowns=2, bob_crowns=1):
    return battle(player("#AAA", "Alice", alice_crowns, DECK_A), player("#BBB", "Bob", bob_crowns, DECK_B), T0)


def test_same_battle_from_both_logs_has_same_id_and_sides():
    entry = _alice_vs_bob()
    a = parse_battle(entry)
    b = parse_battle(mirrored(entry))
    assert a.battle_id == b.battle_id
    assert a.participants == b.participants
    assert a.raw == b.raw  # canonical orientation, identical payload


def test_tags_are_normalized_for_id():
    entry = _alice_vs_bob()
    lower = _alice_vs_bob()
    lower["team"][0]["tag"] = "aaa"
    assert parse_battle(entry).battle_id == parse_battle(lower).battle_id


def test_different_time_or_mode_gives_different_id():
    e1 = _alice_vs_bob()
    e2 = _alice_vs_bob()
    e2["battleTime"] = "20261112T101531.000Z"
    e3 = _alice_vs_bob()
    e3["gameMode"]["id"] = 1
    ids = {parse_battle(e).battle_id for e in (e1, e2, e3)}
    assert len(ids) == 3


def test_results_and_cards():
    b = parse_battle(_alice_vs_bob(3, 0))
    by_tag = {p.player_tag: p for p in b.participants}
    assert by_tag["#AAA"].result == "win"
    assert by_tag["#BBB"].result == "loss"
    assert [c.card_id for c in by_tag["#AAA"].cards] == DECK_A
    assert by_tag["#AAA"].cards[0].evolution_level == 1
    assert by_tag["#AAA"].cards[1].evolution_level is None
    assert by_tag["#AAA"].support_cards[0].card_id == 159000000
    assert "iconUrls" not in str(b.raw)


def test_equal_crowns_uses_trophy_change_else_draw():
    e = battle(player("#AAA", "A", 1, DECK_A, trophy_change=30),
               player("#BBB", "B", 1, DECK_B, trophy_change=-30), T0, btype="PvP")
    r = {p.player_tag: p.result for p in parse_battle(e).participants}
    assert r == {"#AAA": "win", "#BBB": "loss"}
    e = battle(player("#AAA", "A", 1, DECK_A), player("#BBB", "B", 1, DECK_B), T0)
    assert {p.result for p in parse_battle(e).participants} == {"draw"}


def test_deck_hash_is_order_independent():
    shuffled = DECK_A[:]
    random.Random(1).shuffle(shuffled)
    assert deck_hash(DECK_A) == deck_hash(shuffled)
    assert deck_hash(DECK_A) != deck_hash(DECK_B)
    assert deck_hash([]) is None


def test_2v2_battle_is_canonical():
    e = battle([player("#ZZZ", "Z", 1, DECK_A), player("#AAA", "A", 1, DECK_A)],
               [player("#BBB", "B", 0, DECK_B), player("#CCC", "C", 0, DECK_B)], T0, btype="clanMate2v2")
    a, b = parse_battle(e), parse_battle(mirrored(e))
    assert a.battle_id == b.battle_id
    assert a.team_size == 2
    sides = {p.player_tag: p.side for p in a.participants}
    assert sides["#AAA"] == sides["#ZZZ"] == 0 and sides["#BBB"] == sides["#CCC"] == 1


def test_incomplete_entry_is_skipped():
    assert parse_battle({"type": "boatBattle", "battleTime": "20261112T101530.000Z", "team": []}) is None
