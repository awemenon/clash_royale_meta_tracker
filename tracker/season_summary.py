"""Bilan de saison : calcul pur (spec v2.18 §10 bis, M49–M60 ; ARCHITECTURE §12.3, §12.4) [T61 ; T62, T63].

Partie **pure** (aucun réseau, aucun stockage, `battles` jamais lue) : les combats viennent du rejeu de
l'archive (`tracker.season_replay.SeasonBattles.battles()`, M50), la validité des jours d'une entrée
passée en paramètre (lignes `quality_daily`, lues par l'appelant, ex. `quality_daily_between`, T64).

T61 :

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

À venir : T63 (M58 `comparability`, `vs_previous`, M59 `validation`, écriture, schéma).

Exclusion des jours invalides (M50) : elle vaut pour **toutes** les grandeurs (comptes entiers compris),
sauf les fenêtres de 7 jours de M52 qui suivent M35. Aucun tag n'est écrit : les ensembles de tags ne
servent qu'aux comptes entiers, en mémoire. Résultat indépendant de l'ordre des combats (M50).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from pathlib import Path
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
