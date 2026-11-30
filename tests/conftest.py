import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from stepwise.shopdb import build
from stepwise.tools import default_tools


@pytest.fixture(scope="session")
def db(tmp_path_factory):
    return build(tmp_path_factory.mktemp("db") / "shop.sqlite")


@pytest.fixture(scope="session")
def tools(db):
    return default_tools(db, ROOT / "data/docs")


def j(**kw) -> str:
    return json.dumps(kw)
