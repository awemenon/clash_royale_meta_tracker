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

Implémenté : T3 (TokenBucket, backoff_delay, CircuitBreaker), T4 (ApiClient).
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from tracker import config
from tracker.models import ApiResult, CallOutcome
from tracker.normalize import normalize_tag

_log = logging.getLogger(__name__)

# httpx journalise les URL au niveau INFO : on le fait taire (pas de fuite de contexte).
logging.getLogger("httpx").setLevel(logging.WARNING)


# Borne technique de l'exposant de `backoff_delay` (2^64 × base dépasse tout plafond réaliste).
_BACKOFF_MAX_EXPONENT = 64


def _instant_after(start: float, delay: float) -> float:
    """Plus petit flottant `t` tel que `t - start >= delay` (addition arrondie vers le haut).

    Sert au seau à jetons : l'heure du prochain départ n'est jamais arrondie *avant*
    `start + delay`, même quand `delay` est inférieur à l'ULP de l'horloge (débits très
    élevés) ; elle est alors repoussée d'un ULP, donc toujours strictement atteignable.
    """
    t = start + delay
    while t - start < delay:
        t = math.nextafter(t, math.inf)
    return t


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
        """Attend qu'un jeton soit disponible (et que la pause 429 éventuelle soit finie).

        Robuste aux arrondis (D27) : s'il manque un jeton, on calcule **une fois** l'instant
        absolu `target` où il sera disponible, puis on attend que l'horloge l'atteigne ; le
        jeton est alors acquis par construction, sans recalculer le manque à partir de
        l'horloge (ce qui bouclait quand `(1 − jetons) / débit` passait sous l'ULP).
        """
        async with self._lock:
            target: float | None = None
            while True:
                now = self._clock()
                if now < self._paused_until:
                    await self._wait(self._paused_until - now)
                    continue
                if target is None:
                    self._refill(now)
                    if self._tokens >= 1:
                        break
                    target = _instant_after(now, (1 - self._tokens) / self.rate_per_s)
                elif now >= target:
                    # Un jeton exactement à `target`, plus ce qui a coulé depuis (réveil tardif,
                    # pause 429), dans la limite de la capacité.
                    self._tokens = 1.0
                    self._last = target
                    self._refill(now)
                    break
                await self._wait(target - now)
            self._tokens = max(0.0, self._tokens - 1)

    def pause(self, seconds: float) -> None:
        """Suspend toutes les acquisitions pendant `seconds` (après un 429).

        Une pause plus courte que celle en cours ne la raccourcit pas.
        """
        if seconds <= 0:
            return
        self._paused_until = max(self._paused_until, self._clock() + seconds)


def backoff_delay(attempt: int, rand: Callable[[], float]) -> float:
    """M5 + D22 : `min(RETRY_BACKOFF_BASE_S × 2^(attempt−1) × (1 ± RETRY_JITTER), RETRY_BACKOFF_MAX_S)`.

    Le plafond est **absolu** (D22) : le jitter est appliqué au délai exponentiel, puis le
    résultat est plafonné. Aucun délai ne dépasse donc `RETRY_BACKOFF_MAX_S`.
    `attempt` commence à 1 (premier retry). `rand()` renvoie un flottant dans [0, 1).
    Le jitter est uniforme : `rand() = 0` → −RETRY_JITTER, `0.5` → 0, `→ 1` → +RETRY_JITTER.
    """
    if attempt < 1:
        raise ValueError("attempt commence à 1")
    # Exposant borné : au-delà, le délai est de toute façon plafonné (pas de dépassement flottant).
    exponent = min(attempt - 1, _BACKOFF_MAX_EXPONENT)
    delay = float(config.RETRY_BACKOFF_BASE_S) * 2.0**exponent
    delay *= 1 + config.RETRY_JITTER * (2 * rand() - 1)
    return min(delay, float(config.RETRY_BACKOFF_MAX_S))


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


class _Secret:
    """Enveloppe d'un secret : `repr` / `str` ne montrent jamais la valeur."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "<secret>"

    __str__ = __repr__


def _parse_retry_after(value: str | None) -> float | None:
    """`Retry-After` en secondes (forme numérique seulement) ; `None` si absent ou illisible."""
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    if seconds != seconds or seconds < 0 or seconds == float("inf"):  # NaN, négatif, infini
        return None
    return seconds


_HTTP_FORBIDDEN = 403
_HTTP_NOT_FOUND = 404
_HTTP_TOO_MANY_REQUESTS = 429


def _is_success(status: int) -> bool:
    return 200 <= status < 300


def _is_server_error(status: int) -> bool:
    return 500 <= status < 600


class ApiClient:
    """Client asynchrone. Usage : `async with ApiClient(token) as api: ...`.

    - `token` : jeton Bearer ; par défaut `config.get_api_token()` (`CR_API_TOKEN`).
      Il n'apparaît dans aucun `repr`, message d'erreur ni log.
    - `base_url` : par défaut `config.get_api_base_url()` (`CR_API_BASE_URL` ou proxy RoyaleAPI).
    - `transport`, `bucket`, `breaker`, `sleep`, `rand` : injectables pour les tests
      (`sleep` sert aux backoffs ; le seau a sa propre horloge).
    """

    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        bucket: TokenBucket | None = None,
        breaker: CircuitBreaker | None = None,
        sleep: Callable[[float], object] | None = None,
        rand: Callable[[], float] | None = None,
    ) -> None:
        self._token = _Secret(token if token is not None else config.get_api_token())
        self.base_url = base_url or config.get_api_base_url()
        self._transport = transport
        self._bucket = bucket or TokenBucket()
        self.breaker = breaker or CircuitBreaker()
        self._sleep = sleep or asyncio.sleep
        self._rand = rand or random.random
        self._semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY)
        self._http: httpx.AsyncClient | None = None
        self.stats = ApiStats()

    def __repr__(self) -> str:  # ne jamais exposer le jeton
        return f"ApiClient(base_url={self.base_url!r})"

    @property
    def bucket(self) -> TokenBucket:
        return self._bucket

    async def __aenter__(self) -> ApiClient:
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            transport=self._transport,
            timeout=httpx.Timeout(config.REQUEST_TIMEOUT_S),
            headers={"Accept": "application/json"},
        )
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def _wait(self, seconds: float) -> None:
        result = self._sleep(seconds)
        if inspect.isawaitable(result):
            await result

    async def _attempt(self, path: str, params: dict[str, object] | None) -> httpx.Response:
        """Une tentative HTTP : sous le sémaphore, après un jeton du seau (M4)."""
        if self._http is None:
            raise RuntimeError("ApiClient s'utilise dans `async with`")
        async with self._semaphore:
            await self._bucket.acquire()
            self.stats.http_attempts += 1
            # Le jeton est ajouté ici seulement : il n'est stocké dans aucun objet httpx durable.
            return await self._http.get(
                path,
                params=params,
                headers={"Authorization": f"Bearer {self._token.reveal()}"},
            )

    def _finish(self, result: ApiResult, failed: bool) -> ApiResult:
        if failed:
            self.stats.requests_failed += 1
        self.stats.retries_total += max(0, result.attempts - 1)
        self.breaker.record(failed=failed)
        if self.breaker.open:
            raise CircuitOpenError(
                f"coupe-circuit : {self.breaker.failures}/{self.breaker.calls} requêtes en échec"
            )
        return result

    async def get_json(self, path: str, params: dict[str, object] | None = None) -> ApiResult:
        """Requête logique avec retries (M5). Lève `ForbiddenError` / `CircuitOpenError`.

        - 2xx → `OK` ; 404 → `NOT_FOUND` sans retry (pas un échec, D23) ;
        - 403 → `ForbiddenError` immédiate ;
        - 429 → pause globale du seau `max(Retry-After, RATE_LIMIT_COOLDOWN_S)` ; sans
          `Retry-After`, la requête attend aussi `backoff_delay(n)` ; puis retry ;
        - 5xx, timeout, erreur réseau, JSON illisible → `backoff_delay(n)` puis retry ;
        - autre 4xx → `ERROR` sans retry ;
        - après `RETRY_MAX_ATTEMPTS` tentatives → `ERROR`.
        Les messages ne contiennent que le code HTTP (ou la nature de l'erreur) et le chemin.
        """
        if self.breaker.open:
            raise CircuitOpenError("coupe-circuit déjà ouvert")
        self.stats.requests_total += 1
        last_status: int | None = None
        last_error = ""
        attempt = 0
        while attempt < config.RETRY_MAX_ATTEMPTS:
            attempt += 1
            retry_wait: float | None = None  # attente propre à cette requête avant le retry
            try:
                response = await self._attempt(path, params)
            except httpx.TimeoutException:
                self.stats.http_timeout += 1
                last_status, last_error = None, f"timeout sur {path}"
            except httpx.TransportError as exc:
                last_status, last_error = None, f"erreur réseau ({type(exc).__name__}) sur {path}"
            else:
                status = response.status_code
                last_status = status
                if _is_success(status):
                    try:
                        payload = response.json()
                    except ValueError:
                        last_error = f"HTTP {status} sur {path} : JSON illisible"
                    else:
                        return self._finish(ApiResult(CallOutcome.OK, status, payload, attempt), False)
                elif status == _HTTP_NOT_FOUND:
                    return self._finish(
                        ApiResult(CallOutcome.NOT_FOUND, status, None, attempt, f"HTTP {status} sur {path}"),
                        False,
                    )
                elif status == _HTTP_FORBIDDEN:
                    self.stats.requests_failed += 1
                    self.stats.retries_total += attempt - 1
                    _log.error("HTTP %s sur %s : accès refusé, arrêt du passage", status, path)
                    raise ForbiddenError(f"HTTP {status} sur {path} : clé ou IP refusée")
                elif status == _HTTP_TOO_MANY_REQUESTS:
                    self.stats.http_429 += 1
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    self._bucket.pause(max(retry_after or 0.0, float(config.RATE_LIMIT_COOLDOWN_S)))
                    if retry_after is None:
                        retry_wait = backoff_delay(attempt, self._rand)
                    else:
                        retry_wait = 0.0  # la pause globale du seau couvre Retry-After
                    last_error = f"HTTP {status} sur {path}"
                elif _is_server_error(status):
                    self.stats.http_5xx += 1
                    last_error = f"HTTP {status} sur {path}"
                else:
                    last_error = f"HTTP {status} sur {path}"
                    _log.warning("%s : pas de retry", last_error)
                    return self._finish(
                        ApiResult(CallOutcome.ERROR, status, None, attempt, last_error), True
                    )
            if attempt >= config.RETRY_MAX_ATTEMPTS:
                break
            delay = backoff_delay(attempt, self._rand) if retry_wait is None else retry_wait
            _log.warning("%s : tentative %d/%d, retry dans %.1f s", last_error, attempt,
                         config.RETRY_MAX_ATTEMPTS, delay)
            if delay > 0:
                await self._wait(delay)
        _log.warning("%s : échec après %d tentatives", last_error, attempt)
        return self._finish(ApiResult(CallOutcome.ERROR, last_status, None, attempt, last_error), True)

    async def get_ranking_page(self, limit: int, after: str | None = None) -> ApiResult:
        """M1 : une page du classement Path of Legends (`RANKING_PATH`)."""
        params: dict[str, object] = {"limit": limit}
        if after:
            params["after"] = after
        return await self.get_json(config.RANKING_PATH, params)

    async def get_battlelog(self, tag: str) -> ApiResult:
        """Battlelog d'un joueur (tag normalisé, encodé `%23…` dans le chemin)."""
        encoded = quote(normalize_tag(tag), safe="")
        return await self.get_json(config.BATTLELOG_PATH.format(tag=encoded))

    async def get_cards(self) -> ApiResult:
        """§11.3 : référentiel des cartes (`CARDS_PATH`), même politique M4/M5 que la collecte."""
        return await self.get_json(config.CARDS_PATH)
