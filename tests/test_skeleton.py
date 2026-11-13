"""Le squelette s'importe et les points d'entrée répondent à --check sans secret ni réseau."""

import subprocess
import sys

import pytest

from conftest import FIXTURES


@pytest.mark.parametrize("module", ["tracker.collect", "tracker.quality", "tracker.probe"])
def test_entry_point_check(module):
    out = subprocess.run(
        [sys.executable, "-m", module, "--check"], capture_output=True, text=True, check=True
    )
    assert "ok" in out.stdout


def test_storage_factory():
    from tracker.storage import open_storage
    from tracker.storage.files import FileStorage

    assert isinstance(open_storage("files", "/tmp/x"), FileStorage)
    with pytest.raises(ValueError):
        open_storage("sqlite")


def test_postgres_storage_hides_dsn():
    from tracker.storage.postgres import PostgresStorage

    assert "pw" not in repr(PostgresStorage("postgresql://u:pw@host/db"))


def test_fixtures_shape(fixture):
    """Garde-fou : les fixtures restent au format de l'API (voir fixtures/README.md)."""
    page = fixture("ranking_page_1.json")
    assert {"items", "paging"} <= page.keys()
    assert all({"tag", "rank", "eloRating"} <= p.keys() for p in page["items"])
    for path in FIXTURES.glob("battlelog_*.json"):
        log = fixture(path.name)
        assert isinstance(log, list) and log
        assert all({"type", "battleTime", "team", "opponent"} <= e.keys() for e in log)
    assert len(fixture("battlelog_8QVU2CGL.json")) == 25
