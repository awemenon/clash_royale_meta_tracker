"""Conservation et purge par saison (M27) : `python -m tracker.retention`.

Étape `Conservation (M27)` de `collect.yml`, après `Qualité (M26)` (ARCHITECTURE §5.2, D47, D48, D49).

- **Coupure** : coupure effective `C` de `season_cutoff.effective_cutoff` (garde de gel, D65 (1), puis
  garde de bilan de saison, M59, ARCHITECTURE §5.5).
  La coupure calendaire `C_cal = config.season_purge_cutoff(now)` est le début de la saison en cours
  si elle a au moins `SEASON_PURGE_GRACE_DAYS` jours, sinon le début de la précédente ; `C = C_cal`
  sauf si la garde de gel retient la saison précédente (aucune analyse avec
  `D ≥ d_R + CARD_STATS_RECOMPUTE_DAYS` alors que `card_daily_totals` a des lignes de cette saison) :
  `C` reste alors au début de la saison précédente. Si la garde de gel est levée, la garde de bilan
  (M59) la retient encore tant qu'aucun témoin `season_summary` n'existe pour une saison précédente
  de `season_id ≥ SEASON_SUMMARY_GUARD_FROM`. On purge des saisons entières.
- **Quand** : le script lit les passages du jour UTC (`list_runs(00:00, now)`). Si l'un d'eux porte
  déjà la trace de l'état courant (`notes.retention.cutoff` égal à `C`, et, si la purge est différée,
  `deferred` égal à la raison du report, `"freeze"` ou `"season_summary"`, et `cutoff_calendar`
  égal à `C_cal`), il s'arrête (code 0, rien d'écrit).
  Sinon il purge à `C`. Il tourne donc au premier passage après 00:00 UTC qui atteint l'étape, au
  premier passage qui constate un report (une fois par jour), et au premier passage qui suit un
  changement de `C` : le jeudi qui suit le reset (SEASON_PURGE_GRACE_DAYS = 3, D62), au premier passage
  après 08:00 UTC (08:17 sur la grille de 2 h), ou plus tard si la garde de gel diffère la purge.
- **Quoi** : `Storage.purge_before(C)` (une transaction) ; garde P1 : les `battles` < C dont le
  passage créateur n'a pas d'`archive_ref` restent, comptées dans `kept_no_archive` avec un
  `::warning::M27`. Idempotente : rejouée à coupure égale, elle ne supprime rien (un passage différé
  purge donc à `C` = début de la saison précédente, ce qui ne supprime rien en régime normal).
- **Trace** : `notes.retention = {"cutoff", "battles_deleted", "rankings_deleted",
  "kept_no_archive"}` plus `"deferred"` (`Cutoff.reason`) et `"cutoff_calendar"` si la purge est différée, sur
  la ligne du passage courant, retrouvée par (`gh_run_id`, `gh_run_attempt`) comme `--finalize-job`
  (`Storage.merge_run_notes`). Tant que la purge est différée, **chaque** passage émet
  `::warning::M27 purge différée` (§4.6), avec la raison (gel ou bilan de saison non validé).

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

from tracker import cli
from tracker.models import PurgeResult, RunMetrics
from tracker.quality import day_bounds
from tracker.season_cutoff import REASON_FREEZE, REASON_SEASON_SUMMARY, Cutoff, effective_cutoff
from tracker.storage import Storage, open_storage

NOTE_KEY = "retention"
DEFERRED_FREEZE = REASON_FREEZE  # notes.retention.deferred : purge différée par la garde de gel
DEFERRED_SEASON_SUMMARY = REASON_SEASON_SUMMARY  # … par la garde de bilan de saison (M59)
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_ENV_GH_RUN_ID = "GH_RUN_ID"
_ENV_GH_RUN_ATTEMPT = "GH_RUN_ATTEMPT"


def cutoff_iso(cutoff: datetime) -> str:
    """Coupure en ISO 8601 UTC (`AAAA-MM-JJTHH:MM:SSZ`), forme stockée dans `notes.retention.cutoff`."""
    return cutoff.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def already_done(runs_today: Iterable[RunMetrics], cutoff: datetime,
                 cutoff_calendar: datetime | None = None, reason: str | None = None) -> bool:
    """Vrai si un passage du jour porte déjà la trace de l'état courant : `notes.retention.cutoff`
    égal à la coupure effective et, si la purge est différée (`cutoff_calendar` donné), une trace
    différée de même raison (`reason`, `"freeze"` par défaut) et de même `cutoff_calendar` ; sinon une
    trace non différée. Ainsi une purge différée puis levée dans le même jour (coupure changée)
    s'exécute, un report qui commence après la purge de 00:17 est tracé une fois, et un report « freeze »
    levé puis suivi d'un report « season_summary » le même jour est tracé deux fois."""
    wanted = cutoff_iso(cutoff)
    wanted_calendar = None if cutoff_calendar is None else cutoff_iso(cutoff_calendar)
    wanted_reason = reason or DEFERRED_FREEZE
    for run in runs_today:
        trace = (run.notes or {}).get(NOTE_KEY)
        if not isinstance(trace, dict) or trace.get("cutoff") != wanted:
            continue
        if wanted_calendar is None and "deferred" not in trace:
            return True
        if (wanted_calendar is not None and trace.get("deferred") == wanted_reason
                and trace.get("cutoff_calendar") == wanted_calendar):
            return True
    return False


def retention_note(cutoff: datetime, result: PurgeResult, cutoff_calendar: datetime | None = None,
                   reason: str | None = None) -> dict[str, Any]:
    note: dict[str, Any] = {
        "cutoff": cutoff_iso(cutoff),
        "battles_deleted": result.battles_deleted,
        "rankings_deleted": result.rankings_deleted,
        "kept_no_archive": result.kept_no_archive,
    }
    if cutoff_calendar is not None:
        note.update(deferred=reason or DEFERRED_FREEZE, cutoff_calendar=cutoff_iso(cutoff_calendar))
    return note


@dataclass
class RetentionOutcome:
    cutoff: datetime  # coupure effective C
    ran: bool  # False : déjà faite aujourd'hui dans cet état
    result: PurgeResult | None = None
    traced: bool = False  # notes.retention écrit sur la ligne du passage courant
    state: Cutoff | None = None  # C, C_cal et jour qui lève la garde

    @property
    def deferred(self) -> bool:
        return self.state is not None and self.state.deferred


def run_retention(storage: Storage, now: datetime, gh_run_id: int | None, gh_run_attempt: int | None
                  ) -> RetentionOutcome:
    """Une exécution de l'étape M27 (logique ci-dessus). `now` aware (UTC)."""
    if now.tzinfo is None:
        raise ValueError("datetime naïf refusé : le stockage est en UTC")
    state = effective_cutoff(storage, now)
    cutoff = state.effective
    calendar = state.calendar if state.deferred else None
    start, _ = day_bounds(now.astimezone(timezone.utc).date())
    if already_done(storage.list_runs(start, now), cutoff, calendar, state.reason):
        return RetentionOutcome(cutoff, ran=False, state=state)
    result = storage.purge_before(cutoff)
    traced = False
    if gh_run_id is not None and gh_run_attempt is not None:
        traced = storage.merge_run_notes(gh_run_id, gh_run_attempt,
                                         {NOTE_KEY: retention_note(cutoff, result, calendar, state.reason)})
    return RetentionOutcome(cutoff, ran=True, result=result, traced=traced, state=state)


def report(outcome: RetentionOutcome) -> None:
    """Résumé lisible ; `::warning::` pour la garde P1 et pour une trace non écrite."""
    c = cutoff_iso(outcome.cutoff)
    if outcome.deferred:
        state = outcome.state
        assert state is not None
        if state.reason == DEFERRED_SEASON_SUMMARY:
            cli.gh_warning(f"M27 purge différée : bilan de saison {state.effective_season_id} non validé "
                           f"(aucun témoin season_summary) : coupure calendaire {state.calendar_iso()}, "
                           f"coupure effective {c}")
        else:
            cli.gh_warning(f"M27 purge différée (garde de gel) : coupure calendaire {state.calendar_iso()}, "
                           f"coupure effective {c} ; en attente d'une analyse de jour de référence "
                           f"D ≥ {state.guard_day.isoformat()}")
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
