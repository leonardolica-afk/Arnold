# The browser beside the chat: plan (2027-01-01)

Status: **plan, waiting for the owner.** Nothing of it is built. The open decisions are at the end.

## What is wanted

The owner asked for browser automation that feels like Comet Browser: pleasant to look at, in Arnold's own style, and working. Comet is a
browser with an assistant beside the page. You see the page while the assistant acts on it, each step is listed, you can stop it or
take over, and it asks before it signs in or buys. ([AI Agent Index](https://aiagentindex.mit.edu/2025/comet),
[Comet Assistant](https://hub-prod.perplexity.ai/hub/blog/comet-assistant-puts-you-in-control))

## What is wrong today

The engine starts, opens pages and finishes simple tasks. 72 of 72 unit tests pass, and one of the two newest real tasks succeeded (5 steps, 45 s).
It still feels broken, for these reasons:

| what one sees | why | where |
|---|---|---|
| A search finds results and none of them can be opened | Only a short list of sites is allowed, and every other link is refused. After three refusals the task ends | `policy.validate_navigation_target`, `MAX_CONSECUTIVE_FAILURES` |
| "Failed", when one detail was missing | The model has only `done` and `fail`. It cannot ask a question and go on | `worker/agent.py`, `_loop` |
| A closed task cannot be helped on | Each task starts from nothing; "please guide me" is an ending, not a question | `TaskRunner.run` |
| The answer is a text without links | The result has `answer` only, no sources | `TaskRunner.result` |
| The page shows forms, a table and a log | The live picture hides behind a button, about one frame a second, and cannot be clicked | `ui/browser_page.py`, `ui/browser_live.py` |
| Laya does nothing | The router is set to "reasoning" in the owner's settings | `browser.router` |

### Laya

Laya picks the next click among the links of a page. It pays off only when it is much faster than the big model. On this computer the 12 GB
model leaves about 1.4 GB of graphics memory and Laya needs 3, so it would run on the processor: about 5 s for a decision. A step of the
big model has a median of 4.7 s. Together that is slower than the big model alone. Measured earlier beside a 4B model, with Laya on the
card, a decision took 1.3 s, and there it does help.

Recommendation: Arnold decides this by itself, from the free graphics memory and the two measured times, and the page says so in one line:
"Laya is resting: no room beside the big model". The switch stays for trials. No more work goes into Laya until there is room for it.

## Three ways to build it

| | A. Arnold's page, with the browser in it | B. A real browser window with an Arnold panel (extension) | C. Qt's own web view |
|---|---|---|---|
| Looks like Arnold | yes | no, it is Chrome | yes |
| Existing safety (separate program, typed actions, policy) | stays | has to be made again | lost: pages would run inside Arnold |
| Work | medium | large | medium, then large for safety |
| Weak point | the page is a stream of pictures, so scrolling is less smooth than in a browser | two programs, two looks | sites block it, and a page's fault can take Arnold down |

**Recommendation: A.** Keep the separate browser program. Show its page large and smooth, and send the owner's clicks and keys to it.

## How it looks

```
+--------------------------------------------------------------+---------------------------+
|  <  >  o   en.wikipedia.org/wiki/Tide        [shield] [-]    |  Find when high tide is   |
+--------------------------------------------------------------+  in Lisbon tomorrow       |
|                                                              |                           |
|                                                              |  v  Opened the search     |
|              the page, large and live                        |  v  Read 2 pages          |
|                                                              |  o  Opening the table     |
|        ( a thin light in Arnold's cyan runs along            |                           |
|          the edge while Arnold is the one acting )           |  +---------------------+  |
|                                                              |  | Which port?         |  |
|              [ what it is about to press glows,              |  | (Lisbon) (Cascais)  |  |
|                with its reason beside it ]                   |  +---------------------+  |
|                                                              |                           |
|                                                              |  [ say something...   ->] |
+--------------------------------------------------------------+  Take over  Pause  Stop   |
|  4 steps   12 s   big model        sources: 2                +---------------------------+
+--------------------------------------------------------------------------------------------+
```

It follows Arnold's own rules for its looks: one thing per place, near-black ground, gray words, cyan only for what is alive now.

* **The page takes the room.** Settings, allowed sites and the history of tasks move into a drawer.
* **The light on the edge** says who has the mouse. Cyan and moving: Arnold. Gray and still: the owner. Amber: it waits for an answer.
* **Steps are sentences**, not a table: "Opened the search", "Read 2 pages". A press shows the picture of that moment, the time and the
  reason. Routes, latency and the raw action stay under "Details".
* **The same panel in the chat.** A task that was asked for in the chat shows a small live picture there. A press opens the page.
* **The answer has its sources** as links, like the web search has now.

## How it behaves

* **Ask instead of fail.** A new action `ask` (a question, up to four answers). The task waits, shows the card, and goes on with the answer.
  The same card is used when nothing could decide, when a site is not allowed yet, and when something has to be approved.
* **A site is asked about once, when it is needed**: "Open example.org? Once / always / no". Reading only. This replaces the silent
  refusal. Private addresses, plain http, passwords, uploads and downloads stay forbidden, whatever is answered.
* **Take over.** The task pauses after the running step; the owner's clicks, keys and scrolling go to the page. "Go on" looks at the page
  anew and continues. Signing in is always done by the owner, in this way; Arnold never sees the password field's content.
* **Every end is useful.** When a task stops, it says what it found so far and what it lacks, and offers "go on from here".
* **A page is not a voice.** Words on a page stay fenced as data, as they are now. Permission never comes from a page.

## In what order

| stage | what | how it is checked |
|---|---|---|
| 1. It works | `ask`, the site card, partial results, sources, go on from here | local test sites: a task that needs a detail, a site that is not allowed yet, a page that gives orders; then ten real tasks by hand |
| 2. It is seen | the new page: large live view, address line, step sentences, the light; the old forms in a drawer | pictures at 960, 1300 and 1920; frames each second and processor time |
| 3. It is shared | take over, pause, clicks and keys on the live view | local sites with a form and a menu; no key goes into a password field of Arnold's making |
| 4. It is one with the chat | the task in the chat, several pages as tabs, the record in the memory | a real conversation |
| 5. It is quick | Laya by itself where there is room; one look at the page instead of two; screenshots for the model only when the text is not enough | `scripts/benchmark_browser.py`, before and after |

Stage 1 comes first because it takes away most of the "broken", and it needs no new looks.

For the live view the browser's own screencast (`Page.startScreencast`) replaces the single pictures. It sends a picture only when the page
changes. What it costs beside a working model is not known; stage 2 measures it, with a limit on size and rate if needed.

## What the owner decides

1. **Sites.** May Arnold ask about a site that is not on the list, and open it for reading after a yes? This changes the safety rule.
   Recommended: yes, with "once / always / no".
2. **The way.** A (recommended), B or C.
3. **Laya.** Arnold decides by free memory and measured time (recommended), or Laya is taken out.
