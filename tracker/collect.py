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

À implémenter : T15 (pipeline), T17 (rejeu).
"""

from __future__ import annotations

from tracker import cli


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.collect", "Passage de collecte MVP.")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--archive-dir", default="out", help="où écrire l'archive du passage")
    parser.add_argument("--trigger", choices=["schedule", "manual"], default="manual")
    parser.add_argument("--replay", help="archive jsonl.gz à rejouer (aucun appel API)")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    raise NotImplementedError("T15")


if __name__ == "__main__":
    raise SystemExit(main())
