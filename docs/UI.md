# Interface guide

The design source is `UI Kit/ARNOLD_UI.md` with its reference images and motion film (kept
outside Git). This guide covers what was built from it, how to tune it and how to check it.

## What you see

| area | behaviour |
|---|---|
| **Home** | The eye on a dark stage. Hollow while Arnold starts; a dim white point once a reasoning model is usable; red while a reply is being thought; white, following the real voice amplitude, while Arnold speaks. During a long turn the point glances aside and the opening contracts in phases. While a model works in silence a bright comet runs round the opening (also in the mini eye and round the corner light beside a visual); it stops the moment words are heard and comes back when the voice has nothing more to say yet (0.61). |
| **Chat** | Slides in beside the stage (Ctrl+J, or the chat button in the header). One width drives chat, stage and eye centre, so the eye recentres as the pane opens. Drag the divider, or focus it and use the arrow keys (Shift for larger steps), Home/End or double-click to reset. Below 661 px of width chat and stage take turns (compact mode). |
| **Streamed text** | Appears at 50 % opacity as tokens arrive and rises to 100 % in step with the spoken audio. Without a voice it is shown at full opacity. |
| **Visual answers** | Arnold answers in text and voice as usual and, when a picture helps, draws an interactive visual beside the chat: charts (80 types: line, bars, stacked, pie/donut, scatter, bubble, boxplot, histogram, heatmap, radar, sankey, funnel, gauge, waterfall, pareto, treemap, bar race, slope, bump, dumbbell, bullet, violin, beeswarm, ridgeline, waffle, Venn, Gantt, candlestick, chord, ...; the form is chosen for the figures and the question, and a named one is kept), flowcharts, cycles, trees, mind maps and networks, a 3D globe or flat map with countries highlighted, the solar system, atoms, 3D shapes, simulations (double slit, pendulum, projectile, vectorscope, harmonics, spring, wave), key figures, timelines, comparison tables, and boards of 2–4 panels (side by side, grid or pages, following the window size). Prices, single facts, greetings and code get no visual. Figures from the model are labelled approximate; your own numbers are drawn exactly. Select an item to read its details; drag, zoom, Reset; then ask about it or edit it ("as a donut", "on a flat map", "change the wavelength to 600"): many edits are applied instantly without the model. A **Show visual** chip reopens a visual from the saved data. Esc closes the visual first, then the chat. Settings → Visual answers: *Whenever a visual helps* (default), *Only when I ask*, or *Off*. |
| **Eye (since 0.01)** | Rays are 3 px strokes with spacing that scales with the size; the rifling twist and the iris opacity follow how far the aperture is contracted. The gaze is organic: fixations, saccades, microsaccades, smooth pursuit, a slow multi-sine drift and pupil "hippus"; while thinking it wanders around one side instead of snapping home. Without a usable model the eye is off: no light, no motion, iris at 50 %. Click on the empty stage: the eye looks there after ~200 ms; hold to contract the iris, release to relax (not in red, not with reduced motion, not over a visual). Hidden or minimized, the stage draws nothing. |
| **At work (0.61)** | A reply without a word yet shows what Arnold is doing and for how long (*Thinking 14 s*, *Reading your message · 40 %*, *Searching the web*, *Making room on the graphics card*); after five seconds of thinking a local model can be told **Answer now**. The header says the same. |
| **Performance dial (0.62)** | Settings → Performance, the hardware panel and a small one at the lower left of Home (its words appear on hover). Drag it, click a mark, or use the arrow keys; the mouse wheel never turns it. |
| **Thinking knob (0.75)** | Beside the performance dial on Home and in the hardware panel: how long the big local model may think (at once, brief, careful, deep). The same setting as Settings → Reasoning → Thinking effort. |
| **Model bubble (0.75)** | The header's bubble names the model in use. A click opens the sheet with the other models; "All parts" adds the small model, voice, drawing, browser and reflex; "Details" gives the state of every part in words. |
| **Hardware panel (0.62)** | The tab at the right edge of every page, or Ctrl+M. Usage and temperatures first, then memory, then the rest. Drag its left edge to resize it (double-click: usual width); the button beside Close docks it, and the pages move over (with less than 560 px left for the page it floats again). Point at a part of the bar, the ring or the table and the same part lights up in the others. Esc closes it. |
| **Chain of thought (0.64)** | The tab at the left edge of Home, Ctrl+T, a click on *Thinking 14 s*, or **Show how I got here** under a reply. Above: the steps of the turn in order, thoughts as they are written, code as coloured code with a copy button. Below: the same turn as a living map, *2D* or *3D*. Wheel zooms at the pointer; a drag moves it (in 3D it turns it, the right button moves it); a double click or the frame button shows everything; a click on a bubble goes to its step, a double click on a page opens it in your browser. Drag the lines to resize; the arrows put text and map side by side over the whole page (Esc goes back). The arrows in its head go to earlier replies: the last 24, in memory only. |
| **Look (0.65)** | Hubot Sans for words, JetBrains Mono for code (`ui/typeface.py`, read for this program only). All sizes come from `ui/theme.py`: corners 6, 8, 12, 16 (a shape inside another takes the next smaller one), type 24, 18, 15, 14, 12, 11, gaps 4 to 32, one page margin. Buttons have no border; one tinted button per place is the main one. Settings are groups of rows (`ui/forms.py`): the name at the left, the control at the right edge, a switch for what acts at once, a note under its row. A path or a checksum stands on one line that gives way in its middle; a click copies all of it. |
| **While it loads (0.65)** | Placeholders in the shape of what will come (`ui/skeleton.py`): the search in Discover, the recommended models, a model's files, the models of an API profile. One light passes over all of them together; with reduced motion they stand still. On start an outline of the window appears in its last place after about 0.2 s (`ui/boot.py`); the thin line under the header moves on when a part of the start is done, and the outline fades out over the finished window. |
| **A reply (0.66)** | A column of blocks (`ui/blocks.py`). *Text*: formulas inside the lines, bold, italic, code, links (their address shows on hover; nothing opens by a click), lists with their own numbers, check lists, quotes. *Equations* on a line of their own: they break after an equals sign or get a little smaller before they move sideways; point at one to copy it as LaTeX. *Tables*: numbers to the right, headings on one line where there is room; point at one to copy its cells for a spreadsheet. *Code* with colours, its language and a copy button. What is too wide moves sideways by dragging, Shift and the wheel, or a touchpad; the page never does. Text can be selected with the mouse, a double click takes a word, Ctrl+C copies formulas as they were written. The same in the floating chat and in the chain of thought. |
| **Diagrams that follow the voice (0.67)** | While Arnold reads an answer aloud, the part it names lights up; in a system diagram the travelling light goes to that part, waits about seven seconds for the words and walks on. A click, the step slider and Pause always win. |
| **Updates (0.63)** | Rail → Updates (the version number stands under it). Shelves (story, decisions, parts, versions, left behind, next, proposals), a search, and an entry to read *in plain words* or *in depth*, with its diagrams; a click on one opens it on the stage. **Ask Arnold about this** puts a question in the chat. Two switches connect the record to the big model and to the small one; the Overview shows the same as the node *Arnold Updates*. |
| **Visual cards (0.62)** | A card says who wrote a visual (tooltip; in the line itself when it was an API). A small light marks one that was made in the background and not opened yet; one on its way says how far it is and has a cross to dismiss it. |
| **Chat** (additions) | Hover a reply for **Copy**, **Regenerate** (the latest reply), **Repeat** (speaks it again from the start) and **Copy full conversation (debug)** (a JSON header with version, core, hardware and recent warnings, then every message). History holds **projects**: folders of chats with optional instructions sent with every chat of that project; *New project…*, *Move this chat to*, rename, delete (chats are kept). The **globe** in the composer searches the web for that message (when the Web search switch is on); answers list their sources. |
| **Web search switch (since 0.06)** | In the header, beside the bell; **off at every start**. Off: nothing is searched, and a question that needs live facts (news, prices, weather, "latest", a recent year) gets a short reply with **Enable Web Search** (turns the switch on and asks again with a search) and **Answer without searching**; no model request is made for that reply. On: Settings → Web search decides how (*Automatically when a question needs it* or *Only with the globe*). In the automatic mode the globe beside the message box is on for every message (0.61): a question about the world is looked up, small talk and things to draw or write are not; switched off, that one message stays off the web. Providers: the whole web (DuckDuckGo Lite, default since 0.07, falling back to Wikipedia), Wikipedia, or your own SearXNG; hidden text and lines addressed to an AI are removed from pages. Results feed the answer and the visual drawn for it. |
| **Notifications** | The bell in the header: model ready/stopped, downloads finished/failed, internet lost/back (from Windows, no probing), voice problems, failed browser tasks, new model recommendations. A dot shows the worst unread level; opening the list marks them read. Session only. |
| **Vault** | Rail → Vault. Personal details for forms, encrypted with a password you choose the first time you open it (no built-in password; a vault from an earlier version on its temporary password asks for a new one before showing anything). Locks after idle minutes (Settings → Identity & privacy) and on exit; copy buttons per field; optional "let local models read it" (API models never). |
| **Arnold's replies (0.78)** | In the hardware panel: the score of the last reply (0 to 100), the scores before it as small bars (details on hover, a line under a test), what holds Arnold back with "Load it again" where that helps, and three buttons: Test now, Compare dial levels, Show history. The same figures answer "how is your performance?" in the chat. |
| **Back to the card by itself (0.79)** | Settings → Performance → "Load the big model again by itself when more of it fits on the graphics card" (on). Only after two quiet minutes with room, never during a reply, speech, typing, a browser task, a test or a full-screen program. A notice says what it brought. |
| **An API that is busy (0.85)** | The reply's row says *The provider is busy, asking again shortly* with the seconds; Stop ends it. The thinking knob counts for Google and OpenAI as well. |
| **Updates in sections (0.84)** | Updates → Versions: each version is told section by section (Interface, Visual engine, Fixes and eight more); the choice above the list keeps only the versions that changed one section. In the chat: "show me your latest interface improvements". |
| **Reading ahead (0.81)** | Settings → Performance → "Let the big model read the conversation while the small one gives its first take" (on). Nothing to see but a shorter wait; the Performance panel says how many seconds of reading were done ahead. |
| **Library (0.77)** | Everything Arnold can draw, as cards with a miniature of an example; shelves and search narrow it. A click opens the example on the stage, "Ask for one" (at the lower right of a card under the pointer) writes the start of the question into the chat. |
| **Model cards (0.76)** | My models and Discover: four buttons choose grid, carousel, one large or list (one choice for both). A click opens More info; in the carousel and under the large one a click first brings a card to the front. Arrow keys walk, Enter opens; the carousel is also dragged or turned with the wheel. |
| **Models → Recommended for this PC** | The banner on My models and Discover opens a page of Hub picks for this GPU/RAM by category: All picks, Conversational, Image Generation, Multi-Modal, Coder, Agentic (two each). Each card: the maker's logo, size and quantization, a magenta *Recommended for this PC* pill when it fits in VRAM, a speed estimate (none for image models), strengths read from the model card's tags, pros and cons (fit, licence, downloads, age, what Arnold can run). Checked when opened and missing, older than a week or made for other hardware; *Check again*. Offline: the last real result with its date, never a built-in list. Image models can be downloaded but Arnold cannot run them yet. |
| **Models → tiles and More info (since 0.06)** | Every model is a tile, since 0.83 with a breath of the colour of its kind, with its maker's logo (silver, Lobe Icons) or its category icon; a click anywhere on it opens **More info**: breadcrumb back, speed gauge (measured, or a bandwidth estimate labelled as one), Smartness (only after *Benchmark model*), hardware allocation (VRAM and RAM bars), the abliterated toggle, and **Quantization & file variants** (every GGUF file with its size, fit colour, estimated speed and Download). Search results without a size are estimated at Q4_K_M and say so. **Filter** opens a popover (model type, hardware compatibility, availability; Apply Filters / Cancel / Reset all); active filters show as removable chips. |
| **Overview (since 0.05, zoom since 0.06)** | Scroll to zoom toward the cursor (50–220 %), drag the background to pan, double-click it or press the fit button to reset; drag a region to move it. Zoomed out below 78 % or in a canvas narrower than 860 px, regions collapse to icon badges with their name in a tooltip. Hover rings follow the hardware-fit or state colour. The inspector is frosted glass (rgba(13, 18, 28, 0.72) over a blurred copy of the map). |
| **Knowledge (0.72)** | Rail → Knowledge. A folder of Markdown notes: tree, Recent, Pinned, Tags; a search (words, "exact", `-without`, `tag:`, `folder:`, `is:stale`, `is:open`, `is:alone`); a note to **Edit**, **Split** or **Read**; on the right the map, under it what links here, what it links to, related notes, headings.  Right-click a row for rename, move, pin, trash; drag it onto a folder. *More* has earlier versions. **Review (0.73)**: suggestions (add to the note, another note, replace the old line, not this), what deserves a look, what Arnold wrote. |
| **The map (0.83)** | Beside the note, there from the start; in a page narrower than 1,020 px under the files. Wheel, drag, hover, click; double click fits it; click a group's name to put it out. The line at its left makes it wider, the square or Ctrl+G gives it the whole room, the button in the header puts it away. A small eye is a note Arnold wrote; small rings are what it learned by itself, around the note they belong to (click: Memory). The drop opens **Appearance**: five palettes or your own (hue, spread, strength), what a colour says (group, how sure, how new), the colour of each group, dots, names. |
| **"Note this" (0.82)** | Say it alone, or "create me a note", "create a note about X", "save this to my notes", "anota isso": a note is made from the conversation, in the folder `From Arnold`. The reply names it; a click opens it. |
| **Notes in the chat (0.73)** | "From your notes: …" under a reply opens the note at its heading. "Add to my notes: …", "add to the note X: …", "create a note called X: …", "review my notes" (also in Portuguese) work without a model. Overview → Knowledge has the switches of both minds, suggestions and API models. |
| **Memory** | Search memories and the event log; accept or reject proposed memories. Since 0.07 Arnold learns as you talk: facts about you and **Skills and standing rules** ("always answer in Portuguese", "never use emojis"), each with **Forget**; the switch *Learn facts and rules as we talk* turns it off. Since 0.106 what stayed open stands there too, and conclusions with your words when you point at them. Since 0.107 **Diary** beside the event log: a page for each day of talk, with *Forget this day*; *Bring one up when it fits* is the switch for what comes up unasked. |
| **Discover types (since 0.07)** | Filter → Model type adds **Voice Engine** (Whisper and speech models) and **System 1** (the Brainstem's decision model); Show → **Chat models only** (on by default) hides models Arnold cannot chat with. A voice model's More info has *Use for hearing* / *Use as Arnold's voice*. |
| **Overview inspector (since 0.07)** | Badges are larger with 32 px icons. Selecting a region shows *Now* (what it is doing), *Quick settings* switches and buttons; the core shows mode, default model, API profile, context, GPU layers, Load/Unload and *Change model →*. The Visual Cortex is yellow until an image generator is set. |
| **Browser live view (since 0.07)** | Browser → **Live view** shows the isolated browser inside Arnold: links outlined in cyan, the element being used pulsing in amber with a label ("Clicking: …"). It opens by itself when a task starts. |
| **Chat button (0.91)** | On every page but Home. At rest 28 px of it show, inside the 32 px margin of a page, so it covers nothing; the pointer, Tab or its open chat bring it out whole. A page must keep `theme.PAGE` free at the right. |
| **Mini eye (since 0.07)** | The header mark and the floating chat bubble are the home eye in miniature, with its states and motion. |
| **Pictures (since 0.07)** | "show me a picture of…" (web search on) shows Wikimedia pictures with credits; "generate an image of…" runs the generator chosen in Settings → Visual answers (a stable-diffusion.cpp program and model). |
| **Logs** | The last tab of Arnold Updates since 0.118 (before, a page of its own): the application log, refreshing while visible. |
| **The rail (0.118)** | The small arrow at its foot hides the names under the icons and shows them again (`ui.rail_labels`). In a window lower than 748 px there is no room for names, and no arrow. |
| **Text colours (0.118)** | Pure white is for the name of a page (`theme.TITLE_INK`, `--title`) and nothing else. All other text is gray: `TEXT`, `TEXT_2`, `MUTED`, `FAINT`; the visual page has the same values in `board.css` and `core.js` (`tests/test_quiet_room.py` compares them). |
| **The open note on the map (0.118)** | Its dot is larger, with a white ring, a breathing one, four marks and its name on blue. Its links and its neighbours' names stay lit after the pointer has left. A click on the empty ground lets them go, the next brings them back. |
| **From a note to the talk (0.118)** | In Arnold's own notes the day behind a line is a link: it opens the memory, which shows the words it came from; "Open the chat" goes to that message. |
| **Polish** | Pill scrollbars at 50 % opacity, 100 % on hover/scroll, fading. The mouse wheel never changes a value in spin boxes, combo boxes or sliders (it scrolls the page). Checkboxes show a check mark. Minimum window 960 × 620. |
| **Settings → Voice & appearance** | Voice on/off, output and input, voice, speed, volume, recognition language, Start/Stop voice (install with `setup_runtimes.py --voice`), reduced motion, native title bar, "Reload tuning". |

On the Knowledge page: Ctrl+N new note · Ctrl+P search · Ctrl+G large map, Escape back · Ctrl+E edit/read · Ctrl+S save now · Ctrl+B/I bold, italic ·
Ctrl+K link · Ctrl+L task · Ctrl+F find · Ctrl+click follow a link.

Shortcuts: Ctrl+J chat · Ctrl+M hardware panel · Ctrl+T chain of thought · Ctrl+Space talk (start/stop listening) · Ctrl+. stop (reply and speech)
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

* **Inside the visual** (chart, diagram, globe, scene and simulation styles, colours, fonts, the
  cyan focus accent, the board layout and paging): Arnold's own page source in
  `src/arnold/visual/web/` (`board.css`, `core.js`, `r_chart.js`, `r_graph.js`, `r_geo.js`,
  `r_scene.js`, `r_sim.js`, `r_info.js`, and since 0.59 one file per newer kind). Edit there, then run
  `.venv\Scripts\python.exe -I scripts\build_visual_stage.py` (after `fetch_visual_libs.py` once)
  and check with `scripts\visual_smoke.py --shots <dir>`.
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
.venv\Scripts\python.exe -I scripts\visual_smoke.py --shots <dir>                  # every fixture, screenshots
.venv\Scripts\python.exe main.py --visual-demo globe                                # developer only: any fixture name
```

`ui_snapshots.py` uses a temporary data folder, loads no model and plays no sound. It writes the
reference states (including graph, line chart, bars and orbit drawn by the real page) and three
contact sheets rendered at exact timestamps (eye timeline, visual hand-off with a reversal, chat
opening). `--visual-demo` (and the older `--ui-demo`) shows a fixture from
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
