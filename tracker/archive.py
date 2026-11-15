"""Archive brute d'un passage, au format `ARCHIVE_FORMAT` = jsonl.gz (M16, D9).

Une ligne JSON par enregistrement, chacune avec un champ `kind` :
- `{"kind": "meta", ...}`            : run_id, started_at, git_sha, config_hash, trigger,
                                       gh_run_id, gh_run_attempt, fatal ; depuis D35 (2) aussi
                                       `http` (colonnes requests_total, http_attempts, http_429,
                                       http_5xx, http_timeout, retries_total de `collection_runs`
                                       et `requests_failed`) et `merge_conflicts_intra_run`.
                                       Archives antérieures sans ces champs : toujours lisibles.
- `{"kind": "ranking_page", "page": n, "body": {...}}`
- `{"kind": "battle", "observer": tag, "body": {...}}`   (MVP : combats retenus nouveaux ;
                                                         J0 : voir `kind: battlelog`)
- `{"kind": "battlelog", "tag": tag, "status": 200, "body": [...]}`  (J0 seulement : log complet)
- `{"kind": "player", "tag": tag, "status": 200, "entries": n, "battle_ids": [...],
   "ignored_types": {"riverRacePvP": 2}}`  (manifeste par joueur)

L'écriture est en flux (gzip incrémental) pour ne pas tout garder en mémoire.

"""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

from tracker import config

# Types d'enregistrement connus (voir docstring du module). Un `kind` inconnu est refusé
# pour qu'une faute de frappe ne produise pas une archive illisible au rejeu.
KINDS = ("meta", "ranking_page", "battle", "battlelog", "player")

_SUPPORTED_FORMAT = "jsonl.gz"


def _check_format() -> None:
    if config.ARCHIVE_FORMAT != _SUPPORTED_FORMAT:
        raise NotImplementedError(f"ARCHIVE_FORMAT {config.ARCHIVE_FORMAT!r} non pris en charge")


def _json_default(value: Any) -> Any:
    """Datetimes (ex. `started_at` de `meta`) en ISO-8601 UTC ; refuse le reste (tuples = listes)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("datetime sans fuseau : UTC attendu")
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    raise TypeError(f"valeur non sérialisable dans l'archive : {type(value).__name__}")


class ArchiveWriter:
    """Écriture en flux d'une archive jsonl.gz. Usage : `with ArchiveWriter(path) as w: w.write(...)`.

    Sortie déterministe : en-tête gzip sans date ni nom de fichier (mêmes enregistrements →
    mêmes octets), lignes JSON compactes en UTF-8, clés dans l'ordre d'insertion.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._raw: IO[bytes] | None = None
        self._gz: gzip.GzipFile | None = None
        self.records_written = 0

    def __enter__(self) -> ArchiveWriter:
        _check_format()
        if self._raw is not None:
            raise RuntimeError("archive déjà ouverte")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._raw = open(self.path, "wb")  # noqa: SIM115 (fermé dans __exit__)
        self._gz = gzip.GzipFile(filename="", mode="wb", fileobj=self._raw, mtime=0)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._gz is not None:
            self._gz.close()
            self._gz = None
        if self._raw is not None:
            self._raw.close()
            self._raw = None

    def write(self, kind: str, **fields: Any) -> None:
        if self._gz is None:
            raise RuntimeError("archive non ouverte (utiliser `with ArchiveWriter(...)`)")
        if kind not in KINDS:
            raise ValueError(f"kind inconnu : {kind!r}")
        record = {"kind": kind, **fields}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), default=_json_default)
        self._gz.write(line.encode("utf-8") + b"\n")
        self.records_written += 1

    @property
    def bytes_written(self) -> int:
        """Taille compressée du fichier (→ `archive_bytes`).

        Exacte une fois l'archive fermée ; pendant l'écriture, octets déjà vidés sur disque.
        """
        if self._raw is not None:
            return self._raw.tell()
        return self.path.stat().st_size if self.path.exists() else 0


def read_archive(path: Path) -> Iterator[dict[str, Any]]:
    """Itère les enregistrements d'une archive (rejeu, reconstruction P2)."""
    _check_format()
    with gzip.open(Path(path), "rt", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict) or "kind" not in record:
                raise ValueError(f"ligne {line_no} : enregistrement sans `kind`")
            yield record


def release_tag_for(started_at: datetime) -> str:
    """D9 : `archive-AAAA-MM` à partir de la date UTC de début du passage."""
    if started_at.tzinfo is None:
        raise ValueError("started_at doit être timezone-aware (UTC)")
    utc = started_at.astimezone(timezone.utc)
    return f"{config.ARCHIVE_RELEASE_PREFIX}{utc:%Y-%m}"
