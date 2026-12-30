---
name: recurring-limits
description: Use at the start of every Claude session in this repository, when the session-start hook reports new conversations with Arnold, before proposing or choosing what to work on next, or when the owner asks about priorities, recurring problems or what is already done.
---

# Recurring limitations decide the order of work

The owner talks to Arnold every day. What keeps going wrong there matters more than what is interesting to build. The list is
`docs/PRIORITIES.md`; this skill keeps it honest.

## Steps

1. **Count:** the hook's output, or `.venv\Scripts\python.exe -I scripts\recent_limits.py`. Nothing new: read `docs/PRIORITIES.md`,
   say its first open line to the owner, and go on with their request.
2. **Read the moments:** the same command with `--read`. For a moment you do not understand, open that conversation (read only,
   `%LOCALAPPDATA%\Arnold\conversations`) and the newest log beside it.
3. **Name the limitation, not the moment.** "The first word takes too long", not what was asked. Several moments with one cause
   are one line. Say the cause only if the log or the code shows it; otherwise write "cause unknown".
4. **Update the table** in `docs/PRIORITIES.md`:
   - seen before: raise *Seen*, set *Last*;
   - new: add a line;
   - marked done and seen again **in a version that has the fix**: state back to `open`, note "came back", weight +1;
   - points = Seen × Weight (3: no usable answer, 2: slow or wrong, 1: looks). Sort open lines by points.
5. **Check what is done:** a line becomes `done` with the version and how it was checked; `built` while only tests have seen it.
   Look in `about.py` and `docs/STATUS.md` before calling anything open.
6. **Mark the review:** the command with `--reviewed`. Commit the table with the next change.
7. **Tell the owner** in two or three sentences: what came up most, what moved up, what you would do about it. The owner's request
   of the day still goes first; the list decides what follows it and what you propose.

## Privacy

The repository is public. `PRIORITIES.md`, commits, tests and code get general words only: no quote, no subject of a conversation,
no name, place or number about the owner. The moments stay in the session.

## Mistakes

| mistake | instead |
|---|---|
| Counting moments from before the fix as "came back" | compare the message's date with the version's date in `about.py` |
| One line per complaint | one line per cause |
| `done` because the tests pass | `built`, until a real conversation shows it |
| Reviewing, then not marking | the next session counts everything again |
