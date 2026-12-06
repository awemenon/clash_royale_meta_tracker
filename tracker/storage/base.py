"""Interface de stockage (Protocol). Aucune logique métier ici : la dédup intra-passage,
les métriques et le statut sont calculés en pur Python (collect / quality) ; le stockage
garantit seulement la sémantique d'upsert de M10 et les lectures nécessaires."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from tracker.models import (
    BattleRow,
    PlayerState,
    PurgeResult,
    RankingEntry,
    RunMetrics,
    UpsertResult,
    VariantFix,
)

# Colonnes de `quality_daily` (migration MVP) hors `day` : liste blanche des clés acceptées
# par `upsert_quality_daily`, source unique des deux stockages (D25 (2), T16b). Vérifiée
# contre `supabase/migrations/` par `tests/test_storage_contract.py`.
QUALITY_DAILY_COLUMNS: frozenset[str] = frozenset(
    {
        "runs_expected",
        "runs_ok",
        "runs_degraded",
        "runs_degraded_m20",  # v2.7 (D65 (2)), migration 20261115000000_quality_daily_runs_degraded_m20.sql
        "runs_failed",
        "runs_abandoned",
        "slots_missed",
        "calendar_gaps",
        "coverage_min",
        "coverage_avg",
        "gap_player_rate",
        "missed_battles_est",
        "missed_battle_rate",
        "battles_by_battle_day",
        "battles_by_collect_day",
        "quasi_duplicates",
        "merge_conflicts",
        "db_size_bytes",
        "days_to_warn",
        "actions_minutes_projected",
        "is_valid",
        "reasons",
        "computed_at",
    }
)


# Agrégats de cartes (M33, M41 ; migrations `*_card_stats.sql` et 4 `*_card_counts_weighted_d108.sql`) : clé
# puis colonnes, dans l'ordre du schéma (colonnes de la migration 4 ajoutées en fin de table, `sides_capped`
# retirée). Vérifiées contre `supabase/migrations/` par `tests/test_storage_contract.py`.
CARD_DAILY_STATS_KEY: tuple[str, ...] = ("season_id", "day", "segment", "card_id")
CARD_DAILY_STATS_COLUMNS: tuple[str, ...] = CARD_DAILY_STATS_KEY + (
    "appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out",
    "evo_appearances", "hero_appearances", "variant_known",
    "partial_day", "hours", "config_hash", "computed_at",
    "games_wr_w2", "games_opp_out_w2", "method",
)
CARD_DAILY_TOTALS_KEY: tuple[str, ...] = ("season_id", "day", "segment")
CARD_DAILY_TOTALS_COLUMNS: tuple[str, ...] = CARD_DAILY_TOTALS_KEY + (
    "decks", "sides_unranked", "wins", "losses", "draws",
    "wins_opp_out", "losses_opp_out",
    "variant_known", "partial_day", "hours", "config_hash", "computed_at",
    "decks_w2", "games_w2", "games_opp_out_w2", "sides_raw", "method",
)
# D108, migration 4 : comptes pondérés et Σw², `numeric(14, 6)` ; relus en `Decimal` à 6 décimales par
# les deux stockages (ARCHITECTURE §5.4). `sides_raw` reste un entier.
CARD_DAILY_STATS_DECIMALS: tuple[str, ...] = (
    "appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out",
    "evo_appearances", "hero_appearances", "variant_known", "games_wr_w2", "games_opp_out_w2",
)
CARD_DAILY_TOTALS_DECIMALS: tuple[str, ...] = (
    "decks", "sides_unranked", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out", "variant_known",
    "decks_w2", "games_w2", "games_opp_out_w2",
)
CARD_DAILY_DECIMAL_PLACES = 6  # numeric(14, 6) (WEIGHT_DECIMALS, M33)
_Q = Decimal(1).scaleb(-CARD_DAILY_DECIMAL_PLACES)
_METHOD = re.compile(r"^[a-z0-9_]+$")


def card_decimal(value: Any) -> Decimal:
    """Compte relu : `Decimal` à 6 décimales (entier, chaîne ou `Decimal` ; un flottant passe par son
    écriture décimale la plus courte, exacte pour ≤ 15 chiffres significatifs)."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"compte invalide : {value!r}")
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    return d.quantize(_Q, rounding=ROUND_HALF_UP)


def _tol(t: int) -> Decimal:
    return Decimal(t) * Decimal("1e-6")  # WEIGHT_TOL_PER_TERM × t, comme les contraintes de la migration 4


def card_daily_row_errors(row: dict[str, Any], table: str) -> list[str]:
    """Contraintes d'une ligne de la migration 4 (invariants M33 sur valeurs stockées, tolérance écrite en
    dur `1e-6 × t`, bornes des Σw², format de `method`), appliquées par les deux stockages avant écriture
    (D25 : même refus). Les invariants sur plusieurs lignes sont vérifiés par `analyze`."""
    v = {k: card_decimal(row[k]) for k in (CARD_DAILY_STATS_DECIMALS if table == "stats"
                                           else CARD_DAILY_TOTALS_DECIMALS)}
    errors = [k for k, x in v.items() if x < 0]
    if not isinstance(row.get("method"), str) or not _METHOD.match(row["method"]):
        errors.append("method")
    if table == "stats":
        checks = {
            "m33": abs(v["wins"] + v["losses"] + v["draws"] + v["mirror_appearances"] - v["appearances"]) <= _tol(5),
            "opp_out": v["wins_opp_out"] <= v["wins"] + _tol(2) and v["losses_opp_out"] <= v["losses"] + _tol(2),
            "variants": (v["evo_appearances"] + v["hero_appearances"] <= v["variant_known"] + _tol(3)
                         and v["variant_known"] <= v["appearances"] + _tol(2)),
            "w2": (v["games_wr_w2"] <= v["wins"] + v["losses"] + v["draws"] + _tol(4)
                   and v["games_opp_out_w2"] <= v["wins_opp_out"] + v["losses_opp_out"] + _tol(3)
                   and v["games_opp_out_w2"] <= v["games_wr_w2"] + _tol(2)),
        }
    else:
        raw = row.get("sides_raw")
        if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
            return [*errors, "sides_raw"]
        checks = {
            "results": abs(v["wins"] + v["losses"] + v["draws"] - v["decks"]) <= _tol(4),
            "unranked": (v["sides_unranked"] <= v["decks"] + _tol(2)
                         and v["wins_opp_out"] + v["losses_opp_out"] <= v["sides_unranked"] + _tol(3)),
            "variants": v["variant_known"] <= v["decks"] + _tol(2),
            "w2": (v["decks"] <= raw + _tol(2) and v["decks_w2"] <= v["decks"] + _tol(2)
                   and v["games_w2"] <= v["wins"] + v["losses"] + _tol(3)
                   and v["games_opp_out_w2"] <= v["wins_opp_out"] + v["losses_opp_out"] + _tol(3)
                   and v["games_opp_out_w2"] <= v["games_w2"] + _tol(2) and v["games_w2"] <= v["decks_w2"] + _tol(2)),
        }
    return errors + [name for name, ok in checks.items() if not ok]


def card_daily_check(
    days: Iterable[date], stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]]
) -> tuple[set[date], list[dict[str, Any]], list[dict[str, Any]]]:
    """Validation commune de `upsert_card_daily` (avant toute écriture) : colonnes exactes, jour de
    chaque ligne parmi `days` et contraintes de ligne de la migration 4 (`card_daily_row_errors`).
    `ValueError` sinon (rien n'est écrit)."""
    wanted = set(days)
    checked: tuple[list[dict[str, Any]], list[dict[str, Any]]] = ([], [])
    for rows, columns, out, table in ((stats, CARD_DAILY_STATS_COLUMNS, checked[0], "stats"),
                                      (totals, CARD_DAILY_TOTALS_COLUMNS, checked[1], "totals")):
        for row in rows:
            if set(row) != set(columns):
                raise ValueError(f"colonnes inattendues : {sorted(set(row) ^ set(columns))}")
            if row["day"] not in wanted:
                raise ValueError(f"ligne du jour {row['day']} hors des jours remplacés")
            errors = card_daily_row_errors(row, table)
            if errors:
                key = tuple(row[k] for k in (CARD_DAILY_STATS_KEY if table == "stats" else CARD_DAILY_TOTALS_KEY))
                raise ValueError(f"card_daily_{table} {key} : contraintes violées {errors}")
            out.append(row)
    return wanted, checked[0], checked[1]


def quality_daily_data(row: dict[str, object]) -> dict[str, object]:
    """Ligne `quality_daily` sans la clé `day` ; `ValueError` si une clé n'est pas une
    colonne de la table (même refus pour tous les stockages, rien n'est écrit)."""
    data = {k: v for k, v in row.items() if k != "day"}
    unknown = sorted(set(data) - QUALITY_DAILY_COLUMNS)
    if unknown:
        raise ValueError(f"colonnes quality_daily inconnues : {unknown}")
    m20 = data.get("runs_degraded_m20")
    if m20 is not None:  # v2.7 : même contrainte que la migration, même refus sur les deux stockages
        degraded = data.get("runs_degraded")
        if int(m20) < 0 or (degraded is not None and int(m20) > int(degraded)):  # type: ignore[call-overload]
            raise ValueError(f"runs_degraded_m20={m20} hors de [0, runs_degraded={degraded}]")
    return data


# Témoin de bilan de saison (M59, migration 5 `*_season_summary.sql`, ARCHITECTURE §6.3) : colonnes dans
# l'ordre du schéma, vérifiées contre `supabase/migrations/` par `tests/test_storage_contract.py`.
SEASON_SUMMARY_COLUMNS: tuple[str, ...] = (
    "season_id", "schema", "content_sha256", "bytes", "source", "last_run_id",
    "last_run_started_at", "validated_at", "git_commit",
)
SEASON_SUMMARY_SOURCE = "archive_replay"  # seule valeur admise par la migration 5 (D141 (3))
SEASON_SUMMARY_TIMESTAMPS: tuple[str, ...] = ("last_run_started_at", "validated_at")
# Contraintes `check` de la migration 5, recopiées telles quelles (même refus sur les deux stockages, D25) ;
# appliquées par `re.fullmatch` (le `$` de Python accepterait un saut de ligne final).
_SEASON_SUMMARY_PATTERNS: dict[str, re.Pattern[str]] = {
    "season_id": re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])"),
    "schema": re.compile(r"season_summary/[0-9]+"),
    "content_sha256": re.compile(r"[0-9a-f]{64}"),
    "git_commit": re.compile(r"[0-9a-f]{40}"),
}
_PG_INTEGER_MAX = 2**31 - 1  # `integer` (colonne `bytes`) : au-delà, Postgres refuse la valeur
_PG_BIGINT_MAX = 2**63 - 1  # `bigint` (colonne `last_run_id`)


def _aware_utc(value: Any, name: str) -> datetime:
    """Horodatage du témoin : `datetime` aware ou chaîne ISO 8601 avec fuseau, ramené en UTC."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise ValueError(f"season_summary.{name} : horodatage illisible {value!r}") from None
    if not isinstance(value, datetime):
        raise ValueError(f"season_summary.{name} : horodatage attendu, reçu {value!r}")
    if value.tzinfo is None:
        raise ValueError(f"season_summary.{name} : datetime naïf refusé (le stockage est en UTC)")
    return value.astimezone(timezone.utc)


def season_summary_row(row: dict[str, Any]) -> dict[str, Any]:
    """Validation commune de `upsert_season_summary`, avant toute écriture : colonnes exactes
    (`SEASON_SUMMARY_COLUMNS`) et contraintes de la migration 5 (formats `season_id`, `schema`,
    `content_sha256`, `git_commit` ; `bytes > 0` ; `source = 'archive_replay'` ; `last_run_id > 0` ;
    horodatages non nuls et aware). Renvoie la ligne normalisée (horodatages en `datetime` UTC) ;
    `ValueError` sinon (rien n'est écrit). Le plafond `SEASON_SUMMARY_MAX_BYTES` est contrôlé par
    `tracker.season_summary`, pas ici (comme dans le schéma, ARCHITECTURE §6.3)."""
    if set(row) != set(SEASON_SUMMARY_COLUMNS):
        raise ValueError(f"season_summary : colonnes inattendues {sorted(set(row) ^ set(SEASON_SUMMARY_COLUMNS))}")
    errors = [name for name, pattern in _SEASON_SUMMARY_PATTERNS.items()
              if not isinstance(row[name], str) or not pattern.fullmatch(row[name])]
    for name, top in (("bytes", _PG_INTEGER_MAX), ("last_run_id", _PG_BIGINT_MAX)):
        value = row[name]
        if not isinstance(value, int) or isinstance(value, bool) or not 0 < value <= top:
            errors.append(name)
    if row["source"] != SEASON_SUMMARY_SOURCE:
        errors.append("source")
    if errors:
        raise ValueError(f"season_summary {row.get('season_id')!r} : contraintes violées {errors}")
    out = {name: row[name] for name in SEASON_SUMMARY_COLUMNS}
    for name in SEASON_SUMMARY_TIMESTAMPS:
        out[name] = _aware_utc(row[name], name)
    return out


class Storage(Protocol):
    # --- cycle de vie d'un passage (M21) ---------------------------------
    def begin_run(self, metrics: RunMetrics) -> int:
        """Écrit la ligne `running` **avant** tout appel API et renvoie `run_id`.
        Passe aussi en `abandoned` toute ligne restée `running`."""
        ...

    def finish_run(self, metrics: RunMetrics) -> None:
        """Écrit toutes les colonnes finales de `collection_runs`."""
        ...

    def list_runs(
        self, since: datetime, until: datetime, *, include_replays: bool = False
    ) -> list[RunMetrics]:
        """Passages dont `started_at` ∈ [since, until) (M22, M26).

        Les lignes de rejeu (`notes.replay_of`, T17) sont exclues sauf `include_replays=True` :
        un rejeu n'honore aucun créneau (D35 (1))."""
        ...

    def finish_job(self, gh_run_id: int, gh_run_attempt: int, job_finished_at: datetime) -> bool:
        """D20, M23 : écrit `job_finished_at` sur la ou les lignes de `collection_runs` dont le
        couple (`gh_run_id`, `gh_run_attempt`) correspond ; aucune autre colonne n'est touchée.
        Renvoie `False` si aucune ligne ne correspond. `ValueError` si le datetime est naïf."""
        ...

    def merge_run_notes(self, gh_run_id: int, gh_run_attempt: int, notes: dict[str, Any]) -> bool:
        """M27 : fusionne `notes` (clés de premier niveau, remplacées) dans les `notes` de la ou des
        lignes de `collection_runs` de ce couple (`gh_run_id`, `gh_run_attempt`) ; aucune autre
        colonne n'est touchée. Renvoie `False` si aucune ligne ne correspond."""
        ...

    # --- conservation (M27, D45 (4), D47) ----------------------------------
    def purge_before(self, cutoff: datetime) -> PurgeResult:
        """M27, en une transaction : supprime les `battles` de `battle_time < cutoff` dont le passage
        créateur (`first_run_id`) a un `archive_ref`, et les `player_rankings` des passages de
        `started_at < cutoff`. Les `battles` < coupure sans archive sont gardées et comptées
        (`kept_no_archive`, garde P1). `collection_runs`, `quality_daily` et `players` ne sont
        jamais touchées. Idempotente. `ValueError` si `cutoff` est naïf."""
        ...

    # --- classement (M1, M15, M24) ---------------------------------------
    def save_rankings(self, run_id: int, entries: Iterable[RankingEntry]) -> None: ...

    def previous_ranking_tags(self, run_id: int) -> set[str]:
        """Tags du classement du dernier passage lisible antérieur à `run_id` (M24)."""
        ...

    # --- joueurs (M20) ----------------------------------------------------
    def get_players(self, tags: Iterable[str]) -> dict[str, PlayerState]: ...

    def save_players(self, states: Iterable[PlayerState]) -> None: ...

    # --- combats (M10, M12) -----------------------------------------------
    def upsert_battles(self, rows: Iterable[BattleRow]) -> UpsertResult:
        """M10 : `ON CONFLICT (battle_id)` sans jamais écraser ; OR sur seen_by_*,
        rangs remplis s'ils étaient vides ; conflit couronnes/decks → `merge_conflicts`.
        Les lignes reçues sont déjà dédupliquées dans le passage."""
        ...

    def repair_battle_variants(self, fixes: Iterable[VariantFix]) -> int:
        """D99 (seule exception à M10, réservée à `tracker.repair_variants`) : pour chaque
        correction, remplace `variants_a`/`variants_b` du combat **seulement** si la ligne a encore
        exactement `old_a`/`old_b` (NULL compris). Aucune autre colonne n'est touchée ; combat
        absent ou déjà modifié : ignoré. En une transaction. Renvoie le nombre de lignes modifiées
        (0 à la deuxième exécution : idempotent)."""
        ...

    def get_battles(self, ids: Iterable[int]) -> dict[int, BattleRow]:
        """Lignes `battles` des `battle_id` demandés, telles que stockées (après fusion M10).
        Ids absents : simplement omis. `battle_time` en UTC, decks en tuples."""
        ...

    def count_quasi_duplicates(self, since: datetime, until: datetime | None = None) -> int:
        """M12 : paires d'ids distincts, même paire, type et decks, |Δt| ≤ QUASI_DUP_WINDOW_S,
        dont la ligne la plus récente a `battle_time` ∈ [since, until) (D26 (4)). Sans `until`,
        pas de borne haute : paires dont au moins une ligne a `battle_time ≥ since`."""
        ...

    def battles_per_day(self, day: date) -> int:
        """M26 : combats dont la date UTC de `battle_time` est `day`."""
        ...

    def battles_between(self, start: datetime, end: datetime) -> list[BattleRow]:
        """M28 : combats de `battle_time` ∈ [start, end), triés par (`battle_time`, `battle_id`),
        tels que stockés (après fusion M10). `ValueError` si un datetime est naïf."""
        ...

    # --- agrégats de cartes (M33, M41) -------------------------------------
    def upsert_card_daily(
        self, days: Iterable[date], stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]]
    ) -> None:
        """M41, en une transaction : remplace **toutes** les lignes `card_daily_stats` et
        `card_daily_totals` des jours `days` (toutes saisons) par celles fournies. Une carte qui
        n'apparaît plus perd donc sa ligne. Lignes aux colonnes de `CARD_DAILY_*_COLUMNS`
        (`day` en `date`, `computed_at` aware) ; `ValueError`, sans rien écrire, si une colonne
        manque ou est inconnue, ou si le jour d'une ligne n'est pas dans `days`."""
        ...

    def get_card_daily(self, since: date, until: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Lignes `card_daily_stats` et `card_daily_totals` de `day` ∈ [since, until), triées par
        clé. `day` et `computed_at` en ISO 8601 ; comptes pondérés et Σw² en `Decimal` à 6 décimales
        (D108, §5.4), `sides_raw` entier."""
        ...

    def card_totals_last_day(self, season_id: str) -> date | None:
        """M27 (garde de gel) : plus grand `day` des lignes `card_daily_totals` de la saison
        `season_id` (`AAAA-MM`), `None` si la saison n'a aucune ligne."""
        ...

    def card_daily_methods(self, season_id: str, since: date | None = None) -> set[str]:
        """M41 v2.13 (ARCHITECTURE §11.10) : méthodes distinctes (`method`) des lignes `card_daily_stats`
        et `card_daily_totals` de la saison `season_id` dont `day ≥ since` (toutes si `since` est
        `None`) ; ensemble vide sans ligne."""
        ...

    def get_card_totals(self, season_id: str) -> list[dict[str, Any]]:
        """M59 (4a) : toutes les lignes `card_daily_totals` de la saison `season_id` (`AAAA-MM`), triées par
        (`day`, `segment`), au format de `get_card_daily` (`day` et `computed_at` en ISO 8601, comptes en
        `Decimal`, `method` compris) ; liste vide sans ligne. Ne lit jamais `card_daily_stats`."""
        ...

    # --- quota (M25) ------------------------------------------------------
    def db_size_bytes(self) -> int | None:
        """Taille de la base ; `None` pour un stockage sans quota (fichiers)."""
        ...

    # --- agrégat quotidien (M26) -----------------------------------------
    def upsert_quality_daily(self, day: date, row: dict[str, object]) -> None:
        """Remplace la ligne `quality_daily` du jour `day` (clé `day` de `row` ignorée).
        `ValueError`, sans rien écrire, si une clé est absente de `QUALITY_DAILY_COLUMNS`."""
        ...

    def get_quality_daily(self, day: date) -> dict[str, Any] | None:
        """Ligne `quality_daily` du jour, `None` si absente. Valeurs au format JSON :
        `day` et horodatages en ISO 8601, `reasons` en liste. Contient au moins les clés
        écrites par `upsert_quality_daily` ; Postgres y ajoute les autres colonnes du
        schéma avec leur valeur par défaut (`computed_at`, `reasons`…). Les colonnes
        `real` relues de Postgres sont en simple précision."""
        ...

    def quality_daily_between(self, since: date, until: date) -> dict[date, dict[str, Any]]:
        """M49 : lignes `quality_daily` des jours `day` ∈ [since, until), indexées par `date`, au format de
        `get_quality_daily` ; un jour sans ligne est simplement absent."""
        ...

    # --- bilan de saison (M59, migration 5, ARCHITECTURE §6.3) -----------
    def upsert_season_summary(self, row: dict[str, Any]) -> None:
        """M59 (7) : écrit le témoin de la saison `row["season_id"]`, en remplaçant toute ligne existante
        (remplacement d'un bilan validé, décision `D…`). Colonnes exactes `SEASON_SUMMARY_COLUMNS`,
        horodatages aware (`datetime` ou ISO 8601). `ValueError`, sans rien écrire, si une colonne manque
        ou est inconnue, ou si une contrainte de la migration 5 est violée (`season_summary_row`)."""
        ...

    def get_season_summary(self, season_id: str) -> dict[str, Any] | None:
        """Témoin de la saison `season_id`, `None` s'il n'existe pas (garde M27/M59, une lecture par clé
        primaire). Toutes les colonnes de `SEASON_SUMMARY_COLUMNS` ; horodatages en ISO 8601 UTC."""
        ...

    def close(self) -> None: ...
