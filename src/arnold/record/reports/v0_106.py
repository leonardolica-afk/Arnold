"""0.106: finished chats are gone over while nobody is there: what they were about, what stayed open, what they say about the owner."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.106",
    short="When you leave me alone for five minutes, I go over the chats that are finished. I keep what they were about, what you still wanted to do, and what you said about yourself. "
          "Ask \u201cwhat did I still want to do?\u201d and I tell you, with the day. Everything I conclude is on the Memory page, with your own words behind it, and Forget takes it back.",
    deep="past/keeper.py gives the big model one chat at a time and asks for a fixed form: facts, a summary, decisions, what stayed open, and which older open things are settled now.\n"
         "The model is not trusted. Each fact brings a quote, and code looks whether it stands in something you told: not in a question, not in a text you pasted, not in my own words. A name or a figure that was not said is made up, so the fact goes. "
         "Secrets are never kept. Private matters wait for your yes. What you once told me to forget does not come back.\n"
         "What you said outright is never replaced by a conclusion; that waits for you too. A newer conclusion replaces an older one, and if you delete the newer chat, the older one holds again.\n"
         "It works only with a local model that is awake, when nothing else runs, and stops at the first key you press. A chat it could not finish is read another time.\n"
         "The cards answer \u201cwhat did we talk about last week?\u201d. The greeting may ask about one open thing, once, and never about one older than 30 days. A fact that came up in three chats over two weeks is offered to your notes.",
    before="I learned about you only from sentences I knew the pattern of: two facts in two weeks of talks. What a whole conversation was about, or what you had left undone, nobody wrote down. "
           "A text you gave me to translate could be taken for something you said about yourself.",
    why="My owner chose this in the plan: keep it, show it, let me undo it, and do the work while I am away.",
    cost="About ten seconds of the big model for each finished chat, while you are away. A summary is my reading of a talk, not the talk; the words stay the truth and stay where they are. "
         "This softens a decision of 0.07, to conclude nothing about you: now I do, but only from your own words, and in the open.",
    checked="A trial with the real models and an invented person: things that change, things only imagined or asked, a pasted text about somebody else, an illness, a loose end that a later chat settles. "
            "First run 21 of 23; after repairs 26 of 26 at the third run. The first run said \u201cyou live in Rome\u201d, out of a text pasted for translation. The whole earlier trial with the keeper in it: 57 of 58, and 30 of 31 of the questions the code was never tuned on; from 13 ordinary chats it kept 14 facts, all of them true. "
            "65 new tests, half of them attempts to get something wrong into the memory. Nobody has used it over real days yet: how good the facts are after weeks, only my owner can say.",
    files=("src/arnold/past/keeper.py", "src/arnold/past/turn.py", "src/arnold/core/memory.py", "src/arnold/ui/memory_page.py", "tests/test_keeper.py"),
    see=("part.memory", "decision.only-your-words", "next.recall", "chapter.recall"),
    words="keeper away idle conclude fact summary card open thread loose ends unfinished still to do greeting concluir resumo em aberto pend\u00eancia pendente ausente fatos",
    draw=(
        draw.system("What I do while you are away", "The big mind reads. Code decides what may stay.",
                    [("chat", "A finished chat", "One at a time, the oldest first.", "text"), ("quiet", "Is it quiet?", "Five minutes without you.", "clock", "new"), ("big", "The big mind", "Fills in a fixed form.", "brain"), ("check", "The check", "Did you really say that?", "filter", "new"),
                     ("facts", "About you", "Facts, with your words.", "database"), ("open", "Left open", "What you still wanted to do.", "queue", "new"), ("card", "A card", "What it was about.", "document", "new")],
                    [("chat", "quiet"), ("quiet", "big"), ("big", "check"), ("check", "facts"), ("check", "open"), ("check", "card")],
                    [("A loose end", [("chat", "Yesterday", "You said that you still have to call the harbour."), ("quiet", "Wait", "You are away, and nothing else is running."), ("big", "Read", "The model writes down that the call is still open, with your sentence."), ("check", "Look", "The sentence is there, and it is yours."), ("open", "Keep", "Next time you ask what is left to do, I name it.")]),
                     ("Something you never said", [("chat", "A pasted text", "You gave me a letter to translate. In it somebody lives in Rome."), ("big", "Read", "The model may think that this is you."), ("check", "Look", "Those words are not your own. The fact goes no further.")])],
                    [("new", "New in 0.106")]),
        draw.graph("May this be kept?", "Every conclusion passes these questions.", [("a", "A conclusion", "With its quote.", "start"), ("b", "Your own words?", "Told, not asked or pasted.", "decision"), ("c", "Names and figures said?", "Nothing made up.", "decision"), ("d", "Private?", "Health, money, address.", "decision"),
                                                                                         ("e", "Left out", "Only counted in the log.", "end"), ("f", "Waits for you", "On the Memory page.", "end"), ("g", "Kept", "Shown, and can be undone.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "e", "no"), ("c", "d", "yes"), ("c", "e", "no"), ("d", "f", "yes"), ("d", "g", "no")]),
        draw.versus("Told and concluded", "Two ways a fact about you comes into the book.", ["You told me", "I concluded it"], [("When", "At once", "While you are away"), ("From", "Sentences I know", "Any sentence of yours"), ("Holds at once?", "Yes", "Yes, unless it is private"), ("Can replace", "Your older word", "Only an older conclusion"), ("Undo", "Forget", "Forget, and the older one is back")]),
    ),
)
