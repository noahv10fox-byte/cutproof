from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutproof.feed import load_feed


@pytest.fixture
def example_path() -> Path:
    return ROOT / "examples" / "posture.json"


@pytest.fixture
def example_feed(example_path):
    return load_feed(example_path)


@pytest.fixture
def minimal_feed() -> dict:
    return {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [
            {
                "id": "h1",
                "name": "h1",
                "reachable_accounts": ["a1"],
                "local_admin_accounts": ["a1"],
            }
        ],
        "groups": [
            {
                "id": "g1",
                "name": "g1",
                "is_high_privilege": True,
                "members": ["a1"],
            }
        ],
        "shares": [
            {
                "id": "s1",
                "path": "\\\\h1\\s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {
                "id": "c1",
                "type": "remove_membership",
                "account": "a1",
                "group": "g1",
                "cost": 1,
            }
        ],
    }
