"""Stockage fichiers (J0 et tests). Un répertoire, un fichier JSON par table.

Volumes visés : tests et rejeux locaux (quelques milliers de combats). Pas d'usage
en production MVP. À implémenter : T13.
"""

from __future__ import annotations

from pathlib import Path


class FileStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def __getattr__(self, name: str):
        raise NotImplementedError(f"FileStorage.{name} : T13")
