# Off the record, and looking back when asked: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A chat can be kept out of Arnold's memory (0.101), and a question about earlier chats is answered from them, with chat and day, or with "nothing found" (0.102).

**Architecture:** `Conversation.private` stops every writer of the memory. A new package `past/`, shaped like `knowledge/`, turns a question into words and a span of days, finds exchanges in the event log that exists, and hands the chat a block that goes beside the message. The prompt's assembly leaves `chat.py` first.

**Tech stack:** Python 3.14, SQLite FTS5, PySide6. No new package, no download, no model call.

**Spec:** `docs/superpowers/specs/2026-12-30-persistent-memory-design.md`, steps 1 and 2 and "Rules for every step".

## Global constraints

- Local only: an online model gets nothing from earlier chats unless `memory.past_api` is on (default off).
- At most 2,000 characters of quotes (900 when every word read costs time), beside the message, never in the system prompt.
- No model decides whether, when or what to look up.
- Invented conversations only in code, tests and docs. Child JSON, line endings and colours as in `CLAUDE.md` and `AGENTS.md`.
- One version per step; each with its whole entry in Updates.

## Review focus

1. "What did you say about X?" about **this** chat: answered from this chat, no look back.
2. A general question that sounds like recall ("do you remember how photosynthesis works?"): answered, not refused with "I find nothing".
3. A chat taken off the record while its reply is still being written: that reply must not enter the memory afterwards.
4. An earlier chat holding a password, or words that give orders to a model: the line is left out.
5. A source line whose chat was deleted since: no title shown, and a click does nothing harmful.

---

### Task 1: the prompt's assembly leaves chat.py

**Files:** create `src/arnold/turn_prompt.py`; modify `src/arnold/chat.py`; tests that exist (`test_knowledge_mind`, `test_self_knowledge`, `test_vault_ui`, `test_clock`, `test_abilities`).

**Produces:** `system(chat, local=False, asked="", context_tokens=8192, greeting=False, **kwargs) -> str`; `vault_section(services) -> str`; `beside(chat, text, doing: set) -> tuple[str, str]` (the memo, the pause). `ChatSession._system` and `_vault_section` stay as one-line calls: tests use them.

- [ ] Move without a change of behaviour. Run `scripts\run_tests.py test_knowledge_mind test_self_knowledge test_vault_ui test_clock test_abilities test_chat_session`: all pass.

### Task 2: a chat off the record

**Files:** modify `core/conversations.py`, `chat.py`, `services.py` (`_record_task`), `core/memory.py` (`import_existing`), `scripts/recent_limits.py`, `visual/studio.py` (its log line quotes a question); test `tests/test_off_record.py`.

**Produces:** `Conversation.private: bool`; `ConversationStore.list()` items carry `"private"`; `ChatSession.new_conversation(project_id=None, private=False)`; `ChatSession.go_off_record() -> tuple[int, int]` (what was forgotten).

- [ ] Failing tests: nothing of a private chat reaches `memory.stats()["events"]`; "always answer in French" said there makes no rule; `go_off_record` forgets what was recorded and what was learned only there; review focus 3; the flag survives save and load and a damaged value counts as False; a browser task of a private chat is not recorded; the first import skips private chats; the greeting does not name a private chat's title; the next new chat is not private.
- [ ] Implement, run, pass.

### Task 3: its place on the screen

**Files:** modify `ui/chat_page.py` (`_fill_history`, `_update_title`, the hint of an empty chat); test in `tests/test_off_record.py`.

- [ ] Tests: History offers "New chat off the record" and "Take this chat off the record…" (gone once it is); the title says "Chat · off the record"; the list marks the chat; the question before it says that it cannot be undone.
- [ ] Implement; picture of the chat and the menu; look at them.
- [ ] Version 0.101 with its entry; full suite; commit.

### Task 4: days in words

**Files:** modify `core/clock.py`; test `tests/test_past.py`.

**Produces:** `span(text: str, now=None) -> Optional[Span]`; `Span(start: datetime, end: datetime, words: str)`, local time, end exclusive.

- [ ] Table test with a fixed clock (Wednesday 30 December 2026, 15:00): yesterday, last night, today, this week, last week, last month, 3 days ago, two weeks ago, on Monday, last Friday, in November, on 24 December, on the 24th, ontem, hoje, anteontem, semana passada, mês passado, há 3 dias, na segunda, em novembro, dia 24. "the last week of the course", "Monday mornings" and "May I ask" are none.

### Task 5: finding exchanges

**Files:** modify `core/memory.py`; create `past/__init__.py`, `past/search.py`; test `tests/test_past.py`; fixture `tests/fixtures/past/chats.json`.

**Produces:**
- `MemoryStore.places(prefix, since="", until="", without="") -> list[int]`: ids of `chat.user`/`chat.assistant` events with a word that begins so.
- `MemoryStore.exchange(event_id) -> Optional[dict]`: `{"conversation_id", "ref", "ts", "asked", "replied"}`.
- `MemoryStore.talked(since="", until="", without="") -> list[dict]`: the chats of a span, newest first, with their first messages.
- `search.asks(text, here) -> Optional[Question]`; `Question(terms: tuple[str, ...], span, last: bool)`. `here`: the messages of the open chat.
- `search.find(store, question, without, most=4) -> list[Exchange]`.

- [ ] Fixture: 60 invented chats in two languages; 80 questions (same words, other words, no answer) and 40 messages that ask nothing of the past.
- [ ] Tests: of the questions in the same words, the right exchange is among the first five in at least 85 %; every question without an answer finds nothing; none of the 40 messages triggers a look. The share for other words is printed and written down for step 3, not required.
- [ ] A term nobody ever said counts fully against a find (weight as if seen half a time); an exchange needs half of the question's weight.

### Task 6: told to the model, shown to the owner

**Files:** create `past/turn.py`; modify `turn_prompt.py`, `chat.py`, `core/config.py` (`memory.past` True, `memory.past_api` False), `core/conversations.py` (`context_messages(without_past=False)`), `visual/desk.py`, `core/abilities.py`, `core/about.py`, `core/mind.py`, `core/performance.py`, `core/selfwatch.py`, `ui/chat_page.py`, `ui/memory_page.py`; tests `tests/test_past.py`, `tests/test_attacks.py`, `tests/test_abilities.py`.

**Produces:** `turn.look(chat, text, kind, tight) -> Optional[Look]`; `Look(words: str, refs: list[dict], ms: float)`; a ref is `{"conversation_id", "message_id", "day"}`, never a title or a word. `ChatSession.looked_back = Signal(list)`. The reply keeps `message["past"]`.

- [ ] Tests with the stand-in server: the block stands in the last user message and not in the system prompt; the big model answers and the small one is not asked; no web search is started by such a question; nothing found is said to the model; an online model gets the sentence that it is not given them, and no quote; replies with `past` are left out for an online model; the drawing for an online model is refused as for notes; review focus 1, 2, 4, 5.
- [ ] The source line "From earlier chats: ..." opens the chat at that message.
- [ ] Pictures; version 0.102 with its entry; full suite; commit.
