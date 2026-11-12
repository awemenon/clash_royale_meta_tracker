"""Data-quality checks — the project's top priority is a trustworthy history."""

from __future__ import annotations

from typing import Any

import psycopg

CHECKS: dict[str, str] = {
    "last_runs": """
        SELECT run_id, started_at, status, players_requested, players_ok, players_failed,
               battles_seen, battles_new, api_requests
        FROM collection_runs ORDER BY run_id DESC LIMIT 10
    """,
    "battles_per_day": """
        SELECT (battle_time AT TIME ZONE 'UTC')::date AS day, battle_type, count(*) AS battles
        FROM battles GROUP BY 1, 2 ORDER BY 1 DESC, 3 DESC LIMIT 30
    """,
    "sampled_per_day": """
        SELECT battle_date AS day, battle_type, count(*) AS sampled_battles
        FROM v_sampled_battles GROUP BY 1, 2 ORDER BY 1 DESC, 3 DESC LIMIT 30
    """,
    # Battles seen by both players: proves cross-log dedup works on real data.
    "double_observed_share": """
        SELECT round(100.0 * count(*) FILTER (WHERE n = 2) / NULLIF(count(*), 0), 2) AS pct_seen_twice,
               count(*) AS battles
        FROM (SELECT battle_id, count(*) AS n FROM battle_observations GROUP BY 1) t
    """,
    # Same pair of players, same type, < 5 s apart but different ids => dedup key too strict.
    "suspected_duplicates": """
        WITH pairs AS (
            SELECT b.battle_id, b.battle_type, b.battle_time,
                   string_agg(p.player_tag, ',' ORDER BY p.player_tag) AS tags
            FROM battles b JOIN battle_participants p USING (battle_id)
            GROUP BY 1, 2, 3
        )
        SELECT a.battle_id AS a, b.battle_id AS b, a.tags, a.battle_time, b.battle_time AS other_time
        FROM pairs a JOIN pairs b
          ON a.tags = b.tags AND a.battle_type = b.battle_type AND a.battle_id < b.battle_id
         AND abs(extract(epoch FROM a.battle_time - b.battle_time)) < 5
        LIMIT 20
    """,
    "decks_without_8_cards": """
        SELECT count(*) AS participants
        FROM (SELECT battle_id, player_tag, count(*) AS n FROM battle_cards GROUP BY 1, 2) t
        WHERE n <> 8
    """,
}


def run_checks(conn: psycopg.Connection) -> dict[str, tuple[list[str], list[tuple[Any, ...]]]]:
    out = {}
    with conn.cursor() as cur:
        for name, sql in CHECKS.items():
            cur.execute(sql)
            cols = [d.name for d in cur.description]
            out[name] = (cols, cur.fetchall())
    return out


def format_report(results: dict[str, tuple[list[str], list[tuple[Any, ...]]]]) -> str:
    lines = []
    for name, (cols, rows) in results.items():
        lines.append(f"== {name} ==")
        lines.append(" | ".join(cols))
        lines.extend(" | ".join("" if v is None else str(v) for v in r) for r in rows)
        if not rows:
            lines.append("(none)")
        lines.append("")
    return "\n".join(lines)
