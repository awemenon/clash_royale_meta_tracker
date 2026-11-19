"""Agrégats de cartes (spec v2.13 §10 : M28–M46 ; lots L47, L49, L92 ; T29–T31, T50–T53).

`python -m tracker.analyze --source collect --storage files|postgres [--data-dir DIR] [--root DIR] [--now ISO]
[--dry-run]`
  Collecte MVP : jour de référence `D` = dernier jour clos (M41), recalcul des lignes
  `card_daily_stats` / `card_daily_totals` des jours `D − CARD_STATS_RECOMPUTE_DAYS … D`, sauf les
  jours commencés avant la coupure effective M27 (figés). Les jours plus anciens ne sont jamais
  réécrits, sauf, tant que la saison précédente n'est pas purgée, les jours depuis le reset (garde de
  gel : `recompute_days`), et sauf changement de méthode de comptage (M41 v2.13, ARCHITECTURE §11.10) :
  une ligne de la saison de `D` d'une autre méthode que `CARD_STATS_METHOD` fait recalculer toute la
  saison (jours ≥ C) et régénérer ses snapshots conservés. Avec `--root`, écrit aussi le snapshot
  `data/snapshots/<D>.json` et les séries `data/site/series-<season_id>.json`, lus dans les tables et
  `quality_daily` (M26). `--dry-run` : tout le calcul, aucune écriture, résumé par jour et par segment.

`python -m tracker.analyze --source j0 --runs DIR --raw-dir DIR [--root DIR] [--now ISO]`
  Sonde J0 (M41, mode J0, Q13) : combats lus dans les logs bruts (`demo_aggregates.load_j0`),
  jours exploitables seulement (traités comme valides), `source = "j0_probe"`, « non certifiés ».

Pondération (M30 v2.13, D108) : chaque côté candidat pèse `w = min(1, PER_PLAYER_DAILY_CAP / n)`, `n` =
côtés candidats du joueur ce jour UTC ; comptes et Σw² exacts (`Fraction`), arrondis une fois à
`WEIGHT_DECIMALS` à l'écriture (`Decimal`), indépendants de l'ordre des combats.
Snapshot `card_snapshot/2` et séries `card_series/2` : docs/snapshot.schema.json, ARCHITECTURE §11.7.
Fenêtres 1, `CARD_WINDOWS_DAYS` et `season` (M35, rapport des sommes des valeurs stockées, jamais à
cheval sur un reset), deltas (M36), Wilson pondéré (M37, taille `n_eff` selon `WILSON_N_MODE`, Q53),
règles d'affichage (M38, champs `display`), références M43, écart M44, signaux RISING / FALLING (M39,
usage seul, `z` sur les sommes pondérées) et ANOMALY (M40), calculabilité (M46, `signal_readiness`).
Un fichier n'est réécrit que si son contenu change hors `computed_at`.

Logique pure (testée seule) : `side_weights`, `compute_daily`, `daily_rows`, `check_invariants`,
`reference_day`, `recompute_days`, `j0_exploitable_days`, `n_eff`, `weighted_wilson`, `references`,
`card_reference`, `card_window_metrics`, `window`, `card_deltas`, `trend_signal`, `anomaly_signal`,
`compute_signals`, `signal_readiness`, `build_snapshot`, `build_series`, `build_j0_outputs`. Les effets
(stockage, fichiers) sont dans `run_collect`, `publish_collect`, `run_j0`, `publish` et `main`. Aucun tag
de joueur n'est écrit : les tags ne servent qu'au calcul de `n(p, d)` (M30), en mémoire.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time as time_module
import traceback
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from tracker import cli, config
from tracker.models import BattleRow, RunStatus
from tracker.normalize import VARIANT_EVOLUTION, VARIANT_HERO, unpack_variants
from tracker.season_cutoff import effective_cutoff, pending_reset_day

SOURCE_COLLECT = "collect"
SOURCE_J0 = "j0_probe"
SNAPSHOT_SCHEMA = "card_snapshot/2"  # docs/snapshot.schema.json, ARCHITECTURE §11.7 (D108, M46)
SERIES_SCHEMA = "card_series/2"
RATIO_DIGITS = 6  # arrondi des rapports publiés (déterminisme du JSON)
_EXPLOITED = (RunStatus.OK, RunStatus.DEGRADED)

# Seuils de §10 recopiés dans le snapshot (S4 les relit, ARCHITECTURE §11). `COLLECT_INTERVAL_H` :
# cadence de collecte lue par M42 et S4 dans `thresholds` (D59 (3), D67 (1)) ; `ANALYZE_TIME_UTC` (M42,
# D93 (3)) ; v2.13 : `CARD_STATS_METHOD` (M41), `WEIGHT_DECIMALS` (M33), `WILSON_N_MODE` (M37, Q53).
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
    "ANALYZE_TIME_UTC", "SIGNAL_READINESS_HORIZON_DAYS",
    "CARD_STATS_METHOD", "WEIGHT_DECIMALS", "WILSON_N_MODE",
)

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
    if config.WILSON_N_MODE not in config.WILSON_N_MODES:
        raise ValueError(f"WILSON_N_MODE = {config.WILSON_N_MODE!r} non pris en charge (M37, Q53)")


def check_publishable() -> None:
    """M37 v2.14 (D111) : un snapshot ou une série publiés sont toujours calculés en `"sum_w"`."""
    check_supported_config()
    if config.WILSON_N_MODE != config.WILSON_N_MODE_PUBLISHED:
        raise ValueError(f"WILSON_N_MODE = {config.WILSON_N_MODE!r} : mode de mesure seulement, aucune "
                         f"publication (seul {config.WILSON_N_MODE_PUBLISHED!r} est publié, M37, D111)")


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
# Côtés candidats et poids (M28–M30, v2.13)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Side:
    battle_id: int
    battle_time: datetime
    tag: str  # pondération M30 seulement (n par joueur et par jour), jamais publié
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


def weight_of(n: int, cap: int = config.PER_PLAYER_DAILY_CAP,
              enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED) -> Fraction:
    """M30 v2.13 : poids exact `min(1, cap / n)` d'un côté candidat d'un joueur à `n` côtés candidats
    ce jour UTC (`1` si la pondération est désactivée). `n ≥ 1` (un joueur sans côté n'a pas de poids)."""
    if n < 1:
        raise ValueError("n(p, d) ≥ 1 : aucun poids sans côté candidat (M30 (1))")
    return Fraction(cap, n) if enabled and n > cap else Fraction(1)


def player_day_counts(sides: Iterable[Side]) -> dict[tuple[str, date], int]:
    """M30 : `n(p, d)` = côtés candidats (rang stocké ≤ RANKING_TARGET_SIZE) du joueur `p` le jour UTC
    `d`, tous segments et lignes de saison confondus. Aucun tri : l'ordre des combats n'entre pas."""
    n: dict[tuple[str, date], int] = defaultdict(int)
    for side in sides:
        if is_ranked(side.rank):
            n[(side.tag, side.battle_time.date())] += 1
    return dict(n)


def side_weights(
    sides: Iterable[Side], cap: int = config.PER_PLAYER_DAILY_CAP,
    enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED,
) -> list[tuple[Side, Fraction]]:
    """M30 v2.13 (remplace `apply_cap`) : chaque côté candidat avec son poids exact ; plus aucun côté
    n'est écarté. Les côtés non candidats (sans rang stocké ≤ RANKING_TARGET_SIZE) sont omis."""
    sides = list(sides)
    n = player_day_counts(sides)
    return [(s, weight_of(n[(s.tag, s.battle_time.date())], cap, enabled)) for s in sides if is_ranked(s.rank)]


# ---------------------------------------------------------------------------
# Comptes quotidiens pondérés (M31, M33, M34)
# ---------------------------------------------------------------------------

StatsKey = tuple[str, date, int, int]  # (season_id, day, segment, card_id)
TotalsKey = tuple[str, date, int]  # (season_id, day, segment)

# Comptes pondérés (Σw) des lignes, dans l'ordre des colonnes (migrations 2 et 4).
STATS_COUNTS = ("appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out",
                "losses_opp_out", "evo_appearances", "hero_appearances", "variant_known")
STATS_W2 = ("games_wr_w2", "games_opp_out_w2")  # Σw² (M33 v2.13)
TOTALS_COUNTS = ("decks", "sides_unranked", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out",
                 "variant_known")
TOTALS_W2 = ("decks_w2", "games_w2", "games_opp_out_w2")
TOTALS_RAW = ("sides_raw",)  # nombre brut (entier) de côtés candidats du segment
STATS_VALUES = STATS_COUNTS + STATS_W2
TOTALS_VALUES = TOTALS_COUNTS + TOTALS_W2 + TOTALS_RAW
# Méthode des lignes et snapshots antérieurs à la v2.13 (sans clé `method`) : plafond des 10 plus récentes.
LEGACY_METHOD = "recent_cap_v1"

_S = {k: i for i, k in enumerate(STATS_COUNTS)}
_T = {k: i for i, k in enumerate(TOTALS_COUNTS)}
_WEIGHT_Q = Decimal(1).scaleb(-config.WEIGHT_DECIMALS)


@dataclass
class DailyCounts:
    """Comptes **exacts** (`Fraction`, indépendants de l'ordre des combats, M33 (1)) ; l'arrondi à
    `WEIGHT_DECIMALS` n'a lieu qu'à l'écriture des lignes (`daily_rows`)."""

    stats: dict[StatsKey, dict[str, Fraction]] = field(default_factory=dict)
    totals: dict[TotalsKey, dict[str, Fraction | int]] = field(default_factory=dict)
    battles: dict[date, int] = field(default_factory=dict)  # combats retenus par jour (calibration)
    # M33 v2.13 : par joueur-jour (sans tag) `(n, Σw de ses côtés)`, pour l'invariant Σw = min(n, cap).
    player_days: list[tuple[int, Fraction]] = field(default_factory=list)


def _exact(vectors: dict[int, list[int]], index: int, cap: int, squared: bool = False,
           enabled: bool = True) -> Fraction:
    """Σ des poids (ou de leurs carrés) d'un compteur : entiers par valeur de `n`, puis une somme de
    fractions (ARCHITECTURE §11.10, « Durée »). Classe 0 : poids 1."""
    total = Fraction(0)
    for m, vec in vectors.items():
        count = vec[index]
        if count:
            w = weight_of(m, cap, enabled) if m else Fraction(1)
            total += count * (w * w if squared else w)
    return total


def compute_daily(
    battles: Iterable[BattleRow],
    *,
    cap: int = config.PER_PLAYER_DAILY_CAP,
    cap_enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED,
    battle_types: Sequence[str] = config.CARD_STATS_BATTLE_TYPES,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> DailyCounts:
    """M28–M34 v2.13 : combats dédupliqués → comptes pondérés exacts par (saison, jour, segment[, carte]).

    Chaque côté candidat pèse `w = min(1, cap / n(p, d))` (M30). Les sommes sont comptées en entiers
    par valeur de `n`, puis converties en fractions : le résultat ne dépend pas de l'ordre des combats.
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
            out.totals.setdefault((season, day, bound), {})
        sides.extend(sides_of(row))
    n_of = player_day_counts(sides)
    for n in sorted(n_of.values()):
        out.player_days.append((n, n * weight_of(n, cap, cap_enabled)))
    # vecteurs d'entiers par clé et par classe de poids `m` (0 : w = 1 ; sinon w = cap / m)
    stat_vec: dict[StatsKey, dict[int, list[int]]] = {}
    tot_vec: dict[TotalsKey, dict[int, list[int]]] = {}
    n_stats, n_tot = len(STATS_COUNTS), len(TOTALS_COUNTS)
    seasons: dict[datetime, str] = {}
    for side in sides:
        if not is_ranked(side.rank):
            continue
        n = n_of[(side.tag, side.battle_time.date())]
        m = n if cap_enabled and n > cap else 0
        season = seasons.get(side.battle_time)
        if season is None:
            season = seasons[side.battle_time] = season_id_of(side.battle_time)
        day = side.battle_time.date()
        variants = None if side.variants is None else unpack_variants(side.variants, len(side.deck))
        opp_cards = set(side.opp_deck)
        result = "wins" if side.outcome > 0 else ("losses" if side.outcome < 0 else "draws")
        r_tot, r_stat = _T[result], _S[result]
        for bound in bounds:
            if not in_segment(side.rank, bound):
                continue
            opp_out = not in_segment(side.opp_rank, bound)  # M33 v2.5 : strate d'adversaire
            tv = tot_vec.setdefault((season, day, bound), {})
            t = tv.get(m)
            if t is None:
                t = tv[m] = [0] * n_tot
            t[_T["decks"]] += 1
            t[r_tot] += 1
            if opp_out:
                t[_T["sides_unranked"]] += 1
                if result != "draws":
                    t[_T[f"{result}_opp_out"]] += 1
            if variants is not None:
                t[_T["variant_known"]] += 1
            for index, card in enumerate(side.deck):
                cv = stat_vec.setdefault((season, day, bound, card), {})
                c = cv.get(m)
                if c is None:
                    c = cv[m] = [0] * n_stats
                c[_S["appearances"]] += 1
                if card in opp_cards:
                    c[_S["mirror_appearances"]] += 1
                else:
                    c[r_stat] += 1
                    if opp_out and result != "draws":
                        c[_S[f"{result}_opp_out"]] += 1
                if variants is not None:
                    c[_S["variant_known"]] += 1
                    if variants[index] == VARIANT_EVOLUTION:
                        c[_S["evo_appearances"]] += 1
                    elif variants[index] == VARIANT_HERO:
                        c[_S["hero_appearances"]] += 1
    draws_in_wr = not config.CARD_WINRATE_EXCLUDES_DRAWS
    for key in out.totals:
        vec = tot_vec.get(key, {})
        ex = {k: _exact(vec, i, cap, enabled=cap_enabled) for k, i in _T.items()}
        sq = {k: _exact(vec, i, cap, squared=True, enabled=cap_enabled) for k, i in _T.items()}
        ex["decks_w2"] = sq["decks"]
        ex["games_w2"] = sq["wins"] + sq["losses"]
        ex["games_opp_out_w2"] = sq["wins_opp_out"] + sq["losses_opp_out"]
        ex["sides_raw"] = sum(v[_T["decks"]] for v in vec.values())
        out.totals[key] = ex
    for key in sorted(stat_vec):
        vec = stat_vec[key]
        ex = {k: _exact(vec, i, cap, enabled=cap_enabled) for k, i in _S.items()}
        sq = {k: _exact(vec, _S[k], cap, squared=True, enabled=cap_enabled)
              for k in ("wins", "losses", "draws", "wins_opp_out", "losses_opp_out")}
        ex["games_wr_w2"] = sq["wins"] + sq["losses"] + (sq["draws"] if draws_in_wr else 0)
        ex["games_opp_out_w2"] = sq["wins_opp_out"] + sq["losses_opp_out"]
        out.stats[key] = ex
    return out


def round_weight(value: Fraction | int) -> Decimal:
    """M33 (2) : arrondi unique à `WEIGHT_DECIMALS` décimales, moitié loin de zéro, sur la valeur exacte
    (arithmétique entière, aucune précision intermédiaire)."""
    f = Fraction(value)
    num, den = abs(f.numerator), f.denominator
    scale = 10 ** config.WEIGHT_DECIMALS
    scaled = (2 * num * scale + den) // (2 * den)
    return (Decimal(-scaled if f < 0 else scaled).scaleb(-config.WEIGHT_DECIMALS)).quantize(_WEIGHT_Q)


def _row_meta(counts: DailyCounts) -> dict[tuple[str, date], tuple[bool, int]]:
    parts = {}
    for season, day, _ in counts.totals:
        if (season, day) not in parts:
            parts[(season, day)] = {sid: (partial, hours) for sid, partial, hours in day_parts(day)}[season]
    return parts


def daily_rows(
    counts: DailyCounts, config_hash: str, computed_at: datetime, *, exact: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Lignes `card_daily_stats` et `card_daily_totals` (colonnes des migrations 2 et 4), triées par clé.
    Comptes pondérés et Σw² arrondis à `WEIGHT_DECIMALS` (`Decimal`), `sides_raw` entier, `method =
    CARD_STATS_METHOD`. `exact=True` : mêmes lignes avec les valeurs exactes (`Fraction`), pour les
    invariants en mémoire."""
    parts = _row_meta(counts)
    conv = (lambda v: v) if exact else round_weight

    def meta(season: str, day: date) -> dict[str, Any]:
        partial, hours = parts[(season, day)]
        return {"partial_day": partial, "hours": hours, "config_hash": config_hash, "computed_at": computed_at,
                "method": config.CARD_STATS_METHOD}

    stats = [
        {"season_id": s, "day": d, "segment": b, "card_id": c,
         **{k: conv(v) for k, v in counts.stats[(s, d, b, c)].items()}, **meta(s, d)}
        for s, d, b, c in sorted(counts.stats)
    ]
    totals = []
    for s, d, b in sorted(counts.totals):
        values = counts.totals[(s, d, b)]
        row = {k: (int(v) if k in TOTALS_RAW else conv(v)) for k, v in values.items()}
        totals.append({"season_id": s, "day": d, "segment": b, **row, **meta(s, d)})
    return stats, totals


# --------------------------------------------------------------------------- invariants (M33 v2.13)


def _tolerance(exact: bool, t: int, *values: Any) -> Any:
    """M33 (3) : en mémoire (valeurs exactes), `WEIGHT_TOL_REL × max(1, |g|, |d|)` ; sur des valeurs
    stockées ou publiées, `WEIGHT_TOL_PER_TERM × t` (`t` valeurs additionnées des deux côtés)."""
    if exact:
        return Fraction(str(config.WEIGHT_TOL_REL)) * max([Fraction(1), *(abs(Fraction(v)) for v in values)])
    return Decimal(str(config.WEIGHT_TOL_PER_TERM)) * t


def _num(value: Any, exact: bool) -> Any:
    return Fraction(value) if exact else (value if isinstance(value, Decimal) else Decimal(str(value)))


def check_invariants(
    stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]],
    bounds: Sequence[int] = config.SEGMENT_BOUNDS, *, exact: bool = False,
    player_days: Sequence[tuple[int, Fraction]] = (), cap: int = config.PER_PLAYER_DAILY_CAP,
    cap_enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED,
) -> list[str]:
    """M33 (v2.13) : invariants des lignes, à la tolérance de M33 (3) ; rend la liste des violations
    (vide si tout tient). `exact=True` : valeurs exactes en mémoire (`Fraction`, borne
    `WEIGHT_TOL_REL`) ; sinon valeurs stockées (`Decimal` à 6 décimales, borne
    `WEIGHT_TOL_PER_TERM × t`). `player_days` : `(n, Σw)` par joueur-jour, Σw = min(n, cap)."""
    errors: list[str] = []

    def le(g: Any, d: Any, t: int) -> bool:
        g, d = _num(g, exact), _num(d, exact)
        return g <= d + _tolerance(exact, t, g, d)

    def eq(g: Any, d: Any, t: int) -> bool:
        g, d = _num(g, exact), _num(d, exact)
        return abs(g - d) <= _tolerance(exact, t, g, d)

    zero = Fraction(0) if exact else Decimal(0)
    sum_a: dict[tuple[Any, Any, Any], Any] = defaultdict(lambda: zero)
    n_cards: dict[tuple[Any, Any, Any], int] = defaultdict(int)
    for r in stats:
        key = (r["season_id"], r["day"], r["segment"], r["card_id"])
        if not eq(r["wins"] + r["losses"] + r["draws"] + r["mirror_appearances"], r["appearances"], 5):
            errors.append(f"{key} : wins + losses + draws + Mi ≠ A")
        if not (le(r["wins_opp_out"], r["wins"], 2) and le(r["losses_opp_out"], r["losses"], 2)):
            errors.append(f"{key} : *_opp_out > wins/losses")
        if not (le(r["evo_appearances"] + r["hero_appearances"], r["variant_known"], 3)
                and le(r["variant_known"], r["appearances"], 2)):
            errors.append(f"{key} : variantes incohérentes")
        g_wr = games_wr(r)
        g_out = r["wins_opp_out"] + r["losses_opp_out"]
        if not (le(r["games_wr_w2"], g_wr, 3 if config.CARD_WINRATE_EXCLUDES_DRAWS else 4)
                and le(r["games_opp_out_w2"], g_out, 3) and le(r["games_opp_out_w2"], r["games_wr_w2"], 2)
                and _num(r["games_opp_out_w2"], exact) >= 0):
            errors.append(f"{key} : Σw² incohérents (games_opp_out_w2 ≤ games_wr_w2 ≤ games_wr)")
        sum_a[key[:3]] += _num(r["appearances"], exact)
        n_cards[key[:3]] += 1
    by_key = {(r["season_id"], r["day"], r["segment"]): r for r in totals}
    for key, r in by_key.items():
        if not eq(r["wins"] + r["losses"] + r["draws"], r["decks"], 4):
            errors.append(f"{key} : wins + losses + draws ≠ decks")
        if not (le(r["sides_unranked"], r["decks"], 2)
                and le(r["wins_opp_out"] + r["losses_opp_out"], r["sides_unranked"], 3)):
            errors.append(f"{key} : sides_unranked incohérent")
        if not le(r["variant_known"], r["decks"], 2):
            errors.append(f"{key} : variant_known > decks")
        if not eq(sum_a.get(key, zero), config.DECK_SIZE * _num(r["decks"], exact), n_cards.get(key, 0) + 1):
            errors.append(f"{key} : Σ A ≠ {config.DECK_SIZE} × decks")
        if not isinstance(r["sides_raw"], int) or not le(r["decks"], r["sides_raw"], 2):
            errors.append(f"{key} : decks > sides_raw")
        if not cap_enabled and not eq(r["decks"], r["sides_raw"], 2):
            errors.append(f"{key} : pondération désactivée mais decks ≠ sides_raw")
        if not (le(r["decks_w2"], r["decks"], 2) and le(r["games_w2"], r["wins"] + r["losses"], 3)
                and le(r["games_opp_out_w2"], r["wins_opp_out"] + r["losses_opp_out"], 3)
                and le(r["games_opp_out_w2"], r["games_w2"], 2) and le(r["games_w2"], r["decks_w2"], 2)):
            errors.append(f"{key} : Σw² incohérents (games_opp_out_w2 ≤ games_w2 ≤ decks_w2 ≤ decks)")
        decks, w2 = _num(r["decks"], exact), _num(r["decks_w2"], exact)
        if (decks > 0) != (w2 > 0):
            errors.append(f"{key} : decks et decks_w2 incohérents")
        elif decks > 0 and not le(decks * decks, r["sides_raw"] * w2, 0 if exact else 2 * int(decks) + 2
                                  + r["sides_raw"]):
            errors.append(f"{key} : decks² / decks_w2 > sides_raw (Cauchy-Schwarz)")
    for key in sum_a:
        if key not in by_key:
            errors.append(f"{key} : lignes de cartes sans ligne de totaux")
    a_by_card = {(r["season_id"], r["day"], r["segment"], r["card_id"]): r["appearances"] for r in stats}
    ordered = sorted(bounds)
    for (season, day, bound), r in by_key.items():
        for larger in ordered[ordered.index(bound) + 1:]:
            big = by_key.get((season, day, larger))
            if big is None or not all(le(r[k], big[k], 2) for k in ("decks", "sides_raw", "decks_w2")):
                errors.append(f"{(season, day, bound)} : decks / sides_raw / decks_w2 non emboîtés avec {larger}")
    for (season, day, bound, card), a in a_by_card.items():
        for larger in ordered[ordered.index(bound) + 1:]:
            if not le(a, a_by_card.get((season, day, larger, card), 0), 2):
                errors.append(f"{(season, day, bound, card)} : A non emboîté avec {larger}")
    for n, total in player_days:  # M33 v2.13 : poids total d'un joueur-jour = min(n, cap)
        want = min(n, cap) if cap_enabled else n
        if Fraction(total) != want:
            errors.append(f"joueur-jour à n = {n} : Σw = {total} ≠ {want}")
    return errors


def row_invariants(counts: DailyCounts, stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]],
                   **kw: Any) -> list[str]:
    """M33 (3) : invariants en mémoire (valeurs exactes) puis sur les lignes arrondies à écrire."""
    ex_stats, ex_totals = daily_rows(counts, "", datetime.min.replace(tzinfo=timezone.utc), exact=True)
    errors = check_invariants(ex_stats, ex_totals, exact=True, player_days=counts.player_days, **kw)
    return errors + check_invariants(stats, totals, **kw)


# ---------------------------------------------------------------------------
# Métriques quotidiennes de M33 (lecture d'une ligne)
# ---------------------------------------------------------------------------


def _f(value: Any) -> float:
    return float(value)


def _ratio(num: Any, den: Any) -> float | None:
    return round(_f(num) / _f(den), RATIO_DIGITS) if den else None


def games_wr(row: dict[str, Any]) -> Any:
    """M33, M34 : `wins + losses` (égalités ajoutées seulement si CARD_WINRATE_EXCLUDES_DRAWS = False)."""
    return row["wins"] + row["losses"] + (0 if config.CARD_WINRATE_EXCLUDES_DRAWS else row["draws"])


def card_metrics(row: dict[str, Any], decks: Any) -> dict[str, Any]:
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
    pending_reset: date | None = None, first: date | None = None,
) -> list[date]:
    """M41 : `D − n … D`, sans les jours dont 00:00 UTC est antérieur à la coupure effective M27
    (figés).

    Garde de gel (M27, D65 (1)) : `pending_reset` = jour du reset `d_R` dont la saison précédente
    n'est pas encore purgée (`season_cutoff.pending_reset_day`). Tant que c'est le cas, la fenêtre
    commence au plus tard à `d_R` : si les analyses de `D = d_R … d_R + n` ont manqué, la première
    analyse de `D > d_R + n` refait le dernier recalcul de `d_R` (et des jours suivants), sans lequel
    la garde, levée par cette analyse, figerait `d_R` incomplet ou jamais calculé.

    `first` (M41 v2.13, changement de méthode, ARCHITECTURE §11.10) : la fenêtre commence au plus tard
    à ce jour (premier jour de la saison) ; la coupure M27 reste appliquée."""
    start = reference - timedelta(days=n)
    for bound in (pending_reset, first):
        if bound is not None and bound < start:
            start = bound
    days = [start + timedelta(days=k) for k in range((reference - start).days + 1)]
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


def _div(num: Any, den: Any) -> float | None:
    return _f(num) / _f(den) if den else None


def _ge(value: float, threshold: float) -> bool:
    return value >= threshold - _EPS


def wilson_p(p: float, n: float, z: float | None = None) -> tuple[float, float] | None:
    """M37 : formule de Wilson pour une proportion `p` et une taille `n` (non entière permise), bornée
    à [0, 1] ; `None` si `n ≤ 0`."""
    if n <= 0:
        return None
    z = config.CI_Z if z is None else z
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(max(0.0, p * (1 - p)) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def wilson(k: Any, n: Any, z: float | None = None) -> tuple[float, float] | None:
    """M37 sans poids : `k` succès sur `n` essais ; `None` si `n = 0`."""
    if not n or n <= 0:
        return None
    return wilson_p(_f(k) / _f(n), _f(n), z)


def n_eff(w: Any, w2: Any, mode: str | None = None) -> float:
    """M37 v2.13, **seule fonction qui porte la règle de Q53** (D110 (3)) : taille d'échantillon de Wilson
    d'une proportion pondérée de somme des poids `W = w` et de somme des carrés `W2 = w2`.
    `WILSON_N_MODE = "sum_w"` : `n = W` (hypothèse du director, D109 (3)) ; `"kish"` : `n = W² / W2`
    (taille effective de Kish, ≥ W puisque 0 < poids ≤ 1). `W2 ≤ 0` (aucune donnée) : `n = W`."""
    mode = config.WILSON_N_MODE if mode is None else mode
    total = _f(w)
    if mode == "sum_w":
        return total
    if mode == "kish":
        squares = _f(w2)
        return total * total / squares if squares > 0 else total
    raise ValueError(f"WILSON_N_MODE = {mode!r} inconnu (attendu : {config.WILSON_N_MODES})")


def weighted_wilson(k: Any, w: Any, w2: Any, z: float | None = None) -> tuple[float, float] | None:
    """M37 v2.13 : intervalle d'une proportion pondérée, `p = k / W`, taille `n_eff(W, W2)` ; `None` si
    `W = 0`. Avec des poids tous égaux à 1 (`W2 = W`), identique à `wilson(k, W)` dans les deux modes."""
    if not w or w <= 0:
        return None
    p = min(1.0, max(0.0, _f(k) / _f(w)))
    return wilson_p(p, n_eff(w, w2), z)


def usage_display(decks: Any) -> str:
    """M38 : usage affiché si `Σdecks ≥ USAGE_MIN_DECKS` (somme pondérée stockée), sinon « volume
    insuffisant »."""
    return DISPLAY_SHOWN if decks >= config.USAGE_MIN_DECKS else DISPLAY_INSUFFICIENT


def winrate_display(games: Any) -> str:
    """M38 : winrate (et écart M44) masqué sous `WINRATE_MIN_GAMES`, « faible confiance » sous
    `WINRATE_CONFIDENT_GAMES`, affiché sans marque au-delà (parties pondérées stockées, jamais `n_eff`)."""
    if games < config.WINRATE_MIN_GAMES:
        return DISPLAY_HIDDEN
    return DISPLAY_LOW_CONFIDENCE if games < config.WINRATE_CONFIDENT_GAMES else DISPLAY_SHOWN


def references(totals: dict[str, Any]) -> dict[str, Any]:
    """M43 : références d'un segment sur une fenêtre (sommes de la ligne de totaux), égalités exclues,
    miroirs compris ; chacune vide si son dénominateur vaut 0, avec son `n` (somme pondérée) et son
    intervalle (M37 : `games_w2`, `games_opp_out_w2` et leur différence pour la strate « dans »)."""
    n = totals["wins"] + totals["losses"]
    n_out = totals["wins_opp_out"] + totals["losses_opp_out"]
    n_in, wins_in = n - n_out, totals["wins"] - totals["wins_opp_out"]
    w2, w2_out = totals["games_w2"], totals["games_opp_out_w2"]
    return {
        "ref_wr": _div(totals["wins"], n), "ref_wr_n": n, "ref_wr_ci": weighted_wilson(totals["wins"], n, w2),
        "ref_wr_in": _div(wins_in, n_in), "ref_wr_in_n": n_in,
        "ref_wr_in_ci": weighted_wilson(wins_in, n_in, w2 - w2_out),
        "ref_wr_out": _div(totals["wins_opp_out"], n_out), "ref_wr_out_n": n_out,
        "ref_wr_out_ci": weighted_wilson(totals["wins_opp_out"], n_out, w2_out),
        "stratified": bool(n_in >= config.REF_STRATUM_MIN_GAMES and n_out >= config.REF_STRATUM_MIN_GAMES),
        "display": winrate_display(n),
    }


def card_reference(g_in: Any, g_out: Any, ref: dict[str, Any]) -> tuple[float | None, bool]:
    """M44 : `ref_c` pondérée par les parties de la carte dans chaque strate ; repli sur `ref_wr`
    (`ref_stratified = false`) si une strate de la référence a moins de `REF_STRATUM_MIN_GAMES`
    parties. `ref_c` est vide si la carte n'a aucune partie."""
    stratified = bool(ref["stratified"])
    games = g_in + g_out
    if not games:
        return None, stratified
    if stratified:
        return (_f(g_in) * ref["ref_wr_in"] + _f(g_out) * ref["ref_wr_out"]) / _f(games), True
    return ref["ref_wr"], False


def card_window_metrics(counts: dict[str, Any], totals: dict[str, Any], ref: dict[str, Any]) -> dict[str, Any]:
    """M33, M37, M38, M44 : métriques d'une carte sur une fenêtre (flottants non arrondis). `totals` :
    ligne de totaux du segment sur la même fenêtre (`decks`, `decks_w2`)."""
    decks = totals["decks"]
    a = counts["appearances"]
    games = games_wr(counts)
    g_out = counts["wins_opp_out"] + counts["losses_opp_out"]
    g_in = games - g_out
    wins_in = counts["wins"] - counts["wins_opp_out"]
    games_w2, g_out_w2 = counts["games_wr_w2"], counts["games_opp_out_w2"]
    winrate, winrate_ci = _div(counts["wins"], games), weighted_wilson(counts["wins"], games, games_w2)
    ref_c, stratified = card_reference(g_in, g_out, ref)
    wr_rel = None if winrate is None or ref_c is None else winrate - ref_c
    return {
        **{k: counts[k] for k in STATS_COUNTS},
        "decks": decks,
        "usage": _div(a, decks), "usage_ci": weighted_wilson(a, decks, totals["decks_w2"]),
        "games_wr": games, "games_wr_w2": games_w2, "winrate": winrate, "winrate_ci": winrate_ci,
        "g_in": g_in, "g_out": g_out, "g_out_w2": g_out_w2,
        "winrate_in": _div(wins_in, g_in), "winrate_in_ci": weighted_wilson(wins_in, g_in, games_w2 - g_out_w2),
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

    totals: dict[TotalsKey, dict[str, Any]]
    stats: dict[TotalsKey, dict[int, dict[str, Any]]]
    status: dict[date, list[str]]  # [] = jour valide ; motifs sinon ; jour absent = invalide
    missing_reason: str = REASON_NO_QUALITY
    methods: dict[str, set[str]] = field(default_factory=dict)  # méthodes des lignes, par saison (M41)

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
        data.totals[key] = {k: r[k] for k in TOTALS_VALUES}
        data.methods.setdefault(r["season_id"], set()).add(r.get("method") or LEGACY_METHOD)
    for r in stats:
        key = (r["season_id"], _as_date(r["day"]), r["segment"])
        data.stats.setdefault(key, {})[r["card_id"]] = {k: r[k] for k in STATS_VALUES}
        data.methods.setdefault(r["season_id"], set()).add(r.get("method") or LEGACY_METHOD)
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
    totals: dict[str, Any]
    cards: dict[int, dict[str, Any]]


def window(data: CardData, season: str, segment: int, end: date, length: int | None) -> Window:
    """M35 : fenêtre de `length` jours finissant à `end` dans la saison `season` (`None` : fenêtre
    `season`, du début de la saison à `end`). Rapport des sommes des valeurs **stockées** (comptes
    pondérés et Σw² en `Decimal`, `sides_raw` entier) sur les jours valides ; jamais de jour hors
    saison. Complète si ses jours sont tous dans la saison, si chaque jour valide a `decks > 0` et si
    les jours invalides sont au plus `WINDOW_MAX_INVALID_DAYS[length]`. La fenêtre `season` tolère tous
    ses jours invalides (la spec ne fixe pas de limite pour elle)."""
    if length is None:
        days = season_days(season, end)
        expected, max_invalid = len(days), None
    else:
        span = [end - timedelta(days=k) for k in range(length - 1, -1, -1)]
        days = [d for d in span if day_in_season(season, d)]
        expected, max_invalid = length, config.WINDOW_MAX_INVALID_DAYS[length]
    invalid = [d for d in days if not data.valid(d)]
    totals: dict[str, Any] = dict.fromkeys(TOTALS_VALUES, 0)
    cards: dict[int, dict[str, Any]] = {}
    used: list[date] = []
    empty = False
    for d in days:
        t = data.totals.get((season, d, segment))
        has_decks = t is not None and t["decks"] > 0
        if not data.valid(d):
            # M35 (2) : chaque jour de la fenêtre a `decks > 0` (un jour sans ligne de totaux la rend
            # incomplète), même invalide (exclu des sommes) ; lecture littérale, celle des exemples de M46.
            empty = empty or (max_invalid is not None and not has_decks)
            continue
        if not has_decks:
            empty = True
            continue
        used.append(d)
        for k in TOTALS_VALUES:
            totals[k] += t[k]
        for card, c in data.stats.get((season, d, segment), {}).items():
            acc = cards.setdefault(card, dict.fromkeys(STATS_VALUES, 0))
            for k in STATS_VALUES:
                acc[k] += c[k]
    complete = (bool(days) and len(days) == expected and not empty
                and (max_invalid is None or len(invalid) <= max_invalid))
    return Window(season, segment, end, expected, days, invalid, used, complete, totals,
                  {c: cards[c] for c in sorted(cards)})


def window_cards(win: Window) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """Références M43 et métriques de chaque carte d'une fenêtre."""
    ref = references(win.totals)
    return ref, {c: card_window_metrics(counts, win.totals, ref) for c, counts in win.cards.items()}


_EMPTY_CARD = dict.fromkeys(STATS_VALUES, 0)


def card_deltas(
    card: int, cur: Window, prev: Window, cur_m: dict[int, dict[str, Any]], prev_m: dict[int, dict[str, Any]]
) -> dict[str, float | None]:
    """M36 : deltas de la fenêtre courante contre la précédente de même longueur (adjacente, même
    saison). Vides si l'une des fenêtres est incomplète ou sous `USAGE_MIN_DECKS` ; ceux du winrate
    et de l'écart M44 demandent en plus `games_wr ≥ WINRATE_MIN_GAMES` dans les deux fenêtres (sommes
    pondérées). Aucun intervalle (M36 v2.13)."""
    out: dict[str, float | None] = dict.fromkeys(("delta", "rel_delta", "winrate_delta", "wr_rel_delta"))
    n1, n0 = cur.totals["decks"], prev.totals["decks"]
    if not (cur.complete and prev.complete) or n1 < config.USAGE_MIN_DECKS or n0 < config.USAGE_MIN_DECKS:
        return out
    c1 = cur_m.get(card) or card_window_metrics(_EMPTY_CARD, cur.totals, references(cur.totals))
    c0 = prev_m.get(card) or card_window_metrics(_EMPTY_CARD, prev.totals, references(prev.totals))
    out["delta"] = c1["usage"] - c0["usage"]
    out["rel_delta"] = out["delta"] / c0["usage"] if c0["usage"] else None
    if c1["games_wr"] >= config.WINRATE_MIN_GAMES and c0["games_wr"] >= config.WINRATE_MIN_GAMES:
        out["winrate_delta"] = c1["winrate"] - c0["winrate"]
        out["wr_rel_delta"] = c1["wr_rel"] - c0["wr_rel"]
    return out


# ---------------------------------------------------------------------------
# Signaux (M39, M40)
# ---------------------------------------------------------------------------


def usage_z(a0: Any, n0: Any, a1: Any, n1: Any) -> float | None:
    """M39 (4) : test de deux proportions groupé, sur les sommes pondérées `N0`, `N1` (et non `n_eff`,
    M37 (7), Q52) ; `None` si la variance est nulle."""
    if not n0 or not n1:
        return None
    a0, n0, a1, n1 = _f(a0), _f(n0), _f(a1), _f(n1)
    p = (a0 + a1) / (n0 + n1)
    var = p * (1 - p) * (1 / n1 + 1 / n0)
    return None if var <= 0 else (a1 / n1 - a0 / n0) / math.sqrt(var)


def trend_signal(a0: Any, n0: Any, a1: Any, n1: Any) -> dict[str, Any] | None:
    """M39, conditions (2) à (6) (la complétude des fenêtres et la validité de `D` sont vérifiées
    par l'appelant). Seuils sur les sommes pondérées stockées. Rend l'enregistrement ou `None`."""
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
    u0, u1 = _f(a0) / _f(n0), _f(a1) / _f(n1)
    delta = u1 - u0
    if not _ge(abs(delta), config.SIGNAL_MIN_ABS_DELTA):
        return None
    rel = delta / u0 if u0 else None
    if rel is not None and not _ge(abs(rel), config.SIGNAL_MIN_REL_DELTA):
        return None
    return {"type": kind, "direction": direction, "u0": u0, "u1": u1, "delta": delta, "rel_delta": rel,
            "z": z, "a0": a0, "a1": a1, "n0": n0, "n1": n1}


def anomaly_signal(p0: float, a_d: Any, n_d: Any) -> dict[str, Any] | None:
    """M40, conditions (2) et (3) (validité de `D`, jour non partiel et fenêtre de référence
    complète vérifiés par l'appelant). `p0 = 0` : carte nouvelle ou revenue, `z` vide. `z` sur
    `N_D` pondéré (M40 v2.13)."""
    if n_d < config.ANOMALY_MIN_DECKS:
        return None
    u = _f(a_d) / _f(n_d)
    if p0 == 0:
        if a_d < config.ANOMALY_NEW_CARD_MIN_APPEARANCES:
            return None
        return {"type": ANOMALY, "direction": UP, "u0": 0.0, "u1": u, "delta": u, "rel_delta": None,
                "z": None, "a1": a_d, "n1": n_d}
    if p0 >= 1:
        return None
    z = (u - p0) / math.sqrt(p0 * (1 - p0) / _f(n_d))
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
            sig = anomaly_signal(_f(a0) / _f(base.totals["decks"]), a_d, day.totals["decks"])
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
# Calculabilité des signaux (M46, `signal_readiness`)
# ---------------------------------------------------------------------------

READINESS_ANOMALY = "anomaly"
_USABLE, _EMPTY_DAY, _INVALID = "usable", "empty", "invalid"


def signal_readiness(
    data: CardData, reference: date, source: str, bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """M46 : calculabilité des signaux au jour `D`, lue sur le segment de référence `S* = max(bounds)`.

    Jour utilisable : valide (M26 ; jour exploitable en mode J0) et `decks > 0` dans `S*`. Groupe `w`
    (M39) prêt si `D` est valide et si les fenêtres `[D − w + 1, D]` et `[D − 2w + 1, D − w]` sont
    complètes (M35, même saison) ; groupe `anomaly` (M40) si `D` est valide et non partiel et si
    `[D − 7, D − 1]` est complète. `first_day` d'un groupe non prêt : premier `D' > D`, au plus
    `D + SIGNAL_READINESS_HORIZON_DAYS`, où il serait prêt si tous les jours de `D + 1` à `D'` étaient
    utilisables (jours ≤ D : état réel ; calendrier des saisons appliqué) ; `first_publication =
    first_day + 1`. Mode J0 : toutes les dates `null`."""
    seg = max(bounds)

    def has_decks(d: date, season: str) -> bool:
        t = data.totals.get((season, d, seg))
        return d > reference or (t is not None and t["decks"] > 0)

    def state(d: date, season: str) -> str:
        if d > reference:
            return _USABLE
        if not data.valid(d):
            return _INVALID
        return _USABLE if has_decks(d, season) else _EMPTY_DAY

    def complete(season: str, end: date, length: int) -> bool:
        """Même règle que `window` (M35) : jours dans la saison, `decks > 0` chaque jour, jours invalides
        au plus `WINDOW_MAX_INVALID_DAYS[length]`."""
        span = [end - timedelta(days=k) for k in range(length)]
        if not all(day_in_season(season, d) for d in span):
            return False
        states = [state(d, season) for d in span]
        invalid = [d for d, st in zip(span, states) if st == _INVALID]
        if any(not has_decks(d, season) for d in invalid):
            return False
        return _EMPTY_DAY not in states and len(invalid) <= config.WINDOW_MAX_INVALID_DAYS[length]

    def ready(group: str, d: date) -> bool:
        season = day_parts(d)[-1][0]
        if state(d, season) == _INVALID:
            return False
        if group == READINESS_ANOMALY:
            return len(day_parts(d)) == 1 and complete(season, d - _DAY, config.ANOMALY_BASELINE_DAYS)
        w = int(group)
        return complete(season, d, w) and complete(season, d - timedelta(days=w), w)

    season = day_parts(reference)[-1][0]
    streak, d = 0, reference
    while day_in_season(season, d) and state(d, season) == _USABLE:
        streak += 1
        d -= _DAY
    groups: dict[str, dict[str, Any]] = {}
    for group in [str(w) for w in config.SIGNAL_WINDOWS_DAYS] + [READINESS_ANOMALY]:
        is_ready = ready(group, reference)
        first = None
        if not is_ready and source != SOURCE_J0:
            for k in range(1, config.SIGNAL_READINESS_HORIZON_DAYS + 1):
                if ready(group, reference + timedelta(days=k)):
                    first = reference + timedelta(days=k)
                    break
        groups[group] = {"ready": is_ready, "first_day": None if first is None else first.isoformat(),
                         "first_publication": None if first is None else (first + _DAY).isoformat()}
    return {"reference_segment": seg, "valid_streak": streak, "groups": groups}


# ---------------------------------------------------------------------------
# Snapshot `card_snapshot/2` et séries `card_series/2` (ARCHITECTURE §11.7)
# ---------------------------------------------------------------------------


def window_keys() -> list[str]:
    return [str(w) for w in (1, *config.CARD_WINDOWS_DAYS)] + [WINDOW_SEASON]


def _decimal_out(value: Decimal) -> int | float:
    """Compte pondéré publié : sa valeur stockée (≤ 6 décimales), entier JSON s'il est entier."""
    return int(value) if value == value.to_integral_value() else float(value)


def _rounded(obj: Any) -> Any:
    """Arrondi de tous les flottants à `RATIO_DIGITS` (déterminisme), sans `-0.0` ; comptes pondérés
    (`Decimal` stockés) publiés tels quels (M33 (2))."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return round(obj, RATIO_DIGITS) + 0.0
    if isinstance(obj, Decimal):
        return _decimal_out(obj)
    if isinstance(obj, Fraction):
        return _decimal_out(round_weight(obj))
    if isinstance(obj, dict):
        return {k: _rounded(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_rounded(v) for v in obj]
    return obj


def _window_meta(win: Window) -> dict[str, Any]:
    return {"length": win.length, "start": win.days[0].isoformat() if win.days else None,
            "end": win.end.isoformat(), "complete": win.complete, "days_used": len(win.used),
            "days_invalid": [d.isoformat() for d in win.invalid]}


def weight_removed_share(decks: Any, sides_raw: int) -> float | None:
    """M30, M33 v2.13 : `1 − decks / sides_raw`, part du poids brut retirée (vide si `sides_raw = 0`)."""
    return max(0.0, 1 - _f(decks) / sides_raw) if sides_raw else None


def _totals_out(totals: dict[str, Any]) -> dict[str, Any]:
    return {**{k: totals[k] for k in TOTALS_VALUES},
            "unranked_share": _div(totals["sides_unranked"], totals["decks"]),
            "weight_removed_share": weight_removed_share(totals["decks"], totals["sides_raw"])}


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
            if not m["appearances"] > 0:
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
    """Snapshot du jour `D` (M41, schéma `card_snapshot/2`, docs/snapshot.schema.json)."""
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
        "signal_readiness": signal_readiness(data, reference, source, bounds),
        "cards": card_referential(seen, catalog),
        "calibration": calibration_,
    }
    return _rounded(snapshot)


def series_method(data: CardData, season: str) -> str:
    """M41 v2.13 : méthode des lignes d'une saison (`card_stats_method` des séries) ; une saison sans
    ligne prend la méthode courante. Plusieurs méthodes : interdit (aucune série ne mélange deux
    méthodes) — `ValueError`."""
    methods = data.methods.get(season) or {config.CARD_STATS_METHOD}
    if len(methods) > 1:
        raise ValueError(f"saison {season} : lignes de plusieurs méthodes {sorted(methods)} (M41 v2.13)")
    return next(iter(methods))


def build_series(
    data: CardData, season: str, until: date, *, now: datetime, source: str, certified: bool,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """Séries d'une saison (`card_series/2`) : par jour et par segment, totaux et références M43 ;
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
                m = card_window_metrics(day_cards.get(card, _EMPTY_CARD), day_counts, ref)
                a7 = rolling.cards.get(card, _EMPTY_CARD)["appearances"]
                ok = rolling.complete
                cards_out.append({
                    "season_id": season, "day": d.isoformat(), "segment": bound, "card_id": card, **m,
                    "usage_7": _div(a7, rolling.totals["decks"]) if ok else None,
                    "usage_7_ci": (weighted_wilson(a7, rolling.totals["decks"], rolling.totals["decks_w2"])
                                   if ok else None),
                })
    return _rounded({
        "schema": SERIES_SCHEMA,
        "season_id": season,
        "until": until.isoformat(),
        "source": source,
        "certified": certified,
        "computed_at": _iso(now),
        "config_hash": config.config_hash(),
        "card_stats_method": series_method(data, season),
        "days": [{"day": d.isoformat(), "valid": data.valid(d), "reasons": [] if data.valid(d) else data.reasons(d),
                  "partial_day": len(day_parts(d)) > 1} for d in days],
        "totals": totals_out,
        "cards": cards_out,
    })


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def calibration(
    stats: Sequence[dict[str, Any]], totals: Sequence[dict[str, Any]], battles_per_day: dict[date, int],
    bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """§10.9, mesures de calibration : par jour et par segment (saisons d'un même jour sommées).
    v2.5 : références M43, `unranked_share`, cartes en repli (`ref_stratified = false`) et
    distribution des écarts M44 des cartes affichables (`games_wr ≥ WINRATE_MIN_GAMES`). v2.13 (Q53) :
    `weight_removed_share`, taille effective de Kish des decks et rapport `n_eff / W` médian du winrate
    des cartes affichables (mesures pour l'humain, sans effet sur les intervalles publiés)."""
    days: dict[str, dict[str, Any]] = {}
    tot: dict[tuple[str, int], dict[str, Any]] = defaultdict(lambda: dict.fromkeys(TOTALS_VALUES, 0))
    for r in totals:
        for k in TOTALS_VALUES:
            tot[(_as_date(r["day"]).isoformat(), r["segment"])][k] += r[k]
    per_card: dict[tuple[str, int], dict[int, dict[str, Any]]] = defaultdict(dict)
    for r in stats:
        acc = per_card[(_as_date(r["day"]).isoformat(), r["segment"])].setdefault(
            r["card_id"], dict.fromkeys(STATS_VALUES, 0))
        for k in STATS_VALUES:
            acc[k] += r[k]
    for (day, bound), t in sorted(tot.items()):
        cards = per_card.get((day, bound), {})
        ref = references(t)
        metrics = [card_window_metrics(c, t, ref) for c in cards.values()]
        shown = [m for m in metrics if m["games_wr"] >= config.WINRATE_MIN_GAMES]
        a = sum(c["appearances"] for c in cards.values())
        days.setdefault(day, {"battles": battles_per_day.get(date.fromisoformat(day)), "segments": {}})
        days[day]["segments"][str(bound)] = {
            **t,
            "decks_expected_max": config.PER_PLAYER_DAILY_CAP * bound,
            "weight_removed_share": weight_removed_share(t["decks"], t["sides_raw"]),
            "decks_n_eff_kish": n_eff(t["decks"], t["decks_w2"], "kish") if t["decks"] else None,
            "winrate_n_eff_kish_over_w_median": _median(
                [n_eff(m["games_wr"], m["games_wr_w2"], "kish") / _f(m["games_wr"]) for m in shown]),
            "unranked_share": _div(t["sides_unranked"], t["decks"]),
            "draw_rate": _div(t["draws"], t["decks"]),
            "variant_known_share": _div(t["variant_known"], t["decks"]),
            "mirror_rate": _div(sum(c["mirror_appearances"] for c in cards.values()), a),
            "cards": len(cards),
            "cards_winrate_min_games": len(shown),
            "ref_wr": ref["ref_wr"], "ref_wr_in": ref["ref_wr_in"], "ref_wr_out": ref["ref_wr_out"],
            "ref_wr_n": ref["ref_wr_n"], "ref_wr_in_n": ref["ref_wr_in_n"], "ref_wr_out_n": ref["ref_wr_out_n"],
            "cards_ref_global": sum(1 for m in metrics if m["games_wr"] and not m["ref_stratified"]),
            "wr_rel_median": _median([m["wr_rel"] for m in shown]),
            "wr_rel_min": min((m["wr_rel"] for m in shown), default=None),
            "wr_rel_max": max((m["wr_rel"] for m in shown), default=None),
            "winrate_minus_half_median": _median([m["winrate"] - 0.5 for m in shown]),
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


def json_would_change(path: Path, obj: Any) -> bool:
    """Vrai si `obj` diffère du fichier existant hors `computed_at` (ou si le fichier manque)."""
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            old = None
        if old is not None and _without_computed_at(old) == _without_computed_at(json.loads(dump_json(obj))):
            return False
    return True


def write_json_if_changed(path: Path, obj: Any, *, dry_run: bool = False) -> bool:
    """Écrit `obj` sauf si le fichier existant lui est égal hors `computed_at` (T35 : pas de commit
    quand seules les dates de calcul changeraient). Rend `True` si le fichier est (ou serait, en
    simulation) écrit."""
    if not json_would_change(path, obj):
        return False
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump_json(obj), encoding="utf-8")
    return True


def publish(
    root: Path, snapshot: dict[str, Any], series: dict[str, dict[str, Any]],
    extra_snapshots: Sequence[dict[str, Any]] = (), *, dry_run: bool = False,
) -> list[Path]:
    """Écrit `data/snapshots/<D>.json` (et les snapshots régénérés), `data/site/series-<saison>.json` ;
    rend les fichiers écrits (en simulation : ceux qui le seraient, rien n'est écrit). Garde-fou (M37
    v2.14, D111) : rien n'est publié si `WILSON_N_MODE` n'est pas `"sum_w"` (`"kish"` : mesure seulement)."""
    check_publishable()
    for snap in (snapshot, *extra_snapshots):
        if snap["thresholds"].get("WILSON_N_MODE") != config.WILSON_N_MODE_PUBLISHED:
            raise ValueError(f"snapshot {snap['D']} calculé en WILSON_N_MODE = "
                             f"{snap['thresholds'].get('WILSON_N_MODE')!r} : non publié (D111)")
    written = []
    for snap in (snapshot, *extra_snapshots):
        snap_path = root / config.DATA_SNAPSHOTS_DIR / f"{snap['D']}.json"
        if write_json_if_changed(snap_path, snap, dry_run=dry_run):
            written.append(snap_path)
    for season, content in sorted(series.items()):
        path = root / config.DATA_SITE_DIR / f"series-{season}.json"
        if write_json_if_changed(path, content, dry_run=dry_run):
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


def snapshot_method(snapshot: dict[str, Any]) -> str:
    """M41 v2.13 : méthode d'un snapshot publié (`thresholds.CARD_STATS_METHOD`, absente → plafond)."""
    return (snapshot.get("thresholds") or {}).get("CARD_STATS_METHOD") or LEGACY_METHOD


# ---------------------------------------------------------------------------
# Effets : collecte MVP
# ---------------------------------------------------------------------------


def first_day_from(cutoff: datetime) -> date:
    """Premier jour dont 00:00 UTC est ≥ la coupure effective `C` (jours recalculables, M41)."""
    d = cutoff.astimezone(timezone.utc).date()
    return d if day_start(d) >= cutoff else d + _DAY


def merge_counts(parts: Iterable[DailyCounts]) -> DailyCounts:
    """Comptes de jours distincts calculés séparément (lecture jour par jour) réunis."""
    out = DailyCounts()
    for c in parts:
        out.stats.update(c.stats)
        out.totals.update(c.totals)
        for d, n in c.battles.items():
            out.battles[d] = out.battles.get(d, 0) + n
        out.player_days.extend(c.player_days)
    return out


def compute_days(
    storage: Any, days: Sequence[date], expected: dict[date, int] | None = None,
) -> DailyCounts:
    """M28–M34 sur les jours `days`, combats lus **jour par jour** (`battles_between(d, d + 1)`, mémoire
    bornée à un jour, ARCHITECTURE §11.10) : `n(p, d)` ne dépend que des combats du jour `d`.
    `expected` (simulation, B17) : rempli de `expected_top_decks` calculé sur les **mêmes** combats lus."""
    parts = []
    for d in days:
        rows = storage.battles_between(day_start(d), day_start(d) + _DAY)
        if expected is not None:
            rows = list(rows)
            for day, value in expected_top_decks(rows).items():
                expected[day] = expected.get(day, 0) + value
        parts.append(compute_daily(rows))
    return merge_counts(parts)


def expected_top_decks(
    battles: Iterable[BattleRow], *, cap: int = config.PER_PLAYER_DAILY_CAP,
    cap_enabled: bool = config.PER_PLAYER_DAILY_CAP_ENABLED,
    battle_types: Sequence[str] = config.CARD_STATS_BATTLE_TYPES,
) -> dict[date, int]:
    """Contrôle `--dry-run` (M38 v2.13, B17), **indépendant** de `compute_daily` : par jour UTC,
    `Σ_p min(n(p, d), cap)` (`Σ n` si la pondération est désactivée), `n` = côtés du joueur `p` de rang
    stocké ≤ RANKING_TARGET_SIZE ce jour-là. C'est la valeur attendue du `decks` pondéré du segment
    `RANKING_TARGET_SIZE`, saisons du jour sommées."""
    n: dict[tuple[str, date], int] = defaultdict(int)
    for row in battles:
        if row.battle_type not in battle_types:
            continue
        for tag, rank in ((row.tag_a, row.rank_a), (row.tag_b, row.rank_b)):
            if rank is not None and 0 < rank <= config.RANKING_TARGET_SIZE:
                n[(tag, row.battle_time.date())] += 1
    out: dict[date, int] = {}
    for (_, day), count in n.items():
        out[day] = out.get(day, 0) + (min(count, cap) if cap_enabled else count)
    return out


def cap_check(
    days: Sequence[date], before: Sequence[dict[str, Any]], after: Sequence[dict[str, Any]],
    expected: dict[date, int],
) -> list[dict[str, Any]]:
    """`--dry-run` (M38 v2.13, B17) : par jour, `decks` pondéré du segment RANKING_TARGET_SIZE (lignes
    recalculées, saisons du jour sommées) contre `Σ min(n, cap)` recalculé sur les mêmes combats
    (`expected_top_decks`), à la tolérance `WEIGHT_TOL_PER_TERM × (lignes + 1)` (M33 (3)). L'ancien
    `decks` stocké est rendu **pour information** : les combats arrivés depuis son calcul l'écartent
    légitimement de la nouvelle valeur ; il n'entre pas dans `ok`."""
    top = config.RANKING_TARGET_SIZE
    new: dict[date, list[Any]] = defaultdict(list)
    old: dict[date, list[dict[str, Any]]] = defaultdict(list)
    for r in after:
        if r["segment"] == top:
            new[_as_date(r["day"])].append(r["decks"])
    for r in before:
        if r["segment"] == top:
            old[_as_date(r["day"])].append(r)
    out = []
    for d in days:
        if d not in new and d not in expected:
            continue
        values = [_num(v, False) for v in new.get(d, [])]
        decks = sum(values, Decimal(0))
        want = expected.get(d, 0)
        ok = abs(decks - want) <= _tolerance(False, len(values) + 1)
        olds = old.get(d, [])
        out.append({"day": d.isoformat(), "decks_after": decks, "expected": want, "ok": ok,
                    "decks_stored": sum((_num(r["decks"], False) for r in olds), Decimal(0)) if olds else None,
                    "method_stored": sorted({r.get("method") or LEGACY_METHOD for r in olds}) if olds else []})
    return out


def _preview(
    days: Sequence[date], before: Sequence[dict[str, Any]], after: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """`--dry-run` : par (jour, saison, segment), `decks` avant → après, `sides_raw`,
    `weight_removed_share`, méthode des lignes actuelles (information ; le contrôle Top 1000 est
    `cap_check`, B17)."""
    old = {(r["season_id"], _as_date(r["day"]), r["segment"]): r for r in before}
    out = []
    for r in after:
        key = (r["season_id"], _as_date(r["day"]), r["segment"])
        o = old.get(key)
        out.append({"day": key[1].isoformat(), "season_id": key[0], "segment": key[2],
                    "method_before": None if o is None else (o.get("method") or LEGACY_METHOD),
                    "decks_before": None if o is None else o["decks"], "decks_after": r["decks"],
                    "sides_raw_before": None if o is None else o.get("sides_raw"),
                    "sides_raw": r["sides_raw"],
                    "weight_removed_share": weight_removed_share(r["decks"], r["sides_raw"]),
                    "decks_n_eff_kish": n_eff(r["decks"], r["decks_w2"], "kish") if r["decks"] else None})
    return out


def run_collect(
    storage: Any, now: datetime, root: Path | None = None, git_sha: str | None = None, *, dry_run: bool = False,
) -> dict[str, Any]:
    """Effets (collecte MVP) : lit les passages et les combats, réécrit les jours `D − 2 … D` ;
    si `root` est donné, écrit aussi le snapshot de `D` et les séries des saisons recalculées.

    M41 v2.13 (ARCHITECTURE §11.10) : si une ligne de la saison de `D` (jours ≥ `C`) porte une autre
    méthode que `CARD_STATS_METHOD`, **toute la saison** est recalculée (jours ≥ `C`), en une
    transaction, et les snapshots conservés de la saison d'une autre méthode sont régénérés.
    `dry_run` : tout le calcul, aucune écriture (ni tables, ni fichiers) ; le résumé dit ce qui serait
    écrit (`preview`, `violations`, `written`)."""
    started = time_module.monotonic()
    state = effective_cutoff(storage, now)  # coupure effective C (garde de gel, M27)
    cutoff = state.effective
    runs = storage.list_runs(cutoff - _DAY, now + timedelta(microseconds=1))
    exploited = [r.started_at for r in runs if r.status in _EXPLOITED]
    reference = reference_day(exploited)
    summary: dict[str, Any] = {"reference_day": None, "days": [], "stats_rows": 0, "totals_rows": 0,
                               "written": [], "dry_run": dry_run, "season_recompute": None, "regenerated": [],
                               "violations": [], "preview": [], "cap_check": []}
    if reference is None:
        return summary
    summary["reference_day"] = reference.isoformat()
    season = day_parts(reference)[-1][0]
    season_first = season_bounds(season)[0].date()
    since = max(first_day_from(cutoff), season_first)
    others = sorted(storage.card_daily_methods(season, since) - {config.CARD_STATS_METHOD})
    first = None
    if others:
        first = season_first
        summary["season_recompute"] = {"season": season, "methods_found": others}
    days = recompute_days(reference, cutoff, pending_reset=pending_reset_day(state, now), first=first)
    if summary["season_recompute"] is not None:
        summary["season_recompute"]["days"] = [d.isoformat() for d in days]
    counts = DailyCounts()
    fresh: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None
    if days:
        expected: dict[date, int] | None = {} if dry_run else None
        counts = compute_days(storage, days, expected)
        stats, totals = daily_rows(counts, config.config_hash(), now)
        errors = row_invariants(counts, stats, totals)
        summary["violations"] = errors
        if errors and not dry_run:
            raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
        if dry_run:
            _, before = storage.get_card_daily(days[0], days[-1] + _DAY)
            before = [r for r in before if _as_date(r["day"]) in set(days)]
            summary["preview"] = _preview(days, before, totals)
            summary["cap_check"] = cap_check(days, before, totals, expected or {})
            fresh = (stats, totals)
        else:
            storage.upsert_card_daily(days, stats, totals)
        summary.update(days=[d.isoformat() for d in days], stats_rows=len(stats), totals_rows=len(totals))
    if root is not None:
        written, regenerated = publish_collect(
            storage, reference, days, counts.battles, now, root, git_sha, max(exploited), cutoff,
            fresh=fresh, dry_run=dry_run)
        summary["written"] = [str(p) for p in written]
        summary["regenerated"] = regenerated
    summary["duration_s"] = round(time_module.monotonic() - started, 3)
    return summary


def publish_collect(
    storage: Any, reference: date, recomputed: Sequence[date], battles_per_day: dict[date, int],
    now: datetime, root: Path, git_sha: str | None, last_run_at: datetime, cutoff: datetime | None = None,
    *, fresh: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None, dry_run: bool = False,
) -> tuple[list[Path], list[str]]:
    """Snapshot de `D` et séries des saisons touchées par le recalcul, lus dans `card_daily_*` et
    `quality_daily` (jour sans ligne `quality_daily` : invalide). `fresh` (simulation) : lignes calculées
    des jours `recomputed`, qui remplacent celles des tables. M41 v2.13 (3) : chaque snapshot conservé de
    la saison de `D` (`d < D`) d'une autre méthode est régénéré avec la référence `d` (données actuelles,
    `last_run_at` repris de l'ancien fichier). Rend (fichiers écrits, jours régénérés)."""
    season = day_parts(reference)[-1][0]
    seasons = sorted({season} | {sid for d in recomputed for sid, _, _ in day_parts(d)})
    since = min(season_bounds(s)[0].date() for s in seasons)
    stats, totals = storage.get_card_daily(since, reference + _DAY)
    rec = set(recomputed)
    if fresh is not None:
        stats = [r for r in stats if _as_date(r["day"]) not in rec] + list(fresh[0])
        totals = [r for r in totals if _as_date(r["day"]) not in rec] + list(fresh[1])
    status: dict[date, list[str]] = {}
    d = since
    while d <= reference:
        q = storage.get_quality_daily(d)
        if q is not None:
            status[d] = [] if q.get("is_valid") else [str(r) for r in (q.get("reasons") or ["is_valid = false"])]
        d += _DAY
    data = card_data(stats, totals, status)
    catalog = load_catalog(root)

    def snapshot_at(day: date, rows_days: set[date], last_run: datetime | None) -> dict[str, Any]:
        cal_stats = [r for r in stats if _as_date(r["day"]) in rows_days]
        cal_totals = [r for r in totals if _as_date(r["day"]) in rows_days]
        return build_snapshot(
            data, day, now=now, source=SOURCE_COLLECT, certified=True, last_run_at=last_run,
            git_sha=git_sha, catalog=catalog, calibration_=calibration(cal_stats, cal_totals, battles_per_day))

    window_days = set(recompute_days(reference, cutoff)) if cutoff is not None else rec
    snapshot = snapshot_at(reference, rec & window_days if rec else rec, last_run_at)
    extra, regenerated = [], []
    snap_dir = root / config.DATA_SNAPSHOTS_DIR
    for path in sorted(snap_dir.glob("*.json")) if snap_dir.is_dir() else []:
        try:
            old_day = date.fromisoformat(path.stem)
            old = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if old_day >= reference or old.get("season_id") != season or snapshot_method(old) == config.CARD_STATS_METHOD:
            continue
        last = old.get("last_run_at")
        last_t = datetime.fromisoformat(last.replace("Z", "+00:00")) if isinstance(last, str) else None
        old_window = set(recompute_days(old_day, cutoff)) if cutoff is not None else {old_day}
        extra.append(snapshot_at(old_day, old_window, last_t))
        regenerated.append(old_day.isoformat())
    series = {}
    for s in seasons:
        last_day = (season_bounds(s)[1] - timedelta(microseconds=1)).date()
        series[s] = build_series(data, s, min(reference, last_day), now=now, source=SOURCE_COLLECT, certified=True)
    return publish(root, snapshot, series, extra, dry_run=dry_run), regenerated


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
    errors = row_invariants(counts, stats, totals)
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


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def cap_check_failures(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Jours du contrôle Top 1000 en échec (B17) : seul ce contrôle et les invariants M33 font échouer
    `--dry-run`."""
    return [c for c in summary.get("cap_check") or [] if not c["ok"]]


def print_summary(summary: dict[str, Any]) -> None:
    """Résumé imprimé (ARCHITECTURE §11.10, 5 ; `--dry-run` : aperçu par jour et par segment)."""
    if summary.get("dry_run"):
        print("analyze : SIMULATION (--dry-run) — aucune écriture (tables et fichiers inchangés)")
    rec = summary.get("season_recompute")
    if rec is not None:
        print(f"recalcul de saison {rec['season']} : méthode(s) trouvée(s) {', '.join(rec['methods_found'])} "
              f"→ {config.CARD_STATS_METHOD} ; jours {rec['days'][0] if rec['days'] else '—'} … "
              f"{rec['days'][-1] if rec['days'] else '—'} ({len(rec['days'])})")
    verb = "seraient écrits" if summary.get("dry_run") else "écrits"
    print(f"analyze : D = {summary['reference_day']} ; jours recalculés {summary['days']} ; "
          f"{summary['stats_rows']} lignes cartes, {summary['totals_rows']} lignes de totaux ; "
          f"fichiers {verb} : {len(summary['written'])}")
    if summary.get("regenerated"):
        print(f"snapshots régénérés (autre méthode) : {', '.join(summary['regenerated'])}")
    print(f"invariants M33 : {len(summary.get('violations') or [])} violation(s)"
          + (f" ; ex. {summary['violations'][:3]}" if summary.get("violations") else ""))
    preview = summary.get("preview") or []
    if preview:
        print("jour       saison  segment  méthode avant   decks avant → après        sides_raw (avant)  "
              "part retirée  n_eff(decks)")
        for p in preview:
            print(f"{p['day']} {p['season_id']} {p['segment']:>7}  {_fmt(p['method_before']):<14} "
                  f"{_fmt(p['decks_before']):>12} → {_fmt(p['decks_after']):<12} "
                  f"{p['sides_raw']:>8} ({_fmt(p['sides_raw_before'])})  {_fmt(p['weight_removed_share'])}  "
                  f"{_fmt(p['decks_n_eff_kish'])}")
    checks = summary.get("cap_check") or []
    if checks:
        cap = config.PER_PLAYER_DAILY_CAP if config.PER_PLAYER_DAILY_CAP_ENABLED else "∞"
        failed = cap_check_failures(summary)
        print(f"contrôle Top {config.RANKING_TARGET_SIZE} (M38 v2.13) : decks pondéré = Σ min(n, {cap}) recalculé "
              f"sur les mêmes combats : {len(checks) - len(failed)} / {len(checks)} jour(s)"
              + (f" ; ÉCHECS : {[(c['day'], _fmt(c['decks_after']), c['expected']) for c in failed]}"
                 if failed else ""))
        for c in checks:
            line = (f"  {c['day']} : decks {_fmt(c['decks_after'])} ; Σ min(n, {cap}) {c['expected']} ; "
                    f"{'OK' if c['ok'] else 'ÉCHEC'}")
            if c["decks_stored"] is not None:
                line += f" ; ancien stocké ({', '.join(c['method_stored'])}) : {_fmt(c['decks_stored'])}"
                if c["decks_stored"] != c["decks_after"]:
                    line += " ; écart dû aux données arrivées depuis (information, pas un échec)"
            print(line)
    if "duration_s" in summary:
        print(f"durée du calcul : {summary['duration_s']} s")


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
    parser.add_argument("--dry-run", action="store_true",
                        help="mode collect : tout le calcul, aucune écriture (tables et fichiers) ; résumé détaillé")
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
        if args.dry_run:
            parser.error("--dry-run : mode collect seulement")
    elif args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    try:
        if args.source == "j0":
            return run_j0(Path(args.runs), Path(args.raw_dir) if args.raw_dir else None,
                          Path(args.root or "."), current, args.git_sha)
        from tracker.storage import open_storage

        storage = open_storage(args.storage, args.data_dir)
        try:
            summary = run_collect(storage, current, Path(args.root) if args.root else None, args.git_sha,
                                  dry_run=args.dry_run)
        finally:
            storage.close()
        if summary["reference_day"] is None:
            cli.gh_warning("tracker.analyze : aucun passage ok/degraded, aucun jour clos (M41)")
        print_summary(summary)
        if args.dry_run and summary["violations"]:
            cli.gh_error(f"tracker.analyze --dry-run : {len(summary['violations'])} violation(s) d'invariants M33")
            return 1
        if args.dry_run and cap_check_failures(summary):
            cli.gh_error(f"tracker.analyze --dry-run : contrôle Top {config.RANKING_TARGET_SIZE} en échec sur "
                         f"{len(cap_check_failures(summary))} jour(s) (decks pondéré ≠ Σ min(n, cap))")
            return 1
    except Exception as exc:  # noqa: BLE001 - échec du calcul : seul cas de code non nul
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.analyze : échec du calcul ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
