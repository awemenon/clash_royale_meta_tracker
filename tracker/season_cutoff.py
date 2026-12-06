"""Coupure effective de conservation `C` (M27, garde de gel v2.6, D65 (1) ; garde de bilan M59, D139).

`config.season_purge_cutoff(now)` donne la coupure **calendaire** `C_cal` (pure). La coupure
**effective** `C` vaut `C_cal`, sauf quand la garde de gel retient la saison précédente :

- soit `s` la saison qui contient `now`, `d_R` le jour de son reset (date UTC de `debut(s)`) ;
- si `C_cal = debut(s)` (délai de grâce écoulé), que `card_daily_totals` contient au moins une ligne
  de la saison `s − 1` et qu'aucune analyse n'a encore eu de jour de référence
  `D ≥ d_R + CARD_STATS_RECOMPUTE_DAYS`, alors `C = debut(s − 1)` (purge différée).

« Une analyse a eu `D ≥ d_R + n` » se lit dans le stockage : `tracker.analyze` écrit toujours les
lignes du jour `D` (et seulement des jours ≤ `D`), donc il existe une ligne `card_daily_totals` de la
saison `s` de jour ≥ `d_R + n` si et seulement si une telle analyse a tourné (un jour `D` sans aucun
combat compté n'a pas de ligne : la garde reste alors en place, sens prudent, P1). Aucune colonne
nouvelle n'est nécessaire (`Storage.card_totals_last_day`).

**Garde de bilan de saison** (M59, ARCHITECTURE §5.5) : évaluée **après** la garde de gel, dans la
même période (`C_cal = debut(s)`). Si la garde de gel ne diffère pas la purge, que
`season_id(s − 1) ≥ SEASON_SUMMARY_GUARD_FROM` (chaînes `AAAA-MM`) et qu'aucun témoin
`season_summary` n'existe pour `s − 1`, alors `C = debut(s − 1)`. `Cutoff.reason` dit quelle garde
diffère la purge (`"freeze"`, prioritaire, ou `"season_summary"`). `season_summary` n'est lu (une
requête par clé primaire) que si ces trois premières conditions tiennent.

`C` est la seule coupure utilisée par la purge (`tracker.retention`), le gel de `quality_daily`
(`tracker.quality`), les jours recalculés par `tracker.analyze` et les combats ignorés par
`tracker.collect`. `effective_cutoff` est la fonction d'accès ; `resolve` est sa partie pure.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from tracker import config

_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
REASON_FREEZE = "freeze"  # garde de gel (M27 v2.6)
REASON_SEASON_SUMMARY = "season_summary"  # garde de bilan de saison (M59)


def season_id(start: datetime) -> str:
    """`AAAA-MM` d'une saison d'après son début (même forme que `analyze.season_id_of`, M32)."""
    return start.astimezone(timezone.utc).strftime("%Y-%m")


def previous_season_start(start: datetime) -> datetime:
    """Début de la saison qui précède celle qui commence à `start`."""
    return config.season_of(start - timedelta(microseconds=1))[0]


def summary_guarded(previous_season_id: str) -> bool:
    """Vrai si la saison `previous_season_id` (`AAAA-MM`) est soumise à la garde de bilan (M59, D139)."""
    return previous_season_id >= config.SEASON_SUMMARY_GUARD_FROM


@dataclass(frozen=True)
class Cutoff:
    effective: datetime  # C
    calendar: datetime  # C_cal = config.season_purge_cutoff(now)
    reset_day: date  # d_R de la saison qui contient `now`
    guard_day: date  # d_R + CARD_STATS_RECOMPUTE_DAYS : jour de référence qui lève la garde de gel
    reason: str | None = None  # None, REASON_FREEZE ou REASON_SEASON_SUMMARY : garde qui diffère la purge

    @property
    def deferred(self) -> bool:
        """Vrai si une garde (gel ou bilan) diffère la purge (alors `C ≠ C_cal`)."""
        return self.reason is not None

    @property
    def effective_season_id(self) -> str:
        """`AAAA-MM` de la saison qui commence à `C` (en report : la saison `s − 1` gardée)."""
        return season_id(self.effective)

    def iso(self) -> str:
        return self.effective.astimezone(timezone.utc).strftime(_TIME_FORMAT)

    def calendar_iso(self) -> str:
        return self.calendar.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def resolve(now: datetime, previous_has_totals: bool, current_last_day: date | None,
            previous_has_summary: bool | None = None,
            n: int = config.CARD_STATS_RECOMPUTE_DAYS) -> Cutoff:
    """Partie pure : `previous_has_totals` = `card_daily_totals` a au moins une ligne de la saison
    `s − 1` ; `current_last_day` = dernier jour des lignes de la saison `s` (`None` sans ligne) ;
    `previous_has_summary` = un témoin `season_summary` existe pour `s − 1` (`None` : non lu, traité
    comme absent, sens prudent P1). Garde de gel d'abord, garde de bilan ensuite."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    calendar = config.season_purge_cutoff(now)
    start, _ = config.season_of(now)
    reset_day = start.date()
    guard_day = reset_day + timedelta(days=n)
    if calendar != start:  # délai de grâce : C_cal = debut(s − 1) déjà, aucune garde à évaluer
        return Cutoff(calendar, calendar, reset_day, guard_day)
    previous = previous_season_start(start)
    if previous_has_totals and (current_last_day is None or current_last_day < guard_day):
        return Cutoff(previous, calendar, reset_day, guard_day, REASON_FREEZE)
    if summary_guarded(season_id(previous)) and not previous_has_summary:
        return Cutoff(previous, calendar, reset_day, guard_day, REASON_SEASON_SUMMARY)
    return Cutoff(calendar, calendar, reset_day, guard_day)


def effective_cutoff(storage: Any, now: datetime) -> Cutoff:
    """Coupure effective `C` à l'instant `now` (aware), lue dans `card_daily_totals` (garde de gel)
    puis, seulement si la garde de gel est levée et que `s − 1` est soumise à la garde de bilan, dans
    `season_summary` (une lecture par clé primaire). Hors période de garde (`C_cal` ≠ début de la
    saison en cours), aucune lecture."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    start, _ = config.season_of(now)
    if config.season_purge_cutoff(now) != start:
        return resolve(now, False, None)
    previous_id = season_id(previous_season_start(start))
    has_totals = storage.card_totals_last_day(previous_id) is not None
    current_last = storage.card_totals_last_day(season_id(start)) if has_totals else None
    state = resolve(now, has_totals, current_last, previous_has_summary=True)  # garde de gel seule
    if state.deferred or not summary_guarded(previous_id):
        return state
    has_summary = storage.get_season_summary(previous_id) is not None
    return resolve(now, has_totals, current_last, previous_has_summary=has_summary)


def pending_reset_day(cutoff: Cutoff, now: datetime) -> date | None:
    """Jour du reset `d_R` dont la saison précédente n'est pas encore purgée (`C < debut(s)`), sinon
    `None`. Lu par `tracker.analyze` : tant que c'est le cas, `d_R` n'est pas figé."""
    start, _ = config.season_of(now)
    return cutoff.reset_day if cutoff.effective < start else None
