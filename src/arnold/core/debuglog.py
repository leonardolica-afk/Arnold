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
                          "visuals": cfg.get("visual.mode")},
            "hardware": hw.summary() if hw is not None else "not detected",
            "recent_warnings": notices}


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
        if isinstance(m.get("visual"), dict):
            meta.append(f"visual {(m['visual'].get('spec') or {}).get('kind', '?')}")
        lines.append(f"[{m.get('ts', '')}] {m.get('role', '?')} ({', '.join(meta)})")
        lines.append(m.get("content", "") or "(empty)")
        lines.append("")
    return redact("\n".join(lines))
