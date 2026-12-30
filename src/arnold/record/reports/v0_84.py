"""0.84: updates in sections, and a road to 1.0."""
from .. import draw, sections
from . import Report

REPORT = Report(
    version="0.84",
    short="The changes of every version are sorted into eleven sections, such as Interface, Fixes or Performance, so you can ask for the latest improvements of just one of them. A roadmap in seven stages now leads to version 1.0.",
    deep="Every change of every version now belongs to one of eleven sections, such as Interface, Visual engine or Fixes. The changelog itself is as it was; a small table beside it (record/sections.py) holds one letter for each note, so a change has exactly one section and nothing is written twice.\n"
         "Four places read this table. The Updates page tells a version section by section, and a choice above the list of versions leaves only those that changed one section. My two minds find the section when somebody asks for \u201cyour latest interface improvements\u201d, and get its newest notes, as many whole ones as fit. "
         "The diagram of the newest version has a level for the sections. And each section can draw a line of its versions, with a chart of all sections.\n"
         "The question has to be about change and about me, or about bugs; \u201chow does your interface work?\u201d and a question that names a version go the way they always went.\n"
         "The roadmap is new too: seven stages, A to G, from finishing the first phase to 1.0. It stands in docs/ROADMAP.md, among my milestones and on the shelf \u201cNext\u201d.",
    before="A version was a list of three to nine sentences in the order in which they were written. To find out what had changed in the interface since last week one had to read them all. The roadmap was a list of numbered steps from the first weeks, without online models, files, tasks or the computer in it.",
    why="My owner asked for updates in sections, in order to keep track of the whole project while several changes are made in one day, and agreed on a new order of work up to version 1.0.",
    cost="Each note has one section only, although some belong to two: a repair counts as a repair, whatever it repaired. The 251 older notes were sorted by a model that read them one by one; a sample of about forty was read again and looked right, the rest was not checked twice.",
    checked="Tests hold that every note has a section and that none gets lost, for all versions; eight ways to ask for a section and seven questions that must not be taken for one; the choice on the page; the diagrams. Nobody has asked a real model about a section yet.",
    files=("src/arnold/record/sections.py", "src/arnold/ui/updates_page.py", "src/arnold/record/speak.py", "docs/ROADMAP.md"),
    see=("part.record", "next.phase-one", "next.frontier", "next.hands", "version.0.71"),
    words="sections categories changelog updates roadmap stages interface improvements core functions seções categorias atualizações roteiro etapas",
    draw=(
        draw.system("From a change to its section", "One table, read in four places.",
                    [("note", "A change", "One sentence of the changelog.", "document", "in"), ("table", "The table", "One letter for each sentence.", "table", "in"),
                     ("page", "Updates page", "Each section under its name.", "screen", "out"), ("pick", "One section only", "The versions that changed it.", "filter", "out"), ("mind", "My two minds", "The newest notes of a section.", "brain", "out"), ("pic", "Diagrams", "A line of versions, a chart.", "network", "out")],
                    [("note", "table"), ("table", "page"), ("page", "pick"), ("table", "mind"), ("table", "pic")],
                    [("A question", [("mind", "Asked", "You ask what is new in my interface."), ("table", "Look up", "I look for the notes with that letter, the newest first."), ("pic", "Draw", "Their versions appear on one line."), ("page", "Read on", "The page has all of them, section by section.")]),
                     ("A new version", [("note", "Written", "Somebody changes me and writes down what changed."), ("table", "Sorted", "Each sentence gets its letter, or a test fails."), ("page", "Shown", "The new version stands on top, already in sections.")])],
                    [("in", "What is written"), ("out", "Who reads it")]),
        sections.chart,
        draw.timeline("My roadmap to 1.0, as agreed", "Seven stages in order. Quick and visible things first, permissions before hands.", [
            ("Stage A", "Finish phase 1", "Whole answers from APIs, a sense of time, knowing what I can do, no overthinking."), ("Stage B", "Frontier models", "Google's models tried, a router, reading pictures."), ("Stage C", "Memory and truth", "Earlier conversations, figures with their source."),
            ("Stage D", "Safe hands", "Permissions, then files and screenshots."), ("Stage E", "Always on", "A core without a window, tasks at a set time."), ("Stage F", "Autonomy", "Code in a sandbox, operating the computer."), ("Stage G", "Arnold 1.0", "Tests, speed, security, an installer.")]),
        draw.versus("Finding out what changed", "The same notes, told in another way.", ["Before", "Now"], [("One version", "A list in the order written", "Sections, each under its name"), ("\u201cWhat is new in your interface?\u201d", "Whatever a word search found", "The notes of that section, newest first"), ("All versions of one section", "Read all 83", "One choice above the list"), ("Where the work went", "Nobody knew", "A chart")]),
    ),
)
