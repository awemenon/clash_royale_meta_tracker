"""Bilan de saison : calcul pur (spec v2.18 §10 bis, M49–M60 ; ARCHITECTURE §12.3, §12.4) [T61 ; T62, T63].

Partie **pure** (aucun réseau, aucun stockage, `battles` jamais lue) : les combats viennent du rejeu de
l'archive (`tracker.season_replay.SeasonBattles.battles()`, M50), la validité des jours d'une entrée
passée en paramètre (lignes `quality_daily`, lues par l'appelant, ex. `quality_daily_between`, T64).

T61 (ce module, état actuel) :

- **M49** (`season_block`) : jours de la saison `date(debut(s))` … `d_R'`, `days_total`, `days_valid`
  (une date sans ligne `quality_daily` n'est pas valide), `first_data_day` / `last_data_day` /
  `coverage` / `no_data_ranges` **sur les jours valides** (v2.17, D141 (4)), `days_with_battles`
  (informatif : Top `max(SEGMENT_BOUNDS)` à `decks > 0`, valides ou non), `publishable`.
- **M51** (`cards_block`) : jour par jour par `analyze.compute_daily` / `daily_rows` (règles M28–M44, poids
  exacts, arrondi unique à 6 décimales), puis fenêtre `season` de M35 (`analyze.window`, rapport des
  sommes des valeurs arrondies, jours invalides exclus) et métriques `analyze.card_window_metrics` ;
  valeurs sous seuil à `null` avec leur `n` (P3).
- **M52** (`rank_windows`, `competition_ranks`, `rank_summary`, `season_trend`) : rangs sur les fenêtres
  complètes de `SEASON_TREND_WINDOW_DAYS` jours (M35 telle quelle), tendance par `analyze.trend_signal`.
- **M57** (`global_block`) : comptes entiers (`battles`, `players`, `decks_distinct`, `battles_season`),
  diversité (inverse de Simpson), `top10_deck_share`, élixir, références de saison.

À venir : T62 (M53 decks, M54 archétypes, M55 familles, M56 paires : blocs `decks`, `archetypes`,
`win_conditions`, `pairs`, à partir de `SegmentSides` qui garde déjà par deck les cartes, Σw et les tags
distincts) ; T63 (M58 `comparability`, `vs_previous`, M59 `validation`, écriture, schéma).

Exclusion des jours invalides (M50) : elle vaut pour **toutes** les grandeurs (comptes entiers compris),
sauf les fenêtres de 7 jours de M52 qui suivent M35. Aucun tag n'est écrit : les ensembles de tags ne
servent qu'aux comptes entiers, en mémoire. Résultat indépendant de l'ordre des combats (M50).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from typing import Any

from tracker import analyze, config
from tracker.analyze import CardData, DailyCounts, Window
from tracker.models import BattleRow

_DAY = timedelta(days=1)
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# M57 : `top10_deck_share` — le nombre de decks est fixé par le nom du champ de la spec (aucune clé de
# config ; voir « Écarts / propositions GDD » du lot L107).
TOP_DECKS_SHARE_N = 10

COVERAGE_COMPLETE = "complete"
COVERAGE_PARTIAL = "partial"
TREND_NONE = "none"
TREND_NOT_COMPUTABLE = "not_computable"

# Champs d'une carte (M51) écrits seulement si `games_wr ≥ WINRATE_MIN_GAMES` (P3), sinon `null`.
_WINRATE_FIELDS = ("winrate", "winrate_ci", "ref_c", "ref_stratified", "wr_rel", "wr_rel_ci")
_WINRATE_IN_FIELDS = ("winrate_in", "winrate_in_ci")
_USAGE_FIELDS = ("usage", "usage_ci")
_CARD_RATIOS = ("mirror_rate", "evo_share", "hero_share")
_REFERENCE_FIELDS = ("ref_wr", "ref_wr_n", "ref_wr_ci", "ref_wr_in", "ref_wr_in_n", "ref_wr_in_ci",
                     "ref_wr_out", "ref_wr_out_n", "ref_wr_out_ci", "stratified")
_TREND_FIELDS = ("u0", "u1", "delta", "rel_delta", "z", "a0", "n0", "a1", "n1")


# ---------------------------------------------------------------------------
# Jours de la saison et validité (M49)
# ---------------------------------------------------------------------------


def iso_time(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def season_days(season_id: str) -> list[date]:
    """Jours UTC de la saison : `date(debut(s))` … `d_R'` inclus (premier et dernier partiels, M49)."""
    start, end = analyze.season_bounds(season_id)
    first, last = start.date(), end.date()
    return [first + timedelta(days=k) for k in range((last - first).days + 1)]


def _as_date(value: date | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


QualityInput = Mapping[date, Mapping[str, Any]] | Iterable[Mapping[str, Any]]


def day_status(quality_rows: QualityInput) -> dict[date, list[str]]:
    """Lignes `quality_daily` → statut des jours au format de `analyze.CardData.status` (`[]` : valide ;
    motifs sinon). Un jour absent reste invalide (M49). Entrée : le résultat de
    `Storage.quality_daily_between` (`{date: ligne}`, T64) ou une suite de lignes à clé `day`."""
    pairs = (((d, q) for d, q in quality_rows.items()) if isinstance(quality_rows, Mapping)
             else ((q["day"], q) for q in quality_rows))
    status: dict[date, list[str]] = {}
    for day, q in pairs:
        d = _as_date(day)
        status[d] = [] if q.get("is_valid") else [str(r) for r in (q.get("reasons") or ["is_valid = false"])]
    return status


def day_ranges(days: Sequence[date]) -> list[list[str]]:
    """Jours consécutifs regroupés (format de H1) : `[[du, au], …]` en ISO, dans l'ordre ; un jour isolé
    donne `[d, d]`."""
    out: list[list[date]] = []
    for d in sorted(days):
        if out and d - out[-1][1] == _DAY:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [[a.isoformat(), b.isoformat()] for a, b in out]


# ---------------------------------------------------------------------------
# Côtés comptés de la saison, par segment (M53–M57 : comptes entiers, decks, élixir)
# ---------------------------------------------------------------------------


@dataclass
class SegmentSides:
    """Agrégats d'un segment sur les côtés comptés (M28–M30) des **jours valides** de la saison `s`.

    `deck_appearances` : par `deck_hash`, Σw arrondie à `WEIGHT_DECIMALS` **chaque jour** puis sommée
    (M50 : comptes arrondis jour par jour, puis sommés). Les ensembles de tags ne sont jamais écrits.
    T62 : `deck_cards`, `deck_appearances` et `deck_players` portent M53, M54 et M56."""

    battles: set[int] = field(default_factory=set)
    players: set[str] = field(default_factory=set)
    deck_appearances: dict[int, Decimal] = field(default_factory=dict)
    deck_cards: dict[int, tuple[int, ...]] = field(default_factory=dict)
    deck_players: dict[int, set[str]] = field(default_factory=dict)
    weight: Fraction = Fraction(0)  # Σw exacte des côtés comptés
    elixir_weight: Fraction = Fraction(0)  # Σw des côtés d'élixir défini (au moins une carte de coût connu)
    elixir_sum: Fraction = Fraction(0)  # Σ w × élixir moyen du deck
    elixir_partial: Fraction = Fraction(0)  # Σw des côtés avec au moins une carte sans coût


def deck_elixir(deck: Sequence[int], catalog: Mapping[int, Mapping[str, Any]]) -> tuple[Fraction | None, bool]:
    """M57 : (coût moyen exact des cartes de coût connu, au moins une carte sans coût). Une carte sans
    `elixirCost` (Miroir) ou absente du référentiel est exclue de la moyenne ; aucune connue → `None`."""
    costs = [catalog.get(c, {}).get("elixirCost") for c in deck]
    known = [int(c) for c in costs if c is not None]
    return (Fraction(sum(known), len(known)) if known else None), len(known) < len(deck)


def elixir_summary(sides: Iterable[tuple[Any, Fraction | None, bool]]) -> tuple[float | None, float | None]:
    """M57 : `(elixir_avg, elixir_partial_share)` de côtés `(w, coût moyen du deck, partiel)` :
    moyenne pondérée par `w` des côtés de coût défini ; part pondérée des côtés partiels."""
    agg = SegmentSides()
    for w, cost, partial in sides:
        _add_elixir(agg, Fraction(w), cost, partial)
    return _elixir_out(agg)


def _add_elixir(agg: SegmentSides, w: Fraction, cost: Fraction | None, partial: bool) -> None:
    agg.weight += w
    if cost is not None:
        agg.elixir_weight += w
        agg.elixir_sum += w * cost
    if partial:
        agg.elixir_partial += w


def _elixir_out(agg: SegmentSides) -> tuple[float | None, float | None]:
    avg = float(agg.elixir_sum / agg.elixir_weight) if agg.elixir_weight else None
    partial = float(agg.elixir_partial / agg.weight) if agg.weight else None
    return avg, partial


def _accumulate_day(
    rows: Sequence[BattleRow], start: datetime, end: datetime, segments: dict[int, SegmentSides],
    elixir_of: Callable[[tuple[int, ...]], tuple[Fraction | None, bool]],
) -> int:
    """Côtés comptés d'un jour **valide** (combats de `CARD_STATS_BATTLE_TYPES`). Le poids M30 est
    celui de `analyze` (`player_day_counts`, `weight_of`), calculé sur **tous** les côtés du jour (y
    compris ceux de l'autre saison le jour du reset, M30) ; seuls les combats de `[start, end)` sont
    comptés. Rend le nombre de combats de la saison retenus ce jour (`battles_season`, M57)."""
    kept = [r for r in rows if r.battle_type in config.CARD_STATS_BATTLE_TYPES]
    sides = [(r, s, h) for r in kept for s, h in zip(analyze.sides_of(r), (r.deck_hash_a, r.deck_hash_b))]
    n_of = analyze.player_day_counts(s for _, s, _ in sides)
    weights: dict[int, Fraction] = {}
    day_decks: dict[tuple[int, int], Counter[Fraction]] = defaultdict(Counter)
    day_elixir: dict[tuple[int, Fraction | None, bool], Counter[Fraction]] = defaultdict(Counter)
    for row, side, h in sides:
        if not (start <= row.battle_time < end) or not analyze.is_ranked(side.rank):
            continue
        n = n_of[(side.tag, side.battle_time.date())]
        w = weights.get(n)
        if w is None:
            w = weights[n] = analyze.weight_of(n)
        cost, partial = elixir_of(side.deck)
        for bound, agg in segments.items():
            if not analyze.in_segment(side.rank, bound):
                continue
            agg.battles.add(row.battle_id)
            agg.players.add(side.tag)
            agg.deck_cards.setdefault(h, side.deck)
            agg.deck_players.setdefault(h, set()).add(side.tag)
            day_decks[(bound, h)][w] += 1
            day_elixir[(bound, cost, partial)][w] += 1
    for (bound, h), by_w in day_decks.items():
        agg = segments[bound]
        value = analyze.round_weight(sum((count * w for w, count in by_w.items()), Fraction(0)))
        agg.deck_appearances[h] = agg.deck_appearances.get(h, Decimal(0)) + value
    for (bound, cost, partial), by_w in day_elixir.items():
        _add_elixir(segments[bound], sum((count * w for w, count in by_w.items()), Fraction(0)), cost, partial)
    return sum(1 for r in kept if start <= r.battle_time < end)


# ---------------------------------------------------------------------------
# Calcul de la saison (état intermédiaire réutilisé par T62, T63)
# ---------------------------------------------------------------------------


@dataclass
class SeasonComputation:
    """Tout ce qu'il faut pour écrire les blocs du bilan, calculé une fois.

    `counts` : comptes quotidiens exacts de **tous** les jours de la saison (valides ou non, M49
    `days_with_battles`) ; `data` : lignes quotidiennes arrondies (`daily_rows`) et statut des jours,
    lues par les fenêtres de M35 ; `segments` : côtés comptés des jours valides seulement."""

    season_id: str
    start: datetime  # debut(s)
    end: datetime  # debut(s + 1)
    days: list[date]
    bounds: tuple[int, ...]
    counts: DailyCounts
    data: CardData
    segments: dict[int, SegmentSides]
    battles_season: int
    catalog: Mapping[int, Mapping[str, Any]]

    def valid(self, d: date) -> bool:
        return self.data.valid(d)

    @property
    def valid_days(self) -> list[date]:
        return [d for d in self.days if self.valid(d)]

    @property
    def publishable(self) -> bool:
        return len(self.valid_days) >= config.SEASON_PUBLISH_MIN_VALID_DAYS

    def season_window(self, bound: int) -> Window:
        """Fenêtre `season` de M35 (jours valides à `decks > 0` sommés) finissant à `d_R'`."""
        return analyze.window(self.data, self.season_id, bound, self.days[-1], None)


def compute_season(
    season_id: str, battles: Iterable[BattleRow], quality_rows: QualityInput, *,
    catalog: Mapping[int, Mapping[str, Any]], bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> SeasonComputation:
    """Calcul jour par jour (M50) : combats des jours `date(debut(s))` … `d_R'` (les autres sont
    ignorés), groupés par jour UTC ; pour chaque jour, `analyze.compute_daily` (tous les jours, pour M49)
    et, si le jour est valide, les côtés comptés de la saison (M53–M57). `quality_rows` : lignes
    `quality_daily` des jours de la saison (entrée, jamais lue ici dans le stockage)."""
    analyze.check_supported_config()
    start, end = analyze.season_bounds(season_id)
    days = season_days(season_id)
    status = day_status(quality_rows)
    by_day: dict[date, list[BattleRow]] = defaultdict(list)
    for row in battles:
        d = row.battle_time.date()
        if days[0] <= d <= days[-1]:
            by_day[d].append(row)
    segments = {b: SegmentSides() for b in sorted(bounds)}
    elixir_cache: dict[tuple[int, ...], tuple[Fraction | None, bool]] = {}

    def elixir_of(deck: tuple[int, ...]) -> tuple[Fraction | None, bool]:
        hit = elixir_cache.get(deck)
        if hit is None:
            hit = elixir_cache[deck] = deck_elixir(deck, catalog)
        return hit

    parts: list[DailyCounts] = []
    battles_season = 0
    for d in sorted(by_day):
        rows = by_day[d]
        parts.append(analyze.compute_daily(rows, bounds=tuple(sorted(bounds))))
        if status.get(d) == []:
            battles_season += _accumulate_day(rows, start, end, segments, elixir_of)
    counts = analyze.merge_counts(parts)
    stats, totals = analyze.daily_rows(counts, config.config_hash(), start)
    data = analyze.card_data(stats, totals, status)
    return SeasonComputation(season_id, start, end, days, tuple(sorted(bounds)), counts, data, segments,
                             battles_season, catalog)


# ---------------------------------------------------------------------------
# M49 — bloc `season`
# ---------------------------------------------------------------------------


def season_block(comp: SeasonComputation) -> dict[str, Any]:
    top = max(comp.bounds)
    with_battles = [d for d in comp.days
                    if (t := comp.data.totals.get((comp.season_id, d, top))) is not None and t["decks"] > 0]
    valid = comp.valid_days
    invalid = [d for d in comp.days if not comp.valid(d)]
    return {
        "debut": iso_time(comp.start),
        "fin": iso_time(comp.end),
        "days_total": len(comp.days),
        "days_valid": len(valid),
        "days_with_battles": len(with_battles),
        "first_data_day": valid[0].isoformat() if valid else None,
        "last_data_day": valid[-1].isoformat() if valid else None,
        "coverage": COVERAGE_PARTIAL if len(valid) < len(comp.days) else COVERAGE_COMPLETE,
        "invalid_days_with_battles": [d.isoformat() for d in with_battles if not comp.valid(d)],
        "no_data_ranges": day_ranges(invalid),
        "publishable": comp.publishable,
    }


# ---------------------------------------------------------------------------
# M52 — rangs et tendance de saison
# ---------------------------------------------------------------------------


def competition_ranks(usages: Mapping[int, float]) -> dict[int, int]:
    """M52 : rang = 1 + nombre de cartes d'usage strictement supérieur (ex aequo : 1, 2, 2, 4)."""
    ordered = sorted(usages.values(), reverse=True)
    first_index: dict[float, int] = {}
    for i, u in enumerate(ordered):
        first_index.setdefault(u, i)
    return {card: first_index[u] + 1 for card, u in usages.items()}


@dataclass
class RankWindow:
    end: date
    window: Window
    ranks: dict[int, int]


def rank_windows(comp: SeasonComputation, bound: int) -> list[RankWindow]:
    """M52 : fenêtres de `SEASON_TREND_WINDOW_DAYS` jours **complètes** (M35) de la saison, dans l'ordre ;
    cartes d'`appearances > 0` classées par `usage_7` à 6 décimales."""
    out = []
    for d in comp.days:
        win = analyze.window(comp.data, comp.season_id, bound, d, config.SEASON_TREND_WINDOW_DAYS)
        if not win.complete:
            continue
        decks = win.totals["decks"]
        usages = {c: round(float(v["appearances"]) / float(decks), analyze.RATIO_DIGITS)
                  for c, v in win.cards.items() if v["appearances"] > 0}
        out.append(RankWindow(d, win, competition_ranks(usages)))
    return out


def rank_summary(series: Sequence[tuple[date, int | None]]) -> dict[str, Any]:
    """M52 : `series` = (dernier jour, rang ou `None` si absente) de chaque fenêtre complète, dans
    l'ordre. Début / fin = première / dernière fenêtre (`null` si la carte en est absente) ; pic = plus
    petit rang, au **premier** jour où il est atteint."""
    out: dict[str, Any] = dict.fromkeys(("rank_start", "rank_start_day", "rank_end", "rank_end_day",
                                         "rank_peak", "rank_peak_day"))
    if not series:
        return out
    for key, (d, rank) in (("rank_start", series[0]), ("rank_end", series[-1])):
        if rank is not None:
            out[key], out[f"{key}_day"] = rank, d.isoformat()
    present = [(rank, d) for d, rank in series if rank is not None]
    if present:
        best = min(rank for rank, _ in present)
        out["rank_peak"] = best
        out["rank_peak_day"] = next(d for rank, d in present if rank == best).isoformat()
    return out


def _window_range(win: Window) -> list[str]:
    return [win.days[0].isoformat(), win.end.isoformat()]


def windows_disjoint(first: Window, last: Window) -> bool:
    """M52 : tendance calculable seulement si les fenêtres « début » et « fin » sont disjointes."""
    return bool(first.days) and bool(last.days) and last.days[0] > first.end


def trend_entry(a0: Any, n0: Any, a1: Any, n1: Any, start_range: Sequence[str],
                end_range: Sequence[str]) -> dict[str, Any]:
    """M52 : test de M39 (`analyze.trend_signal`) sur les fenêtres début / fin. `"up"` / `"down"` avec
    `u0, u1, delta, rel_delta, z, a0, n0, a1, n1` et les deux plages ; sinon `"none"`, aucun chiffre
    (P3)."""
    sig = analyze.trend_signal(a0, n0, a1, n1)
    if sig is None:
        return {"trend_status": TREND_NONE}
    trend = {k: sig[k] for k in _TREND_FIELDS}
    trend.update(start_window=list(start_range), end_window=list(end_range))
    return {"trend_status": sig["direction"], "trend": trend}


def season_trend(card: int, windows: Sequence[RankWindow]) -> dict[str, Any]:
    if not windows or not windows_disjoint(windows[0].window, windows[-1].window):
        return {"trend_status": TREND_NOT_COMPUTABLE}
    first, last = windows[0].window, windows[-1].window
    a0 = first.cards.get(card, {}).get("appearances", 0)
    a1 = last.cards.get(card, {}).get("appearances", 0)
    return trend_entry(a0, first.totals["decks"], a1, last.totals["decks"],
                       _window_range(first), _window_range(last))


# ---------------------------------------------------------------------------
# M51 — bloc `cards`
# ---------------------------------------------------------------------------


def card_entry(metrics: dict[str, Any], days_present: int) -> dict[str, Any]:
    """M51 : une carte d'un segment, valeurs sous seuil à `null` avec leur `n` (P3) : usage sous
    `USAGE_MIN_DECKS` (`decks`), winrate / `ref_c` / `wr_rel` sous `WINRATE_MIN_GAMES` (`games_wr`),
    `winrate_in` sous le même seuil sur `g_in`."""
    out: dict[str, Any] = {k: metrics[k] for k in analyze.STATS_COUNTS}
    out.update(card_id=metrics["card_id"], days_present=days_present, decks=metrics["decks"],
               games_wr=metrics["games_wr"], g_in=metrics["g_in"],
               low_confidence=bool(metrics["games_wr"] < config.WINRATE_CONFIDENT_GAMES))
    shown_usage = metrics["decks"] >= config.USAGE_MIN_DECKS
    shown_wr = metrics["games_wr"] >= config.WINRATE_MIN_GAMES
    shown_in = metrics["g_in"] >= config.WINRATE_MIN_GAMES
    for keys, shown in ((_USAGE_FIELDS, shown_usage), (_WINRATE_FIELDS, shown_wr), (_WINRATE_IN_FIELDS, shown_in)):
        for k in keys:
            out[k] = metrics[k] if shown else None
    for k in _CARD_RATIOS:
        out[k] = metrics[k]
    return out


def cards_block(comp: SeasonComputation, bound: int) -> list[dict[str, Any]]:
    """M51, M52 : cartes d'`appearances > 0` sur la saison (jours valides), triées par `card_id`."""
    win = comp.season_window(bound)
    _, metrics = analyze.window_cards(win)
    present: Counter[int] = Counter()
    for d in win.used:
        for card, c in comp.data.stats.get((comp.season_id, d, bound), {}).items():
            if c["appearances"] > 0:
                present[card] += 1
    windows = rank_windows(comp, bound)
    out = []
    for card in sorted(metrics):
        m = {"card_id": card, **metrics[card]}
        if not m["appearances"] > 0:
            continue
        entry = card_entry(m, present[card])
        entry.update(rank_summary([(w.end, w.ranks.get(card)) for w in windows]))
        entry.update(season_trend(card, windows))
        out.append(entry)
    return out


# ---------------------------------------------------------------------------
# M57 — bloc `global`
# ---------------------------------------------------------------------------


def inverse_simpson(values: Iterable[Any], total: Any) -> float | None:
    """M57 : `1 / Σ (v_i / total)²`, exact (`Fraction`) puis converti ; `None` si `total ≤ 0`."""
    total_f = Fraction(total)
    if total_f <= 0:
        return None
    s = sum((Fraction(v) * Fraction(v) for v in values), Fraction(0)) / (total_f * total_f)
    return float(1 / s) if s else None


def top_decks_share(deck_appearances: Mapping[int, Any], decks: Any, n: int = TOP_DECKS_SHARE_N) -> float | None:
    """M57 : Σ des `appearances` des `n` decks les plus joués (puis `deck_hash` croissant) / `decks`."""
    if not decks:
        return None
    top = sorted(deck_appearances.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return float(sum((Fraction(v) for _, v in top), Fraction(0)) / Fraction(decks))


def global_block(comp: SeasonComputation, bound: int) -> dict[str, Any]:
    """M57 par segment : sommes de saison (fenêtre `season`), comptes entiers, diversité, élixir,
    références de la saison (M43, M37), `unranked_share`, `weight_removed_share`."""
    win = comp.season_window(bound)
    t = win.totals
    seg = comp.segments[bound]
    ref = analyze.references(t)
    decks = t["decks"]
    elixir_avg, elixir_partial = _elixir_out(seg)
    return {
        **{k: t[k] for k in analyze.TOTALS_VALUES},
        "days_used": len(win.used),
        "battles": len(seg.battles),
        "players": len(seg.players),
        "decks_distinct": len(seg.deck_appearances),
        "weight_removed_share": analyze.weight_removed_share(decks, t["sides_raw"]),
        "unranked_share": float(Fraction(t["sides_unranked"]) / Fraction(decks)) if decks else None,
        "deck_diversity": inverse_simpson(seg.deck_appearances.values(), decks),
        "card_diversity": inverse_simpson((c["appearances"] for c in win.cards.values()),
                                          config.DECK_SIZE * Fraction(decks)),
        "top10_deck_share": top_decks_share(seg.deck_appearances, decks),
        "elixir_avg": elixir_avg,
        "elixir_partial_share": elixir_partial,
        **{k: ref[k] for k in _REFERENCE_FIELDS},
    }


# ---------------------------------------------------------------------------
# Assemblage (blocs M49, M51, M52, M57 ; T62 et T63 complètent)
# ---------------------------------------------------------------------------


def card_ref(card_ids: Iterable[int], catalog: Mapping[int, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """M60 : référentiel des cartes du bilan (id, nom, icône, `elixirCost`), trié par id."""
    return [{"id": c, **{k: catalog.get(c, {}).get(k) for k in ("name", "icon", "elixirCost")}}
            for c in sorted(set(card_ids))]


def summary_blocks(comp: SeasonComputation) -> dict[str, Any]:
    """Blocs calculés du bilan (valeurs arrondies à `RATIO_DIGITS`, comptes pondérés à 6 décimales).

    Saison non publiable (M49) : `season` seul, sections M51–M57 vides. Blocs réservés, encore vides :
    `decks`, `archetypes`, `win_conditions`, `pairs` (T62) ; `comparability`, `validation`,
    `vs_previous`, `computed_at`, `content_sha256` sont ajoutés par T63 (écriture)."""
    out: dict[str, Any] = {
        "schema": config.SEASON_SUMMARY_SCHEMA,
        "season_id": comp.season_id,
        "season": season_block(comp),
        "card_ref": [],
        "global": {},
        "cards": {},
        "decks": {},
        "archetypes": {},
        "win_conditions": {},
        "pairs": {},
    }
    if comp.publishable:
        cards = {str(b): cards_block(comp, b) for b in comp.bounds}
        out["cards"] = cards
        out["global"] = {**{str(b): global_block(comp, b) for b in comp.bounds},
                         "battles_season": comp.battles_season}
        out["card_ref"] = card_ref((c["card_id"] for seg in cards.values() for c in seg), comp.catalog)
    return analyze._rounded(out)


def summarize(
    season_battles: Any, quality_rows: QualityInput, *,
    catalog: Mapping[int, Mapping[str, Any]], bounds: Sequence[int] = config.SEGMENT_BOUNDS,
) -> dict[str, Any]:
    """Bilan (blocs calculés) depuis le rejeu (`season_replay.SeasonBattles` : `season_id`,
    `battles()`) et les lignes `quality_daily` de la saison."""
    comp = compute_season(season_battles.season_id, season_battles.battles(), quality_rows,
                          catalog=catalog, bounds=bounds)
    return summary_blocks(comp)
