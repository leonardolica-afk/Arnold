"""Stand-in for models/hub_cli.py: speaks the same JSON-lines protocol, no network.

Behaviour comes from FAKE_HUB_MODE; FAKE_GGUF is the file a fake download "produces";
FAKE_ARGV_LOG, if set, receives the arguments it was started with.
"""
import json
import os
import sys
import time


def emit(payload):
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def main():
    args = sys.argv[1:]
    if os.environ.get("FAKE_ARGV_LOG"):
        with open(os.environ["FAKE_ARGV_LOG"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps(args) + "\n")
    mode = os.environ.get("FAKE_HUB_MODE", "ok")
    command = args[0] if args else ""
    if mode == "garbage":
        print("this is not json")
        return 0
    if mode == "silent":
        return 3
    if mode == "hang":
        time.sleep(60)
        return 0
    if command == "search":
        query = args[1] if len(args) > 1 else ""
        if mode == "slow_first" and query == "first":
            time.sleep(1.5)
        emit({"event": "search", "ok": True, "query": query, "results": [{"id": f"owner/{query or 'all'}-GGUF"}]})
        return 0
    if command == "repo":
        emit({"event": "repo", "ok": True, "repo_id": args[1], "files": []})
        return 0
    if command == "showcase":
        emit({"event": "showcase", "ok": True, "candidates": {"conversational": 1},
              "items": [{"id": "owner/pick-GGUF", "file": "pick-Q4_K_M.gguf", "file_size": 5_000_000_000,
                         "category": "conversational", "rank": 0}]})
        return 0
    if command == "download":
        repo, revision, filename = args[1], args[2], args[3]
        size = os.path.getsize(os.environ["FAKE_GGUF"]) if os.environ.get("FAKE_GGUF") else 0
        emit({"event": "start", "repo_id": repo, "revision": revision, "filename": filename, "total": size})
        if mode == "download_error":
            emit({"event": "error", "ok": False, "kind": "offline", "message": "Could not reach huggingface.co.",
                  "detail": "ConnectError"})
            return 1
        for done in (size // 4, size // 2, size):
            emit({"event": "progress", "downloaded": done, "total": size, "rate": 1000})
            if mode == "download_slow":
                time.sleep(1.0)
        if mode == "download_crash":
            os._exit(7)
        emit({"event": "verifying", "checked": size, "total": size})
        if mode == "download_late_events":
            emit({"event": "progress", "downloaded": 1, "total": size, "rate": 1})
        emit({"event": "done", "ok": True, "local_path": os.environ["FAKE_GGUF"], "size": size,
              "sha256": "ab" * 32, "verified": True})
        return 0
    emit({"event": "error", "ok": False, "kind": "invalid", "message": "unknown command"})
    return 1


if __name__ == "__main__":
    sys.exit(main())
