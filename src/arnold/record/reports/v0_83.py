"""0.83: the map beside the note, and one rule for colours."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.83",
    short="The map of your notes stands beside the open note, and what I wrote or learned looks different from what you wrote. All colours now follow one rule, so that colour-blind eyes can tell them apart too. There are five palettes and one of your own.",
    deep="The map of your notes now stands beside the note you read. Drag the line at its left to make it wider, press the square or Ctrl and G to give it the whole room, or put it away with the button in the header. In a small window it moves under the files.\n"
         "What I did looks different from what you did. A note I wrote is a small eye, whatever colours you choose. What I learned in our conversations without writing a note is a small ring that circles the note it belongs to, or my own dot where no note speaks of it. A click on a ring shows it in Memory, where you can forget it.\n"
         "The colours follow one rule. You choose a hue, how far the others spread from it, and how strong they are. Every colour is equally strong, and I work out how light each one must be, so that the two most alike of the eight are as far apart as possible, for colour-blind eyes too. "
         "A ninth group is grey and has its name. What has an order, such as how sure a note is, is one hue from dim to bright.\n"
         "The kinds of models use the same eight steps, as a breath of colour in each card. Everything on the map moves once and then rests; while it rests, nothing is drawn.",
    before="The map was a page of its own behind a tab, so you saw either the note or the map. Its colours were borrowed from the hardware panel and the kinds of models had colours picked one by one. Two groups on the map looked the same to somebody who does not see green. Notes I wrote looked like yours, and what I had learned was not on the map at all.",
    why="My owner wanted the map visible from the start, better movement, my own notes shown in another way, colours by proven rules with a menu to change them, a larger name on the Settings page, and cards that show the kind of a model.",
    cost="The map takes a third of the width in a usual window; the switch gives it back. Where a learned fact belongs is guessed from its words, more freely than when I write into a note, because nothing is written here. The palette with a single blue cannot tell eight groups apart as well as the others: there the names help. The hardware panel keeps its own nine colours.",
    checked="The distances were computed for all palettes and for the whole range of the sliders, and tests hold them. Pictures at 960, 1,300 and 1,600 pixels with an invented folder of 26 notes, in every state of the menu. Nobody has seen it with a real vault in the real window, or in motion with many hundred notes.",
    files=("src/arnold/ui/palette.py", "src/arnold/ui/knowledge_graph.py", "src/arnold/ui/map_look.py", "src/arnold/ui/knowledge_page.py", "src/arnold/knowledge/graph.py"),
    see=("part.knowledge", "part.memory", "version.0.72", "version.0.82"),
    words="map notes graph colours palette appearance colour blind presets model cards tint mapa notas cores paleta aparência daltonismo cartões",
    draw=(
        draw.system("One picture of what is known", "Your notes and what I learned meet on the map.",
                    [("notes", "Your notes", "Markdown files.", "document", "in"), ("mine", "Notes I wrote", "From our conversations.", "eye", "in"), ("facts", "What I learned", "In my memory, without a note.", "brain", "in"),
                     ("place", "Finding its note", "Which note speaks of it?", "lens", "make"), ("lay", "Placing", "Linked notes stand near.", "network", "make"), ("look", "Appearance", "Palette, meaning, size.", "gear", "make"),
                     ("map", "The map", "Dots, eyes and rings.", "globe", "out"), ("list", "The files", "The same signs.", "table", "out"), ("mem", "Memory", "Where you can forget it.", "database", "out")],
                    [("notes", "lay"), ("mine", "lay"), ("facts", "place"), ("place", "lay"), ("lay", "map"), ("look", "map", "colours", "control"), ("look", "list", "colours", "control"), ("map", "mem", "click a ring")],
                    [("A thing I learned", [("facts", "Learned", "You once told me something, and I kept it."), ("place", "Where to", "I look for the note that speaks of it."), ("map", "A ring", "It circles that note as a small ring."), ("mem", "A click", "Memory opens at it, and you can forget it.")]),
                     ("A new note", [("mine", "Written", "You said: note this."), ("lay", "A place", "It gets a place near the notes it links to; the others stay where they are."), ("map", "A ring of light", "It appears as a small eye and says so once.")])],
                    [("in", "What there is"), ("make", "How it is drawn"), ("out", "Where you see it")]),
        draw.chart("bar_grouped", "How far apart the two most alike colours are", "Below about two they look the same; from eight on two dots are told apart at a glance.", ["All colours seen", "Red not seen", "Green not seen"],
                   [("Map before", [6.5, 1.4, 0.4]), ("Model kinds before", [4.4, 4.3, 1.5]), ("Both now", [11.5, 8.6, 8.0])], source="computed: distance in OKLab times 100, colour blindness after Machado 2009"),
        draw.graph("How a colour is made", "Taste chooses three things, the rest is worked out.", [("h", "Hue", "Where the family begins.", "start"), ("s", "Spread", "How far the others step away."), ("c", "Strength", "The same for all."), ("l", "Lightness", "Tried until the most alike differ most."), ("k", "Enough contrast", "Every dot stands out from the ground."), ("e", "Eight colours", "A group keeps the one it got.", "end")],
                   [("h", "s"), ("s", "c"), ("c", "l"), ("l", "k"), ("k", "e")], layout="flow"),
        draw.versus("The signs on the map", "Who made it can be seen without a colour.", ["Sign", "A click"], [("Your note", "A dot in the colour of its group", "Opens it"), ("A note I wrote", "A small eye", "Opens it"), ("A thing I learned", "A small ring around a note", "Shows it in Memory"), ("A name without a note", "A dotted ring", "Offers to make it"), ("I myself", "An eye with rings", "Nothing")]),
    ),
)
