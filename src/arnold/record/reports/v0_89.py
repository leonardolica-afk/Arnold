"""0.89: easy questions are answered at once, after a trial with the real model."""
from .. import draw
from . import Report

TRIAL = "scripts/answer_now_trial.py, 2026-12-30: six questions once each, the real 30B model"

REPORT = Report(
    version="0.89",
    short="Short, easy questions are answered at once by the big model as well. In a trial with the real model the first word came after 0.13 seconds instead of 3.3, and the answers were as good. Anything that needs care, such as counting, code or comparing, still gets a thought first.",
    deep="My big model always thinks before it writes, and nothing I send can stop it. Since 0.88 I can begin its reply with a line break; then the server skips the thought. Now I do that for easy questions as well.\n"
         "What is easy is decided by words alone (thinking.at_once): at most twelve words, and nothing to count, to check again, to weigh up, to prove or to program. Everything else thinks first, as before. So does a question for which I search the web or draw first, because the trial had none of those. \u201cDeep\u201d in Settings, Reasoning always thinks; so does the model's own default.\n"
         "Where the reply comes at once, I leave out the small model's first guess: the big one would only wait for it. If a begun reply brings nothing, I ask the usual way until the next start.",
    before="Every question to the big model began with a thought. In the ten latest replies with a long thought, nine had followed a short question, and the first word took between 7 and 105 seconds.",
    why="A slow first word is what goes wrong most often in real conversations. The trial showed that for easy questions the thought adds seconds and no quality.",
    cost="A short question that is harder than it looks may now get a hasty answer: the one puzzle in the trial was answered wrong this way. The rule knows words, not difficulty. On easy questions the small model's first guess is gone. Six questions, asked once each, are a small trial.",
    checked="The real model answered six questions in three ways, and the answers were read side by side. Tests with a stand-in server check which questions are begun, that web searches and \u201cDeep\u201d still think, and that no guess is waited for. Nobody has seen the rule in the running app with a long conversation yet.",
    files=("src/arnold/llm/thinking.py", "src/arnold/llm/answer_now.py", "src/arnold/chat.py", "scripts/answer_now_trial.py"),
    see=("part.model", "part.chat", "decision.thinking-ends", "next.phase-one"),
    words="at once easy question quick fast first word thinking trial begin reply muse glimmer rápido na hora pergunta fácil pensar demora",
    draw=(
        draw.system("How an easy question is answered", "A few words decide whether the big model thinks first.",
                    [("you", "Your question", "Up to twelve words, or more.", "person", "ask"), ("rule", "Easy or not?", "Looks for counting, checking, code.", "gear", "ask"),
                     ("line", "A begun reply", "One line break, written by me.", "document", "quick"), ("guess", "The small mind", "Gives its first guess meanwhile.", "wave", "care"),
                     ("think", "A thought", "Seconds, sometimes many.", "brain", "care"), ("mind", "The big mind", "Writes the answer.", "chip", "ask")],
                    [("you", "rule"), ("rule", "line", "easy"), ("line", "mind"), ("rule", "guess"), ("rule", "think", "needs care"), ("think", "mind")],
                    [("Why is the sky blue?", [("you", "Ask", "Five words, and nothing to work out."), ("rule", "Easy", "No counting, no checking, no code."), ("line", "Begin", "I write the first line break of the reply."), ("mind", "Answer", "It can only go on writing, so it answers.")]),
                     ("A puzzle", [("you", "Ask", "How old are Anna and Ben?"), ("rule", "Careful", "Something has to be worked out."), ("guess", "Guess", "The small mind says what it expects."), ("think", "Think", "The big mind takes its time."), ("mind", "Answer", "Later, and right.")])],
                    [("ask", "Every question"), ("quick", "The quick way"), ("care", "The careful way")]),
        draw.chart("bar_grouped", "Seconds to the first word", "Easy questions gain about three seconds each, the puzzle seventeen, but its quick answer was wrong.",
                   ["Easy (median of 5)", "A puzzle"], [("Thinks first", [3.32, 17.6]), ("Begun by me", [0.13, 0.17])], unit="s", source=TRIAL),
        draw.versus("What the answers were like", "Read side by side. Speed alone did not decide.", ["Five easy ones", "The puzzle"],
                    [("Thinks first", "Good", "Right: 24 and 18"), ("Begun with a line break", "As good, a little shorter", "Wrong: 28 and 14"), ("Begun with a word", "Thinner, one excused itself", "Right: 24 and 18")]),
        draw.graph("Does it think first?", "When in doubt, it thinks.", [("a", "A question", "For the big model.", "start"), ("b", "Web search or drawing?", "The trial had none.", "decision"), ("c", "Set to Deep?", "Then you want the thought.", "decision"), ("d", "Short and easy?", "Twelve words, nothing to weigh.", "decision"), ("e", "Think first", "As before."), ("f", "Begin the reply", "With one line break."), ("g", "The answer", "Shown as always.", "end")],
                   [("a", "b"), ("b", "e", "yes"), ("b", "c", "no"), ("c", "e", "yes"), ("c", "d", "no"), ("d", "e", "no"), ("d", "f", "yes"), ("e", "g"), ("f", "g")]),
    ),
)
