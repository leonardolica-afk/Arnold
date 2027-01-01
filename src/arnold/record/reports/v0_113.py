"""0.113: more places for pictures. Commons, Openverse and, with leave, any website, after Wikipedia."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.113",
    short="When Wikipedia has no picture, or does not answer, I look further: in Wikimedia Commons and in Openverse, two free collections that name the author and the licence. Under Settings you can keep me to Wikipedia and Commons, or let me go to any website. "
          "Say \u201cshow me another one\u201d, or click it, and you get a different picture of the same thing.",
    deep="visual/sources.find asks one place after the other and stops at the first that has something: Commons, Openverse, and last the pages that the web search finds. An article says what its picture shows. Here only a title speaks, so every word you asked for has to stand in it, "
         "and the grave, the street or the signature of somebody is not that person. The title that says least beside your words comes first.\n"
         "The reply names the place and the title and says that I have not seen what is in the picture. The author and the licence stand under it.\n"
         "Each file is taken from the place's own computer only. Openverse hands out small copies, so the sites behind it never hear of you. On any website the address must be public and encrypted, shops with watermarks are left out, and the file has to be a photograph and is made anew here.\n"
         "A place that asks me to slow down is left alone for a quarter of an hour. All of them together get 25 seconds.\n"
         "photos._ANOTHER understands \u201canother one\u201d right after a picture; what was shown in this chat does not come again.",
    before="Wikipedia was the only place. A thing without an article of its own (\u201ca red panda cub\u201d, \u201can old blue door\u201d) had no picture, and when Wikipedia was busy there was none at all. \u201cShow me another picture\u201d was no wish I knew.",
    why="My owner said that I seem to have many limits with pictures from the web. 0.112 mended how I read a wish; this is the other half. They chose the free collections as the rule, and asked for the other two ways as a setting.",
    cost="A title can mislead. Asked for a steam train in snow, I found a fine one, carved out of snow. That is why I call such a picture a guess. Any website finds more, but nobody has checked those pages, and I cannot tell whose picture it is. "
         "What you look for now goes to Commons and Openverse too, without your name or anything else about you. For \u201cshow me X\u201d without the word picture I still ask Wikipedia first whether X can be seen.",
    checked="Tests with stand-ins for every place, among them attacks: pages that point into the home network, files that are no pictures, titles that give orders. Live: a red panda cub, an old blue door and a steam train came from Commons. Openverse refused every time that day (too many requests), so it has only been seen with a stand-in. "
            "One live look at any website brought a shop's picture with a watermark; such shops are left out since, and the look after that found nothing. Nobody has used it in the real window yet.",
    files=("src/arnold/visual/sources.py", "src/arnold/visual/finder.py", "src/arnold/visual/photos.py", "src/arnold/core/websearch.py", "tests/test_picture_sources.py"),
    see=("part.visual", "decision.pages-are-strangers", "chapter.show"),
    words="picture photo source commons openverse website licence author copyright another one settings more pictures foto imagem fonte outra licen\u00e7a autor",
    draw=(
        draw.system("One place after the other", "I stop at the first that has the picture.",
                    [("say", "Show me a picture", "What it should show.", "text"), ("wiki", "Wikipedia", "An article says what its picture is.", "globe"), ("com", "Wikimedia Commons", "Free pictures with author and licence.", "image", "new"),
                     ("open", "Openverse", "Free pictures of many sites.", "image", "new"), ("any", "Any website", "Only if you allow it.", "lens", "new"), ("check", "Is the title right?", "Every word, and no grave or street.", "filter", "new"), ("show", "The picture", "With its source under it.", "screen")],
                    [("say", "wiki"), ("wiki", "com", "none"), ("com", "open", "none"), ("open", "any", "none"), ("com", "check"), ("open", "check"), ("any", "check"), ("wiki", "show"), ("check", "show")],
                    [("No article", [("say", "Ask", "Show me a picture of a red panda cub."), ("wiki", "Wikipedia", "There is an article on the red panda, and none on its cub."), ("com", "Commons", "Many people have put their photographs here, free to use."), ("check", "Check", "Red, panda and cub all stand in the title."), ("show", "Show", "I show it, and say whose it is and that I chose it by its title.")]),
                     ("Wikipedia is busy", [("say", "Ask", "Show me a picture of a lighthouse."), ("wiki", "Busy", "Wikipedia does not answer just now."), ("com", "Busy too", "It belongs to the same house, so it may be busy as well."), ("open", "Openverse", "This one is somebody else's, and it answers."), ("check", "Check", "The title says lighthouse and little else."), ("show", "Show", "So you still get your picture.")])],
                    [("new", "New in 0.113")]),
        draw.versus("The three choices", "Under Settings, Voice & appearance.", ["Commons only", "Free collections", "Any website"],
                    [("Places", "Wikipedia, Commons", "And Openverse", "And the pages a search finds"), ("Finds", "Least", "More", "Most"), ("Whose is it?", "Always named", "Always named", "Only the website"), ("May be copied", "Yes, with the name", "As its licence says", "Not known"), ("Who hears of it", "Wikimedia", "And Openverse", "And websites nobody checked")]),
        draw.graph("Is this the one?", "What a title has to pass.", [("a", "A title", "As its author wrote it.", "start"), ("b", "Every word in it?", "The spelling counts.", "decision"), ("c", "Grave, street, stamp?", "Of the name, not the one who bears it.", "decision"), ("d", "Left out", "The next one is read.", "end"), ("e", "Shown", "Shortest title first.", "end")],
                   [("a", "b"), ("b", "d", "no"), ("b", "c", "yes"), ("c", "d", "yes"), ("c", "e", "no")]),
    ),
)
