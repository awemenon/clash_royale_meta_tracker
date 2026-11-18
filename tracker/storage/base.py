"""Interface de stockage (Protocol). Aucune logique métier ici : la dédup intra-passage,
les métriques et le statut sont calculés en pur Python (collect / quality) ; le stockage
garantit seulement la sémantique d'upsert de M10 et les lectures nécessaires."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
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


# Agrégats de cartes (M33, M41, migration `*_card_stats.sql`) : clé puis colonnes, dans l'ordre du
# schéma. Vérifiées contre `supabase/migrations/` par `tests/test_storage_contract.py`.
CARD_DAILY_STATS_KEY: tuple[str, ...] = ("season_id", "day", "segment", "card_id")
CARD_DAILY_STATS_COLUMNS: tuple[str, ...] = CARD_DAILY_STATS_KEY + (
    "appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out",
    "evo_appearances", "hero_appearances", "variant_known",
    "partial_day", "hours", "config_hash", "computed_at",
)
CARD_DAILY_TOTALS_KEY: tuple[str, ...] = ("season_id", "day", "segment")
CARD_DAILY_TOTALS_COLUMNS: tuple[str, ...] = CARD_DAILY_TOTALS_KEY + (
    "decks", "sides_capped", "sides_unranked", "wins", "losses", "draws",
    "wins_opp_out", "losses_opp_out",
    "variant_known", "partial_day", "hours", "config_hash", "computed_at",
)


def card_daily_check(
    days: Iterable[date], stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]]
) -> tuple[set[date], list[dict[str, Any]], list[dict[str, Any]]]:
    """Validation commune de `upsert_card_daily` (avant toute écriture) : colonnes exactes et jour
    de chaque ligne parmi `days`. `ValueError` sinon."""
    wanted = set(days)
    checked: tuple[list[dict[str, Any]], list[dict[str, Any]]] = ([], [])
    for rows, columns, out in ((stats, CARD_DAILY_STATS_COLUMNS, checked[0]),
                               (totals, CARD_DAILY_TOTALS_COLUMNS, checked[1])):
        for row in rows:
            if set(row) != set(columns):
                raise ValueError(f"colonnes inattendues : {sorted(set(row) ^ set(columns))}")
            if row["day"] not in wanted:
                raise ValueError(f"ligne du jour {row['day']} hors des jours remplacés")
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
        clé. Valeurs au format JSON : `day` et `computed_at` en ISO 8601."""
        ...

    def card_totals_last_day(self, season_id: str) -> date | None:
        """M27 (garde de gel) : plus grand `day` des lignes `card_daily_totals` de la saison
        `season_id` (`AAAA-MM`), `None` si la saison n'a aucune ligne."""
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

    def close(self) -> None: ...
