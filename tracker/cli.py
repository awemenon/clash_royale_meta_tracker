"""Utilitaires communs aux points d'entrée `python -m tracker.*`."""

from __future__ import annotations

import argparse
import sys

from tracker import config


def base_parser(prog: str, description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument(
        "--check",
        action="store_true",
        help="vérifie l'installation et la config (aucun appel réseau, aucun secret requis)",
    )
    return parser


def run_check(prog: str) -> int:
    print(f"{prog}: ok — config_hash={config.config_hash()} python={sys.version.split()[0]}")
    return 0


def gh_warning(message: str) -> None:
    """M21 : annotation `::warning::` visible dans le résumé du workflow."""
    print(f"::warning::{message}")


def gh_notice(message: str) -> None:
    """Annotation `::notice::` (information, ni avertissement ni échec)."""
    print(f"::notice::{message}")


def gh_error(message: str) -> None:
    print(f"::error::{message}")
