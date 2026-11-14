"""Agrégats de cartes quotidiens (spec v2.5 §10 : M28–M34, M41 ; lots L47, T29 et T30).

`python -m tracker.analyze --source collect --storage files|postgres [--data-dir DIR] [--now ISO]`
  Collecte MVP : jour de référence `D` = dernier jour clos (M41), recalcul des lignes
  `card_daily_stats` / `card_daily_totals` des jours `D − CARD_STATS_RECOMPUTE_DAYS … D`, sauf les
  jours commencés avant la coupure M27 (figés). Les jours plus anciens ne sont jamais réécrits.

`python -m tracker.analyze --source j0 --runs DIR --raw-dir DIR [--root DIR] [--now ISO]`
  Sonde J0 (M41, mode J0, Q13) : combats lus dans les logs bruts (`demo_aggregates.load_j0`),
  jours exploitables seulement, `source = "j0_probe"`, jours « non certifiés ». Écrit le snapshot
  `data/snapshots/<D>.json` et les séries `data/site/series-<season_id>.json`.

Ce module ne calcule que les comptes et les métriques quotidiennes de M33. Fenêtres, deltas,
Wilson, références M43, winrate relatif M44 et signaux relèvent de T31 : le snapshot écrit ici a
un schéma **provisoire** (`SNAPSHOT_SCHEMA`), que T31 complétera (fenêtres 3, 7, 14 et `season`).

Logique pure (testée seule) : `compute_daily`, `daily_rows`, `check_invariants`, `reference_day`,
`recompute_days`, `j0_exploitable_days`, `build_j0_outputs`. Les effets (stockage, fichiers) sont
dans `run_collect`, `run_j0` et `main`. Aucun tag de joueur n'est écrit : les tags ne servent qu'au
plafond M30, en mémoire.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from tracker import cli, config
from tracker.models import BattleRow, RunStatus
from tracker.normalize import VARIANT_EVOLUTION, VARIANT_HERO, unpack_variants

SOURCE_COLLECT = "collect"
SOURCE_J0 = "j0_probe"
SNAPSHOT_SCHEMA = "card_snapshot/0"  # provisoire : schéma définitif en T31 (docs/snapshot.schema.json)
SERIES_SCHEMA = "card_series/0"  # provisoire : Wilson quotidien et usage 7 j ajoutés en T31
RATIO_DIGITS = 6  # arrondi des rapports publiés (déterminisme du JSON)
_EXPLOITED = (RunStatus.OK, RunStatus.DEGRADED)

# Seuils de §10 recopiés dans le snapshot (S4 les relit, ARCHITECTURE §11) ; T31 ajoute M35–M44.
SNAPSHOT_THRESHOLD_KEYS = (
    "SEGMENT_BOUNDS", "RANKING_TARGET_SIZE", "DECK_SIZE",
    "PER_PLAYER_DAILY_CAP", "PER_PLAYER_DAILY_CAP_ENABLED",
    "CARD_STATS_BATTLE_TYPES", "CARD_SPLIT_VARIANTS",
    "CARD_WINRATE_EXCLUDES_MIRRORS", "CARD_WINRATE_EXCLUDES_DRAWS",
    "CARD_DAY_CLOSE_LAG_H", "J0_CARD_DAY_CLOSE_LAG_H", "CARD_STATS_RECOMPUTE_DAYS", "COLLECT_MAX_GAP_H",
    "SEASON_RESET_HOUR_UTC", "USAGE_MIN_DECKS", "WINRATE_MIN_GAMES", "WINRATE_CONFIDENT_GAMES",
)

STATS_COUNTS = ("appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out",
                "losses_opp_out", "evo_appearances", "hero_appearances", "variant_known")
TOTALS_COUNTS = ("decks", "sides_capped", "sides_unranked", "wins", "losses", "draws", "wins_opp_out",
                 "losses_opp_out", "variant_known")

_DAY = timedelta(days=1)


def check_supported_config() -> None:
    """Variantes séparées et miroirs dans le winrate ne sont pas pris en charge en v1 (M31, M34) :
    les comptes ne gardent ni les variantes séparées ni le résultat des miroirs."""
    if config.CARD_SPLIT_VARIANTS:
        raise ValueError("CARD_SPLIT_VARIANTS = True non pris en charge (M31 : variantes fusionnées en v1)")
    if not config.CARD_WINRATE_EXCLUDES_MIRRORS:
        raise ValueError("CARD_WINRATE_EXCLUDES_MIRRORS = False non pris en charge (M34)")


# ---------------------------------------------------------------------------
# Jours et saisons (M32)
# ---------------------------------------------------------------------------


def day_start(d: date) -> datetime:
    return datetime.combine(d, time(0), tzinfo=timezone.utc)


def season_id_of(t: datetime) -> str:
    """M32 : `AAAA-MM` d'après le mois du début de la saison qui contient `t`."""
    return config.season_of(t)[0].strftime("%Y-%m")


def day_parts(d: date) -> list[tuple[str, bool, int]]:
    """M32 : `(season_id, partial_day, hours)` des lignes du jour `d` (deux le jour du reset)."""
    start, end = day_start(d), day_start(d) + _DAY
    _, season_end = config.season_of(start)
    if season_end >= end:
        return [(season_id_of(start), False, 24)]
    before = int((season_end - start).total_seconds() // 3600)
    return [(season_id_of(start), True, before), (season_id_of(season_end), True, 24 - before)]


# ---------------------------------------------------------------------------
# Côtés comptés (M28–M30)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Side:
    battle_id: int
    battle_time: datetime
    tag: str  # plafond M30 seulement, jamais publié
    rank: int | None
    deck: tuple[int, ...]
    variants: int | None
    opp_rank: int | None
    opp_deck: tuple[int, ...]
    outcome: int  # 1 victoire, -1 défaite, 0 égalité


def sides_of(row: BattleRow) -> tuple[Side, Side]:
    result_a = 0 if row.winner == 0 else (1 if row.winner == 1 else -1)
    return (
        Side(row.battle_id, row.battle_time, row.tag_a, row.rank_a, tuple(row.deck_a), row.variants_a,
             row.rank_b, tuple(row.deck_b), result_a),
        Side(row.battle_id, row.battle_time, row.tag_b, row.rank_b, tuple(row.deck_b), row.variants_b,
             row.rank_a, tuple(row.deck_a), -result_a),
    )


def is_ranked(rank: int | None) -> bool:
    """M28 (1) : rang stocké renseigné et ≤ RANKING_TARGET_SIZE."""
    return rank is not None and 0 < rank <= config.RANKING_TARGET_SIZE


def in_segment(rank: int | None, bound: int) -> bool:
    """M29, M33 : rang stocké ≤ S (un rang vide est hors de tout segment)."""
    return rank is not None and 0 < rank <= bound


def apply_cap(sides: Iterable[Side], cap: int, enabled: bool) -> tuple[list[Side], list[Side]]:
    """M30 : par joueur classé et par jour UTC, les `cap` côtés les plus récents (`battle_time`
    décroissant, puis `battle_id` croissant) sont comptés, les autres écartés. Rend (comptés, écartés)."""
    by_player: dict[tuple[str, date], list[Side]] = defaultdict(list)
    for side in sides:
        if is_ranked(side.rank):
            by_player[(side.tag, side.battle_time.date())].append(side)
    counted: list[Side] = []
    capped: list[Side] = []
    for key in sorted(by_player):
        ordered = sorted(by_player[key], key=lambda s: (-s.battle_time.timestamp(), s.battle_id))
        if enabled:
            counted.extend(ordered[:cap])
            capped.extend(ordered[cap:])
        else:
            counted.extend(ordered)
    return counted, capped


# ---------------------------------------------------------------------------
# Comptes quotidiens (M31, M33, M34)
# ---------------------------------------------------------------------------

StatsKey = tuple[str, date, int, int]  # (season_id, day, segment, card_id)
TotalsKey = tuple[str, date, int]  # (season_id, day, segment)


@dataclass
class DailyCounts:
    stats: dict[StatsKey, dict[str, int]] = field(default_factory=dict)
    totals: dict[TotalsKey, dict[str, int]] = field(default_factory=dict)
    battles: dict[date, int] = field(default_factory=dict)  # combats retenus par jour (calibration)


def compute_daily(
    battles: Iterable[BattleRow],
    *,
    cap: int = config.PER_PLAYER_DAILY_CAP,
    cap_enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED,
    battle_types: Sequence[str] = config.CARD_STATS_BATTLE_TYPES,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> DailyCounts:
    """M28–M34 : combats dédupliqués → comptes par (saison, jour, segment[, carte]).

    Une ligne de totaux existe pour chaque segment de chaque (saison, jour) ayant au moins un combat
    retenu, même à `decks = 0`. Une carte sans apparition n'a pas de ligne."""
    check_supported_config()
    out = DailyCounts()
    sides: list[Side] = []
    for row in battles:
        if row.battle_type not in battle_types:
            continue
        day = row.battle_time.date()
        out.battles[day] = out.battles.get(day, 0) + 1
        season = season_id_of(row.battle_time)
        for bound in bounds:
            out.totals.setdefault((season, day, bound), dict.fromkeys(TOTALS_COUNTS, 0))
        sides.extend(sides_of(row))
    counted, capped = apply_cap(sides, cap, cap_enabled)
    for side in capped:
        season, day = season_id_of(side.battle_time), side.battle_time.date()
        for bound in bounds:
            if in_segment(side.rank, bound):
                out.totals[(season, day, bound)]["sides_capped"] += 1
    for side in counted:
        season, day = season_id_of(side.battle_time), side.battle_time.date()
        variants = None if side.variants is None else unpack_variants(side.variants, len(side.deck))
        opp_cards = set(side.opp_deck)
        result = "wins" if side.outcome > 0 else ("losses" if side.outcome < 0 else "draws")
        for bound in bounds:
            if not in_segment(side.rank, bound):
                continue
            opp_out = not in_segment(side.opp_rank, bound)  # M33 v2.5 : strate d'adversaire
            tot = out.totals[(season, day, bound)]
            tot["decks"] += 1
            tot[result] += 1
            if opp_out:
                tot["sides_unranked"] += 1
                if result != "draws":
                    tot[f"{result}_opp_out"] += 1
            if variants is not None:
                tot["variant_known"] += 1
            for index, card in enumerate(side.deck):
                c = out.stats.setdefault((season, day, bound, card), dict.fromkeys(STATS_COUNTS, 0))
                c["appearances"] += 1
                if card in opp_cards:
                    c["mirror_appearances"] += 1
                else:
                    c[result] += 1
                    if opp_out and result != "draws":
                        c[f"{result}_opp_out"] += 1
                if variants is not None:
                    c["variant_known"] += 1
                    if variants[index] == VARIANT_EVOLUTION:
                        c["evo_appearances"] += 1
                    elif variants[index] == VARIANT_HERO:
                        c["hero_appearances"] += 1
    return out


def daily_rows(
    counts: DailyCounts, config_hash: str, computed_at: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Lignes `card_daily_stats` et `card_daily_totals` (colonnes de la migration), triées par clé."""
    parts = {}
    for season, day, _ in counts.totals:
        if (season, day) not in parts:
            parts[(season, day)] = {sid: (partial, hours) for sid, partial, hours in day_parts(day)}[season]

    def meta(season: str, day: date) -> dict[str, Any]:
        partial, hours = parts[(season, day)]
        return {"partial_day": partial, "hours": hours, "config_hash": config_hash, "computed_at": computed_at}

    stats = [
        {"season_id": s, "day": d, "segment": b, "card_id": c, **counts.stats[(s, d, b, c)], **meta(s, d)}
        for s, d, b, c in sorted(counts.stats)
    ]
    totals = [
        {"season_id": s, "day": d, "segment": b, **counts.totals[(s, d, b)], **meta(s, d)}
        for s, d, b in sorted(counts.totals)
    ]
    return stats, totals


def check_invariants(
    stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]],
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> list[str]:
    """M33 (v2.5) : invariants des lignes ; rend la liste des violations (vide si tout tient)."""
    errors: list[str] = []
    sum_a: dict[tuple[Any, Any, Any], int] = defaultdict(int)
    for r in stats:
        key = (r["season_id"], r["day"], r["segment"], r["card_id"])
        if r["wins"] + r["losses"] + r["draws"] + r["mirror_appearances"] != r["appearances"]:
            errors.append(f"{key} : wins + losses + draws + Mi ≠ A")
        if r["wins_opp_out"] > r["wins"] or r["losses_opp_out"] > r["losses"]:
            errors.append(f"{key} : *_opp_out > wins/losses")
        if not r["evo_appearances"] + r["hero_appearances"] <= r["variant_known"] <= r["appearances"]:
            errors.append(f"{key} : variantes incohérentes")
        sum_a[key[:3]] += r["appearances"]
    by_key = {(r["season_id"], r["day"], r["segment"]): r for r in totals}
    for key, r in by_key.items():
        if r["wins"] + r["losses"] + r["draws"] != r["decks"]:
            errors.append(f"{key} : wins + losses + draws ≠ decks")
        if r["sides_unranked"] > r["decks"] or r["wins_opp_out"] + r["losses_opp_out"] > r["sides_unranked"]:
            errors.append(f"{key} : sides_unranked incohérent")
        if sum_a.get(key, 0) != config.DECK_SIZE * r["decks"]:
            errors.append(f"{key} : Σ A ≠ {config.DECK_SIZE} × decks")
    for key in sum_a:
        if key not in by_key:
            errors.append(f"{key} : lignes de cartes sans ligne de totaux")
    a_by_card = {(r["season_id"], r["day"], r["segment"], r["card_id"]): r["appearances"] for r in stats}
    ordered = sorted(bounds)
    for (season, day, bound), r in by_key.items():
        for larger in ordered[ordered.index(bound) + 1:]:
            big = by_key.get((season, day, larger))
            if big is None or big["decks"] < r["decks"]:
                errors.append(f"{(season, day, bound)} : decks non emboîtés avec {larger}")
    for (season, day, bound, card), a in a_by_card.items():
        for larger in ordered[ordered.index(bound) + 1:]:
            if a_by_card.get((season, day, larger, card), 0) < a:
                errors.append(f"{(season, day, bound, card)} : A non emboîté avec {larger}")
    return errors


# ---------------------------------------------------------------------------
# Métriques quotidiennes de M33 (lecture d'une ligne)
# ---------------------------------------------------------------------------


def _ratio(num: int | float, den: int | float) -> float | None:
    return round(num / den, RATIO_DIGITS) if den else None


def games_wr(row: dict[str, Any]) -> int:
    """M33, M34 : `wins + losses` (égalités ajoutées seulement si CARD_WINRATE_EXCLUDES_DRAWS = False)."""
    return row["wins"] + row["losses"] + (0 if config.CARD_WINRATE_EXCLUDES_DRAWS else row["draws"])


def card_metrics(row: dict[str, Any], decks: int) -> dict[str, Any]:
    """M31, M33 : comptes d'une carte et ses taux du jour (vides si le dénominateur vaut 0)."""
    games = games_wr(row)
    out = {k: row[k] for k in ("card_id", *STATS_COUNTS)}
    out.update(
        decks=decks,
        usage=_ratio(row["appearances"], decks),
        games_wr=games,
        winrate=_ratio(row["wins"], games),
        mirror_rate=_ratio(row["mirror_appearances"], row["appearances"]),
        evo_share=_ratio(row["evo_appearances"], row["variant_known"]),
        hero_share=_ratio(row["hero_appearances"], row["variant_known"]),
    )
    return out


def totals_metrics(row: dict[str, Any]) -> dict[str, Any]:
    out = {k: row[k] for k in TOTALS_COUNTS}
    out["unranked_share"] = _ratio(row["sides_unranked"], row["decks"])  # M33 v2.5
    out.update(partial_day=row["partial_day"], hours=row["hours"])
    return out


# ---------------------------------------------------------------------------
# Jour clos, recalcul et gel (M41)
# ---------------------------------------------------------------------------


def reference_day(run_starts: Iterable[datetime], lag_h: float = config.CARD_DAY_CLOSE_LAG_H) -> date | None:
    """M41 : `d` est clos s'il existe un passage `ok`/`degraded` démarré à `d + 1` 00:00 + `lag_h`
    ou plus tard ; `D` = dernier jour clos (`None` sans passage)."""
    starts = list(run_starts)
    if not starts:
        return None
    return (max(starts) - timedelta(hours=lag_h)).astimezone(timezone.utc).date() - _DAY


def recompute_days(
    reference: date, cutoff: datetime, n: int = config.CARD_STATS_RECOMPUTE_DAYS
) -> list[date]:
    """M41 : `D − n … D`, sans les jours dont 00:00 UTC est antérieur à la coupure M27 (figés)."""
    days = [reference - timedelta(days=k) for k in range(n, -1, -1)]
    return [d for d in days if day_start(d) >= cutoff]


def j0_exploitable_days(
    run_starts: Iterable[datetime],
    max_gap_h: float = config.COLLECT_MAX_GAP_H,
    lag_h: float = config.J0_CARD_DAY_CLOSE_LAG_H,
) -> tuple[list[date], dict[str, str]]:
    """M41, mode J0 : jour `d` exploitable si un passage a démarré à `d` 00:00 ou avant et un autre à
    `d + 1` 00:00 + `lag_h` ou après, et si chaque intervalle entre passages consécutifs qui
    recouvre `[d 00:00, d + 1 00:00]` est ≤ `max_gap_h`. Rend (jours exploitables, {jour: motif})."""
    starts = sorted(run_starts)
    if not starts:
        return [], {}
    max_gap = timedelta(hours=max_gap_h)
    exploitable: list[date] = []
    excluded: dict[str, str] = {}
    day = starts[0].date()
    while day <= starts[-1].date():
        lo, hi = day_start(day), day_start(day) + _DAY
        gaps = [b - a for a, b in zip(starts, starts[1:]) if a < hi and b > lo]
        if starts[0] > lo:
            excluded[day.isoformat()] = "début de la sonde après 00:00"
        elif not any(t >= hi + timedelta(hours=lag_h) for t in starts):
            excluded[day.isoformat()] = "jour non clos (aucun passage après le lendemain 01:00)"
        elif gaps and max(gaps) > max_gap:
            hours = max(gaps).total_seconds() / 3600
            excluded[day.isoformat()] = f"écart de {hours:.2f} h entre passages > {max_gap_h:g} h"
        else:
            exploitable.append(day)
        day += _DAY
    return exploitable, excluded


def run_collect(storage: Any, now: datetime) -> dict[str, Any]:
    """Effets (collecte MVP) : lit les passages et les combats, réécrit les jours `D − 2 … D`."""
    cutoff = config.season_purge_cutoff(now)
    runs = storage.list_runs(cutoff - _DAY, now + timedelta(microseconds=1))
    reference = reference_day(r.started_at for r in runs if r.status in _EXPLOITED)
    if reference is None:
        return {"reference_day": None, "days": [], "stats_rows": 0, "totals_rows": 0}
    days = recompute_days(reference, cutoff)
    if not days:
        return {"reference_day": reference.isoformat(), "days": [], "stats_rows": 0, "totals_rows": 0}
    battles = storage.battles_between(day_start(days[0]), day_start(days[-1]) + _DAY)
    stats, totals = daily_rows(compute_daily(battles), config.config_hash(), now)
    errors = check_invariants(stats, totals)
    if errors:
        raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
    storage.upsert_card_daily(days, stats, totals)
    return {"reference_day": reference.isoformat(), "days": [d.isoformat() for d in days],
            "stats_rows": len(stats), "totals_rows": len(totals)}


# ---------------------------------------------------------------------------
# Mode J0 : snapshot et séries (T30)
# ---------------------------------------------------------------------------


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _jsonable(row: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, value in row.items():
        if isinstance(value, datetime):
            value = _iso(value)
        elif isinstance(value, date):
            value = value.isoformat()
        out[key] = value
    return out


def calibration(
    stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]], battles_per_day: dict[date, int],
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """§10.9, mesures J0 : par jour et par segment (saisons d'un même jour sommées). Les références
    M43 se déduisent des comptes `wins`, `losses`, `*_opp_out` (calcul en T31)."""
    days: dict[str, dict[str, Any]] = {}
    tot: dict[tuple[str, int], dict[str, int]] = defaultdict(lambda: dict.fromkeys(TOTALS_COUNTS, 0))
    for r in totals:
        for k in TOTALS_COUNTS:
            tot[(r["day"].isoformat(), r["segment"])][k] += r[k]
    per_card: dict[tuple[str, int, int], dict[str, int]] = defaultdict(lambda: dict.fromkeys(STATS_COUNTS, 0))
    for r in stats:
        for k in STATS_COUNTS:
            per_card[(r["day"].isoformat(), r["segment"], r["card_id"])][k] += r[k]
    for (day, bound), t in sorted(tot.items()):
        cards = [c for (d, b, _), c in per_card.items() if d == day and b == bound]
        a = sum(c["appearances"] for c in cards)
        days.setdefault(day, {"battles": battles_per_day.get(date.fromisoformat(day), 0), "segments": {}})
        days[day]["segments"][str(bound)] = {
            **t,
            "decks_expected_max": config.PER_PLAYER_DAILY_CAP * bound,
            "capped_share": _ratio(t["sides_capped"], t["decks"] + t["sides_capped"]),
            "unranked_share": _ratio(t["sides_unranked"], t["decks"]),
            "draw_rate": _ratio(t["draws"], t["decks"]),
            "variant_known_share": _ratio(t["variant_known"], t["decks"]),
            "mirror_rate": _ratio(sum(c["mirror_appearances"] for c in cards), a),
            "cards": len(cards),
            "cards_winrate_min_games": sum(1 for c in cards if games_wr(c) >= config.WINRATE_MIN_GAMES),
        }
    return {"winrate_min_games": config.WINRATE_MIN_GAMES, "days": days}


def build_j0_outputs(
    data: Any, now: datetime, git_sha: str | None
) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]], list[str]]:
    """Pur sur `data` (`demo_aggregates.J0Data`) : (snapshot ou `None`, séries par saison, erreurs)."""
    starts = data.used_starts
    exploitable, excluded = j0_exploitable_days(starts)
    keep = set(exploitable)
    counts = compute_daily(b for b in data.battles if b.battle_time.date() in keep)
    counts.battles = {d: n for d, n in counts.battles.items() if d in keep}
    stats, totals = daily_rows(counts, config.config_hash(), now)
    errors = check_invariants(stats, totals)
    series: dict[str, dict[str, Any]] = {}
    for season in sorted({r["season_id"] for r in totals}):
        series[season] = {
            "schema": SERIES_SCHEMA, "provisional": True, "season_id": season, "source": SOURCE_J0,
            "certified": False, "computed_at": _iso(now),
            "totals": [_jsonable(r) for r in totals if r["season_id"] == season],
            "cards": [_jsonable(r) for r in stats if r["season_id"] == season],
        }
    if not exploitable:
        return None, series, errors
    reference = exploitable[-1]
    season = day_parts(reference)[-1][0]  # le jour du reset, la saison qui commence
    segments: dict[str, Any] = {}
    for bound in config.SEGMENT_BOUNDS:
        t = next(r for r in totals if (r["season_id"], r["day"], r["segment"]) == (season, reference, bound))
        cards = [card_metrics(r, t["decks"]) for r in stats
                 if (r["season_id"], r["day"], r["segment"]) == (season, reference, bound)]
        segments[str(bound)] = {"windows": {"1": {"totals": totals_metrics(t), "cards": cards}}}
    seen_cards = sorted({r["card_id"] for r in stats})
    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "provisional": True,
        "D": reference.isoformat(),
        "season_id": season,
        "computed_at": _iso(now),
        "source": SOURCE_J0,
        "certified": False,
        "last_run_at": _iso(max(starts)),
        "day_valid": True,
        "reasons": [],
        "config_hash": config.config_hash(),
        "git_sha": git_sha,
        "j0": {
            "first_run_at": _iso(min(starts)),
            "last_run_at": _iso(max(starts)),
            "days_exploitable": [d.isoformat() for d in exploitable],
            "days_excluded": excluded,
            "runs_used": len(data.used),
            "runs_skipped": data.skipped,
            "observations_retained": data.observed,
            "battles_unique": len(data.battles),
        },
        "thresholds": {k: getattr(config, k) for k in SNAPSHOT_THRESHOLD_KEYS},
        "segments": segments,
        "signals": [],
        "cards": {str(c): {k: data.catalog.get(c, {}).get(k) for k in ("name", "icon", "rarity", "elixirCost")}
                  for c in seen_cards},
        "calibration": calibration(stats, totals, counts.battles),
    }
    return snapshot, series, errors


def dump_json(obj: Any) -> str:
    """JSON compact et déterministe (ARCHITECTURE §11.1)."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=list) + "\n"


def run_j0(runs_dir: Path, raw_dir: Path | None, root: Path, now: datetime, git_sha: str | None) -> int:
    from tracker.demo_aggregates import load_j0

    data = load_j0(runs_dir, raw_dir)
    snapshot, series, errors = build_j0_outputs(data, now, git_sha)
    if errors:
        raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
    if snapshot is None:
        cli.gh_error("tracker.analyze --source j0 : aucun jour exploitable (M41)")
        return 1
    snap_dir, site_dir = root / config.DATA_SNAPSHOTS_DIR, root / config.DATA_SITE_DIR
    snap_dir.mkdir(parents=True, exist_ok=True)
    site_dir.mkdir(parents=True, exist_ok=True)
    (snap_dir / f"{snapshot['D']}.json").write_text(dump_json(snapshot), encoding="utf-8")
    for season, content in series.items():
        (site_dir / f"series-{season}.json").write_text(dump_json(content), encoding="utf-8")
    j0 = snapshot["j0"]
    print(f"analyze j0 : D = {snapshot['D']} ; jours exploitables {', '.join(j0['days_exploitable'])} ; "
          f"exclus {j0['days_excluded']} ; {j0['battles_unique']} combats, {j0['runs_used']} passages")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_now(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("--now doit porter un fuseau (ex. 2026-11-16T04:00:00Z)")
    return t.astimezone(timezone.utc)


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = cli.base_parser("tracker.analyze", "Agrégats de cartes quotidiens (M28–M34, M41).")
    parser.add_argument("--source", choices=["collect", "j0"], default="collect")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--runs", help="mode j0 : dossier runs/ de la branche j0-results")
    parser.add_argument("--raw-dir", help="mode j0 : assets raw-<clé>.jsonl.gz de la release j0-probe")
    parser.add_argument("--root", default=".", help="mode j0 : racine où écrire data/snapshots et data/site")
    parser.add_argument("--git-sha", default=os.environ.get("GITHUB_SHA"), help="commit du code (snapshot)")
    parser.add_argument("--now", help="instant de calcul ISO 8601 (défaut : maintenant)")
    args = parser.parse_args(argv)
    if args.check:
        check_supported_config()
        return cli.run_check(parser.prog)
    try:
        current = now or _parse_now(args.now)
    except ValueError as exc:
        parser.error(str(exc))
    if args.source == "j0":
        if not args.runs:
            parser.error("--source j0 exige --runs")
    elif args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    try:
        if args.source == "j0":
            return run_j0(Path(args.runs), Path(args.raw_dir) if args.raw_dir else None, Path(args.root),
                          current, args.git_sha)
        from tracker.storage import open_storage

        storage = open_storage(args.storage, args.data_dir)
        try:
            summary = run_collect(storage, current)
        finally:
            storage.close()
        if summary["reference_day"] is None:
            cli.gh_warning("tracker.analyze : aucun passage ok/degraded, aucun jour clos (M41)")
        print(f"analyze : D = {summary['reference_day']} ; jours recalculés {summary['days']} ; "
              f"{summary['stats_rows']} lignes cartes, {summary['totals_rows']} lignes de totaux")
    except Exception as exc:  # noqa: BLE001 - échec du calcul : seul cas de code non nul
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.analyze : échec du calcul ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
