# Interface guide

The design source is `UI Kit/ARNOLD_UI.md` with its reference images and motion film (kept
outside Git). This guide covers what was built from it, how to tune it and how to check it.

## What you see

| area | behaviour |
|---|---|
| **Home** | The eye on a dark stage. Hollow while Arnold starts; a dim white point once a reasoning model is usable; red while a reply is being thought; white, following the real voice amplitude, while Arnold speaks. During a long turn the point glances aside and the opening contracts in phases. |
| **Chat** | Slides in beside the stage (Ctrl+J, or the chat button in the header). One width drives chat, stage and eye centre, so the eye recentres as the pane opens. Drag the divider, or focus it and use the arrow keys (Shift for larger steps), Home/End or double-click to reset. Below 661 px of width chat and stage take turns (compact mode). |
| **Streamed text** | Appears at 50 % opacity as tokens arrive and rises to 100 % in step with the spoken audio. Without a voice it is shown at full opacity. |
| **Visual answers** | Ask "show me…", "help me visualize…", "plot these…" (English or Portuguese) and Arnold answers in text and voice as usual, then draws an interactive visual on the stage: a relationship diagram, a line or bar chart of the numbers you gave, or an orbit simulation. The eye fades and a single light settles 36 px inside the stage's lower-right corner (left of the chat); closing reverses the hand-off from wherever it is. Select a node, point or body to read its details; drag, scroll to zoom, Reset to refit; the orbit has Pause and speed/gravity sliders. Then ask about it ("what happens at this step?", "as bars", "keep gravity the same and change speed to 1.15"): edits of charts and the orbit are applied instantly without the model. Every answer with a visual keeps a **Show visual** chip that reopens it from the saved data (also offline, after a restart). Esc closes the visual first, then the chat. Settings → Visual answers: *When I ask* (default), *Automatically, when a picture really helps*, or *Off*. |
| **Memory** | Search memories and the event log; accept or reject proposed memories. |
| **Logs** | The application log (bottom of the rail), refreshing while visible. |
| **Settings → Voice & appearance** | Voice on/off, output and input, voice, speed, volume, recognition language, Start/Stop voice (install with `setup_runtimes.py --voice`), reduced motion, native title bar, "Reload tuning". |

Shortcuts: Ctrl+J chat · Ctrl+Space talk (start/stop listening) · Ctrl+. stop (reply and speech)
· Esc close visual / chat (or stop, when a reply is running and focus is in the chat) ·
Enter send · Shift+Enter new line.

Reduced motion (`system` follows Windows "Show animations"; `on`/`off` override): movement is
replaced by short fades, the eye does not glance, and springs jump.

## Tuning

Every visual and motion value lives in `src/arnold/ui/tuning.py`, grouped as `eye`, `light`,
`choreo`, `glance`, `voice`, `graphic`, `layout`, `motion`, `text`. To change values without
editing code:

1. Print the defaults: `.venv\Scripts\python.exe -m arnold.ui.tuning > defaults.json`
   (run from `src`, or with `PYTHONPATH=src`).
2. Put only the keys you change in `%LOCALAPPDATA%\Arnold\ui_tuning.json`, e.g.

   ```json
   {"eye": {"size_ratio": 0.26, "rows": 38},
    "light": {"idle": 0.25},
    "glance": {"hold_ms": [900, 1400]},
    "text": {"unspoken_alpha": 0.45}}
   ```
3. Settings → Voice & appearance → **Reload tuning** (or restart). Unknown keys and wrong types
   are reported in the log and ignored; the rest still applies.

Useful knobs:

| key | default | effect |
|---|---|---|
| `eye.size_ratio`, `eye.min_d`, `eye.max_d` | 0.24, 88, 224 | eye diameter from the stage's short side |
| `eye.rows`, `eye.samples` | 34, 148 | density of the point mesh (cost grows with rows × samples) |
| `eye.mesh_gain` | 1.7 | shell brightness |
| `eye.point_size` | 1.0 | **keep at 1.0 or below**: above 1 px Qt leaves its fast point path and an eye frame goes from ~1 ms to ~30 ms |
| `light.idle`, `light.voice_gain` | 0.22, 0.66 | idle brightness; brightness = idle + gain × voice envelope |
| `light.red_spill` | 0.9 | how much the red light warms the mesh while thinking |
| `choreo.*` | spec §05 | durations of each state change (ms) |
| `glance.*` | spec | delay, displacement (× R), hold, return, stillness between glances |
| `voice.floor_db`, `voice.range_db`, `voice.attack_ms`, `voice.release_ms` | −48, 36, 65, 230 | how the light maps loudness |
| `voice.output_latency_ms` | 60 | extra delay between the device cursor and what you hear; raise it if the light leads the sound |
| `layout.chat_fraction`, `layout.chat_min`, `layout.stage_min` | 0.34, 300, 360 | default and limits of the chat width |
| `motion.drawer_settle_s` | 0.32 | how long the chat pane spring takes to settle |
| `text.unspoken_alpha` | 0.5 | opacity of streamed text not yet spoken |
| `graphic.handoff_ms` | 400 | eye ↔ visual hand-off |
| `graphic.reverse_carry` | 0.25 | momentum kept when a hand-off is reversed (1 = all, 0 = turn back at once) |
| `graphic.corner_inset`, `corner_core`, `corner_halo` | 36, 5, 21 | position and size of the corner light |

### Where the visuals' appearance lives

* **Inside the visual** (node and mark styles, colours, fonts, the cyan focus accent, the orbit's
  shaders, header and footer layout): the renderer bundle from the Visualization Kit
  (`Visualization Kit/Arnold_Visuals.html`, outside Git). Change it there, rebuild it with its own
  toolchain, then update `SOURCE_SHA256` in `scripts/build_visual_stage.py` and run
  `.venv\Scripts\python.exe -I scripts\build_visual_stage.py`.
* **Small page-level overrides** (transparent background, the orbit canvas edge feather): the
  injected style in `scripts/build_visual_stage.py`; rebuild as above.
* **The stage around it** (hand-off timing, eye fade, corner light, atmosphere): `ui/tuning.py`
  (`graphic`, `light`, `eye`) and `ui/stage.py`; no rebuild needed.

## Checking it

```powershell
$env:QT_QPA_FONTDIR = "C:\Windows\Fonts"
.venv\Scripts\python.exe -m pytest tests\test_motion.py tests\test_eye.py tests\test_layout.py tests\test_home.py -q
.venv\Scripts\python.exe -I scripts\ui_snapshots.py <out-folder>                    # 1600x900
.venv\Scripts\python.exe -I scripts\ui_snapshots.py <out-folder> --size 1100x700
$env:QT_QPA_PLATFORM = "windows"; .venv\Scripts\python.exe -I scripts\ui_snapshots.py <out>   # real GPU path
.venv\Scripts\python.exe -m pytest tests\test_visual_host.py -q                     # the real page (offscreen)
.venv\Scripts\python.exe main.py --visual-demo graph                                # developer only: graph|chart|orbit
```

`ui_snapshots.py` uses a temporary data folder, loads no model and plays no sound. It writes the
reference states (including graph, line chart, bars and orbit drawn by the real page) and three
contact sheets rendered at exact timestamps (eye timeline, visual hand-off with a reversal, chat
opening). `--visual-demo` (and the older `--ui-demo`) shows a Visualization Kit fixture from
`tests/fixtures/visual`; it is a development aid only, never used in a normal session.

Measured on the development machine (offscreen, 1600×900): eye frame 1.2 ms
(shell 0.7, light 0.14, atmosphere 0.13); full stage paint ~3.8 ms; 4,884 points at R ≈ 96 px.

Visual answers (real Windows platform, 1440×900, RTX GPU, fixtures): the first visual of a
session takes ~0.56–0.61 s, including a one-time ~0.35 s pause of the interface while Qt WebEngine
starts; afterwards a visual is on screen in 30–70 ms (median: graph 32, chart 29, orbit 56) with
no interface stall above 23 ms. Memory: the Arnold process grows from ~118 MB to ~236 MB when
WebEngine loads and stays within ~270–296 MB over 150 visual switches; the Chromium processes
hold ~125–139 MB. A closed visual is disposed and its page frozen.

## Known limits

* The Windows 11 snap-layout flyout over the maximise button is not shown (the frameless header
  uses its own buttons). Resize borders, caption drag and maximise to the work area were checked
  on the real frame; drag-to-edge snapping and Win+Z were not checked yet.
* The eye renders 1 px points; a heavier point look would need a cached or GPU path.
* Recognition latency on CPU is about 2.9 s for a short phrase (faster-whisper small, int8).
* Visual answers: graphs come from a structured pass of the reasoning model. Checked live with
  the local Qwen3-4B-Instruct-2507 (`scripts/visual_acceptance.py`, 13/13); API profiles only
  against scripted OpenAI-compatible fakes (including one that rejects `response_format` and
  answers with fenced, alias-named JSON), not against a real paid API yet. Graph labels are drawn on the canvas, so screen readers get the
  stage's text description (title, summary, items) rather than per-node elements. The first visual
  of a session briefly pauses the interface while WebEngine starts.
