# Upstream components

Reference clones live in the Git-ignored `_references/` folder (read as reference
material only; no upstream installation script was executed). Runtime
dependencies are pinned in `requirements/*.txt` and `scripts/setup_runtimes.py`.

| component | source | pinned revision | licence | how Arnold uses it |
|---|---|---|---|---|
| Browser Use | https://github.com/browser-use/browser-use (reference) · PyPI `browser-use` (runtime) | source `6cc0b70` (2026-12-08); runtime **0.13.14** | MIT | **Library** in the isolated worker venv: `BrowserSession`, `BrowserProfile`, the `Tools` action registry. Not used: its LLM `Agent` loop, Browser Use Cloud, telemetry, the `evaluate`/file/upload/extract/screenshot tools. |
| Laya (package) | https://github.com/NandhaKishorM/laya · PyPI `laya` | source `a3f64e7` (2026-12-10); runtime **0.6.0** | Apache-2.0 | **Library** in venv-laya: `laya.load(model_dir, device, expected_sha256=…)` and `Agent.predict`. |
| laya-browser checkpoint | https://huggingface.co/cklxx/laya-browser | **645cf366a2ae35f1086e8c20eff48f909bb49206**, `model.safetensors` SHA-256 `82844f25…098e52` | Apache-2.0 (training data under their own licences, per the model card) | **Weights** for System 1, downloaded by Arnold only with the files it needs (`rl_agent_config.json`, `model.safetensors`, `tokenizer/*`, `encoder/*`). Its `laya_browser.py` (request format) was reviewed and **adapted** into `src/arnold/decision/laya_format.py` with attribution. Its `modeling_laya_browser.py` (remote model code) is **not used and was never executed**. |
| llama.cpp | https://github.com/ggml-org/llama.cpp | release **b12977**, commit `1579b02545274244eb159d204218d8dfab37baf0` | MIT | **Binary**: `llama-server.exe` from `llama-b12977-bin-win-cuda-13.5-x64.zip` (SHA-256 `9498ee96…a6e`) + `cudart-llama-bin-win-cuda-13.5-x64.zip` (SHA-256 `c2bf4cc2…cba`). The supported-architecture list in `models/compat.py` comes from `src/llama-arch.cpp` of this commit. |
| huggingface_hub | https://github.com/huggingface/huggingface_hub · PyPI | **2.2.0** (app), 2.7.0 (venv-laya) | Apache-2.0 | **Library**: model search/details, pinned downloads (`hf_hub_download`), anonymous (`token=False`). |
| Playwright + Chromium | PyPI `playwright` | **1.64.1** (Chromium build 1248) | Apache-2.0 (Chromium: BSD-style) | Only to install the automation Chromium into `%LOCALAPPDATA%\ms-playwright`; the worker drives it through browser-use (CDP). The user's own browser is never used. |
| PySide6 | PyPI | **6.11.2** | LGPL-3.0 | GUI toolkit (unchanged dynamic linking). |
| keyring | PyPI | **25.7.0** | MIT | OS credential store (Windows Credential Manager). |
| PyTorch | https://download.pytorch.org/whl/cu130 | **2.14.1+cu130** | BSD-3-Clause | Laya inference on CUDA (sm_120 supported by cu130). |
| transformers | PyPI | **5.27.1** | Apache-2.0 | Laya's encoder/tokenizer, built from local config files (no remote code). |
| faster-whisper | https://github.com/SYSTRAN/faster-whisper · PyPI | **1.2.1** (with CTranslate2 **4.9.3**, PyAV 19.1.0) | MIT | **Library** in `runtimes/venv-voice` (`voice/worker.py`): speech recognition, int8 on CPU, built-in VAD filter. |
| Whisper small (CTranslate2) | https://huggingface.co/Systran/faster-whisper-small | **536b0662742c02347bc0e980a01041f333bce120**, `model.bin` SHA-256 `3e305921…d671` | MIT (OpenAI Whisper weights) | **Weights** (~484 MB), downloaded by Arnold file by file with every file verified (`voice/models.py`). |
| kokoro-onnx | https://github.com/thewh1teagle/kokoro-onnx · PyPI | **0.4.7** | MIT | **Library** in venv-voice: Kokoro inference on ONNX Runtime **1.32.0** (MIT), CPU. |
| Kokoro-82M ONNX | https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX | **1939ad2a8e416c0acfeecc08a694d14ef25f2231**, `onnx/model.onnx` SHA-256 `8fbea51e…34cb` + 21 pinned voice files | Apache-2.0 | **Weights** (~336 MB) for speech synthesis. Arnold writes the voice styles into the `voices.bin` kokoro-onnx expects, locally. |
| phonemizer-fork + espeakng-loader (espeak-ng) | PyPI | **3.3.1** / **0.2.4** | **GPL-3.0+** (espeak-ng: GPL-3.0+) | Pulled in by kokoro-onnx for text-to-phoneme. They run only inside the separate venv-voice **process**, which Arnold talks to over JSON lines on stdin/stdout; Arnold's own code does not import or link them. Keep that boundary if Arnold is ever distributed. |
| Visual page (`src/arnold/visual/web/`, Arnold's own code) | built by `scripts/build_visual_stage.py` into `visual/assets/stage.html` | page SHA-256 in `visual/assets/manifest.json` | (Arnold) | One offline page: every script inline and allowed by its own SHA-256 in the CSP (no `unsafe-eval`, `connect-src 'none'`). Libraries come from `.cache/visual-libs/`, filled by `scripts/fetch_visual_libs.py`: npm tarballs checked against pinned sha512 SRI digests, only the needed files extracted, no package script run. Licence texts: `visual/assets/THIRD_PARTY_NOTICES.txt`. The user's Visualization Kit bundle (outside Git) was the reference for the earlier v1 page only. |
| Apache ECharts (+ zrender) | npm `echarts` | **6.1.0** | Apache-2.0 (zrender BSD-3-Clause) | The chart types of `kind: plot` that are not drawn by hand over d3 (line, bars, stacked, pie/donut/rose, scatter, bubble, boxplot, heatmap, radar, sankey, funnel, gauge, treemap, sunburst, waterfall, pareto, polar, bar race, ...). The page builds every option itself from validated data. |
| Cytoscape.js | npm `cytoscape` | **3.35.1** | MIT | Node graphs (flowchart, cycle, tree, mind map, network). The layouts are Arnold's own (no layout plug-ins). |
| three.js | npm `three` | **0.187.0** (r187) | MIT | 3D: the orbit, the globe, the solar system, atoms, basic shapes; a Canvas 2D fallback without WebGL 2. ES modules turned into a global by a checked rewrite of import/export lines. |
| d3 | npm `d3` | **7.9.2** | ISC | Flat map projections and geo maths for `kind: map`/`globe`; the full build since 0.59 (contours, forces, hierarchies for the labs); since 0.74 also the hand-drawn chart types (`visual/web/forms*.js`). |
| lobe-icons | npm `@lobehub/icons-static-svg` | **1.107.0** | MIT | 61 one-colour maker logos in `ui/assets/brands/` (see its NOTICE.txt); trademarks of their owners, shown only to say whose model it is. |
| topojson-client | npm `topojson-client` | **3.1.0** | ISC | Decodes the country shapes. |
| KaTeX (+ mhchem) | npm `katex` | **0.19.4** | MIT (fonts: SIL OFL 1.1) | Formulas in the visual page (`visual/web/tex.js`), rendered with `trust: false`. Since 0.66 its 20 TrueType fonts are also in `src/arnold/maths/fonts/` (licence beside them) for the chat's formulas, which Arnold's own code sets (`maths/`, `ui/formula.py`). |
| matter-js | npm `matter-js` | **0.20.0** | MIT | 2D rigid bodies in the labs that stack, collide and swing. |
| cannon-es | npm `cannon-es` | **0.20.0** | MIT | 3D rigid bodies in the labs. |
| Hubot Sans | https://github.com/github/hubot-sans | release **v1.0.1** | SIL OFL 1.1 | The typeface of the visual page and, since 0.65, of the whole window (`ui/typeface.py`; `ui/assets/fonts/`, licence beside it). The release publishes no digest: downloaded over HTTPS, not checked against one. |
| JetBrains Mono | https://github.com/JetBrains/JetBrainsMono | release **2.304** | SIL OFL 1.1 | Code in the visual page and, since 0.65, in the window (same folder, same note on digests). |
| world-atlas (Natural Earth 1:110m countries) | npm `world-atlas` | **2.0.2** | ISC (data: Natural Earth, public domain) | Country shapes; `visual/countries.json` (ISO numeric id + name) is generated from it. |
| Qt WebEngine / Qt WebChannel | with PySide6 | **6.11.2** (matched) | LGPL-3.0 | Shows the page (`ui/visual_host.py`) in an isolated off-the-record profile; Chromium's own sandbox stays on. |
| Hermes Agent | https://github.com/NousResearch/hermes-agent | `3158e077` (2026-12-14) | MIT | **Reference only.** Read for agent-loop and memory design ideas; no code copied. Its memory/skills features are Phase 2 material. |
| OpenJarvis | https://github.com/open-jarvis/OpenJarvis | `bb5bd1a` (2026-11-10) | Apache-2.0 | **Reference only**; no code copied. |
| Laya fine-tuning docs | `_references/laya/docs/finetune.md`, `finetune_browser_agent.md` | with the package source above | Apache-2.0 | **Reference only**; Phase 1 does no fine-tuning. |
| Hugging Face Hub docs | https://huggingface.co/docs/huggingface_hub | n/a | n/a | Reference for the download/cache API. |

## Upstream behaviours Arnold works around (measured on the pinned versions)

* **browser-use 0.13.14, empty allowlist means "allow everything."**
  `BrowserProfile(allowed_domains=[])` disables the domain watchdog. Arnold
  always passes at least the sentinel `navigation-disabled.invalid`, and also
  validates every navigation itself before and after each action.
* **browser-use 0.13.14, disallowed navigations become `about:blank`.** The
  agent treats an unexpected `about:blank` as a policy block, records it and
  returns to the previous page.
* **browser-use 0.13.14 copies Chrome profiles into %TEMP% and never deletes
  the copy.** `BrowserProfile._copy_profile` copies any user-data dir whose
  path lacks `browser-use-user-data-dir-` when the executable is Chrome-like.
  Arnold names its profiles `browser-use-user-data-dir-arnold-*` inside its own
  data folder, so the copy never happens, and deletes them when the session
  stops; stale ones are removed at the next start.
* **laya 0.6.0 rewrites `tokenizer/tokenizer_config.json`.**
  `_fix_tokenizer_config` atomically rewrites that file inside the snapshot
  folder (a snapshot entry, not the content-addressed blob) at load time.
  Arnold verifies `model.safetensors` (the weights) by SHA-256 before loading;
  the tokenizer config is not hash-pinned for this reason.
* **huggingface_hub 2.x retries connection errors five times with back-off
  (~35 s).** The HF helper does a single TCP pre-flight to the hub (or the
  configured proxy) first, so an outage is reported as "offline" in seconds.
* **llama.cpp b12977 logs device placement only at verbosity 4.** Arnold
  launches it with `-lv 4` (measured: ~180 start-up lines, ~33 lines per
  request) to show "GPU … · N/M layers on GPU" in the UI.
* **Windows venv `python.exe` is a launcher** that starts the real interpreter
  as a child. Arnold assigns a child's existing descendants to its job object
  as well (`procjob.assign_tree`).
