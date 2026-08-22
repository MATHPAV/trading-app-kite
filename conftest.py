"""
Root conftest.py — registers the --integration CLI flag and marker.
"""

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--integration",
        action="store_true",
        default=False,
        help="Run integration tests that require live Kite credentials.",
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "integration: mark test as requiring live Kite credentials (skipped by default)",
    )


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--integration", default=False):
        skip_integration = pytest.mark.skip(
            reason="Pass --integration to run live credential tests"
        )
        for item in items:
            if "integration" in item.keywords:
                item.add_marker(skip_integration)


@pytest.fixture(autouse=True)
def _reset_news_client_cache():
    """Reset the news client cache between tests."""
    import news.finnhub_client as mod
    if hasattr(mod, "_daily_cache"):
        mod._daily_cache.clear()
    if hasattr(mod, "_daily_call_count"):
        mod._daily_call_count[0] = getattr(mod, "date", date).min
        mod._daily_call_count[1] = 0
    if hasattr(mod, "_last_call_time"):
        mod._last_call_time = 0.0
    yield

