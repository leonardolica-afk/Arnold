"""Build Arnold's visual page (development step, not run by Arnold).

    .venv\\Scripts\\python.exe -I scripts\\fetch_visual_libs.py     # once: pinned libraries
    .venv\\Scripts\\python.exe -I scripts\\build_visual_stage.py

Inputs:
* ``src/arnold/visual/web/``: Arnold's own page (``page.html``, ``board.css``, ``core.js`` and the
  renderers ``r_*.js``), plain readable source;
* ``.cache/visual-libs/``: the pinned, integrity-checked libraries (``fetch_visual_libs.py``):
  Apache ECharts 6.1.0, Cytoscape.js 3.35.1, three.js r187, d3 7.9.2, topojson-client 3.1.0 and
  the Natural Earth country shapes from world-atlas 2.0.2;
* ``src/arnold/visual/visual.schema.json``: embedded so the page validates with the same rules.

Output (``src/arnold/visual/assets/``):
    stage.html                one self-contained page; every script inline and allowed by its own
                              SHA-256 in the Content-Security-Policy (no 'unsafe-eval', no
                              network, no files); three.js's ES modules are turned into a plain
                              global by a checked, mechanical rewrite of their import/export lines
    THIRD_PARTY_NOTICES.txt   the licence of every bundled library
    manifest.json             library versions, input and output digests (checked by the tests)
and ``src/arnold/visual/countries.json`` (ISO 3166 numeric id + Natural Earth name), which
Python uses to resolve country names a model writes to the shapes the page has.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_visual_libs import PINS, lib_dir  # noqa: E402

WEB = ROOT / "src" / "arnold" / "visual" / "web"
OUT = ROOT / "src" / "arnold" / "visual" / "assets"
SCHEMA = ROOT / "src" / "arnold" / "visual" / "visual.schema.json"
COUNTRIES = ROOT / "src" / "arnold" / "visual" / "countries.json"
APP_FILES = ["core.js", "r_chart.js", "r_graph.js", "r_geo.js", "r_scene.js", "r_sim.js", "r_info.js"]
CSP = ("default-src 'none'; script-src {hashes}; style-src 'unsafe-inline'; img-src data: blob:; "
       "connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; worker-src 'none'; frame-src 'none'")


def lib(name: str, rel: str) -> str:
    for n, version, _integrity, keep in PINS:
        if n == name:
            if rel not in keep:
                raise SystemExit(f"build: {name}/{rel} is not a pinned file")
            path = lib_dir(n, version) / rel
            if not path.is_file():
                raise SystemExit(f"build: {path} missing; run scripts/fetch_visual_libs.py first")
            return path.read_text(encoding="utf-8")
    raise SystemExit(f"build: {name} is not pinned")


def _exports(clause: str) -> list[tuple[str, str]]:
    """``A, B as C`` -> [(local, exported)]."""
    out = []
    for part in clause.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"([A-Za-z_$][\w$]*)(?:\s+as\s+([A-Za-z_$][\w$]*))?", part)
        if not m:
            raise SystemExit(f"build: unexpected export item {part!r}")
        out.append((m.group(1), m.group(2) or m.group(1)))
    return out


def three_global() -> str:
    """three.core.js + three.module.js (ES modules) -> one classic script defining ``THREE``.

    The rewrite touches only the module syntax lines and refuses anything it does not expect:
    core has exactly one ``export {...};`` and no imports; module has exactly one import from
    './three.core.js', one re-export from it and one ``export {...};``."""
    core = lib("three", "build/three.core.js")
    mod = lib("three", "build/three.module.js")
    if re.search(r"^\s*import\b|\bimport\s*\(|import\.meta", core, re.M):
        raise SystemExit("build: three.core.js imports something")
    core_exports = re.findall(r"^export \{([^}]*)\};\s*$", core, re.M)
    if len(core_exports) != 1 or len(re.findall(r"^\s*export\b", core, re.M)) != 1:
        raise SystemExit("build: three.core.js export layout changed")
    pairs = _exports(core_exports[0])
    core_js = re.sub(r"^export \{[^}]*\};\s*$", "", core, flags=re.M)
    core_obj = ",".join(f"{exp}:{loc}" for loc, exp in pairs)
    imports = re.findall(r"^import \{([^}]*)\} from '\./three\.core\.js';\s*$", mod, re.M)
    reexports = re.findall(r"^export \{([^}]*)\} from '\./three\.core\.js';\s*$", mod, re.M)
    own = re.findall(r"^export \{([^}]*)\};\s*$", mod, re.M)
    if (len(imports), len(reexports), len(own)) != (1, 1, 1) or len(re.findall(r"^\s*(import|export)\b", mod, re.M)) != 3 \
            or re.search(r"\bimport\s*\(|import\.meta", mod):
        raise SystemExit("build: three.module.js import/export layout changed")
    # import {A as B} binds local B to core's exported A: const {A: B} = core
    destructure = ",".join(f"{exp}:{loc}" if exp != loc else exp for exp, loc in
                           [(name, alias) for name, alias in _exports(imports[0])])
    mod_js = re.sub(r"^import \{[^}]*\} from '\./three\.core\.js';\s*$", f"const {{{destructure}}} = __core;", mod, flags=re.M)
    mod_js = re.sub(r"^export \{[^}]*\} from '\./three\.core\.js';\s*$", "", mod_js, flags=re.M)
    mod_js = re.sub(r"^export \{[^}]*\};\s*$", "", mod_js, flags=re.M)
    own_obj = ",".join(f"{exp}:{loc}" for loc, exp in _exports(own[0]))
    return ("(function(){'use strict';\nconst __core=(function(){\n" + core_js + f"\nreturn {{{core_obj}}};\n}})();\n"
            "const __module=(function(){\n" + mod_js + f"\nreturn {{{own_obj}}};\n}})();\n"
            "window.THREE=Object.freeze(Object.assign({},__core,__module));\n})();")


def inline_safe(js: str) -> str:
    """Script text that cannot end its <script> element early (same JavaScript meaning)."""
    js = re.sub(r"</(script)", r"<\\/\1", js, flags=re.I)
    return js.replace("<!--", "<\\!--")


def build() -> dict:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    c50 = json.loads(lib("world-atlas", "countries-50m.json"))
    c110 = json.loads(lib("world-atlas", "countries-110m.json"))
    names = sorted({(str(g["id"]), g["properties"]["name"]) for g in c50["objects"]["countries"]["geometries"]
                    if g.get("id") is not None})
    COUNTRIES.write_text(json.dumps([{"id": i, "name": n} for i, n in names], ensure_ascii=True, indent=0) + "\n",
                         encoding="utf-8")
    data_js = ("window.ARNOLD_SCHEMA=" + json.dumps(schema, separators=(",", ":"), ensure_ascii=True) + ";\n"
               "window.ARNOLD_GEO={c50:" + json.dumps(c50, separators=(",", ":")) + ",c110:" +
               json.dumps(c110, separators=(",", ":")) + "};")
    app_js = "\n".join((WEB / f).read_text(encoding="utf-8") for f in APP_FILES) + "\nwindow.AV.init();\n"
    scripts = [("data", data_js),
               ("echarts", lib("echarts", "dist/echarts.min.js")),
               ("cytoscape", lib("cytoscape", "dist/cytoscape.min.js")),
               ("d3", lib("d3", "dist/d3.min.js")),
               ("topojson", lib("topojson-client", "dist/topojson-client.min.js")),
               ("three", three_global()),
               ("arnold", app_js)]
    blocks, hashes = [], []
    for _name, js in scripts:
        js = inline_safe(js)
        hashes.append("'sha256-" + base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode("ascii") + "'")
        blocks.append(f"<script>{js}</script>")
    page = (WEB / "page.html").read_text(encoding="utf-8")
    css = (WEB / "board.css").read_text(encoding="utf-8")
    page = page.replace("{{CSP}}", CSP.format(hashes=" ".join(hashes))).replace("{{STYLE}}", css)
    page = page.replace("{{SCRIPTS}}", "\n".join(blocks))
    OUT.mkdir(parents=True, exist_ok=True)
    raw = page.encode("utf-8")
    (OUT / "stage.html").write_bytes(raw)
    notices = []
    for name, version, _i, keep in PINS:
        for rel in keep:
            if rel.startswith("LICENSE") or rel == "NOTICE":
                notices.append(f"---- {name} {version} ({rel}) ----\n" + (lib_dir(name, version) / rel).read_text(encoding="utf-8").strip())
    notices.append("---- Natural Earth (country shapes via world-atlas) ----\nMade with Natural Earth. Free vector and raster "
                   "map data @ naturalearthdata.com (public domain).")
    (OUT / "THIRD_PARTY_NOTICES.txt").write_text("\n\n".join(notices) + "\n", encoding="utf-8")
    manifest = {"page": "arnold-visual-board", "stage_sha256": hashlib.sha256(raw).hexdigest(),
                "script_hashes": [h.strip("'") for h in hashes],
                "libraries": {name: version for name, version, _i, _k in PINS},
                "sources": {f: hashlib.sha256((WEB / f).read_bytes()).hexdigest() for f in ["page.html", "board.css"] + APP_FILES},
                "schema_sha256": hashlib.sha256(SCHEMA.read_bytes()).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    m = build()
    print(json.dumps({k: v for k, v in m.items() if k != "sources"}, indent=2))
    print(f"stage.html: {(OUT / 'stage.html').stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
