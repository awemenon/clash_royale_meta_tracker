"""Analyse des passages de sonde J0 (T11) : `python -m tracker.probe analyze`.

Entrée : un dossier qui contient des passages (`runs/<AAAAMMJJTHHMMSSZ>/` de la branche
`j0-results`, ou des sorties locales de `probe run`). Un passage = un dossier avec
`summary.json`, et si possible `job.json`, `observations.jsonl.gz` et l'archive brute
(`raw.jsonl.gz` dans le dossier, `raw-<clé>.jsonl.gz` dans le dossier ou dans `--raw-dir`,
c'est-à-dire les assets téléchargés de la release `j0-probe`).

Sortie : un JSON structuré par mesure J0-1 … J0-12 (§8 de la spec) avec valeur, seuil et
verdict, les métriques détaillées (M11, M12, M16, M19, M20 par cadence simulée, M22, M23, M24,
M25), et une ligne par passage où les colonnes laissées à `null` par la sonde
(`notes.deferred_to_analyze`, D29 (2)) sont calculées. Plus un résumé lisible sur stdout.

Règles d'analyse (choix de T11, voir aussi l'en-tête de chaque fonction) :
- **Passages exploités** : statut `ok` ou `degraded` avec des observations. Un passage `failed`
  n'écrit rien au MVP : il ne met pas à jour l'état (dernier combat vu, combats connus). Il
  honore quand même un créneau (M22, D26 (4)).
- **Cadences simulées (D10)** : chaque passage est rattaché à son créneau horaire de
  `PROBE_CRON`. Pour une cadence de c heures, la série de décalage o garde les créneaux dont
  l'heure UTC vérifie `heure % c == o` (c = 6, o = 0 : 0 h, 6 h, 12 h, 18 h). Les c séries
  sont simulées séparément puis cumulées. Le premier passage d'une série ne sert qu'à
  initialiser l'état (aucun `L` connu, tous ses combats seraient « nouveaux ») : il est exclu
  des taux.
- **M11 (D39)** : les combats uniques sont recalculés par la déduplication tolérante
  ±`DEDUP_TIME_TOLERANCE_S` (`apply_m11`), passage par passage comme la collecte ; volumes (J0-5,
  J0-10), M19, M20, M12 et conflits M10 portent sur ces lignes.
- **|Δt| (J0-6)** : appariement des deux côtés d'un combat **sans `battle_id`**, par clé de
  combat `(type, tag_a, tag_b)` dans une fenêtre de `J0_DT_PAIR_WINDOW_S` (120 s), un à un au plus
  proche ; revanches (decks différents au-delà de la tolérance) écartées.
- **Verdicts** : `go`, `go_sous_condition`, `no_go` selon le tableau de §8 v2.2 (seuils en
  config, D32 (4)) ; `a_arbitrer` seulement quand §8 renvoie la décision à l'humain (J0-4 à 2 h
  hors budget de minutes) ou ne couvre pas le cas mesuré ; `non_mesurable` quand les fichiers
  manquent. Toutes les comparaisons se font sur les valeurs exactes (D23).

Aucun horodatage d'exécution ni chemin absolu dans le JSON : deux exécutions sur les mêmes
passages donnent le même fichier, octet pour octet (P2).
"""

from __future__ import annotations

import json
import math
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from tracker import config, quality
from tracker.archive import ArchiveWriter, read_archive
from tracker.ids import battle_id as compute_battle_id
from tracker.models import CallOutcome, Rejection, RunStatus
from tracker.normalize import classify_entry, normalize_battle, normalize_tag, parse_battle_time

SUMMARY_FILE = "summary.json"
OBSERVATIONS_FILE = "observations.jsonl.gz"
RAW_FILE = "raw.jsonl.gz"
JOB_FILE = "job.json"
RAW_ASSET = "raw-{key}.jsonl.gz"  # nom de l'asset de la release j0-probe (probe.yml)

_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_SECONDS_PER_HOUR = 3600
_SECONDS_PER_MINUTE = 60
_SECONDS_PER_DAY = 86400
_DAYS_PER_WEEK = 7
_HOURS_PER_DAY = 24
_BYTES_PER_MB = 1_000_000  # Mo décimal, comme §5.2 et §5.3
_PERCENT = 100

# ---------------------------------------------------------------------------
# Seuils de §8 (J0-1 … J0-12) et tailles unitaires de §5.2 : tous en config (D32 (4)).
# Alias locaux pour la lisibilité ; la valeur vit dans `config`.
# ---------------------------------------------------------------------------
SIMULATED_CADENCES_H = config.J0_SIMULATED_CADENCES_H
J0_GO_CADENCE_H = config.J0_GO_CADENCE_H
J0_CONDITIONAL_CADENCE_H = config.J0_CONDITIONAL_CADENCE_H
J0_DURATION_PERCENTILES = config.J0_DURATION_PERCENTILES
BATTLE_ROW_BYTES = config.J0_BATTLE_ROW_BYTES
RANKING_ROW_BYTES = config.J0_RANKING_ROW_BYTES
OTHER_TABLES_BYTES_PER_DAY = config.J0_OTHER_TABLES_BYTES_PER_DAY

VERDICT_GO = "go"
VERDICT_CONDITIONAL = "go_sous_condition"
VERDICT_NO_GO = "no_go"
VERDICT_ARBITRATE = "a_arbitrer"
VERDICT_NOT_MEASURABLE = "non_mesurable"

_EXPLOITED = (str(RunStatus.OK), str(RunStatus.DEGRADED))
TRIGGER_SCHEDULE = "schedule"  # summary.json `trigger` (probe.py --trigger)
TRIGGER_MANUAL = "manual"
_OK = str(CallOutcome.OK)
_MALFORMED = str(Rejection.MALFORMED)
_EXAMPLES_MAX = 5  # exemples cités par anomalie (lisibilité du rapport)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(timezone.utc).strftime(_TIME_FORMAT)


@lru_cache(maxsize=1 << 20)
def _parse_time(text: str | None) -> datetime | None:
    """`AAAA-MM-JJTHH:MM:SSZ` → datetime UTC (cache : un même objet partagé entre passages)."""
    if not text:
        return None
    try:
        return datetime.strptime(text, _TIME_FORMAT).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def percentile(values: Iterable[float], p: float) -> float | None:
    """Percentile au rang le plus proche (même règle que `quality.distribution`) ; None si vide."""
    data = sorted(values)
    if not data:
        return None
    rank = max(1, math.ceil(p * len(data) / _PERCENT))
    return data[rank - 1]


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator > 0 else None


def _stats(values: Sequence[float]) -> dict[str, Any]:
    """n, p50, p95, max (rang le plus proche)."""
    return {
        "n": len(values),
        "p50": percentile(values, J0_DURATION_PERCENTILES[0]),
        "p95": percentile(values, J0_DURATION_PERCENTILES[1]),
        "max": max(values) if values else None,
    }


def _sorted_counter(counter: Counter[Any]) -> dict[str, int]:
    return {str(k): counter[k] for k in sorted(counter, key=str)}


def _measure(question: str, value: Any, threshold: Any, verdict: str, note: str | None = None,
             sample: Any = None) -> dict[str, Any]:
    return {"question": question, "value": value, "threshold": threshold, "verdict": verdict,
            "sample": sample, "note": note}


# ---------------------------------------------------------------------------
# Chargement des passages
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class PlayerRead:
    """Un joueur classé d'un passage (ligne `player` de `observations.jsonl.gz`)."""

    tag: str
    outcome: str
    n: int | None
    times: tuple[datetime, ...]  # battle_time lisibles de toutes les entrées (tout mode)
    retained: tuple[int, ...]  # battle_id des entrées retenues (M7)


@dataclass
class Run:
    key: str
    directory: Path
    summary: dict[str, Any]
    job: dict[str, Any] | None
    started_at: datetime
    status: str
    trigger: str
    slot: datetime  # dernier créneau de PROBE_CRON ≤ started_at (M22)
    raw_path: Path | None
    players: list[PlayerRead] = field(default_factory=list)
    ranking_tags: tuple[str, ...] = ()
    ids: frozenset[int] = frozenset()  # battle_id retenus distincts du passage (stricts, M9)
    canonical_ids: frozenset[int] = frozenset()  # lignes rattachées par M11 (±DEDUP_TIME_TOLERANCE_S)
    first_versions: dict[int, tuple[Any, ...]] = field(default_factory=dict)  # 1re version vue dans le passage
    has_observations: bool = False
    scheduled_inferred: bool = False  # D41 : passage `manual` interprété comme planifié

    @property
    def scheduled(self) -> bool:
        """M22 : passage planifié, réel (`schedule`) ou interprété (D41)."""
        return self.trigger == TRIGGER_SCHEDULE or self.scheduled_inferred

    @property
    def exploited(self) -> bool:
        return self.status in _EXPLOITED and self.has_observations

    @property
    def hour_index(self) -> int:
        return int(self.slot.timestamp()) // _SECONDS_PER_HOUR

    @property
    def job_seconds(self) -> float | None:
        """D20 : `job_finished_at − job_started_at` (job.json) ; None si l'un manque."""
        if not self.job:
            return None
        begin = _parse_time(self.job.get("job_started_at"))
        end = _parse_time(self.job.get("job_finished_at"))
        if begin is None or end is None:
            return None
        return (end - begin).total_seconds()


def mark_dispatch_as_schedule(runs: Sequence[Run], since: datetime) -> list[str]:
    """D41 : les passages `manual` démarrés à partir de `since` sont interprétés comme planifiés.

    Le créneau d'un tel passage reste le dernier créneau de PROBE_CRON ≤ son départ (`Run.slot`) ;
    son `cron_delay_s` se calcule comme pour un vrai `schedule`. Rend les clés marquées.
    """
    marked = []
    for run in runs:
        if run.trigger == TRIGGER_MANUAL and run.started_at >= since:
            run.scheduled_inferred = True
            marked.append(run.key)
    return marked


def _find_raw(directory: Path, key: str, raw_dir: Path | None) -> Path | None:
    candidates = [directory / RAW_FILE, directory / RAW_ASSET.format(key=key)]
    if raw_dir is not None:
        candidates.append(raw_dir / RAW_ASSET.format(key=key))
    return next((c for c in candidates if c.is_file()), None)


def discover_runs(root: Path, raw_dir: Path | None = None) -> tuple[list[Run], list[str]]:
    """Tous les dossiers sous `root` qui contiennent `summary.json`, triés par `started_at`.

    Rend aussi la liste des dossiers ignorés (résumé illisible ou sans `started_at`).
    """
    root = Path(root)
    runs: list[Run] = []
    skipped: list[str] = []
    for summary_path in sorted(root.rglob(SUMMARY_FILE)):
        directory = summary_path.parent
        key = directory.name
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            skipped.append(key)
            continue
        started_at = _parse_time(summary.get("started_at"))
        if started_at is None:
            skipped.append(key)
            continue
        job = None
        job_path = directory / JOB_FILE
        if job_path.is_file():
            try:
                job = json.loads(job_path.read_text(encoding="utf-8"))
            except ValueError:
                job = None
        runs.append(Run(
            key=key, directory=directory, summary=summary, job=job, started_at=started_at,
            status=str(summary.get("status")), trigger=str(summary.get("trigger")),
            slot=quality.last_cron_slot(config.PROBE_CRON, started_at),
            raw_path=_find_raw(directory, key, raw_dir),
        ))
    runs.sort(key=lambda r: (r.started_at, r.key))
    return runs, sorted(skipped)


def _iter_players(run: Run) -> Iterable[dict[str, Any]]:
    path = run.directory / OBSERVATIONS_FILE
    if not path.is_file():
        return
    for record in read_archive(path):
        if record.get("kind") == "player":
            yield record


# ---------------------------------------------------------------------------
# Collecte sur les observations (une lecture par passage exploité)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class BattleInfo:
    """Première version connue d'un combat (orientation canonique a < b, M8)."""

    time: datetime
    type: str
    tag_a: str
    tag_b: str
    crowns: tuple[Any, Any]
    decks: tuple[Any, Any]
    first_run: int
    seen_a: bool = False
    seen_b: bool = False


@dataclass
class Collected:
    """Tout ce que les passages exploités apprennent, dans l'ordre chronologique."""

    battles: dict[int, BattleInfo] = field(default_factory=dict)
    versions: dict[int, set[tuple[Any, ...]]] = field(default_factory=lambda: defaultdict(set))
    # J0-6 : clé de combat (a, b, type) → [temps vus par a → (couronnes, decks), idem par b]
    sides: dict[tuple[Any, ...], tuple[dict[datetime, tuple[Any, Any]], dict[datetime, tuple[Any, Any]]]] = field(
        default_factory=dict)
    # M11 (D39), recalculé par `apply_m11` : battle_id strict → ligne rattachée ; lignes uniques
    canonical_of: dict[int, int] = field(default_factory=dict)
    unique: dict[int, BattleInfo] = field(default_factory=dict)
    unique_versions: dict[int, set[tuple[Any, ...]]] = field(default_factory=lambda: defaultdict(set))
    m11_time_shift_merges: int = 0  # observations rattachées à une ligne d'heure différente
    m11_dt_hist: Counter[str] = field(default_factory=Counter)
    player_day_ids: dict[tuple[str, date], set[int]] = field(default_factory=lambda: defaultdict(set))
    day_players_read: dict[date, set[str]] = field(default_factory=lambda: defaultdict(set))
    n_values: Counter[int] = field(default_factory=Counter)
    type_counts: Counter[str] = field(default_factory=Counter)
    per_run_conflicts: dict[str, int] = field(default_factory=dict)  # inter-passages (M10)


def _orient(observer: str, entry: dict[str, Any]) -> tuple[str, str, tuple[Any, Any], tuple[Any, Any], bool]:
    """(tag_a, tag_b, couronnes a/b, decks a/b, observateur = a ?) depuis une observation."""
    opponent = entry.get("opponent")
    crowns = tuple(entry.get("crowns") or (None, None))
    decks = tuple(entry.get("deck_hash") or (None, None))
    if observer < opponent:
        return observer, opponent, (crowns[0], crowns[1]), (decks[0], decks[1]), True
    return opponent, observer, (crowns[1], crowns[0]), (decks[1], decks[0]), False


def load_observations(runs: list[Run]) -> Collected:
    """Lit les observations de chaque passage exploité et alimente `Collected`."""
    col = Collected()
    run_index = 0
    for run in runs:
        if run.status not in _EXPLOITED:
            continue
        path = run.directory / OBSERVATIONS_FILE
        if not path.is_file():
            continue
        run.has_observations = True
        tags: list[str] = []
        players: list[PlayerRead] = []
        run_first: dict[int, tuple[Any, ...]] = {}
        run_day = run.started_at.date()
        for line in _iter_players(run):
            tag = line.get("tag")
            tags.append(tag)
            outcome = str(line.get("outcome"))
            entries = line.get("entries") or []
            times: list[datetime] = []
            retained: list[int] = []
            if outcome == _OK:
                col.n_values[int(line.get("n") or 0)] += 1
                col.day_players_read[run_day].add(tag)
            for entry in entries:
                col.type_counts[str(entry.get("type"))] += 1
                when = _parse_time(entry.get("battle_time"))
                if when is not None:
                    times.append(when)
                bid = entry.get("battle_id")
                if not entry.get("retained") or bid is None or when is None:
                    continue
                retained.append(bid)
                tag_a, tag_b, crowns, decks, mine_is_a = _orient(tag, entry)
                version = (crowns, decks)
                run_first.setdefault(bid, version)
                info = col.battles.get(bid)
                if info is None:
                    info = BattleInfo(when, str(entry.get("type")), tag_a, tag_b, crowns, decks, run_index)
                    col.battles[bid] = info
                info.seen_a |= mine_is_a
                info.seen_b |= not mine_is_a
                col.versions[bid].add(version)
                key = (tag_a, tag_b, str(entry.get("type")))
                pair = col.sides.setdefault(key, ({}, {}))
                pair[0 if mine_is_a else 1].setdefault(when, version)
                col.player_day_ids[(tag, when.date())].add(bid)
            players.append(PlayerRead(tag, outcome, line.get("n"), tuple(times), tuple(retained)))
        run.players = players
        run.ranking_tags = tuple(tags)
        run.ids = frozenset(run_first)
        run.first_versions = run_first
        run_index += 1
    apply_m11(runs, col)
    return col


def _m11_key(info: BattleInfo) -> tuple[str, str, str]:
    """M11 : clé de combat `(type, tag_a, tag_b)` ; les decks n'en font pas partie."""
    return (info.type, info.tag_a, info.tag_b)


def apply_m11(runs: Sequence[Run], col: Collected) -> None:
    """M11 (D39) rejoué sur les passages exploités, dans l'ordre chronologique (comme la collecte).

    Étape 1 : dans un passage, les heures distinctes d'une même clé sont groupées (la plus ancienne
    ouvre le groupe, toute heure à ≤ `DEDUP_TIME_TOLERANCE_S` de cette ancre y entre). Étape 2 : le
    groupe est rattaché à la ligne existante (créée par un passage **antérieur**) de même clé la plus
    proche d'une de ses heures à ±`DEDUP_TIME_TOLERANCE_S` (plus petit |Δt|, puis plus petite heure),
    sinon une ligne est créée à l'heure de l'ancre (`battle_id` strict de l'ancre). Remplit
    `col.canonical_of`, `col.unique` (première version, seen_by_* cumulés), `col.unique_versions`,
    `col.per_run_conflicts` (M10 inter-passages) et `Run.canonical_ids`.
    """
    tolerance = config.DEDUP_TIME_TOLERANCE_S
    rows_by_key: dict[tuple[str, str, str], list[tuple[datetime, int]]] = defaultdict(list)
    run_index = 0
    for run in runs:
        if not run.exploited:
            continue
        by_key: dict[tuple[str, str, str], list[tuple[datetime, int]]] = defaultdict(list)
        for bid in run.ids:
            info = col.battles[bid]
            by_key[_m11_key(info)].append((info.time, bid))
        created: list[tuple[tuple[str, str, str], datetime, int]] = []
        targets: set[int] = set()
        conflicts = 0
        for key in sorted(by_key):
            items = sorted(by_key[key])
            groups: list[list[tuple[datetime, int]]] = []
            for item in items:
                if groups and (item[0] - groups[-1][0][0]).total_seconds() <= tolerance:
                    groups[-1].append(item)
                else:
                    groups.append([item])
            existing = rows_by_key.get(key, [])
            for group in groups:
                times = [t for t, _ in group]
                found = [(min(abs((rt - t).total_seconds()) for t in times), rt, rid)
                         for rt, rid in existing
                         if any(abs((rt - t).total_seconds()) <= tolerance for t in times)]
                if found:
                    _, target_time, target = min(found)
                else:
                    target_time, target = group[0]
                    anchor = col.battles[target]
                    col.unique[target] = BattleInfo(anchor.time, anchor.type, anchor.tag_a, anchor.tag_b,
                                                    anchor.crowns, anchor.decks, run_index)
                    created.append((key, target_time, target))
                unique = col.unique[target]
                run_conflict = False
                for t, bid in group:
                    col.canonical_of.setdefault(bid, target)
                    info = col.battles[bid]
                    unique.seen_a |= info.seen_a
                    unique.seen_b |= info.seen_b
                    col.unique_versions[target] |= col.versions[bid]
                    if unique.first_run < run_index and run.first_versions[bid] != (unique.crowns, unique.decks):
                        run_conflict = True
                    shift = int(abs((t - target_time).total_seconds()))
                    if shift:
                        col.m11_time_shift_merges += 1
                        col.m11_dt_hist[str(shift)] += 1
                conflicts += int(run_conflict and target not in targets)
                targets.add(target)
        for key, t, rid in created:
            rows_by_key[key].append((t, rid))
        col.per_run_conflicts[run.key] = conflicts
        run.canonical_ids = frozenset(targets)
        run_index += 1


# ---------------------------------------------------------------------------
# M19 / M20 : simulation d'une série de passages (cadence réelle ou simulée)
# ---------------------------------------------------------------------------


@dataclass
class SimRun:
    key: str
    warmup: bool
    regular: bool = True  # intervalle avec le passage précédent de la série = cadence simulée (J0-4)
    players_ok: int = 0
    players_new: int = 0
    players_gap_probable: int = 0
    missed_battles_est: float = 0.0
    # Diagnostics L41, hors verdict : part de `missed_battles_est` venant de joueurs non lus au passage
    # précédent de la série (retours dans le classement) ; estimation M20 dont la fenêtre part de
    # max(L, départ du passage précédent) au lieu de L (proposition de formule, voir J0-4).
    missed_battles_est_reentry: float = 0.0
    missed_battles_est_since_prev_run: float = 0.0
    retained_unique: int = 0
    battles_new: int = 0
    battles_dup_prev_runs: int = 0
    new_ids: frozenset[int] = frozenset()


def is_regular_interval(previous: Run, run: Run, cadence_h: int) -> bool:
    """J0-4 : `run` a démarré `cadence_h` h après `previous`, à `J0_CADENCE_INTERVAL_TOLERANCE_MIN` près."""
    gap_s = (run.started_at - previous.started_at).total_seconds()
    return abs(gap_s - cadence_h * _SECONDS_PER_HOUR) <= config.J0_CADENCE_INTERVAL_TOLERANCE_MIN * _SECONDS_PER_MINUTE


def simulate_series(series: Sequence[Run], cadence_h: int | None = None) -> list[SimRun]:
    """M19 (`battles_new`, `battles_dup_prev_runs`) et M20 sur une série chronologique.

    L'état est celui qu'aurait le MVP en ne collectant que ces passages : `L` = dernier
    combat (tout mode) vu lors d'une lecture réussie précédente de la série, combats connus =
    ceux des passages précédents de la série, après M11 (`Run.canonical_ids`, recalculés sur la
    série horaire complète). Le premier passage est marqué `warmup`. Si `cadence_h` est donné,
    un passage dont l'écart avec le précédent de la série n'est pas `cadence_h` h (tolérance
    `J0_CADENCE_INTERVAL_TOLERANCE_MIN`) est marqué `regular = False` : il met l'état à jour mais
    ne mesure pas la cadence (L41).
    """
    last_seen: dict[str, datetime] = {}
    known: set[int] = set()
    out: list[SimRun] = []
    previous_run: Run | None = None
    previous_tags: set[str] = set()
    for index, run in enumerate(series):
        sim = SimRun(run.key, warmup=index == 0)
        if cadence_h is not None and previous_run is not None:
            sim.regular = is_regular_interval(previous_run, run, cadence_h)
        read_tags: set[str] = set()
        for player in run.players:
            if player.outcome != _OK:
                continue
            sim.players_ok += 1
            read_tags.add(player.tag)
            previous = last_seen.get(player.tag)
            if previous is None:
                sim.players_new += 1
            else:
                times = list(player.times)
                gap, missed = quality.missed_battles_for_player(previous, times, len(player.retained))
                sim.players_gap_probable += int(gap)
                sim.missed_battles_est += missed
                if player.tag not in previous_tags:
                    sim.missed_battles_est_reentry += missed
                if gap and previous_run is not None:
                    _, since_run = quality.missed_battles_for_player(
                        max(previous, previous_run.started_at), times, len(player.retained))
                    sim.missed_battles_est_since_prev_run += since_run
            if player.times:
                newest = max(player.times)
                last_seen[player.tag] = newest if previous is None else max(previous, newest)
        previous_run, previous_tags = run, read_tags
        new_ids = run.canonical_ids - known
        sim.retained_unique = len(run.canonical_ids)
        sim.battles_new = len(new_ids)
        sim.battles_dup_prev_runs = len(run.canonical_ids) - len(new_ids)
        sim.new_ids = frozenset(new_ids)
        known |= run.canonical_ids
        out.append(sim)
    return out


def _slot_series(runs: Sequence[Run]) -> list[Run]:
    """Passages exploités, un seul par créneau horaire (le premier démarré)."""
    by_slot: dict[int, Run] = {}
    for run in runs:
        if run.exploited:
            by_slot.setdefault(run.hour_index, run)
    return [by_slot[k] for k in sorted(by_slot)]


def cadence_series(runs: Sequence[Run], cadence_h: int) -> dict[int, list[Run]]:
    """Décalage o → passages dont l'heure de créneau vérifie `heure % cadence == o`."""
    slots = _slot_series(runs)
    return {o: [r for r in slots if r.hour_index % cadence_h == o] for o in range(cadence_h)}


def _observed_missed(series: Sequence[Run], sims: Sequence[SimRun], exploited: Sequence[Run],
                     col: Collected) -> tuple[int, int]:
    """Combats retenus vus par la sonde horaire et jamais par la série (contrôle de M20).

    Sur chaque intervalle évalué `(a, b]` de la série (passages `regular`, L41) : combats joués après
    `a`, vus par les passages horaires démarrés dans `(a, b]`. Rend (manqués observés, référence).
    """
    sampled: set[int] = set()
    for run in series:
        sampled |= run.canonical_ids
    reference: set[int] = set()
    for previous, run, sim in zip(series, series[1:], sims[1:], strict=False):
        if not sim.regular:
            continue
        a, b = previous.started_at, run.started_at
        for hourly in exploited:
            if a < hourly.started_at <= b:
                reference |= {bid for bid in hourly.canonical_ids if col.unique[bid].time > a}
    return len(reference - sampled), len(reference)


def simulate_cadences(runs: Sequence[Run], col: Collected) -> dict[str, Any]:
    """D10, D11 : taux de joueurs en trou et de combats manqués par cadence simulée."""
    exploited = [r for r in runs if r.exploited]
    result: dict[str, Any] = {}
    for cadence in SIMULATED_CADENCES_H:
        offsets: list[dict[str, Any]] = []
        totals = Counter()
        missed_est = 0.0
        missed_reentry = 0.0
        missed_since_run = 0.0
        runs_over = 0
        evaluated = 0
        irregular = 0
        max_gap_h = 0.0
        for offset, series in cadence_series(runs, cadence).items():
            sims = simulate_series(series, cadence)
            evals = [s for s in sims if not s.warmup and s.regular]
            irregular += sum(1 for s in sims if not s.warmup and not s.regular)
            players = sum(s.players_ok for s in evals)
            gaps = sum(s.players_gap_probable for s in evals)
            new = sum(s.battles_new for s in evals)
            missed = sum((s.missed_battles_est for s in evals), 0.0)
            missed_reentry += sum((s.missed_battles_est_reentry for s in evals), 0.0)
            missed_since_run += sum((s.missed_battles_est_since_prev_run for s in evals), 0.0)
            obs_missed, obs_ref = _observed_missed(series, sims, exploited, col)
            for s in evals:
                if (quality.gap_player_rate(s.players_gap_probable, s.players_ok) > config.GAP_PLAYER_RATE_MAX
                        or quality.missed_battle_rate(s.missed_battles_est, s.battles_new)
                        > config.MISSED_BATTLE_RATE_MAX):
                    runs_over += 1
            for a, b in zip(series, series[1:], strict=False):
                max_gap_h = max(max_gap_h, (b.started_at - a.started_at).total_seconds() / _SECONDS_PER_HOUR)
            evaluated += len(evals)
            totals.update(players_ok=players, players_gap_probable=gaps, battles_new=new,
                          missed_observed=obs_missed, reference_battles=obs_ref)
            missed_est += missed
            offsets.append({
                "offset_h": offset,
                "runs": len(series),
                "runs_evaluated": len(evals),
                "players_ok": players,
                "players_gap_probable": gaps,
                "gap_player_rate": _ratio(gaps, players),
                "battles_new": new,
                "missed_battles_est": missed,
                "missed_battle_rate": quality.missed_battle_rate(missed, new) if evals else None,
                "missed_observed": obs_missed,
                "missed_observed_rate": _ratio(obs_missed, obs_ref),
            })
        measurable = evaluated > 0
        gap_rate = quality.gap_player_rate(totals["players_gap_probable"], totals["players_ok"])
        missed_rate = quality.missed_battle_rate(missed_est, totals["battles_new"])
        passes = (measurable and gap_rate <= config.GAP_PLAYER_RATE_MAX
                  and missed_rate <= config.MISSED_BATTLE_RATE_MAX)
        result[str(cadence)] = {
            "cadence_h": cadence,
            "runs_evaluated": evaluated,
            "runs_irregular": irregular,
            "players_ok": totals["players_ok"],
            "players_gap_probable": totals["players_gap_probable"],
            "gap_player_rate": gap_rate if measurable else None,
            "battles_new": totals["battles_new"],
            "missed_battles_est": missed_est,
            "missed_battle_rate": missed_rate if measurable else None,
            "missed_observed": totals["missed_observed"],
            "missed_observed_rate": _ratio(totals["missed_observed"], totals["reference_battles"]),
            # Diagnostics L41, hors verdict (voir SimRun)
            "missed_battles_est_reentry": missed_reentry,
            "missed_battles_est_since_prev_run": missed_since_run,
            "missed_battle_rate_since_prev_run":
                quality.missed_battle_rate(missed_since_run, totals["battles_new"]) if measurable else None,
            "runs_over_threshold": runs_over,
            "runs_per_day": _HOURS_PER_DAY / cadence,
            "meets_runs_per_day_min": _HOURS_PER_DAY / cadence >= config.COLLECT_RUNS_PER_DAY_MIN,
            "max_gap_h_observed": max_gap_h if measurable else None,
            "threshold": {"GAP_PLAYER_RATE_MAX": config.GAP_PLAYER_RATE_MAX,
                          "MISSED_BATTLE_RATE_MAX": config.MISSED_BATTLE_RATE_MAX},
            "verdict": ("pass" if passes else "fail") if measurable else VERDICT_NOT_MEASURABLE,
            "offsets": offsets,
        }
    return result


# ---------------------------------------------------------------------------
# M11 (Δt), M10 (conflits), M12 (quasi-doublons), M19 (recouvrement)
# ---------------------------------------------------------------------------


def _match_one_to_one(side_a: dict[datetime, tuple[Any, Any]], side_b: dict[datetime, tuple[Any, Any]]
                      ) -> tuple[list[tuple[datetime, datetime]], int]:
    """J0-6 : appariement un à un au plus proche (écart croissant, puis temps) des deux côtés d'une
    même clé de combat, dans la fenêtre `J0_DT_PAIR_WINDOW_S`. **Revanches écartées** : une paire
    candidate dont les decks diffèrent à plus de `DEDUP_TIME_TOLERANCE_S` est un autre combat de la
    même paire de joueurs, pas les deux côtés d'un combat. Rend (paires, candidates écartées)."""
    window = config.J0_DT_PAIR_WINDOW_S
    candidates = []
    rematches = 0
    for ta, (_, deck_a) in side_a.items():
        for tb, (_, deck_b) in side_b.items():
            dt = abs((ta - tb).total_seconds())
            if dt > window:
                continue
            if deck_a != deck_b and dt > config.DEDUP_TIME_TOLERANCE_S:
                rematches += 1
                continue
            candidates.append((dt, ta, tb))
    used_a: set[datetime] = set()
    used_b: set[datetime] = set()
    pairs = []
    for _, ta, tb in sorted(candidates):
        if ta in used_a or tb in used_b:
            continue
        used_a.add(ta)
        used_b.add(tb)
        pairs.append((ta, tb))
    return sorted(pairs), rematches


def delta_t(col: Collected) -> dict[str, Any]:
    """M11, J0-6 : |Δt| de `battleTime` entre les deux côtés d'un même combat, sans `battle_id` :
    appariement par clé de combat `(type, tag_a, tag_b)` dans une fenêtre de `J0_DT_PAIR_WINDOW_S`
    (120 s), revanches écartées (voir `_match_one_to_one`)."""
    deltas: list[float] = []
    mirror_mismatch = 0
    decks_mismatch = 0
    unmatched = 0
    rematches = 0
    examples: list[dict[str, Any]] = []
    for key in sorted(col.sides, key=str):
        seen_a, seen_b = col.sides[key]
        if not seen_a or not seen_b:
            continue
        pairs, excluded = _match_one_to_one(seen_a, seen_b)
        rematches += excluded
        unmatched += len(seen_a) + len(seen_b) - 2 * len(pairs)
        for ta, tb in pairs:
            dt = abs((ta - tb).total_seconds())
            deltas.append(dt)
            if seen_a[ta][0] != seen_b[tb][0]:
                mirror_mismatch += 1
            if seen_a[ta][1] != seen_b[tb][1]:
                decks_mismatch += 1
            if dt and len(examples) < _EXAMPLES_MAX:
                examples.append({"tag_a": key[0], "tag_b": key[1], "type": key[2],
                                 "time_a": _iso(ta), "time_b": _iso(tb), "delta_s": dt})
    zero = sum(1 for d in deltas if d == 0)
    within = sum(1 for d in deltas if d <= config.DEDUP_TIME_TOLERANCE_S)
    buckets = Counter()
    for d in deltas:
        if d == 0:
            buckets["0"] += 1
        elif d <= config.DEDUP_TIME_TOLERANCE_S:
            buckets[f"<={config.DEDUP_TIME_TOLERANCE_S}"] += 1
        elif d <= config.J0_DT_P999_MAX_S:
            buckets[f"<={config.J0_DT_P999_MAX_S}"] += 1
        else:
            buckets[f"<={config.J0_DT_PAIR_WINDOW_S}"] += 1
    return {
        "pairs": len(deltas),
        "pair_window_s": config.J0_DT_PAIR_WINDOW_S,
        "zero": zero,
        "zero_share": _ratio(zero, len(deltas)),
        "within_tolerance": within,
        "within_tolerance_share": _ratio(within, len(deltas)),
        "p50_s": percentile(deltas, 50),
        "p99_s": percentile(deltas, 99),
        "p999_s": percentile(deltas, config.J0_DT_PERCENTILE),
        "max_s": max(deltas) if deltas else None,
        "buckets": _sorted_counter(buckets),
        "crowns_mirror_mismatch": mirror_mismatch,
        "decks_mismatch": decks_mismatch,
        "rematches_excluded": rematches,
        "observations_unmatched": unmatched,
        "examples": examples,
    }


def merge_conflicts(col: Collected) -> dict[str, Any]:
    """M10, J0-6 : combats (lignes après M11) vus avec plusieurs versions (couronnes ou decks) sur la
    campagne."""
    crowns = decks = 0
    examples = []
    for bid in sorted(col.unique_versions):
        versions = col.unique_versions[bid]
        if len(versions) < 2:
            continue
        if len({v[0] for v in versions}) > 1:
            crowns += 1
        if len({v[1] for v in versions}) > 1:
            decks += 1
        if len(examples) < _EXAMPLES_MAX:
            examples.append(bid)
    total = sum(1 for v in col.unique_versions.values() if len(v) > 1)
    return {"battle_ids_in_conflict": total, "crowns_differ": crowns, "decks_differ": decks,
            "examples": examples}


def quasi_duplicates(col: Collected, run_keys: Sequence[str]) -> dict[str, Any]:
    """M12 : paires de lignes distinctes (après M11), même paire, même `type`, mêmes decks,
    |Δt| ≤ `QUASI_DUP_WINDOW_S`.

    Chaque paire est rattachée au passage où le plus récemment découvert des deux ids est
    apparu, et au jour de combat de la ligne la plus récente (D26 (4)).
    """
    groups: dict[tuple[Any, ...], list[tuple[datetime, int]]] = defaultdict(list)
    for bid, info in col.unique.items():
        groups[(info.tag_a, info.tag_b, info.type, info.decks)].append((info.time, bid))
    by_run: Counter[str] = Counter()
    by_day: Counter[str] = Counter()
    examples = []
    total = 0
    for key in sorted(groups, key=str):
        items = sorted(groups[key])
        for i, (ti, bi) in enumerate(items):
            for tj, bj in items[i + 1:]:
                if (tj - ti).total_seconds() > config.QUASI_DUP_WINDOW_S:
                    break
                total += 1
                later_run = max(col.unique[bi].first_run, col.unique[bj].first_run)
                by_run[run_keys[later_run]] += 1
                by_day[tj.date().isoformat()] += 1
                if len(examples) < _EXAMPLES_MAX:
                    examples.append({"battle_ids": [bi, bj], "delta_s": (tj - ti).total_seconds()})
    return {"total": total, "by_run": dict(sorted(by_run.items())), "by_battle_day": dict(sorted(by_day.items())),
            "examples": examples, "threshold": {"QUASI_DUP_WINDOW_S": config.QUASI_DUP_WINDOW_S, "max": 0}}


# ---------------------------------------------------------------------------
# M22 : retard du cron et créneaux manqués
# ---------------------------------------------------------------------------


def cron_slots_between(first: datetime, last: datetime, cron: str = config.PROBE_CRON) -> list[datetime]:
    """Créneaux de `cron` dans `[first, last]` (bornes incluses)."""
    slots: list[datetime] = []
    day = first.date()
    while day <= last.date():
        slots.extend(s for s in quality.cron_slots(day, cron) if first <= s <= last)
        day += timedelta(days=1)
    return slots


def missed_slots_one_to_one(slots: Sequence[datetime], starts: Sequence[datetime],
                            cron: str = config.PROBE_CRON) -> list[datetime]:
    """M22 : créneaux sans passage démarré dans `[créneau, créneau + COLLECT_SLOT_TOLERANCE_MIN]`.

    Un passage n'honore **qu'un** créneau : d'abord le sien (dernier créneau ≤ son départ),
    sinon le plus ancien créneau antérieur encore libre dans la tolérance. Avec le cron horaire
    de la sonde et une tolérance de 2 h, la règle « tout passage dans la fenêtre » laisserait
    un même passage honorer trois créneaux, et aucun créneau manqué ne serait vu (écarts T11).
    """
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    free = set(slots)
    leftovers = []
    for start in sorted(starts):
        own = quality.last_cron_slot(cron, start)
        if own in free:
            free.discard(own)
        else:
            leftovers.append(start)
    for start in leftovers:
        candidates = sorted(s for s in free if s <= start <= s + tolerance)
        if candidates:
            free.discard(candidates[0])
    return sorted(free)


def first_slot_at_or_after(at: datetime, cron: str = config.PROBE_CRON) -> datetime:
    """Premier créneau de `cron` ≥ `at`."""
    return next(s for s in cron_slots_between(at, at + timedelta(days=1), cron) if s >= at)


def cron_report(runs: Sequence[Run], dispatch_since: datetime | None = None) -> dict[str, Any]:
    """M22, J0-9 : `cron_delay_s` (passages planifiés), retard au début du job, créneaux manqués.

    Avec `dispatch_since` (D41), les passages `manual` démarrés à partir de cette date comptent
    comme planifiés (voir `mark_dispatch_as_schedule`) et la grille des créneaux attendus couvre
    au moins `[premier créneau ≥ dispatch_since, dernier passage]`.
    """
    scheduled = [r for r in runs if r.scheduled]
    delays = [quality.cron_delay_s(r.started_at, config.PROBE_CRON) for r in scheduled]
    job_delays = []
    for r in scheduled:
        begin = _parse_time((r.job or {}).get("job_started_at"))
        if begin is not None:
            job_delays.append((begin - quality.last_cron_slot(config.PROBE_CRON, begin)).total_seconds())
    anchor = scheduled or list(runs)
    first = anchor[0].slot if anchor else None
    if dispatch_since is not None and runs:
        since_slot = first_slot_at_or_after(dispatch_since)
        if since_slot <= runs[-1].slot:
            first = min(s for s in (first, since_slot) if s is not None)
    slots = cron_slots_between(first, runs[-1].slot) if first is not None else []
    missed = missed_slots_one_to_one(slots, [r.started_at for r in runs])
    report = {
        "cron": config.PROBE_CRON,
        "cron_delay_s": _stats(delays),
        "job_start_delay_s": _stats(job_delays),
        "slots_expected": len(slots),
        "slots_missed": len(missed),
        "slots_missed_rate": _ratio(len(missed), len(slots)),
        "missed_slots": [_iso(s) for s in missed],
        "tolerance_min": config.COLLECT_SLOT_TOLERANCE_MIN,
    }
    if dispatch_since is not None:
        report["dispatch_as_schedule_since"] = _iso(dispatch_since)
        report["scheduled_inferred_runs"] = sum(1 for r in scheduled if r.scheduled_inferred)
    return report


# ---------------------------------------------------------------------------
# M24 : rotation du classement
# ---------------------------------------------------------------------------


def _rotation_list(series: Sequence[Run]) -> list[dict[str, Any]]:
    out = []
    for prev, cur in zip(series, series[1:], strict=False):
        entered, left = quality.ranking_rotation(set(cur.ranking_tags), set(prev.ranking_tags))
        out.append({"from": prev.key, "to": cur.key, "entered": entered, "left": left})
    return out


def rotation_report(runs: Sequence[Run]) -> dict[str, Any]:
    """M24, J0-12 : entrées / sorties entre passages consécutifs, et par tranche de
    `COLLECT_INTERVAL_H` (3 h [PROV], spec v2 §8 J0-12)."""
    exploited = [r for r in runs if r.exploited]
    hourly = _rotation_list(exploited)
    sliced = []
    for series in cadence_series(runs, J0_GO_CADENCE_H).values():
        sliced.extend(_rotation_list(series))
    sliced.sort(key=lambda x: (x["from"], x["to"]))

    def summary(items: list[dict[str, Any]]) -> dict[str, Any]:
        entered = [i["entered"] for i in items]
        left = [i["left"] for i in items]
        return {"intervals": len(items),
                "entered": {"mean": _ratio(sum(entered), len(entered)), "min": min(entered, default=None),
                            "max": max(entered, default=None)},
                "left": {"mean": _ratio(sum(left), len(left)), "min": min(left, default=None),
                         "max": max(left, default=None)}}

    return {"consecutive_runs": summary(hourly),
            "per_interval": {"interval_h": J0_GO_CADENCE_H, **summary(sliced), "items": sliced}}


# ---------------------------------------------------------------------------
# M23 / J0-5 : volume par jour et par joueur
# ---------------------------------------------------------------------------


def _probe_interval_s() -> float:
    return _SECONDS_PER_DAY / len(quality.cron_slots(date(2000, 1, 1), config.PROBE_CRON))


def complete_days(runs: Sequence[Run]) -> list[date]:
    """Jours UTC entièrement couverts : un passage exploité au plus un intervalle de sonde
    après 00:00 (son log couvre le début du jour) et un autre à 00:00 du lendemain ou après."""
    exploited = [r for r in runs if r.exploited]
    if not exploited:
        return []
    first, last = exploited[0].started_at, exploited[-1].started_at
    interval = timedelta(seconds=_probe_interval_s())
    days = []
    day = first.date()
    while day <= last.date():
        start, end = quality.day_bounds(day)
        if first <= start + interval and last >= end:
            days.append(day)
        day += timedelta(days=1)
    return days


def volume_report(runs: Sequence[Run], col: Collected) -> dict[str, Any]:
    """J0-5, M23 : combats uniques (après M11) par jour de combat ; combats retenus par joueur et par jour."""
    days = complete_days(runs)
    per_day = Counter(info.time.date() for info in col.unique.values())
    per_player: dict[str, dict[str, int]] = {}
    pooled: list[int] = []
    for day in days:
        counts = [len({col.canonical_of.get(b, b) for b in col.player_day_ids.get((tag, day), ())})
                  for tag in sorted(col.day_players_read.get(day, ()))]
        pooled.extend(counts)
        per_player[day.isoformat()] = quality.distribution(counts)
    unique_complete = [per_day[d] for d in days]
    exploited = [r for r in runs if r.exploited]
    window_rate = None
    if len(exploited) >= 2:
        first, last = exploited[0].started_at, exploited[-1].started_at
        span_days = (last - first).total_seconds() / _SECONDS_PER_DAY
        in_window = sum(1 for i in col.unique.values() if first <= i.time <= last)
        window_rate = _ratio(in_window, span_days)
    return {
        "complete_days": [d.isoformat() for d in days],
        "unique_battles_by_battle_day": {d.isoformat(): per_day[d] for d in sorted(per_day)},
        "unique_battles_per_complete_day_mean": _ratio(sum(unique_complete), len(unique_complete)),
        "unique_battles_per_day_window_estimate": window_rate,
        "per_player_per_day": {"pooled": quality.distribution(pooled), "by_day": per_player,
                               "player_days": len(pooled)},
        "unique_battles_total": len(col.unique),
        "unique_battles_strict_ids": len(col.battles),
    }


# ---------------------------------------------------------------------------
# Archive brute : causes de `rejected_malformed`, champs, --verify-ids, M16
# ---------------------------------------------------------------------------


def _player_cause(player: Any) -> str | None:
    """Première condition de M7 (c) non remplie pour un joueur (même ordre que `normalize`)."""
    if not isinstance(player, dict):
        return "player_not_object"
    tag = player.get("tag")
    if not isinstance(tag, str):
        return "tag_invalid"
    try:
        normalize_tag(tag)
    except ValueError:
        return "tag_invalid"
    cards = player.get("cards")
    if not isinstance(cards, list) or len(cards) != config.DECK_SIZE:
        return "cards_not_deck_size"
    if not all(isinstance(c, dict) and isinstance(c.get("id"), int) and not isinstance(c.get("id"), bool)
               for c in cards):
        return "card_id_not_int"
    if "crowns" not in player:
        return "crowns_absent"
    crowns = player["crowns"]
    if crowns is None:
        return "crowns_null"
    if not isinstance(crowns, int) or isinstance(crowns, bool):
        return "crowns_not_int"
    return None


def malformed_cause(entry: Any) -> tuple[str, str | None]:
    """D21 : (cause, côté) d'une entrée `rejected_malformed`, dans l'ordre de `classify_entry`."""
    if not isinstance(entry, dict):
        return "entry_not_object", None
    team, opponent = entry.get("team"), entry.get("opponent")
    if not (isinstance(team, list) and isinstance(opponent, list)):
        return "team_or_opponent_not_list", None
    for side, players in (("team", team), ("opponent", opponent)):
        cause = _player_cause(players[0] if players else None)
        if cause:
            return cause, side
    if normalize_tag(team[0]["tag"]) == normalize_tag(opponent[0]["tag"]):
        return "same_tag", None
    try:
        parse_battle_time(entry.get("battleTime"))
    except ValueError:
        return "battle_time_unreadable", None
    return "unknown", None


@dataclass
class RawScan:
    runs_with_raw: int = 0
    runs_without_raw: list[str] = field(default_factory=list)
    malformed: Counter[str] = field(default_factory=Counter)
    malformed_distinct: dict[str, set[tuple[Any, ...]]] = field(default_factory=lambda: defaultdict(set))
    crowns_absent_by_side: Counter[str] = field(default_factory=Counter)
    crowns_absent_other_positive: int = 0
    crowns_zero_present: int = 0
    crowns_zero_distinct: set[tuple[Any, ...]] = field(default_factory=set)
    entry_keys: Counter[str] = field(default_factory=Counter)
    player_keys: Counter[str] = field(default_factory=Counter)
    card_keys: Counter[str] = field(default_factory=Counter)
    ranking_item_keys: Counter[str] = field(default_factory=Counter)
    retained_players: int = 0
    with_support_cards: int = 0
    cards: int = 0
    cards_with_level: int = 0
    cards_with_evolution: int = 0
    # --verify-ids
    verify_checked: int = 0
    verify_mismatch: int = 0
    verify_paths_differ: int = 0
    verify_misaligned: int = 0
    verify_classification_differ: int = 0
    verify_examples: list[dict[str, Any]] = field(default_factory=list)
    # M16
    m16_bytes: dict[str, int] = field(default_factory=dict)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _inventory(scan: RawScan, entry: dict[str, Any]) -> None:
    scan.entry_keys.update(entry.keys())
    for side in (entry["team"][0], entry["opponent"][0]):
        scan.retained_players += 1
        scan.player_keys.update(side.keys())
        support = side.get("supportCards")
        if isinstance(support, list) and support:
            scan.with_support_cards += 1
        for card in side["cards"]:
            scan.cards += 1
            scan.card_keys.update(card.keys())
            if _is_int(card.get("level")) and _is_int(card.get("maxLevel")):
                scan.cards_with_level += 1
            if "evolutionLevel" in card:
                scan.cards_with_evolution += 1


def _verify_entry(scan: RawScan, run: Run, tag: str, entry: Any, obs: dict[str, Any] | None) -> None:
    """§9.1 : battle_id recalculé deux fois (normalize puis ids direct) = observation publiée.

    `normalize_battle` reçoit des rangs vides : ils n'entrent pas dans `battle_id` (M9), et
    la fonction renormalise tout le dictionnaire de rangs à chaque appel (coût quadratique).
    """
    rejection = classify_entry(entry)
    obs_rejection = None if obs is None else obs.get("rejection")
    if obs is None or (None if rejection is None else str(rejection)) != obs_rejection:
        scan.verify_classification_differ += 1
        return
    if rejection is not None:
        return
    first = normalize_battle(entry, tag, {}, run_id=None).battle_id
    second = compute_battle_id(parse_battle_time(entry["battleTime"]), entry["type"],
                               normalize_tag(entry["team"][0]["tag"]), normalize_tag(entry["opponent"][0]["tag"]))
    scan.verify_checked += 1
    if first != second:
        scan.verify_paths_differ += 1
    if first != obs.get("battle_id"):
        scan.verify_mismatch += 1
        if len(scan.verify_examples) < _EXAMPLES_MAX:
            scan.verify_examples.append({"run": run.key, "tag": tag, "battle_time": obs.get("battle_time"),
                                         "published": obs.get("battle_id"), "recomputed": first})


def scan_raw(runs: Sequence[Run], verify: bool, m16_new_ids: dict[str, frozenset[int]],
             workdir: Path, canonical_of: dict[int, int] | None = None) -> RawScan:
    """Un passage sur chaque archive brute : causes D21, champs (J0-2, J0-3), déterminisme
    (`verify`), et archive M16 du MVP pour les passages de `m16_new_ids` (J0-11)."""
    scan = RawScan()
    for run in runs:
        if run.raw_path is None:
            scan.runs_without_raw.append(run.key)
            continue
        scan.runs_with_raw += 1
        obs_by_tag: dict[str, list[dict[str, Any]]] = {}
        exploitable = run.status in _EXPLOITED
        new_ids = m16_new_ids.get(run.key)
        if verify or new_ids is not None:
            for line in _iter_players(run):
                obs_by_tag[line.get("tag")] = line.get("entries") or []
        archive_path = workdir / f"m16-{run.key}.jsonl.gz"
        written: set[int] = set()
        with ExitStack() as stack:
            writer = stack.enter_context(ArchiveWriter(archive_path)) if new_ids is not None else None
            for record in read_archive(run.raw_path):
                kind = record.get("kind")
                if kind == "meta" and writer is not None:
                    writer.write("meta", **{k: v for k, v in record.items() if k != "kind"})
                elif kind == "ranking_page":
                    body = record.get("body")
                    items = body.get("items") if isinstance(body, dict) else None
                    for item in items or []:
                        if isinstance(item, dict) and exploitable:
                            scan.ranking_item_keys.update(item.keys())
                    if writer is not None:
                        writer.write("ranking_page", page=record.get("page"), body=body)
                elif kind == "battlelog":
                    _scan_log(scan, run, record, obs_by_tag, verify, exploitable, writer, new_ids, written,
                              canonical_of or {})
        if new_ids is not None:
            scan.m16_bytes[run.key] = archive_path.stat().st_size
            archive_path.unlink()
    return scan


def _scan_log(scan: RawScan, run: Run, record: dict[str, Any], obs_by_tag: dict[str, list[dict[str, Any]]],
              verify: bool, exploitable: bool, writer: ArchiveWriter | None,
              new_ids: frozenset[int] | None, written: set[int], canonical_of: dict[int, int]) -> None:
    tag = record.get("tag")
    body = record.get("body")
    if not isinstance(body, list):
        if writer is not None:
            writer.write("player", tag=tag, status=record.get("status"), entries=None, battle_ids=[],
                         ignored_types={})
        return
    observed = obs_by_tag.get(tag)
    if observed is not None and len(observed) != len(body):
        scan.verify_misaligned += int(verify)
        observed = None
    battle_ids: list[int] = []
    ignored: Counter[str] = Counter()
    for index, entry in enumerate(body):
        rejection = classify_entry(entry)
        obs = observed[index] if observed is not None and index < len(observed) else None
        if verify:
            _verify_entry(scan, run, tag, entry, obs)
        if not exploitable:  # J0-3 : mêmes passages que les compteurs `rejected_*` sommés
            continue
        if isinstance(entry, dict) and entry.get("type") in config.RETAINED_BATTLE_TYPES:
            for side in ("team", "opponent"):
                players = entry.get(side)
                if isinstance(players, list):
                    for p in players:
                        if isinstance(p, dict) and _is_int(p.get("crowns")) and p["crowns"] == 0:
                            scan.crowns_zero_present += 1
                            scan.crowns_zero_distinct.add((tag, entry.get("battleTime"), side))
        if rejection is None:
            _inventory(scan, entry)
            bid = obs.get("battle_id") if obs is not None else None
            if bid is not None:
                bid = canonical_of.get(bid, bid)  # M16 : id rattaché par M11
                battle_ids.append(bid)
                if writer is not None and new_ids is not None and bid in new_ids and bid not in written:
                    written.add(bid)
                    writer.write("battle", observer=tag, body=entry)
            continue
        if str(rejection) == _MALFORMED:
            cause, side = malformed_cause(entry)
            scan.malformed[cause] += 1
            distinct = (tag, entry.get("battleTime") if isinstance(entry, dict) else None,
                        entry.get("type") if isinstance(entry, dict) else None)
            scan.malformed_distinct[cause].add(distinct)
            if cause == "crowns_absent" and side is not None:
                scan.crowns_absent_by_side[side] += 1
                other = entry["opponent" if side == "team" else "team"][0]
                if isinstance(other, dict) and _is_int(other.get("crowns")) and other["crowns"] > 0:
                    scan.crowns_absent_other_positive += 1
        else:
            ignored[str(entry.get("type")) if isinstance(entry, dict) else "?"] += 1
    if writer is not None:
        writer.write("player", tag=tag, status=record.get("status"), entries=len(body),
                     battle_ids=battle_ids, ignored_types=_sorted_counter(ignored))


# ---------------------------------------------------------------------------
# Verdicts J0-1 … J0-12
# ---------------------------------------------------------------------------


def _sum(runs: Iterable[Run], name: str) -> int:
    return sum(int(r.summary.get(name) or 0) for r in runs)


def j0_1(runs: Sequence[Run]) -> dict[str, Any]:
    """Taux de 2xx sur les tentatives ≈ (battlelogs OK + pages de classement) / tentatives."""
    attempts = _sum(runs, "http_attempts")
    ok = sum(int(r.summary.get("players_ok") or 0) + int((r.summary.get("notes") or {}).get("ranking_pages") or 0)
             for r in runs)
    forbidden = [r.key for r in runs if (r.summary.get("notes") or {}).get("fatal") == "forbidden"]
    flags = [(r.summary.get("notes") or {}).get("fatal") == "forbidden" for r in runs]
    persistent = any(a and b for a, b in zip(flags, flags[1:], strict=False))
    rate = _ratio(ok, attempts)
    value = {"http_attempts": attempts, "responses_2xx_est": ok, "rate_2xx": rate,
             "http_429": _sum(runs, "http_429"), "http_5xx": _sum(runs, "http_5xx"),
             "http_timeout": _sum(runs, "http_timeout"), "players_404": _sum(runs, "players_404"),
             "runs_403": forbidden, "runs_403_consecutive": persistent}
    threshold = {"go": f"rate_2xx >= {config.J0_API_2XX_RATE_GO} et 0 réponse 403, ou un 403 isolé",
                 "go_sous_condition": f"{config.J0_API_2XX_RATE_MIN} <= rate_2xx < {config.J0_API_2XX_RATE_GO}",
                 "no_go": f"rate_2xx < {config.J0_API_2XX_RATE_MIN} ou 403 persistant (2 passages consécutifs)"}
    note = ("2xx estimés : une réponse 2xx par battlelog `ok` et par page de classement lue ; "
            "les 404 comptent comme non-2xx.")
    if rate is None:
        verdict = VERDICT_NOT_MEASURABLE
    elif rate < config.J0_API_2XX_RATE_MIN or persistent:
        verdict = VERDICT_NO_GO
    elif rate >= config.J0_API_2XX_RATE_GO:
        verdict = VERDICT_GO
        if forbidden:
            note += " 403 isolé (non consécutif) : go selon §8 (D32 (2))."
    else:
        verdict = VERDICT_CONDITIONAL
    return _measure("Accès API depuis un runner GitHub via le proxy", value, threshold, verdict, note,
                    {"runs": len(runs)})


def j0_2(runs: Sequence[Run], scan: RawScan | None) -> dict[str, Any]:
    readable = [r for r in runs if (r.summary.get("notes") or {}).get("fatal") != "ranking_unreadable"
                and int(r.summary.get("ranking_size") or 0) > 0]
    sizes = [int(r.summary.get("ranking_size") or 0) for r in readable]
    pages = [int((r.summary.get("notes") or {}).get("ranking_pages") or 0) for r in readable]
    value = {"runs_readable": len(readable), "runs_unreadable": len(runs) - len(readable),
             "ranking_size_min": min(sizes, default=None), "ranking_size_max": max(sizes, default=None),
             "ranking_pages_max": max(pages, default=None),
             "duplicate_tags_max": max((int((r.summary.get("notes") or {}).get("ranking_duplicate_tags") or 0)
                                        for r in readable), default=None),
             "item_fields": _sorted_counter(scan.ranking_item_keys) if scan and scan.runs_with_raw else None}
    threshold = {"go": f"{config.RANKING_TARGET_SIZE} joueurs en <= {config.J0_RANKING_MAX_CALLS} appels",
                 "go_sous_condition": f"< {config.RANKING_TARGET_SIZE} joueurs (début de saison, "
                                      f"RANKING_MIN_SIZE = {config.RANKING_MIN_SIZE})",
                 "no_go": "endpoint indisponible"}
    note = "Durée du classement non mesurée par la sonde (pas d'horodatage par étape)."
    if not runs:
        verdict = VERDICT_NOT_MEASURABLE
    elif not readable:
        verdict = VERDICT_NO_GO
    elif min(sizes) >= config.RANKING_TARGET_SIZE and max(pages) <= config.J0_RANKING_MAX_CALLS:
        verdict = VERDICT_GO
    else:
        verdict = VERDICT_CONDITIONAL
        if min(sizes) < config.RANKING_MIN_SIZE:
            note += " Classement < RANKING_MIN_SIZE : début de saison probable (§8, D32 (2))."
    return _measure("Classement Path of Legends lisible jusqu'à 1 000", value, threshold, verdict, note,
                    {"runs": len(runs)})


def j0_3(runs: Sequence[Run], col: Collected, scan: RawScan) -> dict[str, Any]:
    exploited = [r for r in runs if r.exploited]
    other_types: Counter[str] = Counter()
    for r in exploited:
        other_types.update((r.summary.get("notes") or {}).get("rejected_other_mode_types") or {})
    entries = _sum(exploited, "entries_seen")
    retained = _sum(exploited, "retained_seen")
    n_max = max(col.n_values, default=None)
    value: dict[str, Any] = {
        "battlelog_capacity_observed": n_max,
        "logs_at_capacity": sum(c for n, c in col.n_values.items() if n >= config.BATTLELOG_CAPACITY),
        "n_distribution": _sorted_counter(col.n_values),
        "types": _sorted_counter(col.type_counts),
        "retained_share": _ratio(retained, entries),
        "rejected_not_1v1": _sum(exploited, "rejected_not_1v1"),
        "rejected_other_mode_types": _sorted_counter(other_types),
        "rejected_malformed": _sum(exploited, "rejected_malformed"),
    }
    has_raw = scan.runs_with_raw > 0
    if has_raw:
        value.update({
            "rejected_malformed_causes": _sorted_counter(scan.malformed),
            "rejected_malformed_causes_distinct": {k: len(v) for k, v in sorted(scan.malformed_distinct.items())},
            "crowns_absent_by_side": _sorted_counter(scan.crowns_absent_by_side),
            "crowns_absent_other_side_positive": scan.crowns_absent_other_positive,
            "crowns_zero_present": scan.crowns_zero_present,
            "crowns_zero_present_distinct": len(scan.crowns_zero_distinct),
            "card_fields": _sorted_counter(scan.card_keys),
            "player_fields": _sorted_counter(scan.player_keys),
            "entry_fields": _sorted_counter(scan.entry_keys),
            "cards_with_level_share": _ratio(scan.cards_with_level, scan.cards),
            "cards_with_evolution": scan.cards_with_evolution,
            "players_with_support_cards_share": _ratio(scan.with_support_cards, scan.retained_players),
        })
    threshold = {"go": "tous les champs de M7, M8, M14 identifiés",
                 "go_sous_condition": "niveaux ou variantes absents (colonnes laissées vides)",
                 "no_go": "pas de cartes ou pas de tags"}
    note = ("Archives brutes lues sur les passages exploités ; les compteurs `rejected_*` sont des occurrences "
            "(une même entrée revue à plusieurs passages compte plusieurs fois), `_distinct` dédoublonne.")
    if not has_raw:
        verdict = VERDICT_NOT_MEASURABLE
        note = "Archive brute absente : champs des cartes et causes D21 non mesurables."
    elif retained == 0:
        verdict = VERDICT_NO_GO if not scan.player_keys else VERDICT_ARBITRATE
    elif scan.cards and scan.cards_with_level == scan.cards and scan.cards_with_evolution > 0:
        verdict = VERDICT_GO
    else:
        verdict = VERDICT_CONDITIONAL
    return _measure("Contenu du battlelog", value, threshold, verdict, note,
                    {"runs": len(exploited), "runs_with_raw": scan.runs_with_raw})


def _cadence_minutes(minutes_per_run: float | None, cadence_h: int) -> float | None:
    if minutes_per_run is None:
        return None
    return minutes_per_run * _HOURS_PER_DAY / cadence_h * config.DAYS_PER_MONTH


def j0_4(cadences: dict[str, Any], minutes_per_run: float | None) -> tuple[dict[str, Any], int]:
    """§8 v2 : go si les seuils sont atteints à `J0_GO_CADENCE_H` (3 h) ; sinon go sous condition
    s'ils le sont à `J0_CONDITIONAL_CADENCE_H` (2 h) avec ≤ `J0_ACTIONS_MINUTES_GO` min Actions/mois
    projetées (cadence proposée : 2 h) ; à 2 h hors budget ou budget inconnu : décision de l'humain
    (`a_arbitrer`) ; seuils non atteints même à 2 h : no-go. Des seuils atteints aussi à 4 ou 6 h
    sont signalés, la cadence reste 3 h. Rend la mesure et la cadence retenue (`J0_GO_CADENCE_H`,
    ou 2 h au go sous condition)."""
    def passes(c: int) -> bool | None:
        item = cadences.get(str(c))
        if item is None or item["verdict"] == VERDICT_NOT_MEASURABLE:
            return None
        return item["verdict"] == "pass"

    go_h, cond_h = J0_GO_CADENCE_H, J0_CONDITIONAL_CADENCE_H
    retained = go_h
    value = {str(c): {k: cadences[str(c)][k] for k in ("gap_player_rate", "missed_battle_rate",
                                                       "missed_battle_rate_since_prev_run",
                                                       "missed_observed_rate", "runs_evaluated",
                                                       "runs_irregular", "verdict")}
             for c in SIMULATED_CADENCES_H}
    cond_minutes = _cadence_minutes(minutes_per_run, cond_h)
    value["actions_minutes_at_conditional_cadence"] = cond_minutes
    threshold = {"GAP_PLAYER_RATE_MAX": config.GAP_PLAYER_RATE_MAX,
                 "MISSED_BATTLE_RATE_MAX": config.MISSED_BATTLE_RATE_MAX,
                 "go": f"seuils atteints à {go_h} h (taux cumulés de toutes les séries)",
                 "go_sous_condition": f"seuils atteints seulement à {cond_h} h, minutes Actions <= "
                                      f"{config.J0_ACTIONS_MINUTES_GO}/mois → COLLECT_INTERVAL_H = {cond_h}",
                 "no_go": f"seuils non atteints même à {cond_h} h"}
    notes: list[str] = []
    longer = [c for c in SIMULATED_CADENCES_H if c > go_h and passes(c)]
    if longer:
        notes.append(f"Seuils atteints aussi à {' et '.join(map(str, longer))} h : la cadence reste "
                     f"{go_h} h sauf décision de l'humain.")
    at_go, at_cond = passes(go_h), passes(cond_h)
    if at_go:
        verdict = VERDICT_GO
    elif at_cond:
        if cond_minutes is not None and cond_minutes <= config.J0_ACTIONS_MINUTES_GO:
            verdict = VERDICT_CONDITIONAL
            retained = cond_h
            notes.append(f"COLLECT_INTERVAL_H proposé : {cond_h} h ({cond_minutes:.0f} min/mois projetées).")
        else:
            verdict = VERDICT_ARBITRATE
            notes.append(f"Seuils atteints seulement à {cond_h} h, minutes Actions hors budget "
                         f"({config.J0_ACTIONS_MINUTES_GO}/mois) ou inconnues : décision de l'humain (§8).")
    elif at_go is None and at_cond is None:
        verdict = VERDICT_NOT_MEASURABLE
    else:
        verdict = VERDICT_NO_GO
    return _measure("Fréquence suffisante ?", value, threshold, verdict, " ".join(notes) or None,
                    {str(c): cadences[str(c)]["runs_evaluated"] for c in SIMULATED_CADENCES_H}), retained


def j0_5(volume: dict[str, Any]) -> dict[str, Any]:
    days = volume["complete_days"]
    verdict = VERDICT_GO if len(days) >= config.J0_COMPLETE_DAYS_MIN else VERDICT_ARBITRATE
    note = None if verdict == VERDICT_GO else f"Moins de {config.J0_COMPLETE_DAYS_MIN} jours complets mesurés."
    return _measure("Volume réel", {k: volume[k] for k in (
        "unique_battles_per_complete_day_mean", "unique_battles_per_day_window_estimate",
        "unique_battles_by_battle_day", "per_player_per_day", "unique_battles_total")},
        {"go": f"mesuré sur {config.J0_COMPLETE_DAYS_MIN} jours complets"}, verdict, note,
        {"complete_days": days})


def j0_6(runs: Sequence[Run], dt: dict[str, Any], conflicts: dict[str, Any], col: Collected) -> dict[str, Any]:
    """§8 v2 : go si p99,9 de |Δt| ≤ `DEDUP_TIME_TOLERANCE_S` et 0 conflit ; go sous condition si
    p99,9 ≤ `J0_DT_P999_MAX_S` (tolérance à relever) ou conflit de couronnes seul ; no-go si
    p99,9 > `J0_DT_P999_MAX_S` ou decks incohérents. Couronnes non miroir = conflit (D32). Combats
    uniques et conflits comptés après M11 (`apply_m11`)."""
    exploited = [r for r in runs if r.exploited]
    both = sum(1 for i in col.unique.values() if i.seen_a and i.seen_b)
    intra = _sum(exploited, "merge_conflicts")
    inter = sum(col.per_run_conflicts.values())
    m11 = {"unique_battles": len(col.unique), "strict_battle_ids": len(col.battles),
           "merged_ids": len(col.battles) - len(col.unique),
           "time_shift_merges": col.m11_time_shift_merges,
           "dt_hist": dict(sorted(col.m11_dt_hist.items(), key=lambda item: int(item[0]))),
           "tolerance_s": config.DEDUP_TIME_TOLERANCE_S}
    value = {"cross_seen_rate": _ratio(both, len(col.unique)), "battles_seen_both_sides": both,
             "m11": m11, "delta_t": dt, "merge_conflicts": {**conflicts, "intra_run": intra, "inter_run": inter}}
    pct = f"p{config.J0_DT_PERCENTILE:g}"
    threshold = {"go": f"{pct} de |Δt| <= {config.J0_DT_P999_GO_MAX_S} s et 0 conflit",
                 "go_sous_condition": f"{pct} de |Δt| <= {config.J0_DT_P999_MAX_S} s "
                                      f"(DEDUP_TIME_TOLERANCE_S relevé à ce {pct})",
                 "no_go": f"{pct} > {config.J0_DT_P999_MAX_S} s ou decks incohérents"}
    notes = []
    crowns_conflicts = conflicts["crowns_differ"] + dt["crowns_mirror_mismatch"]
    p999 = dt["p999_s"]
    if not dt["pairs"]:
        verdict = VERDICT_NOT_MEASURABLE
    elif p999 > config.J0_DT_P999_MAX_S or conflicts["decks_differ"] > 0 or dt["decks_mismatch"] > 0:
        verdict = VERDICT_NO_GO
    elif p999 <= config.J0_DT_P999_GO_MAX_S and conflicts["battle_ids_in_conflict"] == 0 and crowns_conflicts == 0:
        verdict = VERDICT_GO
    else:
        verdict = VERDICT_CONDITIONAL
        if p999 > config.J0_DT_P999_GO_MAX_S:
            notes.append(f"DEDUP_TIME_TOLERANCE_S proposé : {p999:g} s ({pct}).")
        if crowns_conflicts:
            notes.append(f"{crowns_conflicts} conflit(s) de couronnes (non miroir compris, D32) : à examiner.")
    return _measure("Recouvrement entre joueurs et déduplication", value, threshold, verdict,
                    " ".join(notes) or None, {"pairs": dt["pairs"], "unique_battles": len(col.unique)})


def j0_7(runs: Sequence[Run]) -> dict[str, Any]:
    durations = [float(r.summary["duration_s"]) for r in runs if r.summary.get("duration_s") is not None]
    jobs = [s for s in (r.job_seconds for r in runs) if s is not None]
    rate_429 = _ratio(_sum(runs, "http_429"), _sum(runs, "http_attempts"))
    job = _stats(jobs)
    value = {"duration_s": _stats(durations), "job_duration_s": job, "runs_without_job_duration": len(runs) - len(jobs),
             "http_429_rate": rate_429}
    go_s = config.J0_JOB_P95_GO_MIN * _SECONDS_PER_MINUTE
    cond_s = config.RUN_DURATION_WARN_MIN * _SECONDS_PER_MINUTE
    nogo_s = config.RUN_TIMEOUT_MIN * _SECONDS_PER_MINUTE
    threshold = {"go": f"p95 job <= {go_s} s et 429 <= {config.HTTP_429_RATE_WARN:.0%}",
                 "go_sous_condition": f"p95 job <= {nogo_s} s", "no_go": f"p95 job > {nogo_s} s"}
    note = None
    p95 = job["p95"]
    if p95 is None:
        verdict = VERDICT_NOT_MEASURABLE
        note = "job.json absent : durée du job inconnue (duration_s du script donnée à titre indicatif)."
    elif p95 > nogo_s:
        verdict = VERDICT_NO_GO
    elif p95 <= go_s and (rate_429 or 0.0) <= config.HTTP_429_RATE_WARN:
        verdict = VERDICT_GO
    else:
        verdict = VERDICT_CONDITIONAL
        if p95 > cond_s:
            note = f"p95 au-dessus de RUN_DURATION_WARN_MIN ({cond_s} s) : avertissement de durée (M23)."
    return _measure("Durée d'une collecte", value, threshold, verdict, note,
                    {"runs": len(runs), "runs_with_job": len(jobs)})


def minutes_per_run(runs: Sequence[Run]) -> float | None:
    """M23 : minutes facturables moyennes d'un passage (durée du job arrondie à la minute sup.)."""
    minutes = [math.ceil(s / _SECONDS_PER_MINUTE) for s in (r.job_seconds for r in runs) if s is not None]
    return _ratio(sum(max(0, m) for m in minutes), len(minutes))


def j0_8(runs: Sequence[Run], cadence_h: int) -> dict[str, Any]:
    per_run = minutes_per_run(runs)
    projections = {str(c): _cadence_minutes(per_run, c) for c in SIMULATED_CADENCES_H}
    projected = _cadence_minutes(per_run, cadence_h)
    value = {"minutes_per_run": per_run, "cadence_h": cadence_h, "monthly_minutes": projected,
             "monthly_minutes_by_cadence": projections,
             "runs_without_job_duration": sum(1 for r in runs if r.job_seconds is None)}
    threshold = {"go": f"<= {config.J0_ACTIONS_MINUTES_GO:g} min/mois",
                 "go_sous_condition": f"{config.J0_ACTIONS_MINUTES_GO:g}–{config.ACTIONS_MINUTES_MONTHLY_BUDGET} min/mois",
                 "no_go": f"> {config.ACTIONS_MINUTES_MONTHLY_BUDGET} min/mois"}
    note = ("Durée du job de sonde (inclut l'envoi de l'archive complète D17) ; le job MVP diffère "
            "(écriture Supabase, archive M16 réduite).")
    if projected is None:
        verdict = VERDICT_NOT_MEASURABLE
    elif projected <= config.J0_ACTIONS_MINUTES_GO:
        verdict = VERDICT_GO
    elif projected <= config.ACTIONS_MINUTES_MONTHLY_BUDGET:
        verdict = VERDICT_CONDITIONAL
    else:
        verdict = VERDICT_NO_GO
    return _measure("Minutes Actions", value, threshold, verdict, note,
                    {"runs_with_job": sum(1 for r in runs if r.job_seconds is not None)})


def j0_9(cron: dict[str, Any]) -> dict[str, Any]:
    """§8 v2 : go si p95 ≤ `J0_CRON_P95_GO_MIN` et 0 créneau manqué ; no-go si le taux de créneaux
    manqués dépasse `J0_SLOTS_MISSED_RATE_NO_GO` ; go sous condition sinon (p95 > 30 min, ou
    créneaux manqués à un taux ≤ 5 %)."""
    p95 = cron["cron_delay_s"]["p95"]
    missed = cron["slots_missed"]
    rate = cron["slots_missed_rate"]
    go_s = config.J0_CRON_P95_GO_MIN * _SECONDS_PER_MINUTE
    threshold = {"go": f"p95 <= {go_s} s et 0 créneau manqué",
                 "go_sous_condition": f"p95 > {go_s} s, ou taux de créneaux manqués "
                                      f"<= {config.J0_SLOTS_MISSED_RATE_NO_GO:.0%}",
                 "no_go": f"taux de créneaux manqués > {config.J0_SLOTS_MISSED_RATE_NO_GO:.0%}"}
    note = None
    if p95 is None or not cron["slots_expected"]:
        verdict = VERDICT_NOT_MEASURABLE
    elif rate is not None and rate > config.J0_SLOTS_MISSED_RATE_NO_GO:
        verdict = VERDICT_NO_GO
    elif p95 <= go_s and missed == 0:
        verdict = VERDICT_GO
    else:
        verdict = VERDICT_CONDITIONAL
    if "dispatch_as_schedule_since" in cron:
        note = (f"--dispatch-as-schedule-since {cron['dispatch_as_schedule_since']} : passages "
                f"`manual` démarrés depuis cette date traités comme planifiés (D41, "
                f"{cron['scheduled_inferred_runs']} passage(s), scheduled_at inféré).")
    return _measure("Retard réel du cron", cron, threshold, verdict, note,
                    {"scheduled_runs": cron["cron_delay_s"]["n"], "slots": cron["slots_expected"]})


def _peak(s_fixe: float, s_day: float, days_in_base: int) -> dict[str, Any]:
    peak = s_fixe + days_in_base * s_day
    return {"days_in_base": days_in_base, "bytes": peak, "mb": peak / _BYTES_PER_MB,
            "quota_ratio": peak / config.DB_QUOTA_BYTES}


def _retention_max(ratio: float, s_fixe: float, s_day: float) -> int:
    """§5.2 : ⌊(ratio × DB_QUOTA_BYTES − S_fixe) / S_jour⌋."""
    return math.floor((ratio * config.DB_QUOTA_BYTES - s_fixe) / s_day)


def db_estimate(volume: dict[str, Any], runs: Sequence[Run], cadence_h: int) -> dict[str, Any]:
    """M25, M27, J0-10 : taille en base par les formules de §5.2 sur le volume mesuré (après M11).

    `S_jour` = combats/jour × J0_BATTLE_ROW_BYTES + (24 / I) × taille du classement ×
    J0_RANKING_ROW_BYTES + J0_OTHER_TABLES_BYTES_PER_DAY ; `S_fixe` = J0_S_FIXE_BYTES (estimation,
    non mesurable sans Postgres) ; pic = S_fixe + (durée de saison + SEASON_PURGE_GRACE_DAYS) × S_jour,
    au pire `RETENTION_DAYS` (42 j) ; `R_max` (RETENTION_TARGET_RATIO) et `R_70` (DB_SIZE_WARN_RATIO).
    Les saisons listées sont celle du dernier passage et les deux suivantes (calendrier M27).
    """
    per_day = volume["unique_battles_per_complete_day_mean"]
    source = "complete_days"
    if per_day is None:
        per_day = volume["unique_battles_per_day_window_estimate"]
        source = "window_estimate"
    exploited = [r for r in runs if r.exploited]
    sizes = [int(r.summary.get("ranking_size") or 0) for r in exploited]
    ranking_size = _ratio(sum(sizes), len(sizes))
    if per_day is None or ranking_size is None:
        return {"bytes_per_day": None, "r_max": None, "r_70": None, "source": None}
    rankings_rows = ranking_size * _HOURS_PER_DAY / cadence_h
    s_day = per_day * BATTLE_ROW_BYTES + rankings_rows * RANKING_ROW_BYTES + OTHER_TABLES_BYTES_PER_DAY
    s_fixe = config.J0_S_FIXE_BYTES
    grace = config.SEASON_PURGE_GRACE_DAYS
    by_length = {str(days): _peak(s_fixe, s_day, days + grace)
                 for days in sorted({config.SEASON_MAX_DAYS - _DAYS_PER_WEEK, config.SEASON_MAX_DAYS})}
    seasons = []
    start, end = config.season_of(exploited[-1].started_at)
    for _ in range(3):
        days = (end - start).days
        seasons.append({"start": _iso(start), "days": days,
                        "peak_at": _iso(end + timedelta(days=grace)), **_peak(s_fixe, s_day, days + grace)})
        start, end = config.season_of(end)
    return {
        "source": source,
        "unique_battles_per_day": per_day,
        "battle_row_bytes": BATTLE_ROW_BYTES,
        "ranking_rows_per_day": rankings_rows,
        "ranking_row_bytes": RANKING_ROW_BYTES,
        "other_tables_bytes_per_day": OTHER_TABLES_BYTES_PER_DAY,
        "bytes_per_day": s_day,
        "mb_per_day": s_day / _BYTES_PER_MB,
        "cadence_h": cadence_h,
        "s_fixe_bytes": s_fixe,
        "s_fixe_source": "estimation §5.2 [J0] (non mesurable sans Postgres)",
        "retention_days": config.RETENTION_DAYS,
        "peak": _peak(s_fixe, s_day, config.RETENTION_DAYS),
        "peak_by_season_days": by_length,
        "seasons": seasons,
        "r_max": _retention_max(config.RETENTION_TARGET_RATIO, s_fixe, s_day) if s_day > 0 else None,
        "r_70": _retention_max(config.DB_SIZE_WARN_RATIO, s_fixe, s_day) if s_day > 0 else None,
    }


def j0_10(db: dict[str, Any]) -> dict[str, Any]:
    """§8 v2 : go si `R_max ≥ RETENTION_DAYS` (pic ≤ 60 %), go sous condition si
    `R_max < RETENTION_DAYS ≤ R_70` (leviers de Q9), no-go si `R_70 < RETENTION_DAYS`."""
    r_max, r_70 = db.get("r_max"), db.get("r_70")
    days = config.RETENTION_DAYS
    threshold = {"go": f"R_max >= {days} (pic <= {config.RETENTION_TARGET_RATIO:.0%} du quota)",
                 "go_sous_condition": f"R_max < {days} <= R_70 ({config.RETENTION_TARGET_RATIO:.0%} < pic "
                                      f"< {config.DB_SIZE_WARN_RATIO:.0%}) → leviers de Q9 (humain)",
                 "no_go": f"R_70 < {days} (pic >= {config.DB_SIZE_WARN_RATIO:.0%})"}
    if r_max is None or r_70 is None:
        verdict = VERDICT_NOT_MEASURABLE
    elif r_max >= days:
        verdict = VERDICT_GO
    elif r_70 >= days:
        verdict = VERDICT_CONDITIONAL
    else:
        verdict = VERDICT_NO_GO
    note = (f"Formules §5.2 ({BATTLE_ROW_BYTES} o/combat mesurés hors J0, S_fixe estimé) sur le volume "
            "J0-5 après M11, à la cadence retenue. À remplacer par pg_database_size si un Postgres "
            "est disponible.")
    return _measure("Taille de la base", db, threshold, verdict, note, {"source": db.get("source")})


def m16_estimate(scan: RawScan | None, m16_keys: Sequence[str], cadence_h: int) -> dict[str, Any]:
    """M16, J0-11 : Mo compressés par jour de l'archive MVP (combats nouveaux, classement, manifeste)."""
    sizes = [scan.m16_bytes[k] for k in m16_keys if scan is not None and k in scan.m16_bytes]
    per_run = _ratio(sum(sizes), len(sizes))
    per_day = None if per_run is None else per_run * _HOURS_PER_DAY / cadence_h / _BYTES_PER_MB
    return {"cadence_h": cadence_h, "runs_measured": len(sizes), "runs_planned": len(m16_keys),
            "bytes_per_run_mean": per_run, "mb_per_day": per_day}


def j0_11(m16: dict[str, Any]) -> dict[str, Any]:
    mb = m16["mb_per_day"]
    threshold = {"go": f"<= {config.J0_ARCHIVE_MB_GO} Mo/jour",
                 "go_sous_condition": f"{config.J0_ARCHIVE_MB_GO}–{config.ARCHIVE_DAILY_WARN_MB} Mo/jour",
                 "no_go": f"> {config.ARCHIVE_DAILY_WARN_MB} Mo/jour"}
    if mb is None:
        verdict = VERDICT_NOT_MEASURABLE
    elif mb <= config.J0_ARCHIVE_MB_GO:
        verdict = VERDICT_GO
    elif mb <= config.ARCHIVE_DAILY_WARN_MB:
        verdict = VERDICT_CONDITIONAL
    else:
        verdict = VERDICT_NO_GO
    note = ("Recompression des seuls combats nouveaux de la série simulée (décalage 0 h), hors premier "
            "passage de la série ; nécessite les archives brutes j0-probe.")
    return _measure("Archive brute", m16, threshold, verdict, note,
                    {"runs_measured": m16["runs_measured"]})


def j0_12(rotation: dict[str, Any]) -> dict[str, Any]:
    sliced = rotation["per_interval"]
    verdict = VERDICT_GO if sliced["intervals"] else VERDICT_NOT_MEASURABLE
    return _measure("Rotation du classement",
                    {k: sliced[k] for k in ("interval_h", "intervals", "entered", "left")},
                    {"go": f"mesuré par tranche de {sliced['interval_h']} h"}, verdict, None,
                    {"intervals": sliced["intervals"]})


# ---------------------------------------------------------------------------
# Rapport complet
# ---------------------------------------------------------------------------


def _verify_report(scan: RawScan, enabled: bool, runs: Sequence[Run]) -> dict[str, Any] | None:
    if not enabled:
        return None
    ok = (scan.runs_with_raw > 0 and scan.verify_checked > 0 and not scan.verify_mismatch
          and not scan.verify_paths_differ and not scan.verify_misaligned
          and not scan.verify_classification_differ)
    return {
        "runs_checked": scan.runs_with_raw,
        "runs_without_raw": scan.runs_without_raw,
        "battle_ids_checked": scan.verify_checked,
        "mismatch_with_published": scan.verify_mismatch,
        "mismatch_between_recomputations": scan.verify_paths_differ,
        "logs_misaligned": scan.verify_misaligned,
        "classification_differs": scan.verify_classification_differ,
        "examples": scan.verify_examples,
        "verdict": "identical" if ok else "failed",
    }


def _run_rows(runs: Sequence[Run], col: Collected, quasi: dict[str, Any],
              dispatch_active: bool = False) -> list[dict[str, Any]]:
    """Une ligne par passage : colonnes `deferred_to_analyze` calculées (série horaire réelle)."""
    exploited = [r for r in runs if r.exploited]
    sims = {s.key: s for s in simulate_series(exploited)}
    rotation = {item["to"]: item for item in _rotation_list(exploited)}
    rows = []
    for run in runs:
        s = run.summary
        sim = sims.get(run.key)
        rot = rotation.get(run.key)
        scheduled = run.scheduled
        row: dict[str, Any] = {
            "key": run.key,
            "started_at": _iso(run.started_at),
            "status": run.status,
            "trigger": run.trigger,
            "exploited": run.exploited,
            "raw_available": run.raw_path is not None,
            "scheduled_at": _iso(run.slot) if scheduled else None,
            "cron_delay_s": quality.cron_delay_s(run.started_at, config.PROBE_CRON) if scheduled else None,
            "duration_s": s.get("duration_s"),
            "job_duration_s": run.job_seconds,
            "players_targeted": s.get("players_targeted"),
            "players_ok": s.get("players_ok"),
            "retained_seen": s.get("retained_seen"),
            "battles_dup_intra_run": s.get("battles_dup_intra_run"),
            "cross_seen": s.get("cross_seen"),
        }
        if dispatch_active:
            row["scheduled_inferred"] = run.scheduled_inferred
        if sim is not None:
            row.update({
                "players_new": sim.players_new,
                "players_entered": rot["entered"] if rot else 0,
                "players_left": rot["left"] if rot else 0,
                "players_gap_probable": sim.players_gap_probable,
                "missed_battles_est": sim.missed_battles_est,
                "battles_new": sim.battles_new,
                "battles_dup_prev_runs": sim.battles_dup_prev_runs,
                "merge_conflicts_inter_run": col.per_run_conflicts.get(run.key, 0),
                "quasi_duplicates": quasi["by_run"].get(run.key, 0),
                "dup_rate": quality.dup_rate(int(s.get("battles_dup_intra_run") or 0), sim.battles_dup_prev_runs,
                                             int(s.get("retained_seen") or 0)),
                "cross_seen_rate": quality.cross_seen_rate(int(s.get("cross_seen") or 0), sim.battles_new),
                "gap_player_rate": quality.gap_player_rate(sim.players_gap_probable, sim.players_ok),
                "missed_battle_rate": quality.missed_battle_rate(sim.missed_battles_est, sim.battles_new),
            })
        rows.append(row)
    return rows


def analyze(root: Path, *, verify_ids: bool = False, raw_dir: Path | None = None,
            dispatch_as_schedule_since: datetime | None = None) -> dict[str, Any]:
    """Analyse complète des passages trouvés sous `root` (logique déterministe, P2).

    `dispatch_as_schedule_since` (D41) : voir `mark_dispatch_as_schedule` et `cron_report`.
    Sans elle, aucun passage `manual` n'est planifié et le rapport est inchangé.
    """
    runs, skipped = discover_runs(root, raw_dir)
    if dispatch_as_schedule_since is not None:
        mark_dispatch_as_schedule(runs, dispatch_as_schedule_since)
    col = load_observations(runs)
    exploited = [r for r in runs if r.exploited]
    cadences = simulate_cadences(runs, col)
    per_run_minutes = minutes_per_run(runs)
    m_j0_4, cadence_h = j0_4(cadences, per_run_minutes)

    # M16 : série simulée de la cadence retenue, décalage 0, hors premier passage.
    m16_series = cadence_series(runs, cadence_h).get(0, [])
    m16_new = {s.key: s.new_ids for s in simulate_series(m16_series) if not s.warmup}
    with tempfile.TemporaryDirectory(prefix="probe-analyze-") as tmp:
        scan = scan_raw(runs, verify_ids, m16_new, Path(tmp), col.canonical_of)

    run_keys = [r.key for r in exploited]
    quasi = quasi_duplicates(col, run_keys)
    dt = delta_t(col)
    conflicts = merge_conflicts(col)
    cron = cron_report(runs, dispatch_as_schedule_since) if runs else {"cron_delay_s": _stats([]), "slots_expected": 0, "slots_missed": 0,
                                            "slots_missed_rate": None}
    rotation = rotation_report(runs)
    volume = volume_report(runs, col)
    db = db_estimate(volume, runs, cadence_h)
    m16 = m16_estimate(scan, sorted(m16_new), cadence_h)

    measures = {
        "J0-1": j0_1(runs),
        "J0-2": j0_2(runs, scan),
        "J0-3": j0_3(runs, col, scan),
        "J0-4": m_j0_4,
        "J0-5": j0_5(volume),
        "J0-6": j0_6(runs, dt, conflicts, col),
        "J0-7": j0_7(runs),
        "J0-8": j0_8(runs, cadence_h),
        "J0-9": j0_9(cron),
        "J0-10": j0_10(db),
        "J0-11": j0_11(m16),
        "J0-12": j0_12(rotation),
    }
    statuses = Counter(r.status for r in runs)
    report = {
        "tool": "tracker.probe analyze",
        "config_hash": config.config_hash(),
        "input": {
            "runs_found": len(runs),
            "runs_skipped": skipped,
            "runs_exploited": len(exploited),
            "statuses": _sorted_counter(statuses),
            "runs_with_raw": scan.runs_with_raw,
            "first_started_at": _iso(runs[0].started_at) if runs else None,
            "last_started_at": _iso(runs[-1].started_at) if runs else None,
            "hours": ((runs[-1].started_at - runs[0].started_at).total_seconds() / _SECONDS_PER_HOUR) if runs else None,
        },
        "retained_cadence_h": cadence_h,
        "measures": measures,
        "metrics": {
            "M11_delta_t": dt,
            "M10_merge_conflicts": conflicts,
            "M12_quasi_duplicates": quasi,
            "M16_archive": m16,
            "M20_cadences": cadences,
            "M22_cron": cron,
            "M24_rotation": rotation,
            "M23_volume": volume,
            "M25_db_estimate": db,
            "D21_rejected_malformed_causes": _sorted_counter(scan.malformed) if scan.runs_with_raw else None,
            "verify_ids": _verify_report(scan, verify_ids, runs),
        },
        "runs": _run_rows(runs, col, quasi, dispatch_as_schedule_since is not None),
    }
    if dispatch_as_schedule_since is not None:
        report["input"]["dispatch_as_schedule_since"] = _iso(dispatch_as_schedule_since)
        report["input"]["scheduled_inferred_runs"] = sum(1 for r in runs if r.scheduled_inferred)
    return report


def dumps(report: dict[str, Any]) -> str:
    """JSON stable (clés triées, UTF-8) : identique octet pour octet sur les mêmes entrées."""
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


def summary_lines(report: dict[str, Any]) -> list[str]:
    """Résumé lisible (stdout) : une ligne par mesure J0, puis les cadences."""
    inp = report["input"]
    lines = [
        f"tracker.probe analyze : {inp['runs_found']} passages ({inp['runs_exploited']} exploités, "
        f"{inp['runs_with_raw']} avec archive brute), {inp['first_started_at']} → {inp['last_started_at']}",
    ]
    m = report["measures"]
    highlights = {
        "J0-1": lambda v: f"2xx={_fmt(v['rate_2xx'])} 403={len(v['runs_403'])}",
        "J0-2": lambda v: f"taille min={_fmt(v['ranking_size_min'])} pages max={_fmt(v['ranking_pages_max'])}",
        "J0-3": lambda v: (f"capacité={_fmt(v['battlelog_capacity_observed'])} retenues={_fmt(v['retained_share'])} "
                           f"malformed={v['rejected_malformed']} not_1v1={v['rejected_not_1v1']}"),
        "J0-4": lambda v: " ".join(f"{c}h:{_fmt(v[c]['gap_player_rate'])}/{_fmt(v[c]['missed_battle_rate'])}"
                                   f"(prop.{_fmt(v[c]['missed_battle_rate_since_prev_run'])})"
                                   for c in sorted((k for k in v if k.isdigit()), key=int)),
        "J0-5": lambda v: f"combats uniques/jour={_fmt(v['unique_battles_per_complete_day_mean'])}",
        "J0-6": lambda v: (f"|Δt|<=2 s {_fmt(v['delta_t']['within_tolerance_share'])} "
                           f"p99.9={_fmt(v['delta_t']['p999_s'])} s ({v['delta_t']['pairs']} paires) "
                           f"conflits={v['merge_conflicts']['battle_ids_in_conflict']} "
                           f"uniques M11={v['m11']['unique_battles']} (fusions {v['m11']['merged_ids']})"),
        "J0-7": lambda v: f"job p95={_fmt(v['job_duration_s']['p95'])} s 429={_fmt(v['http_429_rate'])}",
        "J0-8": lambda v: f"{_fmt(v['monthly_minutes'])} min/mois à {v['cadence_h']} h",
        "J0-9": lambda v: (f"retard p95={_fmt(v['cron_delay_s']['p95'])} s manqués={v['slots_missed']}"
                           + (f" (dispatch planifié depuis {v['dispatch_as_schedule_since']}, "
                              f"{v['scheduled_inferred_runs']} inféré(s))" if "dispatch_as_schedule_since" in v
                              else "")),
        "J0-10": lambda v: (f"S_jour={_fmt(v.get('mb_per_day'))} Mo pic {v['retention_days']} j="
                            f"{_fmt(v['peak']['mb'])} Mo ({_fmt(v['peak']['quota_ratio'])}) "
                            f"R_max={_fmt(v.get('r_max'))} R_70={_fmt(v.get('r_70'))}"
                            if v.get("peak") else "—"),
        "J0-11": lambda v: f"{_fmt(v['mb_per_day'])} Mo/jour",
        "J0-12": lambda v: (f"entrées moy./{v['interval_h']} h={_fmt(v['entered']['mean'])} "
                            f"sorties={_fmt(v['left']['mean'])}"),
    }
    for key, measure in m.items():
        lines.append(f"  {key:<6} {measure['verdict']:<18} {highlights[key](measure['value'])}")
    verify = report["metrics"]["verify_ids"]
    if verify is not None:
        lines.append(f"  verify-ids : {verify['verdict']} ({verify['battle_ids_checked']} ids, "
                     f"{verify['mismatch_with_published']} écarts)")
    return lines


def parse_utc(text: str) -> datetime:
    """ISO 8601 UTC (`Z` ou `+00:00`) ; une date sans fuseau est prise en UTC."""
    value = datetime.fromisoformat(text.strip())
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def main_analyze(input_dir: str | Path, out: str | Path | None = None, *, verify_ids: bool = False,
                 raw_dir: str | Path | None = None, dispatch_as_schedule_since: datetime | None = None) -> int:
    """Point d'entrée de `python -m tracker.probe analyze`.

    Code de sortie : 2 si aucun passage n'est trouvé ; 1 si `--verify-ids` ne conclut pas à
    des identifiants identiques ; 0 sinon (un verdict no-go est une donnée, pas une panne).
    """
    report = analyze(Path(input_dir), verify_ids=verify_ids, raw_dir=Path(raw_dir) if raw_dir else None,
                     dispatch_as_schedule_since=dispatch_as_schedule_since)
    if out is not None:
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(dumps(report), encoding="utf-8")
    for line in summary_lines(report):
        print(line)
    if not report["input"]["runs_found"]:
        return 2
    verify = report["metrics"]["verify_ids"]
    if verify is not None and verify["verdict"] != "identical":
        return 1
    return 0
