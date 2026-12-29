# Lessons log: mistakes and what worked

A running record so the same mistakes are not made twice. Newest first. Each entry: what happened,
why, and the rule that prevents it. Add to it at the end of every work session.

## 2026-12-28: 0.74, eighty charts

| What went wrong | Why | Rule |
|---|---|---|
| "As a waffle chart" over a donut did nothing | the name of the new type counted as a subject of its own ("waffle" is not on screen) | A list of names used in one place is used in several: take named types out of the text before looking for its subject |
| "Make it orange" turned a donut into a dumbbell | close spelling: "orange" is near "dot range", an old alias | A slip of the finger keeps the first letter; try ordinary words against every new list of names |
| "Show a population pyramid of Japan" was not a request to draw | the rule for requests knows "chart", "graph", "diagram", and this name holds none of them | Try each new name as people say it, through the planner, not only through the lookup |
| A set of 80 with 22 shared showed "80" in the part outside the overlap | the total was written where only the rest lies | Look at each picture and ask what a stranger would read from it |

## 2026-12-28: 0.68, the real window

| What went wrong | Why | Rule |
|---|---|---|
| The Overview with its panel open was "smooth" in every measurement and ran at 50 pictures a second for the owner | all measurements were offscreen at 100 %: no upload to the graphics card, no scaling at 150 % | Measure the whole window on the graphics card at the owner's scale before calling something smooth |
| A cache for the panel's rows (`QGraphicsEffect`) brought nothing | Qt keeps an effect's picture only for scene items, not for widgets | Try an idea in a scratch script and measure it before it goes into the source |
| Long single frames of 200 to 340 ms in the first run | they came from the script's own `grab()` just before | Look at what the measuring does itself; wait a moment after each picture |
| The hardware panel said Arnold's window holds 7.7 GB of graphics memory; the whole card held 1.9 | Windows' counter "Dedicated Usage" of a program that keeps uploading pictures only climbs (11.7 GB after 40 s); "Local Usage" stays true and is exact for CUDA too (5,824 MB against 5,828 from the driver) | Compare a number with a second source before showing it; a part can never hold more than the whole |
| The first fix for a link behind a part changed the order of the parts, its test passed, and the link still ran behind a part | the test checked the order, not the picture; the curve below did not fit and the one above was taken | Look at the picture after the test passes. Then count over everything there is: it was 1,145 links in 173 diagrams at four sizes, not one |
| The new ways round ran straight through the parts at first | a corner stands twice in the found way, and removing points on a straight line removed both | Remove doubles first, then points on a line |
| The suite aborted again, once in many runs, in the test after a model search | the double delete of 0.60 had been fixed for chat requests only; a model search, a download, a model server and a plain web request had the same shape, and a comment in `tests/test_downloads_runtime.py` even described how to dodge it | When a cause is a shape and not a place, search for the shape everywhere (`core/qtlife.py`, `tests/test_qtlife.py`). A test that has to step around a crash has found a bug |
| 16 "parallel" runs that seemed to hang | `a; b &` puts only `b` in the background | Braces round what belongs together; look at the start times before drawing a conclusion |
| "30 pictures a second" were 24 on a 120 Hz screen | 4 x 1/120 is a hair less than 1/30 | A frame limit gets a tolerance of a few milliseconds |

## 2026-12-28: 0.67, pictures that keep pace

| What went wrong | Why | Rule |
|---|---|---|
| A search over running sums gave no result at all in dark places | a difference of large sums was a tiny negative number by rounding, and its square root is not a number | Clamp what cannot be negative before taking a root, and test the darkest and emptiest input |
| Names lit up only when they stood in the first words of a reply | the list of names was made once, when the voice started, from a text that was still being written | A list made from a growing text remembers how long the text was, and is made again when that changed |
| The vector field ran at 19 frames a second and no test noticed | thousands of long strokes on a 2D canvas; offscreen tests do not measure the graphics card | Measure every lab in a real window at full size, not only the newest ones |
| A lab's text praised a method its code did not use | the text was written from memory | Read the engine next to its text; a test can compare what a preset does with what its tour says |
| The Overview's inspector was built anew by a dozen signals: a switch lost its slide, an open list closed, the reader was back at the top | "refresh" meant "build again" | Compare what a panel would say with what it says; build only when that differs, never under an open list, and keep the reader's place |
| A CRLF file showed 600 changed lines | `sed -i` in Git Bash writes LF | Edit with a tool that keeps the bytes, and look at `git diff --stat` before every commit |

## 2026-12-28: 0.66, formulas in the chat

| What went wrong | Why | Rule |
|---|---|---|
| Writing a long reply still cost more with every line, although only its last block changed | the page asked every block for its height at three widths, and each question laid the text out twice | Measure with a long text and profile before believing a design; answers to "how tall at this width?" are kept |
| "$name is a variable in PHP" would have become a formula | a dollar sign without a partner was taken for the beginning of one, also when nothing more would come | Ask whether the text is finished: only while it is written may an open mark mean something |
| 9.81 had a gap after its point, and 12,500 after its comma | TeX's rules for punctuation, applied to numbers | Look at real sentences, not only at famous equations |
| A listing in the floating chat had a white scroll bar | `background: transparent` without a selector reaches every child, also scroll bars, and turns the style off for them | A style sheet on a container names what it is for |
| A test compared the brightness of letters and always saw 243 | `grab()` paints the window's own ground first | Render a widget without its background when only its letters matter |

## 2026-12-28: 0.65, one look

| What went wrong | Why | Rule |
|---|---|---|
| Settings ran past the edge of the smallest window, though every page had been looked at | the pictures were taken at 1600 × 900 | Look at every page at the smallest size the window allows, and let a test compare what each row needs with what there is |
| The same test failed only when the whole suite ran | a long temporary path in one label widened the page: a word without spaces cannot wrap | A label never sets the width of a page; paths and checksums go on one line that gives way in the middle |
| A note's last line was cut off | the height was computed for the full width, then a maximum width made the text wrap once more | Give text a margin, not a maximum width, when its height depends on its width |
| Nothing was on screen for the first two seconds | the window was shown when it was finished | Show the outline first and build behind it; move its line only for work that is done |
| Placeholders vanished in the middle of a search | another event drew the (empty) results again | "Waiting" is a state of its own, not an empty list |

## 2026-12-28: 0.64, the chain of thought

| What went wrong | Why | Rule |
|---|---|---|
| Bubbles were born thousands of pixels away and the camera chased them | a place was used where a direction was meant | Look at the first seconds of an animation, not only at how it ends |
| One idea swallowed all the others of a long thought | the words of everything merged into it were compared with the next idea | Compare with what a thing was at the start, not with what it has collected |
| A finished map never stood still | springs against firm contacts end in a tremble that never dies | Let a simulation stiffen when its work is done, and test that its clock stops |
| Bubbles covered each other in 2D | the forces still kept them apart in depth, which 2D does not show | Two views of one simulation need the distances of the view |
| A thought was cut in two whenever the voice began to speak | the panel made a passage per event | What belongs together is decided by its meaning, not by the order of signals |

## 2026-12-28: 0.63, a record of itself

| What went wrong | Why | Rule |
|---|---|---|
| Every diagram was correct, and one in ten was hard to read: covered titles, tiny text, half-empty tables | each kind had been looked at with a few small examples | Look at a whole collection at once, as a contact sheet; 219 real diagrams showed five faults that the fixtures never did |
| Five events of a timeline lay on top of each other | the search for free room gave up after a fixed width and kept what it had so far | A layout that can fail needs a last resort that always works, and a test with the worst case (all on one day) |
| "What is your opinion on climate change?" was answered with Arnold's design | "your opinion" counted as a question about Arnold | Test a detector with what it must leave alone, as many cases as it must catch |
| Facts in the first draft of the record were wrong in detail | they came from memory of the code | Check every number against STATUS, and let a test check files, links and diagrams |

## 2026-12-28: 0.62, the panels and the background studio

| What went wrong | Why | Rule |
|---|---|---|
| A live panel cost most of a processor core over pages that were at rest | every small repaint of a widget above repaints the page below, its blur and the panel | A translucent panel at rest is opaque and paints a finished plate; it looks through again on a slow beat, and at once when something is touched |
| Dashed lines jumped when only a part of the map was repainted | Qt restarts the dash pattern at the edge of the clip | Draw dashes as shapes of their own |
| A lesson prepared for a "how does it work" question came out as a second flowchart | the check that protects against a model's wrong choice also judged choices made for the subject | A check needs to know who made the choice (`Job.settled`) |
| A phone number from the vault was not recognised without its country code | the comparison asked for all digits | Test privacy filters with the forms people really type |
| A test run crashed when a window closed | a completer's popup is a window of its own that two owners delete | Prefer a list inside the page to a floating popup |

## 2026-12-27: 0.59 and 0.60, the visual engine and the computer's performance

| What went wrong | Why | Rule |
|---|---|---|
| A model wrote nothing for eight minutes and the whole screen crawled | llama.cpp counts 90 % of the card as free whatever other programs hold; Windows then swaps graphics memory all the time | Set the margin from the driver's own count of free memory, and watch the shared memory of the process |
| The eye looked idle while the big model thought | Speech was one long state from the first word to the last; the silence in between still counted as speaking | Give every state that can fall silent a pause of its own, and show work as movement, not as a colour that settles |
| Two constants in a long module were defined a second time under the same name, and an unrelated function broke | New code was added at the end of a 1,200-line file without looking for the names | Search the module for each new top-level name before adding it; run the module's whole test file |
| A small white window flashed at every model load | `setVisible(True)` on a widget that had no window yet makes it a window of its own | Put a widget in its layout first; a test fixture now catches any stray window |
| "Cool, another one" drew nothing and the model described a simulation that was not there | Praise and requests were read as one sentence with a subject | Cut a message into clauses, drop the comments, then look for the request; use the owner's own messages as the test cases |
| The stage showed another view than the one asked for | `scrollIntoView` scrolls every box around the element, `overflow: hidden` ones too | Scroll the one container that should move, and use `overflow: clip` |
| A view of a set could not be selected | Views are drawn when first turned to, and this one had not been | Draw a lazy view before asking it for anything |
| Parts without a group landed in a group that did not exist | An empty name was looked up in a table that had an empty key | An empty key finds nothing: return early |
| Edges glowed as white blocks | premultiplied colour larger than its alpha, and additive joints that overlap | Clamp colour to alpha, and draw joints with the maximum, not the sum |
| The suite aborted once in a while, always somewhere else | A slot connected to a chat request held the last reference to its owner: the owner died inside the request's destructor and deleted it again | A finished request leaves its owner before it is deleted (`ChatRequest.release`); a C handler on SIGABRT that prints the native stack finds such a thing in minutes |
| Two scripts hung the shell | two heredocs in one command | Write a script to a file, then run it |
| A whole file changed its line endings | `sed -i` in Git Bash writes LF | Edit CRLF files with the byte-level helper; look at `git diff --stat` |

### What worked (keep doing it)

* A load tester of random weights with the size of the real model showed the cause without running one (0.60).
* Printing generated texts and pictures (tours, companions, miniatures) and reading them all found what no assertion did.

## 2026-12-24 to 27: 0.28 to 0.58, the bug hunt and the bicameral mind's stages 1 and 2

| What went wrong | Why | Rule |
|---|---|---|
| A check that a word stays out of the prompt failed because of the version's own changelog line ("Portuguese" in 0.49, "Web search" in 0.57) | Since 0.41 every prompt quotes the newest changelog notes | Check `helpers.instructions(system)`, never the whole prompt; write changelog notes knowing every prompt quotes them |
| A test found "Conversational Cortex" in the summary only because one changelog line held those words (0.57) | The summary quotes the newest notes, which change every version | Test the record's structure (the newest milestone, `about_me`, `details`), not words a note happens to contain |
| "Show me your milestones" broke when stage 2 became the 17th milestone (0.52) | A timeline holds at most 16 events | A visual built from a growing list says what it leaves out; test it with one item past the limit |
| The live route said "Now:" after a turn that needed no model (0.57); the greeting joined the last turn (0.56); the turn's learning was wiped (0.53) | The route is built from the chat's signals, and some turns never emit them, or emit them in another order | Before building on a producer's signals, list every path through it, early returns included, and test each |
| A native crash dump was lost (0.54) | The suite's output went through `tail` | Keep the whole log in a file and grep it for `Fatal Python error` and `Windows fatal exception` |
| The Cortex beside the 27B took 2.3 s for a prompt it does alone in 0.1 s (0.34) | `--n-gpu-layers 0` still sends prompt batches to the GPU (op offload), where they wait behind the 27B | `--device none` means CPU only; measure two servers side by side before blaming threads |
| Beside a thinking model, every turn counted as slow and no small talk reached the Cortex (0.34) | Fixture models never think, so the path was never run before the real window | A path gated on a real model's behaviour (thinking, timing) needs one real-window run |
| The 1.5B Cortex, told to react to the question, answered it, often wrongly (0.35) | A small model asked about the subject states facts | Ground a small model's lines in what the big model is doing (its thinking, the search results, the drawn visual) |
| The globe-label test failed only in full runs (0.37, 0.39) | Under load frames come late, and a race between labels shows | Reproduce a load-only flake by adding a 15-25 ms busy loop to each frame |
| Tracebacks showed `???` and the old machine's paths (0.50) | `__pycache__` copied from the old machine kept its timestamps | Delete stale caches after moving a checkout |
| An edit script stopped half-way on `tests/test_visual_chat.py` (0.57) | The file has mixed line endings in the index | Check `git ls-files --eol` before scripting an edit; on a mixed file, edit only the line itself |

### What worked (keep doing it)

* Re-reading the newest versions for their exit paths found three bugs no run showed (0.56, 0.57).
* Prompt variants scored on the real small model (30 replies per variant in 0.34; 18-24 lines in 0.35) decided the Cortex's prompts.
* Contact sheets of every page (0.38) and every visual fixture (0.36), read one by one, found the layout defects.
* Two raw model servers side by side isolated the Cortex's slowdown in one experiment (0.34).

## 2026-12-23 (g): 0.10, data files and follow-up searches

| What went wrong | Why | Rule |
|---|---|---|
| The owner's Arnold could not search the web for an hour | About 40 test searches in a short time from this PC made DuckDuckGo show a human check to the whole address | Probe search engines sparingly (a handful of queries, minutes apart); never in loops; Arnold itself backs off after a refusal. |
| "try again" was searched as is and found songs | The search query was the message's words; the model's `[search: …]` too | A follow-up continues the conversation's last search; each reply records the query it searched. |
| A table "matched" a question about wages by `bls_prod_wage_nominal` alone | Word coverage counted "prod" and "wage" in one name; "wages" never matched "comp" | Give the model a shortlist per part of the question (with synonyms); let it pick, rather than picking by words. |
| `Path.write_text` turned an LF file into CRLF (whole-file diff) | Windows newline translation | Write source files as bytes; check `git ls-files --eol` after editing. |

## 2026-12-23 (f): 0.09, image generation run for real

| What went wrong | Why | Rule |
|---|---|---|
| The model file's checksum "did not match" | The Hub tree JSON lists `oid` before `path`; a grep from the file name onward read the next file's checksum | Parse the tree JSON (`lfs.oid` of the entry whose `path` matches); never grep JSON across entries. |
| The generator ran every model with 20 steps and the program's default guidance | Written for full Stable Diffusion models; distilled few-step models were not considered | Read the model card's sampling settings before wiring a model family; pick them per model, with a test. |
| A grab of the visual host offscreen came back blank although the stage said "rendered" | Offscreen grabs of a GPU-composited web view are empty | Check stage pixels with the GPU-off render script (`setImages` + `present`), or in the real window. |

## 2026-12-23 (e): 0.08, the 0.07 goal checked with real models

| What went wrong | Why | Rule |
|---|---|---|
| 0.07 was committed as done with every new path tested only against fakes; the real runs found six bugs | Fakes model what we expect, not Windows code pages, a 4K screen, a site's bot wall or a model's arithmetic | Before calling a feature done, run it once for real wherever it can run on this PC, and report what could not run. |
| The voice engine found no models | `python -I` children read stdin as cp1252; the parent wrote UTF-8; the path has "Á" | Anything written to a child process is ASCII-escaped JSON (`childproc`), like what children write back. |
| "System 1 on the CPU fixes the slowdown" was written from web sources and one run | One A/B run with a contaminated third leg (the 27B partly paged out after the GPU leg) | Measure each configuration in a fresh process; read the step log before explaining a number. |
| "~0.75 s a decision on the CPU" in a docstring | Never measured on this PC (it is ~5 s) | Numbers in comments carry where and when they were measured, or are left out. |
| The stutter fix changed hover picking and pixel ratio; the stutter was elsewhere | Optimised without profiling | Profile first (frame times per phase, then time each step of the slow draw). |

## 2026-12-23 (d): memories, voice and System 1 models, live browser, pictures

| What went wrong | Why | Rule |
|---|---|---|
| Recommended for this PC never filled | The client's event filter did not list the new `showcase` event, so the result was dropped; the tests drove the page directly | Test a new worker event through `HubClient` end to end, with the fake helper emitting it. |
| System 1 made browser tasks slower, not faster | Loaded on the GPU beside the chat model, it pushed VRAM past the limit; on Windows the driver then spills into shared system memory (WDDM sysmem fallback) instead of failing | Place a second model on the CPU unless clear headroom stays free (`decision.runtime.pick_device`, 3 GB). |
| "gather information from the web to improve the visual" gave an essay on web scraping | The planner read "web" and "information" as the subject | A request to improve the current visual searches for the visual's own subject (`planner.web_improve`). |
| Editing files rewrote whole files in the diff | `Path.write_text` writes CRLF on Windows; Git Bash `sed -i` writes LF | Edit through bytes and keep each file's own ending (`git ls-files --eol`). |
| Web pictures came back empty in a real request, though the tests passed | Wikipedia now serves thumbnails from `thumb.wikimedia.org`; the fakes used the old host | After a network feature, make one real request with a harmless query before calling it done. |
| DuckDuckGo's HTML endpoint answered 202 to every script request | It is a bot check; the Lite endpoint works | Use Lite with a POST and fall back to Wikipedia. The 0.06 rule "only official APIs" was changed because the user authorised whole-web search in 0.07; the private-address guard and injection defences stay. |

## 2026-12-23 (c): Models redesign, web search switch, zoomable Overview

| What went wrong | Why | Rule |
|---|---|---|
| The 0.05 changelog and STATUS said replies had Regenerate and Copy full conversation (debug), but the buttons were never in `ui/chat_page.py` | The session methods and tests existed (`prepare_regenerate`, `conversation_debug`), so the feature looked done; no test clicked a button in the real bubble | A UI feature is done when a test reaches it through the widget the user clicks; read `git show --stat` against the changelog before committing. |
| "show me some more about those latest updates" answered "No visual could be drawn for this request." | The draw-first visual pass got only the question; the subject was the previous answer, so the model drew nothing and the answer was told to apologise | A follow-up that names no subject takes the previous answer as its material; a skipped draw-first retries after the answer, silently. |
| The new More info page showed an old speed after a quick check | It skipped `refresh()` while hidden, the same mistake as the 0.05 drawer | A hidden page marks itself stale and rebuilds in `showEvent`. |
| `models_page.py` lost an import in the rewrite (`format_params`); only one test reached that branch | Large rewrites by hand, no linter in `.venv` | After a rewrite run a `symtable` check for undefined globals (no linter is installed) and the whole suite. |
| Multimodal picks came back empty; agentic picked a 0.3 GB "toolkit" repo | Vision repos are compat WARN (text only), not OK; a broad "tool" search matched non-models | Rank multimodal with OK+WARN; reject files smaller than 20 % of the parameter count in bytes; pair abliterated twins only within the same category. |
| News providers: GDELT answered HTTP 429 to every request, Wikinews is stale (2024) | Free news APIs are rate-limited or abandoned; DuckDuckGo has no official API | Keep Wikipedia (default) and SearXNG (the user's own instance); do not scrape search pages (AGENTS.md: only official APIs). |
| Animation tests read the view after a fixed sleep and saw it mid-flight | The canvas eases toward its target; a busy machine ticks slower | Wait for the state (`wait_until(zoom == target)`), never a fixed sleep. |

## 2026-12-23 (b): Overview, model fit, deep links, floating chat

| What went wrong | Why | Rule |
|---|---|---|
| `sed -i` in Git Bash turned a CRLF file (`chat.py`) into LF: the diff showed every line changed | Git Bash's sed rewrites the file with LF line endings | Never use `sed -i` on a CRLF file here; edit with a Python script that keeps the endings, then check `git diff --stat`. |
| New config dictionaries keyed by model (`{"key": {...}}`) would have vanished on the next start | `ConfigStore` keeps only keys known in `DEFAULTS`; an empty dict default keeps nothing | Store per-model records as lists of `{"key": ...}` (lists are kept verbatim) and test a reload. |
| A drawer did not refresh when its page was not the current page | It checked `isVisible()`, which is false under a hidden parent | Track a panel's own open state; do not use visibility as the model of "open". |
| The abilities table broke after adding one ability | The compare visual takes at most 12 rows | Keep `CAN_SHORT + CANNOT_SHORT <= 12`; the long lists carry the detail. |

## 2026-12-23: self-knowledge, version, eye colour

| What went wrong | Why | Rule |
|---|---|---|
| An edit script replaced an empty string and blew a new file up to 20 MB | `s[a:b]` with `b < a` (the end marker was found before the start) is `""`, and `str.replace("", x)` inserts `x` everywhere | Assert that every slice used as a replacement target is non-empty, and check the file size after scripted edits. |
| A local variable named like a new module import (`about`) made the prompt builder fail | Python treats a name assigned anywhere in a function as local for the whole function | Grep a function for the name before importing a module under it. |

## 2026-12-18 (b): follow-ups, globe speed, several visuals, promises, code (cloud session, no model)

### Mistakes (and the rule now)

| What went wrong | Why | Rule |
|---|---|---|
| "Now a tetrahedron" after a cube drew nothing | Follow-up context reached the planner only when the window judged the message to be *about* the visual on screen; a bare new subject is not | Give the planner the conversation's last visual for every message, and let the planner decide what a short follow-up continues. Test follow-ups as pairs of turns, not single prompts. |
| The globe fell to a few frames a second while dragging | "Moving" meant only auto-rotation and fly-to; a drag counted as still, so every drag frame drew the detailed outlines with a canvas glow, and a pulsing marker redrew everything | Measure interaction (frames during a drag, after it, during a resize) in the built page before and after; draw light while the user moves the view, cache what does not change between frames, and let resizes only mark the view dirty. |
| "A bar chart and a map" got one visual; "heat map" counted as "map" | The type lookup returned the first match in table order and the fit check knew only that one | Look up every type named, by position, with longer names winning over names inside them. |
| Blank space below the last message | A scroll area's body keeps its children's minimum size hints, and word-wrapped text reports its minimum at a narrower width | Size a scrolled column from `heightForWidth` at its current width; test by widening after narrowing, with the real message widgets (a plain QLabel did not reproduce it). |
| A reply said "let me draw…" and nothing came | The decision to draw was taken from the question alone, before the reply existed | What the reply says it does is checked after it: a stated drawing is kept or explained. |

### What worked (keep doing it)

* **Probe before fixing**: a 30-line offscreen script printed the body height, the last bubble's bottom and the
  size hints, and showed the 380 px gap and where it came from before any change.
* **A schema exception kept narrow**: code needs indentation, `<` and URLs, which every other text field
  refuses. Only the code panel's lines are verbatim, both validators check them, and a real-page test shows
  markup in them stays text.

### Open items carried forward

* No real-model run again: batch 5 of `scripts/visual_prompts.txt`, on the Windows computer.
* The promise detector is a word pattern tuned on sentences written here; check it against the model's replies.

## 2026-12-18: visual engine routing (cloud session, no model)

### Mistakes (and the rule now)

| What went wrong | Why | Rule |
|---|---|---|
| "Add a bar chart of ...", "split this into a timeline" over a flowchart redrew the same flowchart | "add", "split", "break down" were read as edits of the diagram on screen before anything else; a type the user named was never checked | An edit must be an edit of *this* visual: a different type named, a form asked for ("a graph of"), "a/another chart" or a subject the visual does not show is a new visual. Test every edit word with and without a new type. |
| "Population of Brazil as a line chart" turned the sales chart on screen into a line | Local conversions looked only at the chart word, not at the subject | A conversion keeps the subject: words the visual does not show mean a new visual. |
| "A graph of inflation", "3D visualization of X", "chart of the planets", "simulation of gravity" got globes, cycles, a 3D solar system, a network | Only exact type names were honoured; a form without a type ("graph", "3D", "simulation") was ignored, and the subject's nouns decided | Read the form first (`fit.requested_family`): it restricts the types; the subject only chooses within it. |
| Many explicit requests ended as mind maps (which look like flowcharts) | `fits(mind_map)` let any explicit request through when nothing else fitted, and quantitative words (inflation, economy) were missing, so charts were vetoed | A fallback type must not be universal; when a family is asked for, the fallback is inside it (a 3D model, a chart). Grow the measure vocabulary with every miss. |
| The previous visual stayed on screen while a new one was drawn, and when it failed | The stage keeps its view on failure (right for re-opening an old one), and nothing closed it for a new request; the only sign was a header line | A new explicit request closes the old visual at once; a failed render of the newest reply closes it too and says why in the transcript. |
| "Drawing a visual..." appeared and then nothing | The busy signal fired before the model had even decided whether to draw | Show "drawing" only once something is being drawn. |
| A chart type the user named was changed afterwards (line → bar, pie → donut) | `refine_plot` improved every chart by the data alone | What the user named is kept; the data may only fix what cannot be drawn (negative parts of a pie). |
| "Draw an airplane" was a molecule; "agora faça um gráfico disso" was refused as live data | "-ane" matched any word; "agora" ("now") was read as "right now" | A pattern for a technical term needs its real stems; a time word is live only where it qualifies a value. Found by a held-out prompt set, not by the tests written for the bugs. |
| My own first version broke "remove the last bar", "add markers" and turned "a chart of the steps to bake bread" into a bar chart | A guard for one case ("a subject of its own") and a strong rule ("chart" = data chart) were written for the complaints and not run against ordinary edits and loose wording | After a routing change, diff the old and new plans for every prompt on file and for a list of plain edits; read each difference. It found five regressions the new tests did not. |
| The whole suite was killed (exit 137) or crashed in a cloud container | Many Qt windows in one process; the real WebEngine after fake-host windows; root user without `--no-sandbox` | In a Linux container: install the Qt system libraries, set `QTWEBENGINE_DISABLE_SANDBOX=1`, run test files one per process. |

### What worked (keep doing it)

* **A labelled routing set scored before and after**: the prompts the user complained about, plus a set
  written before looking at results and a third set scored once and not tuned on. The fresh set (27 → 29
  of 30) is the honest number; the tuned set (25 → 38 of 38) only shows the bugs are gone.
* **Diffing plans, old code against new**, for 132 earlier prompts and 33 plain edits: the cheapest way to
  see what a routing change does to everything it was not aimed at.
* **Tracing the plan offline** (planner, fit, composer decide offer) explained every symptom the user
  reported without a model; each fix started from a failing test.

### Open items carried forward

* No real-model run in this step (no GPU, the model and the user's computer were not reachable from the
  cloud session): batch 4 of `scripts/visual_prompts.txt` is the check to run on the Windows computer.
* The answer may still say a visual is on screen when its render fails afterwards; a notice now follows,
  but the right fix is to wait for the page's `rendered` before the answer is told.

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

### A command that eats questions (0.73)

Orders recognised without a model must begin with words nobody uses otherwise. "Note that ..." and "escreva: ..." opened ordinary
requests and would have been filed as notes instead of answered. Every such pattern now has tests with sentences that are *not* orders.
In the same way, a short message was at first joined with the one before it by length alone, and a question about rainbows
received notes about lighting; now it must say that it goes on ("and", "why", "that").

### Parentless popups and QCompleter (0.72)

A `QCompleter`'s popup without a parent was deleted twice and aborted the test process. The editor's list of link names is a child widget.

### Speed was decided at one moment and never looked at again (0.78)

Slow replies looked like a slow model. The logs said otherwise: the same file wrote 42 tokens a second with all 65 layers on the graphics
card and under 3 with 13, and which of the two it was depended on what other programs held in the second it was loaded. A setting chosen
from the state of the computer needs somebody who compares it with the state later. Rule: record the conditions beside every measurement.

### `sed -i` in Git Bash turns CRLF files into LF (0.76)

The whole file then stands in the diff. Edit such files by bytes and look at `git diff --stat` before a commit.

### A missing import lived for eighteen versions (0.83)

One hover on one banner used a name the file never imported. Python says so only when the line runs, and no test moved the pointer there; the suite met it
by chance, when a window happened to open under the pointer. `tests/test_names.py` reads every source and lists names that nobody makes. An
odd failure in a file one did not touch is worth reading to the end.

### The second measurement overturned the first plan (0.79)

The plan was to put the model back on the graphics card. The first real log said that it sat well enough and that the wait was the
thinking: an order to stop that the server confirmed and the model ignored. Measure in real use between two steps, even when the next step looks certain.
A figure that starts from zero after a retry hides exactly the slowest cases.
