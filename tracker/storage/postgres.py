"""Stockage Postgres (Supabase, MVP) via psycopg 3.

Connexion : `SUPABASE_DB_URL` = URL du **pooler Supavisor en mode session** (port 5432,
IPv4 ; la connexion directe Supabase est IPv6 seulement, non joignable depuis les
runners GitHub). Une seule connexion, ouverte à la première utilisation, en
`autocommit` ; chaque étape d'écriture est une transaction (`conn.transaction()`).
Fuseau de session forcé à UTC : les `timestamptz` relus sont en UTC.

Upsert M10 : `INSERT … ON CONFLICT (battle_id) DO UPDATE SET
  seen_by_a = battles.seen_by_a OR excluded.seen_by_a,
  seen_by_b = battles.seen_by_b OR excluded.seen_by_b,
  rank_a = COALESCE(battles.rank_a, excluded.rank_a),
  rank_b = COALESCE(battles.rank_b, excluded.rank_b)
RETURNING (xmax = 0) AS inserted`. Les conflits de contenu (couronnes, decks) se
comptent en comparant les lignes reçues à celles déjà en base, lues `FOR UPDATE`
dans la même transaction : la première version est conservée.

Secret : la chaîne de connexion n'apparaît jamais dans `repr` ni dans les messages
d'exception (`StorageConnectionError` masque le mot de passe et la chaîne entière).

Le schéma est dans `supabase/migrations/`. Sémantique vérifiée par
`tests/test_storage_contract.py` (identique à FileStorage).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import unquote, urlsplit

from tracker import config
from tracker.models import (
    REPLAY_NOTE_KEY,
    BattleRow,
    PlayerState,
    PurgeResult,
    RankingEntry,
    RunMetrics,
    RunStatus,
    UpsertResult,
    VariantFix,
)
from tracker.storage.base import (
    CARD_DAILY_STATS_COLUMNS,
    CARD_DAILY_STATS_KEY,
    CARD_DAILY_TOTALS_COLUMNS,
    CARD_DAILY_TOTALS_KEY,
    SEASON_SUMMARY_COLUMNS,
    card_daily_check,
    quality_daily_data,
    season_summary_row,
)

_MASK = "<masqué>"

# Colonnes écrites / relues, dérivées des dataclasses (mêmes noms que le schéma, §5.1).
_RUN_COLUMNS = tuple(f.name for f in dataclasses.fields(RunMetrics) if f.name != "run_id")
_BATTLE_COLUMNS = tuple(f.name for f in dataclasses.fields(BattleRow))
_PLAYER_COLUMNS = tuple(f.name for f in dataclasses.fields(PlayerState))

# Champs comparés pour détecter un conflit de fusion (M10 : couronnes ou decks).
_CONFLICT_FIELDS = ("crowns_a", "crowns_b", "deck_a", "deck_b")

# D99 : corrections de variantes par instruction (taille des tableaux passés à `unnest`).
_REPAIR_CHUNK = 5000

# Colonnes `quality_daily` en jsonb (liste blanche des colonnes : `base.QUALITY_DAILY_COLUMNS`).
_QUALITY_JSONB = frozenset({"reasons"})


class StorageConnectionError(RuntimeError):
    """Connexion impossible. Le message ne contient ni le mot de passe ni la chaîne de connexion."""


# --------------------------------------------------------------------------- secrets


def _password_of(dsn: str) -> str | None:
    """Mot de passe contenu dans `dsn` (URL ou `clé=valeur`), `None` s'il est introuvable."""
    try:
        parts = urlsplit(dsn)
        if parts.scheme and parts.password:
            return unquote(parts.password)
    except ValueError:
        pass
    try:
        from psycopg.conninfo import conninfo_to_dict

        value = conninfo_to_dict(dsn).get("password")
        return str(value) if value else None
    except Exception:  # noqa: BLE001 - chaîne illisible : pas de mot de passe exploitable
        return None


def _scrub(message: str, dsn: str) -> str:
    """Retire de `message` la chaîne de connexion et le mot de passe (brut et encodé)."""
    secrets = {dsn}
    password = _password_of(dsn)
    if password:
        secrets.add(password)
        try:
            raw = urlsplit(dsn).password
            if raw:
                secrets.add(raw)
        except ValueError:
            pass
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            message = message.replace(secret, _MASK)
    return message


# --------------------------------------------------------------------------- conversions


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    return value.astimezone(timezone.utc)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0), tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def _json_value(value: Any) -> Any:
    """Valeur relue de `quality_daily` au format JSON (même forme que FileStorage)."""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _battle_from_row(row: dict[str, Any]) -> BattleRow:
    data = dict(row)
    data["deck_a"] = tuple(data["deck_a"])
    data["deck_b"] = tuple(data["deck_b"])
    data["battle_time"] = _utc(data["battle_time"])
    return BattleRow(**data)


def _run_from_row(row: dict[str, Any]) -> RunMetrics:
    data = dict(row)
    data["status"] = RunStatus(data["status"])
    for name in ("scheduled_at", "started_at", "finished_at", "job_started_at", "job_finished_at"):
        data[name] = _utc(data[name])
    return RunMetrics(**data)


class PostgresStorage:
    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or config.get_db_url()  # jamais journalisé
        self._conn: Any = None

    def __repr__(self) -> str:
        return f"PostgresStorage({_MASK})"

    # ----------------------------------------------------------------- connexion

    def _connection(self) -> Any:
        if self._conn is not None and not self._conn.closed:
            return self._conn
        import psycopg
        from psycopg.rows import dict_row

        failure: str | None = None
        try:
            conn = psycopg.connect(self._dsn, autocommit=True, row_factory=dict_row)
        except Exception as exc:  # noqa: BLE001 - toute erreur de connexion est réécrite
            failure = f"{type(exc).__name__}: {exc}"
        if failure is not None:
            # Levée hors du bloc `except` : l'exception d'origine (qui peut citer la
            # chaîne de connexion) n'est pas attachée comme contexte.
            raise StorageConnectionError(f"connexion Postgres impossible ({_scrub(failure, self._dsn)})")
        conn.execute("SET TIME ZONE 'UTC'")
        self._conn = conn
        return conn

    # ----------------------------------------------------------------- M21

    def begin_run(self, metrics: RunMetrics) -> int:
        """Ligne `running` ; toute ligne restée `running` passe en `abandoned`.

        Renseigne aussi `metrics.run_id` avec l'identifiant attribué.
        """
        from psycopg.types.json import Jsonb

        values = self._run_values(metrics, status=RunStatus.RUNNING, jsonb=Jsonb)
        conn = self._connection()
        with conn.transaction():
            conn.execute(
                "UPDATE collection_runs SET status = %s WHERE status = %s",
                (RunStatus.ABANDONED.value, RunStatus.RUNNING.value),
            )
            cols = ", ".join(_RUN_COLUMNS)
            marks = ", ".join(["%s"] * len(_RUN_COLUMNS))
            row = conn.execute(
                f"INSERT INTO collection_runs ({cols}) VALUES ({marks}) RETURNING run_id", values
            ).fetchone()
        metrics.run_id = int(row["run_id"])
        metrics.status = RunStatus.RUNNING
        return metrics.run_id

    def finish_run(self, metrics: RunMetrics) -> None:
        from psycopg.types.json import Jsonb

        values = self._run_values(metrics, status=metrics.status, jsonb=Jsonb)
        assignments = ", ".join(f"{c} = %s" for c in _RUN_COLUMNS)
        conn = self._connection()
        with conn.transaction():
            cur = conn.execute(
                f"UPDATE collection_runs SET {assignments} WHERE run_id = %s", (*values, metrics.run_id)
            )
            if cur.rowcount != 1:
                raise KeyError(f"passage inconnu : run_id={metrics.run_id!r}")

    @staticmethod
    def _run_values(metrics: RunMetrics, *, status: RunStatus, jsonb: Any) -> tuple[Any, ...]:
        values: list[Any] = []
        for name in _RUN_COLUMNS:
            value = getattr(metrics, name)
            if name == "status":
                value = RunStatus(status).value
            elif name == "notes":
                value = jsonb(value or {})
            elif isinstance(value, datetime):
                value = _utc(value)
            values.append(value)
        return tuple(values)

    def list_runs(
        self, since: datetime, until: datetime, *, include_replays: bool = False
    ) -> list[RunMetrics]:
        cols = ", ".join(("run_id", *_RUN_COLUMNS))
        # D35 (1) : lignes de rejeu (`notes.replay_of`) exclues par défaut
        replays = "" if include_replays else " AND NOT COALESCE(notes ? %s, false)"
        params: tuple[Any, ...] = (_utc(since), _utc(until))
        if not include_replays:
            params += (REPLAY_NOTE_KEY,)
        rows = self._connection().execute(
            f"SELECT {cols} FROM collection_runs WHERE started_at >= %s AND started_at < %s"
            f"{replays} ORDER BY started_at, run_id",
            params,
        ).fetchall()
        return [_run_from_row(r) for r in rows]

    def finish_job(self, gh_run_id: int, gh_run_attempt: int, job_finished_at: datetime) -> bool:
        value = _utc(job_finished_at)  # datetime naïf refusé avant toute écriture
        conn = self._connection()
        with conn.transaction():
            cur = conn.execute(
                "UPDATE collection_runs SET job_finished_at = %s "
                "WHERE gh_run_id = %s AND gh_run_attempt = %s",
                (value, gh_run_id, gh_run_attempt),
            )
            return cur.rowcount > 0

    def merge_run_notes(self, gh_run_id: int, gh_run_attempt: int, notes: dict[str, Any]) -> bool:
        from psycopg.types.json import Jsonb

        conn = self._connection()
        with conn.transaction():
            cur = conn.execute(
                "UPDATE collection_runs SET notes = COALESCE(notes, '{}'::jsonb) || %s "
                "WHERE gh_run_id = %s AND gh_run_attempt = %s",
                (Jsonb(notes), gh_run_id, gh_run_attempt),
            )
            return cur.rowcount > 0

    # ----------------------------------------------------------------- M27

    def purge_before(self, cutoff: datetime) -> PurgeResult:
        """ARCHITECTURE §5.2 : une transaction ; index `battle_time` pour `battles`."""
        params = {"c": _utc(cutoff)}
        conn = self._connection()
        with conn.transaction():
            kept = conn.execute(
                "SELECT count(*) AS n FROM battles b JOIN collection_runs r ON r.run_id = b.first_run_id "
                "WHERE b.battle_time < %(c)s AND r.archive_ref IS NULL",
                params,
            ).fetchone()
            battles = conn.execute(
                "DELETE FROM battles b USING collection_runs r WHERE b.battle_time < %(c)s "
                "AND r.run_id = b.first_run_id AND r.archive_ref IS NOT NULL",
                params,
            )
            rankings = conn.execute(
                "DELETE FROM player_rankings pr USING collection_runs r "
                "WHERE pr.run_id = r.run_id AND r.started_at < %(c)s",
                params,
            )
        return PurgeResult(
            battles_deleted=battles.rowcount, rankings_deleted=rankings.rowcount, kept_no_archive=int(kept["n"])
        )

    # ----------------------------------------------------------------- M1, M15, M24

    def save_rankings(self, run_id: int, entries: Iterable[RankingEntry]) -> None:
        """Clé `(run_id, rank)` : réenregistrer un rang le remplace (idempotent)."""
        params = [(run_id, e.rank, e.tag, e.rating) for e in entries]
        if not params:
            return
        conn = self._connection()
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO player_rankings (run_id, rank, tag, rating) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (run_id, rank) DO UPDATE SET tag = excluded.tag, rating = excluded.rating",
                params,
            )

    def previous_ranking_tags(self, run_id: int) -> set[str]:
        rows = self._connection().execute(
            "SELECT tag FROM player_rankings WHERE run_id = "
            "(SELECT max(run_id) FROM player_rankings WHERE run_id < %s)",
            (run_id,),
        ).fetchall()
        return {r["tag"] for r in rows}

    # ----------------------------------------------------------------- M20

    def get_players(self, tags: Iterable[str]) -> dict[str, PlayerState]:
        wanted = list(dict.fromkeys(tags))
        if not wanted:
            return {}
        cols = ", ".join(_PLAYER_COLUMNS)
        rows = self._connection().execute(
            f"SELECT {cols} FROM players WHERE tag = ANY(%s)", (wanted,)
        ).fetchall()
        out = {}
        for r in rows:
            r["last_battle_time_seen"] = _utc(r["last_battle_time_seen"])
            out[r["tag"]] = PlayerState(**r)
        return out

    def save_players(self, states: Iterable[PlayerState]) -> None:
        """Remplace la ligne de chaque joueur par l'état fourni (clé `tag`)."""
        params = [
            (s.tag, _utc(s.last_battle_time_seen), s.last_fetch_run_id, s.first_seen_run_id) for s in states
        ]
        if not params:
            return
        cols = ", ".join(_PLAYER_COLUMNS)
        updates = ", ".join(f"{c} = excluded.{c}" for c in _PLAYER_COLUMNS if c != "tag")
        conn = self._connection()
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany(
                f"INSERT INTO players ({cols}) VALUES (%s, %s, %s, %s) "
                f"ON CONFLICT (tag) DO UPDATE SET {updates}",
                params,
            )

    # ----------------------------------------------------------------- M10, M12

    def upsert_battles(self, rows: Iterable[BattleRow]) -> UpsertResult:
        batch = list(rows)
        result = UpsertResult()
        if not batch:
            return result
        params = []
        for row in batch:
            values = dataclasses.asdict(row)
            values["battle_time"] = _utc(row.battle_time)
            values["deck_a"] = list(row.deck_a)
            values["deck_b"] = list(row.deck_b)
            params.append(tuple(values[c] for c in _BATTLE_COLUMNS))
        cols = ", ".join(_BATTLE_COLUMNS)
        marks = ", ".join(["%s"] * len(_BATTLE_COLUMNS))
        conn = self._connection()
        with conn.transaction(), conn.cursor() as cur:
            ids = list({row.battle_id for row in batch})
            known: dict[int, tuple[Any, ...]] = {
                r["battle_id"]: (r["crowns_a"], r["crowns_b"], tuple(r["deck_a"]), tuple(r["deck_b"]))
                for r in cur.execute(
                    "SELECT battle_id, crowns_a, crowns_b, deck_a, deck_b FROM battles "
                    "WHERE battle_id = ANY(%s) FOR UPDATE",
                    (ids,),
                ).fetchall()
            }
            cur.executemany(
                f"INSERT INTO battles ({cols}) VALUES ({marks}) "
                "ON CONFLICT (battle_id) DO UPDATE SET "
                "seen_by_a = battles.seen_by_a OR excluded.seen_by_a, "
                "seen_by_b = battles.seen_by_b OR excluded.seen_by_b, "
                "rank_a = COALESCE(battles.rank_a, excluded.rank_a), "
                "rank_b = COALESCE(battles.rank_b, excluded.rank_b) "
                "RETURNING (xmax = 0) AS inserted",
                params,
                returning=True,
            )
            flags: list[bool] = []
            while True:
                flags.append(bool(cur.fetchone()["inserted"]))
                if not cur.nextset():
                    break
        for row, inserted in zip(batch, flags, strict=True):
            signature = tuple(getattr(row, f) for f in _CONFLICT_FIELDS)
            if inserted:
                result.inserted += 1
                known[row.battle_id] = signature
                continue
            result.already_present += 1
            first = known.setdefault(row.battle_id, signature)
            if first != signature:
                result.merge_conflicts += 1  # première version conservée
        return result

    def repair_battle_variants(self, fixes: Iterable[VariantFix]) -> int:
        """Compare-and-set en une instruction par lot, dans une seule transaction ; seules
        `variants_a`/`variants_b` sont écrites (D99)."""
        batch = [f for f in fixes if (f.old_a, f.old_b) != (f.new_a, f.new_b)]
        if not batch:
            return 0
        changed = 0
        conn = self._connection()
        with conn.transaction(), conn.cursor() as cur:
            for start in range(0, len(batch), _REPAIR_CHUNK):
                chunk = batch[start:start + _REPAIR_CHUNK]
                cur.execute(
                    "UPDATE battles AS b SET variants_a = f.new_a, variants_b = f.new_b "
                    "FROM unnest(%s::bigint[], %s::integer[], %s::integer[], %s::integer[], %s::integer[]) "
                    "AS f(battle_id, old_a, old_b, new_a, new_b) "
                    "WHERE b.battle_id = f.battle_id "
                    "AND b.variants_a IS NOT DISTINCT FROM f.old_a "
                    "AND b.variants_b IS NOT DISTINCT FROM f.old_b",
                    tuple([getattr(f, name) for f in chunk]
                          for name in ("battle_id", "old_a", "old_b", "new_a", "new_b")),
                )
                changed += cur.rowcount
        return changed

    def get_battles(self, ids: Iterable[int]) -> dict[int, BattleRow]:
        wanted = list(dict.fromkeys(ids))
        if not wanted:
            return {}
        cols = ", ".join(_BATTLE_COLUMNS)
        rows = self._connection().execute(
            f"SELECT {cols} FROM battles WHERE battle_id = ANY(%s)", (wanted,)
        ).fetchall()
        return {r["battle_id"]: _battle_from_row(r) for r in rows}

    def count_quasi_duplicates(self, since: datetime, until: datetime | None = None) -> int:
        """Paires non ordonnées (`x.battle_id < y.battle_id`), comptées si la ligne la plus
        récente est dans [since, until). Les deux lignes d'une paire comptée ont
        `battle_time ≥ since − fenêtre` : borne qui sert l'index `battle_time`."""
        window = timedelta(seconds=config.QUASI_DUP_WINDOW_S)
        since = _utc(since)
        until = _utc(until)
        upper = "" if until is None else "AND greatest(x.battle_time, y.battle_time) < %(until)s "
        row = self._connection().execute(
            "SELECT count(*) AS n FROM battles x JOIN battles y "
            "ON x.tag_a = y.tag_a AND x.tag_b = y.tag_b AND x.battle_type = y.battle_type "
            "AND x.deck_a = y.deck_a AND x.deck_b = y.deck_b AND x.battle_id < y.battle_id "
            "WHERE x.battle_time >= %(low)s AND y.battle_time >= %(low)s "
            "AND abs(extract(epoch FROM x.battle_time - y.battle_time)) <= %(window_s)s "
            "AND (x.battle_time >= %(since)s OR y.battle_time >= %(since)s) " + upper,
            {"low": since - window, "since": since, "until": until, "window_s": config.QUASI_DUP_WINDOW_S},
        ).fetchone()
        return int(row["n"])

    def battles_per_day(self, day: date) -> int:
        start, end = _day_bounds(day)
        row = self._connection().execute(
            "SELECT count(*) AS n FROM battles WHERE battle_time >= %s AND battle_time < %s", (start, end)
        ).fetchone()
        return int(row["n"])

    def battles_between(self, start: datetime, end: datetime) -> list[BattleRow]:
        start, end = _utc(start), _utc(end)
        cols = ", ".join(_BATTLE_COLUMNS)
        rows = self._connection().execute(
            f"SELECT {cols} FROM battles WHERE battle_time >= %s AND battle_time < %s "
            "ORDER BY battle_time, battle_id",
            (start, end),
        ).fetchall()
        return [_battle_from_row(r) for r in rows]

    # ----------------------------------------------------------------- M33, M41

    def upsert_card_daily(
        self, days: Iterable[date], stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]]
    ) -> None:
        """DELETE des jours puis INSERT, dans une transaction (une carte disparue perd sa ligne)."""
        wanted, stats_rows, totals_rows = card_daily_check(days, stats, totals)
        for row in (*stats_rows, *totals_rows):
            _utc(row["computed_at"])  # datetime naïf refusé avant toute écriture
        conn = self._connection()
        with conn.transaction():
            for table, columns, rows in (("card_daily_stats", CARD_DAILY_STATS_COLUMNS, stats_rows),
                                         ("card_daily_totals", CARD_DAILY_TOTALS_COLUMNS, totals_rows)):
                conn.execute(f"DELETE FROM {table} WHERE day = ANY(%s)", (sorted(wanted),))
                if rows:
                    marks = ", ".join(["%s"] * len(columns))
                    with conn.cursor() as cur:
                        cur.executemany(
                            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",
                            [tuple(r[c] for c in columns) for r in rows],
                        )

    def get_card_daily(self, since: date, until: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        out = []
        for table, columns, key in (("card_daily_stats", CARD_DAILY_STATS_COLUMNS, CARD_DAILY_STATS_KEY),
                                    ("card_daily_totals", CARD_DAILY_TOTALS_COLUMNS, CARD_DAILY_TOTALS_KEY)):
            order = ", ".join(f'{k} COLLATE "C"' if k == "season_id" else k for k in key)
            rows = self._connection().execute(
                f"SELECT {', '.join(columns)} FROM {table} WHERE day >= %s AND day < %s ORDER BY {order}",
                (since, until),
            ).fetchall()
            out.append([{k: _json_value(v) for k, v in r.items()} for r in rows])
        return out[0], out[1]

    def card_totals_last_day(self, season_id: str) -> date | None:
        row = self._connection().execute(
            "SELECT max(day) AS d FROM card_daily_totals WHERE season_id = %s", (season_id,)
        ).fetchone()
        return row["d"]

    def card_daily_methods(self, season_id: str, since: date | None = None) -> set[str]:
        """Une requête `select distinct method` sur les deux tables (ARCHITECTURE §5.4, §11.10)."""
        lo = since or date.min
        rows = self._connection().execute(
            "SELECT method FROM card_daily_stats WHERE season_id = %s AND day >= %s "
            "UNION SELECT method FROM card_daily_totals WHERE season_id = %s AND day >= %s",
            (season_id, lo, season_id, lo),
        ).fetchall()
        return {r["method"] for r in rows}

    def get_card_totals(self, season_id: str) -> list[dict[str, Any]]:
        """Une requête sur la clé primaire (`season_id`, `day`, `segment`) ; `card_daily_stats` n'est pas lue."""
        rows = self._connection().execute(
            f"SELECT {', '.join(CARD_DAILY_TOTALS_COLUMNS)} FROM card_daily_totals "
            "WHERE season_id = %s ORDER BY day, segment",
            (season_id,),
        ).fetchall()
        return [{k: _json_value(v) for k, v in r.items()} for r in rows]

    # ----------------------------------------------------------------- M25, M26

    def db_size_bytes(self) -> int | None:
        row = self._connection().execute("SELECT pg_database_size(current_database()) AS n").fetchone()
        return int(row["n"])

    def upsert_quality_daily(self, day: date, row: dict[str, object]) -> None:
        """Remplace la ligne du jour (DELETE + INSERT dans une transaction) : les colonnes
        non fournies reprennent leur valeur par défaut du schéma."""
        from psycopg.types.json import Jsonb

        data = quality_daily_data(row)
        names = sorted(data)
        values: list[Any] = [day]
        for name in names:
            value = data[name]
            if name in _QUALITY_JSONB:
                value = Jsonb(value)
            elif isinstance(value, datetime):
                value = _utc(value)
            values.append(value)
        cols = ", ".join(("day", *names))
        marks = ", ".join(["%s"] * len(values))
        conn = self._connection()
        with conn.transaction():
            conn.execute("DELETE FROM quality_daily WHERE day = %s", (day,))
            conn.execute(f"INSERT INTO quality_daily ({cols}) VALUES ({marks})", values)

    def get_quality_daily(self, day: date) -> dict[str, Any] | None:
        row = self._connection().execute("SELECT * FROM quality_daily WHERE day = %s", (day,)).fetchone()
        if row is None:
            return None
        return {k: _json_value(v) for k, v in row.items()}

    def quality_daily_between(self, since: date, until: date) -> dict[date, dict[str, Any]]:
        rows = self._connection().execute(
            "SELECT * FROM quality_daily WHERE day >= %s AND day < %s ORDER BY day", (since, until)
        ).fetchall()
        return {r["day"]: {k: _json_value(v) for k, v in r.items()} for r in rows}

    # ----------------------------------------------------------------- M59 (témoin, migration 5)

    def upsert_season_summary(self, row: dict[str, Any]) -> None:
        """`INSERT … ON CONFLICT (season_id) DO UPDATE` de toutes les colonnes : la ligne est remplacée."""
        data = season_summary_row(row)  # mêmes refus que FileStorage, avant toute écriture (D25)
        cols = ", ".join(SEASON_SUMMARY_COLUMNS)
        marks = ", ".join(["%s"] * len(SEASON_SUMMARY_COLUMNS))
        updates = ", ".join(f"{c} = excluded.{c}" for c in SEASON_SUMMARY_COLUMNS if c != "season_id")
        conn = self._connection()
        with conn.transaction():
            conn.execute(
                f"INSERT INTO season_summary ({cols}) VALUES ({marks}) "
                f"ON CONFLICT (season_id) DO UPDATE SET {updates}",
                tuple(data[c] for c in SEASON_SUMMARY_COLUMNS),
            )

    def get_season_summary(self, season_id: str) -> dict[str, Any] | None:
        row = self._connection().execute(
            f"SELECT {', '.join(SEASON_SUMMARY_COLUMNS)} FROM season_summary WHERE season_id = %s", (season_id,)
        ).fetchone()
        return None if row is None else {k: _json_value(v) for k, v in row.items()}

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
