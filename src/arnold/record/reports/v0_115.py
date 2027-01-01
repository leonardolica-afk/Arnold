"""0.115: the handoff brought up to date after the memory and the four versions from a real conversation. Arnold itself did not change."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.115",
    short="Nothing about me changed for you in this version, only the letter to whoever works on me next. It now tells of my memory, of the repairs after our last long talk, and of what nobody has seen yet. "
          "It begins with five things to check when you have used me for a while.",
    deep="HANDOFF.md says where the work stands, how each part was checked and what comes next. Its oldest parts still spoke of a memory with two steps out of seven; all seven are built since 0.107.\n"
         "New is section 3.0: five things to ask me, what I should do then, and the file to open if I do not. Then come four faults that were seen and not mended. The first is that some of my replies open by correcting my own first guess.\n"
         "Section 3.1 has the waiting time for the first word, by version, from my own log. The section on work while nobody is there is marked as permanent and was carried over word for word.",
    before="The version number at the top was right, and much below it was eleven versions old: the steps of the memory, the first message for the next session, the list of what comes next.",
    why="My owner asked for it, together with sending the work to the shared copy, where the last eighteen versions were missing. A letter that is half old is worse than a short one, because nobody can tell which half.",
    cost="I did not change. The waiting times come from few replies to different questions, so they show a direction and prove nothing.",
    checked="The facts were read again from the history of the code, the checkpoints, the priorities and the log of my speed. That the permanent section is unchanged was compared by a program. The full test suite ran. Nobody has used 0.111 to 0.114 in the real window yet.",
    files=("HANDOFF.md", "docs/STATUS.md", "docs/PRIORITIES.md"),
    see=("decision.reported-is-not-verified", "part.record", "chapter.show"),
    words="handoff letter next session push open checks slow first word entrega carta pr\u00f3xima sess\u00e3o",
    draw=(
        draw.system("From one pair of hands to the next", "The letter is made from what can be looked up, not from memory.",
                    [("git", "The history", "Every version, one by one.", "layers", "in"), ("stat", "Checkpoints", "What was done and how it was checked.", "document", "in"), ("log", "My speed log", "How long each first word took.", "clock", "in"),
                     ("let", "The letter", "HANDOFF.md, one page to begin with.", "text", "out"), ("next", "Who comes next", "Knows nothing of the talk before.", "person", "out"), ("talk", "A real talk", "My owner uses me.", "chart", "check")],
                    [("git", "let"), ("stat", "let"), ("log", "let"), ("let", "next"), ("next", "talk", "checks"), ("talk", "stat", "what it shows", "control")],
                    [("The letter is written", [("git", "Look up", "First the history says which versions there are."), ("stat", "Evidence", "The checkpoints say how each of them was checked."), ("log", "Measure", "My log says how long you waited."), ("let", "Write", "Only then the letter is written.")]),
                     ("It is used", [("next", "Read", "The next one reads the letter and begins."), ("talk", "Check", "Five things are looked for in a real talk."), ("stat", "Correct", "What the talk shows goes into the next checkpoint.")])],
                    [("in", "Looked up"), ("out", "Handed on"), ("check", "Proven")]),
        draw.chart("bar_grouped", "Waiting for my first word", "In the middle it got shorter. The longest waits are still too long.", ["0.96", "0.102", "0.110"], [("In the middle", [49.3, 18.1, 4.5]), ("The longest", [53.5, 49.8, 34.9])], unit="s", x="Version",
                   source="performance.jsonl: 7, 19 and 18 replies to different questions"),
        draw.versus("What to ask me next", "If I do not do it, the letter names the file to open.", ["I should", "Seen so far"],
                    [("Show me the updates", "Tell all of them, at once", "Real models, invented talk"), ("Where does a part fit in?", "Look in my record", "Real models, invented talk"), ("A picture of a red barn", "Find one, and call it a guess", "Live, once"),
                     ("The Overview", "Show the search model", "Pictures only"), ("How many layers?", "All 53 on the card", "Not yet")]),
    ),
)
