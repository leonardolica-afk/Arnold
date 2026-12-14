"""Metadata and download helper, run outside the GUI process.

Usage::

    python hf_listing_cli.py list <owner/repository> [revision]
    python hf_listing_cli.py download <owner/repository> <revision> <filename>

Prints exactly one JSON object on stdout. Anything else (library warnings,
progress output) is tolerated by the caller, which takes the last JSON line.

Only the official ``huggingface_hub`` library is used; no page is scraped.
"""
from __future__ import annotations

import json
import sys

EXIT_USAGE = 2
EXIT_LIBRARY_MISSING = 3
EXIT_ERROR = 1

DEFAULT_REVISION = "main"


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True), flush=True)


def _fail(repo_id: str, kind: str, message: str, detail: str = "") -> None:
    _emit(
        {
            "ok": False,
            "repo_id": repo_id,
            "error": message,
            "kind": kind,
            "detail": detail,
        }
    )


def _add_hf_dir() -> None:
    """Allow ``import arnold.hf_listing`` without installing the package."""
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    for candidate in (root, os.path.join(root, "src")):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        _fail("", "invalid", "Expected: hf_listing_cli.py <command> [args...]")
        return EXIT_USAGE

    command = argv[1].lower()
    _add_hf_dir()

    try:
        from arnold.hf_listing import build_listing, validate_repo_id
        from huggingface_hub import HfApi, hf_hub_download
        from huggingface_hub.errors import (
            DisabledRepoError,
            GatedRepoError,
            HfHubHTTPError,
            RepositoryNotFoundError,
        )
    except Exception as exc:  # pragma: no cover - import path problem
        _fail("", "internal", f"Could not load Arnold's helper: {exc}")
        return EXIT_LIBRARY_MISSING

    # token=False: public data only, never a cached account credential.
    api = HfApi(token=False)

    if command == "list":
        if len(argv) < 3:
            _fail("", "invalid", "Expected: hf_listing_cli.py list <owner/repository> [revision]")
            return EXIT_USAGE

        repo_id = argv[2].strip()
        revision = argv[3].strip() if len(argv) > 3 and argv[3].strip() else None

        normalised, error_kind = validate_repo_id(repo_id)
        if error_kind is not None:
            _fail(repo_id, error_kind, "Enter a repository id as owner/repository.")
            return EXIT_USAGE

        lookup_revision = revision or DEFAULT_REVISION

        try:
            info = api.model_info(
                normalised,
                revision=lookup_revision,
                files_metadata=True,
            )
        except RepositoryNotFoundError as exc:
            _fail(
                normalised,
                "not_found",
                "No public model repository with that id.",
                str(exc),
            )
            return 0
        except GatedRepoError as exc:
            _fail(
                normalised,
                "restricted",
                "That repository is gated. Arnold only lists public repositories.",
                str(exc),
            )
            return 0
        except DisabledRepoError as exc:
            _fail(
                normalised,
                "restricted",
                "That repository is disabled and cannot be listed.",
                str(exc),
            )
            return 0
        except HfHubHTTPError as exc:
            status = getattr(exc, "response", None)
            status = getattr(status, "status_code", None)
            if status in (401, 403):
                _fail(
                    normalised,
                    "restricted",
                    "That repository is private or requires access.",
                    str(exc),
                )
            else:
                _fail(
                    normalised,
                    "offline",
                    "Could not reach huggingface.co.",
                    str(exc),
                )
            return 0
        except Exception as exc:  # network stack variations, DNS, timeouts
            name = type(exc).__name__
            if name in ("OfflineModeIsEnabled", "LocalEntryNotFoundError"):
                _fail(normalised, "offline", "Hugging Face is in offline mode.", str(exc))
                return 0
            text = str(exc).lower()
            if "connect" in text or "timeout" in text or "network" in text or "dns" in text:
                _fail(normalised, "offline", "Could not reach huggingface.co.", str(exc))
                return 0
            _fail(normalised, "internal", "The repository listing failed.", f"{name}: {exc}")
            return 0

        siblings = list(getattr(info, "siblings", None) or [])
        payload = build_listing(
            normalised,
            siblings,
            revision=getattr(info, "sha", None) or lookup_revision,
            total_files=len(siblings),
        )
        payload["requested_revision"] = revision
        payload["repo_type"] = "model"
        _emit(payload)
        return 0

    elif command == "download":
        if len(argv) < 5:
            _fail("", "invalid", "Expected: hf_listing_cli.py download <owner/repository> <revision> <filename>")
            return EXIT_USAGE

        repo_id = argv[2].strip()
        revision = argv[3].strip()
        filename = argv[4].strip()

        normalised, error_kind = validate_repo_id(repo_id)
        if error_kind is not None:
            _fail(repo_id, error_kind, "Enter a repository id as owner/repository.")
            return EXIT_USAGE

        try:
            # Use hf_hub_download with tqdm progress bar
            # Set HF_HUB_ENABLE_TQDM to force progress output
            import os as _os
            _os.environ["HF_HUB_ENABLE_TQDM"] = "1"
            
            # Use hf_hub_download. token=False for public access only.
            path = hf_hub_download(
                repo_id=normalised,
                filename=filename,
                revision=revision,
                token=False,
                force_filename=filename,  # Ensure we can track the file
            )

            _emit(
                {
                    "ok": True,
                    "repo_id": normalised,
                    "revision": revision,
                    "filename": filename,
                    "local_path": str(path),
                }
            )
            return 0

        except RepositoryNotFoundError:
            _fail(normalised, "not_found", f"Repository {normalised} not found.")
        except GatedRepoError:
            _fail(normalised, "restricted", "Repository is gated.")
        except Exception as exc:
            name = type(exc).__name__
            _fail(normalised, "internal", f"Download failed: {name}", str(exc))

        return EXIT_ERROR

    else:
        _fail("", "invalid", f"Unknown command: {command}")
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv))