from datetime import datetime, timezone

import pytest

from app.seed import seed
from app.store import MemoryStore
from app.tools import approve_source, run_pipeline

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def ingested(store):
    """Store after the steward approves the three synthetic sources and the pipeline runs once."""
    for sid in ("SRC-POLICY", "SRC-CLAIMS", "SRC-CUSTOMER"):
        approve_source(store, "data-steward", sid)
    run_pipeline(store, "data-engineer", NOW)
    return store
