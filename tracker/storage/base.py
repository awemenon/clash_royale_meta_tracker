"""Interface de stockage (Protocol). Aucune logique métier ici : la dédup intra-passage,
les métriques et le statut sont calculés en pur Python (collect / quality) ; le stockage
garantit seulement la sémantique d'upsert de M10 et les lectures nécessaires."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any, Protocol

from tracker.models import BattleRow, PlayerState, RankingEntry, RunMetrics, UpsertResult


class Storage(Protocol):
    # --- cycle de vie d'un passage (M21) ---------------------------------
    def begin_run(self, metrics: RunMetrics) -> int:
        """Écrit la ligne `running` **avant** tout appel API et renvoie `run_id`.
        Passe aussi en `abandoned` toute ligne restée `running`."""
        ...

    def finish_run(self, metrics: RunMetrics) -> None:
        """Écrit toutes les colonnes finales de `collection_runs`."""
        ...

    def list_runs(self, since: datetime, until: datetime) -> list[RunMetrics]:
        """Passages dont `started_at` ∈ [since, until) (M22, M26)."""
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

    def count_quasi_duplicates(self, since: datetime) -> int:
        """M12 : paires d'ids distincts, même paire, type et decks, |Δt| ≤ QUASI_DUP_WINDOW_S,
        dont au moins une ligne a `battle_time ≥ since`."""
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
        """Remplace la ligne `quality_daily` du jour `day` (clé `day` de `row` ignorée)."""
        ...

    def get_quality_daily(self, day: date) -> dict[str, Any] | None:
        """Ligne `quality_daily` du jour, `None` si absente. Valeurs au format JSON :
        `day` et horodatages en ISO 8601, `reasons` en liste. Contient au moins les clés
        écrites par `upsert_quality_daily` ; Postgres y ajoute les autres colonnes du
        schéma avec leur valeur par défaut (`computed_at`, `reasons`…). Les colonnes
        `real` relues de Postgres sont en simple précision."""
        ...

    def close(self) -> None: ...
