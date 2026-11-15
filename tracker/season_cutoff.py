"""Coupure effective de conservation `C` (M27, garde de gel v2.6, D65 (1)).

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


def season_id(start: datetime) -> str:
    """`AAAA-MM` d'une saison d'après son début (même forme que `analyze.season_id_of`, M32)."""
    return start.astimezone(timezone.utc).strftime("%Y-%m")


def previous_season_start(start: datetime) -> datetime:
    """Début de la saison qui précède celle qui commence à `start`."""
    return config.season_of(start - timedelta(microseconds=1))[0]


@dataclass(frozen=True)
class Cutoff:
    effective: datetime  # C
    calendar: datetime  # C_cal = config.season_purge_cutoff(now)
    reset_day: date  # d_R de la saison qui contient `now`
    guard_day: date  # d_R + CARD_STATS_RECOMPUTE_DAYS : jour de référence qui lève la garde

    @property
    def deferred(self) -> bool:
        """Vrai si la garde de gel diffère la purge (`C ≠ C_cal`)."""
        return self.effective != self.calendar

    def iso(self) -> str:
        return self.effective.astimezone(timezone.utc).strftime(_TIME_FORMAT)

    def calendar_iso(self) -> str:
        return self.calendar.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def resolve(now: datetime, previous_has_totals: bool, current_last_day: date | None,
            n: int = config.CARD_STATS_RECOMPUTE_DAYS) -> Cutoff:
    """Partie pure : `previous_has_totals` = `card_daily_totals` a au moins une ligne de la saison
    `s − 1` ; `current_last_day` = dernier jour des lignes de la saison `s` (`None` sans ligne)."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    calendar = config.season_purge_cutoff(now)
    start, _ = config.season_of(now)
    reset_day = start.date()
    guard_day = reset_day + timedelta(days=n)
    effective = calendar
    if calendar == start and previous_has_totals and (current_last_day is None or current_last_day < guard_day):
        effective = previous_season_start(start)
    return Cutoff(effective, calendar, reset_day, guard_day)


def effective_cutoff(storage: Any, now: datetime) -> Cutoff:
    """Coupure effective `C` à l'instant `now` (aware), lue dans `card_daily_totals` du stockage.
    Hors période de garde (`C_cal` ≠ début de la saison en cours), aucune lecture."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    start, _ = config.season_of(now)
    if config.season_purge_cutoff(now) != start:
        return resolve(now, False, None)
    previous = storage.card_totals_last_day(season_id(previous_season_start(start)))
    if previous is None:
        return resolve(now, False, None)
    return resolve(now, True, storage.card_totals_last_day(season_id(start)))


def pending_reset_day(cutoff: Cutoff, now: datetime) -> date | None:
    """Jour du reset `d_R` dont la saison précédente n'est pas encore purgée (`C < debut(s)`), sinon
    `None`. Lu par `tracker.analyze` : tant que c'est le cas, `d_R` n'est pas figé."""
    start, _ = config.season_of(now)
    return cutoff.reset_day if cutoff.effective < start else None
