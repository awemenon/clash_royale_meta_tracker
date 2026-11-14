"""Interface de stockage (Protocol). Aucune logique métier ici : la dédup intra-passage,
les métriques et le statut sont calculés en pur Python (collect / quality) ; le stockage
garantit seulement la sémantique d'upsert de M10 et les lectures nécessaires."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any, Protocol

from tracker.models import BattleRow, PlayerState, PurgeResult, RankingEntry, RunMetrics, UpsertResult

# Colonnes de `quality_daily` (migration MVP) hors `day` : liste blanche des clés acceptées
# par `upsert_quality_daily`, source unique des deux stockages (D25 (2), T16b). Vérifiée
# contre `supabase/migrations/` par `tests/test_storage_contract.py`.
QUALITY_DAILY_COLUMNS: frozenset[str] = frozenset(
    {
        "runs_expected",
        "runs_ok",
        "runs_degraded",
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


def quality_daily_data(row: dict[str, object]) -> dict[str, object]:
    """Ligne `quality_daily` sans la clé `day` ; `ValueError` si une clé n'est pas une
    colonne de la table (même refus pour tous les stockages, rien n'est écrit)."""
    data = {k: v for k, v in row.items() if k != "day"}
    unknown = sorted(set(data) - QUALITY_DAILY_COLUMNS)
    if unknown:
        raise ValueError(f"colonnes quality_daily inconnues : {unknown}")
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
