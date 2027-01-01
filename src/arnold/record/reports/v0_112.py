"""0.112: show me X. Whom a wish for a picture means, and a best guess that is called one."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.112",
    short="\u201cCan you show me Mary Shelley?\u201d brings her picture now, although nobody said the word picture. If you misspell a name I show the one that comes nearest, say that it is my guess, and put the others under it to click. "
          "And when you tell me that I struggle with pictures, I no longer take that for an order to find one.",
    deep="visual/photos.thing reads \u201cshow me X\u201d when X may be somebody or something with a photograph. Only the look can tell, so chat._see_whether asks Wikipedia before the turn begins, for six seconds at most. "
         "takes reads the short description of the article: a person with years, a city, a bridge, a species is shown; an organ, a language, a war goes on to the drawing as before. A name that one of your notes has is never sent.\n"
         "images.person_in drops \u201cThat's\u201d and \u201cHere's\u201d before a name. Without that, \u201ca picture of her\u201d looked for somebody called \u201cThat's Mary Shelley\u201d, and the right article was refused.\n"
         "finder.likeness compares two names letter by letter. When no title says what was asked for, the one that is at least 0.8 alike is shown as a guess; below that nothing is shown.\n"
         "photos._ABOUT_SHOWING knows talk about finding pictures. Such talk gets a line with what my last look really did, so that I do not invent reasons.",
    before="\u201cCan you show me X?\u201d was a wish for a drawing, and the model decided that a drawing adds nothing, after eighteen seconds. A name in my own reply was read with the word before it. A slip in a short word (\u201cMarei\u201d) was a stranger to me. \u201cYou struggle to show images from the web\u201d started a search for \u201cthe web\u201d.",
    why="My owner said that I seem to have many limits with pictures from the web. I had my own explanation: too few sources, too strict a check. Looked at closely, the right article lay there each time, and I had asked for the wrong name. So the reading came first and the sources come next. They chose: show the best, marked as a guess.",
    cost="A guess can be the wrong person, and it is on the screen before you can say so. \u201cShow me X\u201d now sends X to Wikipedia while web search is on, also when X turns out to be no thing to see. "
         "The list of what can be seen is a list of words, so something rare may be missed and is then drawn.",
    checked="64 tests of their own, with a stand-in for Wikipedia. Live, with names misspelled on purpose: four of four people found, two for sure and two as a guess. After that Wikipedia asked me to slow down, so \u201cshow me a heart\u201d and its like were seen with the stand-in only. Nobody has used it in the real window yet.",
    files=("src/arnold/visual/photos.py", "src/arnold/visual/finder.py", "src/arnold/visual/images.py", "src/arnold/chat.py", "tests/test_show_me.py"),
    see=("part.visual", "chapter.pointed"),
    words="show me picture photo person name misspelled guess wikipedia web images struggle mostrar foto imagem pessoa palpite nome errado",
    draw=(
        draw.system("From \u201cshow me X\u201d to a picture", "The look comes first. What cannot be photographed is drawn as before.",
                    [("say", "Show me X", "No word of a picture.", "text"), ("read", "Whom do you mean?", "The name, without what stands around it.", "filter", "new"), ("note", "Your notes", "A name from there stays here.", "lock"), ("wiki", "Wikipedia", "The article of that name.", "globe"),
                     ("see", "Can it be seen?", "A person, a place, an animal?", "eye", "new"), ("sure", "Is it that name?", "The same, or only alike.", "lens", "new"), ("show", "The picture", "Or: this is my guess.", "screen"), ("draw", "A drawing", "For a heart, a war, an idea.", "chart")],
                    [("say", "read"), ("read", "note"), ("note", "wiki", "not there"), ("wiki", "see"), ("see", "sure", "yes"), ("sure", "show"), ("see", "draw", "no")],
                    [("A misspelled name", [("say", "Ask", "Show me Marei Curie."), ("read", "Read", "That may be a name, so I look before I do anything else."), ("wiki", "Find", "No article is called that. The nearest is Marie Curie."), ("see", "See", "A physicist, with the years of her life. She can be shown."), ("sure", "Compare", "Nine letters in ten are the same."), ("show", "Guess", "I show her, and say that it is my guess.")]),
                     ("Not for a camera", [("say", "Ask", "Show me a heart."), ("wiki", "Find", "An organ, says the article."), ("see", "See", "Nobody wants a photograph of that."), ("draw", "Draw", "So I draw it, as I always did.")])],
                    [("new", "New in 0.112")]),
        draw.versus("My explanation, and what it was", "Why no picture came. The right article was there each time.", ["I said", "It was"],
                    [("Too few sources", "Ask more websites", "True, but not the reason here"), ("Too strict a check", "Let more pass", "The name I checked was wrong"), ("Nothing kept", "Remember what was found", "Nothing had been found"), ("No picture at all", "I did not see this one", "I had not looked"), ("A remark", "I did not see this one", "I took it for an order")]),
        draw.graph("Sure, a guess, or nothing", "What happens with the name I looked for.", [("a", "A name", "As you wrote it.", "start"), ("b", "Is there an article of it?", "Or one where every word fits.", "decision"), ("c", "Shown", "Here is ...", "end"), ("d", "Is one alike?", "Eight letters in ten.", "decision"), ("e", "Shown as a guess", "The others under it.", "end"), ("f", "Nothing shown", "The nearest names, to click.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "d", "no"), ("d", "e", "yes"), ("d", "f", "no")]),
        draw.numbers("How alike is alike?", "1 is the same, letter for letter.", [("Marei Curie, Marie Curie", 0.91, "", "Shown as a guess"), ("Frida Calo, Frida Kahlo", 0.86, "", "Shown as a guess"), ("The line", 0.8, "", "Below it nothing is shown"), ("Ada Lovelorne Smith, Ada Lovelace", 0.65, "", "Nothing shown")], source="finder.likeness"),
    ),
)
