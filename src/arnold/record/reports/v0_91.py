"""0.91: the interface list: a chat button that covers nothing, chart colours of the house, names that stay on the page."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.91",
    short="My pages were looked at one by one, and what was in the way is gone. The round chat button rests in the margin and comes out when you reach for it. Charts use the colours I use everywhere else, chosen so that colour-blind eyes can tell them apart. "
          "Names on a timeline stay on the page, and Memory, the vault, the chat and the thought map are tidy in a small window too.",
    deep="Every page keeps a margin of 32 points. At rest 28 points of the round button show there, the rest of it stands behind the window's edge. The pointer, the Tab key or its open chat bring it out whole, and out it touches the edge, so it never slips away from the pointer.\n"
         "Charts had a palette of their own, older than the rule for colours on the map of the notes. Now they take the same eight hues. A dot may be very light or very dark, but a bar fills an area, so for charts the lightness stays in the middle. Every order and many lightnesses were tried by calculation. "
         "The best one keeps neighbours apart, and any two of the first four. Scales for \u201chow much\u201d run in the same blue. The parts in the Performance panel and the small previews take the same eight.\n"
         "On a timeline to scale, a name that would run over the right edge now stands at the left of its mark. Lists break a line between words, and inside one only when it is longer than the line. The map of a thought keeps the strip under its 2D and 3D switch free.",
    before="The button lay over lists, pictures and a number field. Charts opened with a strong blue and a strong orange. Late names on my own story's timeline were cut. In a small window an empty list broke \u201cname\u201d in two, the vault's two password fields almost touched, and the chat's box read \u201cDisabled (no \u2026\u201d.",
    why="My owner said the interface had many things to put right and asked me to find them myself. Pictures of every page at two window sizes made the list, and they said: fix them all.",
    cost="Half a button is easier to overlook than a whole one. A chart you remember in orange is sand-coloured now. Among all eight, the two most alike still need their names beside them for some colour-blind readers; charts always print the names.",
    checked="Thirteen checks were written for the list, and all thirteen failed on the version before. The button was compared with everything visible on every page at two window sizes. Twenty-four charts and timelines were drawn in the real page and looked at, offscreen, and so were the pages. "
            "One point of the list was no fault: the Home icon looked lit on other pages only because the clock stands still while the pictures are taken. Nobody has seen it in the running app yet.",
    files=("src/arnold/ui/floating_chat.py", "src/arnold/ui/palette.py", "src/arnold/visual/web/core.js", "src/arnold/visual/web/r_time.js", "src/arnold/ui/lists.py", "tests/test_interface_points.py"),
    see=("part.window", "part.visual"),
    words="interface chat button covers colours colors charts palette colour blind timeline names small window vault memory interface botão conversa cores gráficos daltônico janela pequena",
    draw=(
        draw.system("The chat button, at rest and called", "It waits in the margin and covers nothing.",
                    [("page", "The page", "Lists, pictures, buttons.", "document", "window"), ("margin", "The margin", "32 points every page leaves free.", "layers", "window"), ("button", "The button", "28 points of it show at rest.", "eye", "window"),
                     ("hand", "You", "The pointer or the Tab key.", "person", "you"), ("chat", "The small chat", "The same conversation as on Home.", "text", "window")],
                    [("page", "margin"), ("margin", "button", "room"), ("hand", "button", "reach"), ("button", "chat", "click")],
                    [("You want to talk", [("button", "Rest", "At rest, half of me looks over the edge. Nothing on the page is covered."), ("hand", "Reach", "You move the pointer to it, or press Tab."), ("button", "Come out", "The whole button slides out and stays under your pointer."), ("chat", "Talk", "A click opens the small chat, and the button stays out as long as it is open.")]),
                     ("You are reading", [("page", "Read", "You read down to the last line of the page."), ("margin", "Free", "The button stands beside it, in the margin."), ("button", "Wait", "It waits there until you want it.")])],
                    [("window", "The window"), ("you", "You")]),
        draw.chart("bar_grouped", "How far apart are the first four colours?", "The two most alike of them. From 8 on they are told apart at a distance.", ["Until 0.90", "Since 0.91"],
                   [("For most eyes", [9.8, 19.2]), ("Without red or green", [3.5, 10.4])], y="Distance", source="Calculated by ui/palette.py (OKLab distance times 100)."),
        draw.versus("The list, point by point", "What was seen, and what it is now.", ["Seen in the pictures", "Now"],
                    [("Chat button", "Lay over the page", "Rests in the margin"), ("Charts", "Strong blue and orange", "My own eight colours"), ("Timeline", "Late names cut", "Names turn to the left"), ("Memory, empty", "A word broken in two", "One whole sentence"), ("Vault", "Fields almost touch", "Room between them"), ("Thought map", "A bubble under the switch", "The strip stays free")]),
        draw.graph("Where does a name go?", "What a timeline asks for every event.", [("a", "A name", "On a timeline drawn to scale.", "start"), ("b", "Inside the bar?", "A long time has room in itself.", "decision"), ("c", "Room at the right?", "Up to the edge of the page.", "decision"), ("d", "Inside", "On the bar.", "end"), ("e", "At the right", "The usual place.", "end"), ("f", "At the left", "New: it used to be cut.", "end")],
                   [("a", "b"), ("b", "d", "yes"), ("b", "c", "no"), ("c", "e", "yes"), ("c", "f", "no")]),
    ),
)
