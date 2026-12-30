"""0.72: the owner's Markdown vault becomes a page of Arnold, kept in step with its folder."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.72",
    short="A folder of notes on your computer becomes a part of me: I show it, search it, let you write in it and draw its links as a map. The files stay where they are and stay yours, and a change made in another program appears a moment later. No written word is ever written over in silence.",
    deep="knowledge/ reads a folder of Markdown notes. The files are the truth; index.py keeps a copy in SQLite (full-text search over sections, links, tags, properties) that can be thrown away. watch.py waits in a thread for "
         "Windows to report a change, lets 0.12 seconds of quiet pass, compares time and size of every file and reads only what differs; two files with the same content, one gone and one new, are a rename. files.py refuses every path "
         "that leaves the folder, writes to a temporary file and swaps it in, and keeps the replaced text as an earlier version. Each write names the text it was made from; if the file says something else by then, nothing is written and the "
         "page asks. service.py tells everybody through one signal, whoever made the change.\n"
         "The Knowledge page has the folder tree, search, an editor with a reading side, the links in both directions, and a map laid out by forces in the background.",
    before="What I knew about the owner was short facts and rules learned in the chat, and an encrypted form with personal details. Notes in a folder were out of my reach.",
    why="The owner asked for a second database, besides my own record, that tells me about their interests, way of thinking, level in different fields and projects, and that can be read and changed like an Obsidian vault.",
    cost="The rail has one more button. A change made elsewhere at the very moment somebody writes needs a decision by hand; texts are not merged by themselves. The map of 1,000 notes takes about two seconds to lay out, once, in the background. "
         "In this version I show the notes but do not think with them yet.",
    checked="71 tests with an invented vault and the real file system: paths out of the folder, a link that leads outside, ten writers at once, a locked file, a rename that takes the links along, a deleted note with unsaved words, a window closed "
            "during a conflict. The page was looked at in pictures of a window drawn off screen. Nobody has used it yet in the real window, nor with Obsidian open beside it.",
    files=("src/arnold/knowledge/service.py", "src/arnold/knowledge/files.py", "src/arnold/knowledge/index.py", "src/arnold/knowledge/watch.py", "src/arnold/ui/knowledge_page.py", "src/arnold/ui/note_editor.py"),
    see=("part.knowledge", "part.memory", "part.window"),
    words="knowledge vault notes markdown obsidian graph backlinks sync conhecimento notas cofre grafo links sincronização",
    draw=(
        draw.system("A folder that stays alive", "Whoever changes a note, everything follows.",
                    [("folder", "The folder", "Markdown files. They are the truth.", "database", "keep"),
                     ("other", "Another program", "Obsidian, a sync service, a text editor.", "gear", "write"),
                     ("editor", "The editor", "Saves a moment after the last key.", "document", "write"),
                     ("guard", "The guard", "Refuses to write over words it has not seen.", "lock", "write"),
                     ("watch", "The watcher", "Hears of a change and waits for quiet.", "eye", "know"),
                     ("index", "The index", "Search, links, tags. Only a copy.", "layers", "know"),
                     ("page", "The page", "Tree, note, links and map.", "screen", "know")],
                    [("other", "folder", "writes"), ("editor", "guard", "text"), ("guard", "folder", "swaps in"), ("folder", "watch", "changed"), ("watch", "index", "what differs"), ("index", "page", "news"), ("guard", "page", "conflict", "control")],
                    [("Changed elsewhere", [("other", "Save", "A note is saved in another program."), ("folder", "Change", "The file has a new text."), ("watch", "Notice", "Windows reports it; I wait an eighth of a second for quiet."),
                                            ("index", "Compare", "Only the file that differs is read again."), ("page", "Show", "The open note, the tree and the map follow.")]),
                     ("Written here", [("editor", "Write", "The text is saved just after the last key."), ("guard", "Check", "Is the file still the one this text came from?"),
                                       ("folder", "Swap", "The new file takes the place of the old one in one step."), ("index", "Know", "It is found at once, and its echo is ignored.")])],
                    [("write", "Who writes"), ("keep", "What is kept"), ("know", "Who follows")]),
        draw.graph("When two write the same note", "No word is lost without a decision.",
                   [("a", "Save", "With the text it was made from.", "start"), ("b", "Same file?", "Compared by content.", "decision"), ("c", "Swap in", "The old text becomes an earlier version.", "end"),
                    ("d", "Ask", "Nothing was written."), ("e", "Keep mine", "Theirs becomes an earlier version."), ("f", "Take theirs", "One undo brings mine back."), ("g", "Keep both", "Mine becomes a note beside it.")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "d", "no"), ("d", "e"), ("d", "f"), ("d", "g")]),
        draw.versus("Where knowledge about you lives", "Three places, three purposes.", ["Memory", "Knowledge"],
                    [("What it holds", "Short facts and rules", "Whole notes with links"), ("Who writes it", "I do, as we talk", "You, in any editor"), ("Form", "A database", "Markdown files"),
                     ("How sure it is", "Said by you", "Written on each note"), ("Undo", "Forget", "Earlier versions, and a trash")]),
    ),
)
