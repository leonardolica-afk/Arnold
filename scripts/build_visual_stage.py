"""Build Arnold's visual stage page from the Visualization Kit (development step, not run by Arnold).

    .venv\\Scripts\\python.exe -I scripts\\build_visual_stage.py [--kit "Visualization Kit"]

Input: ``Visualization Kit/Arnold_Visuals.html``, the kit's self-contained interactive preview
(Apache ECharts 6.1.0 with the SVG renderer, Cytoscape.js 3.35.1, Three.js r187 with
OrbitControls and a Canvas 2D fallback, an ajv-compiled validator for the v1 visual schema, all
bundled offline under a strict Content-Security-Policy). The file is pinned by SHA-256 below;
a different kit build has to be reviewed and the pin updated on purpose.

Output (``src/arnold/visual/assets/``), the only renderer files Arnold ships:
    stage.html                 the page Arnold loads, with these deterministic changes only:
                               * demo mode off (``lW=true`` -> ``lW=false``): no tab strip,
                                 brand or simulated corner light, the close button and Esc
                                 report ``close`` to the host;
                               * the demo ``<nav>`` removed;
                               * transparent page background, so Arnold's own stage
                                 (atmosphere, eye and its single light) shows through;
                               * the CSP script hash recomputed for the (changed) inline script;
                               * the third-party notices moved to the file below.
    THIRD_PARTY_NOTICES.txt    licences of every bundled library, as shipped by the kit
    manifest.json              source and output digests (checked by the tests)
Nothing is downloaded and no npm/Node step runs here.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_NAME = "Arnold_Visuals.html"
SOURCE_SHA256 = "132c8a7b369c03b3232d4a62c6aa15d5d33da7341e89cbb0f98b91260139be7c"
OUT = ROOT / "src" / "arnold" / "visual" / "assets"

# Arnold's stage paints the atmosphere; the page only draws the visual on top of it.
# The orbit canvas is feathered at its top and bottom: the planet's halo is wider than the
# canvas is tall, and its clipped edge otherwise shows as a faint straight seam.
FEATHER = "linear-gradient(to bottom,transparent 0,#000 8%,#000 92%,transparent 100%)"
TRANSPARENT_CSS = ("<style>:root,body{background:transparent!important}"
                   "main{background:transparent!important}"
                   f".av-orbit-canvas{{-webkit-mask-image:{FEATHER};mask-image:{FEATHER}}}</style>\n</head>")


def _once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"build: expected exactly one {what}, found {count}")
    return text.replace(old, new)


def build(source: Path) -> dict:
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        raise SystemExit(f"build: {source.name} has SHA-256 {digest}, expected the reviewed {SOURCE_SHA256}")
    html = raw.decode("utf-8")
    html = _once(html, "lW=true", "lW=false", "demo flag")
    html, n = re.subn(r'<nav hidden aria-label="Examples">.*?</nav>\n', "", html, flags=re.S)
    if n != 1:
        raise SystemExit("build: demo navigation not found")
    m = re.search(r'<template id="thirdparty">(.*?)</template>', html, flags=re.S)
    if not m:
        raise SystemExit("build: third-party notices not found")
    notices = m.group(1).strip() + "\n"
    html = html[:m.start()] + html[m.end():]
    html = _once(html, "</head>", TRANSPARENT_CSS, "</head>")
    scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    if len(scripts) != 1:
        raise SystemExit(f"build: expected one inline script, found {len(scripts)}")
    new_hash = base64.b64encode(hashlib.sha256(scripts[0].encode("utf-8")).digest()).decode("ascii")
    html, n = re.subn(r"script-src 'sha256-[A-Za-z0-9+/=]+'", f"script-src 'sha256-{new_hash}'", html)
    if n != 1:
        raise SystemExit("build: CSP script-src not found")
    OUT.mkdir(parents=True, exist_ok=True)
    page = html.encode("utf-8")
    (OUT / "stage.html").write_bytes(page)
    (OUT / "THIRD_PARTY_NOTICES.txt").write_bytes(notices.encode("utf-8"))
    manifest = {"source": SOURCE_NAME, "source_sha256": digest,
                "stage_sha256": hashlib.sha256(page).hexdigest(),
                "script_csp_hash": f"sha256-{new_hash}",
                "libraries": {"echarts": "6.1.0", "zrender": "6.1.0", "cytoscape": "3.35.1", "three": "0.187.0",
                              "ajv": "8.20.0"}}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", type=Path, default=ROOT / "Visualization Kit")
    args = ap.parse_args()
    manifest = build(args.kit / SOURCE_NAME)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
