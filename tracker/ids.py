"""Identifiants déterministes : battle_id (M9) et deck_hash (M13). Logique pure."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime, timezone

from tracker import config

# M13 fixe 8 octets sans clé de config dédiée (voir écarts spec).
_DECK_HASH_BYTES = 8


def _signed_prefix(text: str, n_bytes: int) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:n_bytes], "big", signed=True)


def format_battle_time(battle_time: datetime) -> str:
    """Forme ISO-8601 UTC à la seconde utilisée dans le hash : `2026-11-10T18:32:45Z`."""
    if battle_time.tzinfo is None:
        raise ValueError("battle_time doit être timezone-aware (UTC)")
    return battle_time.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def battle_id(battle_time: datetime, battle_type: str, tag_1: str, tag_2: str) -> int:
    """M9 : identifiant symétrique d'un combat.

    Les tags doivent être normalisés (M8). L'ordre des deux tags est indifférent :
    on trie pour obtenir `tag_a < tag_b`.
    """
    tag_a, tag_b = sorted((tag_1, tag_2))
    key = (
        f"v{config.BATTLE_ID_VERSION}|{format_battle_time(battle_time)}"
        f"|{battle_type}|{tag_a}|{tag_b}"
    )
    return _signed_prefix(key, config.BATTLE_ID_BYTES)


def deck_hash(card_ids: Iterable[int]) -> int:
    """M13 : hash canonique d'un deck (ids triés, décimal, séparés par `-`).

    Les variantes n'entrent pas dans le hash (`DECK_HASH_INCLUDES_VARIANTS = False`).
    """
    if config.DECK_HASH_INCLUDES_VARIANTS:
        raise NotImplementedError("DECK_HASH_INCLUDES_VARIANTS = True n'est pas spécifié (v0.3)")
    ids = sorted(int(c) for c in card_ids)
    if len(ids) != config.DECK_SIZE:
        raise ValueError(f"un deck compte {config.DECK_SIZE} cartes, reçu {len(ids)}")
    return _signed_prefix("-".join(str(c) for c in ids), _DECK_HASH_BYTES)
