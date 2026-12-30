"""Hugging Face helper process: search, repository details and downloads.

Run by Arnold as ``python -I hub_cli.py <command> ...`` so that network and
disk work never blocks the GUI process and can be cancelled by killing the
process. Every output line on stdout is one JSON object (an *event*); the GUI
ignores anything else.

Commands
    search   <query> [--author A] [--sort S] [--limit N]
    repo     <owner/name> [--revision R]
    download <owner/name> <revision> <filename> [--cache-dir D]
             [--expect-size N] [--expect-sha256 H] [--no-verify]
    snapshot <owner/name> <revision> --pattern P [--pattern P ...] [--cache-dir D]
             [--expect FILE=SHA256 ...]     (pinned multi-file checkpoints, e.g. Laya)
    recommend --vram-mb V --ram-mb R [--ctx N]   (three chat models for this machine, models/recommend.py)

Download events
    {"event": "start", ...}  {"event": "progress", "downloaded", "total", "rate"}
    {"event": "verifying", "checked", "total"}
    {"event": "done", "local_path", "size", "sha256", "verified"}
    {"event": "error", "kind", "message", "detail"}

Only the official ``huggingface_hub`` library is used. Requests are anonymous
(``token=False``): cached account tokens are never sent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    # Launched as a script (python -I path/to/hub_cli.py): make ``arnold`` importable.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from arnold.models import gguf  # noqa: E402
from arnold.models.hub import (  # noqa: E402
    KIND_INCOMPATIBLE, KIND_INTEGRITY, KIND_INTERNAL, KIND_INVALID, KIND_NOT_FOUND, KIND_OFFLINE,
    KIND_RESTRICTED, KIND_STORAGE, KIND_TIMEOUT, build_repo_details, is_gguf_name, is_split_part,
    summarize_model, validate_repo_id,
)

EXPAND = ["author", "downloads", "likes", "lastModified", "gguf", "pipeline_tag", "tags", "gated",
          "sha", "cardData"]
SORTS = {"downloads", "likes", "lastModified", "trendingScore", "createdAt"}
DISK_MARGIN = 512 * 2**20


def emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=True) + "\n")
    sys.stdout.flush()


def classify(exc: BaseException) -> tuple[str, str]:
    """Map an exception to (kind, user-facing message)."""
    from huggingface_hub import errors as hf_errors

    name = type(exc).__name__
    if isinstance(exc, hf_errors.GatedRepoError):
        return KIND_RESTRICTED, "This repository is gated: it requires a Hugging Face account and access approval."
    if isinstance(exc, hf_errors.DisabledRepoError):
        return KIND_RESTRICTED, "This repository has been disabled by Hugging Face."
    if isinstance(exc, hf_errors.RepositoryNotFoundError):
        return KIND_NOT_FOUND, "No public model repository with that id (it may be private or misspelled)."
    if isinstance(exc, hf_errors.RevisionNotFoundError):
        return KIND_NOT_FOUND, "That revision does not exist in the repository."
    if isinstance(exc, hf_errors.EntryNotFoundError):
        return KIND_NOT_FOUND, "That file does not exist at the pinned revision."
    if isinstance(exc, (hf_errors.OfflineModeIsEnabled, hf_errors.LocalEntryNotFoundError)):
        return KIND_OFFLINE, "Could not reach huggingface.co (offline or blocked)."
    if isinstance(exc, hf_errors.HfHubHTTPError):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (401, 403):
            return KIND_RESTRICTED, "The repository requires authentication or access approval."
        if status == 404:
            return KIND_NOT_FOUND, "Not found on huggingface.co."
        if status == 429:
            return KIND_OFFLINE, "Hugging Face rate-limited the request; try again in a minute."
        return KIND_OFFLINE, f"huggingface.co returned HTTP {status}."
    if isinstance(exc, PermissionError):
        return KIND_STORAGE, "The model cache folder is not writable."
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == 28:
        return KIND_STORAGE, "Not enough disk space."
    if "Consistency check failed" in str(exc):
        return KIND_INTEGRITY, "The transfer ended early or was corrupted (size mismatch)."
    text = f"{name} {exc}".lower()
    if "timeout" in text or "timed out" in text:
        return KIND_TIMEOUT, "The connection to huggingface.co timed out."
    if any(word in text for word in ("connect", "network", "dns", "getaddrinfo", "ssl", "protocol")):
        return KIND_OFFLINE, "Network error while talking to huggingface.co."
    if "not enough free disk space" in text or "disk space" in text:
        return KIND_STORAGE, "Not enough disk space."
    return KIND_INTERNAL, f"Unexpected error: {name}"


def fail(kind: str, message: str, detail: str = "", **extra) -> int:
    emit({"event": "error", "ok": False, "kind": kind, "message": message, "error": message,
          "detail": detail[:2000], **extra})
    return 1


PREFLIGHT_TIMEOUT_S = 6.0


def preflight() -> tuple[str, str] | None:
    """One TCP connection attempt to the Hub (or the configured proxy) before an API call.

    ``huggingface_hub`` retries connection errors five times with back-off (~35 s), longer than
    the GUI waits, so an outage used to surface as a vague timeout. This answers within seconds
    with the "offline" kind instead. It sends no data; with a working network the library's own
    retries still cover transient 429/5xx answers. Returns ``(kind, message)`` or ``None``.
    """
    import socket
    import urllib.request
    from urllib.parse import urlsplit

    from huggingface_hub import constants

    if constants.HF_HUB_OFFLINE:
        return KIND_OFFLINE, "Hugging Face offline mode is enabled (HF_HUB_OFFLINE)."
    target = urlsplit(constants.ENDPOINT)
    proxy = urllib.request.getproxies().get(target.scheme) or urllib.request.getproxies().get("all")
    via = urlsplit(proxy if "://" in (proxy or "") else f"http://{proxy}") if proxy else target
    host = via.hostname or "huggingface.co"
    port = via.port or (443 if via.scheme == "https" else 80)
    what = f"the proxy {host}" if proxy else host
    try:
        with socket.create_connection((host, port), timeout=PREFLIGHT_TIMEOUT_S):
            return None
    except socket.gaierror:
        return KIND_OFFLINE, f"Could not resolve {what} (no network or DNS)."
    except TimeoutError:
        return KIND_TIMEOUT, f"Connecting to {what} timed out."
    except OSError as exc:
        return KIND_OFFLINE, f"Could not connect to {what} ({exc.strerror or exc})."


# ----------------------------------------------------------------------
def cmd_search(args) -> int:
    from huggingface_hub import HfApi

    problem = preflight()
    if problem:
        return fail(*problem, query=args.query)
    api = HfApi(token=False)
    sort = args.sort if args.sort in SORTS else "downloads"
    limit = max(1, min(100, args.limit))
    kind = getattr(args, "kind", "gguf") or "gguf"
    # GGUF chat/image models; Voice Engine: faster-whisper (CTranslate2) and Kokoro (ONNX) repositories;
    # System 1: Laya decision checkpoints. Each kind is a few official list_models queries.
    queries = {"gguf": [{"search": args.query or None, "filter": "gguf"}],
               "voice": [{"search": args.query or "whisper", "filter": "ctranslate2"},
                         {"search": args.query or "kokoro", "filter": "onnx"}],
               "decision": [{"search": args.query or "laya-browser"}]}.get(kind, [])
    if not queries:
        return fail(KIND_INVALID, f"Unknown model kind {kind!r}.", query=args.query)
    models, seen = [], set()
    try:
        for q in queries:
            for m in api.list_models(author=args.author or None, sort=sort, limit=limit, expand=EXPAND, **q):
                mid = m.get("id") if isinstance(m, dict) else getattr(m, "id", None)
                if mid is None or mid not in seen:
                    seen.add(mid)
                    models.append(m)
    except Exception as exc:  # noqa: BLE001 - classified and reported
        kind_, message = classify(exc)
        return fail(kind_, message, f"{type(exc).__name__}: {exc}", query=args.query)
    results = [summarize_model(m) for m in models]
    if kind != "gguf":
        for r in results:
            r["category"] = "voice" if kind == "voice" else "decision"
            r["format"] = kind
    emit({"event": "search", "ok": True, "query": args.query, "author": args.author, "sort": sort,
          "results": results})
    return 0


def cmd_repo(args) -> int:
    from huggingface_hub import HfApi

    repo_id, bad = validate_repo_id(args.repo_id)
    if bad:
        return fail(KIND_INVALID, "Enter a repository id as owner/name.", repo_id=args.repo_id)
    problem = preflight()
    if problem:
        return fail(*problem, repo_id=repo_id)
    api = HfApi(token=False)
    try:
        info = api.model_info(repo_id, revision=args.revision or None, files_metadata=True,
                              expand=None, timeout=30)
        extra = api.model_info(repo_id, revision=args.revision or None, expand=EXPAND, timeout=30)
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}", repo_id=repo_id)
    details = build_repo_details(info)
    # files_metadata and expand cannot be combined in one call; merge the summaries.
    summary = summarize_model(extra)
    for key, value in summary.items():
        if value not in (None, "", [], False) or key not in details:
            details[key] = value
    details["revision"] = info.sha or details.get("revision")
    details["event"] = "repo"
    emit(details)
    return 0


def cmd_recommend(args) -> int:
    """Popular + trending GGUF chat repositories, ranked for this machine, each with a concrete file."""
    from huggingface_hub import HfApi

    from arnold.models import recommend
    from arnold.models.hub import recommend_file

    problem = preflight()
    if problem:
        return fail(*problem)
    api = HfApi(token=False)
    pool: dict[str, dict] = {}
    try:
        for sort in ("downloads", "trending_score"):
            for model in api.list_models(filter="gguf", pipeline_tag="text-generation", sort=sort, limit=100,
                                         expand=EXPAND + ["trendingScore"]):
                item = summarize_model(model)
                item["trending"] = getattr(model, "trending_score", None) or 0
                pool[item["id"]] = item
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}")
    ranked = recommend.rank(pool.values(), args.vram_mb, args.ram_mb, args.ctx)
    budget = recommend.file_budget_bytes(args.vram_mb, args.ram_mb, args.ctx)
    picks: list[dict] = []
    for item in ranked[:12]:
        if len(picks) >= recommend.PICKS:
            break
        try:
            info = api.model_info(item["id"], files_metadata=True, timeout=30)
        except Exception:  # noqa: BLE001 - try the next candidate
            continue
        chosen = recommend_file(build_repo_details(info)["files"], budget)
        if chosen is None:
            continue
        picks.append({key: item.get(key) for key in ("id", "author", "params", "downloads", "likes", "license",
                                                      "last_modified", "architecture", "score", "estimate_mb",
                                                      "place", "why", "family")}
                     | {"revision": info.sha or "", "file": chosen["path"], "file_size": chosen["size"],
                        "quant": chosen["quant"]})
    emit({"event": "recommend", "ok": True, "candidates": len(pool), "items": picks})
    return 0


def cmd_showcase(args) -> int:
    """Recommended for this PC, by category: popular and trending GGUF repositories per functional
    category (models/showcase.py), each kept only with a concrete file that fits this computer."""
    from huggingface_hub import HfApi

    from arnold.models import compat, fit, recommend, showcase
    from arnold.models.hub import recommend_file

    problem = preflight()
    if problem:
        return fail(*problem)
    api = HfApi(token=False)
    budget = recommend.file_budget_bytes(args.vram_mb, args.ram_mb, args.ctx)
    everything: dict[str, dict] = {}
    pools: dict[str, dict[str, dict]] = {}
    try:
        for cat, queries in showcase.QUERIES.items():
            pool = pools.setdefault(cat, {})
            for q in queries:
                for model in api.list_models(filter="gguf", limit=60, expand=EXPAND + ["trendingScore"], **q):
                    item = summarize_model(model)
                    item["trending"] = getattr(model, "trending_score", None) or 0
                    everything[item["id"]] = item
                    if fit.category(item) == cat and not item.get("gated"):
                        pool[item["id"]] = item
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}")
    picks: list[dict] = []
    counts = {}
    for cat, pool in pools.items():
        if cat == "image":                      # no chat architecture to check: popularity, then the file
            ranked = sorted(pool.values(), key=lambda i: (i.get("downloads") or 0) + 50 * (i.get("trending") or 0),
                            reverse=True)
        else:
            ranked = recommend.rank(pool.values(), args.vram_mb, args.ram_mb, args.ctx,
                                    levels=(compat.OK, compat.WARN))
        counts[cat] = len(pool)
        kept = 0
        for item in ranked[:8]:
            if kept >= showcase.PER_CATEGORY:
                break
            try:
                info = api.model_info(item["id"], files_metadata=True, timeout=30)
            except Exception:  # noqa: BLE001 - try the next candidate
                continue
            details = build_repo_details(info)
            chosen = recommend_file(details["files"], budget)
            if chosen is None:
                continue
            params = item.get("params")
            if isinstance(params, int) and params > 0 and (chosen.get("size") or 0) < params * 0.2:
                continue                        # a file far too small for the model: a toolkit, not weights
            kept += 1
            fam = fit.family_of(item)
            twin = None
            if not fit.is_abliterated(item):
                twin = next((o["id"] for o in everything.values()
                             if o["id"] != item["id"] and fit.is_abliterated(o) and fit.family_of(o) == fam
                             and fit.category(o) == cat), None)
            picks.append({key: item.get(key) for key in (
                "id", "author", "params", "downloads", "likes", "license", "last_modified", "architecture",
                "pipeline_tag", "tags", "context_length", "has_chat_template", "estimate_mb", "family")}
                | {"category": cat, "rank": kept, "revision": info.sha or "", "file": chosen["path"],
                   "file_size": chosen["size"], "quant": chosen["quant"],
                   "mmproj": bool((details.get("skipped") or {}).get("auxiliary")), "abliterated_id": twin})
    emit({"event": "showcase", "ok": True, "candidates": counts, "items": picks})
    return 0


# ----------------------------------------------------------------------
class _Progress:
    """``tqdm_class`` stand-in: turns huggingface_hub progress into JSON events.

    Not a subclass of huggingface_hub's tqdm, so the library passes plain
    keyword arguments and lets this class decide what to do (documented
    behaviour of ``_create_progress_bar``).
    """

    last_emit = 0.0
    started = time.monotonic()
    base = 0                 # bytes of earlier files (multi-file snapshots)
    overall_total = None     # total of all files (multi-file snapshots)

    def __init__(self, *args, **kwargs) -> None:
        self.total = kwargs.get("total")
        self.n = kwargs.get("initial") or 0
        self.transferred = 0

    def update(self, n: int = 1) -> None:
        self.n += n
        now = time.monotonic()
        if now - _Progress.last_emit >= 0.25:
            _Progress.last_emit = now
            elapsed = max(1e-6, now - _Progress.started)
            done = _Progress.base + self.n
            emit({"event": "progress", "downloaded": done,
                  "total": _Progress.overall_total or self.total, "rate": int(done / elapsed)})

    def update_transfer(self, n: int = 1) -> None:
        self.transferred += n

    def set_postfix_str(self, *args, **kwargs) -> None:
        pass

    set_transfer_postfix_str = set_postfix_str
    refresh = set_postfix_str
    set_description = set_postfix_str

    @property
    def format_dict(self) -> dict:
        return {"rate": None}

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> bool:
        return False


def _sha256(path: Path, total: int) -> str:
    digest = hashlib.sha256()
    checked = 0
    last = 0.0
    with open(path, "rb") as handle:
        while True:
            block = handle.read(8 * 2**20)
            if not block:
                break
            digest.update(block)
            checked += len(block)
            now = time.monotonic()
            if now - last >= 0.25:
                last = now
                emit({"event": "verifying", "checked": checked, "total": total})
    return digest.hexdigest()


def _remove_corrupt(path: Path) -> None:
    try:
        real = path.resolve()
        path.unlink(missing_ok=True)
        if real != path:
            real.unlink(missing_ok=True)
    except OSError:
        pass


def cmd_download(args) -> int:
    from huggingface_hub import constants, hf_hub_download

    repo_id, bad = validate_repo_id(args.repo_id)
    if bad:
        return fail(KIND_INVALID, "Enter a repository id as owner/name.")
    if not is_gguf_name(args.filename) or is_split_part(args.filename):
        return fail(KIND_INCOMPATIBLE, "Only single-file .gguf models can be downloaded.")
    if len(args.revision) != 40 or not all(c in "0123456789abcdef" for c in args.revision.lower()):
        return fail(KIND_INVALID, "Downloads must be pinned to a full commit hash.")

    cache_dir = Path(args.cache_dir) if args.cache_dir else Path(constants.HF_HUB_CACHE)
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return fail(KIND_STORAGE, "The model cache folder could not be created.", str(exc))
    expected = args.expect_size if args.expect_size and args.expect_size > 0 else None
    if expected:
        import shutil

        free = shutil.disk_usage(cache_dir).free
        if free < expected + DISK_MARGIN:
            return fail(KIND_STORAGE, f"Not enough disk space: {expected / 2**30:.1f} GiB needed, "
                                      f"{free / 2**30:.1f} GiB free in {cache_dir}.")

    emit({"event": "start", "repo_id": repo_id, "revision": args.revision, "filename": args.filename,
          "total": expected, "cache_dir": str(cache_dir), "pid": os.getpid()})
    _Progress.started = time.monotonic()
    try:
        local = hf_hub_download(repo_id=repo_id, filename=args.filename, revision=args.revision,
                                cache_dir=str(cache_dir), token=False, tqdm_class=_Progress)
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}")

    path = Path(local)
    try:
        size = path.stat().st_size
    except OSError as exc:
        return fail(KIND_STORAGE, "The downloaded file is not readable.", str(exc))
    if expected and size != expected:
        _remove_corrupt(path)
        return fail(KIND_INTEGRITY, f"Size mismatch: expected {expected} bytes, got {size}. "
                                    "The corrupt file was removed; retry the download.")
    if not gguf.looks_like_gguf(path):
        return fail(KIND_INCOMPATIBLE, "The downloaded file is not a GGUF model.")
    sha = ""
    verified = False
    if args.expect_sha256 and not args.no_verify:
        sha = _sha256(path, size)
        if sha.lower() != args.expect_sha256.lower():
            _remove_corrupt(path)
            return fail(KIND_INTEGRITY, "SHA-256 mismatch: the file does not match the published hash. "
                                        "The corrupt file was removed; retry the download.")
        verified = True
    try:
        summary = gguf.summarize(path)
    except Exception as exc:  # noqa: BLE001 - header damage is an integrity problem
        return fail(KIND_INCOMPATIBLE, "The file's GGUF header could not be read.", str(exc))
    emit({"event": "done", "ok": True, "repo_id": repo_id, "revision": args.revision,
          "filename": args.filename, "local_path": str(path), "size": size, "sha256": sha,
          "verified": verified, "gguf": summary})
    return 0


def cmd_snapshot(args) -> int:
    """Download a pinned multi-file checkpoint (only the listed patterns) and verify digests."""
    import fnmatch
    import shutil

    from huggingface_hub import HfApi, constants, hf_hub_download

    repo_id, bad = validate_repo_id(args.repo_id)
    if bad:
        return fail(KIND_INVALID, "Enter a repository id as owner/name.")
    if len(args.revision) != 40 or not all(c in "0123456789abcdef" for c in args.revision.lower()):
        return fail(KIND_INVALID, "Checkpoints must be pinned to a full commit hash.")
    if not args.pattern:
        return fail(KIND_INVALID, "No file patterns were given.")
    expected: dict[str, str] = {}
    for item in args.expect or []:
        name, _, digest = item.partition("=")
        if not name or len(digest) != 64:
            return fail(KIND_INVALID, f"Invalid --expect value {item!r}.")
        expected[name] = digest.lower()
    cache_dir = Path(args.cache_dir) if args.cache_dir else Path(constants.HF_HUB_CACHE)
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        info = HfApi(token=False).model_info(repo_id, revision=args.revision, files_metadata=True, timeout=30)
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}")
    wanted = [s for s in info.siblings or [] if any(fnmatch.fnmatch(s.rfilename, p) for p in args.pattern)]
    total = sum(int(s.size or 0) for s in wanted)
    if shutil.disk_usage(cache_dir).free < total + DISK_MARGIN:
        return fail(KIND_STORAGE, f"Not enough disk space: {total / 2**30:.2f} GiB needed in {cache_dir}.")
    emit({"event": "start", "repo_id": repo_id, "revision": args.revision, "files": len(wanted), "total": total,
          "cache_dir": str(cache_dir), "pid": os.getpid()})
    _Progress.started = time.monotonic()
    _Progress.overall_total = total or None
    _Progress.base = 0
    root = None
    try:
        # One file at a time through hf_hub_download: byte-level progress, same cache layout.
        for sibling in wanted:
            local = hf_hub_download(repo_id=repo_id, filename=sibling.rfilename, revision=args.revision,
                                    cache_dir=str(cache_dir), token=False, tqdm_class=_Progress)
            _Progress.base += int(sibling.size or 0)
            if root is None:
                root = Path(local)
                for _ in Path(sibling.rfilename).parts:
                    root = root.parent
    except Exception as exc:  # noqa: BLE001
        kind, message = classify(exc)
        return fail(kind, message, f"{type(exc).__name__}: {exc}")
    if root is None:
        return fail(KIND_NOT_FOUND, "No files in the repository match the checkpoint patterns.")
    missing = [s.rfilename for s in wanted if not (root / s.rfilename).is_file()]
    if missing:
        return fail(KIND_INTEGRITY, f"The snapshot is incomplete ({len(missing)} files missing).", ", ".join(missing))
    lfs = {s.rfilename: (s.lfs.sha256 if s.lfs else None) for s in wanted}
    if getattr(args, "verify_lfs", False):
        for name, digest in lfs.items():
            if digest and name not in expected:
                expected[name] = digest.lower()
    verified: dict[str, bool] = {}
    for name, digest in expected.items():
        path = root / name
        if lfs.get(name) and lfs[name].lower() != digest:
            return fail(KIND_INTEGRITY, f"{name}: the published hash differs from the pinned hash.")
        if not path.is_file():
            return fail(KIND_INTEGRITY, f"{name} is missing from the snapshot.")
        actual = _sha256(path, path.stat().st_size)
        if actual != digest:
            _remove_corrupt(path)
            return fail(KIND_INTEGRITY, f"SHA-256 mismatch for {name}; the corrupt file was removed. Retry.")
        verified[name] = True
    emit({"event": "done", "ok": True, "repo_id": repo_id, "revision": args.revision, "local_path": str(root),
          "size": total, "verified": verified})
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="hub_cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("search")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--author", default="")
    p.add_argument("--sort", default="downloads")
    p.add_argument("--limit", type=int, default=40)
    p.add_argument("--kind", default="gguf", choices=["gguf", "voice", "decision"])
    p = sub.add_parser("repo")
    p.add_argument("repo_id")
    p.add_argument("--revision", default="")
    p = sub.add_parser("download")
    p.add_argument("repo_id")
    p.add_argument("revision")
    p.add_argument("filename")
    p.add_argument("--cache-dir", default="")
    p.add_argument("--expect-size", type=int, default=0)
    p.add_argument("--expect-sha256", default="")
    p.add_argument("--no-verify", action="store_true")
    p = sub.add_parser("snapshot")
    p.add_argument("repo_id")
    p.add_argument("revision")
    p.add_argument("--pattern", action="append", default=[])
    p.add_argument("--cache-dir", default="")
    p.add_argument("--expect", action="append", default=[])
    p.add_argument("--verify-lfs", action="store_true",
                   help="check every large file against the SHA-256 the Hub publishes for it")
    p = sub.add_parser("recommend")
    p.add_argument("--vram-mb", type=int, default=0)
    p.add_argument("--ram-mb", type=int, default=0)
    p.add_argument("--ctx", type=int, default=8192)
    p = sub.add_parser("showcase")
    p.add_argument("--vram-mb", type=int, default=0)
    p.add_argument("--ram-mb", type=int, default=0)
    p.add_argument("--ctx", type=int, default=8192)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        emit({"event": "error", "ok": False, "kind": KIND_INVALID, "message": "Invalid helper arguments.",
              "error": "Invalid helper arguments.", "detail": " ".join(argv)})
        return 2
    try:
        return {"search": cmd_search, "repo": cmd_repo, "download": cmd_download,
                "snapshot": cmd_snapshot, "recommend": cmd_recommend,
                "showcase": cmd_showcase}[args.command](args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
