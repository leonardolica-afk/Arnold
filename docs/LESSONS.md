# Lessons log: mistakes and what worked

A running record so the same mistakes are not made twice. Newest first. Each entry: what happened,
why, and the rule that prevents it. Add to it at the end of every work session.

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
