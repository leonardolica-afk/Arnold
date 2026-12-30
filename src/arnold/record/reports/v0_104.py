"""0.104: what a message means is read before its single words are, and what was told once is found again."""
from .. import draw
from . import Report

TRIAL = "scripts/memory_trial.py, the real models with an invented person, 57 messages, 2026-12-30"

REPORT = Report(
    version="0.104",
    short="I tell a remark from an order now. \u201cI like to draw\u201d draws nothing, and \u201cthe paint is blue, please write that down\u201d becomes a note with the blue paint in it. "
          "When you ask about yourself, I look up what you told me in earlier chats. If you never told me, I say so and do not guess.",
    deep="core/meant.py takes a message apart into sentences and asks of each one: is something told, asked or ordered? Only what is left without the remarks may choose a drawing (visual/planner.py).\n"
         "Notes: knowledge/scribe.py finds the order in a sentence of its own and gives the rest of the message to the note.\n"
         "Looking back: past/turn.py now also looks when the question is about you, though it does not mention an earlier talk. It counts only what you told, not what you asked. A name you gave somebody is enough. "
         "Facts that may answer stand beside the question. Nothing there is told to the model as exactly that.\n"
         "Answering at once: a remark gets its reply without a long thought and without the small model's guess. A reply that begins like a thought (\u201cWe need to answer\u201d) is never shown, and is asked for again. "
         "One that ends before its first word is begun once more. Only three such turns in a row end the fast way until the next start.",
    before="Every rule looked for its words in the whole message. A sentence about a guitar opened the simulation of a string. An order to note something counted only when it was the whole message. "
           "In a trial with the real models I got 29 of 57 messages right, and could not say which instruments the person plays, a minute after being told.",
    why="My owner wants notes and a memory that can be relied on, however a thing is said. The thoughts of the trial showed that the big model reasoned well and had been given nothing to reason about.",
    cost="It still finds the same words only: a boat's \u201chull\u201d does not find its \u201cplanks\u201d, and an English fact is not found by a Portuguese question. That is the next step. "
         "The rules are sentences I know, so a new way of saying something can still slip through.",
    checked="The trial with the real models: 29 of 57 right before, 47 after. I tightened the checks when I read the replies, and judged all runs again by them. The notes went from 5 to 10 of 11, and the first word of a remark came after half a second. "
            "147 new tests say the same things in other words, in English and Portuguese, with counterexamples. The trial showed three faults that no test had seen: an empty reply that switched the fast way off for good, "
            "a thought shown as the answer, and my own instructions read out as one. The last of them was mended after that trial, so only tests have seen its cure. The person in the trial is invented; nobody has tried it in the window.",
    files=("src/arnold/core/meant.py", "src/arnold/past/turn.py", "src/arnold/knowledge/scribe.py", "src/arnold/llm/answer_now.py", "scripts/memory_trial.py", "tests/test_meant.py"),
    see=("part.memory", "part.knowledge", "chapter.recall"),
    words="remark order meaning note this remember told once hobbies name guess fast answer empty reply observa\u00e7\u00e3o ordem anota nota lembrar contei passatempos nome resposta r\u00e1pida",
    draw=(
        draw.system("What does this message want?", "A message is taken apart before any rule may act on it.",
                    [("msg", "Your message", "One sentence or several.", "text"), ("parts", "Taken apart", "Told, asked or ordered?", "filter", "new"), ("draw", "A drawing", "Only for what is asked.", "chart"), ("note", "A note", "The order, and its matter.", "text"),
                     ("past", "Looked up", "What you told me once.", "clock", "new"), ("facts", "Facts", "What I remember of you.", "database"), ("big", "The big mind", "Answers from what it is given.", "brain")],
                    [("msg", "parts"), ("parts", "draw"), ("parts", "note"), ("parts", "past"), ("parts", "facts"), ("past", "big"), ("facts", "big")],
                    [("A note in passing", [("msg", "Say", "You tell me about the paint, and ask me to write it down."), ("parts", "Split", "The first sentence tells something. The second one is the order."), ("note", "Write", "The note gets the paint, and not the order.")]),
                     ("A question about you", [("msg", "Ask", "You ask what your boat is called."), ("parts", "See", "This is about you, so guessing is not allowed."), ("past", "Look", "I look for what you told me, not for what you once asked."), ("big", "Answer", "Its name stands beside the question. If it does not, I say that you have not told me.")])],
                    [("new", "New in 0.104")]),
        draw.chart("bar_grouped", "Right answers in the trial", "The same 57 messages before and after. What is left needs other words or the other language.", ["Notes (11)", "Remarks (6)", "Asked in English (13)", "Asked in Portuguese (6)"], [("0.103", [5, 4, 2, 0]), ("0.104", [10, 6, 8, 3])], y="Messages answered right", source=TRIAL),
        draw.graph("When a reply is begun for the model", "The fast way, and what happens when it fails.", [("a", "An easy message", "Or a remark.", "start"), ("b", "First letters?", "What comes back.", "decision"), ("c", "Shown at once", "Usually in half a second.", "end"),
                                                                                                             ("d", "Begun once more", "It ended before a word."), ("e", "It may think", "This turn only.", "end")],
                   [("a", "b"), ("b", "c", "an answer"), ("b", "d", "nothing"), ("d", "e", "nothing again"), ("b", "e", "its own thought")]),
        draw.versus("One message, read in two ways", "The words are the same. Who acts is not.", ["Until 0.103", "Since 0.104"], [("\u201cI like to draw\u201d", "An order to draw", "A remark"), ("\u201c\u2026 write that down\u201d", "Not seen", "A note of the rest"), ("\u201cWhat's my boat called?\u201d", "A guess", "Looked up"),
                                                                                                                                 ("Never told", "A guess", "\u201cYou have not told me\u201d"), ("One empty reply", "Slow until the next start", "Tried once more")]),
    ),
)
