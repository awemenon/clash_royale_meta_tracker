"""Filtre et normalisation des entrées de battlelog (M7, M8, M14). Logique pure.

Implémenté dans le squelette : `normalize_tag`, `parse_battle_time`.
À implémenter (TASKS.md T1, T2) : `classify_entry`, `normalize_battle`,
`pack_levels`, `pack_variants`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tracker import config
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


def classify_entry(entry: dict[str, Any]) -> Rejection | None:
    """M7 : `None` si l'entrée est retenue, sinon le motif de rejet.

    Ordre des tests imposé par la spec : (a) type, (b) 1v1, (c) tags et 8 cartes
    à `id` entier, (d) `battleTime` lisible.
    """
    raise NotImplementedError("T1")


def normalize_battle(
    entry: dict[str, Any],
    observer_tag: str,
    ranks: dict[str, int],
    run_id: int | None,
) -> BattleRow:
    """M8–M10, M13–M15 : entrée retenue → `BattleRow` en orientation canonique.

    `observer_tag` fixe `seen_by_a` / `seen_by_b`. `ranks` donne le rang du passage
    (absent = hors classement → rang vide).
    """
    raise NotImplementedError("T1")


def pack_levels(cards_sorted: list[dict[str, Any]]) -> int | None:
    """M14 : 5 bits par carte dans l'ordre trié ; `None` si un niveau manque."""
    raise NotImplementedError("T2")


def pack_variants(cards_sorted: list[dict[str, Any]]) -> int | None:
    """M14 : 2 bits par carte (0 normale, 1 évolution, 2 héros) ; `None` si inconnu."""
    raise NotImplementedError("T2")
