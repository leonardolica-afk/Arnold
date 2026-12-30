"""0.87: Arnold knows what it can and cannot do."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.87",
    short="Ask whether I can do something and I answer from an exact list with the state of the moment, such as \u201cyes, but Web search is off right now\u201d. I no longer promise what I cannot do: reminders, opening your files or taking a screenshot get a plain \u201cnot possible yet\u201d.",
    deep="A message that asks whether I can do something now brings the exact line about just that. Twenty-two abilities and limits stand in core/abilities.py, each with one plain sentence, how to ask for it, and a small check that reads its state at this moment: is Web search on, is a notes folder open, is the vault locked, is there a voice engine.\n"
         "A sentence is first cut down to what is asked for: from \u201ccan you please open my files\u201d the part \u201copen my files\u201d remains, and only its beginning is compared. So \u201chow do I take a screenshot?\u201d stays a question about Windows. Limits are also looked for in plain orders such as \u201cremind me tomorrow at nine\u201d, because that is where a model pretends.\n"
         "At most three lines and 700 characters go beside the message, never into the conversation as it is stored. What I am already doing in this turn is left out. My small mind does not answer such a question alone.",
    before="The full list of what I can and cannot do reached the model only when a message was about me as a whole. In between, a model answered from habit: it said that it could not write notes, though I can, or promised a reminder that would never ring. And no list knew whether a part was switched on.",
    why="It closes a gap of the first phase that everybody notices: an assistant that promises what it cannot do is worse than one that says no. The owner had asked for it before: I should know what I can do, and say so.",
    cost="Up to 700 more characters in the turns where it applies, none in all others. The patterns know English and Portuguese and will miss unusual wordings; then the turn is as it was before. A model can still ignore the line.",
    checked="More than three hundred tests: wordings in two languages, look-alikes that must not match, every state of every part, every combination of three lines within the limit, the prompt of a real chat session with a stand-in model. No real model has answered with these lines yet.",
    files=("src/arnold/core/abilities.py", "src/arnold/chat.py", "src/arnold/core/about.py"),
    see=("part.chat", "part.record"),
    words="abilities limits can you cannot able promise reminder screenshot files honest habilidades limites consegue pode lembrete capaz",
    draw=(
        draw.system("From a question to an honest answer", "The line is looked up. The model only has to say it well.",
                    [("ask", "Your message", "Can you do this?", "person", "in"), ("cut", "What is asked for", "The rest of the sentence goes.", "filter", "look"), ("list", "22 lines", "14 abilities, 8 limits.", "table", "look"),
                     ("state", "The state now", "On, off, or not set up.", "gear", "look"), ("note", "Up to three lines", "700 characters at most.", "document", "out"), ("mind", "The big mind", "Says it in your language.", "brain", "out")],
                    [("ask", "cut"), ("cut", "list"), ("list", "state"), ("state", "note"), ("note", "mind")],
                    [("An ability that is off", [("ask", "You ask", "Can you search the web?"), ("list", "Found", "Yes, that is one of my abilities."), ("state", "Look at the switch", "Web search is off right now."), ("mind", "Answer", "I can, once you turn on the switch in the header.")]),
                     ("A promise not made", [("ask", "You order", "Remind me tomorrow at nine."), ("cut", "Cut down", "A reminder is asked for."), ("list", "Found", "That is one of my limits."), ("note", "Say what there is", "A note can keep it, but nothing will ring."), ("mind", "Answer", "I say so, and offer the note.")])],
                    [("in", "What you say"), ("look", "Looked up"), ("out", "Said")]),
        draw.versus("The same questions, before and now", "What the model had in front of it.", ["Before", "Now"], [("Can you search the web?", "A general description", "Yes, and the switch is off"), ("Remind me tomorrow", "Nothing: it could promise", "Not possible yet"), ("Can you write notes?", "Often a no from habit", "Yes, and the words to say"), ("How do I take a screenshot?", "An ordinary question", "Still an ordinary question")]),
        draw.graph("When a line is added", "Most messages end at the first question.", [("a", "Your message", "Any message.", "start"), ("b", "Does it ask: can you?", "Or give an order.", "decision"), ("c", "One of the 22?", "From its first word on.", "decision"), ("d", "Already doing it?", "Then no line is needed.", "decision"), ("e", "Add the line", "With its state now."), ("f", "The usual turn", "Nothing added.", "end")],
                   [("a", "b"), ("b", "f", "no"), ("b", "c", "yes"), ("c", "f", "no"), ("c", "d", "yes"), ("d", "e", "no"), ("d", "f", "yes")]),
    ),
)
