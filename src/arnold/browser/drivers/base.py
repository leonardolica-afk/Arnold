from __future__ import annotations

from abc import ABC, abstractmethod
from .._types import BrowserAction, BrowserObservation, VerificationResult


class BrowserDriver(ABC):
    @abstractmethod
    async def observe(self) -> BrowserObservation:
        pass

    @abstractmethod
    async def execute(self, action: BrowserAction) -> None:
        pass

    @abstractmethod
    async def verify(self, action: BrowserAction) -> VerificationResult:
        pass
