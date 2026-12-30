"""0.95: pictures in the notes, and photographs shown as photographs in the chat."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.95",
    short="Your notes can hold pictures now: photographs, drawings, diagrams, pieces of the screen. Paste one, drop it, or look for it on Wikipedia, and its source is written under it. "
          "A picture of a reply can be kept in a note with two clicks. And when you ask me to show you something, I look in your notes first.",
    deep="A picture is a file of its own in your notes folder, and the note names it in the way Obsidian does. So the same note shows the same picture in both programs, and nothing is hidden in a format only I can read.\n"
         "Before I keep a picture, I make it anew from its pixels. A photo taken with a phone often carries the place where it was taken; that does not get into your notes. A file with the same name is never replaced: the second one gets a number, and the same picture is not stored twice.\n"
         "In a conversation, a line that names a picture is shown as that picture. Only files in your notes folder can be named. If a model makes up a name, you see a small remark instead, and an address on the web is not opened. "
         "\"Show me a picture of\" is answered from the notes when every word you asked for stands in a picture's name, in its caption or in the name of its note; that needs no model and no web.",
    before="A note could show a picture that was already in the folder, but there was no way to put one there from here. In the chat, a photograph was a small card with a sign on it until you opened the stage.",
    why="My owner did not want the notes to be a big folder of nothing but text.",
    cost="Pictures take room: a photograph often a few hundred kilobytes, a large piece of the screen more. A moving picture becomes a still one. I still cannot see: models get only words from me, so I know a picture by its name and caption.",
    checked="Checks were written for each way in, for hidden data, for names that try to lead out of the folder, for the reply and for the voice. I looked at a note, the search window, the choice of a note, and replies at two widths, with invented pictures. "
            "Not tried yet in the running app: cutting a piece out of the real screen, a search on the real web from the new window, and keeping a drawing from the stage.",
    files=("src/arnold/knowledge/pictures.py", "src/arnold/knowledge/service.py", "src/arnold/visual/images.py", "src/arnold/ui/picture.py", "src/arnold/ui/picture_search.py", "src/arnold/ui/keep_picture.py",
           "src/arnold/ui/note_editor.py", "src/arnold/ui/visual_cards.py", "src/arnold/ui/blocks.py", "src/arnold/chat.py", "tests/test_note_pictures.py", "tests/test_chat_pictures.py"),
    see=("part.knowledge", "part.chat", "part.visual", "part.voice"),
    words="pictures images photos screenshot paste drop note notes caption source wikipedia keep gallery imagem imagens fotos captura de tela colar arrastar nota legenda fonte guardar",
    draw=(
        draw.system("How a picture gets into a note", "Five ways in, one way through.",
                    [("in", "Paste, drop, file, screen", "From this computer.", "image"), ("web", "Wikipedia", "Words you send yourself.", "globe", "asked"), ("reply", "A reply", "A photograph or a drawing.", "person"), ("anew", "Made anew", "Only the pixels go on.", "filter", "new"),
                     ("file", "Notes folder", "A file with a clear name.", "database", "kept"), ("note", "The note", "The picture's name, words and source.", "document", "kept"), ("show", "Chat and stage", "Shown again when asked.", "screen")],
                    [("in", "anew"), ("web", "anew", "the one you click"), ("reply", "anew", "keep in a note"), ("anew", "file"), ("file", "note", "named in"), ("note", "show", "show me ...")],
                    [("A photo from the web", [("web", "Look", "You send the words \"Eiffel Tower\" and click one of the photographs."), ("anew", "Clean", "It is drawn anew; hidden data stay behind."), ("file", "Keep", "It lies in the pictures folder under a clear name."), ("note", "Name", "The note shows it, with caption and source.")]),
                     ("Ask for it later", [("note", "Find", "The words you asked for stand in its caption."), ("file", "Read", "The file is opened; the web is not needed."), ("show", "Show", "It stands in the reply and on the stage.")])],
                    [("asked", "Only when you send it"), ("new", "New in 0.95"), ("kept", "Stays on this computer")]),
        draw.graph("\"Show me a picture of ...\"", "Where I look, and in which order.", [("a", "You ask", "\"Show me a picture of a red door.\"", "start"), ("b", "From the web, you said?", "Then your notes are left out.", "decision"), ("c", "In your notes?", "Every word in a name or a caption.", "decision"),
                                                                                       ("d", "Shown from the notes", "No model, no web.", "end"), ("e", "Is Web search on?", "It is off at every start.", "decision"), ("f", "Photos from Wikimedia", "With their source.", "end"), ("g", "I ask you first", "One click switches it on.", "end")],
                   [("a", "b"), ("b", "c", "no"), ("b", "e", "yes"), ("c", "d", "yes"), ("c", "e", "no"), ("e", "f", "yes"), ("e", "g", "no")]),
        draw.versus("Pictures before and now", "In the notes and in the chat.", ["Until 0.94", "Since 0.95"],
                    [("Into a note", "By hand, with another program", "Paste, drop, file, screen, web"), ("A photograph in a reply", "A small card with a sign", "The photograph"), ("From a reply to a note", "Not possible", "Keep in a note"), ("\"Note this\"", "Words only", "Words and photographs"),
                     ("The voice", "Read the file's name", "Passes over it")]),
    ),
)
