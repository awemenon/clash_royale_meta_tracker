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

`analyze --input DIR --out FILE` : agrège tous les passages publiés (M11 Δt, M19,
M20 par cadence simulée 1/2/3/4/6 h, M22, M23, M24, estimation M16 et M25) en un JSON
que le qa-tester reprend dans `docs/qa/FAISABILITE.md`. Déterministe (P2).

À implémenter : T9 (run), T11 (analyze).
"""

from __future__ import annotations

from tracker import cli


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.probe", "Sonde de faisabilité J0.")
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run", help="un passage de sonde")
    run.add_argument("--out", required=True, help="répertoire de sortie du passage")
    run.add_argument("--offline", help="répertoire de fixtures (aucun appel réseau)")
    run.add_argument("--trigger", choices=["schedule", "manual"], default="manual")
    analyze = sub.add_parser("analyze", help="analyse des passages publiés")
    analyze.add_argument("--input", required=True, help="racine des passages (branche j0-results)")
    analyze.add_argument("--out", required=True, help="fichier JSON de résultats")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.command is None:
        parser.print_help()
        return 2
    raise NotImplementedError("T9" if args.command == "run" else "T11")


if __name__ == "__main__":
    raise SystemExit(main())
