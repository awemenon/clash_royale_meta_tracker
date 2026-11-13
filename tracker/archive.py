"""Archive brute d'un passage, au format `ARCHIVE_FORMAT` = jsonl.gz (M16, D9).

Une ligne JSON par enregistrement, chacune avec un champ `kind` :
- `{"kind": "meta", ...}`            : run_id, started_at, git_sha, config_hash, trigger
- `{"kind": "ranking_page", "page": n, "body": {...}}`
- `{"kind": "battle", "observer": tag, "body": {...}}`   (MVP : combats retenus nouveaux ;
                                                         J0 : voir `kind: battlelog`)
- `{"kind": "battlelog", "tag": tag, "status": 200, "body": [...]}`  (J0 seulement : log complet)
- `{"kind": "player", "tag": tag, "status": 200, "entries": n, "battle_ids": [...],
   "ignored_types": {"riverRacePvP": 2}}`  (manifeste par joueur)

L'écriture est en flux (gzip incrémental) pour ne pas tout garder en mémoire.

À implémenter : T7.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


class ArchiveWriter:
    def __init__(self, path: Path) -> None:
        self.path = path

    def __enter__(self) -> ArchiveWriter:
        raise NotImplementedError("T7")

    def __exit__(self, *exc: object) -> None:
        raise NotImplementedError("T7")

    def write(self, kind: str, **fields: Any) -> None:
        raise NotImplementedError("T7")

    @property
    def bytes_written(self) -> int:
        """Taille compressée du fichier (→ `archive_bytes`)."""
        raise NotImplementedError("T7")


def read_archive(path: Path):
    """Itère les enregistrements d'une archive (rejeu, reconstruction P2)."""
    raise NotImplementedError("T7")


def release_tag_for(started_at) -> str:
    """D9 : `archive-AAAA-MM` à partir de la date UTC de début du passage."""
    raise NotImplementedError("T7")
