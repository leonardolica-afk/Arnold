"""Mock browser driver for deterministic testing and headless execution."""

from __future__ import annotations

import time
from .._types import ActionKind, BrowserAction, BrowserObservation, VerificationResult
from .base import BrowserDriver


class MockBrowserDriver(BrowserDriver):
    """Simulates a browser state machine for testing Observe → Execute → Verify."""

    def __init__(self, initial_url: str = "http://localhost/test") -> None:
        self.url = initial_url
        self.title = "Test Page"
        self.text_content = "Welcome to Arnold Test Page"
        self.input_values: dict[str, str] = {}
        self.clicked_targets: list[str] = []
        self.fail_verification_count = 0  # simulates transient failures for retry testing

    async def observe(self) -> BrowserObservation:
        return BrowserObservation(
            url=self.url,
            title=self.title,
            text_content=self.text_content,
            timestamp=time.time(),
        )

    async def execute(self, action: BrowserAction) -> None:
        if action.kind == ActionKind.NAVIGATE:
            self.url = action.target
        elif action.kind == ActionKind.FILL:
            self.input_values[action.target] = action.value
            self.text_content += f" {action.target}={action.value}"
        elif action.kind == ActionKind.CLICK:
            self.clicked_targets.append(action.target)
            if action.target == "submit":
                self.text_content += " Submitted Successfully"

    async def verify(self, action: BrowserAction) -> VerificationResult:
        if self.fail_verification_count > 0:
            self.fail_verification_count -= 1
            return VerificationResult(False, "Transient verification failure")

        if action.kind == ActionKind.ASSERT_TEXT:
            passed = action.value in self.text_content
            return VerificationResult(passed, "Text found" if passed else "Text missing")
        if action.kind == ActionKind.CLICK:
            passed = action.target in self.clicked_targets
            return VerificationResult(passed, "Clicked" if passed else "Not clicked")
        return VerificationResult(True, "Action completed")