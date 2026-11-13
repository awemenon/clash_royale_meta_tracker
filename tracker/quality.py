"""Métriques de qualité (M17–M26). Fonctions pures + point d'entrée de l'agrégat quotidien.

`python -m tracker.quality [--day AAAA-MM-JJ]` : calcule l'agrégat M26 du jour UTC
(par défaut : aujourd'hui et hier) depuis `collection_runs` et l'écrit dans
`quality_daily`. Code de sortie 0 même si le jour est invalide (le jour invalide est
une donnée, pas une panne) ; non nul seulement si le calcul lui-même échoue.

À implémenter : T8 (fonctions pures), T16 (agrégat quotidien et main).
"""

from __future__ import annotations

from datetime import datetime

from tracker import cli
from tracker.models import RunMetrics, RunStatus


def coverage(players_ok: int, players_targeted: int) -> float:
    """M17."""
    raise NotImplementedError("T8")


def api_error_rate(requests_failed: int, requests_total: int) -> float:
    """M18."""
    raise NotImplementedError("T8")


def missed_battles_for_player(
    last_seen: datetime | None,
    entry_times: list[datetime],
    retained_count: int,
) -> tuple[bool, float]:
    """M20 : (trou probable ?, combats manqués estimés) pour un joueur lu avec succès.

    `entry_times` : `battleTime` de **toutes** les entrées du log (tout mode).
    """
    raise NotImplementedError("T8")


def last_cron_slot(cron: str, at: datetime) -> datetime:
    """M22 : dernier créneau de `cron` ≤ `at` (sous-ensemble « m h * * * » avec `*/n`)."""
    raise NotImplementedError("T8")


def days_to_warn(size_bytes: int, daily_growth_bytes: float) -> float | None:
    """M25 : `(DB_SIZE_WARN_RATIO × DB_QUOTA_BYTES − taille) / croissance` ; None si croissance ≤ 0."""
    raise NotImplementedError("T8")


def run_status(m: RunMetrics) -> tuple[RunStatus, list[str]]:
    """M21 : statut final et liste des seuils franchis (pour `notes` et `::warning::`)."""
    raise NotImplementedError("T8")


def day_is_valid(day_row: dict[str, object]) -> bool:
    """M26 : critères de validité d'un jour UTC."""
    raise NotImplementedError("T16")


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.quality", "Agrégat de qualité quotidien (M26).")
    parser.add_argument("--day", help="jour UTC AAAA-MM-JJ (défaut : hier et aujourd'hui)")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    raise NotImplementedError("T16")


if __name__ == "__main__":
    raise SystemExit(main())
