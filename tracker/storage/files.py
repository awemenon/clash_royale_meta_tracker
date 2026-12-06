"""Stockage fichiers (J0 et tests). Un répertoire, un fichier JSON par table.

Volumes visés : tests et rejeux locaux (quelques milliers de combats). Pas d'usage
en production MVP. Chaque table est chargée à la première lecture puis réécrite
(écriture atomique : fichier temporaire + `os.replace`) à la fin de chaque méthode
qui la modifie. Le répertoire n'est créé qu'à la première écriture.

Sémantique : celle de `tracker.storage.base.Storage`, vérifiée par
`tests/test_storage_contract.py` (identique pour PostgresStorage).
"""

from __future__ import annotations

import dataclasses
import json
import os
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, TypeVar

from tracker import config
from tracker.models import (
    BattleRow,
    PlayerState,
    PurgeResult,
    RankingEntry,
    RunMetrics,
    RunStatus,
    UpsertResult,
    VariantFix,
    is_replay,
)
from tracker.storage.base import (
    CARD_DAILY_STATS_DECIMALS,
    CARD_DAILY_STATS_KEY,
    CARD_DAILY_TOTALS_DECIMALS,
    CARD_DAILY_TOTALS_KEY,
    card_daily_check,
    card_decimal,
    quality_daily_data,
    season_summary_row,
)

T = TypeVar("T")

_RUNS = "collection_runs"
_PLAYERS = "players"
_RANKINGS = "player_rankings"
_BATTLES = "battles"
_QUALITY = "quality_daily"
_CARD_STATS = "card_daily_stats"
_CARD_TOTALS = "card_daily_totals"
_SEASON_SUMMARY = "season_summary"

_CARD_DECIMALS = {_CARD_STATS: CARD_DAILY_STATS_DECIMALS, _CARD_TOTALS: CARD_DAILY_TOTALS_DECIMALS}

# Champs comparés pour détecter un conflit de fusion (M10 : couronnes ou decks).
_CONFLICT_FIELDS = ("crowns_a", "crowns_b", "deck_a", "deck_b")


# --------------------------------------------------------------------------- sérialisation


def _to_json(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("datetime naïf refusé : le stockage est en UTC")
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        # nombre JSON de même écriture décimale (≤ 14 chiffres, numeric(14, 6)) : relu exactement en
        # `Decimal` (`parse_float=Decimal`, D108, ARCHITECTURE §5.4)
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, tuple):
        return [_to_json(v) for v in value]
    if isinstance(value, list):
        return [_to_json(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_json(v) for k, v in value.items()}
    return value  # StrEnum est un str : sérialisé tel quel


def _card_row(row: dict[str, Any], decimals: tuple[str, ...]) -> dict[str, Any]:
    """Ligne `card_daily_*` en mémoire : comptes en `Decimal` à 6 décimales (comme `numeric(14, 6)`),
    dates en ISO 8601. Le fichier JSON les écrit en nombres (`_to_json`)."""
    out = {k: _to_json(v) for k, v in row.items() if k not in decimals}
    out.update({k: card_decimal(row[k]) for k in decimals})
    return out


def _dump(obj: Any) -> dict[str, Any]:
    return {f.name: _to_json(getattr(obj, f.name)) for f in dataclasses.fields(obj)}


def _load(cls: type[T], data: dict[str, Any]) -> T:
    """Reconstruit une dataclass de `tracker.models` à partir de son dict JSON."""
    kwargs: dict[str, Any] = {}
    for f in dataclasses.fields(cls):  # type: ignore[arg-type]
        if f.name not in data:
            continue
        value = data[f.name]
        kind = str(f.type)
        if value is not None:
            if "datetime" in kind:
                value = datetime.fromisoformat(value)
            elif kind.startswith("tuple"):
                value = tuple(value)
            elif kind == "RunStatus":
                value = RunStatus(value)
        kwargs[f.name] = value
    return cls(**kwargs)


class FileStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._tables: dict[str, Any] = {}

    def __repr__(self) -> str:
        return f"FileStorage({str(self.root)!r})"

    # ----------------------------------------------------------------- tables

    def _path(self, table: str) -> Path:
        return self.root / f"{table}.json"

    def _table(self, table: str) -> Any:
        """Table en mémoire : liste (runs, classements) ou dict indexé par clé."""
        if table not in self._tables:
            path = self._path(table)
            empty: Any = [] if table in (_RUNS, _RANKINGS, _CARD_STATS, _CARD_TOTALS) else {}
            if not path.exists():
                self._tables[table] = empty
            elif table in _CARD_DECIMALS:  # comptes pondérés relus en Decimal à 6 décimales (§5.4)
                rows = json.loads(path.read_text("utf-8"), parse_float=Decimal)
                for row in rows:
                    for col in _CARD_DECIMALS[table]:
                        row[col] = card_decimal(row[col])
                self._tables[table] = rows
            else:
                self._tables[table] = json.loads(path.read_text("utf-8"))
        return self._tables[table]

    def _flush(self, table: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(table)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(self._tables[table], ensure_ascii=False, sort_keys=True, indent=0, default=_to_json), "utf-8"
        )
        os.replace(tmp, path)

    # ----------------------------------------------------------------- M21

    def begin_run(self, metrics: RunMetrics) -> int:
        """Ligne `running` ; toute ligne restée `running` passe en `abandoned`.

        Renseigne aussi `metrics.run_id` avec l'identifiant attribué.
        """
        runs: list[dict[str, Any]] = self._table(_RUNS)
        for row in runs:
            if row["status"] == RunStatus.RUNNING:
                row["status"] = RunStatus.ABANDONED.value
        run_id = max((row["run_id"] for row in runs), default=0) + 1
        metrics.run_id = run_id
        metrics.status = RunStatus.RUNNING
        runs.append(_dump(metrics))
        self._flush(_RUNS)
        return run_id

    def finish_run(self, metrics: RunMetrics) -> None:
        runs: list[dict[str, Any]] = self._table(_RUNS)
        for i, row in enumerate(runs):
            if row["run_id"] == metrics.run_id:
                runs[i] = _dump(metrics)
                self._flush(_RUNS)
                return
        raise KeyError(f"passage inconnu : run_id={metrics.run_id!r}")

    def list_runs(
        self, since: datetime, until: datetime, *, include_replays: bool = False
    ) -> list[RunMetrics]:
        runs = [_load(RunMetrics, row) for row in self._table(_RUNS)]
        selected = [
            r for r in runs
            if r.started_at is not None and since <= r.started_at < until
            and (include_replays or not is_replay(r))
        ]
        return sorted(selected, key=lambda r: (r.started_at, r.run_id))

    def finish_job(self, gh_run_id: int, gh_run_attempt: int, job_finished_at: datetime) -> bool:
        value = _to_json(job_finished_at)  # datetime naïf refusé avant toute écriture
        runs: list[dict[str, Any]] = self._table(_RUNS)
        matched = False
        for row in runs:
            if row.get("gh_run_id") == gh_run_id and row.get("gh_run_attempt") == gh_run_attempt:
                row["job_finished_at"] = value
                matched = True
        if matched:
            self._flush(_RUNS)
        return matched

    def merge_run_notes(self, gh_run_id: int, gh_run_attempt: int, notes: dict[str, Any]) -> bool:
        value = _to_json(notes)
        runs: list[dict[str, Any]] = self._table(_RUNS)
        matched = False
        for row in runs:
            if row.get("gh_run_id") == gh_run_id and row.get("gh_run_attempt") == gh_run_attempt:
                row["notes"] = {**(row.get("notes") or {}), **value}
                matched = True
        if matched:
            self._flush(_RUNS)
        return matched

    # ----------------------------------------------------------------- M27

    def purge_before(self, cutoff: datetime) -> PurgeResult:
        if cutoff.tzinfo is None:
            raise ValueError("datetime naïf refusé : le stockage est en UTC")
        runs: list[dict[str, Any]] = self._table(_RUNS)
        archived = {row["run_id"] for row in runs if row.get("archive_ref") is not None}
        old_runs = {
            row["run_id"] for row in runs
            if row.get("started_at") is not None and datetime.fromisoformat(row["started_at"]) < cutoff
        }
        result = PurgeResult()
        battles: dict[str, dict[str, Any]] = self._table(_BATTLES)
        for key in [k for k, b in battles.items() if datetime.fromisoformat(b["battle_time"]) < cutoff]:
            if battles[key]["first_run_id"] in archived:
                del battles[key]
                result.battles_deleted += 1
            else:
                result.kept_no_archive += 1
        rankings: list[dict[str, Any]] = self._table(_RANKINGS)
        kept = [r for r in rankings if r["run_id"] not in old_runs]
        result.rankings_deleted = len(rankings) - len(kept)
        rankings[:] = kept
        if result.battles_deleted:
            self._flush(_BATTLES)
        if result.rankings_deleted:
            self._flush(_RANKINGS)
        return result

    # ----------------------------------------------------------------- M1, M15, M24

    def save_rankings(self, run_id: int, entries: Iterable[RankingEntry]) -> None:
        """Clé `(run_id, rank)` : réenregistrer un rang le remplace (idempotent)."""
        rows: list[dict[str, Any]] = self._table(_RANKINGS)
        index = {(r["run_id"], r["rank"]): i for i, r in enumerate(rows)}
        for entry in entries:
            row = {"run_id": run_id, **_dump(entry)}
            key = (run_id, entry.rank)
            if key in index:
                rows[index[key]] = row
            else:
                index[key] = len(rows)
                rows.append(row)
        self._flush(_RANKINGS)

    def previous_ranking_tags(self, run_id: int) -> set[str]:
        rows: list[dict[str, Any]] = self._table(_RANKINGS)
        earlier = [r["run_id"] for r in rows if r["run_id"] < run_id]
        if not earlier:
            return set()
        previous = max(earlier)
        return {r["tag"] for r in rows if r["run_id"] == previous}

    def ranking(self, run_id: int) -> list[RankingEntry]:
        """Lecture de test / rejeu (hors interface) : classement d'un passage, par rang."""
        rows = [r for r in self._table(_RANKINGS) if r["run_id"] == run_id]
        return [
            RankingEntry(rank=r["rank"], tag=r["tag"], rating=r["rating"])
            for r in sorted(rows, key=lambda r: r["rank"])
        ]

    # ----------------------------------------------------------------- M20

    def get_players(self, tags: Iterable[str]) -> dict[str, PlayerState]:
        players: dict[str, dict[str, Any]] = self._table(_PLAYERS)
        return {tag: _load(PlayerState, players[tag]) for tag in tags if tag in players}

    def save_players(self, states: Iterable[PlayerState]) -> None:
        """Remplace la ligne de chaque joueur par l'état fourni (clé `tag`)."""
        players: dict[str, dict[str, Any]] = self._table(_PLAYERS)
        for state in states:
            players[state.tag] = _dump(state)
        self._flush(_PLAYERS)

    # ----------------------------------------------------------------- M10, M12

    def upsert_battles(self, rows: Iterable[BattleRow]) -> UpsertResult:
        battles: dict[str, dict[str, Any]] = self._table(_BATTLES)
        result = UpsertResult()
        for row in rows:
            key = str(row.battle_id)
            incoming = _dump(row)
            existing = battles.get(key)
            if existing is None:
                battles[key] = incoming
                result.inserted += 1
                continue
            result.already_present += 1
            if any(existing[f] != incoming[f] for f in _CONFLICT_FIELDS):
                result.merge_conflicts += 1  # première version conservée
            existing["seen_by_a"] = bool(existing["seen_by_a"] or incoming["seen_by_a"])
            existing["seen_by_b"] = bool(existing["seen_by_b"] or incoming["seen_by_b"])
            for rank in ("rank_a", "rank_b"):
                if existing[rank] is None:
                    existing[rank] = incoming[rank]
        self._flush(_BATTLES)
        return result

    def repair_battle_variants(self, fixes: Iterable[VariantFix]) -> int:
        battles: dict[str, dict[str, Any]] = self._table(_BATTLES)
        changed = 0
        for fix in fixes:
            row = battles.get(str(fix.battle_id))
            if row is None or (row["variants_a"], row["variants_b"]) != (fix.old_a, fix.old_b):
                continue
            if (fix.old_a, fix.old_b) == (fix.new_a, fix.new_b):
                continue
            row["variants_a"], row["variants_b"] = fix.new_a, fix.new_b
            changed += 1
        if changed:
            self._flush(_BATTLES)
        return changed

    def get_battles(self, ids: Iterable[int]) -> dict[int, BattleRow]:
        battles: dict[str, dict[str, Any]] = self._table(_BATTLES)
        found = (battles.get(str(battle_id)) for battle_id in ids)
        return {data["battle_id"]: _load(BattleRow, data) for data in found if data is not None}

    def get_battle(self, battle_id: int) -> BattleRow | None:
        """Raccourci (hors interface) pour un seul combat."""
        return self.get_battles([battle_id]).get(battle_id)

    def all_battles(self) -> list[BattleRow]:
        """Lecture de test / rejeu (hors interface), triée par (battle_time, battle_id)."""
        rows = [_load(BattleRow, d) for d in self._table(_BATTLES).values()]
        return sorted(rows, key=lambda b: (b.battle_time, b.battle_id))

    def count_quasi_duplicates(self, since: datetime, until: datetime | None = None) -> int:
        """Paire comptée si sa ligne la plus récente (`t_j`) est dans [since, until)."""
        window = timedelta(seconds=config.QUASI_DUP_WINDOW_S)
        groups: dict[tuple[Any, ...], list[tuple[datetime, int]]] = defaultdict(list)
        for row in self.all_battles():
            key = (row.tag_a, row.tag_b, row.battle_type, row.deck_a, row.deck_b)
            groups[key].append((row.battle_time, row.battle_id))
        count = 0
        for items in groups.values():
            items.sort()
            for i, (t_i, id_i) in enumerate(items):
                for t_j, id_j in items[i + 1 :]:
                    if t_j - t_i > window:
                        break
                    if id_i != id_j and t_j >= since and (until is None or t_j < until):
                        count += 1
        return count

    def battles_per_day(self, day: date) -> int:
        return sum(
            1
            for row in self._table(_BATTLES).values()
            if datetime.fromisoformat(row["battle_time"]).astimezone(timezone.utc).date() == day
        )

    def battles_between(self, start: datetime, end: datetime) -> list[BattleRow]:
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("datetime naïf refusé : le stockage est en UTC")
        return [b for b in self.all_battles() if start <= b.battle_time < end]

    # ----------------------------------------------------------------- M33, M41

    def upsert_card_daily(
        self, days: Iterable[date], stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]]
    ) -> None:
        wanted, stats_rows, totals_rows = card_daily_check(days, stats, totals)
        encoded = [[_card_row(r, CARD_DAILY_STATS_DECIMALS) for r in stats_rows],
                   [_card_row(r, CARD_DAILY_TOTALS_DECIMALS) for r in totals_rows]]
        keep = {d.isoformat() for d in wanted}
        replaced = []
        for table, key, new in ((_CARD_STATS, CARD_DAILY_STATS_KEY, encoded[0]),
                                (_CARD_TOTALS, CARD_DAILY_TOTALS_KEY, encoded[1])):
            merged = [r for r in self._table(table) if r["day"] not in keep] + new
            if len({tuple(r[k] for k in key) for r in merged}) != len(merged):
                raise ValueError(f"{table} : clé en double")  # rien n'est écrit (comme la clé primaire)
            replaced.append((table, sorted(merged, key=lambda r: tuple(r[k] for k in key))))
        for table, rows in replaced:
            self._table(table)[:] = rows
        self._flush(_CARD_STATS)
        self._flush(_CARD_TOTALS)

    def get_card_daily(self, since: date, until: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        lo, hi = since.isoformat(), until.isoformat()
        out = []
        for table in (_CARD_STATS, _CARD_TOTALS):
            out.append([dict(r) for r in self._table(table) if lo <= r["day"] < hi])
        return out[0], out[1]

    def card_totals_last_day(self, season_id: str) -> date | None:
        days = [r["day"] for r in self._table(_CARD_TOTALS) if r["season_id"] == season_id]
        return date.fromisoformat(max(days)) if days else None

    def card_daily_methods(self, season_id: str, since: date | None = None) -> set[str]:
        lo = since.isoformat() if since is not None else ""
        return {r["method"] for table in (_CARD_STATS, _CARD_TOTALS) for r in self._table(table)
                if r["season_id"] == season_id and r["day"] >= lo}

    def get_card_totals(self, season_id: str) -> list[dict[str, Any]]:
        rows = [dict(r) for r in self._table(_CARD_TOTALS) if r["season_id"] == season_id]
        return sorted(rows, key=lambda r: (r["day"], r["segment"]))

    # ----------------------------------------------------------------- M25, M26

    def db_size_bytes(self) -> int | None:
        return None  # pas de quota pour un stockage fichiers

    def upsert_quality_daily(self, day: date, row: dict[str, object]) -> None:
        data = quality_daily_data(row)  # refus des clés inconnues avant toute écriture (D25)
        table: dict[str, dict[str, Any]] = self._table(_QUALITY)
        table[day.isoformat()] = {"day": day.isoformat(), **_to_json(data)}
        self._flush(_QUALITY)

    def get_quality_daily(self, day: date) -> dict[str, Any] | None:
        """Ligne `quality_daily` d'un jour, valeurs JSON (seules les clés écrites)."""
        return self._table(_QUALITY).get(day.isoformat())

    def quality_daily_between(self, since: date, until: date) -> dict[date, dict[str, Any]]:
        lo, hi = since.isoformat(), until.isoformat()
        table: dict[str, dict[str, Any]] = self._table(_QUALITY)
        return {date.fromisoformat(day): dict(row) for day, row in sorted(table.items()) if lo <= day < hi}

    # ----------------------------------------------------------------- M59 (témoin, migration 5)

    def upsert_season_summary(self, row: dict[str, Any]) -> None:
        data = season_summary_row(row)  # contraintes de la migration 5 avant toute écriture (D25)
        table: dict[str, dict[str, Any]] = self._table(_SEASON_SUMMARY)
        table[data["season_id"]] = _to_json(data)
        self._flush(_SEASON_SUMMARY)

    def get_season_summary(self, season_id: str) -> dict[str, Any] | None:
        row = self._table(_SEASON_SUMMARY).get(season_id)
        return None if row is None else dict(row)

    def close(self) -> None:
        self._tables.clear()
