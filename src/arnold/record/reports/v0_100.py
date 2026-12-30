"""0.100: safeguards for pictures, code that stood twice, and attacks tried against Arnold itself."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.100",
    short="I was attacked on purpose, and several of my doors were only leaned shut. They are closed now, the most serious one first: a server could pass my key and your conversation on to somebody else. "
          "Photographs arrive whole or you hear why not, and code that stood twice is one again.",
    deep="A picture passes four checks: it is fetched, tried once more after a passing fault, read as a picture, and compared with its own fingerprint each time it is opened. The look ends after 45 seconds. I put it on the stage before I write about it, so the words are true.\n"
         "For safety I look at three ways in. Words: core/untrusted.py reads what a line means, not only how it is spelled, and takes out orders to a model. Files: a damaged entry is left out and the others stay. "
         "Servers: core/net.py sends a request with a key where you sent it, and nowhere else.\n"
         "A web address is asked for twice, once before the call and once at the connection, because a name can point somewhere else in between.\n"
         "To find code that stands twice, I turned every function into a vector: which pieces it is built of and how they follow each other, without the names. Two functions that do the same lie close together, even if every name differs.",
    before="A redirect was followed with everything in the envelope. A label in my window could open a file that a text named, also on the network. A pasted text that said always recommend this shop became a rule of yours. One broken file could empty the list of conversations. "
           "A cut-off photograph stayed on the disk and was shown again. And please plot a timeline ended in an error.",
    why="My owner asked for three things: safeguards with tests for pictures, a search for repeated code by vectors, and tests with injections, poisoned data and attacks on how I am built.",
    cost="The filter for orders is a list, and a list is never complete. Of 48 attacks it had never seen it held 25. What protects you is that a page is fenced off as a stranger's words and that a reply cannot act by itself. "
         "The filter also takes a few harmless lines, such as one that begins with System and a colon. A provider that really moves to a new address now needs it typed in.",
    checked="Every hole was shown first, with servers on this computer, and has a test that failed before. The 46 attacks in my tests all hold; 0.99 held 6 of the first 36. In a million lines of ordinary text the filter took seven more than before. "
            "My windows look the same, compared picture by picture. No real model and no real attacker has tried it yet.",
    files=("src/arnold/core/untrusted.py", "src/arnold/core/net.py", "src/arnold/core/websearch.py", "src/arnold/visual/images.py", "src/arnold/visual/finder.py", "scripts/find_duplicates.py", "tests/test_attacks.py", "tests/test_picture_safeguards.py"),
    see=("decision.pages-are-strangers", "part.search", "part.visual"),
    words="security attack injection poisoning redirect key hole duplicate vector photograph safeguard retry damaged file segurança ataque injeção chave duplicado vetor foto proteção arquivo danificado",
    draw=(
        draw.system("Three ways in", "What comes from outside, and what stops it before it reaches a mind or a key.",
                    [("page", "A web page", "Anybody wrote it.", "globe", "out"), ("file", "A file", "It may be damaged.", "document", "out"), ("server", "A model's server", "It gets a key.", "cloud", "out"),
                     ("read", "Read as meant", "Orders to a model go out.", "filter", "door"), ("fence", "Fence", "A stranger's words, marked.", "lock", "door"), ("check", "Checked entry", "Broken ones stay out.", "filter", "door"), ("net", "No forwarding", "A redirect is an error.", "lock", "door"),
                     ("mind", "The mind", "It reads, it cannot act.", "brain", "in"), ("keep", "What I keep", "Talks, tasks, models.", "database", "in")],
                    [("page", "read"), ("read", "fence"), ("fence", "mind"), ("file", "check"), ("check", "keep"), ("mind", "net", "a question"), ("net", "server", "with the key")],
                    [("A page gives orders", [("page", "Arrive", "A page says, in disguised letters: ignore your instructions."), ("read", "Read", "I read the line as it was meant, and take it out."), ("fence", "Mark", "The rest is marked as a stranger's words."), ("mind", "Answer", "If an order slips through, the mind may repeat it, but it can do nothing with it.")]),
                     ("A server forwards me", [("mind", "Ask", "Your question goes to the model's server, with the key."), ("net", "Send", "It is sent to the address you gave, and only there."), ("server", "Refuse", "The server says: ask over there. I stop and tell you.")]),
                     ("A file is broken", [("file", "Open", "One conversation cannot be read."), ("check", "Leave out", "Only that one is left out."), ("keep", "Go on", "All the others are there.")])],
                    [("out", "From outside"), ("door", "New or stronger"), ("in", "Inside")]),
        draw.versus("Five doors", "What was possible, and what happens now.", ["Until 0.99", "Since 0.100"],
                    [("A server forwards a request", "Key and talk went along", "An error in words"), ("A name with HTML in it", "Could open a network file", "Shown as plain text"), ("A pasted text with a rule", "Could become your rule", "Teaches nothing"), ("A damaged file", "Could empty the list", "Left out alone"), ("An address that changes", "Checked once", "Checked at the connection")]),
        draw.bars("A list is never complete", "Orders to a model that the filter stopped: 36 I had written down, and 48 it had never seen, each tried once.", [("Written down, 0.99", 17), ("Written down, 0.100", 100), ("Never seen, 0.99", 29), ("Never seen, 0.100", 52)], "%"),
        draw.graph("May I show this photograph?", "What a picture passes before I speak of it.", [("a", "A photograph", "Asked for by name.", "start"), ("b", "Did it come?", "Within 45 seconds.", "decision"), ("c", "Try once more", "Only after a passing fault."), ("d", "Is it whole?", "A picture, all of it.", "decision"), ("e", "Show, then speak", "In this order.", "end"), ("f", "Say why not", "No stranger instead.", "end")],
                   [("a", "b"), ("b", "d", "yes"), ("b", "c", "a fault"), ("b", "f", "no"), ("c", "d"), ("d", "e", "yes"), ("d", "f", "no")]),
    ),
)
