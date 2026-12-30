"""0.68: the whole window measured on a real screen, and made lighter. Written in 0.90 from the checkpoint and the commit of the day."""
from .. import draw
from . import Report

SOURCE = "scripts/window_check.py, the whole window on a real screen, scripted model, 2026-12-28"

REPORT = Report(
    version="0.68",
    short="I was measured for the first time as a whole window on a real screen, not part by part. The map of my parts now follows the hand at about 80 pictures a second instead of 50, my eye needs a seventh of the work, and in my diagrams no line runs behind a part any more. "
          "A rare crash, when something finished at the very moment it was closed, is gone.",
    deep="scripts/window_check.py opens the whole window at 1800 by 1050 and 150 %, with a scripted model and data of its own, and counts pictures and processor time. Three habits showed up. The Overview painted its map anew for every step of a drag; now it is drawn once when the drag begins and then only moved. "
         "The eye drew its rays in every picture; now it draws them again when one has moved by a quarter of a pixel (eye/renderer.py). Kept pictures went through Qt's scaling on screens at 125 to 200 %; ui/blit.py copies them as they are.\n"
         "In diagrams, web/lanes.js looks for free lanes between the parts when the direct curve is blocked, in at most 2.4 ms. The crash came from objects that were deleted twice, by the thread that ended and by the part that closed; core/qtlife.py leaves the deleting to one of them. "
         "The hardware panel reads another of Windows' counters, because the old one only ever climbed.",
    before="Each part had been measured alone, offscreen, and looked fast. In the real window the Overview was dragged at 45 to 50 pictures a second and Home at rest took 31 to 42 % of a processor core. 1,145 links ran behind another part, counted over 173 diagrams at four sizes.",
    why="My owner saw the frosted panel lag behind while the map was moved. What is slow only in the whole window can only be found in the whole window.",
    cost="The Overview at rest still takes 23 to 33 % of a processor core in the real window. The measurement takes the screen for itself while it runs.",
    checked="Measured before and after with the same script. Every diagram was counted at four sizes: 0 links behind parts. The double deletion was provoked in processes of its own: the old way ended 16 of 16 times in an abort. 3,285 tests passed. "
            "It was not checked with a real model's answer, a real voice or a screen at another scale.",
    files=("scripts/window_check.py", "src/arnold/ui/overview_page.py", "src/arnold/ui/eye/renderer.py", "src/arnold/visual/web/lanes.js", "src/arnold/core/qtlife.py"),
    see=("part.eye", "part.overview", "part.visual", "part.governor"),
    words="smooth lag frames glass overview drag eye crash lanes links window measure fluido travando quadros vidro mapa olho travamento",
    draw=(
        draw.system("How a slow window is found", "The whole window runs, and every picture it makes is counted.",
                    [("script", "The script", "Moves the mouse and types, always the same way.", "code", "test"), ("model", "A scripted model", "Answers the same words every time.", "chip", "test"), ("window", "The whole window", "Really on the screen.", "screen", "seen"),
                     ("count", "The count", "Pictures a second and processor time.", "clock", "seen"), ("habit", "The habit", "Work that nobody sees.", "lens", "cure"), ("cure", "The cure", "Draw once, then only move.", "gear", "cure")],
                    [("script", "window"), ("model", "window"), ("window", "count"), ("count", "habit"), ("habit", "cure"), ("cure", "window", "measured again", "back")],
                    [("The map that lagged", [("script", "Drag", "The script drags the map to and fro."), ("window", "Follow", "The glass panel lies over it and has to follow."), ("count", "Count", "Only fifty pictures a second."), ("habit", "Find", "The map is painted anew at every step."), ("cure", "Change", "Paint it once, then only move it."), ("window", "Again", "Now about eighty.")]),
                     ("The eye that worked too hard", [("window", "Rest", "Nothing happens, and still a processor core is busy."), ("habit", "Find", "The eye draws rays that have not moved."), ("cure", "Change", "Draw a ray again only when it moved a quarter of a pixel.")])],
                    [("test", "The same every time"), ("seen", "What is seen"), ("cure", "What is done")]),
        draw.chart("bar_grouped", "Pictures a second in the real window", "The middle of what was measured. The screen can show 120.", ["Map dragged, panel open", "While I think", "While I write"], [("0.67", [48, 58, 90]), ("0.68", [82, 98, 110])], y="Pictures a second", source=SOURCE),
        draw.numbers("What became lighter", "Before and after, with the same script.", [("Eye, one picture", 0.8, "ms", "It took 5.3 ms before."), ("Links behind a part", 0, "", "There were 1,145, in 173 diagrams at four sizes."), ("Aborts when closing", 0, "of 16", "The old way ended in an abort every time.")], source=SOURCE),
        draw.graph("Which way does a link take?", "Straight if it can, round the parts if it must.", [("a", "A link", "From one part to another.", "start"), ("b", "Is a part in the way?", "Looked at on the direct curve.", "decision"), ("c", "A direct curve", "The shortest way."), ("d", "A free lane", "Between the rows, with round corners."), ("e", "Its word", "Kept clear of the parts and of other words.", "end")],
                   [("a", "b"), ("b", "c", "no"), ("b", "d", "yes"), ("c", "e"), ("d", "e")]),
    ),
)
