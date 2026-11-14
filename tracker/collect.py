"""Collecte MVP : `python -m tracker.collect` (M1–M5, M7–M12, M15–M21, M24, M25).

Étapes d'un passage (ARCHITECTURE §3) :
 1. ligne `running` dans `collection_runs` (avant tout appel) ; anciennes `running` → `abandoned`
 2. garde quota M25 : au-dessus de `DB_SIZE_FAIL_RATIO` → `failed` avant écriture
 3. `fetch.run_fetch` (échéance dérivée de `RUN_TIMEOUT_MIN`) : classement puis battlelogs
    (403 / coupe-circuit / échéance → `failed`, réponses partielles gardées)
 4. pour chaque log : `normalize.classify_entry` → compteurs ; `normalize_battle` → lignes
 5. dédup intra-passage en mémoire (fusion seen_by_*, M10/M19)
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
compteurs HTTP à 0, `requests_failed` et conflits intra-passage non relus, champs absents listés
dans `notes.replay_meta_missing`. Les lignes de rejeu sont ignorées par M22 et M26 (D35 (1)).

`--finalize-job` (D20, M23) : appelé par l'étape finale `if: always()` du workflow, n'appelle pas
l'API. Écrit `collection_runs.job_finished_at` sur la ligne du passage identifiée par
(`gh_run_id`, `gh_run_attempt`). Sans ligne correspondante (job tombé avant `begin_run`) :
`::warning::` et code 0, pour ne pas masquer l'échec d'origine.

Secrets : `CR_API_TOKEN`, `SUPABASE_DB_URL` et son mot de passe sont retirés de tout texte
affiché ou écrit dans `notes` (`_scrub`). Aucune trace d'exception n'est imprimée.

Implémenté : T15, T17 (rejeu).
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
    cron_delay_s,
    cron_slots,
    db_size_fails,
    db_size_pct,
    distribution,
    last_cron_slot,
    log_is_full,
    missed_battles_for_player,
    ranking_rotation,
    run_status,
)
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

# Statut d'un joueur classé dont le battlelog n'a pas été demandé (arrêt fatal en cours de route).
NOT_FETCHED = "not_fetched"
# Statuts qui ferment un écart de calendrier (M22, D26 (4)).
_SUCCESSFUL = (RunStatus.OK, RunStatus.DEGRADED)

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
class Processed:
    """Résultat de `process_fetch` : lignes dédupliquées et compteurs du passage."""

    rows: dict[int, BattleRow] = field(default_factory=dict)  # battle_id → ligne fusionnée
    raw: dict[int, tuple[str, Any]] = field(default_factory=dict)  # battle_id → (observateur, entrée)
    players: list[PlayerRead] = field(default_factory=list)  # un par tag classé, ordre des rangs
    entries_seen: int = 0
    rejected_other_mode: int = 0
    rejected_not_1v1: int = 0
    rejected_malformed: int = 0
    retained_seen: int = 0
    battles_dup_intra_run: int = 0
    cross_seen: int = 0
    merge_conflicts: int = 0  # intra-passage
    players_log_full: int = 0
    battlelogs_not_list: int = 0
    other_mode_types: Counter[str] = field(default_factory=Counter)
    unresolved: set[int] = field(default_factory=set)  # rejeu : battle_id sans JSON ni ligne en base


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


def _record_retained(
    out: Processed, read: PlayerRead, battle_id: int, row: BattleRow | None,
    raw: tuple[str, Any] | None,
) -> None:
    """Une entrée retenue du log de `read` : compteurs M19 et dédup intra-passage (M10).

    `row` vaut `None` seulement au rejeu, pour un combat dont l'archive ne donne pas le JSON
    (vu à un passage antérieur non rejoué et absent de la base) : il est compté, pas écrit.
    """
    out.retained_seen += 1
    read.battle_ids.append(battle_id)
    kept = out.rows.get(battle_id)
    if kept is None and battle_id not in out.unresolved:
        if row is None:
            out.unresolved.add(battle_id)
            return
        out.rows[battle_id] = row
        if raw is not None:
            out.raw[battle_id] = raw
        return
    out.battles_dup_intra_run += 1
    if kept is not None and row is not None and _merge(kept, row):
        out.merge_conflicts += 1


def _count_cross_seen(out: Processed) -> None:
    out.cross_seen = sum(1 for row in out.rows.values() if row.seen_by_a and row.seen_by_b)


def process_fetch(fetch: FetchResult, run_id: int | None) -> Processed:
    """Réponses du passage → lignes `battles` dédupliquées, manifestes et compteurs (pur)."""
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
    _count_cross_seen(out)
    return out


@dataclass
class PlayerUpdate:
    """M20 / M24 : états `players` à écrire et compteurs du passage."""

    states: list[PlayerState]
    players_new: int = 0
    players_gap_probable: int = 0
    missed_battles_est: float = 0.0
    gap_tags: list[str] = field(default_factory=list)


def update_players(
    reads: Iterable[PlayerRead], known: Mapping[str, PlayerState], run_id: int
) -> PlayerUpdate:
    """M20 (pur) : trous probables et combats manqués, puis nouvel état de chaque joueur.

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
            gap, missed = missed_battles_for_player(state.last_battle_time_seen, read.times, read.retained)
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
    depuis le dernier passage `ok`/`degraded`.

    `previous` : passages antérieurs (tout statut, tout déclencheur) des `ROLLING_DAYS` derniers
    jours. Un créneau est manqué si aucun passage n'a démarré dans
    `[créneau, créneau + COLLECT_SLOT_TOLERANCE_MIN]` et que cette fenêtre est close. Sans
    passage antérieur (début de service), rien n'est compté. L'agrégat quotidien (M26) reste
    la référence ; ces valeurs servent au signalement immédiat (`::warning::`). Les lignes de
    rejeu (`notes.replay_of`) sont ignorées : un rejeu n'honore aucun créneau (D35 (1)).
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
    day, missed = last_prev.astimezone(timezone.utc).date(), 0
    while day <= started_at.astimezone(timezone.utc).date():
        for slot in cron_slots(day):
            if last_prev < slot and slot + tolerance <= started_at:
                if not any(slot <= t <= slot + tolerance for t in starts):
                    missed += 1
        day += timedelta(days=1)
    info["slots_missed_since_prev"] = missed
    successes = [r.started_at for r in runs if r.status in _SUCCESSFUL and r.started_at is not None]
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


def _write_archive(
    path: Path, meta: dict[str, Any], fetch: FetchResult, processed: Processed, new_ids: set[int]
) -> int:
    """M16 : pages de classement, JSON brut des combats retenus **nouveaux**, manifeste par joueur."""
    with ArchiveWriter(path) as writer:
        writer.write("meta", **meta)
        for number, page in enumerate(fetch.ranking.raw_pages, start=1):
            writer.write("ranking_page", page=number, body=page)
        for battle_id, (observer, entry) in processed.raw.items():
            if battle_id in new_ids:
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
    now: Callable[[], datetime] = _utcnow,
    monotonic: Callable[[], float] = time.monotonic,
    env: Mapping[str, str] | None = None,
    secrets: tuple[str, ...] = (),
    pre_fatal: tuple[str, str] | None = None,
) -> CollectOutcome:
    """Un passage de collecte (étapes 1 à 10). `api` doit être ouvert (`async with`).

    `pre_fatal` = (cause, détail) : échec connu avant tout appel (jeton absent) ; la ligne est
    quand même écrite, `failed` (`api` peut alors valoir `None`). `now` (UTC) et `monotonic`
    (échéance, même horloge que `run_fetch`) sont injectables. Lève seulement si la ligne
    `running` ne peut pas être écrite ou finalisée (stockage injoignable) ; toute autre erreur
    donne un passage `failed` (`internal_error`).
    """
    archive_dir = Path(archive_dir)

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
) -> CollectOutcome:
    """Étapes 1 à 10, communes au passage normal et au rejeu (T17).

    `read` remplace l'étape 3 (API, ou archive au rejeu) ; `process` les étapes 4–5
    (`process_fetch`, ou `process_archive`). `archive_dir` à `None` : pas d'archive ni de
    fichier de référence (rejeu). `notes` : entrées ajoutées aux `notes` dès la ligne `running`.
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
            # 4–5. classement des entrées, normalisation, dédup intra-passage
            processed = process(fetch, run_id)
            _apply_fetch(m, fetch, processed)
            if processed.unresolved:
                m.notes["battles_unresolved"] = len(processed.unresolved)
            # 6. écritures (M10, M15, M20, M24)
            rows = sorted(processed.rows.values(), key=lambda r: (r.battle_time, r.battle_id))
            already = set(storage.get_battles(processed.rows)) if rows else set()
            new_ids = set(processed.rows) - already
            if rows:
                upsert = storage.upsert_battles(rows)
                m.battles_new = upsert.inserted
                m.battles_dup_prev_runs = upsert.already_present
                m.merge_conflicts = processed.merge_conflicts + upsert.merge_conflicts
            if fetch.ranking.readable:
                storage.save_rankings(run_id, fetch.ranking.entries)
                m.players_entered, m.players_left = ranking_rotation(
                    set(fetch.ranking.tags), storage.previous_ranking_tags(run_id)
                )
            known = storage.get_players(fetch.ranking.tags)
            update = update_players(processed.players, known, run_id)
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
                m.archive_bytes = _write_archive(archive_dir / name, meta, fetch, processed, new_ids)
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
    return CollectOutcome(m, status, crossed, warnings)


def report(outcome: CollectOutcome, secrets: tuple[str, ...] = ()) -> int:
    """Ligne de synthèse et annotations GitHub (M21). Renvoie le code de sortie."""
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
    battles: dict[int, tuple[str, Any]]  # battle_id → (observateur, JSON brut)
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
    Champ absent (archive antérieure à D35) : colonne à 0, `requests_failed` à `null`. Renvoie
    les champs absents (pour la note `replay_meta_missing`)."""
    http = meta.get(META_HTTP)
    http = http if isinstance(http, Mapping) else {}
    missing: list[str] = []
    for name in HTTP_COUNTERS:
        if name in http:
            setattr(m, name, int(http[name]))
        else:
            setattr(m, name, 0)
            missing.append(f"{META_HTTP}.{name}")
    if HTTP_NOTE_REQUESTS_FAILED in http:
        m.notes[HTTP_NOTE_REQUESTS_FAILED] = http[HTTP_NOTE_REQUESTS_FAILED]
    else:
        m.notes[HTTP_NOTE_REQUESTS_FAILED] = None
        missing.append(f"{META_HTTP}.{HTTP_NOTE_REQUESTS_FAILED}")
    return missing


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
            run.battles.setdefault(int(record["battle_id"]), (str(record["observer"]), record["body"]))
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


def process_archive(
    fetch: FetchResult,
    manifests: Mapping[str, Mapping[str, Any]],
    raw: Mapping[int, tuple[str, Any]],
    stored: Mapping[int, BattleRow],
    run_id: int,
) -> Processed:
    """Étapes 4–5 du rejeu (pur) : mêmes lignes et compteurs que `process_fetch` au passage
    d'origine, à partir des manifestes. Chaque `battle_id` d'un manifeste est renormalisé depuis
    son JSON archivé (`raw`, toutes archives rejouées), avec le joueur du manifeste pour
    observateur ; à défaut depuis la ligne en base (`stored`), sinon compté sans être écrit."""
    ranks, battle_ranks = _run_ranks(fetch)
    out = Processed()
    valid_rejections = {str(r) for r in Rejection}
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
            source = raw.get(battle_id)
            row: BattleRow | None = None
            if source is not None:
                row = normalize_battle(source[1], tag, battle_ranks, run_id, ranks_normalized=True)
                if row.battle_id != battle_id:
                    raise ValueError(f"archive : battle_id {battle_id} ne correspond pas à son JSON")
            elif battle_id in stored:
                row = _observed(stored[battle_id], tag, battle_ranks, run_id)
            _record_retained(out, read, battle_id, row, source)
    _count_cross_seen(out)
    return out


async def run_replay(
    storage: Storage,
    run: ArchivedRun,
    raw_cache: dict[int, tuple[str, Any]] | None = None,
    *,
    now: Callable[[], datetime] = _utcnow,
    monotonic: Callable[[], float] = time.monotonic,
    env: Mapping[str, str] | None = None,
    secrets: tuple[str, ...] = (),
) -> CollectOutcome:
    """Rejoue une archive comme un passage `manual` (aucun appel API, pas de nouvelle archive).

    `raw_cache` : JSON des combats des archives déjà rejouées dans la même session, complété
    par celle-ci (un combat n'est archivé qu'à sa première observation, M16). La ligne de
    passage porte `notes.replay_of` (run_id, horodatage, déclencheur et archive d'origine).
    """
    cache = {} if raw_cache is None else raw_cache
    for battle_id, source in run.battles.items():
        cache.setdefault(battle_id, source)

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
            # seule la 1re version d'un combat est archivée : le conflit d'origine vient du meta
            out.merge_conflicts = int(run.meta[META_MERGE_CONFLICTS])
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
        storage, read, process, None, trigger="manual", now=now, monotonic=monotonic,
        env=env, secrets=secrets, notes={REPLAY_NOTE_KEY: replay_of},
    )


def _replay_main(args: Any, env: Mapping[str, str], secrets: tuple[str, ...]) -> int:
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
        cache: dict[int, tuple[str, Any]] = {}
        for run in runs:
            outcome = asyncio.run(run_replay(storage, run, cache, env=env, secrets=secrets))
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

        async def go() -> CollectOutcome:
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
