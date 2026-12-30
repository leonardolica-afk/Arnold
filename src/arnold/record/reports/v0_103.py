"""0.103: the evidence of how each local reply came about stays on this computer."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.103",
    short="How each of my local replies came about now stays on this computer: what my models were asked, their whole thoughts, what made me draw, and the drawings themselves. It is there to find faults with. "
          "No page of mine shows it, I am never given it, and nothing sends it anywhere.",
    deep="core/evidence.py listens to the chat and writes one line of JSON for each finished thing, in one file per conversation. There are four kinds of line.\n"
         "Request: what a model was sent and what came back, with its whole thought. A thought that was cut short and thrown away is in it too. Messages that the last request already had are named, not repeated.\n"
         "Decided: which rule took your message. For a drawing, the very words that chose it.\n"
         "Visual: every version of a drawing, whole, so it can be drawn again.\n"
         "Turn: your question, the reply, each step with its second, the settings of that moment, and my log lines.\n"
         "The rules of a chat hold here as well. A chat off the record leaves nothing. Deleting a chat deletes its file. A turn with an online model is not kept. "
         "Once your password vault stood in a conversation's prompt, I leave all words out of that conversation and keep only times. Keys are masked. Above 300 MB the oldest files go.",
    before="The steps of the last 24 replies stayed in memory and were gone when I closed. A thought that was cut short was gone at once. The log said how long something took, not what was thought.",
    why="My owner asked for it, after a reply that made no sense. A message that named a hobby was answered with a tour of a plucked string. The cause could only be found by playing the message through the rules again.",
    cost="More of what we say now lies on the disk, unencrypted, like the conversations themselves. A long request takes about 50 kB and 7 ms to write, measured with an invented prompt of 40,000 letters. Nothing from before this version can be brought back. "
         "This changes a decision of 0.64, that thoughts are never written down.",
    checked="19 tests: a thought that was given up, a drawing kept once for each version, the words that chose it, a late drawing for a chat that is no longer open, and a line cut off by a crash. Also a chat off the record, a deleted one, an online model, the vault, a masked key and a disk that refuses. "
            "The models in them are stand-ins. No evidence of a real conversation exists yet: it begins when this version is started.",
    files=("src/arnold/core/evidence.py", "scripts/read_evidence.py", "src/arnold/llm/client.py", "src/arnold/chat.py", "tests/test_evidence.py"),
    see=("decision.thoughts-stay", "part.mind-view", "part.memory"),
    words="evidence trace debug thought chain of thought kept file visuals why reply weird cause evidência rastro pensamento guardado arquivo depurar motivo",
    draw=(
        draw.system("What stays of a reply", "Four kinds of line, one file for each conversation.",
                    [("chat", "The chat", "A turn runs as before.", "text"), ("rule", "Which rule?", "And the words that chose it.", "filter", "kept"), ("ask", "Requests", "Asked, thought, written.", "brain", "kept"), ("pic", "Drawings", "Every version, whole.", "chart", "kept"),
                     ("turn", "The turn", "Steps, settings, log lines.", "queue", "kept"), ("gate", "May it be kept?", "Off the record, vault, keys.", "lock"), ("file", "One file per chat", "On this computer.", "database"), ("read", "Reader", "A script, at the command line.", "lens")],
                    [("chat", "rule"), ("chat", "ask"), ("chat", "pic"), ("chat", "turn"), ("rule", "gate"), ("ask", "gate"), ("pic", "gate"), ("turn", "gate"), ("gate", "file"), ("file", "read")],
                    [("A thought is cut short", [("chat", "Ask", "You ask, and the big mind begins to think."), ("ask", "Cut", "Its time is up. The thought is given up, and the question is asked again."), ("gate", "Check", "This chat is on the record, and the vault is closed."), ("file", "Keep", "The lost thought is written down, with its length and its time."), ("read", "Read", "Later one can see what the time was spent on.")]),
                     ("A strange drawing", [("chat", "A remark", "You tell me about a hobby."), ("rule", "Decide", "Two of its words are taken for a wish to see something."), ("pic", "Draw", "A drawing appears that nobody asked for."), ("file", "Keep", "The two words stand in the file, beside the drawing."), ("read", "Find", "The fault has a name now.")])],
                    [("kept", "Kept since 0.103")]),
        draw.graph("May this be written down?", "Asked for every single line.", [("a", "Something finished", "A request, a drawing, a turn.", "start"), ("b", "Online model?", "Then it is not my own work.", "decision"), ("c", "Off the record?", "Or deleted meanwhile.", "decision"), ("d", "Vault was open?", "To this conversation, at any time.", "decision"),
                                                                                  ("n", "Nothing is written", "Not even the time.", "end"), ("t", "Only times", "No words, no drawing.", "end"), ("w", "The whole line", "With keys masked.", "end")],
                   [("a", "b"), ("b", "n", "yes"), ("b", "c", "no"), ("c", "n", "yes"), ("c", "d", "no"), ("d", "t", "yes"), ("d", "w", "no")]),
        draw.versus("What one can look up the next day", "Before this version, and since.", ["Before", "Since 0.103"], [("What I said", "Yes", "Yes"), ("What I thought", "Gone when I close", "Yes"), ("A thought cut short", "Gone at once", "Yes"), ("Why I drew something", "Only by playing it again", "The words that chose it"),
                                                                                                                      ("An edited drawing", "On its message", "All versions in one file"), ("The settings then", "Partly, in the log", "Yes")]),
    ),
)
