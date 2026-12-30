"""0.69: a handoff, and the whole test suite in a minute. Written in 0.90 from the checkpoint and the commit of the day."""
from .. import draw
from . import Report

SOURCE = "docs/STATUS.md, checkpoint of 0.69, 2026-12-28"

REPORT = Report(
    version="0.69",
    short="Nothing about me changed for you in this version, only how I am worked on. All my tests now run side by side and are done in about a minute instead of seven. And whoever works on me next finds a fresh letter: what is done, how it was checked, and what waits for my owner.",
    deep="scripts/run_tests.py collects the test files, shares them over up to 16 processes and adds up the results. Each process keeps its own log; if one crashes, the script names it and shows where its log lies, instead of losing the crash in the noise. "
         "A slow test no longer holds up all the others, only its own process.\nHANDOFF.md was written anew for the state after 0.59 to 0.68, with fixed sections: what was asked for, what is done and how each part was checked, what only a run with real models can show, known limits, dead ends, and decisions that wait. "
         "The letter before it is kept in docs/history. The README says what I can do since 0.59.",
    before="The tests ran one after another for about seven minutes, so they were run less often than they should. The handoff described 0.58, ten versions earlier.",
    why="A check that takes seven minutes gets skipped; one that takes a minute does not. And work that passes from hand to hand needs a letter that is true.",
    cost="Sixteen processes at once make the computer busy for that minute: no speed may be measured beside it. I myself did not change.",
    checked="The full suite ran with the new script: 3,285 of 3,285 passed. While the letter was written, an unmerged change was found that removes the vault's published password; it came in 0.80. Nothing since 0.59 had been seen with real models at that time.",
    files=("scripts/run_tests.py", "docs/history/HANDOFF-2026-12-27.md", "README.md"),
    see=("scope.numbers", "decision.reported-is-not-verified"),
    words="tests suite parallel handoff minute processes testes rápidos entrega processos",
    draw=(
        draw.system("Every test, in one minute", "The files are shared out, and the results come back together.",
                    [("files", "Test files", "More than a hundred.", "document", "in"), ("share", "Sharing out", "Whoever is free takes the next file.", "filter", "in"), ("one", "A process", "Runs its files, keeps a log.", "gear", "run"), ("two", "Up to 15 more", "The same, at the same time.", "layers", "run"),
                     ("sum", "The sum", "Passed, failed, crashed.", "table", "out"), ("log", "The log", "Of the one that crashed.", "lens", "out")],
                    [("files", "share"), ("share", "one"), ("share", "two"), ("one", "sum"), ("two", "sum"), ("sum", "log", "if one crashed", "control")],
                    [("All is well", [("files", "Collect", "All test files are found."), ("share", "Share", "They are handed out, one by one."), ("one", "Run", "Every process works on its own."), ("sum", "Add up", "All passed, after about a minute.")]),
                     ("One crashes", [("share", "Share", "The same as always."), ("two", "Crash", "One process dies in the middle of a test."), ("sum", "Notice", "Its files are missing from the sum."), ("log", "Show", "The log says which test it was.")])],
                    [("in", "Before"), ("run", "Side by side"), ("out", "After")]),
        draw.bars("How long the whole suite takes", "Minutes for all 3,285 tests. The figures are rounded.", [("One after another", 7), ("Up to 16 at once", 1)], unit="min", name="Minutes, about", source=SOURCE),
        draw.versus("The letter to the next one", "What the handoff says, and why it is worth a page.", ["What it says", "Why it is there"],
                    [("What was asked for", "In my owner's words", "So that nobody builds something else"), ("What is done", "Each part, and how it was checked", "Done and seen are not the same"), ("What is unproven", "All that only real models show", "Tests use stand-ins"),
                     ("Dead ends", "What was tried and failed", "So that nobody walks into them twice"), ("Decisions that wait", "Named one by one", "They belong to my owner")]),
    ),
)
