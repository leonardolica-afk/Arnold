"""How Arnold's local replies came about, from the evidence it keeps (src/arnold/core/evidence.py). For Claude Code or the owner at
the command line, never for Arnold itself. It only reads.

    .venv\\Scripts\\python.exe -I scripts/read_evidence.py                    the last 3 turns, over all conversations
    .venv\\Scripts\\python.exe -I scripts/read_evidence.py --last 10          more of them
    .venv\\Scripts\\python.exe -I scripts/read_evidence.py --chat <id>        of one conversation
    .venv\\Scripts\\python.exe -I scripts/read_evidence.py --full             with every message, thought and visual whole
    .venv\\Scripts\\python.exe -I scripts/read_evidence.py --visual <id>      the newest version of one visual, as JSON

What stands there is private: it goes into no file, commit or document of the repository.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recent_limits import data_dir  # noqa: E402

SHORT = 600                                              # letters of a text without --full


def rows_of(path: Path) -> list[dict]:
    """The lines of a file; one that a crash cut off is left out."""
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("kind"):
            out.append(row)
    return out


def messages(request: dict, by_id: dict) -> list:
    """The messages of a request, with those it shares with an earlier one put back."""
    tail, chain = request.get("messages"), []
    while isinstance(tail, dict) and "as" in tail:
        chain.append(tail)
        tail = by_id.get(tail["as"], {}).get("messages")
    had = tail if isinstance(tail, list) else [{"role": "missing", "content": "(the request these belong to was not kept)"}]
    for step in reversed(chain):
        had = had[:step["first"]] + step["and"]
    return had


def short(text, full: bool) -> str:
    text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    return text if full or len(text) <= SHORT else f"{text[:SHORT]} ... ({len(text)} letters)"


def tell(row: dict, by_id: dict, full: bool) -> list[str]:
    if row["kind"] == "turn":
        reply = row.get("reply", {})
        return [f"  settings  {json.dumps(row.get('settings'), ensure_ascii=False)}", f"  reply     {short(reply.get('content', ''), full)}",
                f"  measured  {json.dumps(reply.get('metrics'), ensure_ascii=False)}", *(f"  {at:>7} s  {kind}  {short(data, full)}" for at, kind, data in row.get("events", [])),
                *(f"  log       {line}" for line in row.get("log", []))]
    if row["kind"] == "decided":
        return ["  decided   " + json.dumps({k: v for k, v in row.items() if k not in ("kind", "at", "turn")}, ensure_ascii=False)]
    if row["kind"] == "visual":
        record = row["record"]
        spec = record.get("spec") or {}
        return [f"  visual    {record.get('id')} rev {record.get('rev')}, {record.get('origin')}: {spec.get('kind')} \"{spec.get('title', '')}\"", *([f"            {short(spec, True)}"] if full else [])]
    out = [f"  request   {row['id']} {row['who']} model, {row['for']}: {row['ended']} after {row['took_s']} s, first word {row['first_s']} s {row.get('error', '')}".rstrip()]
    if row.get("thought"):
        out.append(f"    thought {short(row['thought'], full)}")
    if row.get("text"):
        out.append(f"    wrote   {short(row['text'], full)}")
    if full:
        sent = row.get("messages")
        whole = messages(row, by_id) if isinstance(sent, list) or isinstance(sent, dict) and "as" in sent else [{"role": "all", "content": sent}]
        out += [f"    asked   {json.dumps(row.get('asked'), ensure_ascii=False)}", *(f"    {m.get('role')}: {short(m.get('content'), True)}" for m in whole)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="How Arnold's local replies came about.")
    ap.add_argument("--last", type=int, default=3)
    ap.add_argument("--chat", default="")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--visual", default="")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    turns = []
    for path in (data_dir() / "evidence").glob(f"{args.chat or '*'}.jsonl"):
        rows = rows_of(path)
        if args.visual:
            found = [r["record"] for r in rows if r["kind"] == "visual" and r["record"].get("id") == args.visual]
            if found:
                print(json.dumps(found[-1], ensure_ascii=False, indent=1))
                return 0
            continue
        by_id, groups = {r["id"]: r for r in rows if r["kind"] == "request"}, {}
        for r in rows:
            groups.setdefault(r.get("turn") or f"beside, {r['at'][:16]}", []).append(r)
        turns += [(group[0]["at"], path.stem, name, group, by_id) for name, group in groups.items()]
    if args.visual or not turns:
        print("Nothing of that kind is kept. Evidence begins with version 0.103, for local replies.")
        return 1
    for at, chat, name, group, by_id in sorted(turns, key=lambda t: t[0])[-args.last:]:
        asked = next((r["asked"] for r in group if r["kind"] == "turn"), "(between turns, or it did not end)")
        print(f"\n{at}  chat {chat}  turn {name}\n  asked     {short(asked, args.full)}")
        for r in group:
            print("\n".join(tell(r, by_id, args.full)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
