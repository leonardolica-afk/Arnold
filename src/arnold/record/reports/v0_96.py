"""0.96: a note is read aloud, or only what is chosen in it."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.96",
    short="I can read your notes to you. One button reads the open note, or only the lines you chose, and the same button ends it. "
          "The page shows where I am: the words brighten as they are said. What you do not see in a note, such as its properties or a comment, I do not say.",
    deep="My voice was made for replies: it followed one message while it was being written. Now it can say any text. It takes the note in pieces and makes only the next four sentences ahead. "
         "When one of them is heard, the next is made. So a note of fifty pages begins as quickly as a short one, and when you stop me, almost nothing was made in vain.\n"
         "To show where I am, every letter must keep its place. So I do not cut out what is not to be said; I put spaces there. The page then turns a place in the note into a place in what you see, where a link is shorter than in the file.\n"
         "If you change the note while I read, I go on with the words I began with, and the page stops following, because the places no longer agree.",
    before="Only replies in the chat could be heard. To hear a note, you had to ask a model to repeat it.",
    why="My owner asked for a button that reads a note, or only the selected text.",
    cost="Making the voice takes graphics memory or processor time while it reads, as it does in the chat. What is chosen in the reading view is read without the page following it.",
    checked="Thirteen checks with a stand-in voice: what is said and what is not, the order, the languages, the end, a voice that fails, and the choice of words in both views. I looked at the page in three states. "
            "Nobody has heard the real voice read a note yet.",
    files=("src/arnold/voice/director.py", "src/arnold/voice/playback.py", "src/arnold/knowledge/aloud.py", "src/arnold/ui/note_editor.py", "tests/test_note_aloud.py"),
    see=("part.voice", "part.knowledge"),
    words="read aloud voice speak listen note notes selected text selection sentence highlight ler em voz alta ouvir nota notas texto selecionado voz leitura",
    draw=(
        draw.system("How a note is read aloud", "A few sentences ahead, never the whole note.",
                    [("note", "The note", "All of it, or what you chose.", "document"), ("hide", "Hide what is not seen", "Properties, comments, marks.", "filter", "new"), ("cut", "Next piece", "Taken when its turn comes.", "queue", "new"), ("voice", "The voice", "Makes sound of a sentence.", "wave"),
                     ("ear", "The speaker", "What you hear.", "speaker"), ("page", "The page", "Shows how far I am.", "eye", "new")],
                    [("note", "hide"), ("hide", "cut"), ("cut", "voice", "four ahead"), ("voice", "ear"), ("ear", "page", "how far"), ("ear", "cut", "one more, please", "back")],
                    [("The whole note", [("note", "Press the button", "Nothing is chosen, so all of it is meant."), ("hide", "Hide", "Its properties become empty space."), ("cut", "Take", "The first piece, four sentences of it."), ("voice", "Make", "The first sentence is ready."), ("ear", "Say", "You hear it, and the next one is ordered."), ("page", "Follow", "The words you heard are bright.")]),
                     ("Only what you chose", [("note", "Choose", "You mark two sentences and press the button."), ("cut", "Take", "Only these two."), ("voice", "Make", "Both at once."), ("ear", "Say", "Then it is quiet again.")])],
                    [("new", "New in 0.96")]),
        draw.graph("Is this said?", "Asked for each line of a note.", [("a", "A line", "From your note.", "start"), ("b", "Do you see it when you read?", "Properties and comments you do not.", "decision"), ("c", "Is it code?", "Nobody follows code by ear.", "decision"), ("d", "Is it a table?", "It is on the screen.", "decision"),
                                                                       ("e", "Not said", "The voice passes over it.", "end"), ("f", "Only its headings", "And that a table is there.", "end"), ("g", "Said", "Symbols and formulas as words.", "end")],
                   [("a", "b"), ("b", "e", "no"), ("b", "c", "yes"), ("c", "e", "yes"), ("c", "d", "no"), ("d", "f", "yes"), ("d", "g", "no")]),
        draw.versus("Hearing a note", "Before and now.", ["Until 0.95", "Since 0.96"],
                    [("The whole note", "Only through a model", "One button"), ("A few lines", "Not possible", "Choose them, one button"), ("Where the voice is", "Shown in replies only", "Shown in the note too"), ("A long text", "All sentences ordered at once", "Four ahead"), ("Two languages", "One voice for all of it", "A voice for each part")]),
    ),
)
