"""Conservation et purge par saison (M27) : `python -m tracker.retention`.

Étape `Conservation (M27)` de `collect.yml`, après `Qualité (M26)` (ARCHITECTURE §5.2, D47, D48, D49).

- **Coupure** `C = config.season_purge_cutoff(now)` : début de la saison en cours si elle a au moins
  `SEASON_PURGE_GRACE_DAYS` jours, sinon début de la précédente. On purge des saisons entières.
- **Quand** : le script lit les passages du jour UTC (`list_runs(00:00, now)`). Si l'un d'eux porte
  déjà `notes.retention.cutoff` égal à `C`, il s'arrête (code 0, rien d'écrit). Sinon il purge. Il
  tourne donc au premier passage après 00:00 UTC qui atteint l'étape, et de nouveau au premier
  passage qui suit un changement de coupure : 3 jours après le reset (SEASON_PURGE_GRACE_DAYS, D62),
  donc le jeudi, au premier passage après 08:00 UTC (08:17 sur la grille de 2 h).
- **Quoi** : `Storage.purge_before(C)` (une transaction) ; garde P1 : les `battles` < C dont le
  passage créateur n'a pas d'`archive_ref` restent, comptées dans `kept_no_archive` avec un
  `::warning::M27`. Idempotente : rejouée à coupure égale, elle ne supprime rien.
- **Trace** : `notes.retention = {"cutoff", "battles_deleted", "rankings_deleted",
  "kept_no_archive"}` sur la ligne du passage courant, retrouvée par (`gh_run_id`, `gh_run_attempt`)
  comme `--finalize-job` (`Storage.merge_run_notes`).

Effet sur M26 : `tracker.quality` fige tout jour dont 00:00 UTC est antérieur à `C`, jour du reset
compris (`quality.is_frozen_day`, D51 (1)).

Un rejeu local ne purge pas (ce script n'est appelé que par le workflow). Code de sortie : 1
seulement si la purge elle-même échoue.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from tracker import cli, config
from tracker.models import PurgeResult, RunMetrics
from tracker.quality import day_bounds
from tracker.storage import Storage, open_storage

NOTE_KEY = "retention"
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_ENV_GH_RUN_ID = "GH_RUN_ID"
_ENV_GH_RUN_ATTEMPT = "GH_RUN_ATTEMPT"


def cutoff_iso(cutoff: datetime) -> str:
    """Coupure en ISO 8601 UTC (`AAAA-MM-JJTHH:MM:SSZ`), forme stockée dans `notes.retention.cutoff`."""
    return cutoff.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def already_done(runs_today: Iterable[RunMetrics], cutoff: datetime) -> bool:
    """Vrai si un passage du jour porte déjà `notes.retention.cutoff` égal à la coupure courante."""
    wanted = cutoff_iso(cutoff)
    for run in runs_today:
        trace = (run.notes or {}).get(NOTE_KEY)
        if isinstance(trace, dict) and trace.get("cutoff") == wanted:
            return True
    return False


def retention_note(cutoff: datetime, result: PurgeResult) -> dict[str, Any]:
    return {
        "cutoff": cutoff_iso(cutoff),
        "battles_deleted": result.battles_deleted,
        "rankings_deleted": result.rankings_deleted,
        "kept_no_archive": result.kept_no_archive,
    }


@dataclass
class RetentionOutcome:
    cutoff: datetime
    ran: bool  # False : déjà faite aujourd'hui à cette coupure
    result: PurgeResult | None = None
    traced: bool = False  # notes.retention écrit sur la ligne du passage courant


def run_retention(storage: Storage, now: datetime, gh_run_id: int | None, gh_run_attempt: int | None
                  ) -> RetentionOutcome:
    """Une exécution de l'étape M27 (logique ci-dessus). `now` aware (UTC)."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    cutoff = config.season_purge_cutoff(now)
    start, _ = day_bounds(now.astimezone(timezone.utc).date())
    if already_done(storage.list_runs(start, now), cutoff):
        return RetentionOutcome(cutoff, ran=False)
    result = storage.purge_before(cutoff)
    traced = False
    if gh_run_id is not None and gh_run_attempt is not None:
        traced = storage.merge_run_notes(gh_run_id, gh_run_attempt, {NOTE_KEY: retention_note(cutoff, result)})
    return RetentionOutcome(cutoff, ran=True, result=result, traced=traced)


def report(outcome: RetentionOutcome) -> None:
    """Résumé lisible ; `::warning::` pour la garde P1 et pour une trace non écrite."""
    c = cutoff_iso(outcome.cutoff)
    if not outcome.ran:
        print(f"tracker.retention : coupure {c} déjà appliquée aujourd'hui, rien à faire")
        return
    r = outcome.result
    assert r is not None
    print(f"tracker.retention : coupure {c} — battles supprimées={r.battles_deleted} "
          f"player_rankings supprimées={r.rankings_deleted} gardées faute d'archive={r.kept_no_archive}")
    if r.kept_no_archive:
        cli.gh_warning(f"M27 : {r.kept_no_archive} ligne(s) battles antérieure(s) à {c} gardée(s) : passage "
                       "créateur sans archive_ref (garde P1, suppression laissée à l'humain)")
    if not outcome.traced:
        cli.gh_warning("M27 : notes.retention non écrit (aucun passage pour ce gh_run_id/gh_run_attempt)")


def _env_int(name: str) -> int | None:
    value = os.environ.get(name, "").strip()
    return int(value) if value.isdigit() else None


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = cli.base_parser("tracker.retention", "Conservation et purge par saison (M27).")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--gh-run-id", type=int, default=_env_int(_ENV_GH_RUN_ID))
    parser.add_argument("--gh-run-attempt", type=int, default=_env_int(_ENV_GH_RUN_ATTEMPT))
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    now = now or datetime.now(timezone.utc)
    try:
        storage = open_storage(args.storage, args.data_dir)
        try:
            outcome = run_retention(storage, now, args.gh_run_id, args.gh_run_attempt)
        finally:
            storage.close()
    except Exception as exc:  # noqa: BLE001 — message sans trace (pas de secret affiché)
        print(f"tracker.retention : échec ({type(exc).__name__})", file=sys.stderr)
        cli.gh_error(f"tracker.retention : échec de la purge ({type(exc).__name__})")
        return 1
    report(outcome)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
