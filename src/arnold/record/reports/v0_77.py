"""0.77: a page with everything the visual engine can draw, and a working order that follows what goes wrong."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.77",
    short="A new page, the Library, shows everything I can draw: 113 kinds of picture and 55 live labs, each with a small real example. One click puts an example on the stage. In the same version, what goes wrong in real conversations began to decide what is worked on next.",
    deep="The Library page shows 168 cards: one for each of the 113 types in the visual catalogue and one for each of the 55 live labs. Twelve shelves sort them by what they are for: comparing, change over time, parts of a whole, spread, relations, flows, maps, sheets, maths, 3D, simulations and labs. "
         "The search looks through names, uses and the other names a chart goes by, in English and Portuguese.\n"
         "The picture on a card is a miniature drawn from the example's own data, once for each size. A click checks the example like any visual and puts it on the stage, where it moves and answers the pointer. 'Ask for one' writes the beginning of a question into the chat, in words that lead to exactly this type.\n"
         "The examples stand in one file that a script writes. Whoever adds a type without a shelf and an example breaks a test. "
         "Beside this, the people who build me now begin each session with a count of what went wrong in recent conversations; that count orders the list of what is improved next.",
    before="Asked what I can draw, I showed four examples and a mind map of kinds. The other types could only be found by knowing their names.",
    why="The owner asked for a library of all graph, sheet and diagram types I know, and for a routine that finds recurring limitations and moves them up the list.",
    cost="The examples add about a hundred kilobytes, and the rail has one more button. The descriptions are in English only. The examples are fixed: the library shows that a type exists, not that a model always fills it in well.",
    checked="A test draws and validates every one of the 168 examples and checks that the offered question names the right chart. The page was looked at in a normal and in the smallest window. "
            "Opening it took 23 milliseconds, measured offscreen. Nobody has used it in the real window yet, and no model has answered the offered questions.",
    files=("src/arnold/visual/library.py", "src/arnold/ui/library_page.py", "scripts/build_visual_library.py", "scripts/recent_limits.py", "docs/PRIORITIES.md"),
    see=("part.visual", "version.0.74"),
    words="library gallery examples all charts diagrams what can you draw types shelves biblioteca galeria exemplos todos os gráficos diagramas o que você desenha tipos",
    draw=(
        draw.system("From the shelf to the stage", "What happens when you pick a card.",
                    [("you", "You", "Look for a form that suits your data.", "person", "page"), ("shelf", "Shelves and search", "Twelve shelves, names in two languages.", "filter", "page"), ("card", "Card", "A miniature and what it is good for.", "image", "page"),
                     ("file", "Examples", "One valid example for each type.", "database", "keep"), ("check", "Check", "The same check every visual passes.", "lock", "keep"), ("stage", "Stage", "The example, alive.", "chart", "show"),
                     ("chat", "Chat", "The start of your own question.", "document", "show")],
                    [("you", "shelf", "look"), ("shelf", "card", "found"), ("card", "file", "opened"), ("file", "check", "example"), ("check", "stage", "visual"), ("card", "chat", "ask for one")],
                    [("Try an example", [("shelf", "Narrow", "You choose a shelf or type what it should show."), ("card", "Pick", "The card shows a small picture and says what the form is good for."), ("check", "Check", "The example is checked like any other visual."),
                                         ("stage", "Play", "It opens on the stage, and you can point at it and move it.")]),
                     ("Ask for your own", [("shelf", "Look", "You look through the shelves for a form that suits your subject."), ("card", "Ask", "You press ask for one in the corner of the card."), ("chat", "Fill in", "The question is begun in the chat; you add your subject.")])],
                    [("page", "The page"), ("keep", "What is kept"), ("show", "Where it leads")]),
        draw.chart("bar_horizontal", "What stands on the shelves", "168 kinds of visual.", ["Live labs", "Comparing", "Parts of a whole", "Over time", "Spread", "Relations", "Diagrams and flows", "3D and space", "Simulations", "Maths and logic", "Maps", "Sheets and figures"],
                   [("Kinds", [55, 22, 18, 17, 11, 9, 9, 8, 8, 5, 3, 3])], source="counted in visual/library.py"),
        draw.graph("How the next work is chosen", "A round that begins with every session.", [("c", "Conversations", "What really happened."), ("n", "Count", "Slow, stopped, failed, asked twice."), ("l", "List", "Seen times weight, the most first."), ("w", "Work", "The top of the list, after the owner's wish."), ("v", "Version", "Built, then seen in real use.")],
                   [("c", "n"), ("n", "l"), ("l", "w"), ("w", "v"), ("v", "c")], layout="cycle"),
    ),
)
