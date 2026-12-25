"""The browser task loop and the two-speed router.

For every step: observe -> route -> validate -> (approve) -> execute -> verify.

Routes, in order, for router mode ``hybrid``:
    deterministic  explicit URL / exactly-matching quoted term (no model)
    decision       System 1 (Laya), only above the routing threshold
    reasoning      System 2 (the configured local or API model)
    stop           nothing could decide: the task stops and asks the user
Other modes: ``reasoning`` (System 2 only), ``decision`` (deterministic +
System 1, no System 2) and ``deterministic`` (rules only); they exist to
measure each layer in the benchmark.

DONE from System 1 or the rules is *verified* by System 2 when available
(Laya is known to stop early); without System 2 the task ends with the page
title/excerpt as the answer and the caller must verify it.

Further rules (all measured in scripts/benchmark_browser.py):
* opening the task's start page is setup, done identically for every router;
* the rules may declare completion only in the rules-only router;
* an action that failed or was blocked on a page is never re-proposed by the
  fast routes (they escalate instead), identified by what the target is, not
  by its id (ids change after re-rendering);
* hybrid + information goal: after an action loads a new page, System 2
  checks whether that page already answers the goal (System 1 is a
  page-action classifier and can confidently walk away from the answer).
"""
from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse
from statistics import median
from typing import Awaitable, Callable, Optional

from ..policy import ALLOW, APPROVE, DENY, action_permission, normalize_url, validate_navigation_target
from .decider import Decider
from .pages import summarize_action
from .reasoner import Reasoner
from .rules import deterministic_step, goal_urls, is_information_goal

Emit = Callable[[dict], None]
Approve = Callable[[dict, str], Awaitable[bool]]

LOOP_LIMIT = 3
MAX_CONSECUTIVE_FAILURES = 3
# "done" claims the check rejected in a row with no action in between (a task once said "done"
# fifteen times on the same page until its step budget ran out)
DONE_REJECTED_LIMIT = 3
OBSERVE_TIMEOUT_S = 30.0
REASONING_STEP_TIMEOUT_S = 150.0   # one System 2 step; normally 2-8 s with a local model


def needs_navigation(obs: dict) -> bool:
    """A blank page offers System 1 nothing to choose from (Laya cannot type a URL): go to System 2."""
    url = str(obs.get("url") or "")
    return url in ("", "about:blank") or url.startswith(("about:", "chrome://newtab")) or not obs.get("candidates")
NAVIGATING_ACTIONS = ("click", "navigate", "press_enter", "go_back")


def _percentile(values: list[float], pct: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    k = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[k], 1)


class TaskRunner:
    def __init__(self, session, task: dict, emit: Emit, approve: Approve) -> None:
        self.session = session
        self.task = task
        self.emit = emit
        self.approve = approve
        self.goal = task["goal"]
        self.mode = task.get("mode", "read_only")
        self.router = task.get("router", "hybrid")
        self.allowed = list(task.get("allowed_domains") or [])
        self.allow_loopback = bool(task.get("allow_loopback"))
        self.max_steps = int(task.get("max_steps", 20))
        self.action_timeout = float(task.get("action_timeout_s", 20))
        self.time_budget_s = float(task.get("timeout_s", 300))
        self.started = time.perf_counter()
        self.approval_wait_s = 0.0
        self.reasoner = Reasoner(task["reasoning"]) if task.get("reasoning") else None
        self.decider = Decider(task["decision"]) if task.get("decision") else None
        self.history: list[dict] = []
        self._failed: set[tuple] = set()      # actions that failed or were blocked on a given page
        self._no_effect: set[tuple] = set()   # actions that took effect; repeating them changes nothing
        self._not_answered: set = set()       # page signatures System 2 already found do not answer the goal
        self._answer_checks = (self.router == "hybrid" and self.reasoner is not None
                               and is_information_goal(self.goal))
        self.metrics = {"steps": 0, "routes": {"deterministic": 0, "decision": 0, "reasoning": 0},
                        "escalations": 0, "failed_actions": 0, "policy_blocks": 0, "approvals": 0,
                        "verification_ms": 0.0, "step_ms": [], "observe_ms": [], "decision_ms": [],
                        "reasoning_ms": [], "system1_abstentions": 0, "setup_ms": None, "answer_checks": 0,
                        "redundant_proposals": 0}

    # -- helpers -------------------------------------------------------------------
    def _uses(self, layer: str) -> bool:
        return {"hybrid": True, "reasoning": layer == "reasoning",
                "decision": layer in ("deterministic", "decision"),
                "deterministic": layer == "deterministic"}.get(self.router, False)

    def _step_event(self, **fields) -> None:
        self.emit({"event": "step", "task_id": self.task["id"], **fields})

    def result(self, status: str, answer: str = "", error: str = "") -> dict:
        """The task outcome reported to the GUI (also used when the task is cancelled)."""
        if status == "failed" and not error:
            error = "The task did not complete."
        return {"status": status, "answer": answer, "error": error if status != "succeeded" else "",
                "metrics": self._final_metrics()}

    async def _observe(self) -> dict:
        obs = await asyncio.wait_for(self.session.observe(), timeout=OBSERVE_TIMEOUT_S)
        self.metrics["observe_ms"].append(obs["observe_ms"])
        return obs

    def _over_budget(self) -> bool:
        return time.perf_counter() - self.started - self.approval_wait_s > self.time_budget_s

    def _final_metrics(self) -> dict:
        m = dict(self.metrics)
        m["routes"] = dict(m["routes"])
        step_ms = list(m.pop("step_ms"))
        m["total_s"] = round(time.perf_counter() - self.started, 2)
        m["approval_wait_s"] = round(self.approval_wait_s, 2)
        m["step_ms_median"] = round(median(step_ms), 1) if step_ms else None
        m["step_ms_p90"] = _percentile(step_ms, 90)
        for key in ("observe_ms", "decision_ms", "reasoning_ms"):
            values = list(m.pop(key))
            m[key.replace("_ms", "_ms_median")] = round(median(values), 1) if values else None
            m[key.replace("_ms", "_calls")] = len(values)
        m["verification_ms"] = round(m["verification_ms"], 1)
        if self.reasoner is not None:
            m["structured_output"] = self.reasoner.structured
        return m

    # -- routing ---------------------------------------------------------------------
    @staticmethod
    def _key(obs: dict, action: dict, signature: Optional[str] = None) -> tuple:
        """Identity of an action on a page state. Element ids change whenever the page is
        re-rendered, so the target is identified by what it is (kind, label, link), looked up in
        ``obs``; ``signature`` overrides the page state (default: ``obs``'s)."""
        target = None
        if action.get("element") is not None:
            c = next((c for c in obs.get("candidates", []) if c["id"] == action["element"]), None)
            target = (c.get("kind"), c.get("label"), c.get("href")) if c else ("missing", action["element"])
        return (signature or obs.get("signature"), action.get("type"), target, action.get("text"), action.get("url"))

    def _done_rejected_here(self, obs: dict) -> bool:
        return obs.get("signature") in self._not_answered or any(
            h.get("summary") == "claimed done" and h.get("signature") == obs.get("signature") for h in self.history)

    async def _route(self, obs: dict) -> tuple[Optional[dict], str, dict]:
        info: dict = {}
        if self._uses("deterministic"):
            # Only the rules-only router lets the rules declare completion; otherwise a model
            # decides whether unquoted parts of the goal ("... and save") are still open.
            action = deterministic_step(self.goal, obs, self.history, self.task.get("start_url", ""),
                                        allow_done=self.router == "deterministic")
            if action is not None and self._key(obs, action) in (self._failed | self._no_effect):
                info["rules"] = "skipped: the rule repeats an action that already failed or took effect here"
            elif action is not None:
                return action, "deterministic", info
        note = ""
        if self._uses("decision") and self.decider is not None and needs_navigation(obs):
            info["system1"] = {"why": "skipped: a blank page needs navigation, which only System 2 can choose"}
        elif self._uses("decision") and self.decider is not None:
            try:
                decision = await self.decider.decide(self.goal, obs, self.history, mode=self.mode)
                self.metrics["decision_ms"].append(decision.get("rtt_ms") or 0.0)
                info["system1"] = {k: decision.get(k) for k in ("operation", "operation_probability",
                                                                  "target_probability", "confidence",
                                                                  "latency_ms", "rtt_ms", "checkpoint")}
                action, why = self.decider.to_action(decision, obs, self.goal, self.history)
                verdict, why_not = self._validate(action, obs) if action is not None else (ALLOW, "")
                if verdict == DENY:
                    # checked before anything else: a step the mode forbids (typing in read-only) used to cost
                    # a System 2 call for its text and then a policy block, on every page with a search box
                    why += f"; not allowed here: {why_not}"
                    action = None
                if action is not None and action.get("type") == "type" and action.get("text") is None:
                    if self.reasoner is not None and self._uses("reasoning"):
                        candidate = next((c for c in obs["candidates"] if c["id"] == action["element"]), {})
                        t0 = time.perf_counter()
                        action["text"] = await self.reasoner.text_for(self.goal, obs, candidate)
                        self.metrics["reasoning_ms"].append(round((time.perf_counter() - t0) * 1000, 1))
                        why += "; text from System 2"
                    else:
                        action = None
                        why += "; no text available without System 2"
                if action is not None and self._key(obs, action) in self._failed:
                    action = None
                    why += "; it repeats an action that already failed here"
                elif action is not None and self._key(obs, action) in self._no_effect:
                    action = None
                    why += "; it repeats an action that already took effect here"
                info["system1"]["why"] = why
                if action is not None:
                    action["reason"] = why
                    return action, "decision", info
                self.metrics["system1_abstentions"] += 1
                if decision.get("operation") == "DONE" and not self._done_rejected_here(obs):
                    return {"type": "done", "reason": why, "unverified": True}, "decision", info
                note = f"The fast decision model abstained: {why}."
            except Exception as exc:  # noqa: BLE001 - System 1 failure escalates, never fails the task
                info["system1_error"] = f"{type(exc).__name__}: {exc}"[:200]
                note = "The fast decision model is unavailable for this step."
        if self._uses("reasoning") and self.reasoner is not None:
            if self.router == "hybrid" and ("system1" in info or "system1_error" in info):
                self.metrics["escalations"] += 1
            t0 = time.perf_counter()
            action = await self._reason(self.goal, obs, self.history, self.mode, self.allowed, note)
            self.metrics["reasoning_ms"].append(round((time.perf_counter() - t0) * 1000, 1))
            if action.get("type") not in ("done", "fail") and self._key(obs, action) in self._no_effect:
                # Re-ask once instead of executing a step that already took effect on this page state.
                self.metrics["redundant_proposals"] += 1
                by_id = {c["id"]: c for c in obs["candidates"]}
                repeat_note = (f"Your proposal ({summarize_action(action, by_id)}) was already done on this page "
                               "and would change nothing. Do not repeat it: choose the next step, or reply done "
                               "if PAGE_TEXT shows that the goal is complete.")
                t0 = time.perf_counter()
                action = await self._reason(self.goal, obs, self.history, self.mode, self.allowed,
                                                    f"{note} {repeat_note}".strip())
                self.metrics["reasoning_ms"].append(round((time.perf_counter() - t0) * 1000, 1))
            return action, "reasoning", info
        return None, "stop", info

    async def _reason(self, *args):
        """One System 2 step with a deadline: a reasoning model slowed to a crawl (a full GPU paging
        into system RAM) used to leave the task looking frozen with no explanation."""
        try:
            return await asyncio.wait_for(self.reasoner.decide(*args), timeout=REASONING_STEP_TIMEOUT_S)
        except asyncio.TimeoutError:
            raise RuntimeError(f"The reasoning model took more than {REASONING_STEP_TIMEOUT_S:.0f} s for one step. "
                               "If the GPU memory is full (for example the decision model on the GPU next to a "
                               "large reasoning model), Windows pages it into system RAM and everything slows "
                               "down; set Settings → Decision device to CPU or load a smaller model.") from None

    def _validate(self, action: dict, obs: dict) -> tuple[str, str]:
        kind = action.get("type")
        if kind == "navigate":
            ok, reason = validate_navigation_target(action.get("url", ""), self.allowed, self.allow_loopback)
            return (ALLOW, "") if ok else (DENY, reason)
        if kind in ("click", "type", "select", "press_enter"):
            if not isinstance(action.get("element"), int):
                return DENY, "No element id was given."
            candidate = next((c for c in obs["candidates"] if c["id"] == action["element"]), None)
            if kind in ("type", "select") and candidate is not None:
                expected = "fill" if kind == "type" else "select"
                if candidate["kind"] != expected:
                    return DENY, f"Element {action['element']} is a {candidate['kind']} element, not {expected}."
            if kind == "select" and candidate is not None and candidate.get("options"):
                wanted = (action.get("text") or "").strip().lower()
                if wanted not in {o.strip().lower() for o in candidate["options"]}:
                    return DENY, f"'{action.get('text') or ''}' is not an option; options: {candidate['options'][:15]}"
            # a link's own address is checked before the click, like a typed address (the browser's watchdog
            # stopped it only afterwards, on about:blank or on Chrome's error page, whichever came first)
            href = str((candidate or {}).get("href") or "")
            if kind == "click" and href.lower().startswith(("http://", "https://")):
                ok, reason = validate_navigation_target(href, self.allowed, self.allow_loopback)
                if not ok:
                    return DENY, f"the link goes to {urlparse(href).hostname or href[:80]}: {reason}"
            return action_permission(action, candidate, self.mode)
        return action_permission(action, None, self.mode)

    async def _verify_done(self, obs: dict, proposed: dict) -> tuple[bool, str, str]:
        """Return (finished, answer, missing)."""
        if self.reasoner is None or not self._uses("reasoning"):
            answer = proposed.get("answer") or f"{obs.get('title', '')} — {(obs.get('text') or '')[:300]}"
            return True, answer, ""
        t0 = time.perf_counter()
        verdict = await self.reasoner.verify(self.goal, obs, self.history)
        self.metrics["verification_ms"] += (time.perf_counter() - t0) * 1000
        return verdict["satisfied"], verdict["answer"], verdict["missing"]

    async def _ask_approval(self, action: dict, summary: str, why: str) -> bool:
        self.metrics["approvals"] += 1
        t0 = time.perf_counter()
        try:
            return await self.approve(action | {"summary": summary}, why)
        finally:
            self.approval_wait_s += time.perf_counter() - t0

    # -- main loop -----------------------------------------------------------------------
    async def run(self) -> dict:
        """Run the task. Cancellation propagates (``asyncio.CancelledError``);
        the caller reports it with :meth:`result`."""
        self.started = time.perf_counter()
        try:
            status, answer, error = await self._loop()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - reported, never hidden
            status, answer, error = "failed", "", f"{type(exc).__name__}: {exc}"[:500]
        finally:
            for client in (self.reasoner, self.decider):
                if client is not None:
                    try:
                        await client.close()
                    except Exception:  # noqa: BLE001
                        pass
        return self.result(status, answer, error)

    async def _loop(self) -> tuple[str, str, str]:
        if self.router in ("reasoning", "hybrid") and self.reasoner is None:
            return "failed", "", "This router needs a reasoning model, but none is available."
        if self.router == "decision" and self.decider is None:
            return "failed", "", "System 1 (decision model) is not running."
        repeat: dict[tuple, int] = {}
        failures = 0
        note_missing = ""
        rejected_done = 0
        named = goal_urls(self.goal)
        start_url = normalize_url(self.task.get("start_url") or "") or (named[0] if named else "")
        if start_url:
            # Opening the page the user named (start page, else the first URL in the goal) is task
            # setup, identical for every router.
            ok, why = validate_navigation_target(start_url, self.allowed, self.allow_loopback)
            if not ok:
                return "failed", "", f"The start page is not allowed: {why}"
            t0 = time.perf_counter()
            result = await self.session.execute({"type": "navigate", "url": start_url}, self.action_timeout)
            obs = await self._observe()
            self.metrics["setup_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            self.history.append({"n": 0, "route": "setup", "action": {"type": "navigate", "url": start_url},
                                 "summary": f"open the start page {start_url}", "ok": result["ok"],
                                 "error": result["error"], "page_changed": True})
            self._step_event(n=0, route="setup", action={"type": "navigate", "url": start_url},
                             summary=f"open the start page {start_url}", ok=result["ok"], error=result["error"],
                             latency_ms=self.metrics["setup_ms"], url=obs.get("url"), title=obs.get("title"))
            self.emit({"event": "page", "url": obs.get("url"), "title": obs.get("title"),
                       "candidates": len(obs.get("candidates", []))})
            if not result["ok"]:
                return "failed", "", f"Could not open the start page: {result['error']}"
        else:
            obs = await self._observe()
        for step in range(1, self.max_steps + 1):
            if self._over_budget():
                return "failed", "", f"Time budget exhausted ({self.time_budget_s:.0f}s)." + (
                    f" Still missing: {note_missing}" if note_missing else "")
            self.metrics["steps"] = step
            t_step = time.perf_counter()
            action, route, info = await self._route(obs)
            if action is None:
                error = ("No route could decide the next step (rules did not match"
                         + (", System 1 abstained" if info.get("system1") else "")
                         + (", no reasoning model" if self.reasoner is None else "") + "). Please guide me.")
                self._step_event(n=step, route="stop", action={"type": "stop"}, ok=False, error=error, info=info)
                return "failed", "", error
            self.metrics["routes"][route] = self.metrics["routes"].get(route, 0) + 1
            if action["type"] == "navigate":
                action["url"] = normalize_url(action.get("url") or "")
            by_id = {c["id"]: c for c in obs["candidates"]}
            summary = summarize_action(action, by_id)
            public_action = {k: v for k, v in action.items() if not k.startswith("_")}
            if action["type"] == "fail":
                error = action.get("answer") or action.get("reason") or "The model gave up."
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False,
                                 error=error, info=info)
                return "failed", "", error
            if action["type"] == "done":
                finished, final, missing = await self._verify_done(obs, action)
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=finished,
                                 verify={"satisfied": finished, "missing": missing}, info=info,
                                 latency_ms=round((time.perf_counter() - t_step) * 1000, 1))
                if finished:
                    return "succeeded", final, ""
                note_missing = missing
                rejected_done += 1
                if rejected_done >= DONE_REJECTED_LIMIT:
                    return "failed", "", (f"Stopped: the model said the task was done {rejected_done} times in a row, "
                                          f"but the check found it was not. Still missing: {missing or 'unknown'}")
                self.history.append({"n": step, "route": route, "action": public_action, "summary": "claimed done",
                                     "ok": False, "error": f"not done yet: {missing}", "page_changed": False,
                                     "signature": obs.get("signature")})
                continue
            verdict, why = self._validate(action, obs)
            if verdict == DENY:
                self.metrics["policy_blocks"] += 1
                self._failed.add(self._key(obs, action))
                failures += 1
                self.history.append({"n": step, "route": route, "action": public_action, "summary": summary,
                                     "ok": False, "error": f"blocked by policy: {why}", "page_changed": False})
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False,
                                 error=f"Blocked by policy: {why}", info=info)
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    return "failed", "", f"Stopped after repeated blocked/failed actions (last: {why})"
                continue
            if verdict == APPROVE and not await self._ask_approval(public_action, summary, why):
                error = f"You declined: {summary} ({why})"
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False,
                                 error=error, info=info)
                return "failed", "", error
            key = self._key(obs, action)
            repeat[key] = repeat.get(key, 0) + 1
            if repeat[key] >= LOOP_LIMIT:
                error = f"Stopped: the same action was repeated {LOOP_LIMIT} times without progress ({summary})."
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False, error=error,
                                 info=info)
                return "failed", "", error
            result = await self.session.execute(action, self.action_timeout)
            after = await self._observe()
            check = await self.session.verify(action, obs, after)
            ok = result["ok"] and check["ok"]
            if ok:
                rejected_done = 0
            after_url = after.get("url", "") or ""
            before_url = obs.get("url", "") or ""
            stopped = after_url.startswith(("about:blank", "chrome-error:")) and \
                not before_url.startswith(("about:", "chrome-error:"))
            if stopped:
                # browser-use's domain watchdog replaced a disallowed page with about:blank, or stopped its
                # request so Chrome shows its error page (which also follows a page that could not load)
                self.metrics["policy_blocks"] += 1
                self._failed.add(key)
                failures += 1
                error = ("The action led outside the allowed domains; the browser blocked it."
                         if after_url.startswith("about:") else
                         "The page the action opened was blocked or could not be loaded; the browser went back.")
                self.history.append({"n": step, "route": route, "action": public_action, "summary": summary,
                                     "ok": False, "error": error, "page_changed": False})
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False, error=error,
                                 info=info)
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    return "failed", "", error
                await self.session.execute({"type": "navigate", "url": before_url}, self.action_timeout)
                obs = await self._observe()
                continue
            nav_ok, nav_why = (True, "") if after_url.startswith(("about:blank", "chrome-error:")) else \
                validate_navigation_target(after_url, self.allowed, self.allow_loopback)
            if not nav_ok:
                self.metrics["policy_blocks"] += 1
                error = f"Policy violation after the action: {nav_why}"
                self._step_event(n=step, route=route, action=public_action, summary=summary, ok=False, error=error,
                                 info=info, url=after_url)
                return "failed", "", error
            if not ok:
                self.metrics["failed_actions"] += 1
                self._failed.add(key)
                failures += 1
            else:
                failures = 0
                if action["type"] in ("type", "select") or (
                        action["type"] in ("click", "press_enter") and not check["page_changed"]):
                    # Repeating it on the resulting page state would change nothing.
                    self._no_effect.add(self._key(obs, action, signature=after.get("signature")))
            entry = {"n": step, "route": route, "action": public_action, "summary": summary, "ok": ok,
                     "error": (result["error"] or check["detail"]) if not ok else "",
                     "page_changed": check["page_changed"], "term": action.get("term")}
            self.history.append(entry)
            step_ms = round((time.perf_counter() - t_step) * 1000, 1)
            self.metrics["step_ms"].append(step_ms)
            self._step_event(n=step, route=route, action=public_action, summary=summary, ok=ok,
                             error=entry["error"], page_changed=check["page_changed"], latency_ms=step_ms,
                             action_ms=result["elapsed_ms"], url=after_url, title=after.get("title"), info=info,
                             reason=action.get("reason", ""))
            self.emit({"event": "page", "url": after_url, "title": after.get("title"),
                       "candidates": len(after.get("candidates", []))})
            obs = after
            if ok and check["page_changed"] and action["type"] in NAVIGATING_ACTIONS and self._answer_checks:
                # Hybrid + information goal: System 2 checks whether the new page already answers it
                # (System 1 is a page-action classifier and may walk away from the answer).
                self.metrics["answer_checks"] += 1
                t_check = time.perf_counter()
                finished, final, missing = await self._verify_done(obs, {"type": "done"})
                self._step_event(n=step, route="reasoning", action={"type": "check"},
                                 summary="check whether this page answers the goal", ok=finished,
                                 verify={"satisfied": finished, "missing": missing},
                                 latency_ms=round((time.perf_counter() - t_check) * 1000, 1))
                if finished:
                    return "succeeded", final, ""
                self._not_answered.add(obs.get("signature"))   # a System 1 DONE here needs no second check
                note_missing = missing
            if failures >= MAX_CONSECUTIVE_FAILURES:
                return "failed", "", f"Stopped after {failures} consecutive failed actions (last: {entry['error']})."
        return "failed", "", f"Step budget exhausted ({self.max_steps} steps)." + (
            f" Still missing: {note_missing}" if note_missing else "")

