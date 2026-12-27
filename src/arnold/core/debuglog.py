"""The "Copy Full Conversation (Debug)" action: the whole chat plus a diagnostic header, for bug reports.

The header is JSON: Arnold's version, the CORE (reasoning mode, model, runtime state, context) and the
auxiliary subsystems (decision model, voice, browser, search, visuals), the hardware summary and the
recent warnings/errors from the notifications. Then every message with its role, time, status and
timing. API keys never appear (they are not in any of these), and the text goes through the same
redaction as the logs. Nothing is sent anywhere: it goes to the clipboard when the user clicks.
"""
from __future__ import annotations

import datetime as _dt
import json

from ..visual import records
from . import about
from .logsetup import redact


def header(services) -> dict:
    cfg = services.config
    rt = services.runtime
    mode = cfg.get("reasoning.mode", "disabled")
    core: dict = {"mode": mode}
    if mode == "local":
        from ..models.registry import display_name
        core.update(model=display_name(rt.model) if rt.model else "", state=rt.state,
                    ctx_size=cfg.get("reasoning.local.ctx_size"), gpu_layers=cfg.get("reasoning.local.gpu_layers"))
    elif mode == "api":
        profile = cfg.active_api_profile()
        core.update(profile=profile.get("name") if profile else "", model=profile.get("model") if profile else "")
    hw = services.hardware
    notices = [{"level": n.level, "source": n.source, "title": n.title, "detail": n.detail[:240],
                "time": _dt.datetime.fromtimestamp(n.ts).strftime("%H:%M:%S")}
               for n in services.notices.items() if n.level in ("warning", "error")][:12]
    return {"arnold": about.version_label(), "stage": about.STAGE,
            "exported": _dt.datetime.now().replace(microsecond=0).isoformat(), "core": core,
            "auxiliary": {"decision": services.decision.state or "stopped", "voice": services.voice.describe(),
                          "browser": services.browser.session_state, "search": cfg.get("search.mode"),
                          "visuals": cfg.get("visual.mode"), "cortex": _cortex(services)},
            "hardware": hw.summary() if hw is not None else "not detected",
            "recent_warnings": notices}


def _cortex(services) -> dict:
    """The Conversational Cortex: its switches, and its model and state when it runs."""
    cfg, cortex = services.config, getattr(services, "cortex", None)
    out = {"enabled": cfg.get("cortex.enabled"), "small_talk": cfg.get("cortex.small_talk"),
           "openers": cfg.get("cortex.openers"), "narrate": cfg.get("cortex.narrate")}
    if cortex is not None:
        from ..models.registry import display_name
        out.update(state=cortex.state, model=display_name(cortex.model) if cortex.model else "",
                   device=cortex.device_note)
    return out


def conversation_debug(services, conversation) -> str:
    lines = ["# Arnold debug log", "```json", json.dumps(header(services), indent=2, ensure_ascii=False), "```", "",
             f"## Conversation: {conversation.title} ({conversation.id}, {len(conversation.messages)} messages)", ""]
    for m in conversation.messages:
        meta = [m.get("status", "ok")]
        for key, fmt in (("backend", "{}"), ("tokens_per_s", "{} tok/s"), ("first_token_s", "first token {}s"),
                         ("elapsed_s", "total {}s"), ("finish_reason", "finish {}"), ("error_kind", "error {}"),
                         ("via", "via {}")):
            if m.get(key) not in (None, ""):
                meta.append(fmt.format(m[key]))
        for record in records.of(m):
            meta.append(f"visual {record['spec'].get('kind', '?')}")
        route = m.get("route") if isinstance(m.get("route"), dict) else {}
        if m.get("by") == "cortex":
            meta.append(f"answered by the Conversational Cortex ({route.get('why') or 'small talk'})")
        elif route:
            meta.append(f"route {route.get('by')}: {route.get('why')}")
        if route.get("first_word_s") is not None:
            meta.append(f"first word {route['first_word_s']} s")
        lines.append(f"[{m.get('ts', '')}] {m.get('role', '?')} ({', '.join(meta)})")
        said, times = m.get("opener_lines") or ([m["opener"]] if m.get("opener") else []), m.get("opener_times") or []
        for i, line in enumerate(said):                 # what the Cortex said before the reply, and when
            at = f" {times[i]:.1f} s" if i < len(times) else (f" {m['opener_s']:.1f} s" if i == 0 and
                                                                m.get("opener_s") is not None else "")
            lines.append(f"  Cortex{at}: {line}")
        lines.append(m.get("content", "") or "(empty)")
        lines.append("")
    return redact("\n".join(lines))
