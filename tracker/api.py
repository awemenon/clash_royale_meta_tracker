"""Client de l'API Clash Royale via le proxy RoyaleAPI (M4, M5, M18).

Conception (voir ARCHITECTURE.md §4) :
- `httpx.AsyncClient`, au plus `MAX_CONCURRENCY` requêtes en vol ;
- un `TokenBucket` unique partagé par toutes les tâches (`MAX_REQUESTS_PER_SECOND`) ;
- un 429 met **tout** le seau en pause (`Retry-After` ou `RATE_LIMIT_COOLDOWN_S`) ;
- `CircuitBreaker` : coupe le passage si ≥ `ABORT_ERROR_RATE` des `ABORT_MIN_CALLS`
  premières requêtes logiques échouent ;
- 403 → `ForbiddenError` (le passage s'arrête en `failed`).

Le transport httpx est injectable : les tests utilisent `httpx.MockTransport`
avec les fixtures de `tests/fixtures/`, sans réseau.

Sécurité : l'en-tête `Authorization` n'est jamais journalisé ; les messages d'erreur
ne contiennent que le code HTTP et le chemin.

Implémenté : T3 (TokenBucket, backoff_delay, CircuitBreaker). À implémenter : T4 (ApiClient).
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from tracker import config
from tracker.models import ApiResult

# httpx journalise les URL au niveau INFO : on le fait taire (pas de fuite de contexte).
logging.getLogger("httpx").setLevel(logging.WARNING)


class ForbiddenError(RuntimeError):
    """403 : clé ou IP refusée. Le passage s'arrête immédiatement (M5)."""


class CircuitOpenError(RuntimeError):
    """Coupe-circuit déclenché : API considérée indisponible (M5)."""


@dataclass
class ApiStats:
    """Compteurs bruts du passage, reportés dans `collection_runs` (M18)."""

    requests_total: int = 0  # requêtes logiques
    requests_failed: int = 0  # en échec après retries
    http_attempts: int = 0
    http_429: int = 0
    http_5xx: int = 0
    http_timeout: int = 0
    retries_total: int = 0


class TokenBucket:
    """Seau à jetons asynchrone partagé (M4). `clock` / `sleep` injectables pour les tests.

    - `rate_per_s` jetons sont produits par seconde, jusqu'à `capacity` jetons stockés.
      Par défaut `capacity = 1` : aucune rafale, les requêtes sont espacées d'au moins
      `1 / rate_per_s` seconde, ce qui garantit le plafond sur toute fenêtre de temps.
    - Le seau démarre plein.
    - Les appelants sont servis un par un, dans l'ordre d'arrivée (verrou asyncio).
    - `clock()` renvoie des secondes monotones (`time.monotonic` par défaut) ;
      `sleep(s)` est une coroutine (`asyncio.sleep` par défaut) ou une fonction synchrone.
    """

    def __init__(
        self,
        rate_per_s: float = config.MAX_REQUESTS_PER_SECOND,
        capacity: float | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], object] | None = None,
    ) -> None:
        if rate_per_s <= 0:
            raise ValueError("rate_per_s doit être > 0")
        self.rate_per_s = float(rate_per_s)
        self.capacity = 1.0 if capacity is None else float(capacity)
        if self.capacity < 1:
            raise ValueError("capacity doit être ≥ 1")
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._tokens = self.capacity
        self._last = self._clock()
        self._paused_until = float("-inf")
        self._lock = asyncio.Lock()

    @property
    def paused_until(self) -> float:
        """Instant (horloge du seau) de fin de la pause 429 en cours ; `-inf` si aucune."""
        return self._paused_until

    def _refill(self, now: float) -> None:
        elapsed = max(0.0, now - self._last)
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_s)
        self._last = now

    async def _wait(self, seconds: float) -> None:
        result = self._sleep(seconds)
        if inspect.isawaitable(result):
            await result

    async def acquire(self) -> None:
        """Attend qu'un jeton soit disponible (et que la pause 429 éventuelle soit finie)."""
        async with self._lock:
            while True:
                now = self._clock()
                if now < self._paused_until:
                    await self._wait(self._paused_until - now)
                    continue
                self._refill(now)
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                await self._wait((1 - self._tokens) / self.rate_per_s)

    def pause(self, seconds: float) -> None:
        """Suspend toutes les acquisitions pendant `seconds` (après un 429).

        Une pause plus courte que celle en cours ne la raccourcit pas.
        """
        if seconds <= 0:
            return
        self._paused_until = max(self._paused_until, self._clock() + seconds)


def backoff_delay(attempt: int, rand: Callable[[], float]) -> float:
    """M5 : `min(RETRY_BACKOFF_BASE_S × 2^(attempt−1), RETRY_BACKOFF_MAX_S)` × (1 ± RETRY_JITTER).

    `attempt` commence à 1 (premier retry). `rand()` renvoie un flottant dans [0, 1).
    Le jitter est uniforme : `rand() = 0` → −RETRY_JITTER, `0.5` → 0, `→ 1` → +RETRY_JITTER.
    """
    if attempt < 1:
        raise ValueError("attempt commence à 1")
    delay = float(config.RETRY_BACKOFF_BASE_S)
    for _ in range(attempt - 1):  # doublement borné : pas de dépassement pour un grand `attempt`
        if delay >= config.RETRY_BACKOFF_MAX_S:
            break
        delay *= 2
    delay = min(delay, float(config.RETRY_BACKOFF_MAX_S))
    return delay * (1 + config.RETRY_JITTER * (2 * rand() - 1))


class CircuitBreaker:
    """M5 : évalue le taux d'échec sur les `ABORT_MIN_CALLS` premières requêtes logiques.

    Seules les `min_calls` premières requêtes comptent. Le coupe-circuit ne peut s'ouvrir
    qu'une fois ces `min_calls` requêtes enregistrées ; le verdict est ensuite figé.
    """

    def __init__(
        self,
        min_calls: int = config.ABORT_MIN_CALLS,
        error_rate: float = config.ABORT_ERROR_RATE,
    ) -> None:
        if min_calls < 1:
            raise ValueError("min_calls doit être ≥ 1")
        self.min_calls = min_calls
        self.error_rate = error_rate
        self.calls = 0
        self.failures = 0

    def record(self, failed: bool) -> None:
        if self.calls >= self.min_calls:
            return
        self.calls += 1
        if failed:
            self.failures += 1

    @property
    def open(self) -> bool:
        return self.calls >= self.min_calls and self.failures / self.calls >= self.error_rate


class ApiClient:
    """Client asynchrone. Usage : `async with ApiClient(token) as api: ...`."""

    def __init__(
        self,
        token: str,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        bucket: TokenBucket | None = None,
    ) -> None:
        self._token = token
        self.base_url = base_url or config.get_api_base_url()
        self._transport = transport
        self._bucket = bucket
        self.stats = ApiStats()

    def __repr__(self) -> str:  # ne jamais exposer le jeton
        return f"ApiClient(base_url={self.base_url!r})"

    async def __aenter__(self) -> ApiClient:
        raise NotImplementedError("T4")

    async def __aexit__(self, *exc: object) -> None:
        raise NotImplementedError("T4")

    async def get_json(self, path: str, params: dict[str, object] | None = None) -> ApiResult:
        """Requête logique avec retries (M5). Lève `ForbiddenError` / `CircuitOpenError`."""
        raise NotImplementedError("T4")

    async def get_ranking_page(self, limit: int, after: str | None = None) -> ApiResult:
        """M1 : une page du classement Path of Legends (`RANKING_PATH`)."""
        raise NotImplementedError("T4")

    async def get_battlelog(self, tag: str) -> ApiResult:
        """Battlelog d'un joueur (tag normalisé, encodé `%23…` dans le chemin)."""
        raise NotImplementedError("T4")
