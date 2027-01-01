"""0.118: one way into the record for a question about Arnold; a calmer window; from a note to the talk behind it."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.118",
    short="When you ask for the update, where I stand or what comes next, I now answer at once from my own record, with its pictures. My small mind knows my state now too. "
          "In the Knowledge tab the open note stays lit with its links, and the day behind a line of my notes leads to the memory and the chat it came from. The window is calmer: only page names are white, and the logs moved in here.",
    deep="record/desk.py is the one way into this record. desk.asked says which of three things a message wants: what is new, where I stand, or what comes next. It knows plain words only, in English and Portuguese, and forgives one wrong letter in a longer word; a why, an opinion or a single part still goes to the models. desk.tell then puts the answer together from the release notes, the story, record/ahead.py and the pictures.\n"
         "desk.card is the same state in under a thousand letters. chat._start_opener lays it in front of the small model, with the order not to mention it in any other talk. The big model has had such a text since the beginning, and it names the work of the moment now. Both lists come from ahead.SOON. record/complete.py asks for that list to be looked at with every version, so it cannot grow old unnoticed.\n"
         "turn_prompt.came_about tells the big model how its last replies were really made, when it is asked why something was not said sooner.\n"
         "On the map (ui/knowledge_graph.py) the dot of the open note takes the place of the pointer when the pointer is gone. In ui/note_editor.py the bracket behind a line of my notes becomes a link, memory:m12; the Memory page shows the words behind a memory and opens their chat.",
    before="\u201cShow me the update\u201d, without an s, was not understood. The small mind guessed that it cannot draw, and the first word came after 24 seconds. \u201cShow me the updates\u201d began with an older version. On the map, the links of a note went out as soon as the pointer left it. Nearly every text in the window was close to white.",
    why="My owner asked me directly for the newest update and got a thin answer, then asked why, and got an invented reason. They also asked for the map to stay lit, for links from my notes to our talks, and for a window that is easier on the eyes.",
    cost="An answer from the record is the same every time and reads like release notes. Names on the map are fewer around the open note, and the other dots stand back while it is open; a click on the empty ground brings them all back. "
         "A memory that was added by hand, or changed in a note, has no talk behind it, and so no chat to open.",
    checked="Tests for each of these, among them questions that must not be taken for one about me. Pictures of the map, the notes, the logs and the visuals at several sizes. "
            "The real models were tried too: the big one gave the true reason in four of four tries. The small one used its card in seven of eight questions about itself, once it said there were no updates, and it kept the card out of other talk. Nobody has used any of it in the real window yet, and the brightness of a text can only be judged on a real screen.",
    files=("src/arnold/record/desk.py", "src/arnold/record/ahead.py", "src/arnold/ui/knowledge_graph.py", "src/arnold/ui/note_editor.py", "src/arnold/ui/memory_page.py", "tests/test_quiet_room.py"),
    see=("part.record", "decision.own-record", "part.knowledge", "part.memory", "chapter.own"),
    words="update status stage where do you stand what comes next next steps card small model map selected note open links memory chat logs rail labels icons white gray contrast text colours cores contraste est\u00e1gio pr\u00f3ximos passos atualiza\u00e7\u00e3o r\u00f3tulos",
    draw=(
        draw.system("Where I stand", "How a question about myself finds its answer.",
                    [("ask", "Your question", "About me, in plain words.", "text"), ("desk", "The desk", "New, where I stand, or next?", "filter", "new"), ("rec", "Arnold Updates", "Notes, reports, story, plans.", "database"),
                     ("say", "The answer", "At once, with its pictures.", "screen"), ("card", "The card", "The same state, very short.", "document", "new"), ("small", "Small mind", "Knows it, and keeps quiet.", "speaker"), ("big", "Big mind", "For a why, or one part.", "brain")],
                    [("ask", "desk"), ("desk", "rec", "about my state"), ("rec", "say"), ("rec", "card"), ("card", "small"), ("desk", "big", "anything else"), ("rec", "big")],
                    [("Show me the update", [("ask", "Ask", "You ask for the update."), ("desk", "Understand", "The desk sees that you want what is new."), ("rec", "Look it up", "The newest version stands in my record, with its report."), ("say", "Answer", "I tell it at once, and no model is asked.")]),
                     ("A harder question", [("ask", "Ask", "You ask why I draw the map this way."), ("desk", "Pass it on", "That is a why, so the desk leaves it."), ("rec", "Lay it beside", "What the record says about the map goes along."), ("big", "Think", "The big mind answers in its own words.")]),
                     ("The small mind", [("rec", "Every version", "A new version changes the record."), ("card", "Shorten", "The card is made from it, never by hand."), ("small", "Know", "The small mind knows where I stand, and only says so when you ask.")])],
                    [("new", "New in 0.118")]),
        draw.versus("The same questions", "What came back before, and what comes back now.", ["0.117", "0.118"],
                    [("\u201cShow me the update\u201d", "A guess, then a thin reply", "The newest version, whole"), ("First word", "After 24 seconds", "At once"), ("Nothing new since then", "Told an older version", "Tells the one that runs"), ("\u201cWhat comes next?\u201d", "From the big mind's memory", "From the plan, with a picture"), ("\u201cWhy not sooner?\u201d", "An invented reason", "How it really came about")]),
        draw.graph("From a line to the talk", "Two presses from a note to your own words.",
                   [("a", "A line in my note", "Favorite drink: cocoa.", "start"), ("b", "Its day", "Told, 2026-12-28: a link."), ("c", "The memory", "With the words it came from."), ("d", "Is there a talk?", "Not when it was added by hand.", "decision"), ("e", "The chat", "At the message itself.", "end"), ("f", "Only the memory", "You can change or remove it.", "end")],
                   [("a", "b"), ("b", "c", "press"), ("c", "d"), ("d", "e", "yes: open the chat"), ("d", "f", "no")], "flow"),
        draw.chart("bar_grouped", "How strongly text stands out", "Contrast with the near-black ground. White is left to the name of a page.", ["Page name", "Text", "Explanation", "Label", "Faint"],
                   [("0.117", [16.9, 14.2, 8.8, 5.9, 3.9]), ("0.118", [20.1, 11.5, 7.4, 5.6, 3.8])], source="ui/palette.contrast, against the ground of the window"),
    ),
)
