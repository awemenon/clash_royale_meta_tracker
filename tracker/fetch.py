"""Passage de lecture commun à la sonde J0 et à la collecte MVP (M1, M4, M17, M24).

classement (pages, curseur `after`) → battlelogs de tous les joueurs classés, en
parallèle sous le seau à jetons. Aucune écriture ici : le résultat est consommé
par `tracker.probe` (fichiers) ou `tracker.collect` (stockage).

À implémenter : T5 (fetch_ranking), T6 (fetch_battlelogs, run_fetch).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tracker.api import ApiClient
from tracker.models import ApiResult, RankingEntry


@dataclass
class RankingResult:
    entries: list[RankingEntry]
    raw_pages: list[Any]  # pages brutes, archivées (M16)
    readable: bool  # False → passage `failed` (M1)
    season_id: str | None = None


@dataclass
class FetchResult:
    ranking: RankingResult
    battlelogs: dict[str, ApiResult] = field(default_factory=dict)  # tag → réponse


async def fetch_ranking(api: ApiClient) -> RankingResult:
    """M1 : pages de `RANKING_PAGE_SIZE` jusqu'à `RANKING_TARGET_SIZE` joueurs."""
    raise NotImplementedError("T5")


async def fetch_battlelogs(api: ApiClient, tags: list[str]) -> dict[str, ApiResult]:
    """M4 : lecture parallèle (au plus `MAX_CONCURRENCY` en vol)."""
    raise NotImplementedError("T6")


async def run_fetch(api: ApiClient) -> FetchResult:
    raise NotImplementedError("T6")
