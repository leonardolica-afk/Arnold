"""Diagnose the visual pipeline with a REAL local model, one JSON line per prompt (development aid).

    .venv\\Scripts\\python.exe -I scripts\\visual_diagnose.py <gguf file-name fragment> <out.jsonl> [prompt ... | @file]

USER-TRIGGERED: real local inference (the GGUF must already be in the Hugging Face cache; nothing is
downloaded). Headless and offscreen, with a temporary data dir and a session-only credential store, so
the real settings, chats and keys are never touched. Each line of <out.jsonl> holds the prompt, Arnold's
plan, every model request (budget, thinking, finish reason, reply head), the answer and the drawn spec;
each drawn spec is also written to <out>.specs/NN_<prompt>.json with an args.txt for
scripts\\visual_shots.py. "@file" reads prompts from a file, one per line ("#" lines ignored), e.g.
@scripts\\visual_prompts.txt.
"""
import json
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) < 3:
    sys.exit(__doc__)
FRAG = sys.argv[1]
OUT = Path(sys.argv[2])
PROMPTS: list = []
for arg in sys.argv[3:]:
    if arg.startswith("@"):
        PROMPTS += [ln.strip() for ln in Path(arg[1:]).read_text(encoding="utf-8").splitlines()
                    if ln.strip() and not ln.lstrip().startswith("#")]
    else:
        PROMPTS.append(arg)
if not PROMPTS:
    sys.exit("no prompts given")
TMP = Path(tempfile.mkdtemp(prefix="arnold-diag-"))
os.environ["ARNOLD_DATA_DIR"] = str(TMP / "data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("ARNOLD_AUDIO_OUTPUT", "fake")
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(errors="backslashreplace")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", stream=sys.stdout)

from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.services import Services  # noqa: E402
from arnold.visual import intent, planner  # noqa: E402
from arnold.visual.spec import _items as spec_items  # noqa: E402


class SessionKeyring:
    """Keys for this run only (never the Windows Credential Manager)."""

    def __init__(self):
        self.d = {}

    def get_password(self, s, n):
        return self.d.get((s, n))

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        if pred():
            return True
        time.sleep(0.01)
    return bool(pred())


services = Services(credentials=CredentialStore(backend=SessionKeyring()))
scan = []
services.library_scan_finished.connect(lambda n: scan.append(n))
services.start(scan_cache=True)
services.config.set("visual.mode", "auto")
wait_until(lambda: scan, 90)
entry = next((e for e in services.registry.entries()
              if FRAG.lower() in (e.get("filename") or "").lower() and not e.get("missing")), None)
if entry is None:
    services.shutdown()
    sys.exit(f"no cached GGUF matches {FRAG!r}")
print("model:", entry["filename"], flush=True)
services.load_local_model(entry["key"])
ok = wait_until(lambda: services.runtime.state in ("ready", "failed"), 300) and services.runtime.state == "ready"
print("ready:", ok, services.runtime.load_info, flush=True)
if not ok:
    services.shutdown()
    sys.exit(1)
chat = services.chat
records = []
_orig = chat.client.send


def spy(endpoint, messages, **kw):
    req = _orig(endpoint, messages, **kw)
    rec = {"t0": time.monotonic(), "stream": kw.get("stream"), "max_tokens": kw.get("max_tokens"),
           "schema": bool(kw.get("response_format")), "system": messages[0]["content"][:300],
           "user": messages[-1]["content"][:900], "n_messages": len(messages)}
    records.append(rec)

    def done(result, rec=rec):
        rec.update(elapsed=round(time.monotonic() - rec["t0"], 1), ok=result.get("ok"), kind=result.get("kind"),
                   error=result.get("error"), finish=result.get("finish_reason"),
                   reasoning_chars=len(result.get("reasoning") or ""),
                   reasoning_head=(result.get("reasoning") or "")[:400],
                   text=(result.get("text") or "")[:2500], usage=result.get("usage"))
    req.finished.connect(done)
    return req


chat.client.send = spy
specs_dir = OUT.with_name(OUT.stem + ".specs")


def on_screen(text: str):
    """The visual the window would be showing (the newest one drawn) and whether this message is about it,
    as ``ui/visual_controller.py::submit`` decides: the payload sent with the message, or None."""
    shown = next((m for m in reversed(chat.conversation.messages) if isinstance(m.get("visual"), dict)), None)
    if shown is None:
        return None
    spec = shown["visual"]["spec"]
    try:
        labels = [label for _, label, _ in spec_items(spec)]
    except (KeyError, TypeError, ValueError):
        labels = []
    if not intent.about_visual(text, spec.get("kind", ""), labels):
        return None
    return {"conversation_id": chat.conversation.id, "message_id": shown["id"], "visual_id": shown["visual"]["id"],
            "rev": shown["visual"]["rev"], "selected": None, "speed": None, "gravity": None}


shots = []
with OUT.open("w", encoding="utf-8") as fh:
    for i, text in enumerate(PROMPTS):
        records.clear()
        # One conversation, as in the window: a follow-up is sent with the visual on screen when it is about it
        visual = on_screen(text)
        current = chat.verified_visual(visual)
        previous = next((m.get("content", "") for m in reversed(chat.conversation.messages)
                         if m.get("role") == "user"), "")
        p = planner.plan(text, "auto", current, "local", previous)
        n = len(chat.conversation.messages)
        t0 = time.monotonic()
        chat.send(text, visual=visual)
        wait_until(lambda: not chat.busy, 600)
        wait_until(lambda: chat._visual_job is None, 900)
        ans = next((m for m in reversed(chat.conversation.messages) if m.get("role") == "assistant"), {})
        notices = [m["content"] for m in chat.conversation.messages[n:] if m.get("role") == "notice"]
        spec = (ans.get("visual") or {}).get("spec")
        out = {"prompt": text, "plan": [p.action, p.kind, p.panels, p.explicit], "on_screen": bool(current),
               "total_s": round(time.monotonic() - t0, 1), "answer": ans.get("content", ""),
               "visual_kind": spec and spec.get("kind"),
               "visual_types": spec and ([q.get("type") or q.get("kind") for q in spec.get("panels", [])]
                                         or spec.get("type")),
               "visual": spec, "notices": notices, "requests": [dict(r, t0=None) for r in records]}
        fh.write(json.dumps(out, ensure_ascii=True) + "\n")
        fh.flush()
        if spec:
            specs_dir.mkdir(parents=True, exist_ok=True)
            name = f"{i:02d}_" + re.sub(r"[^a-z0-9]+", "_", text.lower())[:28].strip("_")
            (specs_dir / f"{name}.json").write_text(json.dumps(spec, ensure_ascii=True, indent=1), encoding="utf-8")
            shots.append(f"{name}={specs_dir / (name + '.json')}")
        print(f"=== {text!r} plan={out['plan']} -> {out['visual_kind']} {out['visual_types']} notices={notices} "
              f"({out['total_s']}s, {len(records)} requests)", flush=True)
        for r in records:
            print(f"   req max={r['max_tokens']} schema={r['schema']} ok={r.get('ok')} kind={r.get('kind')} "
                  f"finish={r.get('finish')} {r.get('elapsed')}s think={r.get('reasoning_chars')} "
                  f"text={ascii((r.get('text') or ''))[:300]}", flush=True)
if shots:
    (specs_dir / "args.txt").write_text("\n".join(shots) + "\n", encoding="utf-8")
services.shutdown()
print("done", flush=True)
