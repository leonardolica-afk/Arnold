"""Fetch the pinned renderer libraries for the visual page (development step, not run by Arnold).

    .venv\\Scripts\\python.exe -I scripts\\fetch_visual_libs.py

Downloads each npm package tarball listed in ``PINS`` from the public npm registry, checks it
against the pinned Subresource-Integrity digest (sha512, the value the registry publishes for
that exact version), and extracts only the files the page bundles into
``.cache/visual-libs/<name>-<version>/`` (Git-ignored). Nothing is installed and no package
script runs: the files are plain data that ``scripts/build_visual_stage.py`` inlines into the
page, which runs them inside the isolated web view (no network, strict CSP).

A different version is a deliberate change: review it, then update the version and digest here.
"""
from __future__ import annotations

import base64
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "visual-libs"
REGISTRY = "https://registry.npmjs.org"

# name, version, sha512 integrity, files to keep (paths inside the tarball's "package/" folder)
PINS = [
    ("echarts", "6.1.0",
     "sha512-q0yaFPggC9FUdsWH4blavRWFmxdrIodbkoKNAjJudAI6CA9gNPxHtV2RcZNEepZVlk4yvBYkOkbk6HIVpIyHZA==",
     ["dist/echarts.min.js", "LICENSE", "NOTICE"]),
    ("cytoscape", "3.35.1",
     "sha512-Eq7vF+RzjDVmUrfm/FpgVHHhnHKEjHLhbLlvbLfsUnDYgQHZ3WoQzMUWPz5F5OCDSBmoobMmL5xGqvrPOmzcAg==",
     ["dist/cytoscape.min.js", "LICENSE"]),
    ("three", "0.187.0",
     "sha512-Qiu7R+Cmh8CstZsY1uJOSWnVlfo7ZtNLV7mF8Jltk3LB3AtDu9cRZlcnRKkAk8Y4z6KKw35z7Y7Urd7jWY8etA==",
     ["build/three.core.js", "build/three.module.js", "LICENSE"]),
    ("d3", "7.9.2",
     "sha512-ZKb/mONPVKzaO5UlcWcwN8bS4ezvQaYu+bsou+XgNABdGC800kwH651ADTbbTxMPHW13UlvbQafdmJQDk1w7Mg==",
     ["dist/d3.min.js", "LICENSE"]),
    ("topojson-client", "3.1.0",
     "sha512-605uxS6bcYxGXw9qi62XyrV6Q3xwbndjachmNxu8HWTtVPxZfEJN9fd/SZS1Q54Sn2y0TMyMxFj/cJINqGHrKw==",
     ["dist/topojson-client.min.js", "LICENSE"]),
    ("world-atlas", "2.0.2",
     "sha512-IXfV0qwlKXpckz1FhwXVwKRjiIhOnWttOskm5CtxMsjgE/MXAYRHWJqgXOpM8IkcPBoXnyTU5lFHcYa5ChG0LQ==",
     ["countries-50m.json", "countries-110m.json", "LICENSE"]),
    ("katex", "0.19.4",
     "sha512-A6BFAST8DIJsneMOcyX59AYfUi7CMul1Mr37YVBLGtXNaSvhY0LBLZPffzlrLtWz2eAtV2DYrR6RkK1rvq2aXw==",
     ["dist/katex.min.js", "dist/katex.min.css", "dist/contrib/mhchem.min.js", "LICENSE",
      *(f"dist/fonts/KaTeX_{n}.woff2" for n in (
          "AMS-Regular", "Caligraphic-Bold", "Caligraphic-Regular", "Fraktur-Bold", "Fraktur-Regular", "Main-Bold",
          "Main-BoldItalic", "Main-Italic", "Main-Regular", "Math-BoldItalic", "Math-Italic", "SansSerif-Bold",
          "SansSerif-Italic", "SansSerif-Regular", "Script-Regular", "Size1-Regular", "Size2-Regular",
          "Size3-Regular", "Size4-Regular", "Typewriter-Regular"))]),
    ("matter-js", "0.20.0",
     "sha512-iC9fYR7zVT3HppNnsFsp9XOoQdQN2tUyfaKg4CHLH8bN+j6GT4Gw7IH2rP0tflAebrHFw730RR3DkVSZRX8hwA==",
     ["build/matter.min.js", "LICENSE"]),
    ("cannon-es", "0.20.0",
     "sha512-eZhWTZIkFOnMAJOgfXJa9+b3kVlvG+FX4mdkpePev/w/rP5V8NRquGyEozcjPfEoXUlb+p7d9SUcmDSn14prOA==",
     ["dist/cannon-es.cjs.js", "LICENSE"]),
]


def lib_dir(name: str, version: str) -> Path:
    return CACHE / f"{name}-{version}"


def _download(url: str, attempts: int = 4) -> bytes:
    last = None
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=120) as resp:      # noqa: S310 - fixed https URL
                return resp.read()
        except OSError as exc:                                          # reset, timeout: try again
            last = exc
    raise SystemExit(f"download failed: {url}: {last}")


def fetch(name: str, version: str, integrity: str, keep: list[str], local: Path | None = None) -> Path:
    out = lib_dir(name, version)
    if all((out / f).is_file() for f in keep):
        return out
    tgz = local / f"{name}-{version}.tgz" if local is not None else None
    if tgz is not None and tgz.is_file():
        data = tgz.read_bytes()                       # checked against the same pinned digest
    else:
        data = _download(f"{REGISTRY}/{name}/-/{name}-{version}.tgz")
    digest = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
    if digest != integrity:
        raise SystemExit(f"{name} {version}: integrity mismatch ({digest[:30]}...), nothing extracted")
    out.mkdir(parents=True, exist_ok=True)
    wanted = {f"package/{f}": f for f in keep}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            rel = wanted.get(member.name)
            if rel is None or not member.isfile():
                continue                                          # only the named regular files
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
    missing = [f for f in keep if not (out / f).is_file()]
    if missing:
        raise SystemExit(f"{name} {version}: missing {missing}")
    return out


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--tarballs", type=Path, help="folder with already downloaded <name>-<version>.tgz files")
    args = ap.parse_args()
    for name, version, integrity, keep in PINS:
        path = fetch(name, version, integrity, keep, args.tarballs)
        print(f"{name} {version}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
