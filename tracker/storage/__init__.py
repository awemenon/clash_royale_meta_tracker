"""Couche de stockage : une interface (`Storage`), deux implémentations.

- `FileStorage` (J0, tests) : un répertoire de fichiers JSON, aucune dépendance.
- `PostgresStorage` (MVP) : Supabase Postgres via psycopg 3 (`SUPABASE_DB_URL`).

Les tests de contrat (`tests/test_storage_contract.py`) tournent sur les deux.
"""

from tracker.storage.base import Storage


def open_storage(kind: str, location: str | None = None) -> Storage:
    """`kind` = "files" (location = répertoire) ou "postgres" (location ignorée : env)."""
    if kind == "files":
        from tracker.storage.files import FileStorage

        if not location:
            raise ValueError("FileStorage exige un répertoire")
        return FileStorage(location)
    if kind == "postgres":
        from tracker.storage.postgres import PostgresStorage

        return PostgresStorage()
    raise ValueError(f"stockage inconnu : {kind!r}")


__all__ = ["Storage", "open_storage"]
