# Roadmap to 1.0

Agreed with the owner on 2026-12-29. It replaces the numbered steps 0 to 7 of the first plan (the last column says where each went).
`docs/PRIORITIES.md` still decides what is done first inside a stage: what goes wrong in real conversations beats what is interesting to build.

**Rule for the order:** quick, visible things first, with two exceptions. Slow first words come before everything, because they hurt every
conversation. Permissions come before anything that can change the computer.

| stage | what | done when | from the first plan |
|---|---|---|---|
| **A. Finish phase 1** | updates in sections, API answers that arrive whole, a sense of time, Arnold knows what it can do, the end of overthinking, interface repairs, the owner's checks | the open list below is empty | steps 0, 3 |
| **B. Frontier** | a fixed set of questions run on Google's models, a router with an *Auto* mode, reading pictures | the same questions compared on local and API models; a used-up quota does not end a conversation in Auto | new |
| **C. Memory and truth** | `chat.py` divided, recall across conversations, figures with their source | Arnold names the conversation it remembers something from | step 2 |
| **D. Safe hands** | one permission system with a log and undo; then reading files, then writing them, then screenshots | nothing outside a permitted folder can be touched, and every write can be taken back | new |
| **E. Always on** | the core in a process of its own, scheduled tasks, asking other models and keeping score | a task runs at its time with the window closed, and is easy to stop | steps 4, 5 |
| **F. Autonomy** | code run in a sandbox, operating the computer, projects led while the computer is idle | a project of several steps finishes with the owner's approvals only | new |
| **G. 1.0** | no new functions: long tests, performance, a security review, a licence, an installer | a stranger installs it and the review has no open serious finding | new |

Before any work on idle time (E, F): `HANDOFF.md`, section 3.5, says what the owner decided and which parts already exist.

After 1.0: reviewed changes to its own personality, measuring continuity (steps 6 and 7).

## Stage A, what is open

| piece | state |
|---|---|
| Updates in sections, this roadmap | 0.84 |
| API: answers that are not cut, the thinking knob, limits explained and waited for, a larger context | 0.85; a real provider is still to be tried by the owner |
| A sense of time | 0.86 |
| Arnold knows what it can and cannot do | 0.87 |
| The big model starts its answer at once | 0.88 where the model shall not think at all ("Answer now", too long a thought, "At once"); 0.89 for short, easy questions, after the trial with the real model on 2026-12-30. Harder ones and web searches still think |
| The history on Updates, and the rule that keeps it complete | 0.90 |
| Interface repairs | 0.91: the list made from pictures of every page; the owner's own eye is still missing |
| The last layers of the big model | 0.92; not yet seen with the real model |
| Panels that are never cut off, a living map of the notes | 0.93, 0.94 |
| Pictures in the notes and in the chat, notes read aloud | 0.95, 0.96; the real voice, the real screen and the real web are still to be tried |
| Photographs that were asked for: the right one, or none | 0.97, seen in the running app; the next one by name alone 0.98, to be tried |
| The owner's notes in a drawing only when it is about the owner | 0.99; to be tried in the running app |
| Attacks as tests, holes closed, code that stood twice joined | 0.100; the full security review stays in stage G |
| Stage C, begun early at the owner's wish: a memory across conversations in seven steps (`docs/superpowers/specs/2026-12-30-persistent-memory-design.md`) | step 1, chats off the record, 0.101; step 2, looks back when asked, 0.102; search by meaning, 0.105; finished chats, 0.106; unasked recall and a diary, 0.107. All tried with the real models and an invented person; weeks of real use are what is missing |
| The browser beside the chat: live page, questions instead of giving up, a site asked about when it is needed | plan of 2027-01-01 (`docs/superpowers/specs/2027-01-01-browser-beside-the-chat-design.md`), waits for the owner |
| Checks by hand: a visible browser session, a real API, a remembered key after a restart, the real window from 0.75 on | the owner |

## Decisions already made

* **The router is built into Arnold.** It borrows ideas from OmniRoute (health checks, quotas, pauses, an ordered list) but no second
  server: a gateway on this computer would count as local and pass by the rules for remote models. Whoever builds stage B
  makes that impossible also for gateways a user adds.
* **Auto is a mode of its own.** A local conversation still never goes to an API. Only in Auto may Arnold change between models, only among
  those the user listed, and every reply says which one answered and why. What is private stays local unless allowed for that provider.
* **Permissions before hands.** Files, screenshots, code and the desktop use one gate: what, where, how long, shown before, logged after.
* **Code that a model wrote is not run before stage F,** and then only in a sandbox.

## What Google's API will and will not change

Read in Google's documentation on 2026-12-29; nothing here was measured with Arnold.

| | |
|---|---|
| Better | reasoning, long answers, following instructions, what is inside a visual |
| The same | how a visual looks (Arnold draws it), what Arnold may do: no files, screenshots or computer control |
| Limits | per project and not per key; the daily one starts again at midnight Pacific time; the free numbers stand in AI Studio only |
| Privacy | what is sent on the free tier is used to improve Google's products; on the paid tier it is not |
| Thinking | cannot be switched off for Gemini 3 and 4 |
