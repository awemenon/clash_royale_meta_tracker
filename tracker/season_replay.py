"""Rejeu de saison en flux, en mémoire (M50 v2.17, M10, M11, M16 ; ARCHITECTURE §12.2, §5.2) [T60].

Reconstruit l'ensemble `B(s)` des combats d'une saison depuis les archives brutes M16, **une archive
à la fois**, sans stockage ni réseau (D141 (5)). Aucune règle de normalisation ou de fusion n'est
recopiée : chaque archive passe par les fonctions de `tracker.collect` (`load_archive`,
`replay_fetch`, `process_archive` qui appelle `_pick_source`, `_observed`, `_shifted_ids`, puis
`skip_before_cutoff`, `candidate_ids`, `attach_groups`), le « stockage » étant le dictionnaire des
combats déjà accumulés. La fusion entre passages est celle de M10 (`FileStorage.upsert_battles`) :
première version gardée, `seen_by_*` en OU, `rank_*` complétés par le premier rang connu.

- **Horloge du passage** (§5.2, D140 (2), D143 (1)) : la coupure appliquée aux observations d'une
  archive est `config.season_purge_cutoff(meta.started_at)`, jamais celle du jour du rejeu ; aucune
  purge, ni garde de gel, ni garde de bilan rejouée. Une purge différée à l'époque
  (`notes.retention.deferred` du passage d'origine, si `origin_runs` est fourni) donne un
  avertissement (`SeasonBattles.warnings`).
- **Heures d'arrivée** : chaque combat garde `seen_at` (début du passage qui l'a créé), `rank_a_at`,
  `rank_b_at` (début du passage qui a rempli le rang, `None` si jamais) ; `SeasonBattles.as_of(g)`
  donne l'état « au gel `g` » sans relecture (contrôle M59 (4a)).
- **Mémoire bornée** : les combats postérieurs au jour `d_R'` (jour du reset de `s + 1`) sont jetés à
  la lecture, avec une marge de quelques secondes pour que le rattachement ±2 s (M11) d'un combat de
  `d_R'` ne dépende pas de ce tri.
- **Traçabilité** (D141 (6)) : `SeasonBattles.archives` liste, dans l'ordre du rejeu, release, asset,
  `run_id`, `started_at`, octets et SHA-256 de chaque archive lue.

Équivalence exigée (M50 v2.17) : mêmes lignes que `python -m tracker.collect --replay
--passage-clock` des mêmes archives sur un `FileStorage` vide (`tests/test_season_replay.py`).

CLI (workflow `season-archive.yml`, filtre des assets **avant** téléchargement) :

    python -m tracker.season_replay assets --season 2026-11 [--until 2026-12-10T02:17:30Z] < noms.txt

lit des noms d'assets (un par ligne, ou en arguments) et imprime ceux à télécharger, dans l'ordre du
rejeu. Sans `--until`, la borne est `last_run` par défaut de M50 (passages démarrés avant
`d_R' + 3 j` + `ANALYZE_TIME_UTC`, borne exclue).
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from tracker import cli, config
from tracker.archive import release_tag_for
from tracker.collect import (
    attach_groups,
    candidate_ids,
    load_archive,
    process_archive,
    replay_fetch,
    skip_before_cutoff,
)
from tracker.models import BattleRow, RunMetrics

# `run-<run_id>-<AAAAMMJJTHHMMSSZ>.jsonl.gz` (collect.ARCHIVE_NAME, ARCHITECTURE §8.2)
ASSET_PATTERN = re.compile(r"^run-(?P<run_id>\d+)-(?P<stamp>\d{8}T\d{6}Z)\.jsonl\.gz$")
_STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_SHA_CHUNK = 1 << 20

# Marge de lecture après `d_R'` : un groupe M11 couvre au plus DEDUP_TIME_TOLERANCE_S secondes et
# ses identifiants candidats autant de part et d'autre ; au-delà de deux fois cette portée, un
# combat jeté ne peut plus servir de cible de rattachement à un combat gardé.
_KEEP_MARGIN = timedelta(seconds=4 * config.DEDUP_TIME_TOLERANCE_S)


class SeasonReplayError(ValueError):
    """Archive illisible, mal nommée ou incohérente : aucun bilan ne doit être produit."""


# ---------------------------------------------------------------------------
# Bornes de la saison et choix des archives
# ---------------------------------------------------------------------------


def season_window(season_id: str) -> tuple[datetime, datetime]:
    """`[debut(s), debut(s + 1))` de la saison `AAAA-MM` (M27, M49)."""
    try:
        year, month = (int(x) for x in season_id.split("-"))
        first = date(year, month, 1)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"saison illisible : {season_id!r} (AAAA-MM attendu)") from exc
    return config.season_of(config.season_start(first))


def first_day(season_id: str) -> date:
    """`date(debut(s))` : premier jour de la saison (partiel, M49) et début de la fenêtre de rejeu."""
    return season_window(season_id)[0].date()


def last_day(season_id: str) -> date:
    """`d_R'` : jour du reset de `s + 1`, dernier jour (partiel) de la saison (M49)."""
    return season_window(season_id)[1].date()


def _day_start(d: date) -> datetime:
    return datetime.combine(d, time(0), tzinfo=timezone.utc)


def default_until(season_id: str) -> datetime:
    """Borne par défaut de `last_run` (M50) : passages démarrés **avant** `d_R' + 3 j` +
    `ANALYZE_TIME_UTC` (en régime normal, celui de 02:17 du jeudi de purge)."""
    hours, minutes = (int(x) for x in config.ANALYZE_TIME_UTC.split(":"))
    # d_R' + 3 j = lendemain du jour de référence D = d_R' + CARD_STATS_RECOMPUTE_DAYS (M41, M50)
    close = last_day(season_id) + timedelta(days=config.CARD_STATS_RECOMPUTE_DAYS + 1)
    return _day_start(close) + timedelta(hours=hours, minutes=minutes)


def parse_asset_name(name: str) -> tuple[int, datetime] | None:
    """(`run_id`, horodatage du nom) d'un asset d'archive, `None` si le nom n'en est pas un."""
    match = ASSET_PATTERN.match(Path(name).name)
    if match is None:
        return None
    stamp = datetime.strptime(match["stamp"], _STAMP_FORMAT).replace(tzinfo=timezone.utc)
    return int(match["run_id"]), stamp


def _in_range(stamp: datetime, start: datetime, until: datetime, until_inclusive: bool) -> bool:
    return start <= stamp and (stamp <= until if until_inclusive else stamp < until)


def asset_names_in_range(
    names: Iterable[str], season_id: str, until: datetime, *, until_inclusive: bool = True
) -> list[str]:
    """Noms d'assets à rejouer pour la saison (M50) : horodatage du nom dans
    `[date(debut(s)) 00:00 UTC ; until]` (`until` = `started_at` de `last_run`, borne incluse ;
    `until_inclusive=False` pour une borne exclue, ex. `default_until`), triés par (horodatage,
    `run_id`). Les autres fichiers sont ignorés. Le contrôle par `meta.started_at` se fait à la
    lecture (`replay_season`)."""
    if until.tzinfo is None:
        raise ValueError("datetime naïf refusé : UTC attendu")
    start = _day_start(first_day(season_id))
    kept: list[tuple[datetime, int, str]] = []
    for name in dict.fromkeys(names):
        parsed = parse_asset_name(name)
        if parsed is None:
            continue
        run_id, stamp = parsed
        if _in_range(stamp, start, until, until_inclusive):
            kept.append((stamp, run_id, name))
    return [name for _, _, name in sorted(kept)]


def select_archives(
    paths: Iterable[str | Path], season_id: str, last_run_started_at: datetime, *, until_inclusive: bool = True
) -> list[Path]:
    """Fichiers (ou dossiers → leurs `run-*.jsonl.gz`) à rejouer, dans l'ordre du rejeu
    (`asset_names_in_range` appliqué aux noms de fichiers)."""
    files: dict[str, Path] = {}
    for item in paths:
        path = Path(item)
        if path.is_dir():
            candidates = sorted(path.glob("run-*.jsonl.gz"))
        elif path.is_file():
            candidates = [path]
        else:
            raise FileNotFoundError(f"archive introuvable : {path}")
        for candidate in candidates:
            if candidate.name in files and files[candidate.name].resolve() != candidate.resolve():
                raise SeasonReplayError(f"{candidate.name} : deux fichiers de même nom")
            files[candidate.name] = candidate
    names = asset_names_in_range(files, season_id, last_run_started_at, until_inclusive=until_inclusive)
    return [files[name] for name in names]


# ---------------------------------------------------------------------------
# Résultat du rejeu
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Arrival:
    """Heures d'arrivée d'un combat (`started_at` des passages d'origine)."""

    seen_at: datetime  # passage qui a créé la ligne
    rank_a_at: datetime | None = None  # passage qui a rempli `rank_a` (None : jamais)
    rank_b_at: datetime | None = None


@dataclass(frozen=True)
class ArchiveRead:
    """Une archive lue (D141 (6), M50 v2.17), dans l'ordre du rejeu."""

    release: str
    asset: str
    run_id: int
    started_at: datetime
    bytes: int
    sha256: str
    retention_skipped: int  # observations écartées par la coupure de l'époque
    unresolved: int  # battle_id de manifeste sans JSON ni combat accumulé (comptés, pas écrits)

    def as_input(self) -> dict[str, Any]:
        """Entrée de `comparability.inputs.archives` (M58, M60)."""
        return {
            "release": self.release, "asset": self.asset, "run_id": self.run_id,
            "started_at": self.started_at.astimezone(timezone.utc).strftime(_TIME_FORMAT),
            "bytes": self.bytes, "sha256": self.sha256,
        }


@dataclass
class SeasonBattles:
    """Combats de la saison rejoués (jours UTC `date(debut(s))` … `d_R'`) et leurs heures d'arrivée.

    `rows` et `arrivals` sont indexés par `battle_id` ; utiliser `battles()`, `in_season()` ou
    `as_of(g)` plutôt que les dictionnaires (qui peuvent contenir quelques combats hors bornes,
    gardés pour la fusion M11).
    """

    season_id: str
    start: datetime  # debut(s)
    end: datetime  # debut(s + 1)
    first_day: date  # date(debut(s))
    last_day: date  # d_R'
    rows: dict[int, BattleRow] = field(default_factory=dict)
    arrivals: dict[int, Arrival] = field(default_factory=dict)
    archives: list[ArchiveRead] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dropped_after_last_day: int = 0  # lignes de passage jetées (jour > d_R'), sommées sur les passages

    @property
    def retention_skipped(self) -> int:
        return sum(a.retention_skipped for a in self.archives)

    @property
    def unresolved(self) -> int:
        return sum(a.unresolved for a in self.archives)

    def _in_days(self, row: BattleRow) -> bool:
        return _day_start(self.first_day) <= row.battle_time < _day_start(self.last_day + timedelta(days=1))

    def battles(self) -> list[BattleRow]:
        """Combats des jours `date(debut(s))` … `d_R'` (ceux de `d_R'` après 08:00 et de
        `date(debut(s))` avant 08:00 ne servent qu'au poids M30 des jours partiels), triés par
        (`battle_time`, `battle_id`). Ce sont les lignes de la base reconstruite."""
        return sorted((r for r in self.rows.values() if self._in_days(r)), key=lambda r: (r.battle_time, r.battle_id))

    def in_season(self) -> list[BattleRow]:
        """`B(s)` de M49 : `battle_time ∈ [debut(s), debut(s + 1))`."""
        return [r for r in self.battles() if self.start <= r.battle_time < self.end]

    def as_of(self, g: datetime) -> list[BattleRow]:
        """État « au gel `g` » (M59 (4a)) : combats dont la ligne existait avant `g`
        (`seen_at < g`), rangs remplis avant `g` seulement (sinon `None`). Copies, triées comme
        `battles()`. `seen_by_*` sont ceux de l'état final (non lus par `analyze`)."""
        if g.tzinfo is None:
            raise ValueError("datetime naïf refusé : UTC attendu")
        out: list[BattleRow] = []
        for row in self.battles():
            arrival = self.arrivals[row.battle_id]
            if arrival.seen_at >= g:
                continue
            rank_a = row.rank_a if arrival.rank_a_at is not None and arrival.rank_a_at < g else None
            rank_b = row.rank_b if arrival.rank_b_at is not None and arrival.rank_b_at < g else None
            out.append(replace(row, rank_a=rank_a, rank_b=rank_b))
        return out

    def inputs(self) -> list[dict[str, Any]]:
        """Liste des archives lues (release, asset, `run_id`, `started_at`, octets, SHA-256)."""
        return [a.as_input() for a in self.archives]


# ---------------------------------------------------------------------------
# Rejeu
# ---------------------------------------------------------------------------


def file_digest(path: Path) -> tuple[int, str]:
    """(octets, SHA-256 hexadécimal) du fichier tel que lu."""
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(_SHA_CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def _merge_into(acc: SeasonBattles, row: BattleRow, at: datetime) -> None:
    """Fusion M10 d'une ligne du passage (déjà rattachée, M11) dans les combats accumulés."""
    kept = acc.rows.get(row.battle_id)
    if kept is None:
        acc.rows[row.battle_id] = row
        acc.arrivals[row.battle_id] = Arrival(
            at, at if row.rank_a is not None else None, at if row.rank_b is not None else None
        )
        return
    arrival = acc.arrivals[row.battle_id]
    kept.seen_by_a = kept.seen_by_a or row.seen_by_a
    kept.seen_by_b = kept.seen_by_b or row.seen_by_b
    if kept.rank_a is None and row.rank_a is not None:
        kept.rank_a, arrival.rank_a_at = row.rank_a, at
    if kept.rank_b is None and row.rank_b is not None:
        kept.rank_b, arrival.rank_b_at = row.rank_b, at


def _deferred_warning(run: RunMetrics | None, asset: str) -> str | None:
    if run is None:
        return None
    retention = (run.notes or {}).get("retention")
    deferred = retention.get("deferred") if isinstance(retention, Mapping) else None
    if not deferred:
        return None
    return (f"M50 rejeu {asset} : purge différée à l'époque (notes.retention.deferred={deferred!r}, "
            f"passage {run.run_id}) ; le rejeu applique la coupure calendaire, la base d'alors gardait plus")


def replay_archive(acc: SeasonBattles, path: Path, *, release: str | None = None,
                   origin_run: RunMetrics | None = None) -> ArchiveRead:
    """Rejoue une archive dans `acc` (étapes 3–5 de `collect`, horloge = `meta.started_at`)."""
    parsed = parse_asset_name(path.name)
    if parsed is None:
        raise SeasonReplayError(f"{path.name} : nom d'archive inattendu (run-<id>-<AAAAMMJJTHHMMSSZ>.jsonl.gz)")
    name_run_id, stamp = parsed
    size, sha256 = file_digest(path)
    try:
        run = load_archive(path)
    except Exception as exc:  # noqa: BLE001 — archive illisible : aucun bilan
        raise SeasonReplayError(f"{path.name} : archive illisible ({type(exc).__name__}: {exc})") from exc
    started_at = run.started_at
    if started_at.replace(microsecond=0) != stamp:
        raise SeasonReplayError(
            f"{path.name} : meta.started_at {started_at.isoformat()} ≠ horodatage du nom {stamp.isoformat()}"
        )
    if str(run.run_id) != str(name_run_id):
        raise SeasonReplayError(f"{path.name} : meta.run_id {run.run_id!r} ≠ run_id du nom {name_run_id}")
    run_id = int(name_run_id)
    try:
        fetch = asyncio.run(replay_fetch(run))
        # combats sans JSON dans cette archive : repris des combats accumulés (`_observed`)
        wanted = {bid for manifest in run.manifests.values() for bid in manifest["battle_ids"]
                  if bid not in run.battles}
        stored = {bid: acc.rows[bid] for bid in wanted if bid in acc.rows}
        processed = process_archive(fetch, run.manifests, run.battles, stored, run_id)
    except Exception as exc:  # noqa: BLE001
        raise SeasonReplayError(f"{path.name} : rejeu impossible ({type(exc).__name__}: {exc})") from exc
    # horloge du passage (§5.2) : coupure calendaire de l'époque, aucune garde rejouée
    skipped = skip_before_cutoff(processed, config.season_purge_cutoff(started_at))
    ids = candidate_ids(processed.groups)
    existing = {i: acc.rows[i] for i in ids if i in acc.rows}
    attachment = attach_groups(processed.groups, existing)
    limit = _day_start(acc.last_day + timedelta(days=1)) + _KEEP_MARGIN
    for row in sorted(attachment.rows.values(), key=lambda r: (r.battle_time, r.battle_id)):
        if row.battle_time >= limit:
            acc.dropped_after_last_day += row.battle_id not in acc.rows
            continue
        _merge_into(acc, row, started_at)
    warning = _deferred_warning(origin_run, path.name)
    if warning:
        acc.warnings.append(warning)
    return ArchiveRead(
        release=release or release_tag_for(started_at), asset=path.name, run_id=run_id,
        started_at=started_at, bytes=size, sha256=sha256, retention_skipped=skipped,
        unresolved=len(processed.unresolved),
    )


def replay_season(
    paths: Iterable[str | Path],
    season_id: str,
    *,
    releases: Mapping[str, str] | None = None,
    origin_runs: Iterable[RunMetrics] | None = None,
) -> SeasonBattles:
    """Rejeu en flux des archives `paths` (déjà choisies par `select_archives`) pour la saison
    `season_id` : une archive à la fois, dans l'ordre (`started_at`, `run_id`) de leur nom.

    `releases` : asset → release (sinon `archive.release_tag_for(started_at)`, D9) ;
    `origin_runs` : lignes `collection_runs` d'origine (purge différée à l'époque → avertissement).
    Lève `SeasonReplayError` si une archive est illisible ou incohérente (aucun bilan)."""
    start, end = season_window(season_id)
    acc = SeasonBattles(season_id, start, end, start.date(), end.date())
    files: list[tuple[datetime, int, Path]] = []
    for item in paths:
        path = Path(item)
        parsed = parse_asset_name(path.name)
        if parsed is None:
            raise SeasonReplayError(f"{path.name} : nom d'archive inattendu")
        run_id, stamp = parsed
        files.append((stamp, run_id, path))
    names = [p.name for _, _, p in files]
    if len(set(names)) != len(names):
        raise SeasonReplayError("archive donnée deux fois")
    by_run = {r.run_id: r for r in origin_runs or () if r.run_id is not None}
    for _, run_id, path in sorted(files, key=lambda item: (item[0], item[1])):
        read = replay_archive(acc, path, release=(releases or {}).get(path.name), origin_run=by_run.get(run_id))
        acc.archives.append(read)
    return acc


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_until(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("--until doit porter un fuseau (UTC)")
    return parsed.astimezone(timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.season_replay", "Rejeu de saison (M50) : choix des archives.")
    sub = parser.add_subparsers(dest="command")
    assets = sub.add_parser("assets", help="filtre des noms d'assets à télécharger (ordre du rejeu)")
    assets.add_argument("--season", required=True, help="saison AAAA-MM")
    assets.add_argument("--until", help="started_at de last_run (inclus) ; défaut : borne M50 (exclue)")
    assets.add_argument("names", nargs="*", help="noms d'assets (sinon lus sur l'entrée standard)")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.command != "assets":
        parser.error("commande attendue : assets")
    try:
        season_window(args.season)
        if args.until:
            until, inclusive = _parse_until(args.until), True
        else:
            until, inclusive = default_until(args.season), False
    except ValueError as exc:
        cli.gh_error(f"tracker.season_replay assets : {exc}")
        return 1
    names = args.names or [line.strip() for line in sys.stdin if line.strip()]
    for name in asset_names_in_range(names, args.season, until, until_inclusive=inclusive):
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
