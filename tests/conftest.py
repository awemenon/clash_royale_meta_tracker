import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

TAG_A = "#20RQJ8PY"
TAG_B = "#9CYV2L0G"
TAG_D = "#8QVU2CGL"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def fixture():
    return load_fixture


@pytest.fixture
def log_a():
    return load_fixture("battlelog_20RQJ8PY.json")


@pytest.fixture
def log_b():
    return load_fixture("battlelog_9CYV2L0G.json")
