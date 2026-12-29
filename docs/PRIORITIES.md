# What to work on next

The order comes from what keeps going wrong in real conversations, not from what is interesting to build. The skill
`recurring-limits` keeps this page; it runs at the start of every Claude session (`.claude/settings.json`, `scripts/recent_limits.py`).
**This repository is public: general words only, nothing from a conversation.**

Points = seen × weight (3: no usable answer, 2: slow or wrong, 1: looks). `built`: only tests have seen the fix. `done`: a real
conversation showed it.

## Open, the most points first

| limitation | seen | last | weight | points | state | cause, and where to start |
|---|---|---|---|---|---|---|
| The first real word takes too long (over 20 s) | 44 | 2026-12-29 | 3 | 132 | open, came back in 0.80 | the light thought of 0.79 is not enough for a model that ignores it (19 and 57 s of thinking). 0.81 hides the reading (about 5 s) behind the first take. Confirmed in the source of llama.cpp: for this model neither the budget nor the order to stop has any effect. Setting "At once" uses the cure since 0.88 (`llm/answer_now.py`); for every turn it needs the trial with the real model: begin its answer for it (`HANDOFF.md` 3.1). `chat.py`, `llm/thinking.py` |
| It thinks, writes no answer and must start again | 18 | 2026-12-29 | 3 | 54 | built 0.88 (came back in 0.80) | the same cause: asked again "without thinking", this model thinks once more. Same cure. `chat.py` (`answer_now`, `_on_finished`) |
| The big model writes slowly (under 8 tokens a second) | 20 | 2026-12-29 | 2 | 40 | built 0.79 | how much of it is on the graphics card is decided once, when it loads: 13 to 65 of 65 layers, depending on what other programs hold at that moment. It goes back by itself when there is room (`core/placer.py`). Where there never is, only a smaller file helps |
| The owner stops a reply | 15 | 2026-12-28 | 2 | 30 | open | cause unknown for each; most stand beside a slow first word |
| Something was wrong or missing, said the owner | 7 | 2026-12-28 | 2 | 14 | open | visuals announced but not seen, mostly before 0.71; watch whether it comes back |
| The web search fails | 5 | 2026-12-24 | 2 | 10 | open | the search page refuses or answers late. `core/websearch.py` |
| The small model's first take adds nothing or is wrong | 4 | 2026-12-29 | 2 | 8 | open | it writes about itself instead of the subject; the guard drops some of these lines. `cortex/prompts.py` |
| A browser task fails | 3 | 2026-12-23 | 3 | 9 | open | no newer attempt to judge by. `browser/` |

## Asked for, waiting for their turn

The stages up to 1.0 stand in `docs/ROADMAP.md`; this page decides the order inside a stage.

| what | state |
|---|---|
| Real figures in charts, with their source, instead of estimates | open |
| Recall across conversations | open |
| Arnold knows what it can do and says so | built 0.87 (exact lines with the state of the moment, `core/abilities.py`); a real model has to show that it follows them |
| `chat.py` split into smaller files | open |

## Done

| limitation | version | checked how |
|---|---|---|
| The hardware panel was cut beside its scrollbar and always covered the page | 0.75 | built: pictures at four widths |
| The colours of the map and of the model kinds looked random, some alike for colour-blind eyes | 0.83 | built: measured (smallest distance 0.4 before, 8.0 now), pictures |
| Long file names cluttered the header; everything was almost white | 0.75 | built: pictures |
| Model lists were slow and without logos | 0.76 | built: measured offscreen |
| Nobody could see what Arnold can draw | 0.77 | built: pictures, a test for every type |
| Nobody could see why a reply was slow, or compare it with earlier ones | 0.78 | built: tests with scripted figures, pictures |
