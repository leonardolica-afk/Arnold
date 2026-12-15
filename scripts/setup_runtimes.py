"""Create Arnold's isolated runtimes from pinned, verified sources.

    python scripts/setup_runtimes.py --check            report what is installed (default; changes nothing)
    python scripts/setup_runtimes.py --llama            llama.cpp b12977, Windows CUDA 13.5 x64 build (~630 MB)
    python scripts/setup_runtimes.py --browser          venv-browser (browser-use 0.13.14) + Playwright Chromium
    python scripts/setup_runtimes.py --laya             venv-laya (laya 0.6.0, PyTorch 2.14.1 CUDA 13.0, ~3 GB)
    python scripts/setup_runtimes.py --voice            venv-voice (faster-whisper + Kokoro, CPU, ~120 MB) and the
                                                        pinned voice models (whisper-small + Kokoro-82M, ~820 MB)
    python scripts/setup_runtimes.py --all

Run it with the application's interpreter (``.venv\\Scripts\\python.exe``). Everything goes into
``runtimes/`` (or ``--runtimes-dir``); nothing is installed system-wide and no administrator rights
are needed. Release archives are checked against pinned SHA-256 digests before extraction, Python
packages come only from the exact pins in ``requirements/*.txt`` (``--no-deps``, so nothing
unpinned is pulled in), and no upstream installation script is executed. The decision-model
checkpoint is not downloaded here: Arnold downloads and verifies it (Settings → Decision model).
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REQUIREMENTS = REPO / "requirements"

LLAMA_BUILD = "b12977"                                   # ggml-org/llama.cpp, commit 1579b0254
LLAMA_DIR = f"{LLAMA_BUILD}-win-cuda-13.5-x64"
LLAMA_ASSETS = {   # name -> SHA-256 published by GitHub for the release asset
    f"llama-{LLAMA_BUILD}-bin-win-cuda-13.5-x64.zip": "9498ee96fc0f1864422d0d9cc82edb0d5e604e3dc1b4dc80560d356a5d623a6e",
    "cudart-llama-bin-win-cuda-13.5-x64.zip": "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba",
}
LLAMA_URL = "https://github.com/ggml-org/llama.cpp/releases/download/{build}/{name}"


def log(message: str) -> None:
    print(message, flush=True)


def venv_python(root: Path, name: str) -> Path:
    return root / name / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(cmd: list[str]) -> None:
    log("  $ " + " ".join(cmd))
    subprocess.run(cmd, check=True)


# -- llama.cpp ------------------------------------------------------------------------------
def _download(url: str, target: Path, sha256: str) -> None:
    log(f"  downloading {url}")
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, open(target, "wb") as out:  # noqa: S310 - pinned URL
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != sha256:
        target.unlink(missing_ok=True)
        raise SystemExit(f"SHA-256 mismatch for {target.name}: refusing to install it.")
    log(f"  verified {target.name}")


def _safe_extract(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not target.is_relative_to(dest):
                raise SystemExit(f"{archive.name}: unsafe path {member.filename!r}")
        zf.extractall(dest)


def install_llama(root: Path) -> None:
    target = root / "llama.cpp" / LLAMA_DIR
    if (target / "llama-server.exe").is_file():
        log(f"llama.cpp {LLAMA_BUILD} already installed at {target}")
        return
    if sys.platform != "win32":
        raise SystemExit("The pinned llama.cpp build is for Windows x64; on other systems point Settings → "
                         "Reasoning → Custom llama-server at your own build.")
    with tempfile.TemporaryDirectory(prefix="arnold-llama-") as tmp:
        staging = Path(tmp) / "extract"
        for name, sha256 in LLAMA_ASSETS.items():
            archive = Path(tmp) / name
            _download(LLAMA_URL.format(build=LLAMA_BUILD, name=name), archive, sha256)
            _safe_extract(archive, staging)
        if not (staging / "llama-server.exe").is_file():
            raise SystemExit("The archive does not contain llama-server.exe.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staging), str(target))
    version = subprocess.run([str(target / "llama-server.exe"), "--version"], capture_output=True, text=True)
    log(f"llama.cpp installed: {(version.stdout + version.stderr).strip().splitlines()[0]}")


# -- Python runtimes ---------------------------------------------------------------------------
def _base_python() -> str:
    return getattr(sys, "_base_executable", "") or sys.executable


def install_venv(root: Path, name: str, requirements: Path) -> Path:
    python = venv_python(root, name)
    if python.is_file():
        log(f"{name} exists; installing the pinned packages into it")
    else:
        run([_base_python(), "-m", "venv", str(root / name)])
    run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-deps",
         "--prefer-binary", "-r", str(requirements)])
    run([str(python), "-m", "pip", "check"])
    return python


def install_browser(root: Path) -> None:
    python = install_venv(root, "venv-browser", REQUIREMENTS / "browser.txt")
    run([str(python), "-I", "-c", "import browser_use, importlib.metadata as m; "
                                  "print('browser-use', m.version('browser-use'))"])
    # Chromium for automation comes from Playwright (pinned in requirements/app.txt). It is
    # installed into %LOCALAPPDATA%\ms-playwright, separate from any browser the user has.
    run([sys.executable, "-m", "playwright", "install", "chromium"])


def install_laya(root: Path) -> None:
    python = install_venv(root, "venv-laya", REQUIREMENTS / "laya.txt")
    run([str(python), "-I", "-c", "import torch, laya, importlib.metadata as m; "
                                  "print('laya', m.version('laya'), 'torch', torch.__version__, "
                                  "'cuda', torch.cuda.is_available())"])


# -- voice ---------------------------------------------------------------------------------------
HF_RESOLVE = "https://huggingface.co/{repo}/resolve/{revision}/{name}"


def _verify(path: Path, kind: str, expected: str) -> bool:
    data_hash = hashlib.sha256() if kind == "sha256" else hashlib.sha1()
    if kind == "gitblob":
        data_hash.update(f"blob {path.stat().st_size}\0".encode())
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 20):
            data_hash.update(chunk)
    return data_hash.hexdigest() == expected


def fetch_model(model: dict, target: Path) -> None:
    """Download the pinned files of one voice model and verify each one before keeping it."""
    for name, (kind, expected) in model["files"].items():
        dest = target / name
        if dest.is_file() and _verify(dest, kind, expected):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = HF_RESOLVE.format(repo=model["repo"], revision=model["revision"], name=name)
        tmp = dest.with_suffix(dest.suffix + ".part")
        log(f"  downloading {model['repo']}@{model['revision'][:8]}/{name}")
        for attempt in range(1, 7):        # resume interrupted transfers instead of starting over
            have = tmp.stat().st_size if tmp.is_file() else 0
            headers = {"User-Agent": "arnold-setup"}
            if have:
                headers["Range"] = f"bytes={have}-"
            try:
                request = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - pinned URL
                    mode = "ab" if have and response.status == 206 else "wb"
                    with open(tmp, mode) as out:
                        while chunk := response.read(1 << 20):
                            out.write(chunk)
                break
            except (OSError, TimeoutError) as exc:
                log(f"  attempt {attempt} interrupted ({exc}); resuming")
        else:
            raise SystemExit(f"Could not download {model['repo']}/{name}.")
        if not _verify(tmp, kind, expected):
            tmp.unlink(missing_ok=True)
            raise SystemExit(f"{kind} mismatch for {model['repo']}/{name}: refusing to use it.")
        tmp.replace(dest)
    log(f"  verified {model['name']} ({len(model['files'])} files) in {target}")


def install_voice(root: Path) -> None:
    sys.path.insert(0, str(REPO / "src"))
    from arnold.voice import models as voice_models

    python = install_venv(root, "venv-voice", REQUIREMENTS / "voice.txt")
    run([str(python), "-I", "-c", "import faster_whisper, kokoro_onnx, onnxruntime, ctranslate2, "
                                  "importlib.metadata as m; print('faster-whisper', m.version('faster-whisper'), "
                                  "'kokoro-onnx', m.version('kokoro-onnx'), 'onnxruntime', onnxruntime.__version__)"])
    for model in voice_models.MODELS:
        fetch_model(model, root / "voice-models" / model["name"])


# -- report ------------------------------------------------------------------------------------
def check(root: Path, required: set[str]) -> int:
    """Print the state of every runtime; non-zero exit if a *required* one is missing."""
    sys.path.insert(0, str(REPO / "src"))
    from arnold.core.paths import playwright_chromium

    rows = [("llama", "llama.cpp " + LLAMA_BUILD, (root / "llama.cpp" / LLAMA_DIR / "llama-server.exe").is_file()),
            ("browser", "venv-browser", venv_python(root, "venv-browser").is_file()),
            ("browser", "Playwright Chromium", playwright_chromium() is not None),
            ("laya", "venv-laya", venv_python(root, "venv-laya").is_file()),
            ("voice", "venv-voice", venv_python(root, "venv-voice").is_file())]
    from arnold.voice import models as voice_models

    for model in voice_models.MODELS:
        present = all((root / "voice-models" / model["name"] / n).is_file() for n in model["files"])
        rows.append(("voice", f"voice model {model['name']}", present))
    for _, name, ok in rows:
        log(f"  {'installed' if ok else 'missing  '}  {name}")
    return 0 if all(ok for key, _, ok in rows if key in required) else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--llama", action="store_true")
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--laya", action="store_true")
    parser.add_argument("--voice", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--runtimes-dir", default=str(REPO / "runtimes"))
    args = parser.parse_args(argv)
    root = Path(args.runtimes_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    selected = {name for name in ("llama", "browser", "laya", "voice") if args.all or getattr(args, name)}
    if "llama" in selected:
        install_llama(root)
    if "browser" in selected:
        install_browser(root)
    if "laya" in selected:
        install_laya(root)
    if "voice" in selected:
        install_voice(root)
    log(f"Runtimes in {root}:")
    return check(root, selected or {"llama", "browser", "laya", "voice"})


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
