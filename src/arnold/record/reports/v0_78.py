"""0.78: every reply is measured, scored and compared, and Arnold says what holds it back."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.78",
    short="I measure every reply I write with a local model: speed, the wait for the first word, the share on the graphics card, load and heat. Each reply gets a score against what this computer can do. When something holds me back I say so at once, and I can answer why I am slow from the figures.",
    deep="While I answer with a local model, I note the figures of the reply: tokens written a second, the wait for the first word, how long I thought, how many of the model's layers are on the graphics card, and its memory, load and temperature. When I finish, one line goes into a log on this computer. It holds numbers and the model's name, never a word of the conversation.\n"
         "Two figures say what to expect. The target is the best this model has shown here, or a calculation from the speed of the memory. The expected speed is the same for the way the model is loaded now. "
         "The score runs from 0 to 100: half of it is speed against the target, half the wait for the first word, where 2 seconds earn everything and 60 nothing.\n"
         "Then I look for a cause among eight: overfull card, room for more of the model, too little of it on the card, heat, full memory, slower than usual, thinking past the limit, long thinking. I name one only when the figures show it, once for each time a model is loaded. "
         "A test sends three fixed requests, or repeats them at four positions of the performance dial and puts the dial back.",
    before="A slow reply was only slow. The speed stood under the message, but nothing compared it with earlier replies or with what the computer can do, and nobody was told that most of the model was not on the graphics card.",
    why="The owner asked for access to my own performance, an expected value for the model and the hardware, a registry with scores, and that I spot a problem and tell it right away. The logs had shown the need: the same model wrote about 42 tokens a second with all 65 layers on the card and under 3 with 13.",
    cost="The hardware is read once a second while I answer. The score is a rule written by judgement, not a law. I say that loading again would help, but I do not do it by myself. Replies of the small model and of an API are not scored. Comparing the dial's positions loads the model several times and takes minutes.",
    checked="Tests with scripted figures cover each cause, the score, the log after a damaged line, the notice, the answer in the chat and both kinds of test. The panel was looked at in a normal and in the smallest window, and the history chart as well. "
            "Nobody has yet seen it judge a reply of a real model, and the test has never run with one.",
    files=("src/arnold/core/performance.py", "src/arnold/core/selfwatch.py", "src/arnold/ui/replies.py", "src/arnold/chat.py", "src/arnold/llm/thinking.py"),
    see=("part.governor", "decision.leave-room"),
    words="performance score speed slow tokens per second self test benchmark diagnosis graphics card layers desempenho nota velocidade lento teste diagnóstico placa de vídeo",
    draw=(
        draw.system("How I watch my own replies", "From one reply to one sentence about it.",
                    [("reply", "A reply", "By the big local model.", "brain", "see"), ("card", "The computer", "Memory, load and heat meanwhile.", "chip", "see"), ("line", "One line", "Numbers only, no words.", "document", "judge"),
                     ("log", "Log", "Up to 3,000 replies.", "database", "judge"), ("score", "Score", "Against the best seen here.", "chart", "judge"), ("cause", "Cause", "Eight are known.", "lens", "judge"),
                     ("tell", "Notice", "Once per loaded model.", "speaker", "say"), ("panel", "Panel and chat", "Score, history, tests.", "screen", "say")],
                    [("reply", "line", "speed, wait"), ("card", "line", "conditions"), ("line", "score", "figures"), ("log", "score", "earlier"), ("score", "log", "kept"), ("score", "cause", "too low?"), ("cause", "tell", "found"), ("score", "panel", "shown")],
                    [("A slow reply", [("reply", "Measure", "I finish an answer and know how fast I wrote and how long you waited."), ("card", "Conditions", "I also know how much of the model was on the graphics card, and how hot the card was."),
                                       ("score", "Compare", "I compare the speed with the best this model has shown on this computer."), ("cause", "Find out why", "Most of the model is not on the card. That explains it."), ("tell", "Say it", "I tell you at once, and offer to load the model again if there is room now.")]),
                     ("You ask me", [("log", "Look back", "You ask why I am slow, and I look into my log instead of asking a model."), ("score", "Judge", "I take the last score and what is usual for this model."), ("panel", "Show", "You get the figures in words, with a chart of the last replies.")])],
                    [("see", "What is measured"), ("judge", "How it is judged"), ("say", "What you notice")]),
        draw.chart("bar_grouped", "The same model, placed differently", "Tokens written a second by one 27-billion model.", ["All 65 layers on the card", "13 of 65 layers"], [("Tokens a second", [42, 2.7])], source="Arnold's logs, 24 to 29 December 2026"),
        draw.graph("What do I say?", "The first cause the figures show.", [("a", "Overfull card?", "Windows moves its memory.", "decision"), ("b", "Slow, little on the card?", "Under 85 percent of the layers.", "decision"), ("c", "Is there room now?", "At least 15 percent more would fit.", "decision"),
                                                                        ("m", "Make room", "Loaded again, it leaves some.", "end"), ("r", "Load it again", "One click.", "end"), ("s", "Free the card", "Or a smaller file.", "end"), ("d", "Heat, memory, thinking?", "Each has its own limit.", "decision"), ("t", "Name it", "With the figures.", "end"), ("o", "Say nothing", "All is well.", "end")],
                   [("a", "m", "yes"), ("a", "b", "no"), ("b", "c", "yes"), ("b", "d", "no"), ("c", "r", "yes"), ("c", "s", "no"), ("d", "t", "yes"), ("d", "o", "no")], layout="flow"),
    ),
)
