"""Passage de lecture commun à la sonde J0 et à la collecte MVP (M1, M4, M5, M17, M18).

classement (pages, curseur `after`) → battlelogs de tous les joueurs classés, en
parallèle sous le seau à jetons. Aucune écriture ici : le résultat est consommé
par `tracker.probe` (fichiers) ou `tracker.collect` (stockage).

- `fetch_ranking` (T5, M1) : pages de `RANKING_PAGE_SIZE` jusqu'à `RANKING_TARGET_SIZE` joueurs.
  Une page en échec après retries (ou au format illisible) → `readable = False`.
  Un classement plus court que `RANKING_MIN_SIZE` reste lisible : la collecte continue sur
  la taille réelle (le statut `degraded` est décidé par `quality.run_status`).
- `fetch_battlelogs` (T6, M4) : `MAX_CONCURRENCY` tâches ; le débit global est plafonné par le
  seau unique de l'`ApiClient`. `ForbiddenError` (403) et `CircuitOpenError` annulent toutes
  les tâches et sont relevées telles quelles.
- `run_fetch` (T6) : enchaîne les deux et ne lève pas pour les causes `fatal` de M21 (classement
  illisible, 403, coupe-circuit) : elles sont rendues dans `FetchResult.fatal`, avec les
  réponses déjà reçues.

Implémenté : T5, T6.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from tracker import config
from tracker.api import ApiClient, CircuitOpenError, ForbiddenError
from tracker.models import ApiResult, CallOutcome, RankingEntry
from tracker.normalize import normalize_tag

# Causes `fatal` hors métriques (M21, D23), passées à `quality.run_status(m, fatal=...)`.
FATAL_RANKING_UNREADABLE = "ranking_unreadable"
FATAL_FORBIDDEN = "forbidden"
FATAL_CIRCUIT_OPEN = "circuit_open"


@dataclass
class RankingResult:
    entries: list[RankingEntry]
    raw_pages: list[Any]  # pages brutes, archivées (M16)
    readable: bool  # False → passage `failed` (M1)
    season_id: str | None = None
    invalid_items: int = 0  # lignes sans tag exploitable, ignorées
    error: str | None = None  # résumé court si `readable` est faux

    @property
    def tags(self) -> list[str]:
        """Tags classés, dans l'ordre des rangs, sans doublon (premier rang gardé)."""
        return list(dict.fromkeys(e.tag for e in self.entries))


@dataclass
class FetchResult:
    ranking: RankingResult
    battlelogs: dict[str, ApiResult] = field(default_factory=dict)  # tag → réponse
    fatal: str | None = None  # FATAL_* : le passage est `failed` (M21)
    fatal_detail: str | None = None  # message court (code HTTP + chemin, jamais de secret)

    @property
    def players_targeted(self) -> int:
        """M17 : taille du classement lu (tags distincts)."""
        return len(self.ranking.tags)

    def _count(self, outcome: CallOutcome) -> int:
        return sum(1 for r in self.battlelogs.values() if r.outcome == outcome)

    @property
    def players_ok(self) -> int:
        return self._count(CallOutcome.OK)

    @property
    def players_404(self) -> int:
        return self._count(CallOutcome.NOT_FOUND)

    @property
    def players_error(self) -> int:
        return self._count(CallOutcome.ERROR)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _next_cursor(page: dict[str, Any]) -> str | None:
    paging = page.get("paging")
    cursors = paging.get("cursors") if isinstance(paging, dict) else None
    after = cursors.get("after") if isinstance(cursors, dict) else None
    return after if isinstance(after, str) and after else None


def _entry(item: Any, position: int) -> RankingEntry | None:
    """Une ligne de classement ; `rank` de l'API, sinon la position ; `rating` = `eloRating`."""
    if not isinstance(item, dict) or not isinstance(item.get("tag"), str):
        return None
    try:
        tag = normalize_tag(item["tag"])
    except ValueError:
        return None
    rank = item.get("rank")
    rating = item.get("eloRating")
    return RankingEntry(
        rank=rank if _is_int(rank) else position,
        tag=tag,
        rating=rating if _is_int(rating) else None,
    )


async def fetch_ranking(api: ApiClient) -> RankingResult:
    """M1 : pages de `RANKING_PAGE_SIZE` jusqu'à `RANKING_TARGET_SIZE` joueurs.

    S'arrête à la cible, sur une page sans curseur suivant, sur une page vide ou sur un
    curseur déjà vu. Lève `ForbiddenError` / `CircuitOpenError` (gérés par `run_fetch`).
    """
    target = config.RANKING_TARGET_SIZE
    result = RankingResult(entries=[], raw_pages=[], readable=True)
    after: str | None = None
    seen_cursors: set[str] = set()
    position = 0
    while len(result.entries) < target:
        limit = min(config.RANKING_PAGE_SIZE, target - len(result.entries))
        response = await api.get_ranking_page(limit, after)
        if response.outcome != CallOutcome.OK:
            result.readable = False
            result.error = response.error or f"classement : {response.outcome}"
            return result
        page = response.payload
        items = page.get("items") if isinstance(page, dict) else None
        if not isinstance(items, list):
            result.readable = False
            result.error = "classement : page sans liste `items`"
            return result
        result.raw_pages.append(page)
        if result.season_id is None and isinstance(page.get("seasonId"), str):
            result.season_id = page["seasonId"]
        for item in items:
            if len(result.entries) >= target:
                break
            position += 1
            entry = _entry(item, position)
            if entry is None:
                result.invalid_items += 1
            else:
                result.entries.append(entry)
        after = _next_cursor(page)
        if not items or after is None or after in seen_cursors:
            break
        seen_cursors.add(after)
    return result


def _first_fatal(exc: BaseExceptionGroup) -> BaseException:
    """L'exception à relever après l'annulation des tâches : 403 d'abord, puis coupe-circuit."""
    for kind in (ForbiddenError, CircuitOpenError):
        match = exc.subgroup(kind)
        if match is not None:
            leaf: BaseException = match
            while isinstance(leaf, BaseExceptionGroup):
                leaf = leaf.exceptions[0]
            return leaf
    return exc


async def fetch_battlelogs(
    api: ApiClient,
    tags: list[str],
    results: dict[str, ApiResult] | None = None,
) -> dict[str, ApiResult]:
    """M4 : lecture parallèle (au plus `MAX_CONCURRENCY` en vol, débit sous le seau partagé).

    `results` (facultatif) est rempli au fil de l'eau : en cas d'arrêt (`ForbiddenError`,
    `CircuitOpenError`), il garde les réponses déjà reçues. Les tags en double ne sont lus
    qu'une fois.
    """
    out: dict[str, ApiResult] = {} if results is None else results
    pending: Iterator[str] = iter(dict.fromkeys(tags))

    async def worker() -> None:
        # Les tâches se partagent l'itérateur : aucun `await` entre `next` et l'appel.
        for tag in pending:
            out[tag] = await api.get_battlelog(tag)

    workers = min(config.MAX_CONCURRENCY, len(tags))
    try:
        async with asyncio.TaskGroup() as group:
            for _ in range(workers):
                group.create_task(worker())
    except BaseExceptionGroup as exc:
        raise _first_fatal(exc) from None
    return out


async def run_fetch(api: ApiClient) -> FetchResult:
    """Classement puis battlelogs. Les causes `fatal` (M21) sont rendues dans `FetchResult.fatal`."""
    try:
        ranking = await fetch_ranking(api)
    except (ForbiddenError, CircuitOpenError) as exc:
        ranking = RankingResult(entries=[], raw_pages=[], readable=False, error=str(exc))
        return FetchResult(ranking, fatal=_fatal_code(exc), fatal_detail=str(exc))
    result = FetchResult(ranking)
    if not ranking.readable:
        result.fatal = FATAL_RANKING_UNREADABLE
        result.fatal_detail = ranking.error
        return result
    try:
        await fetch_battlelogs(api, ranking.tags, result.battlelogs)
    except (ForbiddenError, CircuitOpenError) as exc:
        result.fatal = _fatal_code(exc)
        result.fatal_detail = str(exc)
    return result


def _fatal_code(exc: BaseException) -> str:
    return FATAL_FORBIDDEN if isinstance(exc, ForbiddenError) else FATAL_CIRCUIT_OPEN
