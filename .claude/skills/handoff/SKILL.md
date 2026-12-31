---
name: handoff
description: Use when the user asks for HANDOFF.md, "a handoff", "write the handoff", or says they will move this work to a new session, another computer or another agent. Writes Arnold's HANDOFF.md from the repository's real state (git, docs/STATUS.md, about.py, the last test run) with a fixed set of sections, archives the previous one, then versions, tests, commits and pushes it.
---

# Writing Arnold's HANDOFF.md

HANDOFF.md is the single page a fresh session (with no memory of this one) reads first. It must let that
session continue the work within minutes, without repeating our mistakes, and without trusting anything
that was not checked. Write it for that reader: an engineer or coding agent new to the conversation, but
able to read the code.

## 1. Gather the facts first (never from memory alone)

Run and read, in this order:

1. `git status`, `git log --oneline <base>..HEAD` (the base is the PR's target branch; today `origin/ui-polish`),
   `git log -1`, and whether HEAD is pushed (`git status -sb`).
2. `src/arnold/core/about.py`: `VERSION`, `RELEASED`, the newest `CHANGELOG` entries.
3. `docs/STATUS.md`: the top checkpoints since the last handoff, especially every "Open", "Not verified",
   "Limit" and "Still open" row.
4. The previous `HANDOFF.md`: its open items. Each one is either closed (say where) or carried forward.
   **A section marked PERMANENT (today 3.5, the idle stage) is carried forward word for word**, until what it is about is built.
5. The current goal: the user's own words (a `/goal`, the last brief). Quote it, or summarise it faithfully
   if it is very long, and say which parts are done.
6. What the user reported most recently (bugs they saw, confirmations). These go first in "What is next".
7. The last full test run: count, time, crashes and leaks. If none ran since the last code change, run
   `pytest tests` before writing the number.
8. The memory directory and `docs/LESSONS.md` for traps that bit before.

## 2. The sections, in this order

0. **Pick it up in five minutes**: repository, branch, PR, HEAD commit, version, platform and hardware,
   last test run; the reading order; a good first message for the next session.
1. **The current goal**: the user's request (quoted or faithfully summarised) and the state of each part
   (done / verified how / open).
2. **Project scope**: what Arnold is, the design principles every change must keep, and the scope of the
   current work (what is in, what is deliberately out).
3. **What is next, in order**: the user's newest reports first, each with what is known, the likely cause
   (labelled as a hypothesis unless verified) and the file and lines to start from; then the remaining open
   items; then owner decisions.
4. **What already works**: per area, with the kind of evidence (real window and real model, live network,
   or tests only) and the checkpoint that records it.
5. **The hardest challenges**: what made them hard, how each was found (the measurement or relay that
   exposed it), and how it was solved. These are the lessons a new session needs most.
6. **What worked and what did not**: approaches that held, and dead ends with the measurement that killed
   them, so nobody retries them.
7. **Where the dependencies are**: runtimes and their pinned versions and folders, Python packages that
   matter, bundled web libraries, network services the app talks to (and their limits), models used for
   testing, and the key source files per area.
8. **Setting up and checking**: the commands to set up, test and run, on Windows and in a cloud container.
9. **Rules**: the owner's standing rules and the working practice (link `AGENTS.md` and `CLAUDE.md`
   rather than copying them whole; repeat only the rules a new session is most likely to break).
10. **Thoughts**: the author's honest assessment: risks, design debts, what they would do next and why,
    and anything about the way of working that should change.
11. **How this file is made**: a short summary of this skill and its path, so the next author follows it.

## 3. Rules for the content

- Evidence over claims: each "works" names how it was checked (real window, real model, live network,
  replayed data, unit test). Never present a fake, a replay or a mock as a real run.
- Hypotheses are labelled as hypotheses, with what would confirm them.
- Absolute dates (`2026-12-24`), commit hashes and file paths with line numbers where useful.
- No secrets: no API keys, no vault password (point to `src/arnold/core/vault.py` instead), no user email,
  nothing from the user's private data dir.
- Link, do not duplicate: details live in `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/LESSONS.md`;
  HANDOFF.md says where. Keep it readable in about ten minutes (roughly 300-450 lines).
- When the owner asks for more detail or for extra parts (a brief for the model that will read it, a
  programme of work), the request wins: put a brief before section 0 and each programme inside section 3 as
  its own subsections, keep the fixed order, and say in section 11 why the file is longer.
- Write plainly: short sentences, terms defined once, tables for lists of facts.

## 4. Finish

1. Move the previous handoff to `docs/history/HANDOFF-<its date>.md` (`git mv`) unless it was written in
   the same work stream and only needs updating; then write the new `HANDOFF.md` (LF line endings).
2. Bump the version as for every change (`about.py`: `VERSION` +0.01, `RELEASED`, a `CHANGELOG` entry) and
   add a `docs/STATUS.md` checkpoint that records what the user reported and that the handoff was written.
3. Run the full suite (`pytest tests`, with the environment from `CLAUDE.md`) and put the real count in
   section 0.
4. Commit on the work branch (never on `main`) with the attribution the session requires; push only when
   the user asked for it in this session.
5. Make the repository ready for a new session: the working tree clean apart from the user's own
   untracked items (never commit `.venv.old-machine/`, `UI Kit/`, `Visualization Kit/`,
   `Arnold UI inspiration..png`), HEAD pushed, and the reply says the branch, the commit and the first
   message to give the next session.
