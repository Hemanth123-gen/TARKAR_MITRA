"""Shared setup for the live tests."""
import os

import pytest


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Test-only: empty rate-limit counters before EACH live test (the limits themselves are unchanged)."""
    if os.environ.get("LIVE") == "1":
        from tests.scenarios.test_live_core import psql

        psql("DELETE FROM rate_limit_counters")
