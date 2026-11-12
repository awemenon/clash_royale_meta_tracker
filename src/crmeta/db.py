"""PostgreSQL persistence. All writes are idempotent (ON CONFLICT DO NOTHING/UPDATE)."""

from __future__ import annotations

from datetime import datetime
from importlib import resources
from typing import Any, Iterable

import psycopg
from psycopg.types.json import Jsonb

from .parsing import BattleRecord, normalize_tag


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url)


def init_schema(conn: psycopg.Connection) -> None:
    sql = resources.files("crmeta").joinpath("schema.sql").read_text()
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def start_run(conn: psycopg.Connection, ranking_source: str, location_id: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO collection_runs (ranking_source, location_id) VALUES (%s, %s) RETURNING run_id",
            (ranking_source, location_id),
        )
        run_id = cur.fetchone()[0]
    conn.commit()
    return run_id


def finish_run(conn: psycopg.Connection, run_id: int, *, status: str, error: str | None = None, **stats: Any) -> None:
    cols = ["finished_at = now()", "status = %(status)s", "error = %(error)s"]
    cols += [f"{k} = %({k})s" for k in stats]
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE collection_runs SET {', '.join(cols)} WHERE run_id = %(run_id)s",
            {"run_id": run_id, "status": status, "error": error, **stats},
        )
    conn.commit()


def upsert_cards(conn: psycopg.Connection, payload: dict[str, Any]) -> int:
    rows = []
    for key, is_support in (("items", False), ("supportItems", True)):
        for c in payload.get(key, []) or []:
            rows.append(
                (c["id"], c.get("name", ""), c.get("rarity"), c.get("elixirCost"),
                 c.get("maxLevel"), c.get("maxEvolutionLevel"), is_support)
            )
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO cards (card_id, name, rarity, elixir_cost, max_level, max_evolution_level, is_support)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (card_id) DO UPDATE SET
                name = EXCLUDED.name, rarity = EXCLUDED.rarity, elixir_cost = EXCLUDED.elixir_cost,
                max_level = EXCLUDED.max_level, max_evolution_level = EXCLUDED.max_evolution_level,
                is_support = EXCLUDED.is_support, updated_at = now()
            """,
            rows,
        )
    conn.commit()
    return len(rows)


def store_ranking(conn: psycopg.Connection, run_id: int, snapshot_at: datetime, items: Iterable[dict[str, Any]]) -> int:
    players, ranks = [], []
    for i, it in enumerate(items):
        tag = normalize_tag(it["tag"])
        clan = it.get("clan") or {}
        players.append((tag, it.get("name"), it.get("expLevel"), clan.get("tag"), clan.get("name")))
        ranks.append((run_id, snapshot_at, tag, it.get("rank") or i + 1, it.get("eloRating"), it.get("trophies")))
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO players (player_tag, name, exp_level, clan_tag, clan_name, last_seen)
            VALUES (%s, %s, %s, %s, %s, now())
            ON CONFLICT (player_tag) DO UPDATE SET
                name = EXCLUDED.name, exp_level = EXCLUDED.exp_level,
                clan_tag = EXCLUDED.clan_tag, clan_name = EXCLUDED.clan_name, last_seen = now()
            """,
            players,
        )
        cur.executemany(
            """
            INSERT INTO ranking_snapshots (run_id, snapshot_at, player_tag, rank, elo_rating, trophies)
            VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
            """,
            ranks,
        )
    conn.commit()
    return len(ranks)


def store_battles(conn: psycopg.Connection, run_id: int, observer_tag: str, battles: Iterable[BattleRecord]) -> int:
    """Store battles seen in `observer_tag`'s battlelog. Returns number of new battles."""
    observer_tag = normalize_tag(observer_tag)
    new = 0
    with conn.transaction(), conn.cursor() as cur:
        for b in battles:
            cur.execute(
                """
                INSERT INTO battles (battle_id, battle_time, battle_type, game_mode_id, game_mode_name,
                                     arena_id, arena_name, league_number, deck_selection,
                                     is_ladder_tournament, team_size, first_seen_run_id, raw)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (battle_id) DO NOTHING
                """,
                (b.battle_id, b.battle_time, b.battle_type, b.game_mode_id, b.game_mode_name,
                 b.arena_id, b.arena_name, b.league_number, b.deck_selection,
                 b.is_ladder_tournament, b.team_size, run_id, Jsonb(b.raw)),
            )
            if cur.rowcount == 1:
                new += 1
                _insert_details(cur, b)
            cur.execute(
                "INSERT INTO battle_observations (battle_id, observer_tag, run_id) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (b.battle_id, observer_tag, run_id),
            )
    return new


def _insert_details(cur: psycopg.Cursor, b: BattleRecord) -> None:
    for p in b.participants:
        cur.execute(
            """
            INSERT INTO battle_participants (battle_id, player_tag, side, crowns, result,
                                             starting_trophies, trophy_change, elixir_leaked, deck_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (b.battle_id, p.player_tag, p.side, p.crowns, p.result,
             p.starting_trophies, p.trophy_change, p.elixir_leaked, p.deck_hash),
        )
        if p.cards:
            cur.executemany(
                "INSERT INTO battle_cards (battle_id, player_tag, card_id, slot, card_level, evolution_level) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                [(b.battle_id, p.player_tag, c.card_id, c.slot, c.level, c.evolution_level) for c in p.cards],
            )
        if p.support_cards:
            cur.executemany(
                "INSERT INTO battle_support_cards (battle_id, player_tag, card_id, card_level) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                [(b.battle_id, p.player_tag, c.card_id, c.level) for c in p.support_cards],
            )
        if p.deck_hash:
            cur.execute(
                "INSERT INTO decks (deck_hash, card_ids) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (p.deck_hash, sorted(c.card_id for c in p.cards)),
            )
