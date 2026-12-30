"""0.71: every version leaves a report with diagrams, from which Arnold explains it later."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.71",
    short="From here on, every version leaves a report: how the change works, what there was before, why, what it cost and how it was checked, with diagrams of its own. I explain a version from its report instead of from a line in a list. A test refuses a version without one.",
    deep="record/reports/ holds one file per version since 0.70 with a REPORT: how it works, what there was before, why, the cost, how it was checked, the files, and three to five diagrams made with draw.py. "
         "reports.every() finds the files; entries._version_entry merges each one with its lines of the changelog, so record.db, the search, the Updates page and both minds have it without another step. "
         "speak.views takes an entry's first two pictures, therefore the report's own come before the two made by anatomy.py (what the version touched, and all of me on that day).\n"
         "The skill .claude/skills/version-report tells the coding agent how to write one. tests/test_reports.py holds it to that: a version without a report, or with fewer than three valid pictures, fails the suite.",
    before="A version was only its lines in the changelog and two pictures made by a rule. The how and the why stood in notes for developers, which I do not read.",
    why="I can only explain what I have been told. Somebody who asks months later what a version did, and why, deserves more than a list of changes.",
    cost="Each version takes a little longer to finish. The 69 versions before have no report; their decisions and chapters say why things are as they are.",
    checked="Tests written first. The reports of 0.70 and 0.71 were written by following the skill, and their pictures drawn and looked at. No other session has used the skill yet, and no real model has answered from a report.",
    files=("src/arnold/record/reports/__init__.py", "src/arnold/record/entries.py", ".claude/skills/version-report/SKILL.md", "tests/test_reports.py"),
    see=("part.record",),
    words="report reports version-report diagrams presentation relatório relatórios versões",
    draw=(
        draw.system("How a version is remembered", "From a finished change to an answer months later.",
                    [("change", "A finished change", "The code, its tests, what was measured.", "code", "build"),
                     ("report", "The report", "How, why, what it cost, how it was checked, and diagrams.", "document", "build"),
                     ("guard", "The tests", "Refuse a version without a report, and pictures that are not valid.", "filter", "build"),
                     ("log", "The changelog", "What changed, in plain words.", "text", "keep"),
                     ("base", "Arnold Updates", "The database of my development, built again when an entry changes.", "database", "keep"),
                     ("page", "Updates page", "Every version to read, plainly or in depth.", "screen", "tell"),
                     ("mind", "My two minds", "Get the entry that fits the question.", "brain", "tell"),
                     ("stage", "The stage", "Shows the report's own pictures first.", "chart", "tell")],
                    [("change", "report", "facts"), ("guard", "report", "checks", "control"), ("report", "base"), ("log", "base"), ("base", "page"), ("base", "mind"), ("base", "stage", "diagrams")],
                    [("When a version is made", [("change", "Finish", "A change is ready and tested."), ("report", "Write it down", "How it works, why, and what nobody has checked yet."),
                                                 ("guard", "Check", "Without a report the tests do not pass."), ("base", "Keep", "It becomes an entry of my record.")]),
                     ("When you ask", [("mind", "Find", "I look for the version you mean, or for its subject."), ("base", "Read", "I read what was written when it was fresh."),
                                       ("stage", "Draw", "Its diagrams appear while I explain them.")])],
                    [("build", "Making it"), ("keep", "Keeping it"), ("tell", "Explaining it")]),
        draw.versus("What I know about a version", "Before and since the reports.", ["Up to 0.69", "Since 0.70"],
                    [("What changed", "Yes, in plain words", "Yes, in plain words"), ("How it works", "Only for some parts", "Yes, in depth"), ("Why, and at what cost", "Only for large decisions", "Yes"),
                     ("How it was checked", "No", "Yes, and what was not"), ("Pictures", "Two, made by a rule", "Two, and three or more drawn for it")]),
        draw.graph("What a report must pass", "A version is finished only at the end of this line.",
                   [("a", "Version number", "The changelog has a new first entry.", "start"), ("b", "Has a report?", "One file for the version.", "decision"), ("c", "Complete?", "How, before, why, cost, checked, files.", "decision"),
                    ("d", "Three pictures?", "Valid, of at least two kinds, a walk through the first.", "decision"), ("e", "Commit", "The change and its report together.", "end"), ("f", "Write on", "The tests say what is missing.")],
                   [("a", "b"), ("b", "c", "yes"), ("c", "d", "yes"), ("d", "e", "yes"), ("b", "f", "no"), ("c", "f", "no"), ("d", "f", "no")]),
    ),
)
