"""Structures de données partagées (logique pure, aucune dépendance réseau ni base)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class RunStatus(StrEnum):
    """M21."""

    RUNNING = "running"
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"
    ABANDONED = "abandoned"


class Rejection(StrEnum):
    """M7 : motif de rejet d'une entrée de battlelog (compteurs de `collection_runs`)."""

    OTHER_MODE = "rejected_other_mode"
    NOT_1V1 = "rejected_not_1v1"
    MALFORMED = "rejected_malformed"


class CallOutcome(StrEnum):
    """Résultat d'une requête logique (après retries), M5/M18."""

    OK = "ok"
    NOT_FOUND = "not_found"  # 404, pas de retry
    FORBIDDEN = "forbidden"  # 403, arrêt immédiat du passage
    ERROR = "error"  # 429/5xx/timeout/réseau encore en échec après RETRY_MAX_ATTEMPTS


@dataclass(frozen=True)
class RankingEntry:
    """Une ligne de classement (M1, table `player_rankings`)."""

    rank: int
    tag: str
    rating: int | None


@dataclass
class ApiResult:
    """Réponse d'une requête logique, avec ses compteurs de tentatives (M18)."""

    outcome: CallOutcome
    status_code: int | None
    payload: Any = None
    attempts: int = 0
    error: str | None = None  # résumé court, sans en-tête ni secret


@dataclass
class BattleRow:
    """Une ligne de la table `battles` en orientation canonique (M8, §5.1)."""

    battle_id: int
    battle_time: datetime
    battle_type: str
    tag_a: str
    tag_b: str
    crowns_a: int
    crowns_b: int
    winner: int  # 0 égalité, 1 = a, 2 = b
    deck_a: tuple[int, ...]
    deck_b: tuple[int, ...]
    deck_hash_a: int
    deck_hash_b: int
    levels_a: int | None = None
    levels_b: int | None = None
    variants_a: int | None = None
    variants_b: int | None = None
    tower_a: int | None = None
    tower_b: int | None = None
    rank_a: int | None = None
    rank_b: int | None = None
    seen_by_a: bool = False
    seen_by_b: bool = False
    first_run_id: int | None = None


@dataclass(frozen=True)
class VariantFix:
    """D99 : correction ciblée de `variants_a/b` d'un combat existant (compare-and-set).

    Appliquée seulement si la ligne a encore exactement `old_a`/`old_b` ; aucune autre colonne
    n'est touchée (exception à M10 décidée par D99, réservée à `tracker.repair_variants`)."""

    battle_id: int
    old_a: int | None
    old_b: int | None
    new_a: int | None
    new_b: int | None


@dataclass
class PlayerState:
    """Ligne technique de `players` (aucune donnée de profil)."""

    tag: str
    last_battle_time_seen: datetime | None = None  # M20 : tout mode confondu
    last_fetch_run_id: int | None = None
    first_seen_run_id: int | None = None


@dataclass
class PurgeResult:
    """Retour de `Storage.purge_before` (M27) : lignes supprimées, lignes gardées faute d'archive."""

    battles_deleted: int = 0
    rankings_deleted: int = 0
    kept_no_archive: int = 0  # `battles` < coupure dont le passage créateur n'a pas d'`archive_ref`


@dataclass
class UpsertResult:
    """Retour de `Storage.upsert_battles` (M10, M19)."""

    inserted: int = 0
    already_present: int = 0  # -> battles_dup_prev_runs
    merge_conflicts: int = 0


@dataclass
class RunMetrics:
    """Colonnes de `collection_runs` (§5.1). Les noms suivent la spec à l'identique."""

    run_id: int | None = None
    trigger: str = "manual"  # schedule | manual
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    status: RunStatus = RunStatus.RUNNING
    git_sha: str | None = None
    config_hash: str | None = None
    season_id: str | None = None
    ranking_size: int = 0
    players_targeted: int = 0
    players_ok: int = 0
    players_404: int = 0
    players_error: int = 0
    players_new: int = 0
    players_entered: int = 0
    players_left: int = 0
    players_log_full: int = 0
    players_gap_probable: int = 0
    requests_total: int = 0
    http_attempts: int = 0
    http_429: int = 0
    http_5xx: int = 0
    http_timeout: int = 0
    retries_total: int = 0
    entries_seen: int = 0
    rejected_other_mode: int = 0
    rejected_not_1v1: int = 0
    rejected_malformed: int = 0
    retained_seen: int = 0
    battles_new: int = 0
    battles_dup_intra_run: int = 0
    battles_dup_prev_runs: int = 0
    cross_seen: int = 0
    merge_conflicts: int = 0
    quasi_duplicates: int = 0
    missed_battles_est: float = 0.0
    cron_delay_s: int | None = None
    duration_s: float | None = None
    db_size_bytes: int | None = None
    db_size_pct: float | None = None
    archive_ref: str | None = None
    archive_bytes: int | None = None
    # Ajouts d'architecture (voir ARCHITECTURE.md §6) : rapprochement exécutions GitHub ↔ lignes
    gh_run_id: int | None = None
    gh_run_attempt: int | None = None
    job_started_at: datetime | None = None
    job_finished_at: datetime | None = None  # D20 : écrit par `Storage.finish_job` (étape finale du job)
    notes: dict[str, Any] = field(default_factory=dict)


# Clé de `notes` qui marque une ligne de rejeu (T17) ; ces lignes n'honorent aucun créneau et
# sont ignorées par M22 et M26 (D35 (1)).
REPLAY_NOTE_KEY = "replay_of"


def is_replay(metrics: RunMetrics) -> bool:
    """D35 (1) : ligne de passage produite par `--replay` (porte `notes.replay_of`)."""
    return bool(metrics.notes) and REPLAY_NOTE_KEY in metrics.notes
