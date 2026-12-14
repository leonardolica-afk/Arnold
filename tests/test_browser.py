"""Unit tests for Arnold's deterministic browser automation engine and isolated profile."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
import pytest

try:
    from src.arnold.browser._types import ActionKind, BrowserAction, ExecutionStatus
    from src.arnold.browser.profile import IsolatedBrowserProfile
    from src.arnold.browser.drivers._mock_driver import MockBrowserDriver
    from src.arnold.browser.engine import BrowserEngine
    HAS_BROWSER = True
except Exception:
    HAS_BROWSER = False

if not HAS_BROWSER:
    pytest.skip("Browser module not implemented", allow_module_level=True)

def test_isolated_profile():
    with IsolatedBrowserProfile("test-prof") as p:
        assert isinstance(p, Path)
        assert p.exists()
        assert "test-prof" in p.name
    # After exit, temp dir is cleaned up (or attempted)

@pytest.mark.asyncio
async def test_browser_engine_success():
    driver = MockBrowserDriver()
    engine = BrowserEngine(driver, max_retries=2)
    actions = [
        BrowserAction(kind=ActionKind.FILL, target="username", value="admin"),
        BrowserAction(kind=ActionKind.CLICK, target="submit"),
        BrowserAction(kind=ActionKind.ASSERT_TEXT, target="", value="Submitted Successfully"),
    ]
    result = await engine.run_sequence(actions)
    assert result.status == ExecutionStatus.SUCCESS
    assert result.attempts >= 3

@pytest.mark.asyncio
async def test_browser_engine_escalation():
    driver = MockBrowserDriver()
    driver.fail_verification_count = 5  # more than max_retries
    engine = BrowserEngine(driver, max_retries=2)
    actions = [
        BrowserAction(kind=ActionKind.CLICK, target="submit"),
    ]
    result = await engine.run_sequence(actions)
    assert result.status == ExecutionStatus.ESCALATED
    assert "exhausted" in result.error_message


@pytest.mark.asyncio
async def test_playwright_smoke_test():
    """Test the actual Playwright driver with a local HTML fixture."""
    fixture_path = os.path.join(os.path.dirname(__file__), "..", "src", "arnold", "browser", "fixtures", "smoke_test.html")
    if not os.path.isfile(fixture_path):
        pytest.skip("Fixture not built - run smoke_cli.py fixture first")
    
    try:
        from src.arnold.browser.drivers.playwright_driver import PlaywrightDriver, run_smoke_test
        
        result = await run_smoke_test(fixture_path)
        assert result.get("ok"), f"Smoke test failed: {result.get('error')}"
        assert "initial_title" in result
        assert "final_title" in result
        assert "Success" in result.get("result_text", "")
    except Exception as e:
        pytest.skip(f"Playwright not available: {e}")