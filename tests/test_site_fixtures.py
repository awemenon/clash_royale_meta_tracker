"""T34 : les données synthétiques du site (`site/test/fixtures/`) suivent `docs/snapshot.schema.json`.

Le site est construit sur ces fichiers en l'absence de `data/` : s'ils s'écartaient du schéma
`card_snapshot/1` / `card_series/1` produit par `tracker.analyze`, le site testerait une autre forme
que celle qu'il recevra en production.
"""

import json
import re
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs" / "snapshot.schema.json").read_text(encoding="utf-8"))
FIXTURES = ROOT / "site" / "test" / "fixtures"
FILES = sorted(FIXTURES.glob("*/snapshots/*.json")) + sorted(FIXTURES.glob("*/site/series-*.json"))
TAG = re.compile(r"#[0289PYLQGRJCUV]{3,}")


def test_fixtures_present():
    assert any("snapshots" in p.parts for p in FILES)
    assert any(p.name.startswith("series-") for p in FILES)


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(FIXTURES)))
def test_fixture_matches_schema(path):
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    jsonschema.validate(data, SCHEMA)
    assert not TAG.search(text)
    if data["schema"] == "card_snapshot/1":
        assert path.stem == data["D"]
        for seg in data["segments"].values():
            assert list(seg["windows"]) == data["windows"]
            for win in seg["windows"].values():
                for c in win["cards"]:
                    assert str(c["card_id"]) in data["cards"]
                    assert c["wins"] + c["losses"] + c["draws"] + c["mirror_appearances"] == c["appearances"]  # M33
    else:
        assert path.name == f"series-{data['season_id']}.json"
