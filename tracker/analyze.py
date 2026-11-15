"""Agrégats de cartes (spec v2.5 §10 : M28–M44 ; lots L47 et L49, T29, T30, T31).

`python -m tracker.analyze --source collect --storage files|postgres [--data-dir DIR] [--root DIR] [--now ISO]`
  Collecte MVP : jour de référence `D` = dernier jour clos (M41), recalcul des lignes
  `card_daily_stats` / `card_daily_totals` des jours `D − CARD_STATS_RECOMPUTE_DAYS … D`, sauf les
  jours commencés avant la coupure effective M27 (figés). Les jours plus anciens ne sont jamais
  réécrits, sauf, tant que la saison précédente n'est pas purgée, les jours depuis le reset (garde de
  gel : `recompute_days`).
  Avec `--root`, écrit aussi le snapshot `data/snapshots/<D>.json` et les séries
  `data/site/series-<season_id>.json`, lus dans les tables et `quality_daily` (M26).

`python -m tracker.analyze --source j0 --runs DIR --raw-dir DIR [--root DIR] [--now ISO]`
  Sonde J0 (M41, mode J0, Q13) : combats lus dans les logs bruts (`demo_aggregates.load_j0`),
  jours exploitables seulement (traités comme valides), `source = "j0_probe"`, « non certifiés ».

Snapshot `card_snapshot/1` et séries `card_series/1` : docs/snapshot.schema.json, ARCHITECTURE §11.7.
Fenêtres 1, `CARD_WINDOWS_DAYS` et `season` (M35, rapport des sommes, jamais à cheval sur un reset),
deltas (M36), Wilson (M37), règles d'affichage (M38, champs `display`), références M43, écart M44,
signaux RISING / FALLING (M39, usage seul) et ANOMALY (M40). Un fichier n'est réécrit que si son
contenu change hors `computed_at`.

Logique pure (testée seule) : `compute_daily`, `daily_rows`, `check_invariants`, `reference_day`,
`recompute_days`, `j0_exploitable_days`, `wilson`, `references`, `card_reference`,
`card_window_metrics`, `window`, `card_deltas`, `trend_signal`, `anomaly_signal`, `compute_signals`,
`build_snapshot`, `build_series`, `build_j0_outputs`. Les effets (stockage, fichiers) sont dans
`run_collect`, `publish_collect`, `run_j0`, `publish` et `main`. Aucun tag de joueur n'est écrit :
les tags ne servent qu'au plafond M30, en mémoire.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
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
from tracker.season_cutoff import effective_cutoff, pending_reset_day

SOURCE_COLLECT = "collect"
SOURCE_J0 = "j0_probe"
SNAPSHOT_SCHEMA = "card_snapshot/1"  # docs/snapshot.schema.json, ARCHITECTURE §11.7
SERIES_SCHEMA = "card_series/1"
RATIO_DIGITS = 6  # arrondi des rapports publiés (déterminisme du JSON)
_EXPLOITED = (RunStatus.OK, RunStatus.DEGRADED)

# Seuils de §10 recopiés dans le snapshot (S4 les relit, ARCHITECTURE §11). `COLLECT_INTERVAL_H` :
# cadence de collecte lue par M42 et S4 dans `thresholds` (D59 (3), D67 (1)).
SNAPSHOT_THRESHOLD_KEYS = (
    "COLLECT_INTERVAL_H", "SEGMENT_BOUNDS", "RANKING_TARGET_SIZE", "DECK_SIZE",
    "PER_PLAYER_DAILY_CAP", "PER_PLAYER_DAILY_CAP_ENABLED",
    "CARD_STATS_BATTLE_TYPES", "CARD_SPLIT_VARIANTS",
    "CARD_WINRATE_EXCLUDES_MIRRORS", "CARD_WINRATE_EXCLUDES_DRAWS",
    "CARD_DAY_CLOSE_LAG_H", "J0_CARD_DAY_CLOSE_LAG_H", "CARD_STATS_RECOMPUTE_DAYS", "COLLECT_MAX_GAP_H",
    "SEASON_RESET_HOUR_UTC", "USAGE_MIN_DECKS", "WINRATE_MIN_GAMES", "WINRATE_CONFIDENT_GAMES",
    "CARD_WINDOWS_DAYS", "WINDOW_MAX_INVALID_DAYS", "CI_Z", "CARD_WR_REFERENCE", "REF_STRATUM_MIN_GAMES",
    "SIGNAL_WINDOWS_DAYS", "SIGNAL_MIN_DECKS", "SIGNAL_MIN_APPEARANCES", "SIGNAL_Z_MIN",
    "SIGNAL_MIN_ABS_DELTA", "SIGNAL_MIN_REL_DELTA", "ANOMALY_MIN_DECKS", "ANOMALY_Z_MIN",
    "ANOMALY_MIN_ABS_DELTA", "ANOMALY_MIN_REL_DELTA", "ANOMALY_NEW_CARD_MIN_APPEARANCES",
    "ANOMALY_BASELINE_DAYS", "SERIES_ROLLING_USAGE_DAYS", "SITE_STALE_AFTER_H", "SITE_SIGNALS_MAX",
    "SITE_TOP_CARDS", "SITE_DEFAULT_SEGMENT", "SITE_DEFAULT_WINDOW",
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
    if config.CARD_WR_REFERENCE != "stratified":
        raise ValueError(f"CARD_WR_REFERENCE = {config.CARD_WR_REFERENCE!r} non pris en charge (M44)")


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
    reference: date, cutoff: datetime, n: int = config.CARD_STATS_RECOMPUTE_DAYS,
    pending_reset: date | None = None,
) -> list[date]:
    """M41 : `D − n … D`, sans les jours dont 00:00 UTC est antérieur à la coupure effective M27
    (figés).

    Garde de gel (M27, D65 (1)) : `pending_reset` = jour du reset `d_R` dont la saison précédente
    n'est pas encore purgée (`season_cutoff.pending_reset_day`). Tant que c'est le cas, la fenêtre
    commence au plus tard à `d_R` : si les analyses de `D = d_R … d_R + n` ont manqué, la première
    analyse de `D > d_R + n` refait le dernier recalcul de `d_R` (et des jours suivants), sans lequel
    la garde, levée par cette analyse, figerait `d_R` incomplet ou jamais calculé."""
    first = reference - timedelta(days=n)
    if pending_reset is not None and pending_reset < first:
        first = pending_reset
    days = [first + timedelta(days=k) for k in range((reference - first).days + 1)]
    return [d for d in days if day_start(d) >= cutoff]


def j0_exploitable_days(
    run_starts: Iterable[datetime],
    max_gap_h: float = config.J0_MAX_GAP_H,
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


# ---------------------------------------------------------------------------
# Wilson, références, winrate relatif, affichage (M37, M38, M43, M44)
# ---------------------------------------------------------------------------

_EPS = 1e-12  # comparaisons de seuils sur des flottants (0,11 − 0,10 ≥ 0,01)

DISPLAY_SHOWN = "shown"
DISPLAY_LOW_CONFIDENCE = "low_confidence"
DISPLAY_HIDDEN = "hidden"
DISPLAY_INSUFFICIENT = "insufficient"

RISING, FALLING, ANOMALY = "RISING", "FALLING", "ANOMALY"
UP, DOWN = "up", "down"
WINDOW_SEASON = "season"


def _div(num: float, den: float) -> float | None:
    return num / den if den else None


def _ge(value: float, threshold: float) -> bool:
    return value >= threshold - _EPS


def wilson(k: int, n: int, z: float | None = None) -> tuple[float, float] | None:
    """M37 : intervalle de Wilson de `k` succès sur `n` essais, borné à [0, 1] ; `None` si `n = 0`."""
    if n <= 0:
        return None
    z = config.CI_Z if z is None else z
    p, z2 = k / n, z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def usage_display(decks: int) -> str:
    """M38 : usage affiché si `Σdecks ≥ USAGE_MIN_DECKS`, sinon « volume insuffisant »."""
    return DISPLAY_SHOWN if decks >= config.USAGE_MIN_DECKS else DISPLAY_INSUFFICIENT


def winrate_display(games: int) -> str:
    """M38 : winrate (et écart M44) masqué sous `WINRATE_MIN_GAMES`, « faible confiance » sous
    `WINRATE_CONFIDENT_GAMES`, affiché sans marque au-delà."""
    if games < config.WINRATE_MIN_GAMES:
        return DISPLAY_HIDDEN
    return DISPLAY_LOW_CONFIDENCE if games < config.WINRATE_CONFIDENT_GAMES else DISPLAY_SHOWN


def references(totals: dict[str, int]) -> dict[str, Any]:
    """M43 : références d'un segment sur une fenêtre (sommes de la ligne de totaux), égalités exclues,
    miroirs compris ; chacune vide si son dénominateur vaut 0, avec son `n` et son intervalle."""
    n = totals["wins"] + totals["losses"]
    n_out = totals["wins_opp_out"] + totals["losses_opp_out"]
    n_in, wins_in = n - n_out, totals["wins"] - totals["wins_opp_out"]
    return {
        "ref_wr": _div(totals["wins"], n), "ref_wr_n": n, "ref_wr_ci": wilson(totals["wins"], n),
        "ref_wr_in": _div(wins_in, n_in), "ref_wr_in_n": n_in, "ref_wr_in_ci": wilson(wins_in, n_in),
        "ref_wr_out": _div(totals["wins_opp_out"], n_out), "ref_wr_out_n": n_out,
        "ref_wr_out_ci": wilson(totals["wins_opp_out"], n_out),
        "stratified": (n_in >= config.REF_STRATUM_MIN_GAMES and n_out >= config.REF_STRATUM_MIN_GAMES),
        "display": winrate_display(n),
    }


def card_reference(g_in: int, g_out: int, ref: dict[str, Any]) -> tuple[float | None, bool]:
    """M44 : `ref_c` pondérée par les parties de la carte dans chaque strate ; repli sur `ref_wr`
    (`ref_stratified = false`) si une strate de la référence a moins de `REF_STRATUM_MIN_GAMES`
    parties. `ref_c` est vide si la carte n'a aucune partie."""
    stratified = bool(ref["stratified"])
    games = g_in + g_out
    if not games:
        return None, stratified
    if stratified:
        return (g_in * ref["ref_wr_in"] + g_out * ref["ref_wr_out"]) / games, True
    return ref["ref_wr"], False


def card_window_metrics(counts: dict[str, int], decks: int, ref: dict[str, Any]) -> dict[str, Any]:
    """M33, M37, M38, M44 : métriques d'une carte sur une fenêtre (flottants non arrondis)."""
    a = counts["appearances"]
    games = games_wr(counts)
    g_out = counts["wins_opp_out"] + counts["losses_opp_out"]
    g_in = games - g_out
    wins_in = counts["wins"] - counts["wins_opp_out"]
    winrate, winrate_ci = _div(counts["wins"], games), wilson(counts["wins"], games)
    ref_c, stratified = card_reference(g_in, g_out, ref)
    wr_rel = None if winrate is None or ref_c is None else winrate - ref_c
    return {
        **{k: counts[k] for k in STATS_COUNTS},
        "decks": decks,
        "usage": _div(a, decks), "usage_ci": wilson(a, decks),
        "games_wr": games, "winrate": winrate, "winrate_ci": winrate_ci,
        "g_in": g_in, "g_out": g_out,
        "winrate_in": _div(wins_in, g_in), "winrate_in_ci": wilson(wins_in, g_in),
        "ref_c": ref_c, "ref_stratified": stratified, "wr_rel": wr_rel,
        "wr_rel_ci": None if wr_rel is None else (winrate_ci[0] - ref_c, winrate_ci[1] - ref_c),
        "mirror_rate": _div(counts["mirror_appearances"], a),
        "evo_share": _div(counts["evo_appearances"], counts["variant_known"]),
        "hero_share": _div(counts["hero_appearances"], counts["variant_known"]),
        "display": {"usage": usage_display(decks), "winrate": winrate_display(games),
                    "winrate_in": winrate_display(g_in)},
    }


# ---------------------------------------------------------------------------
# Fenêtres (M35) et deltas (M36)
# ---------------------------------------------------------------------------

REASON_NO_QUALITY = "quality_daily absent"


def season_bounds(season_id: str) -> tuple[datetime, datetime]:
    """Saison `AAAA-MM` → `[début, début de la suivante)` (M27, M32)."""
    year, month = (int(x) for x in season_id.split("-"))
    return config.season_of(config.season_start(date(year, month, 1)))


def day_in_season(season_id: str, d: date) -> bool:
    start, end = season_bounds(season_id)
    return day_start(d) < end and day_start(d) + _DAY > start


def season_days(season_id: str, until: date) -> list[date]:
    """Jours (UTC) de la saison jusqu'à `until` inclus ; le jour partiel du reset compte pour un jour."""
    start, end = season_bounds(season_id)
    last = min(until, (end - timedelta(microseconds=1)).date())
    return [start.date() + timedelta(days=k) for k in range((last - start.date()).days + 1)]


@dataclass
class CardData:
    """Lignes quotidiennes indexées et statut des jours (M26 ou jours exploitables J0)."""

    totals: dict[TotalsKey, dict[str, int]]
    stats: dict[TotalsKey, dict[int, dict[str, int]]]
    status: dict[date, list[str]]  # [] = jour valide ; motifs sinon ; jour absent = invalide
    missing_reason: str = REASON_NO_QUALITY

    def valid(self, d: date) -> bool:
        return self.status.get(d) == []

    def reasons(self, d: date) -> list[str]:
        return self.status.get(d, [self.missing_reason])


def _as_date(value: date | str) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def card_data(
    stats: Iterable[dict[str, Any]], totals: Iterable[dict[str, Any]], status: dict[date, list[str]],
    missing_reason: str = REASON_NO_QUALITY,
) -> CardData:
    data = CardData({}, {}, dict(status), missing_reason)
    for r in totals:
        key = (r["season_id"], _as_date(r["day"]), r["segment"])
        data.totals[key] = {k: r[k] for k in TOTALS_COUNTS}
    for r in stats:
        key = (r["season_id"], _as_date(r["day"]), r["segment"])
        data.stats.setdefault(key, {})[r["card_id"]] = {k: r[k] for k in STATS_COUNTS}
    return data


@dataclass
class Window:
    season: str
    segment: int
    end: date
    length: int  # nombre de jours attendus (fenêtre `season` : jours de la saison jusqu'à `end`)
    days: list[date]  # jours de la fenêtre dans la saison
    invalid: list[date]
    used: list[date]  # jours valides sommés, avec decks > 0
    complete: bool
    totals: dict[str, int]
    cards: dict[int, dict[str, int]]


def window(data: CardData, season: str, segment: int, end: date, length: int | None) -> Window:
    """M35 : fenêtre de `length` jours finissant à `end` dans la saison `season` (`None` : fenêtre
    `season`, du début de la saison à `end`). Rapport des sommes sur les jours valides ; jamais de
    jour hors saison. Complète si ses jours sont tous dans la saison, si chaque jour valide a
    `decks > 0` et si les jours invalides sont au plus `WINDOW_MAX_INVALID_DAYS[length]`. La fenêtre
    `season` tolère tous ses jours invalides (la spec ne fixe pas de limite pour elle)."""
    if length is None:
        days = season_days(season, end)
        expected, max_invalid = len(days), None
    else:
        span = [end - timedelta(days=k) for k in range(length - 1, -1, -1)]
        days = [d for d in span if day_in_season(season, d)]
        expected, max_invalid = length, config.WINDOW_MAX_INVALID_DAYS[length]
    invalid = [d for d in days if not data.valid(d)]
    totals = dict.fromkeys(TOTALS_COUNTS, 0)
    cards: dict[int, dict[str, int]] = {}
    used: list[date] = []
    empty = False
    for d in days:
        if not data.valid(d):
            continue
        t = data.totals.get((season, d, segment))
        if t is None or t["decks"] == 0:
            empty = True
            continue
        used.append(d)
        for k in TOTALS_COUNTS:
            totals[k] += t[k]
        for card, c in data.stats.get((season, d, segment), {}).items():
            acc = cards.setdefault(card, dict.fromkeys(STATS_COUNTS, 0))
            for k in STATS_COUNTS:
                acc[k] += c[k]
    complete = (bool(days) and len(days) == expected and not empty
                and (max_invalid is None or len(invalid) <= max_invalid))
    return Window(season, segment, end, expected, days, invalid, used, complete, totals,
                  {c: cards[c] for c in sorted(cards)})


def window_cards(win: Window) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """Références M43 et métriques de chaque carte d'une fenêtre."""
    ref = references(win.totals)
    return ref, {c: card_window_metrics(counts, win.totals["decks"], ref) for c, counts in win.cards.items()}


_EMPTY_CARD = dict.fromkeys(STATS_COUNTS, 0)


def card_deltas(
    card: int, cur: Window, prev: Window, cur_m: dict[int, dict[str, Any]], prev_m: dict[int, dict[str, Any]]
) -> dict[str, float | None]:
    """M36 : deltas de la fenêtre courante contre la précédente de même longueur (adjacente, même
    saison). Vides si l'une des fenêtres est incomplète ou sous `USAGE_MIN_DECKS` ; ceux du winrate
    et de l'écart M44 demandent en plus `games_wr ≥ WINRATE_MIN_GAMES` dans les deux fenêtres."""
    out: dict[str, float | None] = dict.fromkeys(("delta", "rel_delta", "winrate_delta", "wr_rel_delta"))
    n1, n0 = cur.totals["decks"], prev.totals["decks"]
    if not (cur.complete and prev.complete) or n1 < config.USAGE_MIN_DECKS or n0 < config.USAGE_MIN_DECKS:
        return out
    c1 = cur_m.get(card) or card_window_metrics(_EMPTY_CARD, n1, references(cur.totals))
    c0 = prev_m.get(card) or card_window_metrics(_EMPTY_CARD, n0, references(prev.totals))
    out["delta"] = c1["usage"] - c0["usage"]
    out["rel_delta"] = out["delta"] / c0["usage"] if c0["usage"] else None
    if c1["games_wr"] >= config.WINRATE_MIN_GAMES and c0["games_wr"] >= config.WINRATE_MIN_GAMES:
        out["winrate_delta"] = c1["winrate"] - c0["winrate"]
        out["wr_rel_delta"] = c1["wr_rel"] - c0["wr_rel"]
    return out


# ---------------------------------------------------------------------------
# Signaux (M39, M40)
# ---------------------------------------------------------------------------


def usage_z(a0: int, n0: int, a1: int, n1: int) -> float | None:
    """M39 (4) : test de deux proportions groupé ; `None` si la variance est nulle."""
    if not n0 or not n1:
        return None
    p = (a0 + a1) / (n0 + n1)
    var = p * (1 - p) * (1 / n1 + 1 / n0)
    return None if var <= 0 else (a1 / n1 - a0 / n0) / math.sqrt(var)


def trend_signal(a0: int, n0: int, a1: int, n1: int) -> dict[str, Any] | None:
    """M39, conditions (2) à (6) (la complétude des fenêtres et la validité de `D` sont vérifiées
    par l'appelant). Rend l'enregistrement du signal ou `None`."""
    if n0 < config.SIGNAL_MIN_DECKS or n1 < config.SIGNAL_MIN_DECKS:
        return None
    if a0 + a1 < config.SIGNAL_MIN_APPEARANCES:
        return None
    z = usage_z(a0, n0, a1, n1)
    if z is None:
        return None
    if _ge(z, config.SIGNAL_Z_MIN):
        kind, direction = RISING, UP
    elif _ge(-z, config.SIGNAL_Z_MIN):
        kind, direction = FALLING, DOWN
    else:
        return None
    u0, u1 = a0 / n0, a1 / n1
    delta = u1 - u0
    if not _ge(abs(delta), config.SIGNAL_MIN_ABS_DELTA):
        return None
    rel = delta / u0 if u0 else None
    if rel is not None and not _ge(abs(rel), config.SIGNAL_MIN_REL_DELTA):
        return None
    return {"type": kind, "direction": direction, "u0": u0, "u1": u1, "delta": delta, "rel_delta": rel,
            "z": z, "a0": a0, "a1": a1, "n0": n0, "n1": n1}


def anomaly_signal(p0: float, a_d: int, n_d: int) -> dict[str, Any] | None:
    """M40, conditions (2) et (3) (validité de `D`, jour non partiel et fenêtre de référence
    complète vérifiés par l'appelant). `p0 = 0` : carte nouvelle ou revenue, `z` vide."""
    if n_d < config.ANOMALY_MIN_DECKS:
        return None
    u = a_d / n_d
    if p0 == 0:
        if a_d < config.ANOMALY_NEW_CARD_MIN_APPEARANCES:
            return None
        return {"type": ANOMALY, "direction": UP, "u0": 0.0, "u1": u, "delta": u, "rel_delta": None,
                "z": None, "a1": a_d, "n1": n_d}
    if p0 >= 1:
        return None
    z = (u - p0) / math.sqrt(p0 * (1 - p0) / n_d)
    delta = u - p0
    if not (_ge(abs(z), config.ANOMALY_Z_MIN) and _ge(abs(delta), config.ANOMALY_MIN_ABS_DELTA)
            and _ge(abs(delta) / p0, config.ANOMALY_MIN_REL_DELTA)):
        return None
    return {"type": ANOMALY, "direction": UP if delta > 0 else DOWN, "u0": p0, "u1": u, "delta": delta,
            "rel_delta": delta / p0, "z": z, "a1": a_d, "n1": n_d}


SIGNAL_CONTEXT_KEYS = ("games_wr", "wr_rel", "wr_rel_ci", "ref_c", "ref_stratified", "winrate", "winrate_ci")


def _signal_context(metrics: dict[str, Any] | None) -> dict[str, Any]:
    """M39 : écart M44 et winrate de la fenêtre, s'ils sont affichables (M38), sinon vides."""
    if metrics is None or metrics["games_wr"] < config.WINRATE_MIN_GAMES:
        return {k: (metrics["games_wr"] if metrics and k == "games_wr" else None) for k in SIGNAL_CONTEXT_KEYS}
    return {k: metrics[k] for k in SIGNAL_CONTEXT_KEYS}


def compute_signals(
    data: CardData, season: str, reference: date, bounds: Sequence[int] = config.SEGMENT_BOUNDS
) -> list[dict[str, Any]]:
    """M39, M40 : signaux du jour `D`, tous segments ; aucun si `D` est invalide. `top100_lead`
    vaut vrai pour un signal du plus petit segment sans signal de même type, même sens et même
    fenêtre pour la carte dans le plus grand segment."""
    if not data.valid(reference):
        return []
    signals: list[dict[str, Any]] = []
    partial = len(day_parts(reference)) > 1
    for bound in bounds:
        for w in config.SIGNAL_WINDOWS_DAYS:
            cur = window(data, season, bound, reference, w)
            prev = window(data, season, bound, reference - timedelta(days=w), w)
            if not (cur.complete and prev.complete):
                continue
            _, cur_m = window_cards(cur)
            for card in sorted(set(cur.cards) | set(prev.cards)):
                a1 = cur.cards.get(card, _EMPTY_CARD)["appearances"]
                a0 = prev.cards.get(card, _EMPTY_CARD)["appearances"]
                sig = trend_signal(a0, prev.totals["decks"], a1, cur.totals["decks"])
                if sig is not None:
                    signals.append({"card_id": card, "segment": bound, "window": w, **sig,
                                    **_signal_context(cur_m.get(card))})
        if partial:
            continue
        base = window(data, season, bound, reference - _DAY, config.ANOMALY_BASELINE_DAYS)
        if not base.complete or base.totals["decks"] < config.SIGNAL_MIN_DECKS:
            continue
        day = window(data, season, bound, reference, 1)
        _, day_m = window_cards(day)
        for card in sorted(set(base.cards) | set(day.cards)):
            a0 = base.cards.get(card, _EMPTY_CARD)["appearances"]
            a_d = day.cards.get(card, _EMPTY_CARD)["appearances"]
            sig = anomaly_signal(a0 / base.totals["decks"], a_d, day.totals["decks"])
            if sig is not None:
                signals.append({"card_id": card, "segment": bound, "window": 1, **sig,
                                "a0": a0, "n0": base.totals["decks"], **_signal_context(day_m.get(card))})
    small, large = min(bounds), max(bounds)
    in_large = {(s["type"], s["direction"], s["window"], s["card_id"]) for s in signals if s["segment"] == large}
    for s in signals:
        s["top100_lead"] = (s["segment"] == small and small != large
                            and (s["type"], s["direction"], s["window"], s["card_id"]) not in in_large)
    return sorted(signals, key=lambda s: (s["type"], s["segment"], s["window"], s["card_id"]))


# ---------------------------------------------------------------------------
# Snapshot `card_snapshot/1` et séries `card_series/1` (ARCHITECTURE §11.7)
# ---------------------------------------------------------------------------


def window_keys() -> list[str]:
    return [str(w) for w in (1, *config.CARD_WINDOWS_DAYS)] + [WINDOW_SEASON]


def _rounded(obj: Any) -> Any:
    """Arrondi de tous les flottants à `RATIO_DIGITS` (déterminisme), sans `-0.0`."""
    if isinstance(obj, float):
        return round(obj, RATIO_DIGITS) + 0.0
    if isinstance(obj, dict):
        return {k: _rounded(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_rounded(v) for v in obj]
    return obj


def _window_meta(win: Window) -> dict[str, Any]:
    return {"length": win.length, "start": win.days[0].isoformat() if win.days else None,
            "end": win.end.isoformat(), "complete": win.complete, "days_used": len(win.used),
            "days_invalid": [d.isoformat() for d in win.invalid]}


def _totals_out(totals: dict[str, int]) -> dict[str, Any]:
    return {**totals, "unranked_share": _div(totals["sides_unranked"], totals["decks"]),
            "capped_share": _div(totals["sides_capped"], totals["decks"] + totals["sides_capped"])}


def segment_snapshot(data: CardData, season: str, segment: int, reference: date) -> dict[str, Any]:
    """Fenêtres 1, `CARD_WINDOWS_DAYS` et `season` d'un segment : statut, totaux, références M43 et
    cartes (métriques, intervalles, écart M44, deltas M36, règles d'affichage M38)."""
    out: dict[str, Any] = {}
    for key in window_keys():
        length = None if key == WINDOW_SEASON else int(key)
        cur = window(data, season, segment, reference, length)
        ref, cur_m = window_cards(cur)
        prev = prev_m = None
        if length is not None:
            prev = window(data, season, segment, reference - timedelta(days=length), length)
            prev_m = window_cards(prev)[1]
        cards = []
        for card, m in cur_m.items():
            if m["appearances"] == 0:
                continue
            deltas = (card_deltas(card, cur, prev, cur_m, prev_m) if prev is not None
                      else dict.fromkeys(("delta", "rel_delta", "winrate_delta", "wr_rel_delta")))
            cards.append({"card_id": card, **m, **deltas})
        out[key] = {"window": _window_meta(cur), "totals": _totals_out(cur.totals), "reference": ref,
                    "cards": cards}
    return {"windows": out}


def thresholds() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in SNAPSHOT_THRESHOLD_KEYS:
        value = getattr(config, key)
        out[key] = {str(k): v for k, v in value.items()} if isinstance(value, dict) else value
    return out


def card_referential(card_ids: Iterable[int], catalog: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Référentiel du snapshot : nom, icône, rareté, coût (vides si la carte est inconnue)."""
    return {str(c): {k: catalog.get(c, {}).get(k) for k in ("name", "icon", "rarity", "elixirCost")}
            for c in sorted(card_ids)}


def build_snapshot(
    data: CardData, reference: date, *, now: datetime, source: str, certified: bool,
    last_run_at: datetime | None, git_sha: str | None, catalog: dict[int, dict[str, Any]],
    j0: dict[str, Any] | None = None, calibration_: dict[str, Any] | None = None,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """Snapshot du jour `D` (M41, schéma `card_snapshot/1`, docs/snapshot.schema.json)."""
    season = day_parts(reference)[-1][0]  # le jour du reset : la saison qui commence
    segments = {str(b): segment_snapshot(data, season, b, reference) for b in bounds}
    seen = {c["card_id"] for seg in segments.values() for w in seg["windows"].values() for c in w["cards"]}
    signals = compute_signals(data, season, reference, bounds)
    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "D": reference.isoformat(),
        "season_id": season,
        "computed_at": _iso(now),
        "source": source,
        "certified": certified,
        "last_run_at": _iso(last_run_at),
        "day_valid": data.valid(reference),
        "reasons": [] if data.valid(reference) else data.reasons(reference),
        "partial_day": len(day_parts(reference)) > 1,
        "config_hash": config.config_hash(),
        "git_sha": git_sha,
        "j0": j0,
        "thresholds": thresholds(),
        "windows": window_keys(),
        "segments": segments,
        "signals": signals,
        "cards": card_referential(seen, catalog),
        "calibration": calibration_,
    }
    return _rounded(snapshot)


def build_series(
    data: CardData, season: str, until: date, *, now: datetime, source: str, certified: bool,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """Séries d'une saison (`card_series/1`) : par jour et par segment, totaux et références M43 ;
    par carte, comptes, intervalles de Wilson quotidiens, écart M44 et usage sur
    `SERIES_ROLLING_USAGE_DAYS` jours glissants (`null` si la fenêtre est incomplète). Une ligne de
    carte existe dès que la carte apparaît le jour même ou dans la fenêtre glissante."""
    days = season_days(season, until)
    totals_out: list[dict[str, Any]] = []
    cards_out: list[dict[str, Any]] = []
    rolling_n = config.SERIES_ROLLING_USAGE_DAYS
    for d in days:
        parts = {sid: (partial, hours) for sid, partial, hours in day_parts(d)}
        for bound in bounds:
            if (season, d, bound) not in data.totals:
                continue
            day_counts = data.totals[(season, d, bound)]
            ref = references(day_counts)
            totals_out.append({"season_id": season, "day": d.isoformat(), "segment": bound,
                               "partial_day": parts[season][0], "hours": parts[season][1],
                               **_totals_out(day_counts), "reference": ref})
            rolling = window(data, season, bound, d, rolling_n)
            day_cards = data.stats.get((season, d, bound), {})
            for card in sorted(set(day_cards) | set(rolling.cards)):
                m = card_window_metrics(day_cards.get(card, _EMPTY_CARD), day_counts["decks"], ref)
                a7 = rolling.cards.get(card, _EMPTY_CARD)["appearances"]
                ok = rolling.complete
                cards_out.append({
                    "season_id": season, "day": d.isoformat(), "segment": bound, "card_id": card, **m,
                    "usage_7": _div(a7, rolling.totals["decks"]) if ok else None,
                    "usage_7_ci": wilson(a7, rolling.totals["decks"]) if ok else None,
                })
    return _rounded({
        "schema": SERIES_SCHEMA,
        "season_id": season,
        "until": until.isoformat(),
        "source": source,
        "certified": certified,
        "computed_at": _iso(now),
        "config_hash": config.config_hash(),
        "days": [{"day": d.isoformat(), "valid": data.valid(d), "reasons": [] if data.valid(d) else data.reasons(d),
                  "partial_day": len(day_parts(d)) > 1} for d in days],
        "totals": totals_out,
        "cards": cards_out,
    })


def calibration(
    stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]], battles_per_day: dict[date, int],
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """§10.9, mesures de calibration : par jour et par segment (saisons d'un même jour sommées).
    v2.5 : références M43, `unranked_share`, cartes en repli (`ref_stratified = false`) et
    distribution des écarts M44 des cartes affichables (`games_wr ≥ WINRATE_MIN_GAMES`)."""
    days: dict[str, dict[str, Any]] = {}
    tot: dict[tuple[str, int], dict[str, int]] = defaultdict(lambda: dict.fromkeys(TOTALS_COUNTS, 0))
    for r in totals:
        for k in TOTALS_COUNTS:
            tot[(_as_date(r["day"]).isoformat(), r["segment"])][k] += r[k]
    per_card: dict[tuple[str, int], dict[int, dict[str, int]]] = defaultdict(dict)
    for r in stats:
        acc = per_card[(_as_date(r["day"]).isoformat(), r["segment"])].setdefault(
            r["card_id"], dict.fromkeys(STATS_COUNTS, 0))
        for k in STATS_COUNTS:
            acc[k] += r[k]
    for (day, bound), t in sorted(tot.items()):
        cards = per_card.get((day, bound), {})
        ref = references(t)
        metrics = [card_window_metrics(c, t["decks"], ref) for c in cards.values()]
        shown = [m for m in metrics if m["games_wr"] >= config.WINRATE_MIN_GAMES]
        a = sum(c["appearances"] for c in cards.values())
        days.setdefault(day, {"battles": battles_per_day.get(date.fromisoformat(day)), "segments": {}})
        days[day]["segments"][str(bound)] = {
            **t,
            "decks_expected_max": config.PER_PLAYER_DAILY_CAP * bound,
            "capped_share": _div(t["sides_capped"], t["decks"] + t["sides_capped"]),
            "unranked_share": _div(t["sides_unranked"], t["decks"]),
            "draw_rate": _div(t["draws"], t["decks"]),
            "variant_known_share": _div(t["variant_known"], t["decks"]),
            "mirror_rate": _div(sum(c["mirror_appearances"] for c in cards.values()), a),
            "cards": len(cards),
            "cards_winrate_min_games": len(shown),
            "ref_wr": ref["ref_wr"], "ref_wr_in": ref["ref_wr_in"], "ref_wr_out": ref["ref_wr_out"],
            "ref_wr_n": ref["ref_wr_n"], "ref_wr_in_n": ref["ref_wr_in_n"], "ref_wr_out_n": ref["ref_wr_out_n"],
            "cards_ref_global": sum(1 for m in metrics if m["games_wr"] and not m["ref_stratified"]),
            "wr_rel_median": statistics.median(m["wr_rel"] for m in shown) if shown else None,
            "wr_rel_min": min((m["wr_rel"] for m in shown), default=None),
            "wr_rel_max": max((m["wr_rel"] for m in shown), default=None),
            "winrate_minus_half_median": statistics.median(m["winrate"] - 0.5 for m in shown) if shown else None,
            "cards_wr_rel_excludes_zero": sum(1 for m in shown if m["wr_rel_ci"][0] > 0 or m["wr_rel_ci"][1] < 0),
        }
    return _rounded({"winrate_min_games": config.WINRATE_MIN_GAMES, "days": days})


def dump_json(obj: Any) -> str:
    """JSON compact et déterministe (ARCHITECTURE §11.1)."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=list) + "\n"


def _without_computed_at(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _without_computed_at(v) for k, v in obj.items() if k != "computed_at"}
    if isinstance(obj, list):
        return [_without_computed_at(v) for v in obj]
    return obj


def write_json_if_changed(path: Path, obj: Any) -> bool:
    """Écrit `obj` sauf si le fichier existant lui est égal hors `computed_at` (T35 : pas de commit
    quand seules les dates de calcul changeraient). Rend `True` si le fichier est écrit."""
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            old = None
        if old is not None and _without_computed_at(old) == _without_computed_at(json.loads(dump_json(obj))):
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_json(obj), encoding="utf-8")
    return True


def publish(root: Path, snapshot: dict[str, Any], series: dict[str, dict[str, Any]]) -> list[Path]:
    """Écrit `data/snapshots/<D>.json` et `data/site/series-<saison>.json` ; rend les fichiers écrits."""
    written = []
    snap_path = root / config.DATA_SNAPSHOTS_DIR / f"{snapshot['D']}.json"
    if write_json_if_changed(snap_path, snapshot):
        written.append(snap_path)
    for season, content in sorted(series.items()):
        path = root / config.DATA_SITE_DIR / f"series-{season}.json"
        if write_json_if_changed(path, content):
            written.append(path)
    return written


def load_catalog(root: Path) -> dict[int, dict[str, Any]]:
    """`data/cards/catalog.json` (T32) → {id: name, icon, rarity, elixirCost} ; vide s'il manque."""
    path = root / config.CARDS_CATALOG_FILE
    if not path.is_file():
        return {}
    items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
    return {c["id"]: {"name": c.get("name"), "icon": (c.get("iconUrls") or {}).get("medium"),
                      "rarity": c.get("rarity"), "elixirCost": c.get("elixirCost")} for c in items}


# ---------------------------------------------------------------------------
# Effets : collecte MVP
# ---------------------------------------------------------------------------


def run_collect(
    storage: Any, now: datetime, root: Path | None = None, git_sha: str | None = None
) -> dict[str, Any]:
    """Effets (collecte MVP) : lit les passages et les combats, réécrit les jours `D − 2 … D` ;
    si `root` est donné, écrit aussi le snapshot de `D` et les séries des saisons recalculées."""
    state = effective_cutoff(storage, now)  # coupure effective C (garde de gel, M27)
    cutoff = state.effective
    runs = storage.list_runs(cutoff - _DAY, now + timedelta(microseconds=1))
    exploited = [r.started_at for r in runs if r.status in _EXPLOITED]
    reference = reference_day(exploited)
    summary: dict[str, Any] = {"reference_day": None, "days": [], "stats_rows": 0, "totals_rows": 0,
                               "written": []}
    if reference is None:
        return summary
    summary["reference_day"] = reference.isoformat()
    days = recompute_days(reference, cutoff, pending_reset=pending_reset_day(state, now))
    counts = DailyCounts()
    if days:
        battles = storage.battles_between(day_start(days[0]), day_start(days[-1]) + _DAY)
        counts = compute_daily(battles)
        stats, totals = daily_rows(counts, config.config_hash(), now)
        errors = check_invariants(stats, totals)
        if errors:
            raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
        storage.upsert_card_daily(days, stats, totals)
        summary.update(days=[d.isoformat() for d in days], stats_rows=len(stats), totals_rows=len(totals))
    if root is not None:
        written = publish_collect(storage, reference, days, counts.battles, now, root, git_sha, max(exploited))
        summary["written"] = [str(p) for p in written]
    return summary


def publish_collect(
    storage: Any, reference: date, recomputed: Sequence[date], battles_per_day: dict[date, int],
    now: datetime, root: Path, git_sha: str | None, last_run_at: datetime,
) -> list[Path]:
    """Snapshot de `D` et séries des saisons touchées par le recalcul, lus dans `card_daily_*` et
    `quality_daily` (jour sans ligne `quality_daily` : invalide)."""
    season = day_parts(reference)[-1][0]
    seasons = sorted({season} | {sid for d in recomputed for sid, _, _ in day_parts(d)})
    since = min(season_bounds(s)[0].date() for s in seasons)
    stats, totals = storage.get_card_daily(since, reference + _DAY)
    status: dict[date, list[str]] = {}
    d = since
    while d <= reference:
        q = storage.get_quality_daily(d)
        if q is not None:
            status[d] = [] if q.get("is_valid") else [str(r) for r in (q.get("reasons") or ["is_valid = false"])]
        d += _DAY
    data = card_data(stats, totals, status)
    rec = [r for r in stats if _as_date(r["day"]) in set(recomputed)]
    rec_totals = [r for r in totals if _as_date(r["day"]) in set(recomputed)]
    snapshot = build_snapshot(
        data, reference, now=now, source=SOURCE_COLLECT, certified=True, last_run_at=last_run_at,
        git_sha=git_sha, catalog=load_catalog(root),
        calibration_=calibration(rec, rec_totals, battles_per_day))
    series = {}
    for s in seasons:
        last_day = (season_bounds(s)[1] - timedelta(microseconds=1)).date()
        series[s] = build_series(data, s, min(reference, last_day), now=now, source=SOURCE_COLLECT, certified=True)
    return publish(root, snapshot, series)


# ---------------------------------------------------------------------------
# Mode J0 (T30)
# ---------------------------------------------------------------------------


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_j0_outputs(
    data: Any, now: datetime, git_sha: str | None
) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]], list[str]]:
    """Pur sur `data` (`demo_aggregates.J0Data`) : (snapshot ou `None`, séries par saison, erreurs).
    Jours exploitables (M41, mode J0) traités comme valides ; les autres jours sont invalides, avec
    le motif de leur exclusion."""
    starts = data.used_starts
    exploitable, excluded = j0_exploitable_days(starts)
    keep = set(exploitable)
    counts = compute_daily(b for b in data.battles if b.battle_time.date() in keep)
    counts.battles = {d: n for d, n in counts.battles.items() if d in keep}
    stats, totals = daily_rows(counts, config.config_hash(), now)
    errors = check_invariants(stats, totals)
    if not exploitable:
        return None, {}, errors
    reference = exploitable[-1]
    status = {date.fromisoformat(k): [v] for k, v in excluded.items()}
    status.update({d: [] for d in exploitable})
    cdata = card_data(stats, totals, status, missing_reason="hors de la période de la sonde")
    j0 = {
        "first_run_at": _iso(min(starts)),
        "last_run_at": _iso(max(starts)),
        "days_exploitable": [d.isoformat() for d in exploitable],
        "days_excluded": excluded,
        "runs_used": len(data.used),
        "runs_skipped": data.skipped,
        "observations_retained": data.observed,
        "battles_unique": len(data.battles),
    }
    snapshot = build_snapshot(
        cdata, reference, now=now, source=SOURCE_J0, certified=False, last_run_at=max(starts),
        git_sha=git_sha, catalog=data.catalog, j0=j0,
        calibration_=calibration(stats, totals, counts.battles))
    series = {}
    for season in sorted({r["season_id"] for r in totals}):
        last_day = (season_bounds(season)[1] - timedelta(microseconds=1)).date()
        series[season] = build_series(cdata, season, min(reference, last_day), now=now, source=SOURCE_J0,
                                      certified=False)
    return snapshot, series, errors


def run_j0(runs_dir: Path, raw_dir: Path | None, root: Path, now: datetime, git_sha: str | None) -> int:
    from tracker.demo_aggregates import load_j0

    data = load_j0(runs_dir, raw_dir)
    snapshot, series, errors = build_j0_outputs(data, now, git_sha)
    if errors:
        raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
    if snapshot is None:
        cli.gh_error("tracker.analyze --source j0 : aucun jour exploitable (M41)")
        return 1
    publish(root, snapshot, series)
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
    parser.add_argument("--root", help="racine où écrire data/snapshots et data/site (mode j0 : défaut .) ; "
                        "en mode collect, sans --root, seules les tables sont écrites")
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
            return run_j0(Path(args.runs), Path(args.raw_dir) if args.raw_dir else None,
                          Path(args.root or "."), current, args.git_sha)
        from tracker.storage import open_storage

        storage = open_storage(args.storage, args.data_dir)
        try:
            summary = run_collect(storage, current, Path(args.root) if args.root else None, args.git_sha)
        finally:
            storage.close()
        if summary["reference_day"] is None:
            cli.gh_warning("tracker.analyze : aucun passage ok/degraded, aucun jour clos (M41)")
        print(f"analyze : D = {summary['reference_day']} ; jours recalculés {summary['days']} ; "
              f"{summary['stats_rows']} lignes cartes, {summary['totals_rows']} lignes de totaux ; "
              f"fichiers écrits : {len(summary['written'])}")
    except Exception as exc:  # noqa: BLE001 - échec du calcul : seul cas de code non nul
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.analyze : échec du calcul ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
