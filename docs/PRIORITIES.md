# What to work on next

The order comes from what keeps going wrong in real conversations, not from what is interesting to build. The skill
`recurring-limits` keeps this page; it runs at the start of every Claude session (`.claude/settings.json`, `scripts/recent_limits.py`).
**This repository is public: general words only, nothing from a conversation.**

Points = seen × weight (3: no usable answer, 2: slow or wrong, 1: looks). `built`: only tests have seen the fix. `done`: a real
conversation showed it.

## Open, the most points first

| limitation | seen | last | weight | points | state | cause, and where to start |
|---|---|---|---|---|---|---|
| The first real word takes too long (over 20 s) | 55 | 2026-12-30 | 3 | 165 | built 0.89 for short, easy questions; open for the rest | the big model thinks and cannot be stopped. The trial with the real model (2026-12-30): a begun reply brings the first word after 0.13 s instead of 3.3, as good for easy questions, wrong for a puzzle. Nine of the ten latest long thoughts followed an easy question, three of those with a web search. **Next:** the same trial with search results in the prompt; then `ChatSession._begins` for them too. `chat.py`, `llm/thinking.py` (`at_once`) |
| It thinks, writes no answer and must start again | 32 | 2026-12-30 | 3 | 96 | built 0.88 | the new moments are from 0.83 and 0.86, before the cure. Asked again "without thinking", this model thought once more; now its reply is begun. Ten more on 2026-12-30, in 0.96 and 0.97: the thought still runs to its limit of 15 to 45 s before the reply is begun, so the cure works and comes late. `chat.py` (`answer_now`, `_on_finished`) |
| The big model writes slowly (under 8 tokens a second) | 20 | 2026-12-29 | 2 | 40 | built 0.79, 0.92 | how much of it is on the graphics card is decided once, when it loads. The last layers count most: the same file wrote 24 to 30 tokens a second with 53 of 53 layers there, 16 to 19 with 50, 11 to 15 with 48. Since 0.92 `core/placer.py` also moves when all of them fit, and the Performance panel says whether the dial, other programs or the size keeps them away. **Next:** see in the log that a real move happened (`loaded again by itself`) |
| The owner stops a reply | 15 | 2026-12-28 | 2 | 30 | open | cause unknown for each; most stand beside a slow first word |
| Something was wrong or missing, said the owner | 9 | 2026-12-30 | 2 | 18 | open | visuals announced but not seen, mostly before 0.71; watch whether it comes back; the two latest are about photographs, before 0.97 and 0.98 |
| A photograph that was asked for is missing or wrong, and the reply says it is there | 7 | 2026-12-30 | 3 | 21 | done 0.97 for a wish in full words (two seen in a real conversation); built 0.98 for the next one by name alone, 0.100 for files that come damaged, hang or fail | it promised first and looked after, and looked up words such as "his". Now it looks first; what it says is made from what it found. Watch the log line "a picture was looked for". `visual/photos.py`, `visual/finder.py` |
| The owner's notes are drawn as if they were about somebody else | 1 | 2026-12-30 | 3 | 3 | built 0.99 | a "me" said to Arnold counted as "about me", and the drawing got the notes as the answer. `knowledge/whose.py`, `composer.context_text` |
| The web search fails | 5 | 2026-12-24 | 2 | 10 | open | the search page refuses or answers late. `core/websearch.py` |
| The small model's first take adds nothing or is wrong | 4 | 2026-12-29 | 2 | 8 | open | it writes about itself instead of the subject; the guard drops some of these lines. `cortex/prompts.py` |
| A browser task fails | 3 | 2026-12-23 | 3 | 9 | open | no newer attempt to judge by. `browser/` |

## Asked for, waiting for their turn

The stages up to 1.0 stand in `docs/ROADMAP.md`; this page decides the order inside a stage.

| what | state |
|---|---|
| Real figures in charts, with their source, instead of estimates | open |
| Recall across conversations | design of 2026-12-30 (`docs/superpowers/specs`), seven steps; steps 1 (0.101) and 2 (0.102) are built, no real model has used them; the others wait for the owner's impression |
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
