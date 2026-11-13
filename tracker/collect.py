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
transport simulé (aucun réseau). `--replay ARCHIVE` : T17.

`--finalize-job` (D20, M23) : appelé par l'étape finale `if: always()` du workflow, n'appelle pas
l'API. Écrit `collection_runs.job_finished_at` sur la ligne du passage identifiée par
(`gh_run_id`, `gh_run_attempt`). Sans ligne correspondante (job tombé avant `begin_run`) :
`::warning::` et code 0, pour ne pas masquer l'échec d'origine.

Secrets : `CR_API_TOKEN`, `SUPABASE_DB_URL` et son mot de passe sont retirés de tout texte
affiché ou écrit dans `notes` (`_scrub`). Aucune trace d'exception n'est imprimée.

Implémenté : T15. À implémenter : T17 (rejeu).
"""

from __future__ import annotations

import asyncio
import os
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from tracker import cli, config
from tracker.api import ApiClient
from tracker.archive import ArchiveWriter, release_tag_for
from tracker.fetch import FATAL_RUN_TIMEOUT, FetchResult, run_fetch
from tracker.models import BattleRow, CallOutcome, PlayerState, RunMetrics, RunStatus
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


def process_fetch(fetch: FetchResult, run_id: int | None) -> Processed:
    """Réponses du passage → lignes `battles` dédupliquées, manifestes et compteurs (pur)."""
    ranks: dict[str, int] = {}
    for item in fetch.ranking.entries:
        ranks.setdefault(item.tag, item.rank)
    battle_ranks = normalize_ranks(ranks)  # une seule fois par passage (D32 (6))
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
            out.retained_seen += 1
            read.battle_ids.append(row.battle_id)
            kept = out.rows.get(row.battle_id)
            if kept is None:
                out.rows[row.battle_id] = row
                out.raw[row.battle_id] = (tag, entry)
            else:
                out.battles_dup_intra_run += 1
                if _merge(kept, row):
                    out.merge_conflicts += 1
    out.cross_seen = sum(1 for row in out.rows.values() if row.seen_by_a and row.seen_by_b)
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
    la référence ; ces valeurs servent au signalement immédiat (`::warning::`).
    """
    runs = [r for r in previous if r.started_at is not None and r.started_at < started_at]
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
    env = os.environ if env is None else env
    archive_dir = Path(archive_dir)
    t0 = monotonic()
    deadline = t0 + config.RUN_TIMEOUT_MIN * 60
    started_at = now()
    ref_file = archive_dir / ARCHIVE_REF_FILE
    if ref_file.exists():
        ref_file.unlink()  # jamais l'archive d'un passage précédent
    m = base_metrics(trigger, started_at, env)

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
        previous = [r for r in storage.list_runs(lookback, started_at) if r.run_id != run_id]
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
            if api is None:
                raise RuntimeError("client API absent")
            # 3. lecture, bornée par l'échéance (réponses partielles rendues, D27 (3))
            fetch = await run_fetch(api, deadline=deadline)
            fatal, fatal_detail = fetch.fatal, fetch.fatal_detail
            stats = api.stats
            m.requests_total = stats.requests_total
            m.http_attempts = stats.http_attempts
            m.http_429 = stats.http_429
            m.http_5xx = stats.http_5xx
            m.http_timeout = stats.http_timeout
            m.retries_total = stats.retries_total
            m.notes["requests_failed"] = stats.requests_failed
            check_deadline("lecture")

        if fetch is not None:
            # 4–5. classement des entrées, normalisation, dédup intra-passage
            processed = process_fetch(fetch, run_id)
            _apply_fetch(m, fetch, processed)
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
            name = ARCHIVE_NAME.format(run_id=run_id, stamp=started_at.astimezone(timezone.utc).strftime(_STAMP_FORMAT))
            meta = {
                "run_id": run_id, "started_at": started_at, "trigger": trigger,
                "git_sha": m.git_sha, "config_hash": m.config_hash, "gh_run_id": m.gh_run_id,
                "gh_run_attempt": m.gh_run_attempt, "fatal": fatal,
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
    parser.add_argument("--replay", help="archive jsonl.gz à rejouer (aucun appel API) — T17")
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
    if args.replay:
        cli.gh_error("tracker.collect --replay : non implémenté (T17)")
        return 2
    if args.gh_run_id is not None:
        env[_ENV_GH_RUN_ID] = str(args.gh_run_id)
    if args.gh_run_attempt is not None:
        env[_ENV_GH_RUN_ATTEMPT] = str(args.gh_run_attempt)
    return _run_main(args, env, secrets)


if __name__ == "__main__":
    raise SystemExit(main())
