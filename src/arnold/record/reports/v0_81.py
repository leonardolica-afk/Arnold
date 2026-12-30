"""0.81: the big model reads while the small one guesses."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.81",
    short="While my small mind makes its first guess, or while I search the web, the big one already reads the conversation. So it begins to think or to answer some seconds sooner. It does this only when it sits mostly on the graphics card and is in nobody's way.",
    deep="A reply of the big model has three waits: reading the conversation, thinking, writing. Up to now the reading began only when the small model had said its first take. Now the conversation goes to the big model at once, with the request to write a single word that nobody uses. "
         "The server keeps what it has read. When the first take is there, the real question goes out; it is the same text with a few lines more at the end, so only those lines are left to read. The same happens while I search the web.\n"
         "I read ahead only when it cannot make anything slower: the model runs here, at least half of it is on the graphics card, the small model is on the processor, and no test and no visual is using the big one. If the reading is not over when the take comes, the question waits behind it and nothing is read twice; the take then gets a little more time too. Stopping a reply stops the reading.\n"
         "My performance log now keeps how many seconds of reading were over before the question was put.",
    before="The big model stood idle for the four to six seconds the small one needed, and then read for two to six seconds more. The user waited for both, one after the other.",
    why="My owner asked for it. The performance log supports it: in the last long reply the first take needed about five seconds and the reading 5.6 seconds, and neither needs the other.",
    cost="It is only the smaller part of the wait. In the same log the thinking took 19 and 57 seconds, and this does not touch it. If a reply is stopped during the first take, the reading was for nothing. Whether the small model gets slower beside it is not measured yet.",
    checked="Measured with a file of random weights on the processor: 0.8 seconds of reading instead of 15.4 for 2,864 tokens, and a reading that was cut off kept what it had. Tests with a scripted server cover the same prompt, the search, a failure, stopping, and every reason to leave it. Nobody has yet measured it with the real models.",
    files=("src/arnold/llm/ahead.py", "src/arnold/chat.py", "src/arnold/core/performance.py"),
    see=("part.model", "part.cortex", "version.0.79"),
    words="read ahead prefill prompt cache faster first word wait idle two minds ler antes leitura adiantada mais rápido espera primeira palavra",
    draw=(
        draw.system("Reading while guessing", "Two models at work at the same time.",
                    [("you", "Your message", "It goes to both.", "person", "in"), ("small", "Small model", "Forms the first take.", "chip", "now"), ("read", "Big model reads", "The whole conversation.", "document", "now"), ("kept", "What is read stays", "In the server's memory.", "database", "now"),
                     ("take", "First take", "You hear it at once.", "speaker", "then"), ("ask", "The question", "The same text and the take.", "text", "then"), ("think", "Big model answers", "It only reads the last lines.", "brain", "then")],
                    [("you", "small"), ("you", "read"), ("read", "kept"), ("small", "take"), ("take", "ask", "a few lines"), ("kept", "ask", "already read", "control"), ("ask", "think")],
                    [("A hard question", [("you", "Ask", "Your message goes to both models at once."), ("read", "Read", "The big one reads the whole conversation."), ("small", "Guess", "Meanwhile the small one forms its first take."), ("take", "Say it", "You hear the first take."), ("think", "Go on", "The big one reads only the last lines and starts to think.")]),
                     ("The take is quicker", [("take", "Say it", "The first take is there before the reading is over."), ("ask", "Queue", "The question waits behind the reading."), ("think", "Go on", "Nothing is read a second time.")])],
                    [("in", "You"), ("now", "At the same time"), ("then", "After it")]),
        draw.chart("bar", "Reading the same prompt", "Seconds until 2,864 tokens were read, with and without reading ahead.", ["Read when asked", "Read ahead"], [("Seconds", [15.4, 0.8])], source="measured with random weights on the processor, 29 December 2026"),
        draw.graph("May the big model read now?", "It must be in nobody's way.", [("a", "Does it run here?", "Never an API model.", "decision"), ("b", "Mostly on the card?", "At least half of it.", "decision"), ("c", "Is the small one off the card?", "Else it is done at once.", "decision"), ("d", "Is it free?", "No test, no visual.", "decision"),
                                                                                                 ("n", "Wait for the take", "As before.", "end"), ("n2", "Leave the processor", "The small one needs it.", "end"), ("n3", "Not worth it", "Nothing to hide behind.", "end"), ("n4", "Leave it alone", "Somebody works there.", "end"), ("y", "Read ahead", "One word, unused.", "end")],
                   [("a", "n", "no"), ("a", "b", "yes"), ("b", "n2", "no"), ("b", "c", "yes"), ("c", "n3", "no"), ("c", "d", "yes"), ("d", "n4", "no"), ("d", "y", "yes")], layout="flow"),
    ),
)
