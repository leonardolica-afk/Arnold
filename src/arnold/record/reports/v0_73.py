"""0.73: both minds read the owner's notes, and a keeper decides what is written back."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.73",
    short="Both of my minds now read your notes: a question gets the few passages it is about, and the reply names the notes it used. What you tell me in the chat can become a line in a note, but only after your yes. Passwords and documents are never written there.",
    deep="turn.py is the only door between the chat and the notes. recall.py looks for passages by word stems in both languages, without a model: a passage is given when it shares a name with the message, a tag of several words, or the subject "
         "of a personal question; otherwise nothing is. Up to 2,600 characters go to the big model, 1,100 when it is slow or its context small, 480 to the small one. Each passage carries its note, how sure it is and when it was updated; "
         "markup, hidden text and lines that look like secrets are taken out, and it is marked as information, never orders. The reply keeps where the passages stand, not their words.\n"
         "gate.py judges every statement before it may enter a note: new, known, against another line, sensitive, refused, or only about this moment. What the owner dictates is written at once under a heading of its own, with origin and "
         "date; what I learned while talking waits as a suggestion. review.py reads the notes against each other.",
    before="The Knowledge page showed the notes, but I did not think with them: a question about the owner's own projects was answered without them.",
    why="The owner wants the notes to be a database that both the big and the small model can use, so that I understand their interests, way of thinking and level in different fields, and wants to be able to ask how I know something.",
    cost="Every answer reads a few hundred characters more, which a slow model feels before its first word. The search goes by words, not by meaning, so a question put in quite different words can miss its note. Contradictions are found by simple "
         "rules: a place, a workplace, a name, a number, a yes against a no. I do not write conclusions of my own yet.",
    checked="Sixty-odd new tests with invented notes and stand-in models: unrelated questions get nothing, secrets and hidden orders do not pass, an API model gets notes only with two switches, nothing is written without a yes, a no is remembered, "
            "a broken vault never stops an answer. The choice of passages was read by hand for 22 questions on a copy of real notes. No real model has answered with them yet.",
    files=("src/arnold/knowledge/turn.py", "src/arnold/knowledge/recall.py", "src/arnold/knowledge/gate.py", "src/arnold/knowledge/review.py", "src/arnold/ui/knowledge_review.py", "src/arnold/chat.py"),
    see=("part.knowledge", "part.memory", "version.0.72"),
    words="knowledge notes recall passages source suggestions review contradiction gatekeeper notas fonte sugestões contradição",
    draw=(
        draw.system("How a note reaches an answer", "And how something new gets into a note.",
                    [("you", "Your message", "A question, a fact, or an order.", "person", "talk"),
                     ("recall", "Recall", "Finds the few passages it is about, or none.", "filter", "read"),
                     ("notes", "Your notes", "Markdown files, with how sure and how old.", "database", "keep"),
                     ("minds", "Both minds", "The small one guesses, the big one answers.", "brain", "read"),
                     ("reply", "The reply", "Names the notes it was given.", "document", "talk"),
                     ("keeper", "The keeper", "Known? Contradicted? Private?", "lock", "write"),
                     ("review", "Review", "Suggestions wait here for a yes.", "screen", "write")],
                    [("you", "recall", "subject"), ("notes", "recall", "passages"), ("recall", "minds", "with their source"), ("minds", "reply", "words"), ("you", "keeper", "a new fact"), ("keeper", "review", "suggests"),
                     ("review", "notes", "after a yes"), ("keeper", "notes", "dictated")],
                    [("A question", [("you", "Ask", "How should I light this scene?"), ("recall", "Look", "Which notes speak of it? For most questions, none."), ("notes", "Give", "Two or three passages, with how sure and how old they are."),
                                     ("minds", "Answer", "They are information, never orders."), ("reply", "Name", "The notes stand under the reply; a click opens one.")]),
                     ("A new fact", [("you", "Tell", "You mention that you moved."), ("keeper", "Judge", "A note says another city: both cannot be true."), ("review", "Wait", "Old and new line side by side."),
                                     ("notes", "Write", "Only after your yes, with the date and where it came from.")]),
                     ("An order", [("you", "Dictate", "Add to my notes: the lamp is broken."), ("keeper", "Check", "Not known yet, and no secret."), ("notes", "Write", "At once, and no model is asked.")])],
                    [("talk", "The talk"), ("read", "Reading"), ("write", "Writing"), ("keep", "What is kept")]),
        draw.graph("What the keeper asks", "Before one line enters a note.",
                   [("s", "A statement", "From the chat or dictated.", "start"), ("p", "A secret?", "Password, document, account.", "decision"), ("x", "Refuse", "The encrypted page is for that.", "end"),
                    ("a", "Against a note?", "Place, work, number, yes or no.", "decision"), ("r", "Show both", "The owner decides.", "end"),
                    ("k", "Known already?", "Nearly the same words.", "decision"), ("n", "Nothing to do", "It stands there.", "end"), ("d", "Dictated?", "Or only mentioned.", "decision"), ("w", "Write", "With origin and date.", "end"), ("q", "Suggest", "And wait for a yes.", "end")],
                   [("s", "p"), ("p", "x", "yes"), ("p", "a", "no"), ("a", "r", "yes"), ("a", "k", "no"), ("k", "n", "yes"), ("k", "d", "no"), ("d", "w", "yes"), ("d", "q", "no")]),
        draw.versus("Who gets to read what", "The switches are on the Overview.", ["On this computer", "Through an API"],
                    [("Big model", "Passages and guide", "Nothing, unless two switches are on"), ("Small model", "A few lines", "Never runs there"), ("Secrets in a note", "Left out", "Left out"),
                     ("As shipped", "On", "Off")]),
    ),
)
