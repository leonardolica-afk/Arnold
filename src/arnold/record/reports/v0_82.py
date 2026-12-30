"""0.82: a note from the conversation, on order."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.82",
    short="Say \u201cnote this\u201d and I write a note about what we just talked about: a title, a summary, the points and the open questions, in a folder of my own among your notes. I do it only when you ask. Passwords and document numbers are left out, and private lines wait for your review.",
    deep="When your whole message is an order such as \u201cnote this\u201d, \u201ccreate me a note\u201d, \u201ccreate a note about the garden\u201d or \u201canota isso\u201d, I write a note from what we talked about. The big model gets the newest 9,000 letters of the conversation, without the greeting and without earlier orders. "
         "It does not write the file. It answers with five fields: a title, a summary, the points, the questions left open, and a few tags.\n"
         "Code does the rest. It takes headings, links, web code and properties out of the model's words, so that nothing hidden gets into your notes. Every line goes past the keeper: passwords and numbers of documents or accounts are left out, and I tell you so; private lines are not written but wait under Review. "
         "Names of your other notes become links, without any model being told which notes you have. Code and tables of my last answer go in unchanged.\n"
         "The note lands in a folder named From Arnold and says in its properties that I wrote it and that it is not confirmed. When I read it later, I see that too.",
    before="I could read the notes, suggest single facts, and write down words you dictated. A note about a conversation you had to write yourself. Asked for one, the model could only say that it had no way to do it.",
    why="My owner asked for it: I should be able to create new notes by going through the conversation, but only when told to.",
    cost="The model has to read the conversation again and write some hundred words, which takes a slow one half a minute or more. What it writes is a summary, and a summary can be wrong; that is why the note is marked as not confirmed. The order is recognised by its form, so an unusual wording is answered as an ordinary message.",
    checked="Tests with invented conversations: 24 orders and 28 sentences that only look like one, secrets, private lines, dangerous markup, an answer that is no data, no model at all, stopping halfway. Nobody has seen a note by a real model yet.",
    files=("src/arnold/knowledge/scribe.py", "src/arnold/chat.py", "src/arnold/knowledge/gate.py", "src/arnold/knowledge/turn.py"),
    see=("part.knowledge", "version.0.73", "decision.only-your-words"),
    words="note this create a note write notes from conversation summary knowledge vault scribe anota isso cria uma nota resumo da conversa notas",
    draw=(
        draw.system("From \u201cnote this\u201d to a note", "The model gives the content, code writes the file.",
                    [("you", "Note this", "Your order, in plain words.", "person", "ask"), ("talk", "The conversation", "Its newest part.", "text", "ask"), ("model", "Big model", "Title, points, open questions.", "brain", "make"), ("clean", "Cleaning", "No links, headings or code.", "filter", "make"),
                     ("keep", "The keeper", "Secrets stay out.", "lock", "make"), ("link", "Links", "Names of your other notes.", "network", "make"), ("file", "From Arnold", "A Markdown note.", "document", "end"), ("review", "Review", "Private lines wait here.", "eye", "end")],
                    [("you", "talk"), ("talk", "model"), ("model", "clean", "five fields"), ("clean", "keep"), ("keep", "link", "fine"), ("keep", "review", "private", "control"), ("link", "file")],
                    [("An ordinary note", [("you", "Order", "You say: note this."), ("model", "Put in order", "The big model picks out the title, the points and what is still open."), ("clean", "Clean", "Anything that is more than plain words is taken out."), ("link", "Link", "Your other notes that are named become links."), ("file", "Write", "The note lands in its own folder.")]),
                     ("Something private in it", [("keep", "Check", "One line is about your health."), ("review", "Wait", "It is not written, but waits for your yes."), ("file", "The rest", "Everything else is in the note.")])],
                    [("ask", "What you say"), ("make", "How it is made"), ("end", "Where it goes")]),
        draw.versus("Your notes and mine", "How they can be told apart.", ["Yours", "Mine"], [("Written", "By you, or dictated", "From a conversation"), ("Folder", "Where you want it", "From Arnold"), ("How sure", "As you say", "Not confirmed"), ("Changes", "Only by you", "By you as well")]),
        draw.graph("Is it an order?", "The whole message has to be one.", [("a", "Does it order a note?", "Note this, create a note.", "decision"), ("b", "Are the words given?", "After a colon.", "decision"), ("c", "Was anything said yet?", "In this conversation.", "decision"),
                                                                             ("n", "An ordinary message", "The model answers.", "end"), ("w", "Your own words", "Written as you said them.", "end"), ("e", "Nothing to note", "I say so.", "end"), ("y", "A new note", "From the conversation.", "end")],
                   [("a", "n", "no"), ("a", "b", "yes"), ("b", "w", "yes"), ("b", "c", "no"), ("c", "e", "no"), ("c", "y", "yes")], layout="flow"),
    ),
)
