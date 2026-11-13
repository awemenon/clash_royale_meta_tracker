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
  illisible, 403, coupe-circuit, délai dépassé) : elles sont rendues dans `FetchResult.fatal`,
  avec les réponses déjà reçues.
- Échéance (D27 (3), M21 (4)) : `run_fetch(api, deadline=...)`, instant de `monotonic()`. Une
  tâche de garde dort jusqu'à l'échéance puis **annule directement** les tâches de lecture
  (requêtes en vol ou en attente de jeton) ; chaque tâche vérifie aussi l'échéance avant de
  lancer une requête. Les réponses déjà reçues sont rendues, `fatal = run_timeout`.

Implémenté : T5, T6, T15 (échéance).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator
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
FATAL_RUN_TIMEOUT = "run_timeout"  # M21 (4) : échéance de `run_fetch` atteinte (D27 (3))

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[object]]


class RunTimeoutError(Exception):
    """Échéance atteinte : les lectures en cours ont été annulées (réponses partielles gardées)."""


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

    @property
    def players_not_fetched(self) -> int:
        """Tags classés sans réponse (arrêt sur échéance, 403 ou coupe-circuit)."""
        return sum(1 for tag in self.ranking.tags if tag not in self.battlelogs)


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


async def fetch_ranking(api: ApiClient, result: RankingResult | None = None) -> RankingResult:
    """M1 : pages de `RANKING_PAGE_SIZE` jusqu'à `RANKING_TARGET_SIZE` joueurs.

    S'arrête à la cible, sur une page sans curseur suivant, sur une page vide ou sur un
    curseur déjà vu. Lève `ForbiddenError` / `CircuitOpenError` (gérés par `run_fetch`).
    `result` (facultatif, vide) est rempli au fil de l'eau : il garde les pages déjà lues
    si la lecture est interrompue.
    """
    target = config.RANKING_TARGET_SIZE
    if result is None:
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


async def _run_until(
    jobs: list[Callable[[], Awaitable[None]]],
    deadline: float | None,
    monotonic: Clock,
    sleep: Sleep,
) -> None:
    """Exécute `jobs` en parallèle (`TaskGroup` : une erreur annule les autres).

    Avec `deadline`, une tâche de garde dort jusqu'à l'échéance (`sleep(restant)`) puis
    annule directement chaque tâche encore active, avant qu'elle ne reprenne la main : une
    requête en attente de jeton ou de backoff n'est pas lancée. La garde s'arrête dès que
    toutes les tâches sont finies. Lève `RunTimeoutError` si l'échéance a coupé la lecture,
    sinon relève la première cause fatale (`_first_fatal`).
    """
    timed_out = False

    async def guard(tasks: list[asyncio.Task[None]]) -> None:
        nonlocal timed_out
        assert deadline is not None
        while (left := deadline - monotonic()) > 0:
            await sleep(left)
        active = [t for t in tasks if not t.done()]
        timed_out = bool(active)
        for task in active:
            task.cancel()

    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(job()) for job in jobs]
            if deadline is not None and tasks:
                watcher = group.create_task(guard(tasks))

                def stop_guard(_: asyncio.Task[None]) -> None:
                    if all(t.done() for t in tasks):
                        watcher.cancel()

                for task in tasks:
                    task.add_done_callback(stop_guard)
    except BaseExceptionGroup as exc:
        raise _first_fatal(exc) from None
    if timed_out:
        raise RunTimeoutError("échéance atteinte, lectures en cours annulées")


async def fetch_battlelogs(
    api: ApiClient,
    tags: list[str],
    results: dict[str, ApiResult] | None = None,
    *,
    deadline: float | None = None,
    monotonic: Clock = time.monotonic,
    sleep: Sleep = asyncio.sleep,
) -> dict[str, ApiResult]:
    """M4 : lecture parallèle (au plus `MAX_CONCURRENCY` en vol, débit sous le seau partagé).

    `results` (facultatif) est rempli au fil de l'eau : en cas d'arrêt (`ForbiddenError`,
    `CircuitOpenError`, `RunTimeoutError`), il garde les réponses déjà reçues. Les tags en
    double ne sont lus qu'une fois. `deadline` : instant de `monotonic()` au-delà duquel
    aucune requête n'est lancée et celles en cours sont annulées (`RunTimeoutError`).
    `sleep` sert seulement à la garde de l'échéance (temps simulé dans les tests).
    """
    out: dict[str, ApiResult] = {} if results is None else results
    pending: Iterator[str] = iter(dict.fromkeys(tags))
    skipped = False

    def expired() -> bool:
        return deadline is not None and monotonic() >= deadline

    async def worker() -> None:
        nonlocal skipped
        # Les tâches se partagent l'itérateur : aucun `await` entre `next` et l'appel.
        for tag in pending:
            if expired():
                skipped = True
                return
            out[tag] = await api.get_battlelog(tag)

    workers = min(config.MAX_CONCURRENCY, len(tags))
    await _run_until([worker] * workers, deadline, monotonic, sleep)
    if skipped:
        raise RunTimeoutError("échéance atteinte avant la fin des battlelogs")
    return out


async def run_fetch(
    api: ApiClient,
    *,
    deadline: float | None = None,
    monotonic: Clock = time.monotonic,
    sleep: Sleep = asyncio.sleep,
) -> FetchResult:
    """Classement puis battlelogs. Les causes `fatal` (M21) sont rendues dans `FetchResult.fatal`.

    `deadline` (D27 (3)) : instant de `monotonic()` (horloge du seau en production). À
    l'échéance, les lectures en cours sont annulées et le résultat rendu contient les
    réponses **partielles** déjà reçues, avec `fatal = FATAL_RUN_TIMEOUT` ; un classement
    interrompu est illisible (D27 (1)). Sans `deadline`, aucune garde n'est lancée.
    `monotonic` et `sleep` sont injectables (horloge simulée).
    """
    ranking = RankingResult(entries=[], raw_pages=[], readable=True)
    result = FetchResult(ranking)

    def timeout(where: str) -> FetchResult:
        result.fatal = FATAL_RUN_TIMEOUT
        result.fatal_detail = f"échéance atteinte pendant la lecture {where}"
        return result

    async def read_ranking() -> None:
        await fetch_ranking(api, ranking)

    try:
        if deadline is not None and monotonic() >= deadline:
            raise RunTimeoutError("échéance déjà atteinte")
        if deadline is None:
            await read_ranking()  # chemin d'origine, sans garde
        else:
            await _run_until([read_ranking], deadline, monotonic, sleep)
    except (ForbiddenError, CircuitOpenError) as exc:
        failed = RankingResult(entries=[], raw_pages=[], readable=False, error=str(exc))
        return FetchResult(failed, fatal=_fatal_code(exc), fatal_detail=str(exc))
    except RunTimeoutError:
        ranking.readable = False
        ranking.error = "classement : échéance atteinte avant la fin de la lecture"
        return timeout("du classement")
    if not ranking.readable:
        result.fatal = FATAL_RANKING_UNREADABLE
        result.fatal_detail = ranking.error
        return result
    try:
        await fetch_battlelogs(
            api, ranking.tags, result.battlelogs, deadline=deadline, monotonic=monotonic, sleep=sleep
        )
    except (ForbiddenError, CircuitOpenError) as exc:
        result.fatal = _fatal_code(exc)
        result.fatal_detail = str(exc)
    except RunTimeoutError:
        return timeout("des battlelogs")
    return result


def _fatal_code(exc: BaseException) -> str:
    return FATAL_FORBIDDEN if isinstance(exc, ForbiddenError) else FATAL_CIRCUIT_OPEN
