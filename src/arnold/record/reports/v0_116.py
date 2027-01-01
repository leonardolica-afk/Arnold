"""0.116: what the owner corrects is corrected, and Arnold keeps notes of its own."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.116",
    short="When you correct something, I now keep the new answer and drop the old one, and if your own notes still say the old, I ask whether to change them. "
          "And I have notes of my own in our library: a folder with what I know about you, one line a fact, each with its day. Change a line there, take one out or add one, and my memory follows. "
          "On the map I no longer stand alone.",
    deep="core/slots.py knows facts that have one answer: a favourite drink, a home, a name. It reads them in any order of words, with a slip of the fingers, in English and Portuguese, and hears when something is taken back (\u201cI lied\u201d, \u201cI changed my mind\u201d). "
         "core/learn.py then lets the new answer take the old one's place. What you changed your mind about is kept as \u201cbefore\u201d; what was never true is not.\n"
         "knowledge/mend.py looks for lines in your notes that still give the old answer. The reply ends with one question, and your yes, in words or with the button, changes all of them; the versions before are kept.\n"
         "knowledge/own.py writes my memory as notes in the folder Arnold: a front page, six subjects and what is still open. Code writes them, never a model, about a second after something changed. Each line ends in a hidden mark with its number in the memory, so that I know it again when you reword it. "
         "I read your changes after 12 quiet seconds.\n"
         "Some things must never happen. A note deleted as a whole is written again, because a synchroniser can lose a file. Notes from another computer's memory are learned, never counted as taken out. Your own text in them stays.",
    before="A favourite was learned only when a sentence began with it, and a fact never replaced an older one. After a correction I said \u201cgot it\u201d, and the old answer stayed. What I knew could be seen on the Memory page only. On the map I was a dot without a line, because I had written no note.",
    why="My owner corrected a favourite and asked in another chat whether I knew it now. I did not. They asked for knowledge that I can create by myself, in the library, and gave the rule: no permission needed in my own folder, always in theirs.",
    cost="The same thing stands in two places. The memory is the truth, and the notes follow. A new fact that belongs to none of your notes is no longer suggested for them; it is offered as a new note only when it came up again and again. "
         "Corrections are heard by code for facts with one answer. \u201cI like tea\u201d has none, so a second taste stands beside the first. An old answer in the other language is not found in your notes.",
    checked="Tests for learning, replacing and mending, and for both directions between notes and memory: a line changed, taken out, added, half typed, a note deleted or emptied, a second computer, a password. Pictures of the map, a note and the review page. "
            "The real models with an invented person: a correction told in the middle of a talk was kept, the line in the person's note was changed after a yes, and the next question got the right answer. That run also showed two faults, which were mended. Nobody has used it in the real window yet.",
    files=("src/arnold/knowledge/own.py", "src/arnold/core/slots.py", "src/arnold/knowledge/mend.py", "src/arnold/core/learn.py", "tests/test_own_notes.py", "tests/test_corrections.py"),
    see=("part.knowledge", "part.memory", "decision.only-your-words", "chapter.own"),
    words="own notes folder arnold favorites favourite correct correction lied changed my mind replace memory library map isolated dot permission notas pr\u00f3prias corrigir mentira favorito mem\u00f3ria biblioteca mapa",
    draw=(
        draw.system("How a fact becomes a note", "From your words to a line you can correct.",
                    [("say", "Your message", "Something about you.", "text"), ("learn", "Learning", "Finds the fact, and what it replaces.", "filter"), ("mem", "Memory", "The truth: who said what, and when.", "database"),
                     ("own", "My notes", "Folder Arnold, one line a fact.", "document", "new"), ("yours", "Your notes", "Changed only after your yes.", "document"), ("ask", "One question", "Shall I change it there too?", "person", "new")],
                    [("say", "learn"), ("learn", "mem"), ("mem", "own", "a second later"), ("own", "mem", "your changes"), ("learn", "ask", "still says the old"), ("ask", "yours", "yes")],
                    [("You correct something", [("say", "Correct", "You say that it was a lie, and what is true."), ("learn", "Replace", "I hear that something is taken back, and find the old answer."), ("mem", "Keep", "The new answer takes the old one's place."), ("own", "Write", "A second later the line in my notes says the new."), ("ask", "Ask", "If a note of yours still says the old, I ask once."), ("yours", "Change", "After your yes the line is changed, and the version before is kept.")]),
                     ("You edit my note", [("own", "Edit", "You change a line in my folder, in any program."), ("mem", "Follow", "After twelve quiet seconds my memory says the same."), ("learn", "Use", "From the next message on I go by your words.")])],
                    [("new", "New in 0.116")]),
        draw.versus("After a correction", "The same sentence, before and now.", ["0.115", "0.116"],
                    [("The reply", "Got it", "Got it"), ("The new answer", "Not kept", "Kept, with its day"), ("The old answer", "Still believed", "Replaced"), ("A note of yours with it", "Stays wrong", "I ask, then change it"), ("Asked in another chat", "The old answer", "The new answer")]),
        draw.graph("What happens to a line of mine", "What I do when I find a note of mine changed.",
                   [("n", "A note of mine changed", "By you, or by another program.", "start"), ("w", "Is the whole note gone?", "A synchroniser can lose a file.", "decision"), ("again", "Write it again", "Nothing is forgotten."), ("b", "From another computer?", "Its numbers are not mine.", "decision"), ("l", "Learn its lines", "Nothing counts as taken out."), ("c", "Changed, out or new", "Line by line."), ("m", "My memory follows", "And I tell you what changed.", "end")],
                   [("n", "w"), ("w", "again", "yes"), ("w", "b", "no"), ("b", "l", "yes"), ("b", "c", "no"), ("c", "m"), ("l", "m")]),
        draw.versus("Where may I write?", "The rule my owner gave.", ["My folder", "Your notes"],
                    [("By myself", "Yes", "Never"), ("After your yes", "Not needed", "Yes"), ("A new note", "When a subject begins", "Offered, then a yes"), ("Your text in it", "Stays as it is", "Stays as it is")]),
    ),
)
