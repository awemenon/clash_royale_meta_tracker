"""Métriques de qualité (M17–M26). Fonctions pures + point d'entrée de l'agrégat quotidien.

`python -m tracker.quality [--day AAAA-MM-JJ]` : calcule l'agrégat M26 du jour UTC
(par défaut : aujourd'hui et hier) depuis `collection_runs` et l'écrit dans
`quality_daily`. Code de sortie 0 même si le jour est invalide (le jour invalide est
une donnée, pas une panne) ; non nul seulement si le calcul lui-même échoue.

Implémenté : T8 (fonctions pures M17–M25). À implémenter : T16 (agrégat quotidien et main).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from tracker import cli, config
from tracker.models import RunMetrics, RunStatus

# ---------------------------------------------------------------------------
# M17 — Couverture, M18 — Erreurs API
# ---------------------------------------------------------------------------


def _ratio(numerator: float, denominator: float) -> float:
    """Ratio défini à 0 quand le dénominateur est nul (rien de mesuré, rien de compté)."""
    return numerator / denominator if denominator > 0 else 0.0


def coverage(players_ok: int, players_targeted: int) -> float:
    """M17 : `players_ok / players_targeted` (les 404 restent au dénominateur). 0 si rien visé."""
    return _ratio(players_ok, players_targeted)


def api_error_rate(requests_failed: int, requests_total: int) -> float:
    """M18 : requêtes logiques en échec après retries / requêtes logiques."""
    return _ratio(requests_failed, requests_total)


def http_rate(responses: int, http_attempts: int) -> float:
    """M18 : taux brut par catégorie (429, 5xx, timeouts) sur les tentatives HTTP."""
    return _ratio(responses, http_attempts)


def requests_failed(m: RunMetrics) -> int:
    """M18 : requêtes logiques en échec après retries.

    Les 404 sont une réponse définitive (M5 : « compté à part »), pas un échec :
    seuls les joueurs en erreur (`players_error`) comptent au numérateur.
    """
    return m.players_error


# ---------------------------------------------------------------------------
# M19 — Nouveaux combats et doublons (suivi de tendance, pas de seuil)
# ---------------------------------------------------------------------------


def dup_rate(dup_intra_run: int, dup_prev_runs: int, retained_seen: int) -> float:
    """M19 : `(intra + prev) / entrées retenues vues`."""
    return _ratio(dup_intra_run + dup_prev_runs, retained_seen)


def cross_seen_rate(cross_seen: int, battles_new: int) -> float:
    """M19 : combats du passage vus des deux côtés / `battles_new`."""
    return _ratio(cross_seen, battles_new)


# ---------------------------------------------------------------------------
# M20 — Trous probables et combats manqués estimés
# ---------------------------------------------------------------------------


def log_is_full(n_entries: int) -> bool:
    """M20 : log plein = `n ≥ BATTLELOG_CAPACITY`."""
    return n_entries >= config.BATTLELOG_CAPACITY


def missed_battles_for_player(
    last_seen: datetime | None,
    entry_times: list[datetime],
    retained_count: int,
) -> tuple[bool, float]:
    """M20 : (trou probable ?, combats manqués estimés) pour un joueur lu avec succès.

    `entry_times` : `battleTime` de **toutes** les entrées du log (tout mode).
    `retained_count` : entrées retenues (M7) de ce log, pour `part_pol`.

    Trou probable = log plein, aucune entrée `≤ L`, et `L` connu. Estimation :
    `max(0, (t_old − L) × (n − 1) / (t_new − t_old)) × part_pol`. Si toutes les entrées ont
    le même horodatage (cadence incalculable), le trou est signalé avec une estimation 0.
    """
    n = len(entry_times)
    if last_seen is None or n == 0:
        return False, 0.0
    if not log_is_full(n):
        return False, 0.0
    if any(t <= last_seen for t in entry_times):
        return False, 0.0
    t_old, t_new = min(entry_times), max(entry_times)
    span_s = (t_new - t_old).total_seconds()
    if span_s <= 0:
        return True, 0.0
    part_pol = retained_count / n
    missed = max(0.0, (t_old - last_seen).total_seconds() * (n - 1) / span_s) * part_pol
    return True, missed


def gap_player_rate(players_gap_probable: int, players_ok: int) -> float:
    """M20 : joueurs en trou / joueurs lus."""
    return _ratio(players_gap_probable, players_ok)


def missed_battle_rate(missed_battles_est: float, battles_new: int) -> float:
    """M20 : `missed_est / (battles_new + missed_est)`."""
    return _ratio(missed_battles_est, battles_new + missed_battles_est)


# ---------------------------------------------------------------------------
# M22 — Retard du cron
# ---------------------------------------------------------------------------


def _parse_cron_field(field: str, upper: int) -> list[int]:
    """Valeurs d'un champ cron dans [0, upper) : `*`, `*/n`, entier ou liste `a,b`."""
    values: set[int] = set()
    for part in field.split(","):
        if part == "*":
            values.update(range(upper))
        elif part.startswith("*/"):
            step = int(part[2:])
            if step <= 0:
                raise ValueError(f"pas de cron invalide : {field!r}")
            values.update(range(0, upper, step))
        else:
            value = int(part)
            if not 0 <= value < upper:
                raise ValueError(f"valeur de cron hors bornes : {field!r}")
            values.add(value)
    return sorted(values)


def last_cron_slot(cron: str, at: datetime) -> datetime:
    """M22 : dernier créneau de `cron` ≤ `at` (sous-ensemble « m h * * * » avec `*/n`).

    Les cron GitHub sont en UTC ; `at` doit être timezone-aware.
    """
    if at.tzinfo is None:
        raise ValueError("`at` doit être timezone-aware (UTC)")
    fields = cron.split()
    if len(fields) != 5 or fields[2:] != ["*", "*", "*"]:
        raise ValueError(f"cron non pris en charge (attendu « m h * * * ») : {cron!r}")
    minutes = _parse_cron_field(fields[0], 60)
    hours = _parse_cron_field(fields[1], 24)
    at_utc = at.astimezone(timezone.utc)
    day = at_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    # Tous les jours ont au moins un créneau : on remonte au plus d'un jour.
    for back in range(2):
        base = day - timedelta(days=back)
        for hour in reversed(hours):
            for minute in reversed(minutes):
                slot = base.replace(hour=hour, minute=minute)
                if slot <= at_utc:
                    return slot
    raise AssertionError("inaccessible : un cron « m h * * * » a un créneau par jour")


def cron_delay_s(started_at: datetime, cron: str = config.COLLECT_CRON) -> int:
    """M22 : `started_at − scheduled_at`, en secondes entières."""
    return int((started_at - last_cron_slot(cron, started_at)).total_seconds())


# ---------------------------------------------------------------------------
# M23 — Distribution par joueur et par jour
# ---------------------------------------------------------------------------


def distribution(values: Iterable[int]) -> dict[str, int]:
    """M23 : p50, p90, p99 et max (percentile au rang le plus proche) ; zéros si vide."""
    data = sorted(values)
    if not data:
        return {"p50": 0, "p90": 0, "p99": 0, "max": 0}

    def nearest_rank(p: int) -> int:
        return data[max(1, math.ceil(p * len(data) / 100)) - 1]

    return {"p50": nearest_rank(50), "p90": nearest_rank(90), "p99": nearest_rank(99), "max": data[-1]}


# ---------------------------------------------------------------------------
# M24 — Rotation du classement
# ---------------------------------------------------------------------------


def ranking_rotation(current: set[str], previous: set[str]) -> tuple[int, int]:
    """M24 : (`players_entered`, `players_left`). Sans classement précédent, (0, 0)."""
    if not previous:
        return 0, 0
    return len(current - previous), len(previous - current)


# ---------------------------------------------------------------------------
# M25 — Taille de la base
# ---------------------------------------------------------------------------


def db_size_pct(size_bytes: int | None) -> float | None:
    """M25 : `db_size_bytes / DB_QUOTA_BYTES` ; None si la taille est inconnue."""
    return None if size_bytes is None else size_bytes / config.DB_QUOTA_BYTES


def db_size_fails(pct: float | None) -> bool:
    """M25 : au-delà de `DB_SIZE_FAIL_RATIO`, le passage est `failed` avant l'écriture."""
    return pct is not None and pct >= config.DB_SIZE_FAIL_RATIO


def days_to_warn(size_bytes: int, daily_growth_bytes: float) -> float | None:
    """M25 : `(DB_SIZE_WARN_RATIO × DB_QUOTA_BYTES − taille) / croissance` ; None si croissance ≤ 0."""
    if daily_growth_bytes <= 0:
        return None
    return (config.DB_SIZE_WARN_RATIO * config.DB_QUOTA_BYTES - size_bytes) / daily_growth_bytes


# ---------------------------------------------------------------------------
# M21 — Statut du passage
# ---------------------------------------------------------------------------

# Seuils qui rendent le passage `degraded` (M21 : M1, M12, M17, M18, M20, M25).
DEGRADING_KEYS = (
    "RANKING_MIN_SIZE",
    "QUASI_DUPLICATES",  # M12 : pas de clé de config, la cible est 0
    "COVERAGE_MIN",
    "API_ERROR_RATE_MAX",
    "GAP_PLAYER_RATE_MAX",
    "MISSED_BATTLE_RATE_MAX",
    "DB_SIZE_WARN_RATIO",
)
# Seuils d'avertissement seul (listés pour `::warning::`, sans effet sur le statut).
WARNING_KEYS = (
    "COVERAGE_TARGET",
    "API_ERROR_RATE_WARN",
    "HTTP_429_RATE_WARN",
    "CRON_DELAY_WARN_MIN",
    "RUN_DURATION_WARN_MIN",
)
# Causes d'échec (M1, M5, M21, M25).
FAILING_KEYS = ("FATAL", "RUN_TIMEOUT_MIN", "DB_SIZE_FAIL_RATIO")


def run_status(m: RunMetrics, fatal: str | None = None) -> tuple[RunStatus, list[str]]:
    """M21 : statut final et liste des seuils franchis (pour `notes` et `::warning::`).

    Chaque élément commence par l'identifiant du seuil (`ID: détail`) : la clé de config
    franchie, sauf `QUASI_DUPLICATES` (M12, cible 0) et `FATAL` (cause d'échec).
    `failed` si `fatal` est donné (classement illisible, 403, coupe-circuit : causes
    connues du pipeline, absentes des compteurs), si `m.status` vaut déjà `failed`,
    si `duration_s` dépasse `RUN_TIMEOUT_MIN` ou si `db_size_pct ≥ DB_SIZE_FAIL_RATIO`.
    Sinon `degraded` si un seuil de `DEGRADING_KEYS` est franchi, sinon `ok`. Les seuils
    de `WARNING_KEYS` sont listés sans changer le statut.
    """
    failures: list[str] = []
    degradations: list[str] = []
    warnings: list[str] = []

    if fatal:
        failures.append(f"FATAL: {fatal}")
    elif m.status == RunStatus.FAILED:
        cause = m.notes.get("fatal") if isinstance(m.notes, dict) else None
        failures.append(f"FATAL: {cause or 'passage marqué failed'}")
    if m.duration_s is not None and m.duration_s > config.RUN_TIMEOUT_MIN * 60:
        failures.append(f"RUN_TIMEOUT_MIN: duration_s={m.duration_s:.0f} > {config.RUN_TIMEOUT_MIN * 60}")
    if db_size_fails(m.db_size_pct):
        failures.append(f"DB_SIZE_FAIL_RATIO: db_size_pct={m.db_size_pct:.3f} ≥ {config.DB_SIZE_FAIL_RATIO}")

    # M1
    if m.ranking_size < config.RANKING_MIN_SIZE:
        degradations.append(f"RANKING_MIN_SIZE: ranking_size={m.ranking_size} < {config.RANKING_MIN_SIZE}")
    # M12
    if m.quasi_duplicates > 0:
        degradations.append(f"QUASI_DUPLICATES: quasi_duplicates={m.quasi_duplicates} > 0")
    # M17
    cov = coverage(m.players_ok, m.players_targeted)
    if cov < config.COVERAGE_MIN:
        degradations.append(f"COVERAGE_MIN: coverage={cov:.3f} < {config.COVERAGE_MIN}")
    elif cov < config.COVERAGE_TARGET:
        warnings.append(f"COVERAGE_TARGET: coverage={cov:.3f} < {config.COVERAGE_TARGET}")
    # M18
    err = api_error_rate(requests_failed(m), m.requests_total)
    if err > config.API_ERROR_RATE_MAX:
        degradations.append(f"API_ERROR_RATE_MAX: api_error_rate={err:.3f} > {config.API_ERROR_RATE_MAX}")
    elif err > config.API_ERROR_RATE_WARN:
        warnings.append(f"API_ERROR_RATE_WARN: api_error_rate={err:.3f} > {config.API_ERROR_RATE_WARN}")
    rate_429 = http_rate(m.http_429, m.http_attempts)
    if rate_429 > config.HTTP_429_RATE_WARN:
        warnings.append(f"HTTP_429_RATE_WARN: http_429_rate={rate_429:.3f} > {config.HTTP_429_RATE_WARN}")
    # M20
    gap = gap_player_rate(m.players_gap_probable, m.players_ok)
    if gap > config.GAP_PLAYER_RATE_MAX:
        degradations.append(f"GAP_PLAYER_RATE_MAX: gap_player_rate={gap:.3f} > {config.GAP_PLAYER_RATE_MAX}")
    missed = missed_battle_rate(m.missed_battles_est, m.battles_new)
    if missed > config.MISSED_BATTLE_RATE_MAX:
        degradations.append(
            f"MISSED_BATTLE_RATE_MAX: missed_battle_rate={missed:.3f} > {config.MISSED_BATTLE_RATE_MAX}"
        )
    # M25 (le cas `failed` est traité plus haut)
    if m.db_size_pct is not None and m.db_size_pct >= config.DB_SIZE_WARN_RATIO and not db_size_fails(m.db_size_pct):
        degradations.append(f"DB_SIZE_WARN_RATIO: db_size_pct={m.db_size_pct:.3f} ≥ {config.DB_SIZE_WARN_RATIO}")
    # M22, M23 : avertissements seulement
    if m.cron_delay_s is not None and m.cron_delay_s > config.CRON_DELAY_WARN_MIN * 60:
        warnings.append(f"CRON_DELAY_WARN_MIN: cron_delay_s={m.cron_delay_s} > {config.CRON_DELAY_WARN_MIN * 60}")
    if (
        m.duration_s is not None
        and m.duration_s > config.RUN_DURATION_WARN_MIN * 60
        and m.duration_s <= config.RUN_TIMEOUT_MIN * 60
    ):
        warnings.append(
            f"RUN_DURATION_WARN_MIN: duration_s={m.duration_s:.0f} > {config.RUN_DURATION_WARN_MIN * 60}"
        )

    crossed = failures + degradations + warnings
    if failures:
        return RunStatus.FAILED, crossed
    if degradations:
        return RunStatus.DEGRADED, crossed
    return RunStatus.OK, crossed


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
