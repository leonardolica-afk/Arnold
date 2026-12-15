# Phase 1 acceptance (2026-12-15)

Everything below was **measured on this machine** with the committed code. Nothing is
simulated unless it says "fake" or "fixture". Raw outputs are in `benchmarks/runs/`
(Git-ignored; regenerate with the commands given).

Machine: Windows 11 Pro 10.0.26300 · Intel Core i5-14400F (16 threads) · 31.8 GB RAM ·
NVIDIA RTX 5060 Ti 16 GB (driver 610.88, compute 12.0) · Python 3.14.7.
Runtimes: llama.cpp b12977 (CUDA 13.5) · browser-use 0.13.14 + Playwright Chromium 1248 ·
laya 0.6.0 + PyTorch 2.14.1+cu130 · checkpoint `cklxx/laya-browser@645cf366`.

## 1. Automated tests

`.venv\Scripts\python.exe -m pytest tests -q` → **305 passed** (about 65 s). The tests use
temporary data dirs, an empty HF cache, no runtimes and fake child processes (fake
llama-server, fake HF helper, fake decision server, a crashing fake parent). The 6 tests in
`test_integration_browser.py` drive the **real** browser worker (headless Chromium) on the
local fixture site with the rules-only router (no model weights, no network).

The 280 tests of the removed modules were replaced by tests of the new modules. Behaviours that
still apply were ported (SSE/protocol, policy, credentials, no-fallback routing, HF discovery,
downloads, registry, runtime lifecycle, Laya mapping and threshold, escalation, loop/deadline
limits, orphan cleanup, shutdown, no fabricated replies). Changed on purpose and asserted
the new way:
* Loopback navigation now needs an explicit opt-in. It used to be allowed by default.
* Switching the model keeps the conversation (the Phase 1 requirement). The old window
  cleared it, or asked to.

Not ported: legacy-only machinery (the synthetic Laya evaluation runner, the old widget layout
checks).

## 2. Scripted GUI acceptance (real models, real widgets)

`python scripts/gui_acceptance.py main` then `... reopen` (user-triggered; offscreen window,
temporary data dir, the user's credential store untouched). **main: 22/22, reopen: 7/7.**

| step | result |
|---|---|
| HF cache scan → library | Qwen3-4B-Instruct-2507 Q4_K_M and Qwen2-7B-Instruct q3_k_m registered |
| load Qwen3-4B from the Chat selector | ready in 1.86 s, n_ctx 8192, **37/37 layers on GPU** (shown in the Chat status) |
| two turns | the 2nd answer uses the 1st ("Teal."); 0.03 s to first token, ~100 tok/s |
| Stop mid-stream | status `stopped`, partial text kept, excluded from later context |
| switch to Qwen2-7B | ready in 3.35 s; the answer uses the earlier history; labelled with the new model |
| switch back to Qwen3-4B | ready in 2.25 s |
| Settings → Decision model → Start | Laya ready on CUDA, load 6.25 s, warm-up 491/29 ms, 1247 MiB VRAM |
| Settings → Test decision | CLICK "API reference" (p_op 0.93, p_target 0.97), 29 ms model, 51 ms round trip, matches the expected choice |
| Chat → Run as browser task → Authorize | task card shows mode/routing/sites; Browser page opens; hybrid task **succeeded** (port 8765), headless as configured |
| result back in Chat | "Browser task finished: The server listens on port 8765 by default …" |
| close the window | llama-server, decision server, browser worker and all Chromium processes gone |
| reopen with Hugging Face unreachable | history restored; library restored; **Load** loads the model in 2.1 s; local chat still remembers "teal"; Discover shows "Search failed … nothing is shown instead of real results" (kind `offline`, ~2 s) with 0 rows |

Visual inspection (offscreen renders at 980×640, 1280×820, 1920×1040 of every page and
Settings section). Defects found and fixed:
* the Models detail pane was squeezed to about 70 px;
* the Settings button stretched, and fields grew to 1500 px when maximised;
* the Diagnostics view was too small and showed stale data;
* Recent tasks scrolled sideways;
* a headless setting still opened a window;
* Settings checkboxes didn't follow changes made elsewhere.

## 3. Model downloads (budget ≈5 GiB; used ≈3.2 GB by this pass)

| artifact | how | result |
|---|---|---|
| `unsloth/Qwen3-4B-Instruct-2507-GGUF@a06e946…` `Q4_K_M.gguf` | the app's `DownloadManager` (2026-12-14) | 2,497,281,120 bytes in ~53.5 s **including SHA-256 verification** (`3605803b…e597`, matches the hub's published hash); registered verified, arch qwen3, 4.02 B params |
| `cklxx/laya-browser@645cf366` (5 files, 678 MB) | download 2026-12-14; re-checked today through the app's `hub_cli snapshot` path against the live hub | files matched, `model.safetensors` SHA-256 verified |
| `ggml-org/models` stories15M (18 MB) | runtime smoke test | used only for llama-server checks |

The user's own Qwen2-7B files were already in the cache. Separately, the real data folder shows
a 7.1 GB `0bserverx/Qwen3.8-27B-…-GGUF` IQ1_S file. It was downloaded through Arnold's Models
page outside this pass (2026-12-14 15:19), registered as verified, and loaded with 65/65 layers
on the GPU, per the app log. It was not started by this pass and does not count toward its budget.

## 4. Browser benchmark (real models, local fixture site)

`python scripts/benchmark_browser.py --model <Qwen3-4B Q4_K_M> --decision --repeats 3`
→ `benchmarks/runs/browser-20261215-095036.json`.

* Seven tasks (smoke, api, search, config, changelog, prefs with an approved form submission,
  prompt-injection page), three repeats.
* Each router gets a new worker and session; the first navigation is measured separately
  (0.11–0.14 s).
* System 2 is Qwen3-4B (local, 37/37 GPU layers); System 1 is Laya on CUDA.
* Both run on the same GPU, called sequentially, never concurrently.
* VRAM: 1027 MiB baseline, 4777 MiB with System 2, 6482 MiB with both.

| router | success | median wall | p90 wall | cold median | steps | System 2 decision calls | System 1 calls | escalations | failed actions | policy blocks | verification ms (total) | S1 median rtt | S2 median call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reasoning only | **18/21** | 2.06 s | 3.55 s | 2.07 s | 61 | 68 | 0 | – | 0 | 3 | 6683 | – | 312 ms |
| **hybrid** | **21/21** | **1.76 s** | 3.33 s | 1.79 s | 45 | **15** | 27 | 15 | 3 | 0 | 9431 | 37 ms | 371 ms |
| rules + System 1 | 9/21 | 0.33 s | 1.34 s | 0.35 s | 39 | 0 | 24 | – | 3 | 0 | 0 | 36 ms | – |
| rules only | 9/21 | 0.12 s | 1.38 s | 0.13 s | 36 | 0 | 0 | – | 0 | 0 | 0 | – | – |

What this shows (and does not):
* **Hybrid was faster and more reliable than reasoning-only on this task set.**
  * Median wall time fell by 15% and mean wall time by 30% (1.80 s vs 2.57 s).
  * Success was 21/21 vs 18/21.
  * System 2 decision calls fell by 78% (15 vs 68).
  * Estimated System 2 time per 21 runs (calls × median call + verification) was ≈15 s vs ≈28 s.
* Hybrid spends **more** time on verification (answer checks after page changes). That is the
  price of not trusting Laya's DONE or Laya walking away from an answer page.
* Reasoning-only failed 3 runs by repeating an action until the loop guard stopped it: "Language"
  twice in prefs, "Configuration" once in search.
* Rules-only and rules + System 1 solve only the explicitly quoted tasks (smoke, api, search).
  Without System 2 they cannot read answers, do the form task or verify completion. They are
  measurement baselines, not user-facing defaults.
* An independent ×3 run on 2026-12-14 (`browser-20261214-134005.json`, before the last fixes)
  gave the same picture: hybrid 21/21 at a 1.99 s median, reasoning-only 19/21 at 2.25 s, 15 vs 69
  System 2 calls.
* Limits: a small fictional site, one machine, one System 2 model (4 B, fast on this GPU). With
  a slower System 2 the saving per avoided call grows; with an API model it also saves cost.
  Neither of those was measured here.

## 5. Not verified in this pass (manual checks remaining)

* **Visible browser window:** ran once by accident during the first GUI acceptance and completed
  its task (the bug that ignored the headless setting). Not re-run on purpose. Check: Browser page
  → untick Headless → Start browser.
* **A real remote API provider:** not called. That would be paid inference and was not authorised.
  API chat was tested against an in-process OpenAI-compatible fake. Check: Settings → Reasoning →
  API profiles → Test connection, then chat.
* **Saving a key in the real Windows Credential Manager:** tests use a fake store; the real
  backend was detected (`WinVaultKeyring`). Check: remember a key, restart, confirm "key available".
* **A real interactive window at minimum/normal/maximised sizes:** inspected offscreen only.
* **The browser on real public sites** (docs.python.org and similar): only the local fixture site
  was automated.
* **Fresh `scripts/setup_runtimes.py --laya` and `--llama`:** not re-run; that is ~3 GB of
  downloads. `--browser` was run fresh into a scratch folder and passed the real-browser tests.
