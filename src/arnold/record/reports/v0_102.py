"""0.102: asked about an earlier conversation, Arnold looks it up."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.102",
    short="Ask me what we decided about something, or what we talked about last week, and I look it up in our earlier conversations. I say which day it was, and a line under the reply opens the chat at that place. "
          "When I find nothing, I say so instead of making something up.",
    deep="Code decides whether you are asking about the past, never a model. past/search.py knows the ways to ask in English and Portuguese, and takes out the words that matter and the days you name.\n"
         "A word counts by how rarely we said it. One that was never said counts most and speaks against every find. So a question about the insurance for a boat finds nothing where only the boat was spoken of. "
         "An exchange needs 55 percent of the question's weight. I also read the exchange after it, because the choice often comes one message later.\n"
         "What I find stands beside your message, at most 2,000 letters of it, 900 on a slow model. It is not in the system prompt, so the model keeps what it has read already. "
         "Each quote says who spoke and on which day. What I said then is marked as my own words, not as a fact. Passwords and orders to a model are left out.\n"
         "Such a question starts no web search, and the small mind gives no first guess. An online model gets none of it: no quote, no later reply made from one, no drawing of it. A switch on the Memory page can allow that; it is off.",
    before="Every message has been written down since December 15, with a search over all of it. Only the Memory page used that search. Asked about an earlier talk, I had to say that I could not recall it.",
    why="My owner wants a memory that lasts across conversations, the easiest step first. Looking up when asked needs no new model and no download.",
    cost="It finds words, not meaning. Of 20 questions asked in other words than the talk itself, it found none. A question in English does not find a talk in Portuguese. That is the next step. "
         "The quotes cost reading time: about 0.7 seconds for 2,000 letters at the speeds in my log, by calculation. An unusual way to ask is missed, and then I answer as before.",
    checked="60 invented conversations. All 40 questions in the same words had the right exchange among the first five; all 20 about things never said found nothing; none of 40 ordinary messages started a look. "
            "A second set written afterwards: 19 of 20, 8 of 8 and 15 of 15, after two corrections it had led to. The model in these tests is a stand-in. No real model has answered from such quotes yet, and nobody has tried it in the running app.",
    files=("src/arnold/past/search.py", "src/arnold/past/turn.py", "src/arnold/core/clock.py", "src/arnold/core/memory.py", "src/arnold/turn_prompt.py", "tests/test_past.py"),
    see=("part.memory", "next.recall", "decision.append-only"),
    words="recall remember earlier conversation last week yesterday what did we decide look back past chat lembrar conversa anterior semana passada ontem o que decidimos procurar passado",
    draw=(
        draw.system("From your question to the day it was said", "What happens when you ask about an earlier conversation.",
                    [("ask", "Your question", "What did we decide?", "person"), ("read", "Is it about us?", "Words and days, no model.", "filter", "past"), ("log", "The log", "All we said, word for word.", "database", "past"), ("pick", "Choose", "Rare words count most.", "lens", "past"),
                     ("clean", "Leave out", "Passwords and orders.", "lock", "past"), ("mind", "The big mind", "It gets the quotes.", "brain"), ("reply", "The reply", "With the day, and a link.", "text")],
                    [("ask", "read"), ("read", "log", "words, days"), ("log", "pick"), ("pick", "clean"), ("clean", "mind", "quotes"), ("mind", "reply")],
                    [("What did we decide?", [("ask", "Ask", "You ask what we decided about the string for the kite."), ("read", "Read", "Kite and string are the words that matter."), ("log", "Look", "I look through every conversation but this one."), ("pick", "Choose", "One exchange has both words. I take it, and the one after it."), ("clean", "Clean", "Anything secret stays out."), ("reply", "Answer", "On December 24 we chose braided polyester. The line below opens that chat.")]),
                     ("Never spoken of", [("ask", "Ask", "You ask what we said about the insurance for the boat."), ("log", "Look", "There is a boat in the log, but no insurance."), ("pick", "Refuse", "The word that is missing weighs more than the one that is there."), ("mind", "Tell it", "The mind is told that nothing was found."), ("reply", "Say so", "I say that I find nothing about it.")])],
                    [("past", "New in 0.102")]),
        draw.bars("What it finds, and what it does not", "Share handled right, with 60 invented conversations and words alone.", [("Same words (40)", 100), ("Never said (20)", 100), ("Ordinary message (40)", 100), ("Same words, later set (20)", 95), ("Other words (20)", 0)], "%",
                  name="Handled right", source="tests/test_past.py, 2026-12-30"),
        draw.graph("Where may the answer come from?", "Asked for every message that sounds like a memory.", [("a", "What did we say?", "Your message.", "start"), ("b", "Said in this chat?", "And no other chat named.", "decision"), ("c", "Answer from here", "Nothing is looked up.", "end"), ("d", "An online model?", "And not allowed by you.", "decision"),
                                                                                                       ("e", "Say that it stays here", "It gets no quote.", "end"), ("f", "Found?", "In the log on this computer.", "decision"), ("g", "Answer with the day", "And a link to the chat.", "end"), ("h", "Say: nothing found", "Never made up.", "end")],
                   [("a", "b"), ("b", "c", "yes"), ("b", "d", "no"), ("d", "e", "yes"), ("d", "f", "no"), ("f", "g", "yes"), ("f", "h", "no")]),
    ),
)
