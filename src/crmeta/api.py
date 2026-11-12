"""Async client for the official Clash Royale API.

Handles auth, tag encoding, rate limiting, retries (429 / 5xx / network) and
cursor pagination. Keys are IP-whitelisted by Supercell; when running from a
host with a dynamic IP, point CR_API_BASE_URL at a fixed-IP proxy
(e.g. https://proxy.royaleapi.dev/v1).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import quote

import httpx


class ApiError(Exception):
    def __init__(self, status: int, path: str, body: str = ""):
        super().__init__(f"HTTP {status} on {path}: {body[:200]}")
        self.status = status
        self.path = path


def encode_tag(tag: str) -> str:
    tag = tag.strip().upper()
    if not tag.startswith("#"):
        tag = "#" + tag
    return quote(tag, safe="")


class RateLimiter:
    """Simple async limiter: at most `rate` request starts per second."""

    def __init__(self, rate: float):
        self._interval = 1.0 / rate if rate > 0 else 0.0
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        if not self._interval:
            return
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self._interval
        if delay > 0:
            await asyncio.sleep(delay)


class ClashRoyaleClient:
    def __init__(
        self,
        token: str,
        base_url: str,
        *,
        max_rps: float = 15.0,
        timeout_s: float = 20.0,
        max_retries: int = 5,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=timeout_s,
            transport=transport,
        )
        self._limiter = RateLimiter(max_rps)
        self._max_retries = max_retries
        self.requests_made = 0

    async def __aenter__(self) -> "ClashRoyaleClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        attempt = 0
        while True:
            await self._limiter.wait()
            self.requests_made += 1
            try:
                resp = await self._http.get(path, params=params)
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    raise
                await asyncio.sleep(_backoff(attempt))
                attempt += 1
                continue
            if resp.status_code == 200:
                return resp.json()
            retryable = resp.status_code == 429 or resp.status_code >= 500
            if not retryable or attempt >= self._max_retries:
                raise ApiError(resp.status_code, path, resp.text)
            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else _backoff(attempt)
            await asyncio.sleep(delay)
            attempt += 1

    # ---- endpoints -----------------------------------------------------

    async def get_battlelog(self, tag: str) -> list[dict[str, Any]]:
        return await self.get(f"/players/{encode_tag(tag)}/battlelog")

    async def get_cards(self) -> dict[str, Any]:
        return await self.get("/cards")

    async def get_rankings(self, source: str, location_id: str, limit: int) -> list[dict[str, Any]]:
        if source == "pathoflegend":
            path = f"/locations/{location_id}/pathoflegend/players"
        elif source == "trophies":
            path = f"/locations/{location_id}/rankings/players"
        else:
            raise ValueError(f"unknown ranking source: {source}")
        items: list[dict[str, Any]] = []
        after: str | None = None
        while len(items) < limit:
            params: dict[str, Any] = {"limit": min(1000, limit - len(items))}
            if after:
                params["after"] = after
            page = await self.get(path, params)
            batch = page.get("items", [])
            items.extend(batch)
            after = (page.get("paging") or {}).get("cursors", {}).get("after")
            if not batch or not after:
                break
        return items[:limit]


def _backoff(attempt: int) -> float:
    return min(30.0, 0.5 * (2**attempt))
