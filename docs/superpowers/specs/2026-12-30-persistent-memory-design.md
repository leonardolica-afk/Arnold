# A persistent Arnold: memory across conversations (design)

Date: 2026-12-30. Status: approved by the owner; steps 1 and 2 are being built (`docs/superpowers/plans/2026-12-30-persistent-memory-1-2.md`). "You" is the owner.

## Context

Arnold stores every message in `.Brain/arnold.db`, with full-text search. No reply ever
uses it: `search_events` is called only by the Memory page. Learning works by fixed sentence patterns (`core/learn.py`) and kept almost
nothing in two weeks. So each chat starts blank.

**Outcome:** Arnold finds what was said, picks up open threads, brings up the past when it helps, and knows you better over time. It shows
where each thing comes from, and replies do not get noticeably slower. This is stage C of `docs/ROADMAP.md`.

**What the owner decided (interview of 2026-12-30):** all four moments, easiest first. Separate chats with one shared memory. Conclusions are used at once, shown, and can be
undone; sensitive ones wait for your yes. The big model works on memory only while you are away. Memory lives in `.Brain`, and lasting things
are offered to your notes. One download of up to about 700 MB. Online models get nothing by default. A diary, and off-the-record chats.

## Recommendation: keep the words, build on top, look things up

```
 4  Diary               Arnold's own few lines a day                      while away
 3  What I know of you  facts with quote, date, told/concluded, undo      while away
 2  Conversation cards  summary, decisions, open threads                  while away
 1  The words           every exchange, never rewritten  (exists)         at once
        │
 your message ─► look back (words + meaning + dates) ─► bar ─► few quotes beside your message ─► reply + "from: chat of 24 Dec"
```

Layer 1 is the truth. Layers 2 to 4 are aids that point to it, and can be deleted and rebuilt.

| what the research says | what follows for Arnold |
|---|---|
| A system that kept only extracted facts scored 49 %, against 82 % for reading the full history ([2603.04814](https://arxiv.org/html/2603.04814)) | never replace the words by facts |
| Single exchanges are the better unit to find; adding facts to the search key raised recall by 9.4 % ([LongMemEval](https://arxiv.org/html/2410.10813v2)) | search exchanges, with the card's words added to the key |
| A weak model asked for the date range made date search worse (same paper) | code reads "last week", not a model |
| All tested memory systems did worse than none on questions where memory does not belong, by 26 to 61 %; elaborate ones were worst ([OP-Bench](https://arxiv.org/html/2601.13722v1)) | a high bar for unasked recall; no profile in every prompt |
| Texts from outside planted false memories in up to 99.8 % of attempts ([2605.15338](https://arxiv.org/html/2605.15338)) | facts only from your own typed words, never from web pages, pasted text or replies |
| Small models often write broken memories without anyone noticing ([2602.19320](https://arxiv.org/html/2602.19320)) | the big model writes, in a fixed form, and code checks each quote |
| Anthropic's own design: searchable transcripts at the bottom, a small top layer, tidying offline ([Nov 2026](https://anthropic.com/engineering/components-of-agent-memory)) | the same shape |

Not chosen: a ready-made memory service or knowledge graph (another server and many model calls per message), putting all history in the
prompt (it only grows), training the model on your chats (cannot be undone or sourced).

## Steps, one version each

Each step is useful alone, and we can stop after any of them. Numbers are the next free versions.

| step | you will notice | needs |
|---|---|---|
| **1. Off the record** (0.101) | a switch for a chat that is never recalled, learned from or summarised | nothing |
| **2. Looks back when asked** (0.102) | "what did we decide about X?" gets an answer with chat and date, or "I find nothing" | nothing |
| **3. Finds by meaning** (built in 0.105) | other words and the other language are found; a quiet "Related: chat of …" under replies | the download |
| **4. Picks up the thread** (built in 0.106) | conversation cards; the greeting may name one open thread | a trial with the real model, with your yes |
| **5. Brings it up itself** (built in 0.107) | what step 3 only showed now reaches the reply, if step 3's numbers allow it | your impression of step 3 |
| **6. Knows you better** (built in 0.106) | facts concluded from ordinary talk, with quote and Undo; lasting ones offered to your notes | step 4 working |
| **7. Diary** (built in 0.107) | a few lines per day of talk, readable and deletable | step 4 working |

### 1. Off the record
- `Conversation.private` (`core/conversations.py`), a switch in the chat's menu and a mark in the list. `ChatSession._remember` and `_learn_first` do nothing for it.
- Switching it on mid-chat calls the existing `MemoryStore.forget_conversation`. It cannot be switched off again for that chat. The chat stays in your list until you delete it.
- First, with no change in behaviour, move the prompt assembly (`_system`, `_vault_section`, the `memo` lines of `_send`) out of `chat.py` (2,729 lines) into `turn_prompt.py`.

### 2. Looks back when asked
- New package `src/arnold/past/`, shaped like `knowledge/`: `rounds.py` (question + reply from events), `search.py`, `turn.py` (the one entry the chat calls).
- Search: the existing FTS5 index, without stop words (`learn._STOP`, `learn._stems`). Date words in English and Portuguese are read in `core/clock.py`. The open chat is left out; the same project counts a little more.
- Triggers: "do you remember", "last time", "what did we say/decide", "você lembra", with counterexamples in the tests.
- At most about 2,000 characters, **beside your message and not in the system prompt**, so the server keeps what it has already read. That is about 0.7 s at the 750 to 980 tokens/s in your log.
- Each quote says who spoke, when and in which chat. What Arnold said is marked as its own words, not as fact. Nothing found: the model is told exactly that.
- The small model gives no first take here (as with photographs): it would guess.
- Under the reply: a source line that opens the chat at that place, like the one for notes. `abilities.py`: "recall" moves from limits to abilities.

### 3. Finds by meaning
- `past/embed.py`: a third `LlamaServer` (`models/runtime.py`, pattern of `cortex/runtime.py`), **processor only**, for a search model.
- First candidate: EmbeddingGemma 2, Q8, about 310 MB; its architecture is in the bundled llama.cpp's list. Check licence and size on the official page before downloading. If it misses the target below, Qwen3-Embedding 0.6B (639 MB, Apache 2.0) is next; both together exceed the 700 MB, so I ask first.
- Vectors live in `arnold.db` and go with their event (`ON DELETE CASCADE`). No new library: a scan of 10,000 vectors took 2 ms in plain Python here, and the best 100 are then compared exactly.
- Word and meaning results are merged by rank. Your text is embedded when you pause typing. If it is not ready in time, words alone decide.

### 4. Picks up the thread
- `past/keeper.py`: works while you are away, with the conditions of `core/placer.py` (nobody typing or speaking, no reply, no task, no full-screen program). It stops the moment you return, never wakes a sleeping model, and then lets the big model read the open chat again (`llm/ahead.py`).
- Per finished chat, one request in a fixed JSON form (as in `knowledge/scribe.py`): summary, decisions, open threads, topics, each with the exchange it came from. A line without a real source is dropped.
- The existing chats need roughly ten minutes in total (estimate from 29 tokens/s, without thinking time).
- The greeting gets at most one open thread, never older than 30 days. You can close threads on the Memory page.

### 5. Brings it up itself
- Same search, high bar: a shared name or rare word **and** closeness in meaning. At most two quotes, about 700 characters. Never for small talk, or for something already brought up in this chat.
- A switch on the Memory page. "That's not relevant" under the source line lowers that memory's rank.

### 6. Knows you better
- From the same away-time request: facts about you, **only from your own typed words** (`learn._own_words` removes pasted text). Each has an exact quote, and code checks that the quote is really in your message.
- New columns: told or concluded, valid from/until. A newer fact ends the older one and keeps it as history. A conclusion never overrides what you told it; that waits for you.
- `gate.sensitive`: private matters wait for your yes, secrets are never kept. Standing rules ("always", "never") still come only from your explicit words.
- Seen in three chats over two weeks, or confirmed by you: offered to your notes through `Knowledge.consider_later` and the existing Review list.

### 7. Diary
- After a day with talk: up to 120 words in Arnold's voice, plus the opinions it gave, each with its source. Used when you ask about the two of you, or when that subject returns.
- Never a source for facts about you, so it cannot talk itself into something.

## Rules for every step
- **Online models:** nothing recalled, no card, no diary. A separate switch, off, can allow it. When a chat moves to an online model, replies written with recalled material are not sent along.
- **Deleting means forgetting:** deleting a chat removes its events, vectors, card, and any fact or diary line that rests only on it.
- Recalled text passes `core/untrusted.py` and is fenced as information, never orders. Exchanges that used the web or the browser are marked and never become facts. New attacks go into `tests/test_attacks.py`.
- The repository is public: test conversations are invented, and nothing from yours goes into code, docs or commits.
- New tables are added with `IF NOT EXISTS`, as in 0.42, so an older Arnold still opens the brain. Copy `.Brain` before the first change to it.

## How we know it works
- **Invented test set:** about 60 chats in English and Portuguese, 80 questions, 20 of them without an answer, and 40 messages where nothing should come up. My targets: the right exchange among the first five in 85 % of cases; something wrong brought up in at most 1 of 20; every question without an answer reaches the model as "nothing found".
- **`scripts/recall_trial.py`:** the same measures on your real brain, read-only, on this computer, printing numbers only. It compares words, meaning, and both.
- **Speed:** `performance.jsonl` gets the time and size of recall. The first word may come at most 1 s later when asked, 0.3 s otherwise.
- **Each step:** failing test first, `scripts\run_tests.py` in full, pictures of the changed pages, the version entry (skill `version-report`), then you try it in the running app before the next step starts.

## After approval
1. Save this as the design in `docs/superpowers/specs/2026-12-30-persistent-memory-design.md`, and bring `docs/PRIORITIES.md` up to date with today's counts (postponed: plan mode).
2. Write the detailed plan for steps 1 and 2 only, and build them. Later steps get theirs when we know how the earlier ones feel.

## Open risks
- The first word is still your top complaint (see `docs/PRIORITIES.md`). Steps 1 to 3 add little, but this does not solve it.
- "Note this" uses the same fixed form and has not been seen with your real model yet. Hence the trial before step 4.
- Research warns that no fixed bar separates useful from misleading memories reliably. That is why step 3 only shows, and step 5 waits for the result.
