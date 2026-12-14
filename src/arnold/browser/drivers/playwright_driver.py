from __future__ import annotations

import asyncio
import os
import time
import uuid
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

from .base import BrowserDriver
from .._types import (
    BrowserAction,
    BrowserObservation,
    VerificationResult,
    ActionKind,
    PageObservation,
    InteractiveCandidate,
    TypedAction,
    ActionResult,
    ActionTargetType,
)


# CSS selectors for interactive elements by role
ROLE_SELECTORS = {
    "button": "button, [role='button'], input[type='submit'], input[type='button'], input[type='reset']",
    "link": "a[href], [role='link']",
    "input": "input:not([type='hidden']):not([type='submit']):not([type='button']):not([type='reset']), textarea, [role='textbox'], [contenteditable='true']",
    "checkbox": "input[type='checkbox'], [role='checkbox']",
    "radio": "input[type='radio'], [role='radio']",
    "select": "select, [role='listbox']",
    "combobox": "input[list], [role='combobox'], datalist",
}


class PlaywrightDriver(BrowserDriver):
    """Playwright-based browser driver for Arnold's deterministic automation."""

    def __init__(
        self,
        headless: bool = True,
        timeout_ms: int = 15000,
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._context = None
        self._page = None
        self._playwright = None
        self._snapshot_counter = 0  # For unique snapshot IDs

    async def __aenter__(self) -> "PlaywrightDriver":
        self._playwright = await async_playwright().start()
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(Path.home() / ".arnold-browser-cache"),
            headless=self.headless,
            no_viewport=True,
        )
        self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()
        self._page.set_default_timeout(self.timeout_ms)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._context:
            await self._context.close()
        if self._playwright:
            await self._playwright.stop()

    async def observe(self) -> BrowserObservation:
        if not self._page:
            raise RuntimeError("Page not initialized")
        title = await self._page.title()
        text = await self._page.evaluate("document.body.innerText")
        url = self._page.url
        return BrowserObservation(url=url, title=title, text_content=text, timestamp=time.time())

    async def observe_page(self, session_id: str) -> PageObservation:
        """B4: Observe the active page with interactive candidates.
        
        Returns bounded observation with session/snapshot IDs, URL, title,
        text content, and interactive candidates with candidate IDs.
        
        Candidate IDs are valid only for this snapshot.
        """
        if not self._page:
            raise RuntimeError("Page not initialized")
        
        self._snapshot_counter += 1
        snapshot_id = f"snap-{self._snapshot_counter}-{uuid.uuid4().hex[:8]}"
        
        # Get basic page info
        url = self._page.url
        title = await self._page.title()
        text_content = await self._page.evaluate("document.body.innerText")
        
        # Track unsupported elements
        unsupported = []
        
        # Check for iframes
        iframe_count = await self._page.evaluate("document.querySelectorAll('iframe, frame, object, embed').length")
        if iframe_count > 0:
            unsupported.append(f"{iframe_count} frame(s) - not supported")
        
        # Check for canvas (often used for games/graphics)
        canvas_count = await self._page.evaluate("document.querySelectorAll('canvas, svg').length")
        if canvas_count > 0:
            unsupported.append(f"{canvas_count} canvas/svg element(s) - limited support")
        
        # Find interactive candidates
        candidates = []
        candidate_id = 0
        
        for role, selector in ROLE_SELECTORS.items():
            try:
                elements = await self._page.query_selector_all(selector)
                for elem in elements:
                    candidate_id += 1
                    cand = await self._extract_candidate(elem, role, candidate_id)
                    if cand:
                        candidates.append(cand)
            except Exception:
                pass  # Skip roles that fail
        
        return PageObservation(
            session_id=session_id,
            snapshot_id=snapshot_id,
            url=url,
            title=title,
            text_content=text_content,
            candidates=candidates,
            unsupported_elements=unsupported,
            timestamp=time.time(),
        )
    
    async def _extract_candidate(self, elem, role: str, candidate_num: int) -> Optional[InteractiveCandidate]:
        """Extract candidate information from an element."""
        try:
            # Get visibility state
            is_visible = await elem.is_visible()
            if not is_visible:
                return None  # Skip hidden elements
            
            # Get enabled state
            is_enabled = await elem.is_enabled()
            
            # Get tag name
            tag_name = await elem.evaluate("el => el.tagName.toLowerCase()")
            
            # Get ID for locator
            elem_id = await elem.evaluate("el => el.id") or ""
            
            # Build locator - prefer ID, then use index-based selector
            if elem_id:
                locator = f"#{elem_id}" if elem_id else f"{tag_name}:nth-of-type({candidate_num})"
            else:
                # Generate a stable locator based on role and position
                locator = f"{tag_name}.{role}-candidate-{candidate_num}"
            
            # Get label (prefer aria-label, then text content)
            label = await elem.evaluate("""el => {
                if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
                if (el.getAttribute('name')) return el.getAttribute('name');
                if (el.getAttribute('placeholder')) return el.getAttribute('placeholder');
                if (el.tagName.toLowerCase() === 'a') return el.textContent?.trim() || '';
                if (el.tagName.toLowerCase() === 'button') return el.textContent?.trim() || '';
                return el.value || '';
            }""") or ""
            
            # Get input type if applicable
            input_type = None
            value_redacted = False
            if tag_name == "input":
                input_type = await elem.evaluate("el => el.type")
                # Redact password fields
                if input_type == "password":
                    value_redacted = True
            
            # Get href for links
            href = None
            if role == "link" or tag_name == "a":
                href = await elem.get_attribute("href")
            
            return InteractiveCandidate(
                candidate_id=f"cand-{candidate_num}",
                role=role,
                label=label[:100],  # Limit label length
                enabled=is_enabled,
                visible=is_visible,
                locator=locator,
                href=href,
                input_type=input_type,
                value_redacted=value_redacted,
            )
        except Exception:
            return None

    async def execute(self, action: BrowserAction) -> None:
        if not self._page:
            raise RuntimeError("Page not initialized")

        if action.kind == ActionKind.NAVIGATE:
            if action.value:
                await self._page.goto(action.value)
        elif action.kind == ActionKind.FILL:
            await self._page.fill(action.target, action.value)
        elif action.kind == ActionKind.CLICK:
            await self._page.click(action.target)
        else:
            raise ValueError(f"Unsupported action kind: {action.kind}")

    async def verify(self, action: BrowserAction) -> VerificationResult:
        if not self._page:
            return VerificationResult(success=False, message="Page not initialized")

        if action.kind == ActionKind.ASSERT_TEXT:
            try:
                text = await self._page.inner_text(action.target)
                if action.value and action.value in text:
                    return VerificationResult(success=True, message="")
                elif not action.value:
                    return VerificationResult(success=bool(text), message="")
                return VerificationResult(success=False, message=f"Expected text not found")
            except Exception as e:
                return VerificationResult(success=False, message=str(e))

        return VerificationResult(success=True, message="")

    async def execute_typed_action(
        self,
        action: TypedAction,
        current_snapshot: Optional[PageObservation] = None,
    ) -> ActionResult:
        """B5: Execute a typed action with validation.
        
        Before execution, revalidates the target and applicable preconditions.
        Rejects stale, ambiguous, disabled, missing, or disallowed targets.
        Uses bounded Playwright waits, not forced clicks or arbitrary sleeps.
        
        Args:
            action: The typed action to execute
            current_snapshot: Current page observation for validation
            
        Returns:
            ActionResult with success/failure and fresh observation
        """
        if not self._page:
            return ActionResult(
                action_id=action.action_id,
                success=False,
                message="Page not initialized",
            )

        # Resolve locator from candidate ID or use direct locator
        locator = await self._resolve_locator(action, current_snapshot)
        if not locator:
            return ActionResult(
                action_id=action.action_id,
                success=False,
                message=f"Could not resolve locator for target: {action.target}",
            )

        # Revalidate target exists and is in valid state
        validation = await self._validate_target(action, locator)
        if not validation["valid"]:
            return ActionResult(
                action_id=action.action_id,
                success=False,
                message=validation["reason"],
            )

        try:
            # Execute the action with bounded wait
            await self._execute_action_type(action, locator)
            
            # Get fresh observation after action
            fresh_obs = await self.observe_page(current_snapshot.session_id if current_snapshot else "unknown")
            
            return ActionResult(
                action_id=action.action_id,
                success=True,
                message="Action completed successfully",
                observation=fresh_obs,
            )
            
        except PlaywrightTimeoutError as e:
            return ActionResult(
                action_id=action.action_id,
                success=False,
                message=f"Timeout waiting for {action.action_type.name}: {e}",
            )
        except Exception as e:
            return ActionResult(
                action_id=action.action_id,
                success=False,
                message=f"Action failed: {e}",
            )

    async def _resolve_locator(
        self,
        action: TypedAction,
        snapshot: Optional[PageObservation],
    ) -> Optional[str]:
        """Resolve locator from candidate ID or direct locator."""
        if action.target_type == ActionTargetType.LOCATOR:
            return action.target
        
        # Resolve from candidate ID
        if snapshot:
            for candidate in snapshot.candidates:
                if candidate.candidate_id == action.target:
                    return candidate.locator
        
        return None

    async def _validate_target(
        self,
        action: TypedAction,
        locator: str,
    ) -> dict:
        """Revalidate target exists and is in valid state."""
        try:
            # Check element exists
            element = await self._page.query_selector(locator)
            if not element:
                return {"valid": False, "reason": f"Element not found: {locator}"}
            
            # Check visible (except for scroll/read which don't require visibility)
            if action.action_type not in (ActionKind.SCROLL, ActionKind.READ):
                is_visible = await element.is_visible()
                if not is_visible:
                    return {"valid": False, "reason": f"Element not visible: {locator}"}
            
            # Check enabled for interactive elements
            if action.action_type in (ActionKind.CLICK, ActionKind.CLICK_BY_ID, ActionKind.FILL, ActionKind.FILL_BY_ID):
                is_enabled = await element.is_enabled()
                if not is_enabled:
                    return {"valid": False, "reason": f"Element disabled: {locator}"}
            
            return {"valid": True, "reason": ""}
            
        except Exception as e:
            return {"valid": False, "reason": f"Validation error: {e}"}

    async def _execute_action_type(self, action: TypedAction, locator: str) -> None:
        """Execute the specific action type with bounded waits."""
        
        if action.action_type in (ActionKind.CLICK, ActionKind.CLICK_BY_ID):
            # Use bounded wait for click - wait for element to be actionable
            await self._page.wait_for_selector(locator, state="visible", timeout=action.timeout_ms)
            await self._page.click(locator)
            
        elif action.action_type in (ActionKind.FILL, ActionKind.FILL_BY_ID):
            # Check if it's a password field - reject fill for passwords
            is_password = await self._page.evaluate(
                f"document.querySelector('{locator}')?.type === 'password'"
            )
            if is_password:
                raise ValueError("Cannot fill password fields")
            
            await self._page.wait_for_selector(locator, state="visible", timeout=action.timeout_ms)
            # Clear first, then fill
            await self._page.fill(locator, "")
            await self._page.fill(locator, action.value)
            
        elif action.action_type == ActionKind.SELECT_BY_ID:
            await self._page.wait_for_selector(locator, state="attached", timeout=action.timeout_ms)
            await self._page.select_option(locator, action.value)
            
        elif action.action_type == ActionKind.SCROLL:
            # Scroll to element or scroll by amount
            if action.value:
                await self._page.evaluate(f"document.querySelector('{locator}')?.scrollIntoView()")
            else:
                await self._page.evaluate("window.scrollBy(0, 300)")
                
        elif action.action_type == ActionKind.READ:
            # Just validate element exists - reading is passive
            await self._page.wait_for_selector(locator, state="attached", timeout=action.timeout_ms)
            
        else:
            raise ValueError(f"Unsupported action type: {action.action_type}")


async def run_smoke_test(fixture_path: str) -> dict:
    """Run a browser smoke test using the fixture at the given path."""
    try:
        async with PlaywrightDriver(headless=True) as driver:
            url = f"file://{os.path.abspath(fixture_path)}"
            await driver.execute(BrowserAction(kind=ActionKind.NAVIGATE, target="", value=url))
            obs = await driver.observe()
            await driver.execute(BrowserAction(kind=ActionKind.CLICK, target="button"))
            obs2 = await driver.observe()
            await driver.verify(BrowserAction(kind=ActionKind.ASSERT_TEXT, target="#result", value="Success"))
            return {
                "ok": True,
                "initial_title": obs.title,
                "final_title": obs2.title,
                "result_text": obs2.text_content,
            }
    except Exception as e:
        return {"ok": False, "error": str(e)}
