"""0.93: the chat and the chain of thought keep all of their content when they are made narrow."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.93",
    short="When you dragged the edge of my chat or my chain of thought to make it narrow, their content did not follow: it stayed as wide as before, and its end was cut off. Now both panels are always as wide as their edge says, also while you hold it. "
          "And a long model name can no longer push every message out of the chat.",
    deep="There were two faults that looked like one.\n"
         "The first: a panel that slides open should not break its lines anew at every step, so it gets its final width at once and is only uncovered. While you dragged the edge I did the same, with the width from before. The chat put itself right when you let go. The chain of thought did not, and stayed cut until you closed it.\n"
         "The second came and went, which made it look random. Under each reply stands who wrote it, and some models have very long names. That line could not get shorter, so the whole column grew to its width, and everything right-aligned, your own messages above all, lay past the edge. It happened only when a model with a long name had answered.",
    before="Reproduced with 0.92: dragged to 330, the chain of thought was 480 wide, with 150 of it hidden on the left. With one long name the column of the chat was 425 wide in a view of 262.",
    why="My owner sent me pictures of both. Words that are there and cannot be read are worse than words that are missing.",
    cost="The lines break anew while you drag the edge, so there is a little more to compute in that moment. Below 301 the chat still slides away, because that is how it is closed by hand.",
    checked="Four checks were written first, and all four failed on 0.92. They drag both panels to their smallest width with a long name, a table, code, a formula and a map in them, and look for anything past an edge. I also looked at pictures of both. Not yet seen in the running app.",
    files=("src/arnold/ui/layout_host.py", "src/arnold/ui/thought_panel.py", "src/arnold/ui/widgets.py", "src/arnold/ui/chat_page.py", "tests/test_narrow_panels.py"),
    see=("part.window", "part.chat", "part.mind-view"),
    words="cut chopped narrow width panel chat chain of thought resize edge long name cortado estreito largura painel redimensionar borda nome longo",
    draw=(
        draw.system("What happens when you drag an edge", "The panel now asks the edge, not its memory.",
                    [("hand", "Your hand", "Holds the edge and moves it.", "person"), ("edge", "The edge", "Where the panel ends right now.", "layers", "now"), ("memory", "The kept width", "How wide you left it last time.", "database", "old"),
                     ("panel", "The panel", "Chat or chain of thought.", "screen", "now"), ("words", "Its content", "Text, tables, code, maps.", "document", "now")],
                    [("hand", "edge", "moves"), ("edge", "panel", "its width"), ("memory", "panel", "when it opens"), ("panel", "words", "break to fit"), ("edge", "memory", "when you let go")],
                    [("Dragging it", [("hand", "Take", "You take the edge and make the panel narrower."), ("edge", "Follow", "The edge is under your hand at every moment."), ("panel", "Fit", "The panel is exactly as wide as the edge says."), ("words", "Break", "The lines break to the new width, and nothing is hidden.")]),
                     ("Letting go", [("hand", "Let go", "You are content with the width."), ("edge", "Rest", "The edge stays where it is."), ("memory", "Keep", "This width is kept for the next time.")]),
                     ("Opening it", [("memory", "Remember", "The width from last time."), ("panel", "Slide", "The panel has that width from the start and is only uncovered."), ("words", "Stay", "So no line breaks anew while it slides.")])],
                    [("now", "This moment"), ("old", "What was kept")]),
        draw.chart("bar_grouped", "Wider than it could be seen", "How wide the content was, and how much room there was, in the two cases I could reproduce.", ["Chain of thought", "Chat with a long name"],
                   [("Room", [330, 262]), ("Content in 0.92", [480, 425]), ("Content in 0.93", [330, 262])], x="Panel", y="Pixels", source="Measured in Arnold's own window, off the screen, December 2026."),
        draw.graph("Why it looked random", "One long line was enough.", [("a", "A reply arrives", "Under it stands which model wrote it.", "start"), ("b", "Is the name long?", "Longer than the chat is wide.", "decision"), ("c", "All is well", "Everything fits.", "end"), ("d", "Can the line get shorter?", "Until 0.92 it could not.", "decision"),
                                                                             ("e", "The column grows", "And your messages lie past the edge.", "end"), ("f", "The name ends in dots", "The whole name is a hover away.", "end")],
                   [("a", "b"), ("b", "c", "no"), ("b", "d", "yes"), ("d", "e", "before"), ("d", "f", "now")]),
        draw.versus("A narrow panel", "What you see, before and now.", ["Until 0.92", "Since 0.93"],
                    [("While you drag it", "The end is cut off", "The lines break anew"), ("After letting go: chat", "Whole again", "Whole"), ("After letting go: thoughts", "Cut until reopened", "Whole"), ("A long model name", "Cuts every message", "Ends in dots"), ("One wide thing on a page", "Cuts all around it", "Is alone with it")]),
    ),
)
