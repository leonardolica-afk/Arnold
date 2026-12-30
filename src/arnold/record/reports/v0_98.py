"""0.98: after one photograph, a name is enough for the next."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.98",
    short="After one photograph, a name is enough to get the next: \"now Fellini\", \"yes, Fellini\", \"what about Fellini?\". "
          "And when you tell me that I did not show somebody, I look for the one you name, not for the last one.",
    deep="Right after a picture I read a short message in a new way. I take away words such as \"now\", \"yes\" or \"what about\". If a name is left, I look for it like any other.\n"
         "Sometimes I cannot tell whether a word is a name, as in \"now calm\". Then I look it up without a word. I show the picture only if the article is about somebody, or about something with a name of its own. "
         "If not, your message is an ordinary one and is answered like that.\n"
         "When I found nothing and offered you names, \"yes\" takes the first of them.\n"
         "I also became stricter with replies that speak of a photograph. An older one on the stage no longer counts, unless the reply is about that one.",
    before="Each wish needed a word for picture. \"Now\" with a name went to a model, which knew the person and spoke of a picture nobody had looked for. "
           "A complaint about it was taken for a wish to draw something, and a board was made from notes.",
    why="My owner asked for three photographs in a row. Two came. The third was asked for with \"now\" and a name spelled wrong on purpose, and it did not come.",
    cost="It works right after a picture only. Two messages later a name alone is talk again. A doubtful word costs one look, about half a second, before a model begins to answer.",
    checked="43 new checks; 22 of them failed before. I replayed the messages against the real Wikipedia, and each brought the right person. The 104 requests of 0.97 came out as before. "
            "My owner has not tried this version yet.",
    files=("src/arnold/visual/photos.py", "src/arnold/visual/finder.py", "src/arnold/chat.py", "tests/test_photo_requests.py"),
    see=("part.eye",),
    words="photo picture next now another name yes what about surname misspelled complaint follow up foto imagem agora proxima nome sobrenome sim outra",
    draw=(
        draw.system("The next photograph", "What a short message means right after a picture.",
                    [("pic", "A picture", "You just asked for one.", "image"), ("msg", "A few words", "\"Now Fellini\"", "person"), ("name", "Is a name left?", "Without \"now\" and \"yes\".", "filter", "new"), ("wiki", "Wikipedia", "Mistakes are forgiven.", "globe"),
                     ("kind", "Somebody?", "Or a thing with its own name.", "idea", "new"), ("next", "The next picture", "It takes the stage.", "image"), ("talk", "Just talk", "A model answers.", "text")],
                    [("pic", "msg"), ("msg", "name"), ("name", "wiki", "yes"), ("name", "talk", "no"), ("wiki", "kind"), ("kind", "next", "yes"), ("kind", "talk", "no")],
                    [("Now Fellini", [("pic", "Before", "A photograph stands on the stage."), ("msg", "You say", "You say: now Fellini."), ("name", "Read", "Without the word now, a name is left."), ("wiki", "Look", "There is an article on a film director."), ("kind", "Check", "It is somebody."), ("next", "Show", "The picture changes.")]),
                     ("Now calm", [("msg", "You say", "You say: now calm."), ("name", "Read", "It may be a name, or not."), ("wiki", "Look", "There is an article on a state of mind."), ("kind", "Check", "That is nobody."), ("talk", "Answer", "So you get an ordinary reply.")])],
                    [("new", "New in 0.98")]),
        draw.versus("After a photograph", "The same words, before and now.", ["In 0.97", "Since 0.98"],
                    [("\"Now\" and a name", "A model answered", "The next picture"), ("\"Yes\" and a name", "The same answer again", "The picture"), ("\"You didn't show X\"", "A drawing from notes", "The picture of X"), ("\"Yes\" to an offered name", "A model answered", "That picture"), ("A surname, misspelled", "Sometimes a film", "The person")]),
        draw.graph("Who is meant?", "Asked when a message complains about a picture.", [("a", "A complaint", "Something is missing.", "start"), ("b", "Is somebody named?", "In the complaint itself.", "decision"), ("c", "The same as last?", "The one on the stage.", "decision"), ("d", "Look for the last", "Once more.", "end"), ("e", "Show it again", "It was there.", "end"), ("f", "Look for them", "The one you named.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "d", "no"), ("c", "e", "yes"), ("c", "f", "no")]),
    ),
)
