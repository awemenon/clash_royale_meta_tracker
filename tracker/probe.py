"""Sonde J0 (D10) : `python -m tracker.probe run|analyze`. Aucune dépendance à Supabase.

`run --out DIR` : un passage complet (classement + battlelogs) qui écrit dans DIR :
  - `summary.json`          : compteurs du passage (mêmes noms que `collection_runs`),
                              horodatages, `gh_run_id`, `trigger`, `config_hash`
  - `observations.jsonl.gz` : une ligne par joueur lu (statut, n entrées, et pour chaque
                              entrée : battleTime, type, adversaire, couronnes, retenue,
                              battle_id, deck_hash des deux côtés) → base des analyses
                              inter-passages, lisible sans secret (branche `j0-results`)
  - `raw.jsonl.gz`          : pages de classement et logs complets bruts → release `j0-probe`
`run --offline FIXTURES_DIR` : même chose avec un transport simulé sur des fixtures.

`analyze DIR [--out FILE] [--verify-ids] [--raw-dir DIR]` : agrège tous les passages publiés
(M11 Δt, M19, M20 par cadence simulée 1/2/3/4/6 h, M22, M23, M24, estimation M16 et M25) en un
JSON par mesure J0-x que le qa-tester reprend dans `docs/qa/FAISABILITE.md`. Déterministe (P2).
Implémentation : `tracker/probe_analyze.py`.
`--dispatch-as-schedule-since ISO8601` (D41) : les passages `manual` démarrés à partir de cette
date UTC (déclenchés par cron-job.org via `workflow_dispatch`, D38) sont traités comme planifiés
sur PROBE_CRON : `scheduled_at` = créneau ≤ départ, `cron_delay_s` calculé, créneaux sans passage
comptés manqués depuis cette date (J0-9). Marqués `scheduled_inferred: true` dans `runs`.

Passage (T9) : la sonde n'a **aucun état** entre deux passages (ARCHITECTURE §5). Elle ne
calcule que ce qu'un passage peut mesurer seul : M1 (taille du classement), M7 (compteurs
`rejected_*`, répartition des `type` ignorés), M17, M18, M19 intra-passage
(`battles_dup_intra_run`, `cross_seen`, `merge_conflicts` intra-passage), M23 (`duration_s`).
Les colonnes inter-passages (`players_new`, `players_entered`, `players_left`,
`players_gap_probable`, `battles_new`, `battles_dup_prev_runs`, `quasi_duplicates`,
`missed_battles_est`, `cron_delay_s`, `scheduled_at`) valent `null` dans `summary.json` :
T11 (`analyze`) les calcule sur l'ensemble des passages. Les colonnes Postgres (`db_size_*`)
valent aussi `null`.

`summary.json` est écrit même en échec (statut `failed`, cause dans `notes.fatal`). Code de
sortie 1 si le passage est `failed` (403, coupe-circuit, classement illisible, dépassement de
`RUN_TIMEOUT_MIN`, erreur interne), 0 sinon (`degraded` → annotations `::warning::`).
Le jeton n'est écrit nulle part : les textes libres du résumé et de la sortie standard sont en
plus filtrés (`_scrub`).

Implémenté : T9 (run), T11 (analyze, dans `tracker.probe_analyze`).
"""

from __future__ import annotations

import asyncio
import json
import os
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tracker import cli, config
from tracker.api import ApiClient
from tracker.archive import ArchiveWriter
from tracker.fake_api import fixture_transport
from tracker.fetch import FetchResult, run_fetch
from tracker.models import ApiResult, BattleRow, CallOutcome, RunMetrics, RunStatus
from tracker.normalize import (
    classify_entry,
    normalize_battle,
    normalize_ranks,
    normalize_tag,
    parse_battle_time,
)
from tracker.quality import log_is_full, run_status

SUMMARY_FILE = "summary.json"
OBSERVATIONS_FILE = "observations.jsonl.gz"
RAW_FILE = "raw.jsonl.gz"

# Causes `fatal` propres à la sonde (celles du fetch sont dans `tracker.fetch`).
FATAL_RUN_TIMEOUT = "run_timeout"  # M21 (4) : passage non terminé après RUN_TIMEOUT_MIN
FATAL_NO_TOKEN = "missing_token"
FATAL_INTERNAL = "internal_error"

# Statut d'un joueur classé dont le battlelog n'a pas été demandé (arrêt fatal en cours de route).
NOT_FETCHED = "not_fetched"

# Colonnes de `collection_runs` qu'un passage seul ne peut pas mesurer (T11 / MVP).
DEFERRED_FIELDS = (
    "scheduled_at",
    "players_new",
    "players_entered",
    "players_left",
    "players_gap_probable",
    "battles_new",
    "battles_dup_prev_runs",
    "quasi_duplicates",
    "missed_battles_est",
    "cron_delay_s",
    "db_size_bytes",
    "db_size_pct",
)
# Colonnes sans objet en J0 (pas de base) : retirées du résumé.
_OMITTED_FIELDS = ("run_id",)

# Jeton remplacé par ce marqueur s'il apparaissait dans un texte libre.
_REDACTED = "<redacted>"
# Jeton factice du mode hors ligne (le transport simulé ne le lit pas).
_OFFLINE_TOKEN = "offline"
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


def _env_int(env: Mapping[str, str], name: str) -> int | None:
    raw = env.get(name, "").strip()
    return int(raw) if raw.isdigit() else None


# ---------------------------------------------------------------------------
# Logique pure : observations et compteurs d'un passage (M7, M9, M17, M19 intra)
# ---------------------------------------------------------------------------


@dataclass
class RunCounts:
    """Compteurs d'un passage calculés à partir des réponses, sans état antérieur."""

    entries_seen: int = 0
    rejected_other_mode: int = 0
    rejected_not_1v1: int = 0
    rejected_malformed: int = 0
    retained_seen: int = 0
    battles_unique: int = 0  # battle_id distincts du passage (≠ battles_new, qui exige l'historique)
    battles_dup_intra_run: int = 0
    cross_seen: int = 0
    merge_conflicts: int = 0  # intra-passage seulement
    players_log_full: int = 0
    battlelogs_not_list: int = 0  # réponse 2xx dont le corps n'est pas une liste
    other_mode_types: Counter[str] = field(default_factory=Counter)


def _side_tag(side: Any) -> str | None:
    """Tag normalisé du premier joueur d'un côté (`team` / `opponent`), si lisible."""
    if not isinstance(side, list) or not side or not isinstance(side[0], dict):
        return None
    tag = side[0].get("tag")
    if not isinstance(tag, str):
        return None
    try:
        return normalize_tag(tag)
    except ValueError:
        return None


def _side_crowns(side: Any) -> Any:
    if not isinstance(side, list) or not side or not isinstance(side[0], dict):
        return None
    crowns = side[0].get("crowns")
    return crowns if isinstance(crowns, int) and not isinstance(crowns, bool) else None


def _entry_time(entry: dict[str, Any]) -> str | None:
    try:
        return _iso(parse_battle_time(entry.get("battleTime")))
    except ValueError:
        return None


def observe_entry(
    entry: Any, observer: str, ranks: dict[str, int], *, ranks_normalized: bool = False
) -> tuple[dict[str, Any], BattleRow | None]:
    """Une entrée de battlelog → (ligne d'observation, `BattleRow` si retenue).

    `ranks_normalized` : voir `normalize_battle` (passer `normalize_ranks(ranks)` une fois par
    passage plutôt que de renormaliser tout le classement à chaque entrée, D32 (6)).

    Les champs sont donnés du point de vue de l'observateur (`team` = lui) ; `battle_id` et
    `deck_hash` ne sont remplis que pour une entrée retenue (M7).
    """
    rejection = classify_entry(entry)
    if not isinstance(entry, dict):
        return {"battle_time": None, "type": None, "opponent": None, "crowns": None,
                "retained": False, "rejection": str(rejection), "battle_id": None,
                "deck_hash": None}, None
    team, opponent = entry.get("team"), entry.get("opponent")
    obs: dict[str, Any] = {
        "battle_time": _entry_time(entry),
        "type": entry.get("type"),
        "opponent": _side_tag(opponent),
        "crowns": [_side_crowns(team), _side_crowns(opponent)],
        "retained": rejection is None,
        "rejection": None if rejection is None else str(rejection),
        "battle_id": None,
        "deck_hash": None,
    }
    if rejection is not None:
        return obs, None
    row = normalize_battle(entry, observer, ranks, run_id=None, ranks_normalized=ranks_normalized)
    obs["battle_id"] = row.battle_id
    mine_is_a = row.tag_a == normalize_tag(team[0]["tag"])
    obs["deck_hash"] = (
        [row.deck_hash_a, row.deck_hash_b] if mine_is_a else [row.deck_hash_b, row.deck_hash_a]
    )
    return obs, row


def _same_battle(x: BattleRow, y: BattleRow) -> bool:
    """M10 : deux observations d'un même `battle_id` concordent (couronnes, decks)."""
    return (x.crowns_a, x.crowns_b, x.deck_a, x.deck_b) == (y.crowns_a, y.crowns_b, y.deck_a, y.deck_b)


def build_observations(fetch: FetchResult) -> tuple[list[dict[str, Any]], RunCounts]:
    """Lignes de `observations.jsonl.gz` (une par joueur classé, ordre des rangs) et compteurs."""
    ranks: dict[str, int] = {}
    for item in fetch.ranking.entries:
        ranks.setdefault(item.tag, item.rank)
    battle_ranks = normalize_ranks(ranks)  # une fois par passage (D32 (6))
    counts = RunCounts()
    first_row: dict[int, BattleRow] = {}
    seen_a: set[int] = set()
    seen_b: set[int] = set()
    lines: list[dict[str, Any]] = []
    for tag in fetch.ranking.tags:
        response = fetch.battlelogs.get(tag)
        line: dict[str, Any] = {"tag": tag, "rank": ranks.get(tag)}
        if response is None:
            lines.append({**line, "outcome": NOT_FETCHED, "status_code": None, "attempts": 0,
                          "n": None, "entries": []})
            continue
        line.update(outcome=str(response.outcome), status_code=response.status_code,
                    attempts=response.attempts, n=None, entries=[])
        if response.outcome == CallOutcome.OK:
            log = response.payload
            if not isinstance(log, list):
                counts.battlelogs_not_list += 1
                log = []
            line["n"] = len(log)
            counts.entries_seen += len(log)
            if log_is_full(len(log)):
                counts.players_log_full += 1
            for entry in log:
                obs, row = observe_entry(entry, tag, battle_ranks, ranks_normalized=True)
                line["entries"].append(obs)
                rejection = obs["rejection"]
                if rejection is not None:
                    setattr(counts, rejection, getattr(counts, rejection) + 1)
                    if rejection == "rejected_other_mode":
                        counts.other_mode_types[str(obs["type"])] += 1
                    continue
                if row is None:  # inaccessible : entrée retenue ⇒ ligne normalisée
                    continue
                counts.retained_seen += 1
                previous = first_row.get(row.battle_id)
                if previous is None:
                    first_row[row.battle_id] = row
                else:
                    counts.battles_dup_intra_run += 1
                    if not _same_battle(previous, row):
                        counts.merge_conflicts += 1
                if row.seen_by_a:
                    seen_a.add(row.battle_id)
                if row.seen_by_b:
                    seen_b.add(row.battle_id)
        lines.append(line)
    counts.battles_unique = len(first_row)
    counts.cross_seen = len(seen_a & seen_b)
    return lines, counts


# ---------------------------------------------------------------------------
# Résumé (`summary.json`)
# ---------------------------------------------------------------------------


def build_summary(
    metrics: RunMetrics,
    status: RunStatus,
    crossed: list[str],
    secrets: tuple[str, ...],
) -> dict[str, Any]:
    """`RunMetrics` → dict JSON aux noms de `collection_runs` ; colonnes différées à `null`."""
    data = asdict(metrics)
    for name in _OMITTED_FIELDS:
        data.pop(name, None)
    for name in DEFERRED_FIELDS:
        data[name] = None
    data["status"] = str(status)
    for key, value in list(data.items()):
        if isinstance(value, datetime):
            data[key] = _iso(value)
    notes = dict(data.pop("notes"))
    notes["thresholds"] = crossed
    notes["deferred_to_analyze"] = list(DEFERRED_FIELDS)
    data["notes"] = notes
    return _scrub(data, secrets)


def _base_metrics(trigger: str, started_at: datetime, env: Mapping[str, str]) -> RunMetrics:
    job_started = env.get(_ENV_JOB_STARTED_AT, "").strip()
    try:
        job_started_at = (
            datetime.strptime(job_started, _TIME_FORMAT).replace(tzinfo=timezone.utc)
            if job_started else None
        )
    except ValueError:
        job_started_at = None
    return RunMetrics(
        trigger=trigger,
        started_at=started_at,
        git_sha=env.get(_ENV_GIT_SHA) or None,
        config_hash=config.config_hash(),
        gh_run_id=_env_int(env, _ENV_GH_RUN_ID),
        gh_run_attempt=_env_int(env, _ENV_GH_RUN_ATTEMPT),
        job_started_at=job_started_at,
    )


def _write_summary(out_dir: Path, summary: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=False)
    (out_dir / SUMMARY_FILE).write_text(text + "\n", encoding="utf-8")


def _report(summary: dict[str, Any], secrets: tuple[str, ...]) -> None:
    """Une ligne de synthèse et les annotations GitHub (M21) sur la sortie standard."""
    status = summary["status"]
    line = (
        f"tracker.probe: status={status} players_ok={summary['players_ok']}"
        f"/{summary['players_targeted']} players_404={summary['players_404']}"
        f" retained_seen={summary['retained_seen']} duration_s={summary['duration_s']}"
    )
    print(_scrub(line, secrets))
    notes = summary["notes"]
    if status == RunStatus.FAILED:
        detail = notes.get("fatal_detail") or ""
        cli.gh_error(_scrub(f"passage de sonde failed : {notes.get('fatal')} {detail}".strip(), secrets))
    for item in notes.get("thresholds", []):
        cli.gh_warning(_scrub(item, secrets))


# ---------------------------------------------------------------------------
# Passage (effets : API, disque)
# ---------------------------------------------------------------------------


def _write_raw(path: Path, meta: dict[str, Any], fetch: FetchResult | None) -> int:
    """D17 : pages de classement et battlelogs **complets** bruts, dans l'ordre des rangs."""
    with ArchiveWriter(path) as writer:
        writer.write("meta", **meta)
        if fetch is not None:
            for number, page in enumerate(fetch.ranking.raw_pages, start=1):
                writer.write("ranking_page", page=number, body=page)
            for tag in fetch.ranking.tags:
                response: ApiResult | None = fetch.battlelogs.get(tag)
                if response is None:
                    continue
                writer.write(
                    "battlelog", tag=tag, status=response.status_code,
                    outcome=str(response.outcome), body=response.payload,
                )
    return writer.bytes_written


def _write_observations(path: Path, lines: list[dict[str, Any]]) -> None:
    with ArchiveWriter(path) as writer:
        for line in lines:
            writer.write("player", **line)


async def run_probe(
    api: ApiClient,
    out_dir: Path,
    *,
    trigger: str = "manual",
    now: Callable[[], datetime] = _utcnow,
    timeout_s: float | None = None,
    env: Mapping[str, str] | None = None,
    secrets: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Un passage de sonde : écrit les 3 fichiers de §8.1 et rend le résumé.

    `api` doit être ouvert (`async with`). `now` donne l'heure UTC (injectable : horloge
    simulée). `timeout_s` (défaut `RUN_TIMEOUT_MIN`, en temps réel de la boucle) borne la
    lecture ; au-delà le passage est `failed` (`run_timeout`), sans les réponses partielles.
    Ne lève pas : toute erreur donne un résumé `failed` (`internal_error`).
    """
    env = os.environ if env is None else env
    out_dir = Path(out_dir)
    started_at = now()
    m = _base_metrics(trigger, started_at, env)
    fatal: str | None = None
    fatal_detail: str | None = None
    fetch: FetchResult | None = None
    try:
        limit = config.RUN_TIMEOUT_MIN * 60 if timeout_s is None else timeout_s
        try:
            fetch = await asyncio.wait_for(run_fetch(api), timeout=limit)
        except TimeoutError:
            fatal, fatal_detail = FATAL_RUN_TIMEOUT, f"lecture non terminée après {limit:g} s"
        if fetch is not None:
            fatal, fatal_detail = fetch.fatal, fetch.fatal_detail
            ranking = fetch.ranking
            m.season_id = ranking.season_id
            m.ranking_size = len(ranking.entries)
            m.players_targeted = fetch.players_targeted
            m.players_ok = fetch.players_ok
            m.players_404 = fetch.players_404
            m.players_error = fetch.players_error
            lines, counts = build_observations(fetch)
            for name in ("entries_seen", "rejected_other_mode", "rejected_not_1v1",
                         "rejected_malformed", "retained_seen", "battles_dup_intra_run",
                         "cross_seen", "merge_conflicts", "players_log_full"):
                setattr(m, name, getattr(counts, name))
            m.notes.update(
                battles_unique=counts.battles_unique,
                rejected_other_mode_types=dict(sorted(counts.other_mode_types.items())),
                battlelogs_not_list=counts.battlelogs_not_list,
                players_not_fetched=sum(1 for line in lines if line["outcome"] == NOT_FETCHED),
                ranking_pages=len(ranking.raw_pages),
                ranking_invalid_items=ranking.invalid_items,
                ranking_duplicate_tags=len(ranking.entries) - len(ranking.tags),
            )
        else:
            lines = []
        stats = api.stats
        m.requests_total = stats.requests_total
        m.http_attempts = stats.http_attempts
        m.http_429 = stats.http_429
        m.http_5xx = stats.http_5xx
        m.http_timeout = stats.http_timeout
        m.retries_total = stats.retries_total
        m.notes["requests_failed"] = stats.requests_failed
        meta = {
            "started_at": _iso(started_at), "trigger": trigger, "git_sha": m.git_sha,
            "config_hash": m.config_hash, "gh_run_id": m.gh_run_id,
            "gh_run_attempt": m.gh_run_attempt,
        }
        m.archive_bytes = _write_raw(out_dir / RAW_FILE, meta, fetch)
        m.archive_ref = f"{config.J0_RELEASE_TAG}/raw-{out_dir.name}.jsonl.gz"
        _write_observations(out_dir / OBSERVATIONS_FILE, lines)
    except Exception as exc:  # noqa: BLE001 — le résumé doit être écrit quoi qu'il arrive
        m.notes["internal_error"] = f"{type(exc).__name__}: {exc}"
        if not fatal:
            fatal, fatal_detail = FATAL_INTERNAL, m.notes["internal_error"]
    m.finished_at = now()
    m.duration_s = (m.finished_at - started_at).total_seconds()
    if fatal:
        m.notes["fatal"] = fatal
        m.notes["fatal_detail"] = fatal_detail
    status, crossed = run_status(m, fatal=fatal)
    summary = build_summary(m, status, crossed, secrets)
    _write_summary(out_dir, summary)
    return summary


def _failure_summary(trigger: str, fatal: str, detail: str, secrets: tuple[str, ...]) -> dict[str, Any]:
    """Résumé `failed` d'un passage tombé avant tout appel (jeton absent, client impossible)."""
    started_at = _utcnow()
    m = _base_metrics(trigger, started_at, os.environ)
    m.finished_at = started_at
    m.duration_s = 0.0
    m.notes.update(fatal=fatal, fatal_detail=detail)
    status, crossed = run_status(m, fatal=fatal)
    return build_summary(m, status, crossed, secrets)


def run(
    out_dir: str | Path,
    *,
    offline: str | Path | None = None,
    trigger: str = "manual",
) -> int:
    """`python -m tracker.probe run` : code de sortie 1 si le passage est `failed`."""
    out = Path(out_dir)
    env_token = os.environ.get(config.ENV_API_TOKEN, "").strip()
    secrets = (env_token,) if env_token else ()
    try:
        if offline is not None:
            token = env_token or _OFFLINE_TOKEN
            transport = fixture_transport(offline)
        else:
            token = config.get_api_token()
            transport = None
    except Exception as exc:  # noqa: BLE001
        fatal = FATAL_NO_TOKEN if offline is None else FATAL_INTERNAL
        summary = _failure_summary(trigger, fatal, f"{type(exc).__name__}: {exc}", secrets)
        _write_summary(out, summary)
        _report(summary, secrets)
        return 1

    async def main() -> dict[str, Any]:
        async with ApiClient(token, transport=transport) as api:
            return await run_probe(api, out, trigger=trigger, secrets=secrets)

    try:
        summary = asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 — ex. échec à l'ouverture / fermeture du client
        summary = _failure_summary(trigger, FATAL_INTERNAL, f"{type(exc).__name__}: {exc}", secrets)
        _write_summary(out, summary)
    _report(summary, secrets)
    return 1 if summary["status"] == RunStatus.FAILED else 0


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.probe", "Sonde de faisabilité J0.")
    sub = parser.add_subparsers(dest="command")
    run_parser = sub.add_parser("run", help="un passage de sonde")
    run_parser.add_argument("--out", required=True, help="répertoire de sortie du passage")
    run_parser.add_argument("--offline", help="répertoire de fixtures (aucun appel réseau)")
    run_parser.add_argument("--trigger", choices=["schedule", "manual"], default="manual")
    analyze = sub.add_parser("analyze", help="analyse des passages publiés (T11)")
    analyze.add_argument("input", nargs="?", help="dossier contenant les passages (branche j0-results)")
    analyze.add_argument("--input", dest="input_opt", help="idem, forme nommée (ARCHITECTURE §1)")
    analyze.add_argument("--out", help="fichier JSON de résultats (sinon : résumé seul sur stdout)")
    analyze.add_argument("--verify-ids", action="store_true",
                         help="recalcule les battle_id depuis les archives brutes et les compare (§9.1)")
    analyze.add_argument("--raw-dir", help="dossier des assets raw-<clé>.jsonl.gz de la release j0-probe")
    analyze.add_argument("--dispatch-as-schedule-since", metavar="ISO8601",
                         help="D41 : passages manual démarrés à partir de cette date UTC traités comme "
                              "planifiés (créneaux de PROBE_CRON)")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.command is None:
        parser.print_help()
        return 2
    if args.command == "run":
        return run(args.out, offline=args.offline, trigger=args.trigger)
    input_dir = args.input or args.input_opt
    if not input_dir:
        parser.error("analyze : dossier des passages manquant")
    from tracker.probe_analyze import main_analyze, parse_utc  # import tardif : `run` n'en dépend pas

    since = None
    if args.dispatch_as_schedule_since:
        try:
            since = parse_utc(args.dispatch_as_schedule_since)
        except ValueError:
            parser.error(f"--dispatch-as-schedule-since : date ISO 8601 invalide : {args.dispatch_as_schedule_since!r}")
    return main_analyze(input_dir, args.out, verify_ids=args.verify_ids, raw_dir=args.raw_dir,
                        dispatch_as_schedule_since=since)


if __name__ == "__main__":
    raise SystemExit(main())
