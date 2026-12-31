"""0.109: an order for a note or a drawing is told from talk about them by asking the big model for one word."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.109",
    short="I understand better what you want from me. \u201cScribble this down\u201d is a note now, and \u201cdon't draw anything\u201d draws nothing. Where my rules are not sure, I ask my big mind for one word first, a fifth of a second. "
          "If that is not sure either, I answer you normally and put a small button under it: \u201cNote this\u201d or \u201cDraw it\u201d.",
    deep="core/orders.py keeps only the plain cases as rules: \u201cdraw a ...\u201d, \u201cnote this\u201d, and refusals such as \u201cno need to write this down\u201d. A message that wants something, without saying plainly that it wants words, is doubtful. "
         "Then llm/judge.py asks the model on this computer: KEEP, SHOW or TALK, and nothing else can be answered. How the trust falls on the three words decides: from 80 % on it is done (85 % for a note, which changes a file). Below that nothing is done, unless the rules want the same drawing; and from 20 % on a button offers it.\n"
         "The question never holds you up. It goes out only to a model that is ready, awake and mostly on the graphics card; after 1.5 seconds the rules decide, and after two late answers I stop asking until the next start. "
         "llama-server keeps the conversation it had read beside the question, so the reply after it starts as fast as before. An online model is never asked this.\n"
         "What is to be noted is cut out of the order by code (orders.matter): from \u201cscribble this down: blue wire goes left\u201d only the wire goes into your notes. A refused drawing also stays away after the answer.",
    before="Lists of words decided alone. A verb nobody had thought of was not heard, and a word such as \u201cdraw\u201d counted even behind a \u201cdon't\u201d. Of seventy new sentences the lists of 0.108 understood 37, and not one of the twenty notes.",
    why="My owner named three things that hurt: I bring up wrong things, I forget, and I misread what is wanted. This is the third. More words in the lists would only have moved the gap: a mind that understands language was there, and nobody asked it.",
    cost="A fifth of a second, for about one ordinary message in five; the first time after a start six tenths. A button now and then where none was needed. Without a local model on the graphics card the rules are alone, as before, only with the refusals.",
    checked="scripts/orders_trial.py with the real model. A first unseen set gave only 60 of 70: nine of the ten misses had no word my rules knew, so the model was never asked. Now the shape of a sentence decides that. Seventy more, written after this change and used once: 68 were taken for what they were. One remark became a note, one drawing was not heard. "
            "On the 184 sentences the code was written with: 250 of 254, and two more got a button. In the real program with an invented person: 17 of 17 in the last run. That run also showed my small mind apologising that it cannot draw, just before the drawing appeared; such a first guess is refused now. "
            "The small model was tried as judge and was useless (33 of 60), the search model middling (48 of 60). Nobody has pressed the new buttons in daily use yet.",
    files=("src/arnold/core/orders.py", "src/arnold/llm/judge.py", "src/arnold/chat.py", "scripts/orders_trial.py", "tests/test_orders.py"),
    see=("part.model", "part.knowledge", "decision.only-your-words"),
    words="order understand intention note draw button offer refuse don't draw misread judge ordem entender pedido anotar desenhar bot\u00e3o n\u00e3o desenha",
    draw=(
        draw.system("How I tell an order from talk", "Rules first, then one word from the big mind, then a button.",
                    [("say", "Your message", "Any words you like.", "text"), ("rule", "Plain cases", "Draw a ..., note this, don't.", "filter", "new"), ("judge", "One word", "Keep, show or talk?", "brain", "new"),
                     ("sure", "How sure?", "80 % and more is sure.", "chart", "new"), ("do", "It is done", "The note or the drawing.", "document"), ("offer", "A button", "Nothing without your click.", "person", "new"), ("talk", "The answer", "As always.", "speaker")],
                    [("say", "rule"), ("rule", "do", "plain"), ("rule", "judge", "not sure"), ("rule", "talk", "refused"), ("judge", "sure"), ("sure", "do", "sure"), ("sure", "offer", "in doubt"), ("sure", "talk", "only talk")],
                    [("Scribble this down", [("say", "Hear", "You say: scribble this down, blue wire goes left."), ("rule", "Look", "No rule knows the word scribble."), ("judge", "Ask", "My big mind says: keep. It takes a fifth of a second."), ("sure", "Weigh", "It is sure."), ("do", "Note", "The blue wire goes into your notes, without the order around it.")]),
                     ("In doubt", [("say", "Hear", "You say something that may be an order, or not."), ("judge", "Ask", "My big mind leans one way, but not far."), ("sure", "Weigh", "That is not enough to act."), ("offer", "Offer", "I answer you, and a button stands under the reply."), ("do", "Click", "Only your click makes the note.")])],
                    [("new", "New in 0.109")]),
        draw.chart("bar_grouped", "Seventy sentences nobody had tuned for", "How many were taken for what they were.", ["Notes (20)", "Drawings (20)", "Only talk (30)"], [("0.108", [0, 8, 29]), ("0.109", [20, 19, 29])], y="Right",
                   source="Measured on 2026-12-31 with scripts/orders_trial.py"),
        draw.versus("Who should judge?", "Four judges, the same sixty sentences.", ["Right", "Time"], [("Big mind, own question", "59 of 60", "0.24 s"), ("Big mind, inside the talk", "54 of 60", "0.28 s"), ("Search model", "48 of 60", "0.04 s"), ("Small mind", "33 of 60", "0.14 s")]),
    ),
)
