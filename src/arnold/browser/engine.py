from __future__ import annotations

from typing import List
from ._types import BrowserAction, ExecutionResult, ExecutionStatus
from .drivers.base import BrowserDriver


class BrowserEngine:
    def __init__(self, driver: BrowserDriver, max_retries: int = 2) -> None:
        self.driver = driver
        self.max_retries = max_retries

    async def run_sequence(self, actions: List[BrowserAction]) -> ExecutionResult:
        total_attempts = 0
        for action in actions:
            attempts = 0
            success = False
            last_error = ""

            while attempts <= self.max_retries:
                attempts += 1
                total_attempts += 1
                try:
                    await self.driver.execute(action)
                    verification = await self.driver.verify(action)
                    if verification.success:
                        success = True
                        break
                    else:
                        last_error = verification.message
                except Exception as e:
                    last_error = str(e)

            if not success:
                return ExecutionResult(
                    status=ExecutionStatus.ESCALATED,
                    attempts=total_attempts,
                    error_message=f"Action {action.kind} on target '{action.target}' exhausted retries: {last_error}",
                )

        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            attempts=total_attempts,
        )
