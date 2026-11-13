"""Filtre et normalisation des entrées de battlelog (M7, M8, M14). Logique pure.

Implémenté : `normalize_tag`, `parse_battle_time` (squelette), `classify_entry`,
`normalize_battle` (T1). À implémenter (TASKS.md T2) : `pack_levels`, `pack_variants`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tracker import config
from tracker.ids import battle_id, deck_hash
from tracker.models import BattleRow, Rejection

# Format observé de l'API officielle : 20261110T183245.000Z [J0 : à confirmer]
_BATTLE_TIME_FORMATS = ("%Y%m%dT%H%M%S.%fZ", "%Y%m%dT%H%M%SZ")


def normalize_tag(raw: str) -> str:
    """M8 : majuscules, sans espaces, préfixé par `TAG_PREFIX`."""
    tag = "".join(raw.split()).upper()
    if not tag.startswith(config.TAG_PREFIX):
        tag = config.TAG_PREFIX + tag
    if len(tag) <= len(config.TAG_PREFIX):
        raise ValueError("tag vide")
    return tag


def parse_battle_time(raw: str) -> datetime:
    """M8 : `battleTime` → datetime UTC tronqué à la seconde. Lève ValueError si illisible."""
    for fmt in _BATTLE_TIME_FORMATS:
        try:
            parsed = datetime.strptime(raw, fmt)
        except (TypeError, ValueError):
            continue
        return parsed.replace(microsecond=0, tzinfo=timezone.utc)
    raise ValueError(f"battleTime illisible : {raw!r}")


def _is_int(value: Any) -> bool:
    """Entier JSON strict (`bool` exclu, bien qu'il hérite de `int`)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _player_is_well_formed(player: Any) -> bool:
    """M7 (c) : tag lisible, `DECK_SIZE` cartes à `id` entier, couronnes entières."""
    if not isinstance(player, dict):
        return False
    tag = player.get("tag")
    if not isinstance(tag, str):
        return False
    try:
        normalize_tag(tag)
    except ValueError:
        return False
    cards = player.get("cards")
    if not isinstance(cards, list) or len(cards) != config.DECK_SIZE:
        return False
    if not all(isinstance(card, dict) and _is_int(card.get("id")) for card in cards):
        return False
    # Hors lettre de M7 (c) : sans couronnes, la ligne `battles` est impossible (voir écarts).
    return _is_int(player.get("crowns"))


def classify_entry(entry: dict[str, Any]) -> Rejection | None:
    """M7 : `None` si l'entrée est retenue, sinon le motif de rejet.

    Ordre des tests imposé par la spec : (a) type, (b) 1v1, (c) tags et 8 cartes
    à `id` entier, (d) `battleTime` lisible.
    """
    if not isinstance(entry, dict):
        return Rejection.MALFORMED
    # (a) mode
    if entry.get("type") not in config.RETAINED_BATTLE_TYPES:
        return Rejection.OTHER_MODE
    # (b) exactement 1 joueur de chaque côté
    team, opponent = entry.get("team"), entry.get("opponent")
    if not (isinstance(team, list) and isinstance(opponent, list)):
        return Rejection.MALFORMED
    if len(team) != 1 or len(opponent) != 1:
        return Rejection.NOT_1V1
    # (c) tags, cartes (et couronnes)
    if not (_player_is_well_formed(team[0]) and _player_is_well_formed(opponent[0])):
        return Rejection.MALFORMED
    if normalize_tag(team[0]["tag"]) == normalize_tag(opponent[0]["tag"]):
        return Rejection.MALFORMED  # tag_a < tag_b strict impossible
    # (d) horodatage
    try:
        parse_battle_time(entry.get("battleTime"))
    except ValueError:
        return Rejection.MALFORMED
    return None


def _tower_id(player: dict[str, Any]) -> int | None:
    """Tour = `supportCards[0].id` ; `None` si absent [J0]."""
    support = player.get("supportCards")
    if isinstance(support, list) and support and isinstance(support[0], dict):
        tower = support[0].get("id")
        if _is_int(tower):
            return tower
    return None


def _side(player: dict[str, Any], rank: int | None) -> dict[str, Any]:
    deck = tuple(sorted(card["id"] for card in player["cards"]))
    return {
        "tag": normalize_tag(player["tag"]),
        "crowns": player["crowns"],
        "deck": deck,
        "deck_hash": deck_hash(deck),
        "tower": _tower_id(player),
        "rank": rank,
    }


def normalize_battle(
    entry: dict[str, Any],
    observer_tag: str,
    ranks: dict[str, int],
    run_id: int | None,
) -> BattleRow:
    """M8–M10, M13–M15 : entrée retenue → `BattleRow` en orientation canonique.

    `observer_tag` fixe `seen_by_a` / `seen_by_b`. `ranks` donne le rang du passage
    (absent = hors classement → rang vide). Lève `ValueError` si l'entrée n'est pas
    retenue par `classify_entry`.
    """
    rejection = classify_entry(entry)
    if rejection is not None:
        raise ValueError(f"entrée non retenue : {rejection}")
    observer = normalize_tag(observer_tag)
    norm_ranks = {normalize_tag(tag): rank for tag, rank in ranks.items()}
    sides = [entry["team"][0], entry["opponent"][0]]
    a, b = sorted(
        (_side(p, norm_ranks.get(normalize_tag(p["tag"]))) for p in sides),
        key=lambda side: side["tag"],
    )
    if a["crowns"] > b["crowns"]:
        winner = 1
    elif b["crowns"] > a["crowns"]:
        winner = 2
    else:
        winner = 0
    battle_time = parse_battle_time(entry["battleTime"])
    battle_type = entry["type"]
    return BattleRow(
        battle_id=battle_id(battle_time, battle_type, a["tag"], b["tag"]),
        battle_time=battle_time,
        battle_type=battle_type,
        tag_a=a["tag"],
        tag_b=b["tag"],
        crowns_a=a["crowns"],
        crowns_b=b["crowns"],
        winner=winner,
        deck_a=a["deck"],
        deck_b=b["deck"],
        deck_hash_a=a["deck_hash"],
        deck_hash_b=b["deck_hash"],
        levels_a=None,  # T2 (M14)
        levels_b=None,
        variants_a=None,
        variants_b=None,
        tower_a=a["tower"],
        tower_b=b["tower"],
        rank_a=a["rank"],
        rank_b=b["rank"],
        seen_by_a=observer == a["tag"],
        seen_by_b=observer == b["tag"],
        first_run_id=run_id,
    )


def pack_levels(cards_sorted: list[dict[str, Any]]) -> int | None:
    """M14 : 5 bits par carte dans l'ordre trié ; `None` si un niveau manque."""
    raise NotImplementedError("T2")


def pack_variants(cards_sorted: list[dict[str, Any]]) -> int | None:
    """M14 : 2 bits par carte (0 normale, 1 évolution, 2 héros) ; `None` si inconnu."""
    raise NotImplementedError("T2")
