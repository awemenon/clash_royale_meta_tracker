"""T34 : les données synthétiques du site (`site/test/fixtures/`) suivent `docs/snapshot.schema.json`.

Le site est construit sur ces fichiers en l'absence de `data/` : s'ils s'écartaient du schéma
`card_snapshot/2` / `card_series/2` produit par `tracker.analyze` (T54, D108), le site testerait une autre
forme que celle qu'il recevra en production. Un snapshot `/1` est gardé pour la lecture des anciens fichiers.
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
    if data["schema"].startswith("card_snapshot/"):
        assert path.stem == data["D"]
        for seg in data["segments"].values():
            assert list(seg["windows"]) == data["windows"]
            for win in seg["windows"].values():
                for c in win["cards"]:
                    assert str(c["card_id"]) in data["cards"]
                    total = c["wins"] + c["losses"] + c["draws"] + c["mirror_appearances"]
                    assert abs(total - c["appearances"]) <= 5e-6  # M33 (3), t = 5
    else:
        assert path.name == f"series-{data['season_id']}.json"


def test_fixtures_v2_and_one_v1():
    """T54 : fixtures produites en `/2` (méthode, `signal_readiness`, Σw²), plus un snapshot `/1` gardé."""
    schemas = {p.relative_to(FIXTURES).as_posix(): json.loads(p.read_text(encoding="utf-8"))["schema"] for p in FILES}
    assert schemas.pop("collect/snapshots/2026-11-12.json") == "card_snapshot/1"
    assert set(schemas.values()) == {"card_snapshot/2", "card_series/2"}
    snap = json.loads((FIXTURES / "collect" / "snapshots" / "2026-11-20.json").read_text(encoding="utf-8"))
    assert snap["thresholds"]["CARD_STATS_METHOD"] == "player_weight_v1"
    assert snap["thresholds"]["WILSON_N_MODE"] == "sum_w"
    assert any(not float(c["decks"]).is_integer() for seg in snap["segments"].values()
               for w in seg["windows"].values() for c in w["cards"])  # comptes pondérés décimaux
