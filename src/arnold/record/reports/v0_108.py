"""0.108: one rule decides which facts a message is given, and it does not get weaker when more is known."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.108",
    short="I remember by one rule now, not by two. Before, any everyday word you shared with something I knew could bring it up: ask for a parrot's name, and I offered your boat's. "
          "And the more I learned about you, the less of it I found. Both are mended, and I tried it with four hundred facts.",
    deep="core/learn.relevant_facts chooses the learned facts for every message. A remark gets none: whether something earlier belongs to it is decided in one place, past/turn.py. "
         "A question about you, or about one certain thing (\u201cthe boat\u201d), gets the facts that share a telling word or are near in meaning; a word everybody uses, or one that stands in many facts, tells nothing. "
         "Asked how things are in your life, I take the nearest facts first until 1,200 letters are full; for \u201cwhat do you know about me?\u201d 3,000, yours before those of the people around you. "
         "A question about the world gets only what has a name you gave.\n"
         "The nearness comes from the search model on the processor (past/turn.facts_near). It had read every fact since 0.105, and nobody had asked it for one. What a neighbour does for a living no longer counts as yours. "
         "A message that goes on from the last one (\u201cand on Saturday?\u201d) keeps the facts of the one before; a new subject does not.",
    before="Two parts of me chose what to remember. The newer one had a careful bar. The older one, in every prompt since 0.07, took any word in common. And a question about you got all I knew, but only up to 1,800 letters; beyond that nothing was added.",
    why="My owner asked whether my slips come from the heavily shrunk model or from my own build. The same recorded prompts went to the small file and to one twice as fine: 103 of 114 right with both, wrong at the same places. "
        "Without the facts of the older path the small file had 178 of 178. So it was my build.",
    cost="Without the search model I find less: at four hundred facts 22 of 36 instead of 35. The Memory page has the button for it. One more look costs some 50 thousandths of a second. "
         "A question about the world gets nothing of yours any more, also where it would have been a nice touch.",
    checked="scripts/memory_scale.py sets the same life among up to four hundred facts and as many chats, many of them about neighbours with boats and cats of their own. The right thing was there for 35 of 36 questions at four hundred facts (32 before), "
            "and something unfitting stood beside 1 of 27 remarks (12 before). Thirty questions written before the change and never used for it: 30 of 30 at every size, with something beside 3 of 30 remarks. "
            "Then the real models and an invented person: 29 of 29, 31 of 31, 36 of 37 and 19 of 21. The misses are two letters about an insurance and a recipe beside which old shopping stood. "
            "The hard questions of the comparison were too easy to tell the two files apart; long and complicated work was not compared. Nobody has lived with this version yet.",
    files=("src/arnold/core/learn.py", "src/arnold/past/turn.py", "src/arnold/turn_prompt.py", "scripts/memory_scale.py", "tests/test_one_memory.py"),
    see=("part.memory", "next.recall", "chapter.recall", "decision.only-your-words"),
    words="facts one rule scale many facts quantized model compression forget wrong memory parrot boat fatos muitos regra esquece modelo comprimido lembran\u00e7a errada",
    draw=(
        draw.system("Which facts a message is given", "One rule for all of them, whatever the message is.",
                    [("say", "Your message", "What is it?", "text"), ("kind", "Told or asked?", "A remark gets no facts.", "filter", "new"), ("words", "Telling words", "Not the everyday ones.", "lens", "new"), ("near", "Near in meaning", "The small search model.", "network", "new"),
                     ("facts", "What I know", "Up to thousands of facts.", "database"), ("room", "The best first", "Until the room is full.", "layers", "new"), ("mind", "The big mind", "Sees only these.", "brain")],
                    [("say", "kind"), ("kind", "words"), ("kind", "near"), ("facts", "words"), ("facts", "near"), ("words", "room"), ("near", "room"), ("room", "mind")],
                    [("Your boat", [("say", "Ask", "You ask what your boat is called."), ("kind", "Look", "It is a question, and it is about you."), ("near", "Search", "Nearest in meaning is the boat in the garage, and its name stands there."), ("room", "Choose", "It comes first, whatever else I know."), ("mind", "Answer", "Patience.")]),
                     ("A parrot", [("say", "Ask", "You ask for a good name for a parrot."), ("kind", "Look", "It is a question, but not about something of yours."), ("words", "Compare", "Only the word name is shared, and everybody uses that. No fact goes along."), ("mind", "Answer", "So the parrot gets a name of its own.")])],
                    [("new", "New in 0.108")]),
        draw.chart("bar_grouped", "The more I know, the less I found", "Of 36 questions about an invented life, how many got the right thing.", ["20 facts", "100 facts", "400 facts"], [("0.107, words only", [33, 21, 19]), ("0.107, with meaning", [36, 33, 32]), ("0.108, with meaning", [36, 36, 35])], y="Questions",
                   source="Measured on 2026-12-31 with scripts/memory_scale.py"),
        draw.chart("bar_grouped", "What came along by chance", "Of 27 remarks and questions about the world, how many got something of the owner's beside them.", ["20 facts", "100 facts", "400 facts"], [("0.107", [9, 14, 12]), ("0.108", [0, 0, 1])], y="Messages",
                   source="Measured on 2026-12-31 with scripts/memory_scale.py and the search model"),
        draw.versus("Was it the shrunk model?", "The same recorded prompts, two files of the same model.", ["Small file", "Fine file"], [("Size", "11 GB", "15.7 GB"), ("Right", "103 of 114", "103 of 114"), ("Hard questions", "24 of 24", "24 of 24"), ("Layers on the card", "53 of 53", "34 of 53"), ("Without the old path", "178 of 178", "not tried")]),
    ),
)
