from __future__ import annotations
import pytest
from polo.memory import MemoryStore


@pytest.fixture
def memory(tmp_path):
    return MemoryStore(str(tmp_path / "polo-test.sqlite3"))
