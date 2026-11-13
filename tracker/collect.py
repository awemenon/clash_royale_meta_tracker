"""Collecte MVP : `python -m tracker.collect` (M1–M5, M7–M12, M15–M21, M24, M25).

Étapes d'un passage :
 1. ligne `running` dans `collection_runs` (avant tout appel) ; anciennes `running` → `abandoned`
 2. garde quota M25 : au-dessus de `DB_SIZE_FAIL_RATIO` → `failed` avant écriture
 3. `fetch.run_fetch` : classement puis battlelogs (403 / coupe-circuit → `failed`)
 4. pour chaque log : `normalize.classify_entry` → compteurs ; `normalize_battle` → lignes
 5. dédup intra-passage en mémoire (fusion seen_by_*, M10/M19)
 6. `storage.upsert_battles`, `save_rankings`, `save_players` (M10, M15, M20)
 7. archive jsonl.gz locale (M16) ; l'upload en release est fait par le workflow
 8. métriques, `quality.run_status`, `finish_run` ; `failed` → code de sortie 1,
    `degraded` → `::warning::`

Options : `--replay ARCHIVE` rejoue une archive au lieu d'appeler l'API (idempotence,
reconstruction P2) ; `--storage files --data-dir DIR` pour les essais locaux.

`--finalize-job` (D20, M23) : appelé par l'étape finale `if: always()` du workflow, n'appelle pas
l'API. Écrit `collection_runs.job_finished_at` sur la ligne du passage identifiée par
(`gh_run_id`, `gh_run_attempt`). Sans ligne correspondante (job tombé avant `begin_run`) :
`::warning::` et code 0, pour ne pas masquer l'échec d'origine.

À implémenter : T15 (pipeline), T17 (rejeu).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from tracker import cli


def finalize_job(
    storage: object, gh_run_id: int, gh_run_attempt: int, job_finished_at: datetime
) -> bool:
    """D20 : renseigne `job_finished_at` du passage (`gh_run_id`, `gh_run_attempt`).

    Renvoie `True` si une ligne a été mise à jour, `False` si aucun passage ne correspond.
    `job_finished_at` doit être timezone-aware (UTC).
    """
    raise NotImplementedError("T15")


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.collect", "Passage de collecte MVP.")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--archive-dir", default="out", help="où écrire l'archive du passage")
    parser.add_argument("--trigger", choices=["schedule", "manual"], default="manual")
    parser.add_argument("--replay", help="archive jsonl.gz à rejouer (aucun appel API)")
    parser.add_argument(
        "--finalize-job",
        action="store_true",
        help="étape finale du workflow : écrit job_finished_at (D20), aucun appel API",
    )
    parser.add_argument("--gh-run-id", type=int, default=_env_int("GH_RUN_ID"))
    parser.add_argument("--gh-run-attempt", type=int, default=_env_int("GH_RUN_ATTEMPT"))
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.finalize_job:
        if args.gh_run_id is None or args.gh_run_attempt is None:
            parser.error("--finalize-job exige --gh-run-id et --gh-run-attempt (ou GH_RUN_ID / GH_RUN_ATTEMPT)")
        # T15 : ouvrir le stockage, puis
        # finalize_job(storage, args.gh_run_id, args.gh_run_attempt, datetime.now(timezone.utc))
        raise NotImplementedError("T15")
    raise NotImplementedError("T15")


def _env_int(name: str) -> int | None:
    value = os.environ.get(name, "").strip()
    return int(value) if value.isdigit() else None


if __name__ == "__main__":
    raise SystemExit(main())
