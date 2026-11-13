"""Stockage Postgres (Supabase, MVP) via psycopg 3.

Connexion : `SUPABASE_DB_URL` = URL du **pooler Supavisor en mode session** (port 5432,
IPv4 ; la connexion directe Supabase est IPv6 seulement, non joignable depuis les
runners GitHub). Une seule connexion, une transaction par étape d'écriture.

Upsert M10 : `INSERT … ON CONFLICT (battle_id) DO UPDATE SET
  seen_by_a = battles.seen_by_a OR excluded.seen_by_a,
  seen_by_b = battles.seen_by_b OR excluded.seen_by_b,
  rank_a = COALESCE(battles.rank_a, excluded.rank_a),
  rank_b = COALESCE(battles.rank_b, excluded.rank_b)
RETURNING (xmax = 0) AS inserted, …` ; les conflits de contenu se comptent en
comparant couronnes et decks dans la même requête.

À implémenter : T14. Le schéma est dans `supabase/migrations/`.
"""

from __future__ import annotations

from tracker import config


class PostgresStorage:
    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or config.get_db_url()  # jamais journalisé
        self._conn = None

    def __repr__(self) -> str:
        return "PostgresStorage(<dsn masqué>)"

    def __getattr__(self, name: str):
        raise NotImplementedError(f"PostgresStorage.{name} : T14")
