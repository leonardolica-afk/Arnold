# What to work on next

The order comes from what keeps going wrong in real conversations, not from what is interesting to build. The skill
`recurring-limits` keeps this page; it runs at the start of every Claude session (`.claude/settings.json`, `scripts/recent_limits.py`).
**This repository is public: general words only, nothing from a conversation.**

Points = seen × weight (3: no usable answer, 2: slow or wrong, 1: looks). `built`: only tests have seen the fix. `done`: a real
conversation showed it.

## Open, the most points first

| limitation | seen | last | weight | points | state | cause, and where to start |
|---|---|---|---|---|---|---|
| The first real word takes too long (over 20 s) | 65 | 2027-01-01 | 3 | 195 | built 0.89 for short, easy questions; open for the rest | **Found 2026-12-30 (0.102):** the thinking knob stood on "Deep". There even easy questions think, and 20 of 20 thoughts ran into their limit and were thrown away: 541 of 683 s of waiting. With "Careful" the same model on the same day had its first word after 3.2 s (median of 9, a greeting among them). Six layers beside the card halve the speed on top. the big model thinks and cannot be stopped. The trial with the real model (2026-12-30): a begun reply brings the first word after 0.13 s instead of 3.3, as good for easy questions, wrong for a puzzle. Nine of the ten latest long thoughts followed an easy question, three of those with a web search. **Next:** the same trial with search results in the prompt; then `ChatSession._begins` for them too. `chat.py`, `llm/thinking.py` (`at_once`) **0.104:** one empty begun reply had ended the fast way until the next start; mended; but 0.104 itself sent a field its server refuses, so the way stayed off. **0.105:** mended and seen with the real model, 0.4 to 1.5 s **2027-01-01, the log of 0.115:** of five slow replies four were "show me" requests (the drawing first, then a thought), one a long thought, none a web search. **0.117:** no thought after a search or beside a finished drawing for easy questions, seen with the real models (1.4 to 3.6 s instead of 7 to 21 after a search). **Next:** the drawing itself, 20 to 60 s before the first word; words first and the drawing beside them would be the owner's decision |
| It thinks, writes no answer and must start again | 42 | 2026-12-30 | 3 | 126 | built 0.88 | **Next:** hand the unfinished thought back (`reasoning_content` of a begun reply, `common/parsers/muse-glimmer.cpp`) instead of asking again without it; needs a trial with the real model. the new moments are from 0.83 and 0.86, before the cure. Asked again "without thinking", this model thought once more; now its reply is begun. Ten more on 2026-12-30, in 0.96 and 0.97: the thought still runs to its limit of 15 to 45 s before the reply is begun, so the cure works and comes late. **0.110:** a refused begun reply and a thought without an end took turns for minutes; now the third time is the last. `chat.py` (`answer_now`, `_on_finished`, `_last_try`) |
| The big model writes slowly (under 8 tokens a second) | 21 | 2027-01-01 | 2 | 42 | built 0.79, 0.92 | how much of it is on the graphics card is decided once, when it loads. The last layers count most: the same file wrote 24 to 30 tokens a second with 53 of 53 layers there, 16 to 19 with 50, 11 to 15 with 48. Since 0.92 `core/placer.py` also moves when all of them fit, and the Performance panel says whether the dial, other programs or the size keeps them away. **Next:** see in the log that a real move happened (`loaded again by itself`) |
| The owner stops a reply | 15 | 2026-12-28 | 2 | 30 | open | cause unknown for each; most stand beside a slow first word |
| The small model's first take adds nothing or is wrong | 17 | 2027-01-01 | 2 | 34 | open | **2027-01-01, in 0.115:** two more replies began by judging it. **0.117:** none is made before a web search any more; before a thought it still is. **0.110:** three replies began by judging the first take instead of answering. In the newest talks nearly every first take was a wrong guess about the owner or itself, and the big model spent its answer taking it back. it writes about itself instead of the subject; the guard drops some of these lines. `cortex/prompts.py` |
| A photograph that was asked for is missing or wrong, and the reply says it is there | 10 | 2027-01-01 | 3 | 30 | built 0.112 (names with a slip, "show me X"), 0.113 (more places); done 0.97 for a wish in full words (two seen in a real conversation); built 0.98 for the next one by name alone, 0.100 for files that come damaged, hang or fail | it promised first and looked after, and looked up words such as "his". Now it looks first; what it says is made from what it found. Watch the log line "a picture was looked for". `visual/photos.py`, `visual/finder.py` |
| Something was wrong or missing, said the owner | 9 | 2026-12-30 | 2 | 18 | open | visuals announced but not seen, mostly before 0.71; watch whether it comes back; the two latest are about photographs, before 0.97 and 0.98 |
| The web search fails | 5 | 2026-12-24 | 2 | 10 | open | the search page refuses or answers late. `core/websearch.py` |
| A browser task fails | 4 | 2027-01-01 | 3 | 12 | open, planned | five allowed sites, no way to ask the owner, no sources in the answer; Laya has no room beside the big model. Plan: `docs/superpowers/specs/2027-01-01-browser-beside-the-chat-design.md` |
| Something it was told, or that was said, is not found | 3 | 2026-12-30 | 3 | 9 | built 0.104, in other words 0.105 (needs the search model from the Memory page), with many facts 0.108, over months 0.110 | the more was known, the less was found, and any word in common brought up a fact that did not belong (both found and mended in 0.108); facts reach the model only when a word is spelled the same in both; common ways to ask about yesterday are not in the list of wordings (0.102). `core/learn.py` (`relevant_facts`), `past/search.py` (`asks`) |
| "What is new?" gets two headlines instead of the changes | 3 | 2026-12-31 | 3 | 9 | built 0.111 | the question went to the big model with two cut entries beside it; now `record/news.py` answers it from the record |
| A direct question for the newest update is missed or answered with an older version | 2 | 2027-01-01 | 2 | 4 | built 0.118, seen with the real models | the singular was not known, and "nothing new since" told the weightiest version instead of the running one. `record/desk.py`, `record/news.py` |
| It invents a reason for its own reply | 1 | 2027-01-01 | 2 | 2 | built 0.118, 4 of 4 with the real model | nothing told it how the reply was made. `turn_prompt.came_about` |
| A question about a part of Arnold is answered with a guess although the record has it | 1 | 2026-12-31 | 2 | 2 | built 0.114, seen with the real models | words about the audience ("for someone who is not a developer") made the question a stranger's, and the record was not asked. `record/speak.py` (`_TO_WHOM`) |
| A correction is acknowledged and not kept: the old fact stays | 1 | 2027-01-01 | 3 | 3 | built 0.116, seen with the real models and an invented person | a favourite was learned only when the sentence began with it, and a told fact never replaced an older one. `core/slots.py`, `core/learn.py` |
| A remark is taken for an order, and a real order in it is missed | 1 | 2026-12-30 | 3 | 3 | built 0.104, and 0.109 for any wording (the big model is asked, a button in doubt) | word patterns decided what a message means: a verb in a sentence about a hobby counts as "draw this", and "note this" is only seen when it is the whole message. `visual/intent.py`, `labs.match`, `knowledge/scribe.py` (`wish`), `core/learn.py`. Since 0.103 the evidence names the words. Since 0.104 `core/meant.py` reads each sentence first. Since 0.109 `core/orders.py` |
| The owner's notes are drawn as if they were about somebody else | 1 | 2026-12-30 | 3 | 3 | built 0.99 | a "me" said to Arnold counted as "about me", and the drawing got the notes as the answer. `knowledge/whose.py`, `composer.context_text` |

## Asked for, waiting for their turn

The stages up to 1.0 stand in `docs/ROADMAP.md`; this page decides the order inside a stage.

| what | state |
|---|---|
| Real figures in charts, with their source, instead of estimates | open |
| Recall across conversations | design of 2026-12-30 (`docs/superpowers/specs`), seven steps, all built (0.101 to 0.107) and tried with the real models and an invented person; weeks of real use are what is missing |
| Arnold makes knowledge of its own, in the Library, that the owner can correct | built 0.116 (`knowledge/own.py`); weeks of real use are missing |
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
