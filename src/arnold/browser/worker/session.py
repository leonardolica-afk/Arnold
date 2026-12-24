"""browser-use session wrapper: start/stop, observe, execute typed actions, verify.

Isolation and restrictions (see docs/ARCHITECTURE.md, "Browser boundary"):
* a fresh, Arnold-only Chromium profile per session (deleted on stop); never
  the user's own browser profile, cookies or sessions;
* Playwright's Chromium is launched by explicit path (browser-use would
  otherwise try to install one), with its default extensions disabled
  (they are downloaded from the internet), downloads off, no granted
  permissions, telemetry and cloud features off;
* navigation is restricted to the allowed domains (browser-use's security
  watchdog) *and* checked by Arnold's own policy before and after actions;
* only these browser-use tools are used: click, input, select_dropdown,
  send_keys(Enter), scroll, navigate, go_back. ``evaluate`` (arbitrary JS),
  file upload/read/write, web search and extraction LLM calls are excluded.
  The only JavaScript run is Arnold's own fixed read-only snippets below.
* the live view (``frame``) only reads: a JPEG of the viewport (CDP ``Page.captureScreenshot``)
  and the boxes of the elements on it (``DOM.getBoxModel``); the highlights are drawn by
  Arnold's window over the picture, never into the page.
"""
from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from .pages import candidate_kind, clean_label, page_signature

EXCLUDED_TOOLS = ["evaluate", "upload_file", "write_file", "read_file", "replace_file", "search", "extract",
                  "screenshot", "save_as_pdf", "find_elements", "search_page", "find_text", "dropdown_options",
                  "switch", "close", "done"]

# browser-use lists only the elements within 1000 px of the view. On docs.python.org's library index that
# was 71 of 329 elements and no "json" link: neither system could pick the module from the page. The worker
# observes 20 screens instead (observing took the same ~250 ms) and marks what is near the view, which
# System 2's capped list and the live view take first.
OBSERVE_BEYOND_VIEW_PX = 20000
NEAR_VIEW_PX = 1000


def _widen_observation() -> None:
    """Make browser-use's DOM service (created lazily by its DOM watchdog) observe beyond the view."""
    try:
        from browser_use.browser.watchdogs import dom_watchdog
        from browser_use.dom.service import DomService
    except ImportError:          # another browser-use layout: its default (1000 px) stays
        return
    if getattr(dom_watchdog.DomService, "_arnold_wide", False):
        return

    class WideDomService(DomService):
        _arnold_wide = True

        def __init__(self, *args, **kwargs):
            kwargs.setdefault("viewport_threshold", OBSERVE_BEYOND_VIEW_PX)
            super().__init__(*args, **kwargs)

    dom_watchdog.DomService = WideDomService


PAGE_JS = """(() => ({
  url: location.href, title: document.title, ready: document.readyState,
  scroll_y: Math.round(window.scrollY || 0), view_h: Math.round(window.innerHeight || 0),
  scroll_max: Math.max(0, Math.round((document.documentElement ? document.documentElement.scrollHeight : 0)
                                     - window.innerHeight)),
  text: (document.body ? document.body.innerText : '').slice(0, 20000)
}))()"""

ELEMENT_JS = """function() {
  const el = this; const out = {value: null, options: null, checked: null, disabled: !!el.disabled};
  if ('value' in el && el.tagName !== 'BUTTON' && el.tagName !== 'A') out.value = String(el.value ?? '');
  if (el.tagName === 'SELECT') {
    out.options = Array.from(el.options).map(o => o.text.trim()).slice(0, 60);
    out.value = el.selectedIndex >= 0 ? el.options[el.selectedIndex].text.trim() : '';
  }
  if (el.type === 'checkbox' || el.type === 'radio') out.checked = !!el.checked;
  if (el.isContentEditable) out.value = el.innerText.slice(0, 200);
  return out;
}"""


NO_NAVIGATION_SENTINEL = "navigation-disabled.invalid"
PROFILE_PREFIX = "browser-use-user-data-dir-arnold-"
HEADLESS_VIEWPORT = {"width": 1280, "height": 800}   # CSS pixels of a headless page


def _remove_tree(path: Path, attempts: int = 10) -> bool:
    """Delete a profile directory; Chromium may hold file locks for a moment after exit."""
    for _ in range(attempts):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return True
        time.sleep(0.3)
    return False


def domain_patterns(domains: list[str], allow_loopback: bool) -> list[str]:
    """browser-use ``allowed_domains`` patterns.

    browser-use treats an *empty* list as "allow everything", so when nothing
    is allowed a never-resolving sentinel domain keeps the watchdog closed.
    """
    patterns: list[str] = []
    for d in domains:
        d = d.strip().lower().lstrip("*.")
        if d:
            patterns += [d, f"*.{d}"]
    if allow_loopback:
        patterns += ["127.0.0.1", "localhost"]
    return patterns or [NO_NAVIGATION_SENTINEL]


def _near(node, top: int, bottom: int) -> bool:
    """Within NEAR_VIEW_PX of the visible part of the page (True when the position is unknown)."""
    pos = getattr(node, "absolute_position", None)
    if pos is None or bottom <= top:
        return True
    return pos.y + pos.height >= top - NEAR_VIEW_PX and pos.y <= bottom + NEAR_VIEW_PX


BROWSER_GONE = ("The browser stopped (its window was closed, or it crashed). Run the task again: Arnold "
                "starts the browser again first.")


class BrowserWorkerSession:
    def __init__(self, log) -> None:
        self.log = log
        self.bs = None
        self.tools = None
        self.ActionModel = None
        self.profile_dir: Optional[Path] = None
        self.headless = True
        self.allowed: list[str] = []
        self.allow_loopback = False
        self._last_selector: dict[int, object] = {}
        self._last_cands: list[dict] = []
        self.focus: dict = {}                       # the element the current step acts on (live view)

    @property
    def running(self) -> bool:
        return self.bs is not None

    async def start(self, headless: bool, executable_path: str, data_dir: str, allowed: list[str],
                    allow_loopback: bool) -> dict:
        from browser_use import BrowserProfile, BrowserSession, Tools

        _widen_observation()
        if not executable_path or not Path(executable_path).is_file():
            raise RuntimeError("Chromium for automation was not found. Run scripts/setup_runtimes.py "
                               "(it installs Playwright's Chromium).")
        base = Path(data_dir)
        base.mkdir(parents=True, exist_ok=True)
        for stale in base.glob(PROFILE_PREFIX + "*"):   # left behind by a crashed worker
            _remove_tree(stale)
        # browser-use copies any Chrome profile whose path lacks this marker into the system
        # temp folder (and never deletes the copy); with the marker it uses our directory.
        self.profile_dir = Path(tempfile.mkdtemp(prefix=PROFILE_PREFIX, dir=str(base)))
        self.headless = headless
        self.allowed = list(allowed)
        self.allow_loopback = allow_loopback
        profile = BrowserProfile(
            headless=headless, executable_path=executable_path, user_data_dir=str(self.profile_dir),
            keep_alive=False, enable_default_extensions=False, accept_downloads=False, auto_download_pdfs=False,
            permissions=[], allowed_domains=domain_patterns(allowed, allow_loopback), captcha_solver=False,
            demo_mode=False, highlight_elements=not headless, wait_between_actions=0.1,
            minimum_wait_page_load_time=0.2, wait_for_network_idle_page_load_time=0.4,
            downloads_path=str(self.profile_dir / "blocked-downloads"),
            # headless takes the whole screen otherwise (3840 x 2160 on a 4K display): tiny text in the live
            # view and four times the pixels in every screenshot
            **({"viewport": dict(HEADLESS_VIEWPORT)} if headless else {}),
        )
        t0 = time.perf_counter()
        self.bs = BrowserSession(browser_profile=profile)
        await self.bs.start()
        self.tools = Tools(exclude_actions=EXCLUDED_TOOLS)
        self.ActionModel = self.tools.registry.create_action_model()
        return {"start_s": round(time.perf_counter() - t0, 2),
                "tools": sorted(self.tools.registry.registry.actions.keys())}

    def set_allowed(self, allowed: list[str], allow_loopback: bool) -> None:
        """Change the domain restriction (per task); browser-use's watchdog reads it on every navigation."""
        self.allowed = list(allowed)
        self.allow_loopback = allow_loopback
        if self.bs is not None:
            self.bs.browser_profile.allowed_domains = domain_patterns(self.allowed, allow_loopback)

    async def stop(self) -> None:
        bs, self.bs = self.bs, None
        if bs is not None:
            try:
                await asyncio.wait_for(bs.kill(), timeout=15)
            except Exception as exc:  # noqa: BLE001
                self.log(f"browser shutdown: {type(exc).__name__}: {exc}")
        if self.profile_dir is not None:
            if not await asyncio.to_thread(_remove_tree, self.profile_dir):
                self.log(f"could not fully delete the browser profile {self.profile_dir}")
            self.profile_dir = None

    async def alive(self) -> bool:
        """Whether the browser still answers. Closed (its window) or crashed, browser-use keeps the session
        object, and its next page read raised "Expected at least one handler to return a non-None result"."""
        if self.bs is None:
            return False
        try:
            return await asyncio.wait_for(self._evaluate("1+1"), timeout=5) == 2
        except Exception:  # noqa: BLE001 - no CDP session, a closed connection, a timeout: not alive
            return False

    # -- observation -----------------------------------------------------------
    async def _cdp(self):
        return await self.bs.get_or_create_cdp_session()

    async def _evaluate(self, expression: str):
        cdp = await self._cdp()
        result = await cdp.cdp_client.send.Runtime.evaluate(
            params={"expression": expression, "returnByValue": True}, session_id=cdp.session_id)
        return (result.get("result") or {}).get("value")

    async def _element_state(self, backend_node_id: int) -> dict:
        cdp = await self._cdp()
        try:
            resolved = await cdp.cdp_client.send.DOM.resolveNode(params={"backendNodeId": backend_node_id},
                                                                session_id=cdp.session_id)
            object_id = resolved["object"]["objectId"]
            result = await cdp.cdp_client.send.Runtime.callFunctionOn(
                params={"objectId": object_id, "functionDeclaration": ELEMENT_JS, "returnByValue": True},
                session_id=cdp.session_id)
            return (result.get("result") or {}).get("value") or {}
        except Exception:  # noqa: BLE001 - element vanished or lives in another frame
            return {}

    async def frame(self, max_links: int = 40) -> Optional[dict]:
        """The live view: the viewport as a JPEG and the boxes of its links and of the element the
        current step acts on (CSS pixels of the viewport). Read-only; None when nothing is open."""
        if self.bs is None:
            return None
        cdp = await self._cdp()
        send, sid = cdp.cdp_client.send, cdp.session_id
        shot = await send.Page.captureScreenshot(params={"format": "jpeg", "quality": 62,
                                                         "optimizeForSpeed": True}, session_id=sid)
        metrics = await send.Page.getLayoutMetrics(session_id=sid)
        view = metrics.get("cssVisualViewport") or metrics.get("visualViewport") or {}
        width, height = float(view.get("clientWidth") or 0), float(view.get("clientHeight") or 0)
        focus = dict(self.focus or {})
        boxes = []
        cands = list(self._last_cands or [])
        links = [c for c in cands if c.get("href") and c.get("id") != focus.get("id")]
        links = [c for c in links if c.get("near", True)] + [c for c in links if not c.get("near", True)]
        wanted = [c for c in cands if c.get("id") == focus.get("id")] + links[:max_links]
        for cand in wanted:
            node = (self._last_selector or {}).get(cand["id"])
            if node is None:
                continue
            try:
                model = await send.DOM.getBoxModel(params={"backendNodeId": node.backend_node_id}, session_id=sid)
            except Exception:  # noqa: BLE001 - gone, or in another frame
                continue
            quad = (model.get("model") or {}).get("border") or []
            if len(quad) < 8:
                continue
            xs, ys = quad[0::2], quad[1::2]
            x, y, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
            if w < 2 or h < 2 or x > width or y > height or x + w < 0 or y + h < 0:
                continue
            target = cand["id"] == focus.get("id")
            boxes.append({"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1),
                          "kind": "target" if target else "link", "label": str(cand.get("label", ""))[:60],
                          "action": focus.get("type", "") if target else ""})
        return {"jpeg": shot.get("data", ""), "width": width, "height": height, "boxes": boxes,
                "focus": focus}

    async def observe(self) -> dict:
        t0 = time.perf_counter()
        try:
            state = await self.bs.get_browser_state_summary(include_screenshot=False)
        except Exception:
            if not await self.alive():
                raise RuntimeError(BROWSER_GONE) from None
            raise
        page = await self._evaluate(PAGE_JS) or {}
        url = page.get("url") or state.url
        title = page.get("title") if page.get("title") is not None else state.title
        candidates = []
        top = int(page.get("scroll_y") or 0)
        bottom = top + int(page.get("view_h") or 0)
        selector = state.dom_state.selector_map if state.dom_state else {}
        self._last_selector = dict(selector)
        for index, node in selector.items():
            attrs = node.attributes or {}
            tag = (node.tag_name or "").lower()
            ax = node.ax_node
            role = attrs.get("role") or (ax.role if ax and ax.role not in (None, "generic", "none") else "") or ""
            input_type = attrs.get("type", "").lower() if tag == "input" else ""
            kind = candidate_kind(tag, input_type, role, attrs.get("contenteditable") in ("", "true"))
            text = ""
            try:
                text = node.get_all_children_text(max_depth=4)
            except Exception:  # noqa: BLE001
                pass
            label = clean_label(ax.name if ax else None, attrs.get("aria-label"), attrs.get("title"),
                                attrs.get("placeholder"), attrs.get("alt"), text, attrs.get("name"),
                                attrs.get("value") if kind == "click" else None, attrs.get("id"))
            in_form, method = False, ""
            parent = node.parent_node
            depth = 0
            while parent is not None and depth < 25:
                if (parent.tag_name or "").lower() == "form":
                    in_form = True
                    method = (parent.attributes or {}).get("method", "get").lower()
                    break
                parent = parent.parent_node
                depth += 1
            cand = {"id": int(index), "kind": kind, "tag": tag, "role": role, "label": label,
                    "input_type": input_type, "name": attrs.get("name", ""),
                    "placeholder": attrs.get("placeholder", ""), "in_form": in_form, "form_method": method,
                    "disabled": "disabled" in attrs or attrs.get("aria-disabled") == "true",
                    "download": "download" in attrs and tag == "a", "checked": None,
                    "near": _near(node, top, bottom)}
            href = attrs.get("href")
            if href and not href.lower().startswith(("javascript:", "#")):
                cand["href"] = urljoin(url, href)
            if kind in ("fill", "select") or input_type in ("checkbox", "radio"):
                live = await self._element_state(node.backend_node_id)
                if live.get("value") is not None:
                    cand["value"] = live["value"]
                if live.get("options") is not None:
                    cand["options"] = live["options"]
                if live.get("checked") is not None:
                    cand["checked"] = live["checked"]
                if live.get("disabled"):
                    cand["disabled"] = True
            candidates.append(cand)
        self._last_cands = candidates
        text = page.get("text") or ""
        scroll_y, scroll_max = int(page.get("scroll_y") or 0), int(page.get("scroll_max") or 0)
        return {"url": url, "title": title or "", "text": text, "candidates": candidates,
                "scroll_y": scroll_y, "scroll_max": scroll_max,
                "signature": page_signature(url, title or "", text, scroll_y),
                "observe_ms": round((time.perf_counter() - t0) * 1000, 1)}

    # -- actions ---------------------------------------------------------------
    async def execute(self, action: dict, timeout_s: float) -> dict:
        """Run one validated typed action. Returns ``{"ok", "error", "elapsed_ms"}``."""
        kind = action["type"]
        label = next((c.get("label", "") for c in (self._last_cands or []) if c.get("id") == action.get("element")), "")
        self.focus = {"id": action.get("element"), "type": kind, "label": str(label)[:60], "at": time.time()}
        params: Optional[dict] = None
        if kind == "click":
            params = {"click": {"index": action["element"]}}
        elif kind == "type":
            params = {"input": {"index": action["element"], "text": action.get("text") or "", "clear": True}}
        elif kind == "select":
            params = {"select_dropdown": {"index": action["element"], "text": action.get("text") or ""}}
        elif kind == "press_enter":
            params = {"send_keys": {"keys": "Enter"}}
        elif kind in ("scroll_down", "scroll_up"):
            params = {"scroll": {"down": kind == "scroll_down", "pages": 0.8}}
        elif kind == "navigate":
            params = {"navigate": {"url": action["url"], "new_tab": False}}
        elif kind == "go_back":
            params = {"go_back": {}}
        t0 = time.perf_counter()
        if kind == "wait":
            await asyncio.sleep(1.0)
            return {"ok": True, "error": "", "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
        if params is None:
            return {"ok": False, "error": f"unsupported action {kind}", "elapsed_ms": 0.0}
        try:
            result = await self.tools.act(self.ActionModel(**params), browser_session=self.bs,
                                          action_timeout=timeout_s)
            error = result.error or ""
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - reported as a failed action
            error = f"{type(exc).__name__}: {exc}"
        return {"ok": not error, "error": error[:400], "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}

    async def verify(self, action: dict, before: dict, after: dict) -> dict:
        """Check that the action had the effect it should have had."""
        kind = action["type"]
        changed = before.get("signature") != after.get("signature")
        result = {"page_changed": changed, "ok": True, "detail": ""}
        by_id = {c["id"]: c for c in after.get("candidates", [])}
        if kind == "type" and action.get("element") in by_id:
            value = by_id[action["element"]].get("value")
            if value is not None and value.strip() != (action.get("text") or "").strip():
                result.update(ok=False, detail=f"field contains {value!r} instead of the typed text")
        elif kind == "select" and action.get("element") in by_id:
            value = by_id[action["element"]].get("value")
            if value is not None and value.strip().lower() != (action.get("text") or "").strip().lower():
                result.update(ok=False, detail=f"selected option is {value!r}")
        elif kind == "navigate":
            if not after.get("url", "").startswith(action.get("url", "")[:30]) and not changed:
                result.update(ok=False, detail="the page did not change after navigation")
        elif kind in ("scroll_down", "scroll_up") and not changed:
            edge = "bottom" if kind == "scroll_down" else "top"
            result.update(ok=False, detail=f"the page did not scroll (already at the {edge}; everything is visible)")
        elif kind == "click" and not changed:
            result["detail"] = "no visible change after the click"
        return result
