# Lessons log: mistakes and what worked

A running record so the same mistakes are not made twice. Newest first. Each entry: what happened,
why, and the rule that prevents it. Add to it at the end of every work session.

## 2026-12-17 (b): visual engine with a 27B model, 3D types, straight iris rays

### Mistakes (and the rule now)

| What went wrong | Why | Rule |
|---|---|---|
| With a reasoning model, charts "did not work at all" | The model thought until the token budget ran out: empty answers, truncated JSON | Reasoning models need a thinking allowance on top of the answer budget, and structured requests switch thinking off where the template allows it. Test with the reasoning model the user actually runs. |
| The answer said "the chart is up there" when nothing was drawn | The answer came first and the visual after (or never) | An explicit visual request is drawn first; the answer is told what is really on screen. Never let text describe a picture that does not exist yet. |
| The 27B ended a turn after 2000 tokens of thinking with no answer, and the user would have seen an empty reply | The retry for "thought but wrote nothing" assumed the only cause was the token limit | Handle the observed outcome (an empty answer after thinking), not one assumed cause of it. |
| "Seventy eight percent" was not a figure; "bar chat" was not a chart | Answers are written to be spoken; users type fast | Read numbers written as words and fix common typos before routing (analysis only, never the transcript). |
| "Draw a rainbow cube" became the plain shapes template | `instant()` took the first strong template even when a better type scored higher | A ready-made template wins only when it is the top-scoring type. |
| The copy check rejected a valid line chart | The "(pattern only)" title rule meant for 3D models applied to every example | A guard written for one type is scoped to that type and tested on the others. |
| Air composition, a GDP map without values, cats vs dogs and "how a neural network learns" went wrong with the 27B | Thresholds counted only bare numbers; a fallback ignored a better ranked type; a length gate punished a short witty answer; a noun ("network") named a visual type | Route by what is asked (a measure, a whole, options, a process verb), not by nouns that happen to name a type. Every new cue gets a negative test ("how do I learn Python?", "how can I sleep better?"). |
| "Relationship between two measures" → network; "main causes" → Pareto; "salary range" → nothing | Cue words were added for one meaning and never checked against the others | Dry-run the planner on a prompt list before spending model time on it; it found three more routing errors in seconds. |
| A model's base was drawn faint, a house was cut off, a label line ended on the roof | "Behind" was measured by distance from an elevated camera; the frame ignored the elevation; lines aimed at hidden centres | Decide visibility by what the camera sees (raycast), and fit 3D frames for the camera's real angle. |
| Network diagrams came out lopsided and tiny | A force layout started with every node at the same point | Prefer deterministic layouts (layers, loops, rings) over force layouts; the same graph must be drawn the same way. |
| Histogram bins drawn as thin, separate bars | A width cap shared with bar charts | Check each chart type's own anatomy (bins touch), not only that it renders. |
| "Python vs Java" ranked a scatter second after the "relationship → scatter" fix | "vs" was already a correlation word, so the new rule fired on every comparison | Run a self-review of each routing change against the neighbouring cases and add those as assertions (they failed before the fix). |
| A map of four countries' GDP showed the whole world in blue-to-orange | The zoom was only for maps without values; the value scale was multi-hue | One magnitude, one hue (the shared ramp), and the same framing rule for every map. |
| "Distribution of adult heights" ranked a donut; "how are ages distributed" became a flowchart | One word, two meanings ("distribution" of a measure vs of a whole; "ages" noun vs verb), and a verb list extended without negative cases | When a cue word has two meanings, decide by what follows it (a measure noun, "by party"), and add the other meaning as a negative test in the same change. |
| The 27B chose a Sankey for US energy and nothing was drawn | The composer kept its own copy of "is there anything to measure?", so the measured-flow fix reached the ranking but not the final check | One rule, one definition: later stages read the same `Signals` instead of re-deriving them. When a rule changes, grep for every place that decides the same thing. |
| A web search test failed once in the full suite and passed alone | It changed the fake model's reply after seeing the search, while the follow-up request was already on its way | Give a fake server every reply of a turn up front (`script`); never change shared test state while a worker thread may read it. |
| Screenshots of a board came out blank or half-sized | Chromium pauses animation frames while the window is covered; the shot was taken before the panels had settled | Before blaming the code, re-shoot with a longer wait or after a warm-up render; the app itself was fine. |

### What worked (keep doing it)

* **Real-model batches with the user's model**: 24 varied prompts, one JSON line each (plan, requests,
  timing, spec). The log showed exactly where each failure started (a dropped panel, a skipped decision).
* **Render the model's real output, then look at it**: every spec of the batch was screenshotted with
  WebGL. Validation passed for all of them; the screenshots found the layout bugs.
* **Failing test first** for each routing fix, using the model's own question and answer as fixtures.
* **Typed 3D data only**: molecules, models and surfaces are data checked in Python (valences, VSEPR,
  safe expressions, bounded sizes); no model-written code runs anywhere.
* **Red check for page fixes**: the map and scatter tests were run against a temporary copy of the old
  JavaScript (stage rebuilt) and failed there, then passed on the fix.

### Open items carried forward

* Edges of a network can still pass under an unrelated node in dense graphs.
* A model part shared by several meshes with the same label is anchored on its first mesh only.
* Figures the model supplies from general knowledge are labelled "approximate, not verified"; they are
  not checked against a source.

## 2026-12-17 (0.01 pre-alpha → UI polish, notifications, projects, vault, recommendations, web search)

### Mistakes (and the rule now)

| What went wrong | Why | Rule |
|---|---|---|
| The Models page crashed when a repository's file list was shown (`QSizePolicy` not imported), and it was already in a local commit | The new `cell_button` helper was only exercised by code no test reached; offscreen screenshots of other pages passed | Every new widget helper needs one test that renders it with realistic data. Take offscreen screenshots of **each page you touched**, not just the main states. |
| The chat composer's placeholder was clipped (text pushed below the box) | Raising the global input padding (7 px) in the style pass also hit the composer, whose height is computed without padding | A global stylesheet change is a change to every widget of that class: grep for widgets that size themselves (`setFixedHeight`, custom `_fit`) and re-check them. |
| The full test suite went from 5.5 to 17 minutes | (1) The living eye never stops, and a hidden stage kept ticking at display rate (in the app too, on other pages); (2) `theme.apply` re-polished every leaked widget on each call | Anything that animates "forever" must stop when not visible (hidden, minimized, closed). Re-applying an identical theme must be a no-op. Watch the suite's duration: a jump is a bug report. |
| A Windows `ConnectionAbortedError` failed one decision-server test under load | The server answered 401/404/413 without reading the request body; closing a socket with unread bytes makes Windows reset the connection | HTTP handlers drain (bounded) or close explicitly when refusing a request with a body. |
| The first web-search provider (DuckDuckGo HTML) answered every automated query with a bot challenge (HTTP 202) | That endpoint is not meant for programs | Use only official, documented APIs (Wikipedia/MediaWiki, a SearXNG instance the user chooses). Never try to get past a bot check. |
| The new Hub `recommend` command produced results the client ignored | `_Request._on_event` only accepted the event names that existed before | A new helper command needs a client test through the real JSON-lines path (a fake helper script), not only a unit test of the ranking. |
| Edit scripts turned LF files into CRLF (diffs of 1000+ lines for 10-line changes), and stripping CRs from the built page afterwards broke its manifest/CSP digests | Python's text mode writes `\r\n` on Windows; the built page hashes its exact bytes | Patch files with `open(..., newline="")` (keep the file's own line endings); check `git diff --stat` against `--ignore-cr-at-eol` before committing; rebuild the visual page after touching any web source, never edit its output. |
| Organic eye motion broke 9 scripted choreography tests | The new layer changed timing that older tests relied on | Make new behaviour switchable (`T.glance.organic`) and mark the tests that want it; never weaken the old assertions. |
| A narrowing-chat test passed trivially at first | The chat pane was closed, so nothing could clip | A test must first assert that the thing it checks is actually on screen. |

### What worked (keep doing it)

* **Revert-and-rerun**: for each fix, temporarily undo it and confirm the new test fails
  (stall test, chat clipping, Models crash, hidden-stage frames). A test that cannot fail proves nothing.
* **Real but harmless end-to-end checks** when a feature talks to the outside: the Hub recommender
  (metadata only, 169 candidates, 1.8 s) and Wikipedia search ran for real once; everything else
  is tested offline with fakes.
* **Security by construction** for new features: the vault uses AES-256-GCM with scrypt and an
  authenticated header, wrong passwords are throttled, and its contents never go to API models.
  Search results are passed as untrusted data, with sources and a private-address guard.
* **Measure layout instead of eyeballing it**: a scratch harness drew 474 charts at three sizes and
  read every label's box from the live page (clipped, overlapping, truncated). It found what the
  screenshots missed (radar names cut at the panel edge, funnel labels outside the plot) and showed
  the fixes worked (353 → 410 clean, the rest intended truncation).
* **Small checkpoint commits** on a branch (`ui-polish`), with a push only after approval.

### Open items carried forward

* Browser tasks do not fill forms from the vault yet: that needs per-field approval in the
  browser worker and a typed "fill from vault" tool. Values are copied by hand for now.
* Auto web search decides with a keyword heuristic, plus one `[search: …]` request the model may
  make. Small models may over- or under-use it; this has not been measured with real models.
* Qt stylesheets cannot draw true squircles (continuous-curvature corners); radii were raised
  instead. A custom-painted frame would be needed for real squircles.
