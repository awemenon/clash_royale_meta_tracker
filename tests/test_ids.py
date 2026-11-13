"""M9 (battle_id) et M13 (deck_hash)."""

from datetime import datetime, timedelta, timezone

import pytest

from conftest import TAG_A, TAG_B
from tracker import config
from tracker.ids import battle_id, deck_hash, format_battle_time
from tracker.normalize import normalize_tag, parse_battle_time

T = datetime(2026, 11, 10, 18, 32, 45, tzinfo=timezone.utc)


def test_battle_id_is_symmetric():
    assert battle_id(T, "pathOfLegend", TAG_A, TAG_B) == battle_id(T, "pathOfLegend", TAG_B, TAG_A)


def test_battle_id_is_signed_64_bit_and_deterministic():
    first = battle_id(T, "pathOfLegend", TAG_A, TAG_B)
    assert -(2**63) <= first < 2**63
    assert first == battle_id(T, "pathOfLegend", TAG_A, TAG_B)


def test_battle_id_known_value():
    # Valeur de référence calculée à la main : SHA-256 de la clé ci-dessous, 8 octets, signé.
    import hashlib

    key = f"v1|2026-11-10T18:32:45Z|pathOfLegend|{TAG_A}|{TAG_B}"
    expected = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
    assert config.BATTLE_ID_VERSION == 1
    assert battle_id(T, "pathOfLegend", TAG_B, TAG_A) == expected


@pytest.mark.parametrize(
    "other",
    [
        (T + timedelta(seconds=1), "pathOfLegend", TAG_A, TAG_B),  # revanche / autre instant
        (T, "riverRacePvP", TAG_A, TAG_B),  # autre mode
        (T, "pathOfLegend", TAG_A, "#P0LYUQ8R"),  # autre adversaire
    ],
)
def test_battle_id_distinguishes_battles(other):
    assert battle_id(T, "pathOfLegend", TAG_A, TAG_B) != battle_id(*other)


def test_battle_id_ignores_sub_second_and_timezone_representation():
    paris = timezone(timedelta(hours=1))
    same_instant = (T + timedelta(milliseconds=400)).astimezone(paris)
    assert format_battle_time(same_instant.replace(microsecond=0)) == "2026-11-10T18:32:45Z"
    assert battle_id(same_instant.replace(microsecond=0), "pathOfLegend", TAG_A, TAG_B) == battle_id(
        T, "pathOfLegend", TAG_A, TAG_B
    )


def test_battle_id_rejects_naive_datetime():
    with pytest.raises(ValueError):
        battle_id(T.replace(tzinfo=None), "pathOfLegend", TAG_A, TAG_B)


def test_battle_id_same_from_both_fixture_logs(log_a, log_b):
    """Le combat A–B lu dans le log de A et dans celui de B donne le même id."""

    def ids(log):
        out = set()
        for e in log:
            if e["type"] != "pathOfLegend" or len(e["team"]) != 1 or len(e["opponent"]) != 1:
                continue
            try:
                t = parse_battle_time(e["battleTime"])
            except ValueError:
                continue
            tags = (normalize_tag(e["team"][0]["tag"]), normalize_tag(e["opponent"][0]["tag"]))
            if {TAG_A, TAG_B} == set(tags):
                out.add(battle_id(t, e["type"], *tags))
        return out

    common_a, common_b = ids(log_a), ids(log_b)
    assert len(common_a) == 2  # combat + revanche
    assert common_a == common_b


HOG = [26000021, 26000014, 26000038, 26000030, 26000010, 27000000, 28000000, 28000011]


def test_deck_hash_order_independent():
    assert deck_hash(HOG) == deck_hash(list(reversed(HOG))) == deck_hash(sorted(HOG))


def test_deck_hash_known_value():
    import hashlib

    key = "-".join(str(c) for c in sorted(HOG))
    expected = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
    assert deck_hash(HOG) == expected


def test_deck_hash_differs_by_one_card():
    other = HOG[:-1] + [28000008]  # Zap à la place de The Log
    assert deck_hash(HOG) != deck_hash(other)


def test_deck_hash_requires_deck_size():
    with pytest.raises(ValueError):
        deck_hash(HOG[:7])


def test_normalize_tag():
    assert normalize_tag(" #20rqj8py ") == TAG_A
    assert normalize_tag("20RQJ8PY") == TAG_A


def test_parse_battle_time():
    assert parse_battle_time("20261110T183245.000Z") == T
    with pytest.raises(ValueError):
        parse_battle_time("2026-11-10 12:00")
