"""Bilan de saison : calcul pur (spec v2.18 §10 bis, M49–M60 ; ARCHITECTURE §12.3, §12.4) [T61 ; T62, T63].

Partie **pure** (aucun réseau, aucun stockage, `battles` jamais lue) : les combats viennent du rejeu de
l'archive (`tracker.season_replay.SeasonBattles.battles()`, M50), la validité des jours d'une entrée
passée en paramètre (lignes `quality_daily`, lues par l'appelant, ex. `quality_daily_between`, T64).

T61 :

- **M49** (`season_block`) : jours de la saison `date(debut(s))` … `d_R'`, `days_total`, `days_valid`
  (une date sans ligne `quality_daily` n'est pas valide), `first_data_day` / `last_data_day` /
  `coverage` / `no_data_ranges` **sur les jours valides** (v2.17, D141 (4) ; un jour de reset
  invalide, `date(debut(s))` ou `d_R'`, ne rend pas la saison partielle, Q65 / D156, D157), `days_with_battles`
  (informatif : Top `max(SEGMENT_BOUNDS)` à `decks > 0`, valides ou non), `publishable`.
- **M51** (`cards_block`) : jour par jour par `analyze.compute_daily` / `daily_rows` (règles M28–M44, poids
  exacts, arrondi unique à 6 décimales), puis fenêtre `season` de M35 (`analyze.window`, rapport des
  sommes des valeurs arrondies, jours invalides exclus) et métriques `analyze.card_window_metrics` ;
  valeurs sous seuil à `null` avec leur `n` (P3).
- **M52** (`rank_windows`, `competition_ranks`, `rank_summary`, `season_trend`) : rangs sur les fenêtres
  complètes de `SEASON_TREND_WINDOW_DAYS` jours (M35 telle quelle), tendance par `analyze.trend_signal`.
- **M57** (`global_block`) : comptes entiers (`battles`, `players`, `decks_distinct`, `battles_season`),
  diversité (inverse de Simpson), `top10_deck_share`, élixir, références de saison.

T62 (même boucle `_accumulate_day`, mêmes poids M30, comptes arrondis **chaque jour** puis sommés, M50) :

- **M53** (`decks_block`, `select_published`) : decks exacts publiés si `players ≥ DECK_PUBLISH_MIN_PLAYERS`
  et `appearances ≥ DECK_PUBLISH_MIN_SIDES`, au plus `SEASON_DECKS_MAX` ; le reste dans `other_decks`.
- **M54** (`season_pivots`, `attach_decks`, `archetype_model`, `archetypes_block`) : archétypes
  `season_pivot_v1` (pivots sur le Top `max(bounds)`, rattachement de tous les decks), noyau, flexibles,
  nom, au plus `SEASON_ARCHETYPES_MAX` par segment ; `other` et `none` en agrégats.
- **M55** (`load_win_conditions`, `win_conditions_block`) : familles de `WIN_CONDITIONS_FILE`,
  appartenance non exclusive et partition exclusive.
- **M56** (`pairs_block`, `pair_entry`, `select_pairs`) : paires fréquentes, `players_AB` entier.

Comptes d'une entité (deck, archétype, famille) : comme une carte (M33, M34), **miroir** = adversaire
dans la même entité, compté dans `appearances`, exclu du winrate ; `ref_c` / `wr_rel` par
`analyze.card_window_metrics` sur les références de la saison du segment (M43, M44). Pour le miroir
d'archétype, chaque côté garde le deck adverse quand il est à distance ≤ `2 × ARCH_MAX_DISTANCE`
(seuls ces adversaires peuvent être du même archétype, inégalité triangulaire), sans seconde passe.

T63 (M58–M60, ARCHITECTURE §12.3–§12.5) :

- **M58** (`comparability_block`, `comparison`, `vs_previous_block`) : bloc `comparability` (clés de
  `SEASON_COMPARABILITY_KEYS`, paramètres de M54, archives lues avec SHA-256, SHA-256 des référentiels),
  règle « comparable » contre le bilan de `s − 1`, écarts (`vs_previous`) seulement si comparable (D115).
- **M59** (1)–(5) (`schema_errors`, `last_run_errors`, `invariant_errors`, `daily_check`,
  `privacy_errors`) : (4a) bloquant au gel `g` = `computed_at` de chaque ligne `card_daily_totals`,
  (4b) informatif sur l'état final.
- **M50, M60** (`content_sha256`, `finalize`, `write_summary`) : empreinte sans `computed_at`,
  `inputs.source` ni `content_sha256` ; fichier de même empreinte non réécrit (D143 (3)).
- **CLI** `compute` / `witness` (effets : stockage, archives, fichier).

T67 (M59, ARCHITECTURE §12.6) :

- **Calcul automatique** (`season_summary_due`, pure ; `due_inputs`, `run_due`) : saison `s − 1` dont le
  bilan est dû à l'instant `now` ; CLI `due`, lancée par `site-data.yml` après la publication du jour.

Exclusion des jours invalides (M50) : elle vaut pour **toutes** les grandeurs (comptes entiers compris),
sauf les fenêtres de 7 jours de M52 qui suivent M35. Aucun tag n'est écrit : les ensembles de tags ne
servent qu'aux comptes entiers, en mémoire. Résultat indépendant de l'ordre des combats (M50).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import traceback
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

from tracker import analyze, cli, config
from tracker.analyze import CardData, DailyCounts, Window
from tracker.models import BattleRow

_DAY = timedelta(days=1)
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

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

# Comptes d'une entité (deck, archétype, famille ; M53–M55), en millionièmes entiers (valeurs arrondies
# à `WEIGHT_DECIMALS` chaque jour, M33 (2), puis sommées sur la saison, M50) : mêmes champs qu'une carte.
_TALLY_KEYS = ("appearances", "mirror_appearances", "wins", "losses", "draws", "wins_opp_out", "losses_opp_out")
_ENTITY_KEYS = _TALLY_KEYS + ("games_wr_w2", "games_opp_out_w2")
_APP, _MIR, _WIN, _LOSS, _DRAW, _WIN_OUT, _LOSS_OUT = range(len(_TALLY_KEYS))
_OPP_OUT_OF = {_WIN: _WIN_OUT, _LOSS: _LOSS_OUT}
_SCALE = 10 ** config.WEIGHT_DECIMALS
# M55 (b) : classes de la partition exclusive.
PARTITION_MULTI = "multi"
PARTITION_NONE = "none"
PARTITION_ONLY = "only_{}"
_REPO_ROOT = Path(__file__).resolve().parent.parent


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
    T62 : `deck_cards`, `deck_appearances` et `deck_players` portent M53, M54 et M56 ; `deck_stats`,
    `family_stats`, `partition` les comptes de winrate (M53–M55), en millionièmes entiers."""

    battles: set[int] = field(default_factory=set)
    players: set[str] = field(default_factory=set)
    deck_appearances: dict[int, Decimal] = field(default_factory=dict)
    deck_cards: dict[int, tuple[int, ...]] = field(default_factory=dict)
    deck_players: dict[int, set[str]] = field(default_factory=dict)
    # T62 : comptes par « atome » `(deck_hash, deck adverse proche ou None)` (M53, M54) ; le deck adverse
    # n'est gardé que s'il est identique ou à `d ≤ 2 × ARCH_MAX_DISTANCE` (miroir d'archétype possible).
    deck_stats: dict[tuple[int, int | None], list[int]] = field(default_factory=dict)
    near_cards: dict[int, tuple[int, ...]] = field(default_factory=dict)  # cartes des decks adverses proches
    family_stats: dict[str, list[int]] = field(default_factory=dict)  # M55 (a)
    partition: dict[str, int] = field(default_factory=dict)  # M55 (b), millionièmes
    weight: Fraction = Fraction(0)  # Σw exacte des côtés comptés
    elixir_weight: Fraction = Fraction(0)  # Σw des côtés d'élixir défini (au moins une carte de coût connu)
    elixir_sum: Fraction = Fraction(0)  # Σ w × élixir moyen du deck
    elixir_partial: Fraction = Fraction(0)  # Σw des côtés avec au moins une carte sans coût
    # T63 (M59 (3)) : nombre de termes arrondis sommés — (deck, jour) et (classe de partition, jour).
    deck_terms: int = 0
    partition_terms: int = 0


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


@dataclass(frozen=True)
class WinFamily:
    """M55 : une famille de win conditions du référentiel (`id`, libellé, ids de cartes)."""

    id: str
    label: str
    card_ids: tuple[int, ...]


def parse_win_conditions(obj: Mapping[str, Any]) -> tuple[WinFamily, ...]:
    """M55, Q58 : familles du référentiel, dans l'ordre du fichier. Refuse un id de famille en double et
    une carte dans deux familles (« une carte appartient à au plus une famille »)."""
    families: list[WinFamily] = []
    owner: dict[int, str] = {}
    for f in obj.get("families", []):
        fam = WinFamily(str(f["id"]), str(f["label"]), tuple(sorted(int(c) for c in f["card_ids"])))
        if any(g.id == fam.id for g in families):
            raise ValueError(f"{config.WIN_CONDITIONS_FILE} : famille {fam.id!r} en double")
        for c in fam.card_ids:
            if c in owner:
                raise ValueError(f"{config.WIN_CONDITIONS_FILE} : carte {c} dans {owner[c]!r} et {fam.id!r}")
            owner[c] = fam.id
        families.append(fam)
    return tuple(families)


def load_win_conditions(root: Path | str | None = None) -> tuple[WinFamily, ...]:
    """Lit `WIN_CONDITIONS_FILE` sous `root` (racine du dépôt par défaut)."""
    path = Path(root if root is not None else _REPO_ROOT) / config.WIN_CONDITIONS_FILE
    return parse_win_conditions(json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class DeckInfo:
    """Ce qu'un côté a besoin de savoir de son deck (calculé une fois par `deck_hash`)."""

    cards: frozenset[int]
    families: frozenset[str]  # M55 (a) : familles dont le deck contient au moins une carte
    partition: str  # M55 (b) : `only_<id>`, `multi` ou `none`


def deck_info(deck: Sequence[int], families: Sequence[WinFamily]) -> DeckInfo:
    cards = frozenset(deck)
    fams = frozenset(f.id for f in families if cards.intersection(f.card_ids))
    if not fams:
        part = PARTITION_NONE
    elif len(fams) == 1:
        part = PARTITION_ONLY.format(next(iter(fams)))
    else:
        part = PARTITION_MULTI
    return DeckInfo(cards, fams, part)


def _tally(by_w: dict[Fraction, list[int]], w: Fraction, mirror: bool, result: int, opp_out: bool) -> None:
    """Un côté de poids `w` (comptes entiers par classe de poids, comme `analyze.compute_daily`) :
    miroir compté dans `appearances` et exclu des résultats (M34) ; strate hors segment (M33)."""
    v = by_w.get(w)
    if v is None:
        v = by_w[w] = [0] * len(_TALLY_KEYS)
    v[_APP] += 1
    if mirror:
        v[_MIR] += 1
        return
    v[result] += 1
    if opp_out and result != _DRAW:
        v[_OPP_OUT_OF[result]] += 1


def _micro(value: Fraction | Decimal | int) -> int:
    """Valeur arrondie à `WEIGHT_DECIMALS` (M33 (2), `analyze.round_weight`), en millionièmes entiers."""
    if not value:
        return 0
    return int(analyze.round_weight(Fraction(value)) * _SCALE)


def _dec(micro: int) -> Decimal:
    return Decimal(micro).scaleb(-config.WEIGHT_DECIMALS)


def _fold(by_w: Mapping[Fraction, Sequence[int]]) -> list[int]:
    """Comptes d'un jour → valeurs arrondies (millionièmes) de `_ENTITY_KEYS`, Σw² compris (M33)."""
    draws_in = not config.CARD_WINRATE_EXCLUDES_DRAWS
    if len(by_w) == 1:
        w, v = next(iter(by_w.items()))
        if w == 1:  # poids entiers : valeurs exactes, aucun arrondi (cas le plus fréquent)
            games = v[_WIN] + v[_LOSS] + (v[_DRAW] if draws_in else 0)
            return [c * _SCALE for c in v] + [games * _SCALE, (v[_WIN_OUT] + v[_LOSS_OUT]) * _SCALE]
    sums = [Fraction(0)] * len(_TALLY_KEYS)
    sq_games = sq_out = Fraction(0)
    for w, v in by_w.items():
        for i, count in enumerate(v):
            if count:
                sums[i] += count * w
        w2 = w * w
        sq_games += (v[_WIN] + v[_LOSS] + (v[_DRAW] if draws_in else 0)) * w2
        sq_out += (v[_WIN_OUT] + v[_LOSS_OUT]) * w2
    return [_micro(x) for x in sums] + [_micro(sq_games), _micro(sq_out)]


def _add_vec(target: dict[Any, list[int]], key: Any, vec: Sequence[int]) -> None:
    acc = target.get(key)
    if acc is None:
        target[key] = list(vec)
    else:
        for i, x in enumerate(vec):
            acc[i] += x


_RESULT = {1: _WIN, -1: _LOSS, 0: _DRAW}


def _accumulate_day(
    rows: Sequence[BattleRow], start: datetime, end: datetime, segments: dict[int, SegmentSides],
    elixir_of: Callable[[tuple[int, ...]], tuple[Fraction | None, bool]],
    info_of: Callable[[int, tuple[int, ...]], DeckInfo] | None = None,
) -> int:
    """Côtés comptés d'un jour **valide** (combats de `CARD_STATS_BATTLE_TYPES`). Le poids M30 est
    celui de `analyze` (`player_day_counts`, `weight_of`), calculé sur **tous** les côtés du jour (y
    compris ceux de l'autre saison le jour du reset, M30) ; seuls les combats de `[start, end)` sont
    comptés. Rend le nombre de combats de la saison retenus ce jour (`battles_season`, M57).

    T62 : dans la même boucle, comptes par atome de deck (M53, M54), par famille et classe de partition
    (M55), arrondis à la fin du jour puis ajoutés à la saison (M50)."""
    if info_of is None:
        cache: dict[int, DeckInfo] = {}

        def info_of(h: int, deck: tuple[int, ...]) -> DeckInfo:
            hit = cache.get(h)
            if hit is None:
                hit = cache[h] = deck_info(deck, ())
            return hit

    near_min = config.DECK_SIZE - 2 * config.ARCH_MAX_DISTANCE  # cartes communes pour d ≤ 2 × D
    kept = [r for r in rows if r.battle_type in config.CARD_STATS_BATTLE_TYPES]
    sides = [(r, s, h, oh) for r in kept
             for s, h, oh in zip(analyze.sides_of(r), (r.deck_hash_a, r.deck_hash_b), (r.deck_hash_b, r.deck_hash_a))]
    n_of = analyze.player_day_counts(s for _, s, _, _ in sides)
    weights: dict[int, Fraction] = {}
    day_decks: dict[tuple[int, int], Counter[Fraction]] = defaultdict(Counter)
    day_elixir: dict[tuple[int, Fraction | None, bool], Counter[Fraction]] = defaultdict(Counter)
    day_atoms: dict[tuple[int, int, int | None], dict[Fraction, list[int]]] = defaultdict(dict)
    day_families: dict[tuple[int, str], dict[Fraction, list[int]]] = defaultdict(dict)
    day_partition: dict[tuple[int, str], Counter[Fraction]] = defaultdict(Counter)
    for row, side, h, oh in sides:
        if not (start <= row.battle_time < end) or not analyze.is_ranked(side.rank):
            continue
        n = n_of[(side.tag, side.battle_time.date())]
        w = weights.get(n)
        if w is None:
            w = weights[n] = analyze.weight_of(n)
        cost, partial = elixir_of(side.deck)
        info, opp_info = info_of(h, side.deck), info_of(oh, side.opp_deck)
        if oh == h:
            opp_key: int | None = h
        elif len(info.cards & opp_info.cards) >= near_min:
            opp_key = oh
        else:
            opp_key = None
        result = _RESULT[side.outcome]
        for bound, agg in segments.items():
            if not analyze.in_segment(side.rank, bound):
                continue
            opp_out = not analyze.in_segment(side.opp_rank, bound)
            agg.battles.add(row.battle_id)
            agg.players.add(side.tag)
            agg.deck_cards.setdefault(h, side.deck)
            agg.deck_players.setdefault(h, set()).add(side.tag)
            if opp_key is not None and opp_key != h:
                agg.near_cards.setdefault(oh, side.opp_deck)
            day_decks[(bound, h)][w] += 1
            day_elixir[(bound, cost, partial)][w] += 1
            _tally(day_atoms[(bound, h, opp_key)], w, oh == h, result, opp_out)
            for fam in info.families:
                _tally(day_families[(bound, fam)], w, fam in opp_info.families, result, opp_out)
            day_partition[(bound, info.partition)][w] += 1
    for (bound, h), by_w in day_decks.items():
        agg = segments[bound]
        value = analyze.round_weight(sum((count * w for w, count in by_w.items()), Fraction(0)))
        agg.deck_appearances[h] = agg.deck_appearances.get(h, Decimal(0)) + value
        agg.deck_terms += 1
    for (bound, cost, partial), by_w in day_elixir.items():
        _add_elixir(segments[bound], sum((count * w for w, count in by_w.items()), Fraction(0)), cost, partial)
    for (bound, h, opp_key), by_w in day_atoms.items():
        _add_vec(segments[bound].deck_stats, (h, opp_key), _fold(by_w))
    for (bound, fam), by_w in day_families.items():
        _add_vec(segments[bound].family_stats, fam, _fold(by_w))
    for (bound, part), by_w in day_partition.items():
        agg = segments[bound]
        agg.partition[part] = agg.partition.get(part, 0) + _micro(sum((c * w for w, c in by_w.items()), Fraction(0)))
        agg.partition_terms += 1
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
    families: tuple[WinFamily, ...] = ()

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
    win_conditions: Sequence[WinFamily] | None = None,
) -> SeasonComputation:
    """Calcul jour par jour (M50) : combats des jours `date(debut(s))` … `d_R'` (les autres sont
    ignorés), groupés par jour UTC ; pour chaque jour, `analyze.compute_daily` (tous les jours, pour M49)
    et, si le jour est valide, les côtés comptés de la saison (M53–M57). `quality_rows` : lignes
    `quality_daily` des jours de la saison (entrée, jamais lue ici dans le stockage). `win_conditions` :
    familles de M55 (`None` : `WIN_CONDITIONS_FILE` du dépôt, `load_win_conditions`)."""
    analyze.check_supported_config()
    families = tuple(load_win_conditions() if win_conditions is None else win_conditions)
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

    info_cache: dict[int, DeckInfo] = {}

    def info_of(h: int, deck: tuple[int, ...]) -> DeckInfo:
        hit = info_cache.get(h)
        if hit is None:
            hit = info_cache[h] = deck_info(deck, families)
        return hit

    parts: list[DailyCounts] = []
    battles_season = 0
    for d in sorted(by_day):
        rows = by_day[d]
        parts.append(analyze.compute_daily(rows, bounds=tuple(sorted(bounds))))
        if status.get(d) == []:
            battles_season += _accumulate_day(rows, start, end, segments, elixir_of, info_of)
    counts = analyze.merge_counts(parts)
    stats, totals = analyze.daily_rows(counts, config.config_hash(), start)
    data = analyze.card_data(stats, totals, status)
    return SeasonComputation(season_id, start, end, days, tuple(sorted(bounds)), counts, data, segments,
                             battles_season, catalog, families)


# ---------------------------------------------------------------------------
# M49 — bloc `season`
# ---------------------------------------------------------------------------


def season_block(comp: SeasonComputation) -> dict[str, Any]:
    """M49. `coverage` (Q65, D156, D157) : `partial` seulement si un jour **autre que les deux jours de
    reset** est invalide — `date(debut(s))` (reset qui ouvre la saison) et `d_R'` (reset qui la ferme) ;
    un jour de reset est partagé entre deux saisons, avec une seule validité, et structurellement
    incomplet. Invalide, il reste exclu des sommes et listé dans `invalid_days_with_battles` /
    `no_data_ranges`, sans rendre la saison partielle."""
    top = max(comp.bounds)
    with_battles = [d for d in comp.days
                    if (t := comp.data.totals.get((comp.season_id, d, top))) is not None and t["decks"] > 0]
    valid = comp.valid_days
    invalid = [d for d in comp.days if not comp.valid(d)]
    reset_days = (comp.days[0], comp.days[-1])  # `date(debut(s))` et `d_R'` (Q65, D156, D157)
    return {
        "debut": iso_time(comp.start),
        "fin": iso_time(comp.end),
        "days_total": len(comp.days),
        "days_valid": len(valid),
        "days_with_battles": len(with_battles),
        "first_data_day": valid[0].isoformat() if valid else None,
        "last_data_day": valid[-1].isoformat() if valid else None,
        "coverage": COVERAGE_PARTIAL if any(d not in reset_days for d in invalid) else COVERAGE_COMPLETE,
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


def top_decks_share(deck_appearances: Mapping[int, Any], decks: Any, n: int | None = None) -> float | None:
    """M57 : Σ des `appearances` des `n` decks les plus joués (puis `deck_hash` croissant) / `decks` ;
    `n` = `SEASON_TOP_DECKS_SHARE_N` par défaut (D145 (1))."""
    if not decks:
        return None
    n = config.SEASON_TOP_DECKS_SHARE_N if n is None else n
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
# M53–M55 — métriques d'une entité (deck, archétype, famille)
# ---------------------------------------------------------------------------


def entity_counts(vec: Sequence[int]) -> dict[str, Decimal]:
    """Millionièmes de `_ENTITY_KEYS` → comptes au format d'une carte (`analyze.STATS_VALUES`)."""
    out = {k: _dec(v) for k, v in zip(_ENTITY_KEYS, vec)}
    for k in ("evo_appearances", "hero_appearances", "variant_known"):
        out[k] = Decimal(0)
    return out


def entity_winrate(vec: Sequence[int], totals: Mapping[str, Any], ref: Mapping[str, Any]) -> dict[str, Any]:
    """M51 appliqué à une entité : `games_wr` toujours écrit ; winrate, `ref_c`, `wr_rel` et leurs
    intervalles (M43, M44, M37) seulement si `games_wr ≥ WINRATE_MIN_GAMES` (P3) ; `mirror_rate`."""
    m = analyze.card_window_metrics(entity_counts(vec), dict(totals), dict(ref))
    shown = m["games_wr"] >= config.WINRATE_MIN_GAMES
    out: dict[str, Any] = {"games_wr": m["games_wr"], "mirror_rate": m["mirror_rate"],
                           "low_confidence": bool(m["games_wr"] < config.WINRATE_CONFIDENT_GAMES)}
    for k in _WINRATE_FIELDS:
        out[k] = m[k] if shown else None
    return out


def _usage(appearances: Any, decks: Any) -> float | None:
    """Usage d'une entité, `null` sous `USAGE_MIN_DECKS` (M38, comme une carte)."""
    return analyze._div(appearances, decks) if decks >= config.USAGE_MIN_DECKS else None


def _elixir_mean(parts: Iterable[tuple[Any, Fraction | None]]) -> float | None:
    """Moyenne pondérée exacte des coûts moyens de decks (coût inconnu exclu, M57)."""
    num = den = Fraction(0)
    for w, cost in parts:
        if cost is not None:
            num += Fraction(w) * cost
            den += Fraction(w)
    return float(num / den) if den else None


def _season_ref(comp: SeasonComputation, bound: int) -> tuple[Window, dict[str, Any]]:
    win = comp.season_window(bound)
    return win, analyze.references(win.totals)


# ---------------------------------------------------------------------------
# M53 — decks exacts
# ---------------------------------------------------------------------------


def deck_publishable(appearances: Any, players: int) -> bool:
    """M53, DK12 : `players ≥ DECK_PUBLISH_MIN_PLAYERS` **et** `appearances ≥ DECK_PUBLISH_MIN_SIDES`."""
    return players >= config.DECK_PUBLISH_MIN_PLAYERS and appearances >= config.DECK_PUBLISH_MIN_SIDES


def select_published(entries: Iterable[tuple[int, Any, int]], limit: int) -> tuple[list[int], int, Any]:
    """M53, M54 : `entries` = (id, `appearances`, `players`). Publiables triés par `appearances`
    décroissant puis id croissant, `limit` premiers gardés ; rend (ids publiés, nombre et Σ`appearances`
    des autres)."""
    entries = sorted(entries, key=lambda e: (-e[1], e[0]))
    published = [e for e in entries if deck_publishable(e[1], e[2])][:limit]
    kept = {e[0] for e in published}
    rest = [e for e in entries if e[0] not in kept]
    return [e[0] for e in published], len(rest), sum((e[1] for e in rest), Decimal(0))


def _deck_vectors(seg: SegmentSides) -> dict[int, list[int]]:
    """Comptes d'un deck : somme de ses atomes (miroir = même `deck_hash`, déjà marqué au comptage)."""
    out: dict[int, list[int]] = {}
    for (h, _), vec in seg.deck_stats.items():
        _add_vec(out, h, vec)
    return out


def decks_block(comp: SeasonComputation, bound: int, attach: Mapping[int, int | None]) -> dict[str, Any]:
    """M53 : decks publiés (au plus `SEASON_DECKS_MAX`) et `other_decks` (nombre, Σ`appearances`)."""
    seg = comp.segments[bound]
    win, ref = _season_ref(comp, bound)
    decks = win.totals["decks"]
    ids, other_count, other_app = select_published(
        ((h, a, len(seg.deck_players[h])) for h, a in seg.deck_appearances.items()), config.SEASON_DECKS_MAX)
    vectors = _deck_vectors(seg)
    items = []
    for h in ids:
        cards = seg.deck_cards[h]
        cost, _ = deck_elixir(cards, comp.catalog)
        pivot = attach.get(h)
        items.append({
            "deck_hash": str(h),
            "card_ids": sorted(cards),
            "appearances": seg.deck_appearances[h],
            "usage": _usage(seg.deck_appearances[h], decks),
            "players": len(seg.deck_players[h]),
            "elixir_avg": None if cost is None else float(cost),
            "archetype_id": None if pivot is None else str(pivot),
            **entity_winrate(vectors[h], win.totals, ref),
        })
    return {"items": items, "other_decks": {"count": other_count, "appearances": other_app}}


# ---------------------------------------------------------------------------
# M54 — archétypes de saison (`season_pivot_v1`)
# ---------------------------------------------------------------------------


def deck_distance(x: Iterable[int], y: Iterable[int]) -> int:
    """M54 : `d(X, Y) = 8 − |X ∩ Y|` (nombre de cartes à changer)."""
    return config.DECK_SIZE - len(set(x) & set(y))


def season_pivots(candidates: Iterable[tuple[int, Sequence[int], Any, int]]) -> list[int]:
    """M54 (1) : `candidates` = (`deck_hash`, cartes, `appearances`, `players`) du Top 1000 sur la saison.
    Candidats à `appearances ≥ SEASON_ARCH_PIVOT_MIN_SIDES` et `players ≥ ARCH_PIVOT_MIN_PLAYERS`, par
    `appearances` décroissant puis `deck_hash` croissant ; écarté s'il est à `d ≤ ARCH_MAX_DISTANCE`
    d'un pivot déjà retenu. Rend les pivots dans l'ordre de leur sélection."""
    ordered = sorted((c for c in candidates
                      if c[2] >= config.SEASON_ARCH_PIVOT_MIN_SIDES and c[3] >= config.ARCH_PIVOT_MIN_PLAYERS),
                     key=lambda c: (-c[2], c[0]))
    pivots: list[tuple[int, frozenset[int]]] = []
    for h, cards, _, _ in ordered:
        cs = frozenset(cards)
        if all(deck_distance(cs, p) > config.ARCH_MAX_DISTANCE for _, p in pivots):
            pivots.append((h, cs))
    return [h for h, _ in pivots]


def attach_decks(decks: Mapping[int, Sequence[int]], pivots: Sequence[tuple[int, Sequence[int]]]
                 ) -> dict[int, int | None]:
    """M54 (2) : chaque deck au pivot de plus petite distance parmi ceux à `d ≤ ARCH_MAX_DISTANCE` ;
    à égalité le pivot retenu le plus tôt ; aucun → `None` (hors archétype). Index carte → pivots."""
    index: dict[int, list[int]] = defaultdict(list)
    for i, (_, cards) in enumerate(pivots):
        for c in cards:
            index[c].append(i)
    need = config.DECK_SIZE - config.ARCH_MAX_DISTANCE
    out: dict[int, int | None] = {}
    for h, cards in decks.items():
        shared: Counter[int] = Counter()
        for c in set(cards):
            for i in index.get(c, ()):
                shared[i] += 1
        best = min(((config.DECK_SIZE - k, i) for i, k in shared.items() if k >= need), default=None)
        out[h] = None if best is None else pivots[best[1]][0]
    return out


@dataclass
class ArchetypeModel:
    """M54 : pivots de la saison (ordre de sélection), leurs cartes, rattachement de tous les decks
    (comptés dans un segment ou adversaires proches) et nom (`name_card_ids`)."""

    pivots: list[int]
    pivot_cards: dict[int, tuple[int, ...]]
    attach: dict[int, int | None]
    names: dict[int, list[int]]


def _card_shares(members: Iterable[int], seg: SegmentSides) -> tuple[int, dict[int, int]]:
    """Σ`appearances` (millionièmes) d'un groupe de decks et, par carte, Σ des decks qui la contiennent."""
    total, by_card = 0, Counter()
    for h in members:
        a = _micro(seg.deck_appearances[h])
        total += a
        for c in seg.deck_cards[h]:
            by_card[c] += a
    return total, dict(by_card)


def archetype_name(pivot_cards: Sequence[int], shares: Mapping[int, Fraction],
                   catalog: Mapping[int, Mapping[str, Any]], win_cards: Iterable[int]) -> list[int]:
    """M54 (4) : jusqu'à `ARCH_NAME_CARDS` ids : win conditions du pivot (M55) par `elixirCost`
    décroissant puis id, puis cartes du pivot de plus forte part dans l'archétype (Top 1000), puis id."""
    wins = set(win_cards)

    def cost_key(c: int) -> tuple[bool, int, int]:
        cost = catalog.get(c, {}).get("elixirCost")
        return cost is None, -(cost or 0), c

    first = sorted((c for c in pivot_cards if c in wins), key=cost_key)
    rest = sorted((c for c in pivot_cards if c not in wins), key=lambda c: (-shares.get(c, Fraction(0)), c))
    return (first + rest)[:config.ARCH_NAME_CARDS]


def archetype_model(comp: SeasonComputation) -> ArchetypeModel:
    """M54 (1), (2), (4) sur le Top `max(bounds)` (Top 1000)."""
    top = comp.segments[max(comp.bounds)]
    pivots = season_pivots((h, top.deck_cards[h], a, len(top.deck_players[h]))
                           for h, a in top.deck_appearances.items())
    pivot_cards = {h: tuple(sorted(top.deck_cards[h])) for h in pivots}
    all_decks: dict[int, tuple[int, ...]] = {}
    for seg in comp.segments.values():
        all_decks.update(seg.near_cards)
        all_decks.update(seg.deck_cards)
    attach = attach_decks(all_decks, [(h, pivot_cards[h]) for h in pivots])
    members: dict[int, list[int]] = defaultdict(list)
    for h in top.deck_appearances:
        if attach.get(h) is not None:
            members[attach[h]].append(h)
    win_cards = [c for f in comp.families for c in f.card_ids]
    names = {}
    for p in pivots:
        total, by_card = _card_shares(members[p], top)
        shares = {c: Fraction(v, total) for c, v in by_card.items()} if total else {}
        names[p] = archetype_name(pivot_cards[p], shares, comp.catalog, win_cards)
    return ArchetypeModel(pivots, pivot_cards, attach, names)


def archetype_vectors(seg: SegmentSides, attach: Mapping[int, int | None]) -> dict[int, list[int]]:
    """M54 (3) : comptes par archétype ; **miroir** = adversaire du même archétype (un atome dont le
    deck adverse proche est rattaché au même pivot devient miroir : compté dans `appearances`, exclu
    des résultats). Hors archétype : absent."""
    out: dict[int, list[int]] = {}
    for (h, opp), vec in seg.deck_stats.items():
        a = attach.get(h)
        if a is None:
            continue
        if opp is not None and opp != h and attach.get(opp) == a:
            vec = [vec[_APP], vec[_APP]] + [0] * (len(_ENTITY_KEYS) - 2)
        _add_vec(out, a, vec)
    return out


def archetypes_block(comp: SeasonComputation, bound: int, model: ArchetypeModel) -> dict[str, Any]:
    """M54 (3) par segment : archétypes publiés (seuil de M53, au plus `SEASON_ARCHETYPES_MAX`, même
    ordre que M53), `other` (archétypes non publiés : nombre, Σ`appearances`) et `none` (hors
    archétype : decks distincts, Σ`appearances`)."""
    seg = comp.segments[bound]
    win, ref = _season_ref(comp, bound)
    decks = win.totals["decks"]
    members: dict[int, list[int]] = defaultdict(list)
    none_decks: list[int] = []
    for h in seg.deck_appearances:
        a = model.attach.get(h)
        (none_decks if a is None else members[a]).append(h)
    stats: dict[int, tuple[Decimal, set[str]]] = {}
    for p, hs in members.items():
        players: set[str] = set()
        for h in hs:
            players |= seg.deck_players[h]
        stats[p] = (sum((seg.deck_appearances[h] for h in hs), Decimal(0)), players)
    ids, other_count, other_app = select_published(
        ((p, a, len(pl)) for p, (a, pl) in stats.items()), config.SEASON_ARCHETYPES_MAX)
    vectors = archetype_vectors(seg, model.attach)
    items = []
    for p in ids:
        app, players = stats[p]
        total, by_card = _card_shares(members[p], seg)
        shares = {c: Fraction(v, total) for c, v in by_card.items()}
        ordered = sorted(shares, key=lambda c: (-shares[c], c))
        core = [{"card_id": c, "share": float(shares[c])} for c in ordered
                if shares[c] >= Fraction(str(config.ARCH_CORE_MIN_SHARE))]
        flex = [{"card_id": c, "share": float(shares[c])} for c in ordered
                if Fraction(str(config.ARCH_FLEX_MIN_SHARE)) <= shares[c] < Fraction(str(config.ARCH_CORE_MIN_SHARE))]
        items.append({
            "archetype_id": str(p),
            "pivot_card_ids": list(model.pivot_cards[p]),
            "name_card_ids": list(model.names[p]),
            "appearances": app,
            "usage": _usage(app, decks),
            "players": len(players),
            "decks_distinct": len(members[p]),
            "core": core,
            "flex": flex,
            "elixir_avg": _elixir_mean((seg.deck_appearances[h], deck_elixir(seg.deck_cards[h], comp.catalog)[0])
                                       for h in members[p]),
            **entity_winrate(vectors.get(p, [0] * len(_ENTITY_KEYS)), win.totals, ref),
        })
    return {
        "items": items,
        "other": {"count": other_count, "appearances": other_app},
        "none": {"decks_distinct": len(none_decks),
                 "appearances": sum((seg.deck_appearances[h] for h in none_decks), Decimal(0))},
    }


# ---------------------------------------------------------------------------
# M55 — familles de win conditions
# ---------------------------------------------------------------------------


def partition_keys(families: Sequence[WinFamily]) -> list[str]:
    return [PARTITION_ONLY.format(f.id) for f in families] + [PARTITION_MULTI, PARTITION_NONE]


def win_conditions_block(comp: SeasonComputation, bound: int) -> dict[str, Any]:
    """M55 par segment : (a) par famille, `appearances`, `share` (= / `decks`), winrate / `ref_c` /
    `wr_rel` selon M51 (miroir = adversaire dont le deck contient aussi une carte de la famille) ;
    (b) partition exclusive `only_<id>`, `multi`, `none` (Σw et part ; Σ = `decks`)."""
    seg = comp.segments[bound]
    win, ref = _season_ref(comp, bound)
    decks = win.totals["decks"]
    families = {}
    for f in comp.families:
        vec = seg.family_stats.get(f.id, [0] * len(_ENTITY_KEYS))
        app = _dec(vec[_APP])
        families[f.id] = {"label": f.label, "card_ids": list(f.card_ids), "appearances": app,
                          "share": analyze._div(app, decks), **entity_winrate(vec, win.totals, ref)}
    partition = {}
    for key in partition_keys(comp.families):
        app = _dec(seg.partition.get(key, 0))
        partition[key] = {"appearances": app, "share": analyze._div(app, decks)}
    return {"families": families, "partition": partition}


# ---------------------------------------------------------------------------
# M56 — paires fréquentes
# ---------------------------------------------------------------------------


def pair_entry(a: int, b: int, n_a: Any, n_ab: Any, n_b: Any, n: Any) -> dict[str, Any]:
    """M56 : `P(B|A) = n_AB / n_A`, Wilson (`k = n_AB`, `n = n_A`, `"sum_w"` : taille `n_A`, M37),
    `lift = n_AB × N / (n_A × n_B)`."""
    p = Fraction(n_ab) / Fraction(n_a)
    return {"a": a, "b": b, "n_a": n_a, "n_ab": n_ab, "p_b_given_a": float(p),
            "p_ci": analyze.wilson_p(float(p), float(n_a)),
            "lift": float(Fraction(n_ab) * Fraction(n) / (Fraction(n_a) * Fraction(n_b)))}


def select_pairs(a: int, n_a: Any, companions: Iterable[tuple[int, Any, Any]], n: Any) -> list[dict[str, Any]]:
    """M56 : compagnons éligibles `(b, n_AB, n_B)` de `A` triés par `P(B|A)` décroissant, puis `lift`
    décroissant, puis id de `B` ; les `SEASON_PAIRS_PER_CARD` premiers (valeurs exactes pour le tri)."""
    def key(c: tuple[int, Any, Any]) -> tuple[Fraction, Fraction, int]:
        b, n_ab, n_b = c
        return -Fraction(n_ab) / Fraction(n_a), -Fraction(n_ab) * Fraction(n) / (Fraction(n_a) * Fraction(n_b)), b
    kept = sorted(companions, key=key)[:config.SEASON_PAIRS_PER_CARD]
    return [pair_entry(a, b, n_a, n_ab, n_b, n) for b, n_ab, n_b in kept]


def pairs_block(comp: SeasonComputation, bound: int) -> list[dict[str, Any]]:
    """M56 par segment : `n_A`, `n_B` = `appearances` de M51 (fenêtre `season`), `N` = `decks`, `n_AB` =
    Σ`appearances` des decks contenant A et B (arrondies chaque jour). Éligibles : `n_A ≥ PAIR_MIN_N_A`,
    `n_AB ≥ PAIR_MIN_N_AB`, `players_AB ≥ DECK_PUBLISH_MIN_PLAYERS` (tags distincts, entier, jamais
    écrits). Liste triée par `a`, puis dans l'ordre de M56."""
    seg = comp.segments[bound]
    win = comp.season_window(bound)
    n = win.totals["decks"]
    n_card = {c: v["appearances"] for c, v in win.cards.items()}
    min_ab = _micro(Fraction(str(config.PAIR_MIN_N_AB)))
    nab: Counter[tuple[int, int]] = Counter()
    for h, value in seg.deck_appearances.items():
        micro = _micro(value)
        for pair in combinations(sorted(seg.deck_cards[h]), 2):
            nab[pair] += micro
    heads = {c for c, v in n_card.items() if v >= config.PAIR_MIN_N_A}
    candidates = {pair for pair, v in nab.items() if v >= min_ab and (pair[0] in heads or pair[1] in heads)}
    players: dict[tuple[int, int], set[str]] = {pair: set() for pair in candidates}
    for h, tags in seg.deck_players.items():
        for pair in combinations(sorted(seg.deck_cards[h]), 2):
            acc = players.get(pair)
            if acc is not None and len(acc) < config.DECK_PUBLISH_MIN_PLAYERS:
                acc.update(tags)
    eligible: dict[int, list[tuple[int, Decimal, Any]]] = defaultdict(list)
    for (x, y) in sorted(candidates):
        if len(players[(x, y)]) < config.DECK_PUBLISH_MIN_PLAYERS:
            continue
        value = _dec(nab[(x, y)])
        for a, b in ((x, y), (y, x)):
            if a in heads:
                eligible[a].append((b, value, n_card[b]))
    return [entry for a in sorted(eligible) for entry in select_pairs(a, n_card[a], eligible[a], n)]


# ---------------------------------------------------------------------------
# Assemblage (blocs M49, M51, M52, M57 ; T62 et T63 complètent)
# ---------------------------------------------------------------------------


def card_ref(card_ids: Iterable[int], catalog: Mapping[int, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """M60 : référentiel des cartes du bilan (id, nom, icône, `elixirCost`), trié par id."""
    return [{"id": c, **{k: catalog.get(c, {}).get(k) for k in ("name", "icon", "elixirCost")}}
            for c in sorted(set(card_ids))]


def summary_blocks(comp: SeasonComputation) -> dict[str, Any]:
    """Blocs calculés du bilan (valeurs arrondies à `RATIO_DIGITS`, comptes pondérés à 6 décimales).

    Saison non publiable (M49) : `season` seul, sections M51–M57 vides. `comparability`, `validation`,
    `vs_previous`, `computed_at`, `content_sha256` sont ajoutés par T63 (écriture). Aucun tag écrit :
    les ensembles de tags ne donnent que des comptes entiers (`players`, seuils de M53, M54, M56)."""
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
        model = archetype_model(comp)
        out["cards"] = cards
        out["global"] = {**{str(b): global_block(comp, b) for b in comp.bounds},
                         "battles_season": comp.battles_season}
        out["decks"] = {str(b): decks_block(comp, b, model.attach) for b in comp.bounds}
        out["archetypes"] = {str(b): archetypes_block(comp, b, model) for b in comp.bounds}
        out["win_conditions"] = {str(b): win_conditions_block(comp, b) for b in comp.bounds}
        out["pairs"] = {str(b): pairs_block(comp, b) for b in comp.bounds}
        out["card_ref"] = card_ref([*(c["card_id"] for seg in cards.values() for c in seg),
                                    *(c for f in comp.families for c in f.card_ids)], comp.catalog)
    return analyze._rounded(out)


def summarize(
    season_battles: Any, quality_rows: QualityInput, *,
    catalog: Mapping[int, Mapping[str, Any]], bounds: Sequence[int] = config.SEGMENT_BOUNDS,
    win_conditions: Sequence[WinFamily] | None = None,
) -> dict[str, Any]:
    """Bilan (blocs calculés) depuis le rejeu (`season_replay.SeasonBattles` : `season_id`,
    `battles()`) et les lignes `quality_daily` de la saison ; familles de M55 (`None` : fichier du
    dépôt)."""
    comp = compute_season(season_battles.season_id, season_battles.battles(), quality_rows,
                          catalog=catalog, bounds=bounds, win_conditions=win_conditions)
    return summary_blocks(comp)


# ===========================================================================
# T63 — M58 comparabilité et écarts, M59 validation, M60 fichier, empreinte (M50), CLI
# ===========================================================================

SOURCE_ARCHIVE_REPLAY = "archive_replay"  # M50 v2.17 (D141 (3)) : seule source, règle et non clé de config
SCHEMA_FILE = "docs/season_summary.schema.json"  # M60, ARCHITECTURE §12.4 ; relatif à la racine du dépôt
# M54 : paramètres dont l'égalité rend deux sections d'archétypes comparables (M58) ; le plafond
# `SEASON_ARCHETYPES_MAX` n'en fait pas partie (il ne change que ce qui est écrit).
ARCHETYPE_PARAM_KEYS = ("ARCH_MAX_DISTANCE", "SEASON_ARCH_PIVOT_MIN_SIDES", "ARCH_PIVOT_MIN_PLAYERS",
                        "ARCH_CORE_MIN_SHARE", "ARCH_FLEX_MIN_SHARE", "ARCH_NAME_CARDS")
WARNING_PARTIAL = "partial"  # M58 : une des deux saisons est partielle (M49)
# M59 (4b) : seuil de comptage de `validation.daily_rows_gap_over_1pct` (fixé par le nom du champ ; informatif,
# aucune règle de validation n'en dépend depuis le retrait de SEASON_DAILY_GAP_MAX, D141 (1)).
DAILY_GAP_REPORT_SHARE = Fraction(1, 100)
# M59 (5) : motif d'un tag de joueur (texte de la spec) et clés qui porteraient un tag ou un rang de joueur.
TAG_PATTERN = re.compile(r"#[0289PYLQGRJCUV]{3,}")
PLAYER_KEYS = frozenset({"tag", "tags", "tag_a", "tag_b", "player_tag", "rank_a", "rank_b", "player_rank",
                         "rating", "elo_rating"})
CHECKS = ("schema", "last_run", "invariants", "daily_at_freeze", "privacy")  # M59 (1)–(5), dans l'ordre
_EXPLOITED_STATUS = ("ok", "degraded")
_TOL = Decimal(str(config.WEIGHT_TOL_PER_TERM))
_FAR_FUTURE = datetime(9999, 1, 1, tzinfo=timezone.utc)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def previous_season_id(season_id: str) -> str:
    """`s − 1` : saison dont le `debut` est juste avant celui de `s` (M58)."""
    start, _ = analyze.season_bounds(season_id)
    return analyze.season_id_of(start - timedelta(microseconds=1))


def _json_value(value: Any) -> Any:
    """Valeur de config au format JSON (tuples → listes), pour l'écriture et la comparaison."""
    return json.loads(json.dumps(value, default=list))


def _parse_time(value: datetime | str) -> datetime:
    t = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"horodatage naïf refusé : {value!r}")
    return t.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# M58 — bloc `comparability`
# ---------------------------------------------------------------------------


def comparability_keys() -> dict[str, Any]:
    return {k: _json_value(getattr(config, k)) for k in config.SEASON_COMPARABILITY_KEYS}


def archetype_params() -> dict[str, Any]:
    return {k: _json_value(getattr(config, k)) for k in ARCHETYPE_PARAM_KEYS}


def comparability_block(
    *, archives: Sequence[Mapping[str, Any]], last_run_id: int | None, last_run_started_at: datetime | None,
    git_sha: str | None, computed_at: datetime, catalog_sha256: str | None, win_conditions_sha256: str,
) -> dict[str, Any]:
    """M58 : méthode, `config_hash`, `git_sha`, entrées (M50 : `last_run`, archives lues dans l'ordre du
    rejeu avec leur SHA-256), clés de `SEASON_COMPARABILITY_KEYS`, méthode et paramètres de M54, SHA-256
    des référentiels. Les jours de M49 sont dans le bloc `season`."""
    archives = [dict(a) for a in archives]
    return {
        "schema": config.SEASON_SUMMARY_SCHEMA,
        "card_stats_method": config.CARD_STATS_METHOD,
        "config_hash": config.config_hash(),
        "git_sha": git_sha,
        "computed_at": iso_time(computed_at),
        "inputs": {
            "source": SOURCE_ARCHIVE_REPLAY,
            "last_run_id": last_run_id,
            "last_run_started_at": None if last_run_started_at is None else iso_time(last_run_started_at),
            "first_run_started_at": archives[0]["started_at"] if archives else None,
            "runs_read": len(archives),
            "archives": archives,
        },
        "keys": comparability_keys(),
        "season_archetype_method": config.SEASON_ARCHETYPE_METHOD,
        "archetype_params": archetype_params(),
        "catalog_sha256": catalog_sha256,
        "win_conditions_sha256": win_conditions_sha256,
    }


def _fmt_value(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def comparison(prev: Mapping[str, Any], cur: Mapping[str, Any]) -> tuple[bool, list[str], list[str]]:
    """M58 : (comparable, `reasons`, `warnings`). (1) mêmes valeurs pour chaque clé de
    `SEASON_COMPARABILITY_KEYS` (« CLÉ: valeur s − 1 ≠ valeur s ») ; (2) `days_valid ≥
    SEASON_COMPARE_MIN_VALID_DAYS` dans les deux (« SEASON_COMPARE_MIN_VALID_DAYS: {k} < 14 », d'abord
    `s − 1`). Saison partielle : `warnings` = `["partial"]`."""
    reasons = []
    prev_keys = (prev.get("comparability") or {}).get("keys") or {}
    cur_keys = (cur.get("comparability") or {}).get("keys") or {}
    for key in config.SEASON_COMPARABILITY_KEYS:
        a, b = prev_keys.get(key), cur_keys.get(key)
        if a != b:
            reasons.append(f"{key}: {_fmt_value(a)} ≠ {_fmt_value(b)}")
    for doc in (prev, cur):
        k = doc["season"]["days_valid"]
        if k < config.SEASON_COMPARE_MIN_VALID_DAYS:
            reasons.append(f"SEASON_COMPARE_MIN_VALID_DAYS: {k} < {config.SEASON_COMPARE_MIN_VALID_DAYS}")
    partial = any(doc["season"]["coverage"] == COVERAGE_PARTIAL for doc in (prev, cur))
    return not reasons, reasons, [WARNING_PARTIAL] if partial else []


# ---------------------------------------------------------------------------
# M58 — écarts avec la saison précédente (`vs_previous`)
# ---------------------------------------------------------------------------


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _diff(a: Any, b: Any) -> float | int | None:
    """`b − a` si les deux sont des nombres, sinon `None` (P3 : pas d'écart sur une valeur non écrite)."""
    if not (_is_number(a) and _is_number(b)):
        return None
    if isinstance(a, int) and isinstance(b, int):
        return b - a
    return float(Decimal(str(b)) - Decimal(str(a)))


def usage_change(a0: Any, n0: Any, u0: float | None, a1: Any, n1: Any, u1: float | None) -> dict[str, Any]:
    """M58 : `d_usage = usage(s) − usage(s − 1)` (fraction : 0,03 = 3 points), relatif, `z` de M39 (4)
    sur les sommes de saison, `notable` si `|z| ≥ SIGNAL_Z_MIN` et les conditions (2), (3), (5), (6)
    de M39 tiennent (`analyze.trend_signal`)."""
    out: dict[str, Any] = {"d_usage": None, "rel_d_usage": None, "z": None, "notable": False}
    if u0 is None or u1 is None:
        return out
    out["d_usage"] = _diff(u0, u1)
    out["rel_d_usage"] = float(Fraction(str(u1)) / Fraction(str(u0)) - 1) if u0 else None
    out["z"] = analyze.usage_z(a0, n0, a1, n1)
    out["notable"] = analyze.trend_signal(a0, n0, a1, n1) is not None
    return out


def cards_changes(prev_cards: Sequence[Mapping[str, Any]], cur_cards: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """M58 par segment : cartes présentes dans les deux bilans (`d_usage`, `z`, `notable`, `d_wr_rel`,
    `d_rank_end`), cartes **apparues** et **disparues** (ids triés)."""
    prev = {c["card_id"]: c for c in prev_cards}
    cur = {c["card_id"]: c for c in cur_cards}
    changes = []
    for cid in sorted(prev.keys() & cur.keys()):
        p, c = prev[cid], cur[cid]
        changes.append({
            "card_id": cid,
            **usage_change(p["appearances"], p["decks"], p.get("usage"), c["appearances"], c["decks"], c.get("usage")),
            "d_wr_rel": _diff(p.get("wr_rel"), c.get("wr_rel")),
            "d_rank_end": _diff(p.get("rank_end"), c.get("rank_end")),
        })
    return {"changes": changes, "appeared": sorted(cur.keys() - prev.keys()),
            "disappeared": sorted(prev.keys() - cur.keys())}


def global_changes(prev: Mapping[str, Any], cur: Mapping[str, Any]) -> dict[str, Any]:
    """M58 : différence de chaque mesure numérique de M57 (par segment, et `battles_season`) ; `null` si
    l'une des deux n'est pas écrite. Les intervalles ne sont pas différenciés."""
    out: dict[str, Any] = {}
    for key in sorted(prev.keys() & cur.keys()):
        a, b = prev[key], cur[key]
        if isinstance(a, Mapping) and isinstance(b, Mapping):
            out[key] = {k: _diff(a[k], b[k]) for k in sorted(a.keys() & b.keys())
                        if not isinstance(a[k], list) and not isinstance(b[k], list)}
        elif not isinstance(a, (list, Mapping)) and not isinstance(b, (list, Mapping)):
            out[key] = _diff(a, b)
    return out


def families_changes(prev: Mapping[str, Any], cur: Mapping[str, Any]) -> dict[str, Any]:
    """M58 : `d_share_F` pour chaque famille dont l'ensemble de `card_ids` est identique dans les deux
    bilans ; les autres sont listées dans `not_compared`."""
    pf, cf = prev.get("families") or {}, cur.get("families") or {}
    compared, skipped = {}, []
    for fid in sorted(pf.keys() | cf.keys()):
        p, c = pf.get(fid), cf.get(fid)
        if p is not None and c is not None and sorted(p["card_ids"]) == sorted(c["card_ids"]):
            compared[fid] = {"d_share": _diff(p.get("share"), c.get("share"))}
        else:
            skipped.append(fid)
    return {"families": compared, "not_compared": skipped}


def archetype_matching(prev_items: Sequence[Mapping[str, Any]], cur_items: Sequence[Mapping[str, Any]]
                       ) -> dict[str, Any]:
    """M58 : chaque archétype de `s` (par `appearances` décroissant, puis id) est apparié au pivot de
    `s − 1` **non encore apparié** le plus proche à `d ≤ ARCH_MAX_DISTANCE` (par `pivot_card_ids` ;
    égalité : plus d'`appearances` en `s − 1`, puis plus petit id) ; `d_usage` s'il est apparié, sinon
    `"new"` ; les pivots de `s − 1` non appariés sont `absent`."""
    used: set[str] = set()
    items = []
    for a in sorted(cur_items, key=lambda x: (-Decimal(str(x["appearances"])), int(x["archetype_id"]))):
        best: tuple[tuple[int, Decimal, int], Mapping[str, Any]] | None = None
        for p in prev_items:
            if p["archetype_id"] in used:
                continue
            d = deck_distance(a["pivot_card_ids"], p["pivot_card_ids"])
            if d > config.ARCH_MAX_DISTANCE:
                continue
            key = (d, -Decimal(str(p["appearances"])), int(p["archetype_id"]))
            if best is None or key < best[0]:
                best = (key, p)
        if best is None:
            items.append({"archetype_id": a["archetype_id"], "previous_archetype_id": None, "status": "new",
                          "d_usage": None})
        else:
            p = best[1]
            used.add(p["archetype_id"])
            items.append({"archetype_id": a["archetype_id"], "previous_archetype_id": p["archetype_id"],
                          "status": "matched", "d_usage": _diff(p.get("usage"), a.get("usage"))})
    return {"items": items, "absent": [p["archetype_id"] for p in prev_items if p["archetype_id"] not in used]}


def archetypes_changes(prev: Mapping[str, Any], cur: Mapping[str, Any]) -> dict[str, Any]:
    """M58 : archétypes comparables seulement si `SEASON_ARCHETYPE_METHOD` et les paramètres de M54 sont
    égaux (en plus de la règle générale)."""
    pc, cc = prev.get("comparability") or {}, cur.get("comparability") or {}
    reasons = []
    if pc.get("season_archetype_method") != cc.get("season_archetype_method"):
        reasons.append(f"SEASON_ARCHETYPE_METHOD: {_fmt_value(pc.get('season_archetype_method'))} ≠ "
                       f"{_fmt_value(cc.get('season_archetype_method'))}")
    pp, cp = pc.get("archetype_params") or {}, cc.get("archetype_params") or {}
    for key in ARCHETYPE_PARAM_KEYS:
        if pp.get(key) != cp.get(key):
            reasons.append(f"{key}: {_fmt_value(pp.get(key))} ≠ {_fmt_value(cp.get(key))}")
    if reasons:
        return {"comparable": False, "reasons": reasons, "segments": {}}
    segs = sorted(prev["archetypes"].keys() & cur["archetypes"].keys(), key=int)
    return {"comparable": True, "reasons": [],
            "segments": {seg: archetype_matching(prev["archetypes"][seg]["items"], cur["archetypes"][seg]["items"])
                         for seg in segs}}


def vs_previous_block(prev: Mapping[str, Any] | None, cur: Mapping[str, Any]) -> dict[str, Any] | None:
    """M58 : `null` sans bilan de `s − 1` ; sinon `previous_season_id`, `comparable`, `reasons`,
    `warnings`, et, **seulement si comparable** (D115 : jamais de calcul entre deux méthodes), les écarts
    `cards`, `global`, `win_conditions`, `archetypes`. Nombres signés, sans couleur ni flèche (M38)."""
    if prev is None:
        return None
    comparable, reasons, warnings = comparison(prev, cur)
    out: dict[str, Any] = {"previous_season_id": prev["season_id"], "comparable": comparable,
                           "reasons": reasons, "warnings": warnings}
    if not comparable:
        return out
    segs = sorted(prev["cards"].keys() & cur["cards"].keys(), key=int)
    out["cards"] = {seg: cards_changes(prev["cards"][seg], cur["cards"][seg]) for seg in segs}
    out["global"] = global_changes(prev["global"], cur["global"])
    out["win_conditions"] = {seg: families_changes(prev["win_conditions"][seg], cur["win_conditions"][seg])
                             for seg in sorted(prev["win_conditions"].keys() & cur["win_conditions"].keys(), key=int)}
    out["archetypes"] = archetypes_changes(prev, cur)
    return analyze._rounded(out)


# ---------------------------------------------------------------------------
# M59 (2) — `last_run`
# ---------------------------------------------------------------------------


def last_run_min_start(season_id: str) -> datetime:
    """M50, M59 (2) : `last_run` démarré à `d_R' + 3 j` 00:00 UTC + `CARD_DAY_CLOSE_LAG_H` ou plus tard
    (`d_R' + 3 j` = lendemain du jour de référence `D = d_R' + CARD_STATS_RECOMPUTE_DAYS`, M41)."""
    _, end = analyze.season_bounds(season_id)
    close = end.date() + timedelta(days=config.CARD_STATS_RECOMPUTE_DAYS + 1)
    return analyze.day_start(close) + timedelta(hours=config.CARD_DAY_CLOSE_LAG_H)


def _is_replay(run: Any) -> bool:
    from tracker.models import is_replay

    return is_replay(run)


def last_run_errors(season_id: str, run: Any) -> list[str]:
    """M59 (2) : démarré à `last_run_min_start` ou plus tard, statut `ok` ou `degraded`, non rejoué."""
    if run is None:
        return ["last_run : aucun passage ok/degraded non rejoué dans la fenêtre"]
    errors = []
    started = _parse_time(run.started_at)
    lower = last_run_min_start(season_id)
    if started < lower:
        errors.append(f"last_run {run.run_id} démarré à {iso_time(started)} < {iso_time(lower)} (M50)")
    if str(run.status) not in _EXPLOITED_STATUS:
        errors.append(f"last_run {run.run_id} : statut {str(run.status)!r} (ok ou degraded attendu)")
    if _is_replay(run):
        errors.append(f"last_run {run.run_id} : passage de rejeu (notes.replay_of)")
    return errors


def pick_last_run(runs: Iterable[Any], season_id: str, last_run_id: int | None = None) -> Any:
    """M50 : `last_run` par défaut = dernier passage **non rejoué**, `ok` ou `degraded`, démarré avant
    `d_R' + 3 j` + `ANALYZE_TIME_UTC` ; ou le passage `last_run_id` (contrôlé ensuite par M59 (2))."""
    from tracker.season_replay import default_until

    runs = list(runs)
    if last_run_id is not None:
        return next((r for r in runs if r.run_id == last_run_id), None)
    until = default_until(season_id)
    eligible = [r for r in runs if r.started_at is not None and _parse_time(r.started_at) < until
                and str(r.status) in _EXPLOITED_STATUS and not _is_replay(r)]
    return max(eligible, key=lambda r: (_parse_time(r.started_at), r.run_id), default=None)


# ---------------------------------------------------------------------------
# M59 (3) — invariants de saison
# ---------------------------------------------------------------------------


def _d(value: Any) -> Decimal:
    return Decimal(0) if value is None else Decimal(str(value))


def segment_terms(comp: SeasonComputation) -> dict[str, dict[str, int]]:
    """Nombre de termes arrondis sommés par segment (D146) : (deck exact, jour) et (classe de
    partition, jour) ; sert à la tolérance `WEIGHT_TOL_PER_TERM × t` de M59 (3)."""
    return {str(b): {"deck_terms": seg.deck_terms, "partition_terms": seg.partition_terms}
            for b, seg in comp.segments.items()}


def _within(a: Decimal, b: Decimal, t: int) -> bool:
    return abs(a - b) <= _TOL * t


def invariant_errors(doc: Mapping[str, Any], terms: Mapping[str, Mapping[str, int]]) -> list[str]:
    """M59 (3), à la tolérance de M33 (3) `WEIGHT_TOL_PER_TERM × t`, `t` = nombre de valeurs arrondies
    (une par terme quotidien) entrant dans les deux membres :

    - par carte : `wins + losses + draws + Mi = A` (`t` = 5 × `days_present`) ;
    - par segment : Σ `A` = `DECK_SIZE × decks` (`t` = Σ `days_present` + `DECK_SIZE × days_used`) ;
      decks publiés + `other_decks` = `decks` ; archétypes publiés + `other` + `none` = `decks`
      (`t` = termes (deck, jour) + `days_used`) ; partition de M55 = `decks` (`t` = termes (classe, jour)
      + `days_used`) ;
    - emboîtement Top 100 ≤ Top 500 ≤ Top 1000 de `decks`, `sides_raw`, `players`, `battles`.

    Saison non publiable : sections vides, rien à vérifier."""
    errors: list[str] = []
    if not doc.get("cards"):
        return errors
    for seg in sorted(doc["cards"], key=int):
        g = doc["global"][seg]
        decks, days = _d(g["decks"]), int(g["days_used"])
        sum_a, t_a = Decimal(0), 0
        for c in doc["cards"][seg]:
            lhs = sum((_d(c[k]) for k in ("wins", "losses", "draws", "mirror_appearances")), Decimal(0))
            if not _within(lhs, _d(c["appearances"]), 5 * int(c["days_present"])):
                errors.append(f"Top {seg}, carte {c['card_id']} : wins + losses + draws + Mi = {lhs} ≠ A = "
                              f"{c['appearances']}")
            sum_a += _d(c["appearances"])
            t_a += int(c["days_present"])
        if not _within(sum_a, config.DECK_SIZE * decks, t_a + config.DECK_SIZE * days):
            errors.append(f"Top {seg} : Σ A = {sum_a} ≠ {config.DECK_SIZE} × decks = {config.DECK_SIZE * decks}")
        t_deck = terms.get(seg, {}).get("deck_terms", 0) + days
        block = doc["decks"][seg]
        total = sum((_d(d["appearances"]) for d in block["items"]), _d(block["other_decks"]["appearances"]))
        if not _within(total, decks, t_deck):
            errors.append(f"Top {seg} : decks publiés + other_decks = {total} ≠ decks = {decks}")
        arch = doc["archetypes"][seg]
        total = sum((_d(a["appearances"]) for a in arch["items"]),
                    _d(arch["other"]["appearances"]) + _d(arch["none"]["appearances"]))
        if not _within(total, decks, t_deck):
            errors.append(f"Top {seg} : archétypes + other + none = {total} ≠ decks = {decks}")
        part = doc["win_conditions"][seg]["partition"]
        total = sum((_d(v["appearances"]) for v in part.values()), Decimal(0))
        if not _within(total, decks, terms.get(seg, {}).get("partition_terms", 0) + days):
            errors.append(f"Top {seg} : partition M55 = {total} ≠ decks = {decks}")
    segs = sorted(doc["cards"], key=int)
    for lo, hi in pairwise(segs):
        a, b = doc["global"][lo], doc["global"][hi]
        if _d(a["decks"]) > _d(b["decks"]) + _TOL * (int(a["days_used"]) + int(b["days_used"])):
            errors.append(f"emboîtement : decks Top {lo} = {a['decks']} > Top {hi} = {b['decks']}")
        for key in ("sides_raw", "players", "battles"):
            if a[key] > b[key]:
                errors.append(f"emboîtement : {key} Top {lo} = {a[key]} > Top {hi} = {b[key]}")
    return errors


# ---------------------------------------------------------------------------
# M59 (4a), (4b) — cohérence avec les agrégats publiés
# ---------------------------------------------------------------------------


@dataclass
class DailyCheck:
    """Résultat de (4a) (bloquant : `errors`) et (4b) (informatif : écart de l'état final)."""

    compared: int = 0
    other_method: int = 0
    errors: list[str] = field(default_factory=list)
    max_gap: dict[str, Any] | None = None  # {value, day, segment}
    over_1pct: int = 0
    # Informatif, résumé du job seulement : jours **invalides** à côtés comptés dans l'état final sans
    # aucune ligne en base (D147 (2) ; un jour valide sans ligne est un échec de (4a), dans `errors`).
    days_without_rows: list[str] = field(default_factory=list)

    def block(self) -> dict[str, Any]:
        return {"daily_rows_compared": self.compared, "daily_rows_other_method": self.other_method,
                "max_daily_decks_gap": self.max_gap, "daily_rows_gap_over_1pct": self.over_1pct}


def daily_gate(db_sides_raw: int, db_decks: Any, gel_sides_raw: int, gel_decks: Any) -> list[str]:
    """M59 (4a) pour une ligne : `sides_raw` **égal** et `|decks(gel) − decks(base)| ≤
    WEIGHT_TOL_PER_TERM × t`, `t` = 2 (une valeur arrondie de chaque côté). Rend les motifs d'échec."""
    errors = []
    if int(gel_sides_raw) != int(db_sides_raw):
        errors.append(f"sides_raw au gel {gel_sides_raw} ≠ base {db_sides_raw}")
    if not _within(_d(gel_decks), _d(db_decks), 2):
        errors.append(f"decks au gel {_d(gel_decks)} ≠ base {_d(db_decks)}")
    return errors


def decks_gap(final_decks: Any, db_decks: Any) -> Fraction | None:
    """M59 (4b) : `(decks(bilan) − decks(base)) / decks(base)`, `None` si `decks(base) = 0`."""
    base = Fraction(str(db_decks))
    return None if base == 0 else (Fraction(str(final_decks)) - base) / base


def _rows_at(arrivals: Mapping[int, Any], rows: Iterable[BattleRow], g: datetime) -> list[BattleRow]:
    """État « au gel `g` » (`SeasonBattles.as_of`, §12.2) restreint à des combats donnés : combat présent
    si `seen_at < g`, rang gardé s'il a été rempli avant `g`."""
    out = []
    for row in rows:
        a = arrivals[row.battle_id]
        if a.seen_at >= g:
            continue
        ra = row.rank_a if a.rank_a_at is not None and a.rank_a_at < g else None
        rb = row.rank_b if a.rank_b_at is not None and a.rank_b_at < g else None
        out.append(row if (ra, rb) == (row.rank_a, row.rank_b) else replace(row, rank_a=ra, rank_b=rb))
    return out


def daily_check(season_battles: Any, card_totals: Iterable[Mapping[str, Any]], comp: SeasonComputation) -> DailyCheck:
    """M59 (4a), (4b) (ARCHITECTURE §12.5, D141 (1), D142 (2)).

    (4a) : pour chaque ligne `card_daily_totals` de la saison et de méthode `CARD_STATS_METHOD`, `g` =
    son `computed_at` ; `sides_raw` et `decks` du couple (jour, segment) recalculés par
    `analyze.compute_daily` / `daily_rows` sur l'état au gel `g` des combats **de ce jour** (une passe
    par valeur distincte de `g`). Échecs : écart (`daily_gate`) ; couple sans ligne en base mais avec des
    côtés comptés au gel (gel du jour = plus grand `computed_at` de ses lignes) ; ligne en base sans
    côté au gel ; jour **valide** à côtés comptés dans l'état final sans aucune ligne en base (D147 (2) :
    un jour valide doit avoir ses lignes, P1). Lignes d'une autre méthode : comptées seulement.
    (4b) : écart relatif de `decks` entre l'état final (`comp`) et la base, sur les lignes comparées. Un
    jour **invalide** sans aucune ligne en base mais avec des côtés dans l'état final n'a pas de gel : il
    est seulement signalé (`days_without_rows`, résumé du job)."""
    s = comp.season_id
    out = DailyCheck()
    rows_m: dict[tuple[date, int], Mapping[str, Any]] = {}
    other_keys: set[tuple[date, int]] = set()
    days_with_rows: set[date] = set()
    for row in card_totals:
        if row.get("season_id", s) != s:
            continue
        key = (_as_date(row["day"]), int(row["segment"]))
        days_with_rows.add(key[0])
        if row.get("method") != config.CARD_STATS_METHOD:
            out.other_method += 1
            other_keys.add(key)
            continue
        rows_m[key] = row
    gels: dict[datetime, set[date]] = defaultdict(set)
    day_gel: dict[date, datetime] = {}
    for (d, _), row in rows_m.items():
        g = _parse_time(row["computed_at"])
        gels[g].add(d)
        day_gel[d] = max(day_gel.get(d, g), g)
    by_day: dict[date, list[BattleRow]] = defaultdict(list)
    for r in season_battles.battles():
        by_day[r.battle_time.date()].append(r)
    zero = {"sides_raw": 0, "decks": Decimal(0)}
    for g in sorted(gels):
        days = sorted(gels[g])
        rows = [r for d in days for r in _rows_at(season_battles.arrivals, by_day.get(d, ()), g)]
        _, totals = analyze.daily_rows(analyze.compute_daily(rows, bounds=comp.bounds), "", g)
        at_gel = {(t["day"], t["segment"]): t for t in totals if t["season_id"] == s}
        for d in days:
            for b in comp.bounds:
                db = rows_m.get((d, b))
                got = at_gel.get((d, b))
                if db is not None and _parse_time(db["computed_at"]) == g:
                    out.compared += 1
                    ref = got or zero
                    why = daily_gate(db["sides_raw"], db["decks"], ref["sides_raw"], ref["decks"])
                    if got is None and int(db["sides_raw"]) > 0:
                        why = ["ligne en base sans côté compté au gel", *why]
                    out.errors += [f"(4a) {d.isoformat()} Top {b} (gel {iso_time(g)}) : {w}" for w in why]
                elif db is None and (d, b) not in other_keys and day_gel[d] == g and got and got["sides_raw"] > 0:
                    out.errors.append(f"(4a) {d.isoformat()} Top {b} (gel {iso_time(g)}) : {got['sides_raw']} "
                                      "côtés comptés au gel, aucune ligne en base")
    for d in comp.days:
        if d in days_with_rows:
            continue
        sides = sum(int(t["sides_raw"]) for b in comp.bounds if (t := comp.data.totals.get((s, d, b))) is not None)
        if sides == 0:
            continue  # ni côté compté ni ligne : rien à comparer
        if comp.valid(d):
            # D147 (2) : un jour valide doit avoir ses lignes publiées (P1) ; sans ligne, échec bloquant.
            out.errors.append(f"(4a) {d.isoformat()} : jour valide sans aucune ligne card_daily_totals en base "
                              f"({sides} côtés comptés dans l'état final)")
        else:
            out.days_without_rows.append(d.isoformat())
    best: tuple[Fraction, date, int] | None = None
    for (d, b), db in sorted(rows_m.items()):
        final = comp.data.totals.get((s, d, b))
        gap = decks_gap(final["decks"] if final else 0, db["decks"])
        if gap is None:
            continue
        if abs(gap) > DAILY_GAP_REPORT_SHARE:
            out.over_1pct += 1
        if best is None or abs(gap) > abs(best[0]):
            best = (gap, d, b)
    if best is not None:
        out.max_gap = {"value": round(float(best[0]), analyze.RATIO_DIGITS) + 0.0, "day": best[1].isoformat(),
                       "segment": best[2]}
    return out


# ---------------------------------------------------------------------------
# M59 (5) vie privée, (1) schéma et taille
# ---------------------------------------------------------------------------


def _player_keys(obj: Any, path: str = "") -> list[str]:
    found = []
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            if k in PLAYER_KEYS:
                found.append(f"{path}/{k}")
            found += _player_keys(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += _player_keys(v, f"{path}/{i}")
    return found


def privacy_errors(doc: Mapping[str, Any], text: str | None = None) -> list[str]:
    """M59 (5) : aucune entité de M53, M54, M56 sous ses seuils ni au-delà de son plafond, aucun motif
    de tag dans le texte du fichier, aucune clé de tag ou de rang de joueur."""
    text = analyze.dump_json(doc) if text is None else text
    errors = []
    match = TAG_PATTERN.search(text)
    if match:
        errors.append(f"motif de tag dans le fichier (position {match.start()})")
    errors += [f"clé de joueur interdite : {p}" for p in _player_keys(doc)]
    for kind, limit in (("decks", config.SEASON_DECKS_MAX), ("archetypes", config.SEASON_ARCHETYPES_MAX)):
        for seg, block in (doc.get(kind) or {}).items():
            if len(block["items"]) > limit:
                errors.append(f"{kind} Top {seg} : {len(block['items'])} > {limit}")
            for item in block["items"]:
                if not deck_publishable(_d(item["appearances"]), int(item["players"])):
                    errors.append(f"{kind} Top {seg} : entité sous seuil publiée "
                                  f"({item.get('deck_hash', item.get('archetype_id'))})")
    for seg, pairs in (doc.get("pairs") or {}).items():
        per_card = Counter(p["a"] for p in pairs)
        errors += [f"pairs Top {seg} : carte {a} a {n} > {config.SEASON_PAIRS_PER_CARD} compagnons"
                   for a, n in sorted(per_card.items()) if n > config.SEASON_PAIRS_PER_CARD]
        errors += [f"pairs Top {seg} : paire ({p['a']}, {p['b']}) sous seuil" for p in pairs
                   if _d(p["n_a"]) < config.PAIR_MIN_N_A or _d(p["n_ab"]) < config.PAIR_MIN_N_AB]
    return errors


def load_schema(root: Path | str | None = None) -> dict[str, Any]:
    path = Path(root if root is not None else _REPO_ROOT) / SCHEMA_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def schema_errors(doc: Mapping[str, Any], nbytes: int, schema: Mapping[str, Any] | None = None) -> list[str]:
    """M59 (1) : taille ≤ `SEASON_SUMMARY_MAX_BYTES` (octets du fichier écrit) et schéma
    `season_summary/1` (`docs/season_summary.schema.json`, validation par `jsonschema`). Sans
    `jsonschema` installé, le contrôle échoue (jamais de bilan validé sans schéma vérifié)."""
    errors = []
    if nbytes > config.SEASON_SUMMARY_MAX_BYTES:
        errors.append(f"taille {nbytes} octets > SEASON_SUMMARY_MAX_BYTES = {config.SEASON_SUMMARY_MAX_BYTES}")
    if doc.get("schema") != config.SEASON_SUMMARY_SCHEMA:
        errors.append(f"schema {doc.get('schema')!r} ≠ {config.SEASON_SUMMARY_SCHEMA!r}")
    try:
        import jsonschema
    except ImportError:
        return [*errors, "jsonschema absent : schéma non vérifié (installer l'extra postgres du paquet)"]
    validator = jsonschema.Draft202012Validator(schema if schema is not None else load_schema())
    for e in sorted(validator.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))[:20]:
        errors.append(f"schéma : /{'/'.join(map(str, e.absolute_path))} : {e.message[:200]}")
    return errors


# ---------------------------------------------------------------------------
# M50 empreinte, M60 fichier
# ---------------------------------------------------------------------------


def _fingerprint_view(doc: Mapping[str, Any]) -> dict[str, Any]:
    """Bilan privé de `computed_at` (racine et `comparability`), `comparability.inputs.source` et
    `content_sha256` (M50) ; la liste des archives lues reste."""
    view = {k: v for k, v in doc.items() if k not in ("computed_at", "content_sha256")}
    if isinstance(view.get("comparability"), Mapping):
        comp = {k: v for k, v in view["comparability"].items() if k != "computed_at"}
        if isinstance(comp.get("inputs"), Mapping):
            comp["inputs"] = {k: v for k, v in comp["inputs"].items() if k != "source"}
        view["comparability"] = comp
    return view


def content_sha256(doc: Mapping[str, Any]) -> str:
    """M50 : SHA-256 du JSON canonique (clés triées, sans espaces, UTF-8) de `_fingerprint_view(doc)`."""
    text = json.dumps(_fingerprint_view(doc), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256_hex(text.encode("utf-8"))


def finalize(doc: dict[str, Any], computed_at: datetime) -> dict[str, Any]:
    """Pose `computed_at` (racine et `comparability`) puis `content_sha256`."""
    out = analyze._rounded(doc)
    out["computed_at"] = iso_time(computed_at)
    if isinstance(out.get("comparability"), dict):
        out["comparability"]["computed_at"] = out["computed_at"]
    out["content_sha256"] = content_sha256(out)
    return out


def summary_path(root: Path | str, season_id: str) -> Path:
    return Path(root) / config.DATA_SEASONS_DIR / f"{season_id}.json"


def read_summary(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def archive_errors(existing: Mapping[str, Any] | None, archives: Sequence[Mapping[str, Any]]) -> list[str]:
    """M50 v2.17 (D141 (6)) : si un bilan existe déjà, chacune de ses archives doit être relue avec le même
    SHA-256 ; une archive absente ou modifiée arrête le calcul (aucun bilan écrit)."""
    if existing is None:
        return []
    new = {a["asset"]: a for a in archives}
    errors = []
    for a in ((existing.get("comparability") or {}).get("inputs") or {}).get("archives") or []:
        b = new.get(a["asset"])
        if b is None:
            errors.append(f"archive {a['asset']} du bilan existant absente du rejeu")
        elif b["sha256"] != a["sha256"]:
            errors.append(f"archive {a['asset']} : SHA-256 {b['sha256']} ≠ {a['sha256']} du bilan existant")
    return errors


# ---------------------------------------------------------------------------
# Assemblage du bilan complet
# ---------------------------------------------------------------------------


@dataclass
class SummaryResult:
    """Bilan finalisé, texte du fichier et motifs d'échec par contrôle (`inputs` puis M59 (1)–(5))."""

    doc: dict[str, Any]
    text: str
    errors: dict[str, list[str]]
    daily: DailyCheck

    @property
    def nbytes(self) -> int:
        return len(self.text.encode("utf-8"))

    @property
    def validated(self) -> bool:
        return not any(self.errors.values())

    def first_error(self) -> tuple[str, str] | None:
        for name in ("inputs", *CHECKS):
            if self.errors.get(name):
                return name, self.errors[name][0]
        return None


def validation_block(errors: Mapping[str, Sequence[str]], daily: DailyCheck) -> dict[str, Any]:
    """M59 : `checks` (contrôle passé ou non ; (1) est vérifié sur le fichier final, après l'empreinte)
    et chiffres de (4a), (4b)."""
    return {"checks": {k: not errors.get(k) for k in CHECKS}, **daily.block()}


def build_summary(
    season_battles: Any, quality_rows: QualityInput, *, catalog: Mapping[int, Mapping[str, Any]],
    card_totals: Iterable[Mapping[str, Any]], last_run: Any, computed_at: datetime, git_sha: str | None,
    previous: Mapping[str, Any] | None = None, existing: Mapping[str, Any] | None = None,
    catalog_sha256: str | None = None, win_conditions_bytes: bytes | None = None,
    bounds: Sequence[int] = config.SEGMENT_BOUNDS, schema: Mapping[str, Any] | None = None,
) -> SummaryResult:
    """Bilan complet (M49–M60) et contrôles M59 (1)–(5), sans effet : `season_battles` = rejeu
    (`SeasonBattles` : `season_id`, `battles()`, `arrivals`, `inputs()`), `quality_rows` et `card_totals`
    lus par l'appelant, `previous` = bilan de `s − 1` (s'il existe), `existing` = bilan déjà écrit de `s`
    (contrôle des archives). Référentiel de M55 : les octets de `WIN_CONDITIONS_FILE` (lus une fois,
    SHA-256 sur ces octets ; `None` : fichier du dépôt)."""
    if win_conditions_bytes is None:
        win_conditions_bytes = (_REPO_ROOT / config.WIN_CONDITIONS_FILE).read_bytes()
    families = parse_win_conditions(json.loads(win_conditions_bytes))
    comp = compute_season(season_battles.season_id, season_battles.battles(), quality_rows, catalog=catalog,
                          bounds=bounds, win_conditions=families)
    blocks = summary_blocks(comp)
    archives = season_battles.inputs()
    errors: dict[str, list[str]] = {"inputs": archive_errors(existing, archives), **{k: [] for k in CHECKS}}
    errors["last_run"] = last_run_errors(comp.season_id, last_run)
    errors["invariants"] = invariant_errors(blocks, segment_terms(comp))
    daily = daily_check(season_battles, card_totals, comp)
    errors["daily_at_freeze"] = daily.errors
    doc = dict(blocks)
    doc["comparability"] = comparability_block(
        archives=archives, last_run_id=None if last_run is None else last_run.run_id,
        last_run_started_at=None if last_run is None else _parse_time(last_run.started_at), git_sha=git_sha,
        computed_at=computed_at, catalog_sha256=catalog_sha256,
        win_conditions_sha256=sha256_hex(win_conditions_bytes))
    doc["vs_previous"] = vs_previous_block(previous, doc)
    errors["privacy"] = privacy_errors(doc)
    doc["validation"] = validation_block(errors, daily)
    doc = finalize(doc, computed_at)
    text = analyze.dump_json(doc)
    errors["schema"] = schema_errors(doc, len(text.encode("utf-8")), schema)
    return SummaryResult(doc, text, errors, daily)


def write_summary(root: Path | str, result: SummaryResult, *, dry_run: bool = False) -> bool:
    """M59 (6) côté fichier : écrit `data/seasons/{s}.json` seulement si le bilan est validé et que le
    fichier existant n'a pas déjà la même `content_sha256` (D143 (3) : rien n'est réécrit, pas de commit
    vide). Rend `True` si le fichier est (ou serait, en simulation) écrit."""
    if not result.validated:
        raise ValueError("bilan non validé : rien n'est écrit (M59)")
    path = summary_path(root, result.doc["season_id"])
    existing = read_summary(path)
    if existing is not None and existing.get("content_sha256") == result.doc["content_sha256"]:
        return False
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.text, encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Effets : `compute` et `witness` (ARCHITECTURE §12.3, §12.6) ; `due` : T67
# ---------------------------------------------------------------------------


def _manifest(path: Path | None) -> list[dict[str, Any]]:
    """`--manifest` : liste `{release, asset, bytes}` produite par le workflow (`assets.json`)."""
    if path is None:
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data.get("assets", data) if isinstance(data, Mapping) else data
    return [{"release": str(a["release"]), "asset": str(a["asset"]), "bytes": int(a["bytes"])} for a in items]


def compute_inputs_errors(paths: Sequence[Path], runs: Sequence[Any], last_run: Any,
                          manifest: Sequence[Mapping[str, Any]]) -> list[str]:
    """Entrées de `compute` (§12.3) : chaque passage de la fenêtre jusqu'à `last_run` qui a un
    `archive_ref` a son archive téléchargée ; chaque asset du manifeste est présent avec ses octets."""
    names = {p.name: p for p in paths}
    errors = []
    if last_run is not None:
        until = _parse_time(last_run.started_at)
        for r in runs:
            if r.archive_ref and r.started_at is not None and _parse_time(r.started_at) <= until:
                asset = str(r.archive_ref).rsplit("/", 1)[-1]
                if asset not in names:
                    errors.append(f"archive du passage {r.run_id} absente : {r.archive_ref}")
    for item in manifest:
        path = names.get(item["asset"])
        if path is not None and path.stat().st_size != item["bytes"]:
            errors.append(f"archive {item['asset']} : {path.stat().st_size} octets ≠ {item['bytes']} du manifeste")
    return errors


def compute_report(result: SummaryResult, *, written: bool, path: Path, duration_s: float,
                   battles: int) -> dict[str, Any]:
    """Résumé du job (Q56, Q57) : taille, durée, archives, combats, entités publiées, (4a), (4b)."""
    doc = result.doc
    return {
        "season_id": doc["season_id"], "validated": result.validated, "written": written, "path": str(path),
        "bytes": result.nbytes, "duration_s": round(duration_s, 1),
        "archives": doc["comparability"]["inputs"]["runs_read"], "battles": battles,
        "content_sha256": doc["content_sha256"],
        "published": {seg: {"decks": len(doc["decks"][seg]["items"]),
                            "archetypes": len(doc["archetypes"][seg]["items"]),
                            "pairs": len(doc["pairs"].get(seg, []))} for seg in sorted(doc["decks"], key=int)},
        **result.daily.block(), "days_without_rows": result.daily.days_without_rows,
        "errors": {k: v for k, v in result.errors.items() if v},
    }


def _step_summary(lines: Sequence[str]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


def _print_report(report: Mapping[str, Any]) -> None:
    lines = [f"### Bilan de saison {report['season_id']}",
             f"- validé : {report['validated']} ; écrit : {report['written']} ({report['path']})",
             (f"- taille : {report['bytes']} octets (plafond {config.SEASON_SUMMARY_MAX_BYTES}) ; durée : "
              f"{report['duration_s']} s"),
             f"- archives lues : {report['archives']} ; combats rejoués : {report['battles']}",
             (f"- (4a) lignes comparées : {report['daily_rows_compared']} ; autre méthode : "
              f"{report['daily_rows_other_method']}"),
             (f"- (4b) max_daily_decks_gap : {report['max_daily_decks_gap']} ; lignes > 1 % : "
              f"{report['daily_rows_gap_over_1pct']} ; jours invalides sans ligne en base : "
              f"{report['days_without_rows'] or 'aucun'}")]
    lines += [f"- Top {seg} publiés : {v['decks']} decks, {v['archetypes']} archétypes, {v['pairs']} paires"
              for seg, v in report["published"].items()]
    for name, errs in report["errors"].items():
        lines += [f"- échec {name} : {e}" for e in errs[:20]]
    print("\n".join(lines))
    _step_summary(lines)


def run_compute(
    storage: Any, *, season_id: str, archives_dir: Path, root: Path, now: datetime,
    manifest: Path | None = None, last_run_id: int | None = None, git_sha: str | None = None,
    dry_run: bool = False,
) -> int:
    """`compute` : rejeu de l'archive (M50), bilan, contrôles M59 (1)–(5), écriture du fichier (sauf
    `dry_run`, ou empreinte inchangée). Code 0 seulement si tout passe. Lit `collection_runs`,
    `quality_daily`, `card_daily_totals` ; jamais `battles`."""
    import time as time_module

    from tracker.season_replay import (
        SeasonReplayError,
        first_day,
        last_day,
        replay_season,
        select_archives,
    )

    started = time_module.monotonic()
    since = analyze.day_start(first_day(season_id))
    runs = storage.list_runs(since, _FAR_FUTURE)
    last_run = pick_last_run(runs, season_id, last_run_id)
    if last_run is None:
        cli.gh_error(f"tracker.season_summary compute {season_id} : aucun last_run (M50)"
                     + (f", passage {last_run_id} introuvable" if last_run_id is not None else ""))
        return 1
    items = _manifest(manifest)
    try:
        paths = select_archives([archives_dir], season_id, _parse_time(last_run.started_at))
        input_errors = compute_inputs_errors(paths, runs, last_run, items)
        if input_errors:
            for e in input_errors:
                cli.gh_error(f"tracker.season_summary compute {season_id} : {e}")
            return 1
        window = [r for r in runs if _parse_time(r.started_at) <= _parse_time(last_run.started_at)]
        sb = replay_season(paths, season_id, releases={a["asset"]: a["release"] for a in items},
                           origin_runs=window)
    except (SeasonReplayError, FileNotFoundError) as exc:
        cli.gh_error(f"tracker.season_summary compute {season_id} : {exc}")
        return 1
    for w in sb.warnings:
        cli.gh_warning(w)
    catalog_path = root / config.CARDS_CATALOG_FILE
    catalog_sha = sha256_hex(catalog_path.read_bytes()) if catalog_path.is_file() else None
    wc_bytes = (root / config.WIN_CONDITIONS_FILE).read_bytes()
    path = summary_path(root, season_id)
    result = build_summary(
        sb, storage.quality_daily_between(first_day(season_id), last_day(season_id) + _DAY),
        catalog=analyze.load_catalog(root), card_totals=storage.get_card_totals(season_id), last_run=last_run,
        computed_at=now, git_sha=git_sha, previous=read_summary(summary_path(root, previous_season_id(season_id))),
        existing=read_summary(path), catalog_sha256=catalog_sha, win_conditions_bytes=wc_bytes,
        schema=load_schema(root) if (root / SCHEMA_FILE).is_file() else None)
    written = write_summary(root, result, dry_run=dry_run) if result.validated else False
    report = compute_report(result, written=written, path=path, duration_s=time_module.monotonic() - started,
                            battles=len(sb.in_season()))
    _print_report(report)
    first = result.first_error()
    if first is not None:
        cli.gh_error(f"tracker.season_summary compute {season_id} : bilan non validé, contrôle {first[0]} : "
                     f"{first[1]} (rien n'est écrit)")
        return 1
    if not written:
        cli.gh_notice(f"tracker.season_summary : {path} inchangé (même content_sha256), rien n'est réécrit")
    return 0


def witness_row(doc: Mapping[str, Any], nbytes: int, git_commit: str, validated_at: datetime) -> dict[str, Any]:
    """Ligne témoin `season_summary` (M59 (7), §6.3) d'un bilan relu tel que commité."""
    inputs = doc["comparability"]["inputs"]
    return {"season_id": doc["season_id"], "schema": doc["schema"], "content_sha256": doc["content_sha256"],
            "bytes": nbytes, "source": SOURCE_ARCHIVE_REPLAY, "last_run_id": inputs["last_run_id"],
            "last_run_started_at": inputs["last_run_started_at"], "validated_at": validated_at,
            "git_commit": git_commit}


def witness_errors(doc: Mapping[str, Any], nbytes: int, season_id: str,
                   schema: Mapping[str, Any] | None = None) -> list[str]:
    """Relecture du fichier commité avant le témoin : saison, empreinte recalculée, contrôles passés,
    taille et schéma (M59 (1))."""
    errors = []
    if doc.get("season_id") != season_id:
        errors.append(f"season_id {doc.get('season_id')!r} ≠ {season_id!r}")
    if doc.get("content_sha256") != content_sha256(doc):
        errors.append("content_sha256 du fichier ≠ empreinte recalculée")
    checks = (doc.get("validation") or {}).get("checks") or {}
    errors += [f"contrôle {k} non passé dans le fichier" for k in CHECKS if checks.get(k) is not True]
    return errors + schema_errors(doc, nbytes, schema)


def run_witness(storage: Any, *, season_id: str, root: Path, git_commit: str, now: datetime) -> int:
    """`witness` (M59 (7)) : relit `data/seasons/{s}.json` tel que commité et écrit le témoin ; un témoin
    de même `content_sha256` déjà présent n'est pas réécrit."""
    path = summary_path(root, season_id)
    if not path.is_file():
        cli.gh_error(f"tracker.season_summary witness : {path} absent")
        return 1
    raw = path.read_bytes()
    doc = json.loads(raw)
    errors = witness_errors(doc, len(raw), season_id, load_schema(root) if (root / SCHEMA_FILE).is_file() else None)
    if errors:
        for e in errors:
            cli.gh_error(f"tracker.season_summary witness {season_id} : {e}")
        return 1
    current = storage.get_season_summary(season_id)
    if current is not None and current.get("content_sha256") == doc["content_sha256"]:
        cli.gh_notice(f"tracker.season_summary witness {season_id} : témoin déjà écrit (même content_sha256)")
        return 0
    try:
        storage.upsert_season_summary(witness_row(doc, len(raw), git_commit, now))
    except ValueError as exc:
        cli.gh_error(f"tracker.season_summary witness {season_id} : {exc}")
        return 1
    print(f"tracker.season_summary witness {season_id} : témoin écrit ({doc['content_sha256']}, {git_commit})")
    return 0


# ---------------------------------------------------------------------------
# M59 — calcul automatique : bilan dû (T67, ARCHITECTURE §12.6)
# ---------------------------------------------------------------------------


def freeze_lift_day(now: datetime) -> date:
    """`d_R + CARD_STATS_RECOMPUTE_DAYS` de la saison qui contient `now` : une ligne `card_daily_totals`
    de cette saison à ce jour ou après lève la garde de gel (ARCHITECTURE §5.3)."""
    return config.season_of(now)[0].date() + timedelta(days=config.CARD_STATS_RECOMPUTE_DAYS)


def season_summary_due(now: datetime, prev_has_totals: bool, current_last_day: date | None,
                       prev_has_summary: bool) -> str | None:
    """Partie pure : `season_id` de `s − 1` si son bilan est dû à l'instant `now`, sinon `None`.

    `s` = saison qui contient `now`, `d_R` = jour de son reset. Dû si **aucun témoin**
    (`prev_has_summary` faux), des lignes `card_daily_totals` de `s − 1` existent (`prev_has_totals`), la
    garde de gel est levée (`current_last_day`, dernier jour des lignes de `s`, ≥ `d_R +
    CARD_STATS_RECOMPUTE_DAYS`, même lecture que la garde de gel) **et** `s − 1` est soumise à la garde de
    bilan (`≥ SEASON_SUMMARY_GUARD_FROM`) ou n'est pas encore purgée (`now < debut(s) +
    SEASON_PURGE_GRACE_DAYS`, D143 (2)). Tant que c'est dû, chaque exécution réessaie."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    start, _ = config.season_of(now)
    previous = previous_season_id(analyze.season_id_of(now))
    if prev_has_summary or not prev_has_totals:
        return None
    if current_last_day is None or current_last_day < freeze_lift_day(now):
        return None
    purged = now >= start + timedelta(days=config.SEASON_PURGE_GRACE_DAYS)
    if previous < config.SEASON_SUMMARY_GUARD_FROM and purged:
        return None
    return previous


def due_inputs(storage: Any, now: datetime) -> tuple[bool, date | None, bool]:
    """Lectures de `season_summary_due` : `card_totals_last_day` de `s − 1`, puis de `s`, puis le témoin
    de `s − 1` (clé primaire) ; on s'arrête dès qu'une lecture suffit à conclure."""
    current = analyze.season_id_of(now)
    previous = previous_season_id(current)
    if storage.card_totals_last_day(previous) is None:
        return False, None, False
    current_last_day = storage.card_totals_last_day(current)
    if current_last_day is None:
        return True, None, False
    return True, current_last_day, storage.get_season_summary(previous) is not None


def run_due(storage: Any, *, now: datetime) -> int:
    """`due` : imprime `season=AAAA-MM` sur la sortie standard si le bilan de `s − 1` est dû, sinon rien ;
    l'explication va sur la sortie d'erreur (la sortie standard est lue par le workflow)."""
    prev_has_totals, current_last_day, prev_has_summary = due_inputs(storage, now)
    previous = previous_season_id(analyze.season_id_of(now))
    due = season_summary_due(now, prev_has_totals, current_last_day, prev_has_summary)
    if due is not None:
        print(f"season={due}")
        print(f"tracker.season_summary due : bilan {due} dû à {iso_time(now)}", file=sys.stderr)
        return 0
    if prev_has_summary:
        reason = "témoin déjà écrit"
    elif not prev_has_totals:
        reason = "aucune ligne card_daily_totals"
    elif current_last_day is None or current_last_day < freeze_lift_day(now):
        reason = f"garde de gel non levée (dernier jour de la saison en cours : {current_last_day})"
    else:
        reason = "saison hors garde déjà purgée"
    print(f"tracker.season_summary due : bilan {previous} non dû ({reason})", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = cli.base_parser("tracker.season_summary", "Bilan de saison (M49–M60) : calcul, validation, témoin.")
    sub = parser.add_subparsers(dest="command")
    for name, help_text in (("compute", "rejeu, bilan, contrôles M59 (1)–(5), fichier"),
                            ("witness", "témoin season_summary du fichier commité (M59 (7))"),
                            ("due", "imprime season=AAAA-MM si le bilan de s − 1 est dû, sinon rien (§12.6)")):
        p = sub.add_parser(name, help=help_text)
        if name != "due":
            p.add_argument("--season", required=True, help="saison AAAA-MM")
            p.add_argument("--root", default=".", help="racine du dépôt (data/seasons, data/cards, docs)")
        p.add_argument("--storage", choices=["files", "postgres"], default="postgres")
        p.add_argument("--data-dir", help="répertoire du stockage fichiers")
        p.add_argument("--now", help="instant ISO 8601 (défaut : maintenant)")
    compute = sub.choices["compute"]
    compute.add_argument("--archives", required=True, help="dossier des archives run-*.jsonl.gz téléchargées")
    compute.add_argument("--manifest", help="assets.json : [{release, asset, bytes}]")
    compute.add_argument("--last-run-id", type=int, help="passage last_run (défaut : règle M50)")
    compute.add_argument("--git-sha", default=os.environ.get("GITHUB_SHA"), help="dernier commit hors data/ (M58)")
    compute.add_argument("--dry-run", action="store_true", help="calcul et contrôles, aucun fichier")
    sub.choices["witness"].add_argument("--git-commit", required=True, help="commit de main qui contient le fichier")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.command not in ("compute", "witness", "due"):
        parser.error("commande attendue : compute, witness ou due")
    if args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    try:
        current = now or (_parse_time(args.now) if args.now else datetime.now(timezone.utc))
        if args.command != "due":
            analyze.season_bounds(args.season)
    except ValueError as exc:
        parser.error(str(exc))
    from tracker.storage import open_storage

    storage = open_storage(args.storage, args.data_dir)
    try:
        if args.command == "due":
            return run_due(storage, now=current)
        if args.command == "compute":
            return run_compute(storage, season_id=args.season, archives_dir=Path(args.archives), root=Path(args.root),
                               now=current, manifest=Path(args.manifest) if args.manifest else None,
                               last_run_id=args.last_run_id, git_sha=args.git_sha, dry_run=args.dry_run)
        return run_witness(storage, season_id=args.season, root=Path(args.root), git_commit=args.git_commit,
                           now=current)
    except Exception as exc:  # noqa: BLE001 — échec : aucun bilan, code non nul
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.season_summary {args.command} : échec ({type(exc).__name__}: {exc})")
        return 1
    finally:
        storage.close()


if __name__ == "__main__":
    raise SystemExit(main())
