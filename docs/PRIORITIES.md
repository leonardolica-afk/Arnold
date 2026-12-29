# What to work on next

The order comes from what keeps going wrong in real conversations, not from what is interesting to build. The skill
`recurring-limits` keeps this page; it runs at the start of every Claude session (`.claude/settings.json`, `scripts/recent_limits.py`).
**This repository is public: general words only, nothing from a conversation.**

Points = seen × weight (3: no usable answer, 2: slow or wrong, 1: looks). `built`: only tests have seen the fix. `done`: a real
conversation showed it.

## Open, the most points first

| limitation | seen | last | weight | points | state | cause, and where to start |
|---|---|---|---|---|---|---|
| The first real word takes too long (over 20 s) | 38 | 2026-12-29 | 2 | 76 | built 0.78, in part | thinking ran to its limit at 3 to 10 tokens a second. Easy questions now get a third of the limit; the rest follows the next line. `chat.py`, `llm/thinking.py` |
| The big model writes slowly (under 8 tokens a second) | 20 | 2026-12-29 | 2 | 40 | told since 0.78, not cured | how much of it is on the graphics card is decided once, when it loads: 13 to 65 of 65 layers, depending on what other programs hold at that moment. Arnold says so and offers to load again. **Next: do it by itself while idle.** `core/selfwatch.py`, `core/governor.py` |
| The owner stops a reply | 15 | 2026-12-28 | 2 | 30 | open | cause unknown for each; most stand beside a slow first word |
| It thinks, writes no answer and must start again | 12 | 2026-12-29 | 2 | 24 | built 0.78, in part | the time limit ends the thought, some models then stop or think on; after 12 s it is asked again without thinking, but the second request costs the wait again. `chat.py` (`answer_now`) |
| Something was wrong or missing, said the owner | 7 | 2026-12-28 | 2 | 14 | open | visuals announced but not seen, mostly before 0.71; watch whether it comes back |
| The web search fails | 5 | 2026-12-24 | 2 | 10 | open | the search page refuses or answers late. `core/websearch.py` |
| The small model's first take adds nothing or is wrong | 4 | 2026-12-29 | 2 | 8 | open | it writes about itself instead of the subject; the guard drops some of these lines. `cortex/prompts.py` |
| A browser task fails | 3 | 2026-12-23 | 3 | 9 | open | no newer attempt to judge by. `browser/` |

## Asked for, waiting for their turn

| what | state |
|---|---|
| Real figures in charts, with their source, instead of estimates | open |
| Recall across conversations | open |
| Arnold knows what it can do (such as writing notes) and says so | open |
| `chat.py` split into smaller files | open |

## Done

| limitation | version | checked how |
|---|---|---|
| The hardware panel was cut beside its scrollbar and always covered the page | 0.75 | built: pictures at four widths |
| Long file names cluttered the header; everything was almost white | 0.75 | built: pictures |
| Model lists were slow and without logos | 0.76 | built: measured offscreen |
| Nobody could see what Arnold can draw | 0.77 | built: pictures, a test for every type |
| Nobody could see why a reply was slow, or compare it with earlier ones | 0.78 | built: tests with scripted figures, pictures |
