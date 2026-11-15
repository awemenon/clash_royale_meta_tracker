"""Métriques de qualité (M17–M26). Fonctions pures + point d'entrée de l'agrégat quotidien.

`python -m tracker.quality [--day AAAA-MM-JJ]` : calcule l'agrégat M26 du jour UTC
(par défaut : aujourd'hui et hier) depuis `collection_runs` et l'écrit dans
`quality_daily`. Code de sortie 0 même si le jour est invalide (le jour invalide est
une donnée, pas une panne) ; non nul seulement si le calcul lui-même échoue.

Implémenté : T8 (fonctions pures M17–M25), T16 (agrégat quotidien M26 et main), T23 (affectation
des créneaux `assign_slots`, écarts fermés par les seuls passages `schedule` réussis), L57 (Q25,
v2.7 : passages `degraded` par les seules bornes M20 comptés pour le jour valide, `runs_degraded_m20`).
"""

from __future__ import annotations

import math
import sys
import traceback
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, timezone

from tracker import cli, config
from tracker.models import RunMetrics, RunStatus, is_replay
from tracker.season_cutoff import effective_cutoff
from tracker.storage import Storage, open_storage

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
    previous_run_started_at: datetime | None = None,
) -> tuple[bool, float]:
    """M20 : (trou probable ?, combats manqués estimés) pour un joueur lu avec succès.

    `entry_times` : `battleTime` de **toutes** les entrées du log (tout mode).
    `retained_count` : entrées retenues (M7) de ce log, pour `part_pol`.
    `previous_run_started_at` : départ du passage précédent exploité (D52), `None` s'il n'y en a pas.

    Trou probable = log plein, aucune entrée `≤ L`, et `L` connu. Estimation (D52) :
    `W = max(L, départ du passage précédent exploité)` (sans passage précédent, `W = L`),
    `max(0, (t_old − W) × (n − 1) / (t_new − t_old)) × part_pol`. Les combats d'avant le passage
    précédent ne pouvaient pas être vus par la collecte : la cadence du joueur ne s'applique pas
    à son inactivité ni à son absence du classement. Si toutes les entrées ont le même horodatage
    (cadence incalculable), le trou est signalé avec une estimation 0.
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
    window = last_seen if previous_run_started_at is None else max(last_seen, previous_run_started_at)
    missed = max(0.0, (t_old - window).total_seconds() * (n - 1) / span_s) * part_pol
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
# M26 v2.7 (D65 (2)) : bornes `degraded` de M20, les seules qui laissent un passage `degraded` compter
# pour le jour valide (`runs_degraded_m20`).
M20_DEGRADING_KEYS = ("GAP_PLAYER_RATE_MAX", "MISSED_BATTLE_RATE_MAX")
# Codes d'avertissement du second tableau de §4.6 (sans effet sur le statut ni sur `runs_degraded_m20`) :
# ceux de `run_status` et ceux qu'un passage pourrait aussi noter (M16, M23, M25).
THRESHOLD_WARNING_CODES = WARNING_KEYS + (
    "ACTIONS_MINUTES_WARN_RATIO",
    "DB_DAYS_TO_WARN_MIN",
    "ARCHIVE_DAILY_WARN_MB",
)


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
    if (m.quasi_duplicates or 0) > 0:
        degradations.append(f"QUASI_DUPLICATES: quasi_duplicates={m.quasi_duplicates} > 0")
    # M17
    cov = coverage(m.players_ok, m.players_targeted)
    if cov < config.COVERAGE_MIN:
        degradations.append(f"COVERAGE_MIN: coverage={cov:.3f} < {config.COVERAGE_MIN}")
    elif cov < config.COVERAGE_TARGET:
        warnings.append(f"COVERAGE_TARGET: coverage={cov:.3f} < {config.COVERAGE_TARGET}")
    # M18 (compteurs à `null` = non mesurés, rejeu d'une archive ancienne, D45 (2) : pas de seuil)
    if m.requests_total is not None:
        err = api_error_rate(requests_failed(m), m.requests_total)
        if err > config.API_ERROR_RATE_MAX:
            degradations.append(f"API_ERROR_RATE_MAX: api_error_rate={err:.3f} > {config.API_ERROR_RATE_MAX}")
        elif err > config.API_ERROR_RATE_WARN:
            warnings.append(f"API_ERROR_RATE_WARN: api_error_rate={err:.3f} > {config.API_ERROR_RATE_WARN}")
    if m.http_429 is not None and m.http_attempts is not None:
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




# ---------------------------------------------------------------------------
# M26 — Agrégat de qualité quotidien (T16)
# ---------------------------------------------------------------------------

def threshold_codes(m: RunMetrics) -> list[str] | None:
    """Codes de `notes.thresholds` (partie avant `:` de chaque élément), `None` si la liste manque
    ou n'est pas une liste de textes."""
    items = (m.notes or {}).get("thresholds") if isinstance(m.notes, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        return None
    return [i.split(":", 1)[0].strip() for i in items]


def degraded_by_m20_only(m: RunMetrics) -> bool:
    """M26 v2.7 (D65 (2)) : passage `degraded`, hors rejeu, dont **chaque** code de borne `degraded`
    de `notes.thresholds` est `GAP_PLAYER_RATE_MAX` ou `MISSED_BATTLE_RATE_MAX` ; les codes
    d'avertissement (§4.6) sont ignorés. Règle prudente (P1) : sans liste, sans code de borne
    `degraded`, ou avec un code inconnu (ou d'échec), le passage n'est pas compté."""
    if m.status != RunStatus.DEGRADED or is_replay(m):
        return False
    codes = threshold_codes(m)
    if codes is None:
        return False
    degrading = [c for c in codes if c in DEGRADING_KEYS]
    unknown = [c for c in codes if c not in DEGRADING_KEYS and c not in THRESHOLD_WARNING_CODES]
    return bool(degrading) and not unknown and all(c in M20_DEGRADING_KEYS for c in degrading)


# Passages dont les compteurs décrivent une lecture complète (couverture, trous, manqués).
# Les passages `failed` et `abandoned` sont comptés à part (runs_failed, runs_abandoned) ;
# leur absence de données est déjà sanctionnée par `COLLECT_RUNS_PER_DAY_MIN` et M22.
_EXPLOITED = (RunStatus.OK, RunStatus.DEGRADED)
# Statuts qui ferment un écart de calendrier (M22 : « passages `ok` ou `degraded` », de
# déclencheur `schedule`, voir `closes_gap`).
_SUCCESSFUL = _EXPLOITED
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """Jour UTC `[00:00, 00:00 du lendemain)`, timezone-aware."""
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def is_frozen_day(day: date, cutoff: datetime) -> bool:
    """M26/M27 (D51 (1)) : la ligne `quality_daily` du jour est figée si son début (00:00 UTC) est
    antérieur à la coupure effective `C` (`season_cutoff.effective_cutoff`, garde de gel comprise).
    Le jour du reset de saison (coupure à 08:00) l'est donc aussi : ses combats de 00:00 à 08:00 sont
    purgés, un recalcul le fausserait."""
    return day_bounds(day)[0] < cutoff


def runs_expected() -> int:
    """M26 : `24 / COLLECT_INTERVAL_H` passages attendus par jour."""
    return int(24 // config.COLLECT_INTERVAL_H)


def cron_slots(day: date, cron: str = config.COLLECT_CRON) -> list[datetime]:
    """M22 : créneaux de `cron` (« m h * * * ») dans le jour UTC `day`, triés."""
    fields = cron.split()
    if len(fields) != 5 or fields[2:] != ["*", "*", "*"]:
        raise ValueError(f"cron non pris en charge (attendu « m h * * * ») : {cron!r}")
    start, _ = day_bounds(day)
    return [
        start.replace(hour=h, minute=m)
        for h in _parse_cron_field(fields[1], 24)
        for m in _parse_cron_field(fields[0], 60)
    ]


def slots_between(start: datetime, end: datetime, cron: str = config.COLLECT_CRON) -> list[datetime]:
    """M22 : créneaux de `cron` dans `[start, end]`, triés (jours UTC entiers parcourus)."""
    if start > end:
        return []
    day, last = start.astimezone(timezone.utc).date(), end.astimezone(timezone.utc).date()
    slots: list[datetime] = []
    while day <= last:
        slots.extend(s for s in cron_slots(day, cron) if start <= s <= end)
        day += timedelta(days=1)
    return slots


def assign_slots(slots: Iterable[datetime], starts: Iterable[datetime]) -> dict[datetime, datetime]:
    """M22, D32 (1) : affectation des passages aux créneaux (pure). Renvoie `créneau → started_at`
    du passage qui l'honore.

    Les passages sont pris dans l'ordre chronologique ; chacun honore **un seul** créneau parmi
    ceux dont la fenêtre `[créneau, créneau + COLLECT_SLOT_TOLERANCE_MIN]` le contient : le sien
    (le dernier créneau ≤ `started_at`) s'il est libre, sinon le plus ancien créneau antérieur
    encore libre. Sans créneau libre dans sa fenêtre, il n'honore rien. Statut et déclencheur
    n'entrent pas en compte ; l'appelant écarte les rejeux (D35 (1)).
    `slots` doit couvrir les fenêtres de tous les `starts` (voir `slots_between`).
    """
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    ordered = sorted(set(slots))
    honoured: dict[datetime, datetime] = {}
    for t in sorted(starts):
        window = [s for s in ordered if s <= t <= s + tolerance]
        if not window:
            continue
        own = window[-1]
        if own not in honoured:
            honoured[own] = t
            continue
        free = next((s for s in window if s not in honoured), None)
        if free is not None:
            honoured[free] = t
    return honoured


def honoured_slots(starts: Iterable[datetime], cron: str = config.COLLECT_CRON) -> dict[datetime, datetime]:
    """`assign_slots` sur tous les créneaux qui peuvent contenir l'un des `starts`."""
    times = sorted(starts)
    if not times:
        return {}
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    return assign_slots(slots_between(times[0] - tolerance, times[-1], cron), times)


def missed_slots(
    day: date, starts: Iterable[datetime], now: datetime, cron: str = config.COLLECT_CRON
) -> int:
    """M22 : créneaux du jour non honorés (affectation `assign_slots`) une fois leur fenêtre close.

    `starts` : `started_at` de **tous** les passages non-rejeux (tout statut, tout déclencheur), y
    compris ceux de la veille et du lendemain : un passage n'honore qu'un créneau (`assign_slots`).
    À 2 h, le dernier créneau du jour (22:17) se rattrape jusqu'à 22:57
    (`COLLECT_SLOT_TOLERANCE_MIN` = 40 min) : aucune fenêtre ne chevauche minuit à cette cadence ;
    les passages des jours voisins restent lus pour une cadence dont la tolérance le ferait. Un
    créneau dont la fenêtre n'est pas encore close à `now` n'est pas compté (il peut encore être
    honoré).
    """
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    honoured = honoured_slots(starts, cron)
    return sum(
        1 for slot in cron_slots(day, cron) if slot + tolerance <= now and slot not in honoured
    )


def closes_gap(run: RunMetrics) -> bool:
    """M22, D26 (4) : seuls les passages `ok` / `degraded` de déclencheur `schedule`, hors rejeux,
    ferment un écart de calendrier (un passage `failed` ou manuel ne le ferme pas)."""
    return run.status in _SUCCESSFUL and run.trigger == "schedule" and not is_replay(run)


def calendar_gaps(day: date, successes: Iterable[datetime], now: datetime) -> int:
    """M22 : écarts de plus de `COLLECT_MAX_GAP_H` entre passages réussis qui touchent le jour.

    `successes` : `started_at` des passages qui ferment un écart (`closes_gap` : `ok` /
    `degraded` de déclencheur `schedule`). Ils doivent contenir le dernier succès antérieur au
    jour s'il existe (voir `compute_day`) et ceux jusqu'au lendemain + `COLLECT_MAX_GAP_H`. Un
    écart est compté pour chaque jour qu'il recouvre (un écart de 20 h à 5 h compte pour les
    deux jours). Bords :
    - sans succès antérieur (début de service), rien n'est compté avant le premier succès ;
    - après le dernier succès, l'écart court jusqu'à `now` (écart en cours), borné au
      lendemain + `COLLECT_MAX_GAP_H` : un collecteur arrêté rend ses jours invalides.
    """
    max_gap = timedelta(hours=config.COLLECT_MAX_GAP_H)
    start, end = day_bounds(day)
    horizon = min(now, end + max_gap)
    if horizon <= start:
        return 0
    points = sorted(t for t in successes if t < horizon)
    if not points:
        return 0
    points.append(horizon)
    gaps = 0
    for t1, t2 in zip(points, points[1:]):
        if t2 - t1 > max_gap and t1 < end and t2 > start:
            gaps += 1
    return gaps


def job_minutes(run: RunMetrics) -> int:
    """M23, D20 : minutes facturables d'un passage = durée du job arrondie à la minute supérieure.

    Durée = `job_finished_at − job_started_at`. Repli si `job_finished_at` manque : fin du
    script (`finished_at`) ; si `job_started_at` manque : `started_at`. 0 si la fin est inconnue
    (passage `abandoned` sans étape finale).
    """
    end = getattr(run, "job_finished_at", None) or run.finished_at
    begin = run.job_started_at or run.started_at
    if end is None or begin is None:
        return 0
    seconds = (end - begin).total_seconds()
    return max(0, math.ceil(seconds / 60))


def actions_minutes_projected(runs: Iterable[RunMetrics]) -> float:
    """M23 : Σ minutes facturables sur `ROLLING_DAYS` jours glissants × 30/7."""
    return sum(job_minutes(r) for r in runs) * config.DAYS_PER_MONTH / config.ROLLING_DAYS


def daily_growth_bytes(points: Sequence[tuple[datetime, int]]) -> float | None:
    """M25 : croissance quotidienne moyenne entre la première et la dernière mesure de la fenêtre."""
    if len(points) < 2:
        return None
    (t0, s0), (t1, s1) = points[0], points[-1]
    span_days = (t1 - t0).total_seconds() / 86400
    if span_days <= 0:
        return None
    return (s1 - s0) / span_days


def aggregate_day(
    day: date,
    runs: Iterable[RunMetrics],
    now: datetime,
    battles_by_battle_day: int | None,
    quasi_duplicates: int,
) -> dict[str, object]:
    """M26 : ligne `quality_daily` du jour UTC `day` (sans `day`), logique pure.

    `runs` : passages lus sur `[lendemain − ROLLING_DAYS j, lendemain + max(COLLECT_MAX_GAP_H,
    COLLECT_SLOT_TOLERANCE_MIN))`, plus le dernier succès antérieur (voir `compute_day`) ;
    chaque indicateur filtre sa propre fenêtre :
    - statuts, `battles_by_collect_day`, `merge_conflicts` : passages démarrés le jour ;
    - couverture, trous, manqués : passages `ok` / `degraded` démarrés le jour ;
    - créneaux manqués et trous de calendrier : débordent sur la veille et le lendemain (M22) ;
    - minutes Actions (M23) et croissance de la base (M25) : `ROLLING_DAYS` jours jusqu'au jour inclus.

    Les lignes de rejeu (`notes.replay_of`) sont ignorées (D35 (1)), même si `runs` en contient.
    """
    start, end = day_bounds(day)
    window_start = end - timedelta(days=config.ROLLING_DAYS)
    all_runs = sorted(
        (r for r in runs if r.started_at is not None and not is_replay(r)), key=lambda r: r.started_at
    )
    of_day = [r for r in all_runs if start <= r.started_at < end]
    exploited = [r for r in of_day if r.status in _EXPLOITED]
    rolling = [r for r in all_runs if window_start <= r.started_at < end]

    def count(status: RunStatus) -> int:
        return sum(1 for r in of_day if r.status == status)

    coverages = [coverage(r.players_ok, r.players_targeted) for r in exploited]
    players_ok = sum(r.players_ok for r in exploited)
    gap_players = sum(r.players_gap_probable for r in exploited)
    missed_est = sum((r.missed_battles_est for r in exploited), 0.0)
    new_exploited = sum(r.battles_new for r in exploited)

    sizes = [(r.started_at, r.db_size_bytes) for r in rolling if r.db_size_bytes is not None]
    size_today = next((s for t, s in reversed(sizes) if start <= t < end), None)
    growth = daily_growth_bytes(sizes)

    row: dict[str, object] = {
        "runs_expected": runs_expected(),
        "runs_ok": count(RunStatus.OK),
        "runs_degraded": count(RunStatus.DEGRADED),
        "runs_degraded_m20": sum(1 for r in of_day if degraded_by_m20_only(r)),
        "runs_failed": count(RunStatus.FAILED),
        "runs_abandoned": count(RunStatus.ABANDONED),
        "slots_missed": missed_slots(day, (r.started_at for r in all_runs), now),
        "calendar_gaps": calendar_gaps(day, (r.started_at for r in all_runs if closes_gap(r)), now),
        "coverage_min": min(coverages) if coverages else None,
        "coverage_avg": sum(coverages) / len(coverages) if coverages else None,
        "gap_player_rate": gap_player_rate(gap_players, players_ok),
        "missed_battles_est": missed_est,
        "missed_battle_rate": missed_battle_rate(missed_est, new_exploited),
        "battles_by_battle_day": battles_by_battle_day,
        "battles_by_collect_day": sum(r.battles_new for r in of_day),
        "quasi_duplicates": quasi_duplicates,
        "merge_conflicts": sum(r.merge_conflicts or 0 for r in of_day),
        "db_size_bytes": size_today,
        "days_to_warn": None if size_today is None or growth is None else days_to_warn(size_today, growth),
        "actions_minutes_projected": actions_minutes_projected(rolling),
    }
    reasons = day_reasons(row)
    row["is_valid"] = not reasons
    row["reasons"] = reasons
    row["computed_at"] = now
    return row


def day_reasons(day_row: dict[str, object]) -> list[str]:
    """M26, D11, D23 : critères de validité non remplis, au format `CLÉ: détail`.

    Bornes (D23) : `runs_ok + runs_degraded_m20 < COLLECT_RUNS_PER_DAY_MIN` (v2.7, D65 (2) :
    passages `ok` et passages `degraded` par les seules bornes M20), `calendar_gaps > 0`,
    `coverage_min < COVERAGE_MIN` (ou aucun passage exploité), taux `> …_MAX`,
    `quasi_duplicates > 0`.
    """
    reasons: list[str] = []
    runs_ok = int(day_row.get("runs_ok") or 0)  # type: ignore[call-overload]
    runs_m20 = int(day_row.get("runs_degraded_m20") or 0)  # type: ignore[call-overload]
    if runs_ok + runs_m20 < config.COLLECT_RUNS_PER_DAY_MIN:
        reasons.append(f"COLLECT_RUNS_PER_DAY_MIN: runs_ok + runs_degraded_m20 = {runs_ok + runs_m20} "
                       f"< {config.COLLECT_RUNS_PER_DAY_MIN}")
    gaps = int(day_row.get("calendar_gaps") or 0)  # type: ignore[call-overload]
    if gaps > 0:
        reasons.append(f"COLLECT_MAX_GAP_H: calendar_gaps={gaps} (écart > {config.COLLECT_MAX_GAP_H} h)")
    cov = day_row.get("coverage_min")
    if cov is None:
        reasons.append("COVERAGE_MIN: aucun passage ok/degraded (coverage_min inconnue)")
    elif float(cov) < config.COVERAGE_MIN:  # type: ignore[arg-type]
        reasons.append(f"COVERAGE_MIN: coverage_min={float(cov):.3f} < {config.COVERAGE_MIN}")  # type: ignore[arg-type]
    gap = float(day_row.get("gap_player_rate") or 0.0)  # type: ignore[arg-type]
    if gap > config.GAP_PLAYER_RATE_MAX:
        reasons.append(f"GAP_PLAYER_RATE_MAX: gap_player_rate={gap:.3f} > {config.GAP_PLAYER_RATE_MAX}")
    missed = float(day_row.get("missed_battle_rate") or 0.0)  # type: ignore[arg-type]
    if missed > config.MISSED_BATTLE_RATE_MAX:
        reasons.append(
            f"MISSED_BATTLE_RATE_MAX: missed_battle_rate={missed:.3f} > {config.MISSED_BATTLE_RATE_MAX}"
        )
    quasi = int(day_row.get("quasi_duplicates") or 0)  # type: ignore[call-overload]
    if quasi > 0:
        reasons.append(f"QUASI_DUPLICATES: quasi_duplicates={quasi} > 0")
    return reasons


def day_is_valid(day_row: dict[str, object]) -> bool:
    """M26 : critères de validité d'un jour UTC (aucun critère de `day_reasons` non rempli)."""
    return not day_reasons(day_row)


def quasi_duplicates_of_day(storage: Storage, day: date) -> int:
    """M12 rapporté au jour de combat : paires dont le combat le plus récent tombe le jour `day`.

    `count_quasi_duplicates(since)` compte les paires dont au moins une ligne a
    `battle_time ≥ since` ; la différence entre `since = jour` et `since = lendemain`
    isole les paires dont la ligne la plus récente est dans le jour.
    """
    start, end = day_bounds(day)
    return storage.count_quasi_duplicates(start) - storage.count_quasi_duplicates(end)


def compute_day(storage: Storage, day: date, now: datetime) -> dict[str, object]:
    """Lit le stockage (méthodes du Protocol `Storage`) puis calcule la ligne M26 du jour."""
    start, end = day_bounds(day)
    lookahead = max(
        timedelta(hours=config.COLLECT_MAX_GAP_H), timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    )
    since = min(end - timedelta(days=config.ROLLING_DAYS), start - timedelta(hours=config.COLLECT_MAX_GAP_H))
    runs = storage.list_runs(since, end + lookahead)
    if not any(closes_gap(r) for r in runs if r.started_at is not None and r.started_at < start):
        # M22 : l'écart ouvert par le dernier succès antérieur peut remonter avant la fenêtre.
        earlier = [r for r in storage.list_runs(_EPOCH, since) if closes_gap(r)]
        runs = earlier[-1:] + runs
    return aggregate_day(
        day,
        runs,
        now,
        battles_by_battle_day=storage.battles_per_day(day),
        quasi_duplicates=quasi_duplicates_of_day(storage, day),
    )


def _report(day: date, row: dict[str, object]) -> None:
    """Résumé lisible + `::warning::` (jour invalide, M23, M25). N'affecte pas le code de sortie."""
    status = "valide" if row["is_valid"] else "invalide"
    print(
        f"quality_daily {day.isoformat()} : {status} — ok={row['runs_ok']}/{row['runs_expected']} "
        f"degraded_m20={row.get('runs_degraded_m20', 0)} "
        f"slots_missed={row['slots_missed']} calendar_gaps={row['calendar_gaps']}"
    )
    for reason in row["reasons"]:  # type: ignore[attr-defined]
        cli.gh_warning(f"{day.isoformat()} {reason}")
    days = row.get("days_to_warn")
    if days is not None and float(days) < config.DB_DAYS_TO_WARN_MIN:  # type: ignore[arg-type]
        cli.gh_warning(
            f"{day.isoformat()} DB_DAYS_TO_WARN_MIN: days_to_warn={float(days):.1f} "  # type: ignore[arg-type]
            f"< {config.DB_DAYS_TO_WARN_MIN}"
        )
    minutes = float(row.get("actions_minutes_projected") or 0.0)  # type: ignore[arg-type]
    budget = config.ACTIONS_MINUTES_WARN_RATIO * config.ACTIONS_MINUTES_MONTHLY_BUDGET
    if minutes > budget:
        cli.gh_warning(
            f"{day.isoformat()} ACTIONS_MINUTES_WARN_RATIO: actions_minutes_projected={minutes:.0f} > {budget:.0f}"
        )


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = cli.base_parser("tracker.quality", "Agrégat de qualité quotidien (M26).")
    parser.add_argument("--day", help="jour UTC AAAA-MM-JJ (défaut : hier et aujourd'hui)")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    if args.day:
        try:
            days = [date.fromisoformat(args.day)]
        except ValueError:
            parser.error(f"--day invalide (attendu AAAA-MM-JJ) : {args.day!r}")
    now = now or datetime.now(timezone.utc)
    if not args.day:
        today = now.astimezone(timezone.utc).date()
        days = [today - timedelta(days=1), today]
    try:
        storage = open_storage(args.storage, args.data_dir)
        try:
            cutoff = effective_cutoff(storage, now).effective  # coupure effective C (garde de gel)
            for day in days:
                if is_frozen_day(day, cutoff):
                    # M27 : jour commencé avant la coupure, ligne figée (ses combats sont purgés)
                    print(f"quality_daily {day.isoformat()} : commencé avant la coupure M27 "
                          f"({cutoff.strftime('%Y-%m-%dT%H:%M:%SZ')}), ligne figée, rien n'est écrit")
                    continue
                row = compute_day(storage, day, now)
                storage.upsert_quality_daily(day, row)
                _report(day, row)
        finally:
            storage.close()
    except Exception as exc:  # le calcul a échoué : seul cas de code non nul
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.quality : échec du calcul ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
