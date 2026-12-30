"""0.92: the last layers of the big model go to the graphics card too, and the panel says what keeps them away."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.92",
    short="With five of its 53 layers missing on the graphics card, my big model writes at about half its speed. I used to accept that for good. Now, when all of it would fit and nobody is waiting, I load it again. "
          "And when something keeps the last layers away, the Performance panel says what it is: your own dial, other programs, or a model that is too big.",
    deep="A layer that is missing on the card is computed by the processor, and every single word waits for it. So the last few layers weigh far more than their number says.\n"
         "I look at the card every half minute while a layer is missing and the computer is quiet. What the missing ones need is measured, not guessed: by what the others take there. If all of them fit, the room of the dial stays free and 200 MB are to spare in four looks in a row, the model is loaded again. "
         "A move that would bring only a few more, but not all, is left alone. If such a move brings less than it promised, I do not try it again before 300 MB more are free, so there are no circles.\n"
         "The dial is yours: I never change it. The panel compares, and says so when the next step of the dial would make room for everything.",
    before="I watched the card only while less than 85 % of the model was on it, and moved only for 15 % more. 48 of 53 layers are 91 %, so nobody looked, and nobody could have moved. The panel said that the model was too big for the card, which was not true.",
    why="In the trial of 0.89 it showed that the last layers count most: the same model writes about half as fast with only five of them missing. My owner asked for them.",
    cost="Loading again takes the model away for up to a minute, which is why it happens only when nobody has asked, typed or spoken for two minutes. While a layer is missing I look at the card twice a minute; one look took about 0.03 seconds here.",
    checked="Six checks of the move, one of the words in the panel and one of the judgement were written with it. They cover the last layers, a move that would not finish, a wrong guess, room that was taken in the same second, and a model that is whole. They use a stand-in for the model and invented numbers for the card. "
            "The speeds below come from the log of the real model. The move itself has not been seen with the real model yet.",
    files=("src/arnold/core/placer.py", "src/arnold/core/advice.py", "src/arnold/core/performance.py", "tests/test_placer.py", "tests/test_advice.py"),
    see=("part.model", "part.governor"),
    words="layers graphics card gpu speed tokens slow load again performance dial reserve camadas placa de vídeo velocidade lento carregar desempenho reserva",
    draw=(
        draw.system("How the last layers come home", "Only when all of them fit, and nobody waits.",
                    [("card", "Graphics card", "Fast, and shared with every other program.", "chip", "machine"), ("cpu", "Processor", "Computes the layers that are not on the card.", "gear", "machine"), ("watch", "The look", "Every half minute while a layer is missing.", "eye", "me"),
                     ("quiet", "Is it quiet?", "No question, no typing, no film.", "clock", "me"), ("model", "The big model", "53 layers.", "brain", "me")],
                    [("card", "watch", "free room"), ("watch", "quiet"), ("quiet", "model", "load again"), ("model", "card", "all layers", "back"), ("model", "cpu", "missing layers", "back")],
                    [("Room for all", [("cpu", "Slow", "Five layers are missing. The processor computes them, and every word waits for it."), ("watch", "Look", "A program was closed. All of the model would fit now, in four looks in a row."), ("quiet", "Wait", "Nobody has asked or typed for two minutes."),
                                       ("model", "Load", "The model is loaded again, with your free room untouched."), ("card", "Whole", "All 53 layers are on the card, and it writes at its full speed.")]),
                     ("Not enough", [("watch", "Look", "Two more layers would fit, not all five."), ("quiet", "Weigh", "That is not worth a minute without a model."), ("model", "Stay", "It stays where it is, and I keep looking.")])],
                    [("machine", "The computer"), ("me", "Arnold")]),
        draw.chart("bar_grouped", "Every missing layer costs", "How fast the same real model wrote, by how many of its 53 layers were on the card.", ["43", "45", "48", "50", "53"],
                   [("Slowest reply", [8.8, 11.6, 11.4, 16.1, 24.4]), ("Fastest reply", [10.2, 12.3, 14.9, 18.9, 29.8])], x="Layers on the card", y="Tokens a second", source="Arnold's own performance log, 26 replies, December 2026."),
        draw.graph("What keeps the last layers away?", "What the Performance panel asks, in this order.", [("a", "Layers missing", "The model is not whole on the card.", "start"), ("b", "Room for them now?", "Free memory, less what the dial keeps free.", "decision"), ("c", "And one step up?", "Would a higher step of the dial make room?", "decision"), ("d", "Without the others?", "Do other programs hold too much?", "decision"),
                                                                                                                                  ("e", "Load it again", "A button does it at once.", "end"), ("f", "Your dial", "It names the step that has room.", "end"), ("g", "Other programs", "It says how much they hold, and how much would be fine.", "end"), ("h", "Too big", "It offers a smaller file of the same model.", "end")],
                   [("a", "b"), ("b", "e", "yes"), ("b", "c", "no"), ("c", "f", "yes"), ("c", "d", "no"), ("d", "g", "yes"), ("d", "h", "no")]),
        draw.versus("48 of 53 layers on the card", "The same evening, before and now.", ["Until 0.91", "Since 0.92"],
                    [("Do I keep looking?", "No, 91 % was enough", "Yes, until it is whole"), ("When do I move?", "For 15 % more", "Also when all of it fits"), ("After a wrong guess", "Again, with longer pauses", "Only when more room is free"), ("What the panel says", "Too big for the card", "What is really in the way")]),
    ),
)
