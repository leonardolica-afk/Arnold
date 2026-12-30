"""0.90: the history told up to today, versions as summaries, and the rule that keeps it so."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.90",
    short="My history is whole again. The Updates page now opens on the newest version, with a short summary, an explanation in depth and every single change, and its pictures right below. The story, which had stopped at 0.67, is told up to today. "
          "And there is a rule: from now on a version is not finished before all of that is written.",
    deep="A version on the Updates page has three views: Summary, In depth, All changes. The pictures stand right under the words, and \u201cShow me how it works\u201d puts the first one on the stage, where it walks through its steps. Versions are the first shelf now, the story is the second. Both of my minds begin with the summary when you ask what changed.\n"
         "The story has eight new chapters, from 0.69 to today. A line of time holds sixteen events, so older chapters share one there (story.AGES). 0.68 and 0.69 got the reports they never had, from the checkpoints and commits of their days, and twenty versions got a summary.\n"
         "The rule stands in one place, record/complete.py: release notes with their sections, a name, a summary of 120 to 520 letters, an explanation, what there was before, why, the cost, the evidence, the files, three pictures of my own or more with a walk through the first, and a word in the story. "
         "Two things ask it. The tests ask it for every version since 0.68. A hook of the development tool asks it before a commit: when something of me changed, the version must be a new one and its entry complete, or the commit waits and says what is missing.",
    before="Updates opened on the story, and its newest chapter was 0.67. The reports of twenty later versions were there, one shelf further, where nobody looked first. A version showed its list of changes and no summary. The rule asked for a report, but not for the story.",
    why="My owner opened the page and found nothing after 0.67. They asked for the missing history, and for a rule that keeps it complete.",
    cost="Finishing a version takes a summary and a sentence of story more. The hook looks at every command of the development tool for about a sixth of a second. It holds back only commits made with that tool; a commit made by hand is caught by the tests later. Versions 0.01 to 0.67 keep their changes and chapters, but have no summary and no report.",
    checked="Tests written first. They cover the three views, the whole story on one line, what the rule finds missing, which commands the hook takes for a commit and when it holds one back. The hook was tried on a commit that should wait. Every new picture and the page at two window sizes were looked at, offscreen. "
            "Nobody has seen the page in the running app yet, and no real model has told a chapter.",
    files=("src/arnold/record/complete.py", "src/arnold/record/story.py", "src/arnold/ui/updates_page.py", "scripts/check_version_entry.py", "tests/test_reports.py"),
    see=("part.record", "decision.own-record", "decision.knows-itself"),
    words="history updates page summary in depth all changes chapters rule hook story complete história atualizações resumo capítulos regra",
    draw=(
        draw.system("When a version is finished", "Nothing leaves the workshop before it is told.",
                    [("change", "A change", "Something about me is new, and tested.", "code"), ("words", "The words", "Every change, a summary, and how it works.", "document", "entry"),
                     ("pictures", "The pictures", "Three or more, made for this version.", "chart", "entry"), ("story", "The story", "Its sentence in a chapter.", "clock", "entry"), ("rule", "The rule", "Is all of it there?", "lock", "gate"), ("page", "Updates", "It opens on the newest version.", "screen", "gate")],
                    [("change", "words"), ("change", "pictures"), ("change", "story"), ("words", "rule"), ("pictures", "rule"), ("story", "rule"), ("rule", "page", "complete"), ("rule", "change", "something missing", "back")],
                    [("A finished version", [("change", "Build", "A change is made and tested."), ("words", "Write", "Every single change is listed, then summed up in a few sentences and explained in depth."), ("pictures", "Draw", "Pictures show how it works."), ("story", "Tell", "My story gets its next sentence."),
                                             ("rule", "Check", "Everything is there, so the version may go."), ("page", "Open", "You find it first when you open Updates.")]),
                     ("A hurried one", [("change", "Build", "A change is made, and someone is in a hurry."), ("rule", "Stop", "The summary and the story are missing."), ("change", "Go back", "The commit waits until they are written.")])],
                    [("entry", "Its entry"), ("gate", "The gate")]),
        draw.versus("The Updates page, before and now", "What you meet when you open it.", ["Until 0.89", "Since 0.90"],
                    [("It opens on", "The story, at 0.67", "The newest version"), ("The story ends at", "0.67", "Today"), ("First words of a version", "Its list of changes", "A summary"), ("Its pictures", "Below the reasons", "Right under the words"), ("Its first picture", "One small card", "A button plays it on the stage")]),
        draw.numbers("What was written afterwards", "Counted in the record.", [("New chapters", 8, "", "From 0.69 to today."), ("Versions with a new summary", 22, "", "0.68 to 0.89; this one brings its own."), ("Reports written late", 2, "", "0.68 and 0.69, from the notes of their days.")]),
        draw.graph("May this commit go?", "What the hook asks before each command.", [("a", "A command", "Of the development tool.", "start"), ("b", "Is it a commit?", "Every other command passes.", "decision"), ("c", "Did I change?", "Tests and documents alone do not count.", "decision"), ("d", "A new version?", "A number of its own.", "decision"), ("e", "Entry complete?", "Asked of complete.py.", "decision"), ("f", "Go", "Nothing is said.", "end"), ("g", "Wait", "It says what is missing.", "end")],
                   [("a", "b"), ("b", "f", "no"), ("b", "c", "yes"), ("c", "f", "no"), ("c", "d", "yes"), ("d", "g", "no"), ("d", "e", "yes"), ("e", "f", "yes"), ("e", "g", "no")]),
    ),
)
