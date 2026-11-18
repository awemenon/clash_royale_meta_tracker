"""Filtre et normalisation des entrées de battlelog (M7, M8, M14). Logique pure.

Implémenté : `normalize_tag`, `parse_battle_time` (squelette), `classify_entry`,
`normalize_battle` (T1), `normalize_ranks`, `pack_levels`, `pack_variants` et leurs inverses (T2).

Codage M14 : la carte d'indice `i` (ordre trié par `id`, comme `deck_*`) occupe les bits
`[i × BITS, (i + 1) × BITS)` ; la carte 0 est dans les bits de poids faible.
"""

from __future__ import annotations

from datetime import datetime, timezone
from collections.abc import Callable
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
    cards_sorted = sorted(player["cards"], key=lambda card: card["id"])
    deck = tuple(card["id"] for card in cards_sorted)
    return {
        "tag": normalize_tag(player["tag"]),
        "crowns": player["crowns"],
        "deck": deck,
        "deck_hash": deck_hash(deck),
        "tower": _tower_id(player),
        "rank": rank,
        "levels": pack_levels(cards_sorted),
        "variants": pack_variants(cards_sorted),
    }


def normalize_ranks(ranks: dict[str, int]) -> dict[str, int]:
    """Rangs indexés par tag normalisé (M8). En cas de collision, la dernière clé l'emporte.

    À appeler une fois par passage, puis passer le résultat à `normalize_battle` avec
    `ranks_normalized=True` (D32 (6) : éviter de renormaliser ~1 000 tags par combat).
    """
    return {normalize_tag(tag): rank for tag, rank in ranks.items()}


def normalize_battle(
    entry: dict[str, Any],
    observer_tag: str,
    ranks: dict[str, int],
    run_id: int | None,
    *,
    ranks_normalized: bool = False,
) -> BattleRow:
    """M8–M10, M13–M15 : entrée retenue → `BattleRow` en orientation canonique.

    `observer_tag` fixe `seen_by_a` / `seen_by_b`. `ranks` donne le rang du passage
    (absent = hors classement → rang vide). Lève `ValueError` si l'entrée n'est pas
    retenue par `classify_entry`.

    Par défaut, les clés de `ranks` sont normalisées à chaque appel (coût en O(len(ranks))).
    Un appelant qui traite tout un passage doit passer `normalize_ranks(ranks)`, calculé une
    seule fois, avec `ranks_normalized=True` : le dictionnaire est alors utilisé tel quel.
    """
    rejection = classify_entry(entry)
    if rejection is not None:
        raise ValueError(f"entrée non retenue : {rejection}")
    observer = normalize_tag(observer_tag)
    norm_ranks = ranks if ranks_normalized else normalize_ranks(ranks)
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
        levels_a=a["levels"],
        levels_b=b["levels"],
        variants_a=a["variants"],
        variants_b=b["variants"],
        tower_a=a["tower"],
        tower_b=b["tower"],
        rank_a=a["rank"],
        rank_b=b["rank"],
        seen_by_a=observer == a["tag"],
        seen_by_b=observer == b["tag"],
        first_run_id=run_id,
    )


# ---------------------------------------------------------------------------
# M14 — niveaux et variantes compactés (T2)
# ---------------------------------------------------------------------------

VARIANT_NORMAL = 0
VARIANT_EVOLUTION = 1
VARIANT_HERO = 2

# M14 v2.12 (D99, E1) : valeur de `evolutionLevel` de la carte jouée → variante. Mesuré sur les
# archives M16 : 1 = évolution, 2 = héros. Toute autre valeur (dont 3, vue seulement en
# `boatBattle` sur des cartes `maxEvolutionLevel = 3`) est inconnue → `None`.
_EVOLUTION_LEVEL_TO_VARIANT = {0: VARIANT_NORMAL, 1: VARIANT_EVOLUTION, 2: VARIANT_HERO}


def normalized_level(card: dict[str, Any]) -> int | None:
    """M14 [J0] : `level + (MAX_CARD_LEVEL − maxLevel)` ; `None` si l'information manque.

    Fonction isolée : si J0 montre que `level` est déjà sur l'échelle maximale, seule
    cette fonction change. Un niveau hors de `[0, 2^LEVEL_BITS)` est traité comme
    une information inexploitable (`None`), jamais tronqué.
    """
    level, max_level = card.get("level"), card.get("maxLevel")
    if not (_is_int(level) and _is_int(max_level)):
        return None
    value = level + (config.MAX_CARD_LEVEL - max_level)
    if not 0 <= value < 1 << config.LEVEL_BITS:
        return None
    return value


def card_variant(card: dict[str, Any]) -> int | None:
    """M14 v2.12 (D99) : variante lue sur `evolutionLevel` de la carte du deck joué.

    Absent ou `0` → normale ; `1` → évolution ; `2` → héros ; toute autre valeur (entier ≥ 3,
    négatif, non entier, booléen) → `None` (inconnue : `variants_x` vide pour le côté).
    `maxEvolutionLevel` (champ de bits du référentiel) n'intervient pas.
    """
    evolution = card.get("evolutionLevel")
    if evolution is None:
        return VARIANT_NORMAL
    if not _is_int(evolution):
        return None
    return _EVOLUTION_LEVEL_TO_VARIANT.get(evolution)


def _pack(values: list[int | None], bits: int) -> int | None:
    if any(value is None for value in values):
        return None
    packed = 0
    for index, value in enumerate(values):
        packed |= value << (index * bits)
    return packed


def _unpack(packed: int, bits: int, count: int | None) -> tuple[int, ...]:
    count = config.DECK_SIZE if count is None else count
    if packed < 0 or packed >> (bits * count):
        raise ValueError(f"valeur compactée hors des {bits * count} bits utiles")
    mask = (1 << bits) - 1
    return tuple((packed >> (index * bits)) & mask for index in range(count))


def pack_levels(cards_sorted: list[dict[str, Any]]) -> int | None:
    """M14 : `LEVEL_BITS` par carte dans l'ordre trié ; `None` si un niveau manque."""
    return _pack([normalized_level(card) for card in cards_sorted], config.LEVEL_BITS)


def unpack_levels(packed: int, count: int | None = None) -> tuple[int, ...]:
    """Inverse de `pack_levels` : niveaux normalisés dans l'ordre trié."""
    return _unpack(packed, config.LEVEL_BITS, count)


def pack_variants(
    cards_sorted: list[dict[str, Any]],
    variant_of: Callable[[dict[str, Any]], int | None] = card_variant,
) -> int | None:
    """M14 : `VARIANT_BITS` par carte (0 normale, 1 évolution, 2 héros) ; `None` si inconnu.

    `variant_of` : règle de lecture d'une carte (défaut `card_variant`) ; seule la réparation
    D99 (`tracker.repair_variants`) en passe une autre, l'ancienne règle, pour comparer."""
    return _pack([variant_of(card) for card in cards_sorted], config.VARIANT_BITS)


def unpack_variants(packed: int, count: int | None = None) -> tuple[int, ...]:
    """Inverse de `pack_variants` : variantes dans l'ordre trié."""
    return _unpack(packed, config.VARIANT_BITS, count)
