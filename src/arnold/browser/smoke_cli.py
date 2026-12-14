"""CLI helper for browser smoke tests, run in a child process.

Usage:
    python -m arnold.browser.smoke_cli fixture <path>
    python -m arnold.browser.smoke_cli test

Outputs a single JSON line with the test result.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True), flush=True)


def _fail(kind: str, message: str, detail: str = "") -> None:
    _emit({"ok": False, "error": message, "kind": kind, "detail": detail})


def _add_project_root() -> None:
    """Add the Arnold project root to sys.path."""
    here = Path(__file__).resolve()
    root = here.parent.parent.parent  # Go up 3 levels to project root
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def write_fixture(output_path: str) -> dict:
    """Write the HTML fixture to the given path."""
    try:
        from arnold.browser.fixture import HTML_FIXTURE
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(HTML_FIXTURE)
        return {"ok": True, "fixture_path": output_path}
    except Exception as e:
        return {"ok": False, "error": f"Could not write fixture: {e}"}


async def run_smoke_test(fixture_path: str) -> dict:
    """Run the browser smoke test using Playwright."""
    try:
        from arnold.browser.drivers.playwright_driver import PlaywrightDriver
        from arnold.browser._types import BrowserAction, ActionKind

        async with PlaywrightDriver(headless=True) as driver:
            url = f"file://{os.path.abspath(fixture_path)}"
            await driver.execute(BrowserAction(kind=ActionKind.NAVIGATE, target="", value=url))
            obs = await driver.observe()
            await driver.execute(BrowserAction(kind=ActionKind.CLICK, target="#action-btn"))
            obs2 = await driver.observe()
            await driver.execute(BrowserAction(kind=ActionKind.CLICK, target="#action-btn"))
            result_verify = await driver.verify(BrowserAction(kind=ActionKind.ASSERT_TEXT, target="#result", value="Success"))
            if not result_verify.success:
                return {"ok": False, "error": f"Verification failed: {result_verify.message}"}
            return {
                "ok": True,
                "initial_title": obs.title,
                "final_title": obs2.title,
                "result_text": obs2.text_content,
            }
    except Exception as e:
        return {"ok": False, "error": f"Smoke test failed: {e}"}


def main(argv: list[str]) -> int:
    _add_project_root()

    if len(argv) < 2:
        _fail("invalid", "Expected: smoke_cli.py <command> [args...]")
        return 2

    command = argv[1].lower()

    if command == "fixture":
        if len(argv) < 3:
            _fail("invalid", "Expected: smoke_cli.py fixture <output_path>")
            return 2
        result = write_fixture(argv[2])
        if result["ok"]:
            _emit(result)
            return 0
        else:
            _fail("internal", result.get("error", "Unknown error"))
            return 1

    elif command == "test":
        fixture_path = argv[2] if len(argv) > 2 else None
        if not fixture_path or not os.path.isfile(fixture_path):
            # Write fixture to temp location
            with tempfile.NamedTemporaryFile(mode="w", suffix=".html", delete=False) as f:
                from arnold.browser.fixture import HTML_FIXTURE
                f.write(HTML_FIXTURE)
                fixture_path = f.name

        try:
            result = asyncio.run(run_smoke_test(fixture_path))
            if result.get("ok"):
                _emit(result)
                return 0
            else:
                _fail("failure", result.get("error", "Unknown error"))
                return 1
        except Exception as e:
            _fail("internal", f"Smoke test failed: {e}")
            return 1

    else:
        _fail("invalid", f"Unknown command: {command}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
