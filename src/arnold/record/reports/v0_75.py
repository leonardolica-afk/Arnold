"""0.75: a docked hardware panel, a knob for thinking, the model in a bubble, and quieter text."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.75",
    short="The hardware panel can be docked, so that the page beside it stays in sight. A second knob says how long my big mind may think, and the model in use became one small bubble in the header. Text now steps back in five shades instead of being almost white everywhere.",
    deep="The pages now stand on a desk of their own inside the window. The hardware panel floats over it as frosted glass, or it is docked: then the desk gives up exactly the panel's width, and the page, the chat button and the notices on it move over. "
         "On Home the stage and the chat follow frame by frame; any other page moves over once, before the panel slides in. With less than 560 pixels left for a page the panel floats again by itself.\n"
         "The second knob is one setting with four positions: at once, brief (256 tokens of thought), careful (1,024) and deep (3,072). 'At once' asks the model not to think; a model whose template has no such switch is held to 96 tokens. "
         "It counts from the next question on and touches neither the small model nor models behind an API.\n"
         "The bubble in the header shortens a file name to family, version and size, with the quantization beside it. The sheet under it is built when it is opened and offers what the chat's list offers.",
    before="The panel always lay over the page, had one width, and its contents were wider than the panel, so text was cut beside the scrollbar. How long I think could only be set in Settings. The header showed the model's whole file name, sixty letters long. Headings, values and buttons were all almost white.",
    why="The owner sent a picture of the cut panel and asked for a panel that shares the window, for a knob for thinking in the same design, for less clutter, and for text whose weight and brightness follow its rank.",
    cost="A docked panel leaves less room for the stage and the chat; on a small window they take turns. The knobs say nothing at rest, so their meaning has to be learned from the sign in the middle or by pointing at them. Two files of one model are told apart only by their quantization.",
    checked="Drawn at four widths and looked at, floating and docked, with the chat open; tests measure that nothing in the panel is wider than the panel. The sheet was looked at in a normal and in the smallest window. "
            "Tests with a stand-in model check what the thinking knob sends. Nobody has yet turned the knob with a real model or used the docked panel for a day.",
    files=("src/arnold/ui/monitor_panel.py", "src/arnold/ui/dial.py", "src/arnold/core/effort.py", "src/arnold/ui/model_bubble.py", "src/arnold/models/names.py", "src/arnold/ui/theme.py"),
    see=("part.governor", "decision.leave-room"),
    words="performance panel dock docked resize knob effort thinking bubble model name header text colour painel desempenho botão esforço pensar nome do modelo cor do texto",
    draw=(
        draw.system("One knob, from hand to answer", "How the thinking knob reaches the model.",
                    [("you", "You", "Turn the knob on Home or in the panel.", "person", "hand"), ("knob", "The knob", "Four positions.", "gear", "hand"), ("set", "One setting", "The same one Settings shows.", "database", "keep"),
                     ("chat", "Chat session", "Reads it for each question.", "document", "ask"), ("model", "Big model", "Thinks as long as it may, then answers.", "brain", "ask"), ("clock", "Time limit", "45 seconds unless you change it.", "clock", "keep")],
                    [("you", "knob", "turn"), ("knob", "set", "position"), ("set", "chat", "how long"), ("clock", "chat", "at most"), ("chat", "model", "question")],
                    [("A quick answer", [("you", "Turn", "You turn it down to 'at once'."), ("set", "Keep", "The setting changes at once, everywhere it is shown."), ("chat", "Ask", "Your next question goes out with the request not to think first."),
                                         ("model", "Answer", "The first word comes sooner; a hard question may suffer.")]),
                     ("A hard question", [("you", "Turn", "You turn it up to 'deep'."), ("chat", "Measure", "The model may write three thousand tokens of thought."), ("clock", "Watch", "After the time limit it is asked to answer with what it has."),
                                          ("model", "Answer", "The answer follows the thought.")])],
                    [("hand", "Your hand"), ("keep", "What is kept"), ("ask", "What is asked")]),
        draw.graph("Does the panel share the window?", "When it stands beside a page, and when over it.",
                   [("o", "You open it", "The tab at the edge, or Ctrl+M.", "start"), ("d", "Docked?", "The button beside Close.", "decision"), ("r", "560 pixels left?", "For the page beside it.", "decision"), ("b", "Beside the page", "The page moves over.", "end"),
                    ("f", "Over the page", "Frosted glass; Escape closes it.", "end")],
                   [("o", "d"), ("d", "r", "yes"), ("d", "f", "no"), ("r", "b", "yes"), ("r", "f", "no")]),
        draw.chart("bar", "How long a model may think", "The most tokens of thought at each position of the knob.", ["At once", "Brief", "Careful", "Deep"], [("Tokens", [0, 256, 1024, 3072])], unit="tokens", source="llm/thinking.py; at once: 96 where a model cannot be told not to think"),
        draw.versus("What is in sight", "The same window before and after.", ["0.74", "0.75"],
                    [("Name of the model", "The whole file name", "Qwen3.8 27B, IQ2"), ("The panel", "Over the page, one width", "Over or beside, any width"), ("First in the panel", "The dial", "Usage and temperatures"),
                     ("The knobs at rest", "One, with its name", "Two, with a sign"), ("Shades of text", "Nearly white, then grey", "Five, by rank")]),
    ),
)
