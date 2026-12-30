"""0.99: the owner's notes are drawn only when the drawing is about the owner."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.99",
    short="Asked for a photograph of a film director, I drew my owner's own school years and called them the director's. "
          "Now I first ask whose subject a message is about, and what stands in your notes is never the answer about somebody else.",
    deep="A \"me\" is not always about you. \"You forgot to show me the photo I asked for\" has two such words, and both only speak about our talk. I now take these out first. What is left tells me whether the subject is yours, somebody else's or nobody's.\n"
         "The deeper fault was in my drawing engine. It knew two things only: a question and an answer. Your notes were handed in as the answer. So the question was a director's name, the answer was your studies, and it drew just that. "
         "Its own check found nothing wrong, since every date stood in the answer.\n"
         "Now your notes have a place of their own, with a label that says about whom they are. A note that merely mentions a name is not drawn at all.\n"
         "A chart from your notes says \"From your notes\". If some values are not there, it says how many.\n"
         "While looking, I found a second fault. A demanding visual may go to an online model, if you named one. Words from your notes could have gone with it, although you had not shared them. That is closed.",
    before="Any \"I\" or \"me\" made a question one about my owner. The word photo also matched a line that begins with Photography. The notes then took the place of my last reply, without a label. "
           "\"Draw the career of Marie Curie, as I asked you\" would have brought my owner's jobs.",
    why="My owner complained that a photograph had not come. The complaint itself brought up their own notes, under another person's name. They asked for my theories, a second look at how I am built, and fixes that are compared.",
    cost="The words that only speak to me are a list, in English and Portuguese. A turn of phrase that is not on it can still mislead me. The second gate is there for that. "
         "A question about you and somebody else at once is no longer looked up on the web by itself.",
    checked="41 new checks; the first twelve all failed before. I compared the fixes one by one on 29 messages: 12 right before, 23 and 16 with single fixes, 29 with all. On 24 fresh ones it was 10 before and 22 after, and no note was given wrongly. "
            "The real sentence brought five passages before and none now. No real model has drawn with the new wording yet.",
    files=("src/arnold/knowledge/whose.py", "src/arnold/knowledge/recall.py", "src/arnold/knowledge/turn.py", "src/arnold/visual/composer.py", "src/arnold/visual/desk.py", "src/arnold/visual/grounding.py", "src/arnold/visual/planner.py", "src/arnold/chat.py", "tests/test_whose_notes.py"),
    see=("part.knowledge",),
    words="notes whose owner me my about somebody else drawing answer question source privacy online complaint photo education career notas minhas dele dela desenho fonte privacidade",
    draw=(
        draw.system("Whose is it?", "What happens to your notes before something is drawn.",
                    [("msg", "Your message", "A wish or a complaint.", "person"), ("talk", "Take the talk out", "\"As I asked you\" goes.", "filter", "new"), ("whose", "Whose subject?", "Yours, theirs, nobody's.", "idea", "new"), ("notes", "Your notes", "On your disk.", "database"),
                     ("gate", "Only a mention?", "Then it is left out.", "filter", "new"), ("draw", "The drawing", "Notes under their own label.", "chart"), ("know", "Without notes", "What a model or the web knows.", "globe")],
                    [("msg", "talk"), ("talk", "whose"), ("whose", "notes", "yours"), ("whose", "know", "not yours"), ("notes", "gate"), ("gate", "draw", "about you"), ("gate", "know", "a mention"), ("know", "draw")],
                    [("My career", [("msg", "You say", "You say: draw my career, as I asked you."), ("talk", "Read", "As I asked you is taken out. My career is left."), ("whose", "Decide", "It is yours."), ("notes", "Find", "Your note on your jobs is found."), ("gate", "Check", "It is about you, not a mention."), ("draw", "Draw", "The source line says: from your notes.")]),
                     ("Her career", [("msg", "You say", "You say: draw the career of Marie Curie, as I asked you."), ("talk", "Read", "The same words are taken out."), ("whose", "Decide", "The career is Marie Curie's."), ("know", "Look elsewhere", "Your notes stay closed."), ("draw", "Draw", "The drawing is about her.")])],
                    [("new", "New in 0.99")]),
        draw.versus("One wrong drawing, five faults", "What went wrong, and what stands there now.", ["Until 0.98", "Since 0.99"],
                    [("\"As I asked you\"", "A question about you", "Only talk"), ("The word \"photo\"", "A name in a note", "An ordinary word"), ("Your notes", "Handed in as the answer", "Labelled as yours"), ("The last reply", "Pushed aside", "Kept beside them"), ("The source line", "The model's knowledge", "From your notes")]),
        draw.bars("One fix was not enough", "How many of 29 messages were handled right.", [("0.98", 12), ("Second gate only", 16), ("Whose only", 23), ("Whose and names", 27), ("All three", 29)], "of 29"),
        draw.graph("May it leave this computer?", "Asked before an online model draws something demanding.", [("a", "A visual", "A hard one.", "start"), ("b", "Is one named?", "An online model for this.", "decision"), ("c", "Made of notes?", "This reply or the last.", "decision"), ("d", "Shared by you?", "Both switches.", "decision"), ("e", "Drawn here", "Nothing leaves.", "end"), ("f", "Drawn online", "You allowed it.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "e", "no"), ("c", "d", "yes"), ("c", "f", "no"), ("d", "f", "yes"), ("d", "e", "no")]),
    ),
)
