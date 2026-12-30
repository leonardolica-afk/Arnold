"""0.97: a photograph that was asked for is the right one, or there is none."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.97",
    short="When you ask me for a photograph, I look first and speak after. You get one picture, of the right person or thing, with its name under it. "
          "If I find none, I say so and name what comes close. \"Him\" and \"it\" are whom we spoke of, and \"I see no photo\" is no longer taken for an order.",
    deep="First I read whom you mean. I leave out the words around the name, and I look up \"him\" or \"her\" in our conversation. If nobody was named, I ask you.\n"
         "Then I look for the article of that name on Wikipedia. If there is none, I try the nearest titles and forgive a few letters. The search in all texts comes last. "
         "An article counts only when its title carries every word of the name; only a place or a time, as in \"the Colosseum in Rome\", may be missing.\n"
         "Only then is something said. For a picture alone I write the sentence myself, from the title and the short description, and no model takes part. "
         "When you asked more than that, a model answers the rest, and it is told what is really there.\n"
         "I keep with the reply what I looked up and what came of it. So when you ask why a picture was wrong, I read the reason from there and do not make one up.",
    before="A model was told that photographs were being shown before I had looked for any. When the search brought nothing, nobody was told, and the log was silent too. "
           "The word \"his\" was looked up like a name, and the first three articles were shown, whatever they were about.",
    why="My owner asked for a photograph twice and got none, although I said it was there. A complaint then brought pictures of strangers. They asked for the cause, for ways to cure it, and for a test of each.",
    cost="One picture comes instead of three. A thing without an article of its own gets none, even if a picture of it exists elsewhere. I choose by the name of the article and do not see what is in the picture. "
         "A wish without a word for picture, such as \"I'd like to see him\", is not understood as one.",
    checked="I compared the ways on 104 requests, with recorded answers of the real Wikipedia: 31 were right before, 101 are now. I used the same requests to find gaps, so new ones will do less well: the last 24 gave 21 at the first try, and no wrong picture. "
            "153 checks run with a stand-in Wikipedia. My owner has not tried it in the running app yet.",
    files=("src/arnold/visual/photos.py", "src/arnold/visual/finder.py", "src/arnold/chat.py", "tests/test_photo_requests.py"),
    see=("part.eye",),
    words="photo picture photograph image wrong missing wikipedia him his her show me why strangers foto imagem figura errada faltando mostre dele dela por que",
    draw=(
        draw.system("How I find a photograph", "I look first. What I say comes last.",
                    [("ask", "Your words", "\"Show me a picture of him.\"", "person"), ("who", "Whom you mean", "The name, or a look into our talk.", "idea", "new"), ("notes", "Your notes", "A picture of yours comes first.", "document"),
                     ("wiki", "Wikipedia", "Name, near titles, then search.", "globe"), ("fit", "Does it fit?", "The title must carry the name.", "filter", "new"), ("stage", "The picture", "One, with its name.", "image"), ("say", "What I say", "Made from what was found.", "text", "new")],
                    [("ask", "who"), ("who", "notes"), ("notes", "wiki", "none there"), ("wiki", "fit"), ("fit", "stage", "yes"), ("fit", "say", "no"), ("stage", "say")],
                    [("A picture of him", [("ask", "You ask", "You ask for a picture of him."), ("who", "Whom?", "We spoke of a writer, so I take that name."), ("wiki", "Look", "Wikipedia has an article of that name."), ("fit", "Check", "Its title carries the whole name."), ("stage", "Show", "The picture of that article appears."), ("say", "Say", "Now I tell you who it is.")]),
                     ("A name nobody bears", [("ask", "You ask", "You ask for somebody I cannot find."), ("wiki", "Look", "The search brings three other people."), ("fit", "Check", "None of the titles carries the name."), ("say", "Say", "I say that I found nothing, and I show nothing.")])],
                    [("new", "New in 0.97")]),
        draw.chart("bar_grouped", "104 requests for a picture", "The same requests before and now.", ["Right", "Strangers in it", "Nothing, though there was one"],
                   [("0.96", [31, 31, 41]), ("0.97", [101, 2, 1])], x="What came", y="Requests", source="Counted with recorded answers of the real Wikipedia; one more was misread in 0.96"),
        draw.chart("bar", "Which cure helps how much", "One cure alone is not enough. 26 requests.", ["As before", "Better reading", "And our talk", "Title check only", "All together"],
                   [("Exactly right", [6, 8, 8, 11, 24])], x="What was changed", y="Requests", source="First table of 26 requests; 26 after two more corrections"),
        draw.graph("Is this an order?", "Asked before I look for anything.", [("a", "A message", "With a word for picture.", "start"), ("b", "Is it a wish?", "\"I see no photo\" is none.", "decision"), ("c", "Asked before?", "I keep every look.", "decision"), ("d", "Is there a name?", "Or somebody we spoke of.", "decision"),
                                                                       ("e", "Just talk", "Nothing is looked up.", "end"), ("f", "Look again", "For the one of before.", "end"), ("g", "Look", "For that name.", "end"), ("h", "I ask you", "Whom do you mean?", "end")],
                   [("a", "b"), ("b", "c", "no"), ("c", "f", "yes"), ("c", "e", "no"), ("b", "d", "yes"), ("d", "g", "yes"), ("d", "h", "no")]),
    ),
)
