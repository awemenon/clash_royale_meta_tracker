"""One collection pass: ranking snapshot -> battlelogs -> dedup -> PostgreSQL.

Designed to run several times a day (cron / scheduler loop). Every pass is
idempotent: a battle already stored is only recorded as an extra observation.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

import psycopg

from . import db
from .api import ApiError, ClashRoyaleClient
from .config import Settings
from .parsing import normalize_tag, parse_battle

log = logging.getLogger(__name__)


@dataclass
class RunStats:
    players_requested: int = 0
    players_ok: int = 0
    players_failed: int = 0
    battles_seen: int = 0
    battles_new: int = 0
    api_requests: int = 0
    failures: list[str] = field(default_factory=list)


async def collect_once(settings: Settings, conn: psycopg.Connection, client: ClashRoyaleClient) -> RunStats:
    run_id = db.start_run(conn, settings.ranking_source, settings.location_id)
    stats = RunStats()
    try:
        try:
            db.upsert_cards(conn, await client.get_cards())
        except ApiError as e:  # card catalog is nice-to-have, never blocks collection
            log.warning("card catalog refresh failed: %s", e)

        snapshot_at = datetime.now(timezone.utc)
        ranking = await client.get_rankings(settings.ranking_source, settings.location_id, settings.top_n)
        db.store_ranking(conn, run_id, snapshot_at, ranking)
        tags = [normalize_tag(it["tag"]) for it in ranking]
        stats.players_requested = len(tags)
        log.info("run %s: ranking has %d players", run_id, len(tags))

        sem = asyncio.Semaphore(settings.concurrency)

        async def fetch(tag: str):
            async with sem:
                try:
                    return tag, await client.get_battlelog(tag), None
                except Exception as e:  # noqa: BLE001 — one player must never kill the pass
                    return tag, None, e

        for fut in asyncio.as_completed([fetch(t) for t in tags]):
            tag, entries, err = await fut
            if err is not None:
                stats.players_failed += 1
                stats.failures.append(f"{tag}: {err}")
                log.warning("battlelog %s failed: %s", tag, err)
                continue
            battles = [b for b in (parse_battle(e) for e in entries or []) if b is not None]
            stats.battles_seen += len(battles)
            stats.battles_new += db.store_battles(conn, run_id, tag, battles)
            stats.players_ok += 1

        stats.api_requests = client.requests_made
        failed_ratio = stats.players_failed / max(1, stats.players_requested)
        status = "ok" if stats.players_failed == 0 else ("partial" if failed_ratio < 0.5 else "failed")
        db.finish_run(conn, run_id, status=status, error="\n".join(stats.failures[:20]) or None,
                      **_stat_cols(stats))
        log.info("run %s %s: %s", run_id, status, _stat_cols(stats))
        return stats
    except Exception as e:
        conn.rollback()
        stats.api_requests = client.requests_made
        db.finish_run(conn, run_id, status="failed", error=repr(e), **_stat_cols(stats))
        raise


def _stat_cols(s: RunStats) -> dict[str, int]:
    return {
        "players_requested": s.players_requested,
        "players_ok": s.players_ok,
        "players_failed": s.players_failed,
        "battles_seen": s.battles_seen,
        "battles_new": s.battles_new,
        "api_requests": s.api_requests,
    }


async def run(settings: Settings) -> RunStats:
    with db.connect(settings.database_url) as conn:
        db.init_schema(conn)
        async with ClashRoyaleClient(
            settings.api_token,
            settings.api_base_url,
            max_rps=settings.max_requests_per_second,
            timeout_s=settings.request_timeout_s,
            max_retries=settings.max_retries,
        ) as client:
            return await collect_once(settings, conn, client)
