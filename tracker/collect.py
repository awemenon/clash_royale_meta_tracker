"""Collecte MVP : `python -m tracker.collect` (M1–M5, M7–M12, M15–M21, M24, M25).

Étapes d'un passage (ARCHITECTURE §3) :
 0. `--trigger schedule` seulement : créneau déjà honoré (M22, `redundant_slot`) → arrêt sans
    ligne, sans appel API, `::notice::slot_already_honoured`, `skipped=true` dans
    `$GITHUB_OUTPUT`, code 0 (D45 (3), D48)
 1. ligne `running` dans `collection_runs` (avant tout appel) ; anciennes `running` → `abandoned`
 2. garde quota M25 : au-dessus de `DB_SIZE_FAIL_RATIO` → `failed` avant écriture
 3. `fetch.run_fetch` (échéance dérivée de `RUN_TIMEOUT_MIN`) : classement puis battlelogs
    (403 / coupe-circuit / échéance → `failed`, réponses partielles gardées)
 4. pour chaque log : `normalize.classify_entry` → compteurs ; `normalize_battle` → lignes
 5. dédup tolérante ±`DEDUP_TIME_TOLERANCE_S` (M11, ARCHITECTURE §3.1) : regroupement pur
    (`group_observations`), une seule lecture `get_battles(candidate_ids)`, rattachement pur
    (`attach_groups`) ; fusion seen_by_* (M10/M19), `notes.dedup`
 6. `storage.upsert_battles`, `save_rankings`, `save_players` (M10, M15, M20, M24)
 7. `count_quasi_duplicates` (M12)
 8. archive jsonl.gz locale (M16) + `out/archive_ref.txt` ; l'upload en release est fait
    par le workflow. Taille de la base après l'upsert (M25), `cron_delay_s` (M22)
 9. métriques, `quality.run_status`, `finish_run` ; `failed` → code de sortie 1,
    `degraded` → `::warning::` par seuil
10. échéance vérifiée entre les étapes : au-delà de `RUN_TIMEOUT_MIN` → `failed` (`run_timeout`)

État lu dans le stockage : `players.last_battle_time_seen` (M20), classement du passage
précédent (M24), passages des `ROLLING_DAYS` derniers jours (M22 : créneaux manqués depuis
le passage précédent, écart depuis le dernier passage réussi), combats déjà en base (M19, M16).

Options : `--storage files --data-dir DIR` pour les essais locaux, `--offline FIXTURES` pour un
transport simulé (aucun réseau).

`--replay ARCHIVE|DOSSIER …` (T17) : reconstruit `battles`, `player_rankings`, `players` et les
compteurs de `collection_runs` depuis des archives M16, sans appel API, dans l'ordre
chronologique. Mêmes étapes que le passage normal (`_run_pass`) : seule l'étape 3 lit
l'archive (pages de classement relues par `fetch_ranking`, statuts des manifestes) et les
étapes 4–5 partent des manifestes (`process_archive`). Chaque archive donne une ligne
`trigger = manual` avec `notes.replay_of` ; pas de nouvelle archive. Compteurs HTTP et conflits
de fusion intra-passage relus dans `meta` (D35 (2)) ; archive antérieure sans ces champs :
compteurs correspondants à `null` (jamais 0, D45 (2)), champs absents listés dans
`notes.replay_meta_missing`. Les lignes de rejeu sont ignorées par M22 et M26 (D35 (1)).
Coupure M27 du rejeu (ARCHITECTURE §5.2, D143 (1)) : par défaut, la coupure effective de la base à
l'heure réelle (réparation de la base de production, un combat purgé ne revient pas) ; une
observation que la coupure de l'époque aurait gardée est signalée (`::warning::`,
`notes.retention_skipped_real_clock`). `--replay --passage-clock` (T60) : coupure calendaire de
l'époque de chaque passage, `season_purge_cutoff(meta.started_at)`, sur un stockage fichiers **vide**
seulement (refusé avec `--storage postgres`, code 1, rien d'écrit) ; même résultat que
`tracker.season_replay`.

`--finalize-job` (D20, M23) : appelé par l'étape finale `if: always()` du workflow, n'appelle pas
l'API. Écrit `collection_runs.job_finished_at` sur la ligne du passage identifiée par
(`gh_run_id`, `gh_run_attempt`). Sans ligne correspondante (job tombé avant `begin_run`) :
`::warning::` et code 0, pour ne pas masquer l'échec d'origine.

Secrets : `CR_API_TOKEN`, `SUPABASE_DB_URL` et son mot de passe sont retirés de tout texte
affiché ou écrit dans `notes` (`_scrub`). Aucune trace d'exception n'est imprimée.

Implémenté : T15, T17 (rejeu), T22 (M11), T23 (`calendar_check`), T24 (étape 0), T25, T26 (observations
antérieures à la coupure M27 ignorées, `notes.retention_skipped`), T60 (`--passage-clock`).
"""

from __future__ import annotations

import asyncio
import os
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from tracker import cli, config
from tracker.api import ApiClient
from tracker.archive import ArchiveWriter, read_archive, release_tag_for
from tracker.fetch import FATAL_RUN_TIMEOUT, FetchResult, RankingResult, fetch_ranking, run_fetch
from tracker.ids import battle_id as make_battle_id
from tracker.models import (
    ApiResult,
    BattleRow,
    CallOutcome,
    REPLAY_NOTE_KEY,
    PlayerState,
    Rejection,
    RunMetrics,
    RunStatus,
    is_replay,
)
from tracker.normalize import classify_entry, normalize_battle, normalize_ranks, parse_battle_time
from tracker.quality import (
    closes_gap,
    cron_delay_s,
    db_size_fails,
    db_size_pct,
    distribution,
    honoured_slots,
    last_cron_slot,
    log_is_full,
    missed_battles_for_player,
    ranking_rotation,
    run_status,
    slots_between,
)
from tracker.season_cutoff import effective_cutoff
from tracker.storage import Storage, open_storage

# Causes `fatal` propres au passage (celles de la lecture sont dans `tracker.fetch`), mêmes noms
# qu'en J0 (ARCHITECTURE §8.1, D29 (4)).
FATAL_NO_TOKEN = "missing_token"
FATAL_INTERNAL = "internal_error"

ARCHIVE_REF_FILE = "archive_ref.txt"  # lu par l'étape « Archive → release mensuelle »
ARCHIVE_NAME = "run-{run_id}-{stamp}.jsonl.gz"  # ARCHITECTURE §8.2

# D35 (2) : compteurs HTTP de `collection_runs` (et `notes.requests_failed`) et conflits de
# fusion intra-passage recopiés dans le `meta` de l'archive, relus au rejeu (M16).
HTTP_COUNTERS = ("requests_total", "http_attempts", "http_429", "http_5xx", "http_timeout", "retries_total")
HTTP_NOTE_REQUESTS_FAILED = "requests_failed"
META_HTTP = "http"
META_MERGE_CONFLICTS = "merge_conflicts_intra_run"
REPLAY_META_MISSING = "replay_meta_missing"  # note : champs absents d'une archive antérieure à D35
# T60 (ARCHITECTURE §5.2, D143 (1)) : rejeu `--passage-clock` → coupure de l'époque écrite dans
# `notes.passage_clock_cutoff` ; rejeu sans l'option → observations perdues par la coupure de
# l'heure réelle dans `notes.retention_skipped_real_clock` (avec `::warning::`).
NOTE_PASSAGE_CLOCK = "passage_clock_cutoff"
NOTE_SKIPPED_REAL_CLOCK = "retention_skipped_real_clock"

# Étape 0 (D45 (3), D48) : annotation et sortie d'étape GitHub (`$GITHUB_OUTPUT`) d'un passage arrêté.
NOTICE_SLOT_HONOURED = "slot_already_honoured"
OUTPUT_SKIPPED = "skipped"
_ENV_GITHUB_OUTPUT = "GITHUB_OUTPUT"

# Statut d'un joueur classé dont le battlelog n'a pas été demandé (arrêt fatal en cours de route).
NOT_FETCHED = "not_fetched"

_REDACTED = "<redacted>"
_OFFLINE_TOKEN = "offline"  # jeton factice du mode hors ligne (le transport simulé ne le lit pas)
_STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

_ENV_GIT_SHA = "GITHUB_SHA"
_ENV_GH_RUN_ID = "GH_RUN_ID"
_ENV_GH_RUN_ATTEMPT = "GH_RUN_ATTEMPT"
_ENV_JOB_STARTED_AT = "JOB_STARTED_AT"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def _env_int(name: str, env: Mapping[str, str] | None = None) -> int | None:
    value = (os.environ if env is None else env).get(name, "").strip()
    return int(value) if value.isdigit() else None


# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------


def secrets_from_env(env: Mapping[str, str]) -> tuple[str, ...]:
    """Valeurs à ne jamais afficher : jeton API, chaîne de connexion et son mot de passe."""
    found: set[str] = set()
    token = env.get(config.ENV_API_TOKEN, "").strip()
    if token:
        found.add(token)
    dsn = env.get(config.ENV_DB_URL, "").strip()
    if dsn:
        found.add(dsn)
        try:
            raw = urlsplit(dsn).password
        except ValueError:
            raw = None
        if raw:
            found.update({raw, unquote(raw)})
    # Les plus longs d'abord : la chaîne entière avant le mot de passe qu'elle contient.
    return tuple(sorted(found, key=len, reverse=True))


def _scrub(value: Any, secrets: tuple[str, ...]) -> Any:
    """Remplace toute occurrence d'un secret dans les chaînes (récursif sur listes / dicts)."""
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, _REDACTED)
        return value
    if isinstance(value, list):
        return [_scrub(v, secrets) for v in value]
    if isinstance(value, dict):
        return {k: _scrub(v, secrets) for k, v in value.items()}
    return value


# ---------------------------------------------------------------------------
# Logique pure : un passage de réponses → lignes et compteurs (M7, M10, M17, M19, M20)
# ---------------------------------------------------------------------------


@dataclass
class PlayerRead:
    """Manifeste d'un joueur classé (M16) et éléments de M20."""

    tag: str
    rank: int | None
    outcome: str
    status_code: int | None = None
    n: int | None = None  # nombre d'entrées du log (tout mode)
    battle_ids: list[int] = field(default_factory=list)  # entrées retenues, ordre du log
    rejected: Counter[str] = field(default_factory=Counter)
    ignored_types: Counter[str] = field(default_factory=Counter)
    times: list[datetime] = field(default_factory=list)  # battleTime lisibles, tout mode (M20)

    @property
    def ok(self) -> bool:
        return self.outcome == CallOutcome.OK

    @property
    def retained(self) -> int:
        return len(self.battle_ids)


@dataclass
class Observation:
    """Une entrée retenue d'un log (M11) : sa ligne normalisée et sa place dans le manifeste.

    `row` vaut `None` seulement au rejeu, pour un combat dont l'archive ne donne pas le JSON (vu
    à un passage antérieur non rejoué et absent de la base) : il est compté, pas écrit.
    """

    read: PlayerRead
    index: int  # position dans `read.battle_ids` (remplacée par l'id rattaché, M16)
    row: BattleRow | None
    raw: tuple[str, Any] | None = None  # (observateur, JSON brut) ; archivé si le combat est nouveau

    @property
    def observer(self) -> str:
        return self.read.tag


@dataclass
class Group:
    """M11, étape 1 : observations d'un même combat dans le passage. `members[0]` est l'ancre
    (la plus ancienne) ; `row` est sa version, fusionnée M10 avec les autres membres."""

    members: list[Observation]
    row: BattleRow
    conflicts: int = 0  # membres dont les couronnes ou les decks diffèrent de l'ancre

    @property
    def times(self) -> list[datetime]:
        """Heures distinctes des membres, triées."""
        return sorted({m.row.battle_time for m in self.members if m.row is not None})


@dataclass
class Attachment:
    """M11, étape 3 : résultat de `attach_groups` (pur)."""

    rows: dict[int, BattleRow] = field(default_factory=dict)  # lignes à écrire (id rattaché)
    new_ids: set[int] = field(default_factory=set)  # lignes créées par ce passage
    archived: list[tuple[int, str, Any]] = field(default_factory=list)  # (id, observateur, JSON)
    dup_intra_run: int = 0
    merge_conflicts: int = 0  # intra-passage
    time_shift_merges: int = 0
    dt_hist: Counter[str] = field(default_factory=Counter)
    ambiguous: int = 0

    def dedup_notes(self) -> dict[str, Any]:
        """`notes.dedup` (M11, M19)."""
        hist = dict(sorted(self.dt_hist.items(), key=lambda item: int(item[0])))
        return {"time_shift_merges": self.time_shift_merges, "dt_hist": hist, "ambiguous": self.ambiguous}


@dataclass
class Processed:
    """Résultat de `process_fetch` / `process_archive`, complété par `apply_attachment`."""

    observations: list[Observation] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)  # M11, étape 1
    players: list[PlayerRead] = field(default_factory=list)  # un par tag classé, ordre des rangs
    entries_seen: int = 0
    rejected_other_mode: int = 0
    rejected_not_1v1: int = 0
    rejected_malformed: int = 0
    retained_seen: int = 0
    battles_dup_intra_run: int = 0
    cross_seen: int = 0
    merge_conflicts: int | None = 0  # intra-passage ; `None` : non mesuré (rejeu, D45 (2))
    players_log_full: int = 0
    battlelogs_not_list: int = 0
    other_mode_types: Counter[str] = field(default_factory=Counter)
    unresolved: set[int] = field(default_factory=set)  # rejeu : battle_id sans JSON ni ligne en base
    # Rejeu (D35 (2)) : conflits intra-passage relus dans `meta` ; `meta_merge_conflicts_missing`
    # si l'archive n'en porte pas (compteur `null`).
    meta_merge_conflicts: int | None = None
    meta_merge_conflicts_missing: bool = False
    # Après rattachement (`apply_attachment`)
    rows: dict[int, BattleRow] = field(default_factory=dict)  # battle_id rattaché → ligne
    new_ids: set[int] = field(default_factory=set)
    archived: list[tuple[int, str, Any]] = field(default_factory=list)
    dedup: dict[str, Any] = field(default_factory=dict)


def _merge(kept: BattleRow, row: BattleRow) -> bool:
    """M10 en mémoire : OR sur seen_by_*, rangs remplis s'ils étaient vides. Renvoie True si
    couronnes ou decks diffèrent (conflit : la première version est gardée)."""
    conflict = (kept.crowns_a, kept.crowns_b, kept.deck_a, kept.deck_b) != (
        row.crowns_a, row.crowns_b, row.deck_a, row.deck_b,
    )
    kept.seen_by_a = kept.seen_by_a or row.seen_by_a
    kept.seen_by_b = kept.seen_by_b or row.seen_by_b
    if kept.rank_a is None:
        kept.rank_a = row.rank_a
    if kept.rank_b is None:
        kept.rank_b = row.rank_b
    return conflict


def _run_ranks(fetch: FetchResult) -> tuple[dict[str, int], dict[str, int]]:
    """Rangs du passage (premier rang gardé) et leur version normalisée pour `normalize_battle`."""
    ranks: dict[str, int] = {}
    for item in fetch.ranking.entries:
        ranks.setdefault(item.tag, item.rank)
    return ranks, normalize_ranks(ranks)  # une seule fois par passage (D32 (6))


def _key(row: BattleRow) -> tuple[str, str, str]:
    """M11 : clé de combat `(type, tag_a, tag_b)` ; les decks n'en font pas partie."""
    return (row.battle_type, row.tag_a, row.tag_b)


def _content(row: BattleRow) -> BattleRow:
    """Contenu d'une observation sans ce qui dépend de l'observateur ou du passage (M16 : deux
    JSON archivés seulement si les contenus diffèrent)."""
    return replace(row, seen_by_a=False, seen_by_b=False, rank_a=None, rank_b=None, first_run_id=None)


def _observation_order(obs: Observation) -> tuple[Any, ...]:
    """Ordre total des observations, indépendant de l'ordre de lecture des logs (M11)."""
    row = obs.row
    assert row is not None
    return (*_key(row), row.battle_time, obs.observer, row.crowns_a, row.crowns_b, row.deck_a,
            row.deck_b, row.battle_id)


def _shifted_ids(row: BattleRow, times: Iterable[datetime], reach_s: int) -> set[int]:
    """Identifiants `id(t + k, type, tag_a, tag_b)`, k = −reach_s…+reach_s, pour chaque `t`."""
    return {
        make_battle_id(t + timedelta(seconds=k), row.battle_type, row.tag_a, row.tag_b)
        for t in times
        for k in range(-reach_s, reach_s + 1)
    }


def group_observations(observations: Iterable[Observation]) -> list[Group]:
    """M11, étape 1 (pur) : regroupement des observations du passage.

    Triées par clé puis par heure (ordre total `_observation_order`) ; pour chaque clé, la plus
    ancienne non groupée ouvre un groupe (ancre) et toute observation à au plus
    `DEDUP_TIME_TOLERANCE_S` de l'ancre y entre. La version de l'ancre fait foi ; une différence
    de couronnes ou de decks d'un autre membre est un conflit (M10). Les observations sans ligne
    (rejeu, `row = None`) sont ignorées ici.
    """
    tolerance = timedelta(seconds=config.DEDUP_TIME_TOLERANCE_S)
    groups: list[Group] = []
    current: Group | None = None
    for obs in sorted((o for o in observations if o.row is not None), key=_observation_order):
        row = obs.row
        assert row is not None
        if (
            current is not None
            and _key(current.row) == _key(row)
            and row.battle_time <= current.members[0].row.battle_time + tolerance  # type: ignore[union-attr]
        ):
            current.members.append(obs)
            if _merge(current.row, row):
                current.conflicts += 1
            continue
        current = Group(members=[obs], row=replace(row))
        groups.append(current)
    return groups


def candidate_ids(groups: Iterable[Group]) -> set[int]:
    """M11, étape 2 (pur) : les `2 × DEDUP_TIME_TOLERANCE_S + 1` identifiants candidats de chaque
    heure distincte de chaque groupe, à chercher par clé primaire (`Storage.get_battles`)."""
    ids: set[int] = set()
    for group in groups:
        ids |= _shifted_ids(group.row, group.times, config.DEDUP_TIME_TOLERANCE_S)
    return ids


def attach_groups(groups: Iterable[Group], existing: Mapping[int, BattleRow]) -> Attachment:
    """M11, étape 3 (pur) : rattachement de chaque groupe à la ligne existante la plus proche
    (plus petit |Δt| avec une heure du groupe, puis plus petite `battle_time`), sinon création
    d'une ligne `battle_time = ancre`, `battle_id = id(ancre, …)`.

    `existing` : réponse de `get_battles(candidate_ids(groups))`. Une ligne rattachée garde son
    `battle_id` et sa `battle_time` (M10). Toute observation dont l'heure diffère de celle de la
    ligne retenue compte une fusion décalée (`time_shift_merges`, `dt_hist`). Plusieurs lignes
    candidates distinctes → `ambiguous`. Pour un combat nouveau, le JSON de l'ancre est archivé,
    plus celui de chaque membre au contenu différent (M16). Les identifiants rattachés sont
    écrits dans le manifeste des joueurs (`PlayerRead.battle_ids`).
    """
    out = Attachment()
    for group in groups:
        times = group.times
        own = _shifted_ids(group.row, times, config.DEDUP_TIME_TOLERANCE_S)
        found = {
            i: existing[i] for i in own if i in existing and _key(existing[i]) == _key(group.row)
        }
        if found:
            if len(found) > 1:
                out.ambiguous += 1
            target = min(
                found.values(),
                key=lambda r: (min(abs((r.battle_time - t).total_seconds()) for t in times), r.battle_time),
            )
            target_id, target_time, new = target.battle_id, target.battle_time, False
        else:
            target_id, target_time, new = group.row.battle_id, group.row.battle_time, True
        for member in group.members:
            assert member.row is not None
            shift = int(abs((member.row.battle_time - target_time).total_seconds()))
            if shift:
                out.time_shift_merges += 1
                out.dt_hist[str(shift)] += 1
            member.read.battle_ids[member.index] = target_id
        out.merge_conflicts += group.conflicts
        row = replace(group.row, battle_id=target_id, battle_time=target_time)
        kept = out.rows.get(target_id)
        if kept is None:
            out.rows[target_id] = row
            out.dup_intra_run += len(group.members) - 1
        else:  # deux groupes du passage rattachés à la même ligne en base
            out.dup_intra_run += len(group.members)
            if _merge(kept, row):
                out.merge_conflicts += 1
        if new:
            out.new_ids.add(target_id)
            contents: list[BattleRow] = []
            for member in group.members:
                if member.raw is None:
                    continue
                content = _content(member.row)  # type: ignore[arg-type]
                if content not in contents:
                    contents.append(content)
                    out.archived.append((target_id, member.raw[0], member.raw[1]))
    return out


def apply_attachment(out: Processed, attachment: Attachment) -> None:
    """Reporte le rattachement dans les compteurs du passage (M10, M19, M11)."""
    out.rows = attachment.rows
    out.new_ids = attachment.new_ids
    out.archived = attachment.archived
    out.battles_dup_intra_run += attachment.dup_intra_run
    out.cross_seen = sum(1 for row in out.rows.values() if row.seen_by_a and row.seen_by_b)
    out.dedup = attachment.dedup_notes()
    if out.meta_merge_conflicts_missing:
        out.merge_conflicts = None
    elif out.meta_merge_conflicts is not None:
        # rejeu : seule la 1re version d'un combat est archivée, le conflit d'origine vient du meta
        out.merge_conflicts = out.meta_merge_conflicts
    else:
        out.merge_conflicts = attachment.merge_conflicts


def _record_retained(
    out: Processed, read: PlayerRead, battle_id: int, row: BattleRow | None,
    raw: tuple[str, Any] | None,
) -> None:
    """Une entrée retenue du log de `read` : observation à regrouper (M11). Au rejeu, un combat
    sans ligne (`row = None`) est compté par son id de manifeste : la 1re occurrence comme
    combat, les suivantes comme doublons intra-passage."""
    out.retained_seen += 1
    read.battle_ids.append(battle_id)
    if row is None:
        if battle_id in out.unresolved:
            out.battles_dup_intra_run += 1
        out.unresolved.add(battle_id)
    out.observations.append(Observation(read, len(read.battle_ids) - 1, row, raw))


def skip_before_cutoff(processed: Processed, cutoff: datetime) -> int:
    """M27 (pur) : retire des groupes M11 les observations retenues d'heure `< cutoff` (un combat
    purgé ne doit pas revenir comme nouveau depuis le log d'un joueur peu actif) et regroupe les
    autres. Elles restent comptées dans `retained_seen` et dans le manifeste (id strict). Rend leur
    nombre (`notes.retention_skipped`)."""
    old = [o for o in processed.observations if o.row is not None and o.row.battle_time < cutoff]
    if old:
        dropped = {id(o) for o in old}
        processed.groups = group_observations(o for o in processed.observations if id(o) not in dropped)
    return len(old)


def skipped_by_real_clock(processed: Processed, origin: datetime, cutoff: datetime) -> int:
    """Rejeu sans `--passage-clock` (pur) : observations écartées par la coupure `cutoff` de l'heure
    réelle que la coupure de l'époque du passage (`season_purge_cutoff(origin)`) aurait gardées,
    c.-à-d. d'une saison déjà purgée depuis (ARCHITECTURE §5.2, D143 (1))."""
    epoch = config.season_purge_cutoff(origin)
    return sum(
        1 for o in processed.observations if o.row is not None and epoch <= o.row.battle_time < cutoff
    )


def real_clock_warning(lost: int, origin: datetime, cutoff: datetime) -> str:
    return (
        f"M27 rejeu : {lost} observation(s) du passage du {_iso(origin)} écartée(s) par la coupure "
        f"actuelle {_iso(cutoff)} (saison purgée depuis) ; pour reconstruire une saison sur une base "
        f"vide, utiliser --replay --passage-clock (notes.{NOTE_SKIPPED_REAL_CLOCK})"
    )


def process_fetch(fetch: FetchResult, run_id: int | None) -> Processed:
    """Réponses du passage → observations regroupées (M11, étape 1), manifestes et compteurs
    (pur). Le rattachement à la base (étapes 2–3) est fait par `_run_pass`."""
    ranks, battle_ranks = _run_ranks(fetch)
    out = Processed()
    for tag in fetch.ranking.tags:
        response = fetch.battlelogs.get(tag)
        if response is None:
            out.players.append(PlayerRead(tag, ranks.get(tag), NOT_FETCHED))
            continue
        read = PlayerRead(tag, ranks.get(tag), str(response.outcome), response.status_code)
        out.players.append(read)
        if response.outcome != CallOutcome.OK:
            continue
        log = response.payload
        if not isinstance(log, list):
            out.battlelogs_not_list += 1
            log = []
        read.n = len(log)
        out.entries_seen += len(log)
        if log_is_full(len(log)):
            out.players_log_full += 1
        for entry in log:
            if isinstance(entry, dict):
                try:
                    read.times.append(parse_battle_time(entry.get("battleTime")))
                except (TypeError, ValueError):
                    pass
            rejection = classify_entry(entry)
            if rejection is not None:
                read.rejected[str(rejection)] += 1
                setattr(out, str(rejection), getattr(out, str(rejection)) + 1)
                if str(rejection) == "rejected_other_mode":
                    kind = str(entry.get("type")) if isinstance(entry, dict) else "None"
                    read.ignored_types[kind] += 1
                    out.other_mode_types[kind] += 1
                continue
            row = normalize_battle(entry, tag, battle_ranks, run_id, ranks_normalized=True)
            _record_retained(out, read, row.battle_id, row, (tag, entry))
    out.groups = group_observations(out.observations)
    return out


@dataclass
class PlayerUpdate:
    """M20 / M24 : états `players` à écrire et compteurs du passage."""

    states: list[PlayerState]
    players_new: int = 0
    players_gap_probable: int = 0
    missed_battles_est: float = 0.0
    gap_tags: list[str] = field(default_factory=list)


def _replay_origin(run: RunMetrics) -> datetime | None:
    """Horodatage d'origine d'une ligne de rejeu (`notes.replay_of.started_at`), sinon `None`."""
    origin = (run.notes or {}).get(REPLAY_NOTE_KEY)
    if not isinstance(origin, Mapping) or not isinstance(origin.get("started_at"), str):
        return None
    return _parse_utc(origin["started_at"])


def previous_exploited_start(
    runs: Iterable[RunMetrics], started_at: datetime, *, replay: bool = False
) -> datetime | None:
    """M20, D52 (pur) : départ du passage exploité (`ok` / `degraded`) qui précède `started_at`.

    Passage normal : lignes hors rejeux, tout déclencheur. Rejeu (`replay=True`, `started_at` =
    horodatage d'origine de l'archive rejouée) : précédent dans l'ordre chronologique d'origine,
    déduit des passages de la base (une ligne de rejeu est datée par `notes.replay_of.started_at`,
    les autres par `started_at`) ; rien n'est lu dans les manifestes M16. `None` sans passage
    précédent exploité (la fenêtre M20 part alors de `L`).
    """
    starts: list[datetime] = []
    for run in runs:
        if run.status not in (RunStatus.OK, RunStatus.DEGRADED):
            continue
        if replay:
            at = _replay_origin(run) if is_replay(run) else run.started_at
        else:
            at = None if is_replay(run) else run.started_at
        if at is not None and at < started_at:  # started_at absent : ligne ignorée
            starts.append(at)
    return max(starts) if starts else None


def update_players(
    reads: Iterable[PlayerRead], known: Mapping[str, PlayerState], run_id: int,
    previous_run_started_at: datetime | None = None,
) -> PlayerUpdate:
    """M20 (pur) : trous probables et combats manqués, puis nouvel état de chaque joueur.

    `previous_run_started_at` : départ du passage précédent exploité (`previous_exploited_start`) ;
    la fenêtre d'estimation des manqués part de `max(L, ce départ)` (D52).

    `players_new` = tags classés absents de `players` (première observation). Un joueur lu avec
    succès voit `last_battle_time_seen` avancer au plus récent de ses `battleTime` (tout mode) ;
    un joueur non lu garde son état (rattrapé au passage suivant, M20).
    """
    result = PlayerUpdate(states=[])
    for read in reads:
        previous = known.get(read.tag)
        if previous is None:
            result.players_new += 1
            state = PlayerState(tag=read.tag, first_seen_run_id=run_id)
        else:
            state = PlayerState(
                tag=previous.tag,
                last_battle_time_seen=previous.last_battle_time_seen,
                last_fetch_run_id=previous.last_fetch_run_id,
                first_seen_run_id=previous.first_seen_run_id,
            )
        if read.ok:
            gap, missed = missed_battles_for_player(
                state.last_battle_time_seen, read.times, read.retained, previous_run_started_at
            )
            if gap:
                result.players_gap_probable += 1
                result.missed_battles_est += missed
                result.gap_tags.append(read.tag)
            if read.times:
                newest = max(read.times)
                last = state.last_battle_time_seen
                state.last_battle_time_seen = newest if last is None else max(last, newest)
            state.last_fetch_run_id = run_id
        if previous is None or read.ok:
            result.states.append(state)
    return result


def calendar_check(previous: Iterable[RunMetrics], started_at: datetime) -> dict[str, Any]:
    """M22 vu par ce passage (pur) : créneaux manqués depuis le passage précédent et écart
    depuis le dernier passage qui ferme un écart (`ok`/`degraded` de déclencheur `schedule`).

    `previous` : passages antérieurs (tout statut, tout déclencheur) des `ROLLING_DAYS` derniers
    jours. Mêmes fonctions que l'agrégat quotidien (M26) : affectation `quality.honoured_slots`
    (un passage n'honore qu'un créneau, D32 (1)), y compris ce passage ; un créneau est manqué
    s'il n'est pas honoré et que sa fenêtre est close à `started_at`. `quality.closes_gap` pour
    l'écart (un passage `failed` ou manuel ne le ferme pas, D26 (4)). Sans passage antérieur
    (début de service), rien n'est compté. L'agrégat quotidien reste la référence ; ces valeurs
    servent au signalement immédiat (`::warning::`). Les lignes de rejeu (`notes.replay_of`) sont
    ignorées : un rejeu n'honore aucun créneau (D35 (1)).
    """
    runs = [
        r for r in previous
        if r.started_at is not None and r.started_at < started_at and not is_replay(r)
    ]
    info: dict[str, Any] = {"previous_run_started_at": None, "slots_missed_since_prev": 0,
                            "last_success_started_at": None, "gap_since_success_h": None}
    if not runs:
        return info
    starts = sorted(r.started_at for r in runs if r.started_at is not None) + [started_at]
    last_prev = starts[-2]
    info["previous_run_started_at"] = _iso(last_prev)
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    honoured = honoured_slots(starts)
    info["slots_missed_since_prev"] = sum(
        1 for slot in slots_between(last_prev, started_at)
        if last_prev < slot and slot + tolerance <= started_at and slot not in honoured
    )
    successes = [r.started_at for r in runs if closes_gap(r) and r.started_at is not None]
    if successes:
        last_ok = max(successes)
        info["last_success_started_at"] = _iso(last_ok)
        info["gap_since_success_h"] = (started_at - last_ok).total_seconds() / 3600
    return info


def calendar_warnings(info: Mapping[str, Any], has_previous: bool) -> list[str]:
    """Annotations M22 (« aucun trou n'est silencieux », M21) ; sans effet sur le statut (§4.6)."""
    warnings: list[str] = []
    if info.get("slots_missed_since_prev"):
        warnings.append(
            f"COLLECT_SLOT_TOLERANCE_MIN: slots_missed_since_prev={info['slots_missed_since_prev']}"
        )
    gap = info.get("gap_since_success_h")
    if gap is not None and gap > config.COLLECT_MAX_GAP_H:
        warnings.append(f"COLLECT_MAX_GAP_H: gap_since_success_h={gap:.2f} > {config.COLLECT_MAX_GAP_H}")
    elif gap is None and has_previous:
        warnings.append(
            f"COLLECT_MAX_GAP_H: aucun passage ok/degraded sur les {config.ROLLING_DAYS} derniers jours"
        )
    return warnings


# ---------------------------------------------------------------------------
# Passage (effets : API, stockage, disque)
# ---------------------------------------------------------------------------


@dataclass
class CollectOutcome:
    metrics: RunMetrics
    status: RunStatus
    crossed: list[str]  # seuils de `run_status`
    warnings: list[str]  # annotations M22 supplémentaires

    @property
    def exit_code(self) -> int:
        """M21 : `failed` → code non nul (workflow en échec) ; sinon 0."""
        return 1 if self.status == RunStatus.FAILED else 0


@dataclass
class SkippedPass:
    """Étape 0 (M3, D45 (3), D48) : passage `schedule` arrêté, son créneau étant déjà honoré.
    Aucune ligne `collection_runs`, aucun appel API, aucune archive ; code de sortie 0."""

    slot: datetime
    by_run_id: int | None
    started_at: datetime

    exit_code: int = 0

    @property
    def notice(self) -> str:
        return f"{NOTICE_SLOT_HONOURED} slot={_iso(self.slot)} by_run_id={self.by_run_id}"


def redundant_slot(previous: Iterable[RunMetrics], started_at: datetime) -> tuple[datetime, RunMetrics] | None:
    """Étape 0 (pur) : `(créneau, passage qui l'honore)` si un passage `schedule` démarré à
    `started_at` est redondant, sinon `None`.

    Même affectation que M22 (`quality.honoured_slots`, statut et déclencheur quelconques, rejeux
    exclus) sur les passages `previous` antérieurs. Redondant = le créneau du passage (dernier
    créneau de `COLLECT_CRON` ≤ `started_at`) est déjà honoré et aucun autre créneau libre dont
    la fenêtre contient `started_at` ne reste à rattraper. Un passage hors de toute fenêtre dont
    le créneau n'est pas honoré n'est pas redondant (il tourne, le créneau reste manqué).
    """
    runs = [
        r for r in previous
        if r.started_at is not None and r.started_at < started_at and not is_replay(r)
    ]
    honoured = honoured_slots(r.started_at for r in runs if r.started_at is not None)
    own = last_cron_slot(config.COLLECT_CRON, started_at)
    if own not in honoured:
        return None
    tolerance = timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
    if any(slot not in honoured for slot in slots_between(started_at - tolerance, started_at)):
        return None  # un créneau libre de sa fenêtre reste à rattraper (passage en retard)
    by = next(r for r in runs if r.started_at == honoured[own])
    return own, by


def base_metrics(trigger: str, started_at: datetime, env: Mapping[str, str]) -> RunMetrics:
    """Colonnes connues avant tout appel (étape 1) : identifiants GitHub, `job_started_at`, M22."""
    job_started = env.get(_ENV_JOB_STARTED_AT, "").strip()
    try:
        job_started_at = (
            datetime.strptime(job_started, _TIME_FORMAT).replace(tzinfo=timezone.utc)
            if job_started else None
        )
    except ValueError:
        job_started_at = None
    m = RunMetrics(
        trigger=trigger,
        started_at=started_at,
        git_sha=env.get(_ENV_GIT_SHA) or None,
        config_hash=config.config_hash(),
        gh_run_id=_env_int(_ENV_GH_RUN_ID, env),
        gh_run_attempt=_env_int(_ENV_GH_RUN_ATTEMPT, env),
        job_started_at=job_started_at,
    )
    if trigger == "schedule":  # M22 : un passage manuel n'a pas de créneau
        m.scheduled_at = last_cron_slot(config.COLLECT_CRON, started_at)
        m.cron_delay_s = cron_delay_s(started_at, config.COLLECT_CRON)
    return m


def _write_archive(path: Path, meta: dict[str, Any], fetch: FetchResult, processed: Processed) -> int:
    """M16 : pages de classement, JSON brut des combats retenus **nouveaux** (les deux côtés si
    leurs contenus diffèrent, M11), manifeste par joueur (`battle_id` rattachés)."""
    with ArchiveWriter(path) as writer:
        writer.write("meta", **meta)
        for number, page in enumerate(fetch.ranking.raw_pages, start=1):
            writer.write("ranking_page", page=number, body=page)
        for battle_id, observer, entry in processed.archived:
            writer.write("battle", observer=observer, battle_id=battle_id, body=entry)
        for read in processed.players:
            writer.write(
                "player",
                tag=read.tag,
                rank=read.rank,
                status=read.status_code,
                outcome=read.outcome,
                entries=read.n,
                battle_ids=read.battle_ids,
                rejected=dict(sorted(read.rejected.items())),
                ignored_types=dict(sorted(read.ignored_types.items())),
                # M20 rejouable : n, t_old et t_new suffisent à la règle et à l'estimation
                times_n=len(read.times),
                t_old=_iso(min(read.times)) if read.times else None,
                t_new=_iso(max(read.times)) if read.times else None,
            )
    return writer.bytes_written


def archived_http(m: RunMetrics) -> dict[str, Any]:
    """`meta.http` (D35 (2)) : colonnes HTTP du passage et `notes.requests_failed`."""
    http: dict[str, Any] = {name: getattr(m, name) for name in HTTP_COUNTERS}
    http[HTTP_NOTE_REQUESTS_FAILED] = m.notes.get(HTTP_NOTE_REQUESTS_FAILED)
    return http


def _apply_fetch(m: RunMetrics, fetch: FetchResult, processed: Processed) -> None:
    ranking = fetch.ranking
    m.season_id = ranking.season_id
    m.ranking_size = len(ranking.entries)
    m.players_targeted = fetch.players_targeted
    m.players_ok = fetch.players_ok
    m.players_404 = fetch.players_404
    m.players_error = fetch.players_error
    for name in ("entries_seen", "rejected_other_mode", "rejected_not_1v1", "rejected_malformed",
                 "retained_seen", "battles_dup_intra_run", "cross_seen", "merge_conflicts",
                 "players_log_full"):
        setattr(m, name, getattr(processed, name))
    m.notes.update(
        battles_unique=len(processed.rows),
        merge_conflicts_intra_run=processed.merge_conflicts,
        dedup=processed.dedup,
        rejected_other_mode_types=dict(sorted(processed.other_mode_types.items())),
        battlelogs_not_list=processed.battlelogs_not_list,
        players_not_fetched=fetch.players_not_fetched,
        ranking_pages=len(ranking.raw_pages),
        ranking_invalid_items=ranking.invalid_items,
        ranking_duplicate_tags=len(ranking.entries) - len(ranking.tags),
        retained_per_player=distribution(p.retained for p in processed.players if p.ok),  # M23
    )


Reader = Callable[[RunMetrics, float], Awaitable[FetchResult]]
Processor = Callable[[FetchResult, int], Processed]


async def run_collect(
    api: ApiClient | None,
    storage: Storage,
    archive_dir: str | Path,
    *,
    trigger: str = "manual",
    now: Callable[[], datetime] | None = None,
    monotonic: Callable[[], float] = time.monotonic,
    env: Mapping[str, str] | None = None,
    secrets: tuple[str, ...] = (),
    pre_fatal: tuple[str, str] | None = None,
) -> CollectOutcome | SkippedPass:
    """Un passage de collecte (étapes 0 à 10). `api` doit être ouvert (`async with`).

    Étape 0 (`trigger = schedule` seulement, D45 (3)) : si le créneau du passage est déjà honoré
    (`redundant_slot`), renvoie un `SkippedPass` sans rien écrire ni appeler l'API.

    `pre_fatal` = (cause, détail) : échec connu avant tout appel (jeton absent) ; la ligne est
    quand même écrite, `failed` (`api` peut alors valoir `None`). `now` (UTC) et `monotonic`
    (échéance, même horloge que `run_fetch`) sont injectables. Lève seulement si la ligne
    `running` ne peut pas être écrite ou finalisée (stockage injoignable) ; toute autre erreur
    donne un passage `failed` (`internal_error`).
    """
    archive_dir = Path(archive_dir)
    now = now or _utcnow
    if trigger == "schedule":
        # 0. créneau déjà honoré : avant `begin_run` et avant tout appel API
        at = now()
        since = last_cron_slot(config.COLLECT_CRON, at) - timedelta(minutes=config.COLLECT_SLOT_TOLERANCE_MIN)
        redundant = redundant_slot(storage.list_runs(since, at), at)
        if redundant is not None:
            slot, by = redundant
            return SkippedPass(slot=slot, by_run_id=by.run_id, started_at=at)

    async def read(m: RunMetrics, deadline: float) -> FetchResult:
        if api is None:
            raise RuntimeError("client API absent")
        # 3. lecture, bornée par l'échéance (réponses partielles rendues, D27 (3))
        fetch = await run_fetch(api, deadline=deadline)
        stats = api.stats
        for name in HTTP_COUNTERS:
            setattr(m, name, getattr(stats, name))
        m.notes[HTTP_NOTE_REQUESTS_FAILED] = stats.requests_failed
        return fetch

    return await _run_pass(
        storage, read, process_fetch, archive_dir, trigger=trigger, now=now, monotonic=monotonic,
        env=env, secrets=secrets, pre_fatal=pre_fatal,
    )


async def _run_pass(
    storage: Storage,
    read: Reader,
    process: Processor,
    archive_dir: Path | None,
    *,
    trigger: str,
    now: Callable[[], datetime],
    monotonic: Callable[[], float],
    env: Mapping[str, str] | None,
    secrets: tuple[str, ...],
    pre_fatal: tuple[str, str] | None = None,
    notes: Mapping[str, Any] | None = None,
    passage_clock: datetime | None = None,
) -> CollectOutcome:
    """Étapes 1 à 10, communes au passage normal et au rejeu (T17).

    `read` remplace l'étape 3 (API, ou archive au rejeu) ; `process` les étapes 4–5
    (`process_fetch`, ou `process_archive`). `archive_dir` à `None` : pas d'archive ni de
    fichier de référence (rejeu). `notes` : entrées ajoutées aux `notes` dès la ligne `running`.
    `passage_clock` (rejeu `--passage-clock`, T60, ARCHITECTURE §5.2) : horloge de la coupure M27,
    `season_purge_cutoff(passage_clock)` au lieu de la coupure effective de la base à l'heure réelle.
    """
    env = os.environ if env is None else env
    t0 = monotonic()
    deadline = t0 + config.RUN_TIMEOUT_MIN * 60
    started_at = now()
    ref_file = archive_dir / ARCHIVE_REF_FILE if archive_dir is not None else None
    if ref_file is not None and ref_file.exists():
        ref_file.unlink()  # jamais l'archive d'un passage précédent
    m = base_metrics(trigger, started_at, env)
    if notes:
        m.notes.update(notes)

    # 1. ligne `running`, avant tout appel
    run_id = storage.begin_run(m)
    m.run_id = run_id
    fatal: str | None = None
    fatal_detail: str | None = None
    warnings: list[str] = []
    retention_warnings: list[str] = []

    def check_deadline(step: str) -> None:
        nonlocal fatal, fatal_detail
        if not fatal and monotonic() >= deadline:
            fatal = FATAL_RUN_TIMEOUT
            fatal_detail = f"RUN_TIMEOUT_MIN dépassé à l'étape {step}"

    try:
        # M22 : état des passages précédents
        lookback = started_at - timedelta(days=config.ROLLING_DAYS)
        previous = [
            r for r in storage.list_runs(lookback, started_at) if r.run_id != run_id and not is_replay(r)
        ]
        calendar = calendar_check(previous, started_at)
        m.notes["calendar"] = calendar
        warnings.extend(calendar_warnings(calendar, bool(previous)))
        # M20, D52 : départ du passage précédent exploité (rejeu : dans la chronologie d'origine)
        replay_origin = _replay_origin(m)
        if replay_origin is None:
            m20_window_from = previous_exploited_start(previous, started_at)
        else:
            since = min(lookback, replay_origin - timedelta(days=config.ROLLING_DAYS))
            m20_window_from = previous_exploited_start(
                storage.list_runs(since, started_at, include_replays=True), replay_origin, replay=True
            )

        guarded = False
        if pre_fatal is not None:
            fatal, fatal_detail = pre_fatal
        else:
            # 2. garde M25, avant toute écriture de données
            m.db_size_bytes = storage.db_size_bytes()
            m.db_size_pct = db_size_pct(m.db_size_bytes)
            guarded = db_size_fails(m.db_size_pct)
            m.notes["db_size_guard"] = guarded
        fetch: FetchResult | None = None
        if pre_fatal is None and not guarded:
            # 3. lecture (API ou archive)
            fetch = await read(m, deadline)
            fatal, fatal_detail = fetch.fatal, fetch.fatal_detail
            check_deadline("lecture")

        if fetch is not None:
            # 4–5. classement des entrées, normalisation, regroupement M11 (étape 1)
            processed = process(fetch, run_id)
            # M27 : observations antérieures à la coupure ni insérées ni fusionnées (comptées)
            # (coupure effective C, garde de gel comprise : season_cutoff.effective_cutoff ;
            # rejeu `--passage-clock` : coupure calendaire de l'époque du passage, §5.2)
            if passage_clock is not None:
                cutoff = config.season_purge_cutoff(passage_clock)
                m.notes[NOTE_PASSAGE_CLOCK] = _iso(cutoff)
            else:
                cutoff = effective_cutoff(storage, started_at).effective
            skipped = skip_before_cutoff(processed, cutoff)
            m.notes["retention_skipped"] = skipped
            origin = _replay_origin(m)
            if skipped and passage_clock is None and origin is not None:
                lost = skipped_by_real_clock(processed, origin, cutoff)
                if lost:
                    m.notes[NOTE_SKIPPED_REAL_CLOCK] = lost
                    retention_warnings.append(real_clock_warning(lost, origin, cutoff))
            # 5. M11 étapes 2–3 : une seule lecture des identifiants candidats, avant toute écriture
            ids = candidate_ids(processed.groups)
            existing = storage.get_battles(ids) if ids else {}
            apply_attachment(processed, attach_groups(processed.groups, existing))
            _apply_fetch(m, fetch, processed)
            if processed.unresolved:
                m.notes["battles_unresolved"] = len(processed.unresolved)
            # 6. écritures (M10, M15, M20, M24)
            rows = sorted(processed.rows.values(), key=lambda r: (r.battle_time, r.battle_id))
            if rows:
                upsert = storage.upsert_battles(rows)
                m.battles_new = upsert.inserted
                m.battles_dup_prev_runs = upsert.already_present
                if processed.merge_conflicts is not None:
                    m.merge_conflicts = processed.merge_conflicts + upsert.merge_conflicts
            if fetch.ranking.readable:
                storage.save_rankings(run_id, fetch.ranking.entries)
                m.players_entered, m.players_left = ranking_rotation(
                    set(fetch.ranking.tags), storage.previous_ranking_tags(run_id)
                )
            known = storage.get_players(fetch.ranking.tags)
            update = update_players(processed.players, known, run_id, m20_window_from)
            m.players_new = update.players_new
            m.players_gap_probable = update.players_gap_probable
            m.missed_battles_est = update.missed_battles_est
            if update.gap_tags:
                m.notes["players_gap_tags"] = update.gap_tags
            if update.states:
                storage.save_players(update.states)
            # 7. M12, sur la fenêtre des combats du passage
            if rows:
                since = min(r.battle_time for r in rows) - timedelta(seconds=config.QUASI_DUP_WINDOW_S)
                m.quasi_duplicates = storage.count_quasi_duplicates(since)
            check_deadline("écriture")
            # 8. archive M16 + référence pour le workflow, taille de la base après l'upsert
            if archive_dir is not None and ref_file is not None:
                name = ARCHIVE_NAME.format(run_id=run_id, stamp=started_at.astimezone(timezone.utc).strftime(_STAMP_FORMAT))
                meta = {
                    "run_id": run_id, "started_at": started_at, "trigger": trigger,
                    "git_sha": m.git_sha, "config_hash": m.config_hash, "gh_run_id": m.gh_run_id,
                    "gh_run_attempt": m.gh_run_attempt, "fatal": fatal,
                    # D35 (2) : compteurs non reconstructibles depuis les manifestes
                    META_HTTP: archived_http(m),
                    META_MERGE_CONFLICTS: processed.merge_conflicts,
                }
                m.archive_bytes = _write_archive(archive_dir / name, meta, fetch, processed)
                m.archive_ref = f"{release_tag_for(started_at)}/{name}"
                ref_file.write_text(m.archive_ref + "\n", encoding="utf-8")
            m.db_size_bytes = storage.db_size_bytes()
            m.db_size_pct = db_size_pct(m.db_size_bytes)
            check_deadline("archive")
    except Exception as exc:  # noqa: BLE001 — le passage doit laisser sa ligne quoi qu'il arrive
        m.notes["internal_error"] = f"{type(exc).__name__}: {exc}"
        if not fatal:
            fatal, fatal_detail = FATAL_INTERNAL, m.notes["internal_error"]

    # 9. statut et ligne finale
    m.finished_at = now()
    m.duration_s = (m.finished_at - started_at).total_seconds()
    check_deadline("fin")
    if fatal:
        m.notes["fatal"] = fatal
        m.notes["fatal_detail"] = fatal_detail
    status, crossed = run_status(m, fatal=fatal)
    m.status = status
    m.notes["thresholds"] = crossed
    if warnings:
        m.notes["calendar_warnings"] = warnings
    m.notes = _scrub(m.notes, secrets)
    storage.finish_run(m)
    return CollectOutcome(m, status, crossed, warnings + retention_warnings)


def write_step_output(env: Mapping[str, str], name: str, value: str) -> None:
    """Sortie d'étape GitHub (`name=value` ajouté au fichier `$GITHUB_OUTPUT`), si défini."""
    path = env.get(_ENV_GITHUB_OUTPUT, "").strip()
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")


def report(outcome: CollectOutcome | SkippedPass, secrets: tuple[str, ...] = ()) -> int:
    """Ligne de synthèse et annotations GitHub (M21). Renvoie le code de sortie."""
    if isinstance(outcome, SkippedPass):
        print(f"tracker.collect: passage arrêté à l'étape 0 ({outcome.notice})")
        cli.gh_notice(outcome.notice)
        return outcome.exit_code
    m = outcome.metrics
    line = (
        f"tracker.collect: run_id={m.run_id} status={outcome.status} players_ok={m.players_ok}"
        f"/{m.players_targeted} players_404={m.players_404} battles_new={m.battles_new}"
        f" battles_dup_prev_runs={m.battles_dup_prev_runs} players_gap_probable={m.players_gap_probable}"
        f" archive_ref={m.archive_ref} duration_s={m.duration_s}"
    )
    print(_scrub(line, secrets))
    if outcome.status == RunStatus.FAILED:
        detail = m.notes.get("fatal_detail") or ""
        cause = m.notes.get("fatal") or "; ".join(c for c in outcome.crossed if not c.startswith("FATAL"))
        cli.gh_error(_scrub(f"passage de collecte failed : {cause} {detail}".strip(), secrets))
    for item in outcome.crossed:
        if not item.startswith("FATAL"):
            cli.gh_warning(_scrub(item, secrets))
    for item in outcome.warnings:
        cli.gh_warning(_scrub(item, secrets))
    return outcome.exit_code


# ---------------------------------------------------------------------------
# Fin du job (D20, M23)
# ---------------------------------------------------------------------------


def finalize_job(
    storage: Storage, gh_run_id: int, gh_run_attempt: int, job_finished_at: datetime
) -> bool:
    """D20 : renseigne `job_finished_at` du passage (`gh_run_id`, `gh_run_attempt`).

    Renvoie `True` si une ligne a été mise à jour, `False` si aucun passage ne correspond.
    `job_finished_at` doit être timezone-aware (UTC).
    """
    if job_finished_at.tzinfo is None:
        raise ValueError("job_finished_at doit être timezone-aware (UTC)")
    return bool(storage.finish_job(gh_run_id, gh_run_attempt, job_finished_at.astimezone(timezone.utc)))


# ---------------------------------------------------------------------------
# Rejeu depuis l'archive (T17, M10, M16, §9.2)
# ---------------------------------------------------------------------------

REPLAY_GLOB = "run-*.jsonl.gz"  # archives d'un dossier (ARCHIVE_NAME)
_REPLAY_PAGE_MISSING = "rejeu : page de classement absente de l'archive"


@dataclass
class ArchivedRun:
    """Contenu d'une archive M16, prêt à rejouer."""

    path: Path
    meta: dict[str, Any]
    started_at: datetime
    pages: list[Any]  # pages brutes du classement, dans l'ordre de lecture
    battles: dict[int, list[tuple[str, Any]]]  # battle_id rattaché → [(observateur, JSON brut)]
    manifests: dict[str, dict[str, Any]]  # tag → manifeste `player`

    @property
    def run_id(self) -> Any:
        return self.meta.get("run_id")


def _parse_utc(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"horodatage illisible : {value!r}")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"horodatage sans fuseau : {value!r}")
    return parsed.astimezone(timezone.utc)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _check_meta_counters(path: Path, meta: Mapping[str, Any]) -> None:
    """D35 (2) : `meta.http` et `meta.merge_conflicts_intra_run`, facultatifs (archives
    antérieures), doivent être des entiers ≥ 0 s'ils sont présents."""
    if META_HTTP in meta:
        http = meta[META_HTTP]
        if not isinstance(http, dict):
            raise ValueError(f"{path.name} : `meta.{META_HTTP}` n'est pas un objet")
        for name in HTTP_COUNTERS:
            if name in http and not _is_count(http[name]):
                raise ValueError(f"{path.name} : `meta.{META_HTTP}.{name}` invalide : {http[name]!r}")
        failed = http.get(HTTP_NOTE_REQUESTS_FAILED)
        if failed is not None and not _is_count(failed):
            raise ValueError(f"{path.name} : `meta.{META_HTTP}.{HTTP_NOTE_REQUESTS_FAILED}` invalide")
    if META_MERGE_CONFLICTS in meta and not _is_count(meta[META_MERGE_CONFLICTS]):
        raise ValueError(f"{path.name} : `meta.{META_MERGE_CONFLICTS}` invalide")


def apply_archived_counters(m: RunMetrics, meta: Mapping[str, Any]) -> list[str]:
    """Rejeu (D35 (2), M16) : colonnes HTTP et `notes.requests_failed` relues dans `meta.http`.
    Champ absent (archive antérieure à D35) : colonne et `requests_failed` à `null`, jamais 0
    (non mesurés, D45 (2)). Renvoie les champs absents (pour la note `replay_meta_missing`)."""
    http = meta.get(META_HTTP)
    http = http if isinstance(http, Mapping) else {}
    missing: list[str] = []
    for name in HTTP_COUNTERS:
        if name in http:
            setattr(m, name, int(http[name]))
        else:
            setattr(m, name, None)
            missing.append(f"{META_HTTP}.{name}")
    if HTTP_NOTE_REQUESTS_FAILED in http:
        m.notes[HTTP_NOTE_REQUESTS_FAILED] = http[HTTP_NOTE_REQUESTS_FAILED]
    else:
        m.notes[HTTP_NOTE_REQUESTS_FAILED] = None
        missing.append(f"{META_HTTP}.{HTTP_NOTE_REQUESTS_FAILED}")
    return missing


def _add_source(
    sources: dict[int, list[tuple[str, Any]]], battle_id: int, observer: str, entry: Any
) -> None:
    """JSON d'un combat (M16 : un ou deux côtés), un seul par observateur."""
    known = sources.setdefault(battle_id, [])
    if all(seen != observer for seen, _ in known):
        known.append((observer, entry))


def load_archive(path: str | Path) -> ArchivedRun:
    """Lit une archive de passage (M16). Lève `ValueError` si elle n'est pas rejouable."""
    path = Path(path)
    records = iter(read_archive(path))
    meta = next(records, None)
    if meta is None or meta.get("kind") != "meta":
        raise ValueError(f"{path.name} : premier enregistrement `meta` attendu")
    meta = {k: v for k, v in meta.items() if k != "kind"}
    if "run_id" not in meta:
        raise ValueError(f"{path.name} : `meta.run_id` absent")
    _check_meta_counters(path, meta)
    run = ArchivedRun(path, meta, _parse_utc(meta.get("started_at")), [], {}, {})
    pages: list[tuple[int, Any]] = []
    for record in records:
        kind = record["kind"]
        if kind == "ranking_page":
            pages.append((int(record["page"]), record["body"]))
        elif kind == "battle":
            _add_source(run.battles, int(record["battle_id"]), str(record["observer"]), record["body"])
        elif kind == "player":
            for name in ("tag", "outcome", "battle_ids"):
                if name not in record:
                    raise ValueError(f"{path.name} : manifeste sans `{name}`")
            run.manifests.setdefault(record["tag"], record)
        elif kind == "battlelog":
            raise ValueError(f"{path.name} : archive J0 (logs complets), non rejouable ici")
        else:
            raise ValueError(f"{path.name} : enregistrement `{kind}` inattendu")
    run.pages = [body for _, body in sorted(pages, key=lambda item: item[0])]
    return run


def find_archives(paths: Iterable[str | Path]) -> list[ArchivedRun]:
    """Archives à rejouer (fichiers, ou dossiers → `REPLAY_GLOB`), dans l'ordre chronologique
    (`meta.started_at`, puis `run_id` d'origine)."""
    files: list[Path] = []
    for item in paths:
        path = Path(item)
        if path.is_dir():
            files.extend(sorted(path.glob(REPLAY_GLOB)))
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(f"archive introuvable : {path}")
    runs = [load_archive(f) for f in dict.fromkeys(files)]
    return sorted(runs, key=lambda r: (r.started_at, str(r.run_id)))


class _ArchivedRankingApi:
    """Sert les pages archivées à `fetch.fetch_ranking` (même lecture qu'au passage d'origine).

    Une page demandée au-delà de l'archive est une page que le passage d'origine n'a pas pu
    lire (classement illisible) : réponse en échec, donc `readable = False` comme à l'origine.
    """

    def __init__(self, pages: list[Any]) -> None:
        self._pages = list(pages)
        self._next = 0

    async def get_ranking_page(self, limit: int, after: str | None = None) -> ApiResult:
        if self._next >= len(self._pages):
            return ApiResult(CallOutcome.ERROR, None, error=_REPLAY_PAGE_MISSING)
        page = self._pages[self._next]
        self._next += 1
        return ApiResult(CallOutcome.OK, 200, payload=page)


async def replay_fetch(run: ArchivedRun) -> FetchResult:
    """Étape 3 du rejeu : classement relu depuis les pages, réponses des battlelogs depuis les
    manifestes (statut seulement : le MVP n'archive pas les logs complets, M16)."""
    ranking = RankingResult(entries=[], raw_pages=[], readable=True)
    await fetch_ranking(_ArchivedRankingApi(run.pages), ranking)  # type: ignore[arg-type]
    result = FetchResult(ranking)
    for tag in ranking.tags:
        manifest = run.manifests.get(tag)
        if manifest is None or manifest["outcome"] == NOT_FETCHED:
            continue
        result.battlelogs[tag] = ApiResult(CallOutcome(manifest["outcome"]), manifest.get("status"))
    fatal = run.meta.get("fatal")
    if fatal:
        result.fatal = str(fatal)
        result.fatal_detail = f"rejeu : cause d'origine du passage {run.run_id}"
    return result


def _manifest_times(manifest: Mapping[str, Any]) -> list[datetime]:
    """`battleTime` équivalents pour M20 : `times_n` valeurs de `t_old` à `t_new` (la règle et
    l'estimation ne dépendent que de n, du minimum et du maximum)."""
    count = int(manifest.get("times_n") or 0)
    if count <= 0 or manifest.get("t_old") is None or manifest.get("t_new") is None:
        return []
    t_old, t_new = _parse_utc(manifest["t_old"]), _parse_utc(manifest["t_new"])
    return [t_old] + [t_new] * (count - 1)


def _observed(stored: BattleRow, tag: str, battle_ranks: Mapping[str, int], run_id: int) -> BattleRow:
    """Combat déjà en base sans JSON dans les archives rejouées : ligne d'observation telle que
    `normalize_battle` la donnerait (seen_by_* de l'observateur, rangs du passage)."""
    return replace(
        stored,
        seen_by_a=tag == stored.tag_a,
        seen_by_b=tag == stored.tag_b,
        rank_a=battle_ranks.get(stored.tag_a),
        rank_b=battle_ranks.get(stored.tag_b),
        first_run_id=run_id,
    )


def _pick_source(
    sources: list[tuple[str, Any]], tag: str, battle_id: int, battle_ranks: Mapping[str, int], run_id: int
) -> tuple[BattleRow, tuple[str, Any]] | None:
    """JSON archivé d'une observation du joueur `tag` rattachée à `battle_id` (M11, M16) : celui de
    ce joueur s'il a été archivé (contenu différent de l'ancre), sinon celui de l'ancre (même
    contenu, ou observation d'un passage ultérieur), renormalisé avec `tag` pour observateur."""
    rows = [(normalize_battle(entry, tag, battle_ranks, run_id, ranks_normalized=True), (observer, entry))
            for observer, entry in sources]
    if not rows:
        return None
    own = next((item for item in rows if item[1][0] == tag), None)
    anchor = next((item for item in rows if item[0].battle_id == battle_id), None)
    return own or anchor or rows[0]


def process_archive(
    fetch: FetchResult,
    manifests: Mapping[str, Mapping[str, Any]],
    raw: Mapping[int, list[tuple[str, Any]]],
    stored: Mapping[int, BattleRow],
    run_id: int,
) -> Processed:
    """Étapes 4–5 du rejeu (pur) : mêmes observations que `process_fetch` au passage d'origine, à
    partir des manifestes. Chaque `battle_id` (rattaché, M11) d'un manifeste est renormalisé
    depuis son JSON archivé (`raw`, toutes archives rejouées, `_pick_source`), avec le joueur du
    manifeste pour observateur ; à défaut depuis la ligne en base (`stored`), sinon compté sans
    être écrit. Le regroupement et le rattachement M11 refont ensuite le même chemin."""
    ranks, battle_ranks = _run_ranks(fetch)
    out = Processed()
    valid_rejections = {str(r) for r in Rejection}
    reach = 2 * config.DEDUP_TIME_TOLERANCE_S  # écart maximal observation ↔ ligne rattachée
    for tag in fetch.ranking.tags:
        response = fetch.battlelogs.get(tag)
        if response is None:
            out.players.append(PlayerRead(tag, ranks.get(tag), NOT_FETCHED))
            continue
        read = PlayerRead(tag, ranks.get(tag), str(response.outcome), response.status_code)
        out.players.append(read)
        if response.outcome != CallOutcome.OK:
            continue
        manifest = manifests[tag]
        read.n = int(manifest.get("entries") or 0)
        out.entries_seen += read.n
        if log_is_full(read.n):
            out.players_log_full += 1
        read.times = _manifest_times(manifest)
        for reason, count in (manifest.get("rejected") or {}).items():
            if reason not in valid_rejections:
                raise ValueError(f"manifeste {tag} : motif de rejet inconnu {reason!r}")
            read.rejected[reason] += int(count)
            setattr(out, reason, getattr(out, reason) + int(count))
        for kind, count in (manifest.get("ignored_types") or {}).items():
            read.ignored_types[kind] += int(count)
            out.other_mode_types[kind] += int(count)
        for battle_id in manifest["battle_ids"]:
            picked = _pick_source(raw.get(battle_id) or [], tag, battle_id, battle_ranks, run_id)
            row: BattleRow | None = None
            source: tuple[str, Any] | None = None
            if picked is not None:
                row, source = picked
                if battle_id not in _shifted_ids(row, [row.battle_time], reach):
                    raise ValueError(f"archive : battle_id {battle_id} ne correspond pas à son JSON")
            elif battle_id in stored:
                row = _observed(stored[battle_id], tag, battle_ranks, run_id)
            _record_retained(out, read, row.battle_id if row is not None else battle_id, row, source)
    out.groups = group_observations(out.observations)
    return out


async def run_replay(
    storage: Storage,
    run: ArchivedRun,
    raw_cache: dict[int, list[tuple[str, Any]]] | None = None,
    *,
    now: Callable[[], datetime] | None = None,
    monotonic: Callable[[], float] = time.monotonic,
    env: Mapping[str, str] | None = None,
    secrets: tuple[str, ...] = (),
    passage_clock: bool = False,
) -> CollectOutcome:
    """Rejoue une archive comme un passage `manual` (aucun appel API, pas de nouvelle archive).

    `raw_cache` : JSON des combats des archives déjà rejouées dans la même session, complété
    par celle-ci (un combat n'est archivé qu'au passage qui le crée, M16). La ligne de
    passage porte `notes.replay_of` (run_id, horodatage, déclencheur et archive d'origine).
    `passage_clock` (T60) : coupure M27 de l'époque du passage (`meta.started_at`) ; la ligne
    `collection_runs` garde l'heure réelle.
    """
    cache = {} if raw_cache is None else raw_cache
    for battle_id, sources in run.battles.items():
        for observer, entry in sources:
            _add_source(cache, battle_id, observer, entry)

    missing: list[str] = []

    async def read(m: RunMetrics, deadline: float) -> FetchResult:
        missing.extend(apply_archived_counters(m, run.meta))
        if META_MERGE_CONFLICTS not in run.meta:
            missing.append(META_MERGE_CONFLICTS)
        if missing:
            m.notes[REPLAY_META_MISSING] = list(missing)
        return await replay_fetch(run)

    def process(fetch: FetchResult, run_id: int) -> Processed:
        wanted = {
            bid for manifest in run.manifests.values() for bid in manifest["battle_ids"]
            if bid not in cache
        }
        stored = storage.get_battles(wanted) if wanted else {}
        out = process_archive(fetch, run.manifests, cache, stored, run_id)
        if META_MERGE_CONFLICTS in run.meta:
            out.meta_merge_conflicts = int(run.meta[META_MERGE_CONFLICTS])
        else:
            out.meta_merge_conflicts_missing = True  # D45 (2) : `merge_conflicts` à null
        return out

    replay_of = {
        "run_id": run.run_id,
        "started_at": _iso(run.started_at),
        "trigger": run.meta.get("trigger"),
        "archive": run.path.name,
        "git_sha": run.meta.get("git_sha"),
        "config_hash": run.meta.get("config_hash"),
        "config_hash_matches": run.meta.get("config_hash") == config.config_hash(),
    }
    return await _run_pass(
        storage, read, process, None, trigger="manual", now=now or _utcnow, monotonic=monotonic,
        env=env, secrets=secrets, notes={REPLAY_NOTE_KEY: replay_of},
        passage_clock=run.started_at if passage_clock else None,
    )


_FAR_PAST = datetime(1970, 1, 1, tzinfo=timezone.utc)
_FAR_FUTURE = datetime(9999, 1, 1, tzinfo=timezone.utc)


def _replay_main(args: Any, env: Mapping[str, str], secrets: tuple[str, ...]) -> int:
    passage_clock = bool(getattr(args, "passage_clock", False))
    if passage_clock and args.storage == "postgres":
        # D143 (1) : reconstruction sur une base vide seulement, jamais la base de production
        cli.gh_error("tracker.collect --replay --passage-clock : refusé avec --storage postgres "
                     "(reconstruction sur un stockage fichiers vide seulement)")
        return 1
    try:
        runs = find_archives(args.replay)
    except Exception as exc:  # noqa: BLE001 — archive illisible : rien n'est écrit
        cli.gh_error(_scrub(f"tracker.collect --replay : archive illisible ({type(exc).__name__}: {exc})", secrets))
        return 1
    if not runs:
        cli.gh_error("tracker.collect --replay : aucune archive à rejouer")
        return 1
    try:
        storage = _open(args.storage, args.data_dir)
    except Exception as exc:  # noqa: BLE001
        cli.gh_error(_scrub(f"tracker.collect : stockage impossible à ouvrir ({type(exc).__name__}: {exc})", secrets))
        return 1
    codes: list[int] = []
    try:
        if passage_clock and storage.list_runs(_FAR_PAST, _FAR_FUTURE, include_replays=True):
            cli.gh_error("tracker.collect --replay --passage-clock : le stockage n'est pas vide "
                         "(reconstruction sur une base vide seulement)")
            return 1
        cache: dict[int, list[tuple[str, Any]]] = {}
        for run in runs:
            outcome = asyncio.run(run_replay(storage, run, cache, env=env, secrets=secrets,
                                             passage_clock=passage_clock))
            print(f"tracker.collect --replay: {run.path.name} (run_id d'origine {run.run_id})"
                  f" → run_id={outcome.metrics.run_id}")
            codes.append(report(outcome, secrets))
    except Exception as exc:  # noqa: BLE001
        cli.gh_error(_scrub(f"tracker.collect --replay : rejeu impossible ({type(exc).__name__}: {exc})", secrets))
        return 1
    finally:
        try:
            storage.close()
        except Exception:  # noqa: BLE001
            pass
    return max(codes)


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------


def _make_client(token: str, transport: Any) -> ApiClient:
    """Client de production (point d'injection des tests : horloge simulée)."""
    return ApiClient(token, transport=transport)


def _open(kind: str, data_dir: str | None) -> Storage:
    return open_storage(kind, data_dir)


def _run_main(args: Any, env: Mapping[str, str], secrets: tuple[str, ...]) -> int:
    try:
        storage = _open(args.storage, args.data_dir)
    except Exception as exc:  # noqa: BLE001
        cli.gh_error(_scrub(f"tracker.collect : stockage impossible à ouvrir ({type(exc).__name__}: {exc})", secrets))
        return 1
    try:
        pre_fatal: tuple[str, str] | None = None
        token, transport = "", None
        if args.offline:
            from tracker.fake_api import fixture_transport

            token = env.get(config.ENV_API_TOKEN, "").strip() or _OFFLINE_TOKEN
            transport = fixture_transport(args.offline)
        else:
            token = env.get(config.ENV_API_TOKEN, "").strip()
            if not token:
                pre_fatal = (FATAL_NO_TOKEN, f"variable d'environnement {config.ENV_API_TOKEN} absente")

        async def go() -> CollectOutcome | SkippedPass:
            kwargs = dict(trigger=args.trigger, env=env, secrets=secrets, pre_fatal=pre_fatal)
            if pre_fatal is not None:
                return await run_collect(None, storage, args.archive_dir, **kwargs)
            async with _make_client(token, transport) as api:
                return await run_collect(api, storage, args.archive_dir, **kwargs)

        outcome = asyncio.run(go())
    except Exception as exc:  # noqa: BLE001 — ligne impossible à écrire : aucune trace d'exception
        cli.gh_error(_scrub(f"tracker.collect : passage impossible ({type(exc).__name__}: {exc})", secrets))
        return 1
    finally:
        try:
            storage.close()
        except Exception:  # noqa: BLE001
            pass
    # D45 (3) : les étapes suivantes du workflow sont sautées si `skipped == 'true'`
    write_step_output(env, OUTPUT_SKIPPED, "true" if isinstance(outcome, SkippedPass) else "false")
    return report(outcome, secrets)


def _finalize_main(args: Any, secrets: tuple[str, ...]) -> int:
    try:
        storage = _open(args.storage, args.data_dir)
        try:
            updated = finalize_job(storage, args.gh_run_id, args.gh_run_attempt, _utcnow())
        finally:
            storage.close()
    except Exception as exc:  # noqa: BLE001
        cli.gh_error(_scrub(f"tracker.collect --finalize-job : échec ({type(exc).__name__}: {exc})", secrets))
        return 1
    ids = f"gh_run_id={args.gh_run_id} gh_run_attempt={args.gh_run_attempt}"
    if not updated:
        cli.gh_warning(f"--finalize-job : aucun passage pour {ids} (job arrêté avant begin_run ?)")
        return 0
    print(f"tracker.collect: job_finished_at écrit pour {ids}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.collect", "Passage de collecte MVP.")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--archive-dir", default="out", help="où écrire l'archive du passage")
    parser.add_argument("--offline", help="répertoire de fixtures (transport simulé, aucun réseau)")
    parser.add_argument("--trigger", choices=["schedule", "manual"], default="manual")
    parser.add_argument(
        "--replay", nargs="+", metavar="ARCHIVE",
        help="archive(s) jsonl.gz ou dossier(s) à rejouer dans l'ordre chronologique (aucun appel API, T17)",
    )
    parser.add_argument(
        "--passage-clock", action="store_true",
        help="avec --replay, sur un stockage fichiers vide : coupure M27 de l'époque de chaque passage "
             "(meta.started_at) au lieu de l'heure réelle (T60) ; refusé avec --storage postgres",
    )
    parser.add_argument(
        "--finalize-job",
        action="store_true",
        help="étape finale du workflow : écrit job_finished_at (D20), aucun appel API",
    )
    parser.add_argument("--gh-run-id", type=int, default=_env_int(_ENV_GH_RUN_ID))
    parser.add_argument("--gh-run-attempt", type=int, default=_env_int(_ENV_GH_RUN_ATTEMPT))
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    if args.passage_clock and not args.replay:
        parser.error("--passage-clock exige --replay")
    env = dict(os.environ)
    secrets = secrets_from_env(env)
    if args.finalize_job:
        if args.gh_run_id is None or args.gh_run_attempt is None:
            parser.error("--finalize-job exige --gh-run-id et --gh-run-attempt (ou GH_RUN_ID / GH_RUN_ATTEMPT)")
        return _finalize_main(args, secrets)
    if args.gh_run_id is not None:
        env[_ENV_GH_RUN_ID] = str(args.gh_run_id)
    if args.gh_run_attempt is not None:
        env[_ENV_GH_RUN_ATTEMPT] = str(args.gh_run_attempt)
    if args.replay:
        return _replay_main(args, env, secrets)
    return _run_main(args, env, secrets)


if __name__ == "__main__":
    raise SystemExit(main())
