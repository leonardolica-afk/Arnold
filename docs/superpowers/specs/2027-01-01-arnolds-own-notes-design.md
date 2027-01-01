# Arnold's own knowledge: design

Agreed with the owner on 2027-01-01. General words only: nothing from a conversation stands here.

## Why

The owner corrected a favourite in a conversation. Arnold said "got it" and kept the old one: a favourite was only learned when a sentence
began with "my favourite ... is", and a told fact never replaced an older told fact. What Arnold knows lives in a database that the Library
does not show, so on the map Arnold is a dot without a line to anything. The owner wants Arnold to make knowledge of its own, to change it by
itself, and to see it in the Library.

## What the owner decided

| question | decision |
|---|---|
| Where | a folder `Arnold` inside the vault, one note for each subject |
| Who may write there | Arnold, without asking |
| The owner's own notes | Arnold may change them and make new ones, **only after a yes** |
| A correction in the owner's words | replaces the memory and Arnold's note at once; then Arnold looks into the owner's notes, asks, and one yes rewrites every note that still says the old thing |
| Past conversations | read once, and what matters goes into the new notes |

## Ways that were considered

| way | good | bad |
|---|---|---|
| **The memory stays the truth, the notes are its readable side, and both follow each other (chosen)** | sources, forgetting and "what was so before" keep working; no model is needed to write a note | two places must be kept in step |
| The notes are the only memory | one place | what was said where, deleting a chat and the history of a fact would have to be built again on text files |
| The big model writes free text | reads well | slow, and every sentence could be made up |

## How it behaves

1. **Favourites and corrections** (`core/learn.py`). A fact with one answer (a favourite, a home, a name, a birthday ...) has a *slot*. A new answer in the
   same slot replaces the old one. "I lied", "I was wrong", "actually" before it do not hide it. Small slips in spelling are the same slot.
   What is said to have been untrue leaves no "before that" behind. Arnold confirms only what was saved.
2. **The owner's notes** (`knowledge/mend.py`). Lines that still give the old answer are looked for. The reply asks, a button under it (or "yes") rewrites all of them;
   nothing changes before. What is not answered waits under Knowledge, Review.
3. **Arnold's notes** (`knowledge/own.py`). Front page, favourites, tastes and hobbies, people and home, work and projects, how things shall be done, still open. One line a fact,
   with its day, tied to its memory by a block mark that Obsidian hides. They link to the owner's index note and to the notes they are about.
   - A line the owner changes changes the memory; a line they take out is forgotten; a line they add is learned. Other text of theirs stays.
   - A note that is deleted as a whole is written again: a file that got lost must not make Arnold forget.
   - What is forgotten, or comes from a deleted chat, leaves the notes, and their earlier versions in Arnold's data folder go too.
   - The notes are not read back to a model: it has the facts already.
4. **The map.** The front page is Arnold's dot. Learned facts circle the note they stand in.
5. **Suggestions.** A fact that fits an owner's note is still offered for it. One that fits none goes to Arnold's folder only, unless it came up again and again: then a
   new note is offered.

## Not in it

No free text by a model in these notes, no diary pages, no merging with the owner's folder, no writing by an online model.

## Order

0.116 corrections, the owner's notes, Arnold's notes and the map (one version: they share the same files). Then the past conversations (on the owner's computer only, after a backup).
