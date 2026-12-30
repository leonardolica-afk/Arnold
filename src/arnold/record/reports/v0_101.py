"""0.101: a chat off the record, the first step towards a memory of our conversations."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.101",
    short="Before I learn to look back at our conversations, you get a way to keep one out. A chat off the record is never remembered, learned from or summed up. "
          "You can start one, or take the chat you are in off the record. Then I forget what I had kept of it.",
    deep="A chat carries one mark, private, in its own file. Everything that writes into my memory looks at it first: the log of what was said, the rules and facts I learn, the browser tasks begun in that chat, and the first import of old chats.\n"
         "Taking a running chat off the record does the same as deleting it, as far as my memory goes. The events go, and so does every fact that came only from there. A fact you also told me elsewhere stays. "
         "Suggestions that were waiting for your notes go as well. A reply that is still being written then does not slip in afterwards, because the mark is read when it ends.\n"
         "The chat itself stays in History until you delete it, with its mark beside the title. My greeting does not name it, and my log does not quote it. The script that counts what goes wrong in our talks skips it.\n"
         "There is no way back for a chat. A switch that could be turned back would leave you wondering which half I know. The next new chat is an ordinary one again.",
    before="Every chat was written into my memory. The only way to have one forgotten was to delete it, words and all. Suggestions for the notes that came from a deleted chat went on waiting.",
    why="My owner wants me to remember across conversations, and asked for chats I leave out. The way out has to exist before the memory grows.",
    cost="Off the record is about my memory, not about secrecy. The chat lies on your disk as readable text until you delete it. If an online model answers, its provider reads the words as in any other chat. "
         "\"Note this\" still writes a note there, because you order it. Facts I learned from an earlier chat are still used in it.",
    checked="15 new checks with stand-in models. The first 13 all failed before the change, and one of the later two showed a fault of its own: the plus button took a new chat out of its project. The pages were looked at as pictures. "
            "Nobody has used it in the running app yet.",
    files=("src/arnold/core/conversations.py", "src/arnold/chat.py", "src/arnold/turn_prompt.py", "src/arnold/core/memory.py", "src/arnold/ui/chat_page.py", "tests/test_off_record.py"),
    see=("part.memory", "next.recall"),
    words="off the record private chat incognito forget memory history not remember conversa privada fora do registro esquecer sigilo histórico",
    draw=(
        draw.system("Where the mark is read", "Four things write into my memory. Each looks at the chat's mark first.",
                    [("chat", "A chat", "On or off the record.", "text"), ("mark", "The mark", "Read each time, not once.", "filter", "new"), ("log", "What was said", "Every message.", "queue", "mem"), ("facts", "Facts and rules", "Learned as you talk.", "idea", "mem"),
                     ("tasks", "Browser tasks", "Begun in the chat.", "globe", "mem"), ("notes", "For your notes", "Suggestions that wait.", "document", "mem"), ("list", "History", "Until you delete it.", "table")],
                    [("chat", "mark"), ("mark", "log", "on the record"), ("mark", "facts", "on the record"), ("mark", "tasks", "on the record"), ("mark", "notes", "on the record"), ("chat", "list", "always")],
                    [("Off from the start", [("chat", "Begin", "You choose New chat off the record in History."), ("mark", "Look", "Before I keep anything, I look at the mark."), ("list", "Stay", "The chat is in History, and nowhere in my memory.")]),
                     ("Off in the middle", [("chat", "Decide", "You take this chat off the record."), ("log", "Forget", "What I had written down of it goes."), ("facts", "Forget", "So does every fact that came only from here."), ("notes", "Forget", "What was waiting for your notes goes too."), ("mark", "From now on", "Nothing more is kept, not even the reply I am writing.")])],
                    [("mem", "My memory"), ("new", "New in 0.101")]),
        draw.versus("What stays, and what goes", "Three things you can do with a chat.", ["Ordinary", "Off the record", "Deleted"],
                    [("The chat in History", "Stays", "Stays, with a mark", "Gone"), ("What was said, in my memory", "Kept", "Forgotten", "Forgotten"), ("A fact told only there", "Kept", "Forgotten", "Forgotten"),
                     ("A fact also told elsewhere", "Kept", "Kept", "Kept"), ("Waiting for your notes", "Waits", "Dropped", "Dropped"), ("A note already written", "Stays", "Stays", "Stays")]),
        draw.graph("May I keep this?", "What I ask myself at the end of every message.", [("a", "A message is done", "Yours or mine.", "start"), ("b", "Off the record?", "I read the mark now.", "decision"), ("c", "Only the chat", "Saved in its own file.", "end"), ("d", "My log", "Word for word."), ("e", "Taught me something?", "A fact or a rule.", "decision"), ("f", "On the Memory page", "You can cross it out.", "end"), ("g", "Done", "Only the log has it.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "d", "no"), ("d", "e"), ("e", "f", "yes"), ("e", "g", "no")]),
    ),
)
