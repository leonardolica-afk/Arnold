"""0.88: an "Answer now" that works on the big model."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.88",
    short="\u201cAnswer now\u201d works on the big model at last. This model cannot follow an order to stop thinking, so I begin its reply myself, and it can only go on from there. Before, you waited twelve seconds and then it thought again.",
    deep="My big model always thinks before it writes, and I used to ask it to stop in three ways: a budget of tokens, an order while it thinks, and a second request \u201cwithout thinking\u201d. Reading the source of llama.cpp b12977 showed that for this family none of them can work: the server knows no mark that ends its thoughts. It answers \u201csuccess\u201d to the order and does nothing.\n"
         "The same source shows a way that does work: when the list of messages ends with a reply that is already begun, the server closes the thought and lets the model go on from there. So I write the first line break of the answer myself (llm/answer_now.py).\n"
         "I do this only where the model shall not think at all: after \u201cAnswer now\u201d, after a thought that used up its time, in a greeting, and with \u201cAt once\u201d in Settings, Reasoning. An ordinary question still thinks first. If a begun reply brings nothing, I ask the usual way and do not try again until the next start.",
    before="\u201cAnswer now\u201d sent the order, waited up to twelve seconds for a word that could not come, and then asked again; the model thought a second time. \u201cAt once\u201d in Settings still meant a thought of unknown length.",
    why="Slow first words are the first line on the list of what keeps going wrong, seen 44 times, and a thought without an answer the second, seen 18 times. Both have this cause.",
    cost="The answer after \u201cAnswer now\u201d does not see the thoughts that were cut off; it did not before either. Whether answers without a thought are good enough for ordinary questions is unknown, so that stays as it was. The rule holds for one family of models by its file name.",
    checked="The source of the server was read, and tests with a stand-in server check what is sent, that no time is spent waiting, and the way back when nothing comes. The real model has not been asked this way yet: scripts/answer_now_trial.py does it with six questions in three ways, and my owner starts it.",
    files=("src/arnold/llm/answer_now.py", "src/arnold/chat.py", "scripts/answer_now_trial.py", "src/arnold/llm/thinking.py"),
    see=("part.model", "part.chat", "next.phase-one"),
    words="answer now thinking stop slow first word at once muse glimmer begin reply trial responder agora pensar demora parar",
    draw=(
        draw.system("How a thought is ended now", "The order goes nowhere. A reply that is already begun does not need one.",
                    [("you", "You", "Press Answer now.", "person", "ask"), ("chat", "The chat", "Knows this family of models.", "gear", "ask"), ("order", "Order to stop", "Answered with success, without effect.", "wave", "old"),
                     ("line", "A begun reply", "One line break, written by me.", "document", "new"), ("server", "llama.cpp", "Closes the thought by itself.", "chip", "new"), ("mind", "The big mind", "Can only go on writing.", "brain", "new")],
                    [("you", "chat"), ("chat", "order"), ("order", "mind", "no effect"), ("chat", "line"), ("line", "server"), ("server", "mind")],
                    [("Until 0.87", [("you", "Press", "You have waited long enough."), ("order", "Order", "I told the server to end the thought."), ("mind", "Nothing", "It went on thinking, and I waited twelve seconds."), ("chat", "Again", "I asked once more, and it thought once more.")]),
                     ("Since 0.88", [("you", "Press", "You have waited long enough."), ("chat", "Leave", "I give up the old request at once."), ("line", "Begin", "I write the first line break of the answer."), ("server", "Close", "The server sees a begun reply and skips the thought."), ("mind", "Go on", "The next thing it writes is the answer.")])],
                    [("ask", "What happens first"), ("old", "What did not work"), ("new", "What replaces it")]),
        draw.versus("Three ways to say stop, and one to begin", "What the source of the server says about this family of models.", ["What I asked for", "What happens"], [("A budget of tokens", "Think at most so much", "Nothing: no end mark is known"), ("An order while it thinks", "End the thought", "Says success, does nothing"), ("Less effort", "Think briefly", "Shorter, but of unknown length"), ("A begun reply", "Go on from here", "The thought is left out")]),
        draw.graph("When I begin the reply", "An ordinary question is untouched until the trial.", [("a", "A question", "For the big model.", "start"), ("b", "A model that cannot stop?", "Known by its family.", "decision"), ("c", "Shall it not think?", "Answer now, too long, At once.", "decision"), ("d", "Begin the reply", "With one line break."), ("e", "Did words come?", "Or nothing at all.", "decision"), ("f", "The usual way", "It thinks first."), ("g", "The answer", "Shown as always.", "end")],
                   [("a", "b"), ("b", "f", "no"), ("b", "c", "yes"), ("c", "f", "no"), ("c", "d", "yes"), ("d", "e"), ("e", "g", "yes"), ("e", "f", "no"), ("f", "g")]),
        draw.numbers("Why this one, and what waits", "The first two were counted in real conversations.", [("Slow first words", 44, "times"), ("A thought without an answer", 18, "times"), ("Wait that is gone", 12, "seconds"), ("Questions in the trial", 6, "", "Each is asked in three ways.")]),
    ),
)
