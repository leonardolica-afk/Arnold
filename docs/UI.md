# Interface guide

The design source is `UI Kit/ARNOLD_UI.md` with its reference images and motion film (kept
outside Git). This guide covers what was built from it, how to tune it and how to check it.

## What you see

| area | behaviour |
|---|---|
| **Home** | The eye on a dark stage. Hollow while Arnold starts; a dim white point once a reasoning model is usable; red while a reply is being thought; white, following the real voice amplitude, while Arnold speaks. During a long turn the point glances aside and the opening contracts in phases. |
| **Chat** | Slides in beside the stage (Ctrl+J, or the chat button in the header). One width drives chat, stage and eye centre, so the eye recentres as the pane opens. Drag the divider, or focus it and use the arrow keys (Shift for larger steps), Home/End or double-click to reset. Below 661 px of width chat and stage take turns (compact mode). |
| **Streamed text** | Appears at 50 % opacity as tokens arrive and rises to 100 % in step with the spoken audio. Without a voice it is shown at full opacity. |
| **Diagrams** | A reply that contains a ` ```diagram ` block shows a "Show diagram" chip; the diagram takes the stage, the eye fades and its light moves to the bottom-right corner. Esc closes the diagram first, then the chat. |
| **Memory** | Search memories and the event log; accept or reject proposed memories. |
| **Logs** | The application log (bottom of the rail), refreshing while visible. |
| **Settings → Voice & appearance** | Voice on/off, output and input, voice, speed, volume, recognition language, Start/Stop voice (install with `setup_runtimes.py --voice`), reduced motion, native title bar, "Reload tuning". |

Shortcuts: Ctrl+J chat · Ctrl+Space talk (start/stop listening) · Ctrl+. stop (reply and speech)
· Esc close diagram / chat (or stop, when a reply is running and focus is in the chat) ·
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

## Checking it

```powershell
$env:QT_QPA_FONTDIR = "C:\Windows\Fonts"
.venv\Scripts\python.exe -m pytest tests\test_motion.py tests\test_eye.py tests\test_layout.py tests\test_home.py -q
.venv\Scripts\python.exe -I scripts\ui_snapshots.py <out-folder>                    # 1600x900
.venv\Scripts\python.exe -I scripts\ui_snapshots.py <out-folder> --size 1100x700
.venv\Scripts\python.exe main.py --ui-demo                                          # live, with a demo diagram
```

`ui_snapshots.py` uses a temporary data folder, loads no model and plays no sound. It writes the
reference states and three contact sheets rendered at exact timestamps (eye timeline, diagram
hand-off with a reversal, chat opening).

Measured on the development machine (offscreen, 1600×900): eye frame 1.2 ms
(shell 0.7, light 0.14, atmosphere 0.13); full stage paint ~3.8 ms; 4,884 points at R ≈ 96 px.

## Known limits

* The Windows 11 snap-layout flyout over the maximise button is not shown (the frameless header
  uses its own buttons). Resize borders, caption drag and maximise to the work area were checked
  on the real frame; drag-to-edge snapping and Win+Z were not checked yet.
* The eye renders 1 px points; a heavier point look would need a cached or GPU path.
* Recognition latency on CPU is about 2.9 s for a short phrase (faster-whisper small, int8).
