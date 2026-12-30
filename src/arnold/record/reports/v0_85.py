"""0.85: answers from an API that arrive whole."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.85",
    short="Answers from online models arrive whole. A model that thinks first gets room for its thoughts on top of the reply, the thinking knob works for Google's and OpenAI's models, and a busy provider is waited for instead of ending the answer.",
    deep="A model that thinks before it answers spends its thoughts from the same allowance as its words. My allowance for a reply is 1,024 tokens, so a large online model could use all of it before the first word. "
         "Now such a model gets room for its thoughts on top: about 2,000, 8,000 or 24,000 tokens, by the position of the thinking knob, and never more than half of the context.\n"
         "The knob itself now speaks the word that Google and OpenAI use for it, reasoning_effort. Easy messages ask for little thought. Google's third and fourth generation cannot be told not to think at all, so \u201cat once\u201d means \u201cas little as possible\u201d there. A provider that refuses the word is asked again without it, once, and is not offered it again until I restart.\n"
         "When a provider is busy or says \u201ctoo many requests\u201d, I read how long it wants me to wait, show that I am waiting, and ask again, twice at most and never longer than 45 seconds at a time. Stop works meanwhile. When the quota of the day is used up, waiting is no use: I say so at once, and when it starts again. I never go to another model by myself.\n"
         "Drawings, notes and browser tasks go through the same rules (llm/remote.py). A new Google profile starts with a context of 65,536 tokens instead of 16,384.",
    before="An API got the reply's limit and nothing else. The thinking knob moved only local models. A limit per minute ended the turn like a wrong key did, and Google's errors, which come wrapped in a list, were shown as raw text.",
    why="My owner wants to try Google's largest models with me. Reading the code before the first call showed four things that would have spoiled that first impression.",
    cost="More room means that a long thought can cost more: with an API every token of it is billed. The names of the models that think are a list and can fall behind. OpenAI's newest models may want another name for the token limit; that is not handled for the chat yet. A larger context means that more of a long conversation is sent, and paid, with each message.",
    checked="Forty-two tests with a stand-in server that thinks without answering, refuses the word, is busy, and names a waiting time; Google's rules were read in its documentation on 2026-12-29. No real provider has been asked: that needs my owner's key.",
    files=("src/arnold/llm/remote.py", "src/arnold/llm/client.py", "src/arnold/chat.py", "src/arnold/browser/worker/reasoner.py"),
    see=("part.model", "next.frontier", "decision.local-first", "version.0.79"),
    words="api google gemini openai rate limit quota 429 busy retry thinking effort tokens cut off empty answer limite cota resposta cortada espera",
    draw=(
        draw.system("A question to an online model", "What happens between your message and the first word.",
                    [("you", "Your message", "And the thinking knob.", "person", "here"), ("room", "Room to think", "On top of the reply's own.", "layers", "here"), ("word", "The provider's word", "Low, medium or high.", "text", "here"),
                     ("api", "The provider", "On the internet.", "cloud", "there"), ("wait", "Waiting", "As long as it asks for.", "clock", "here"), ("say", "Reply", "Whole, or a clear reason.", "screen", "here")],
                    [("you", "room"), ("room", "word"), ("word", "api"), ("api", "say"), ("api", "wait", "busy"), ("wait", "api", "once more", "back")],
                    [("All goes well", [("you", "Ask", "You ask for a careful comparison."), ("room", "Add room", "The thoughts get eight thousand tokens of their own."), ("word", "Say how much", "I ask for a medium effort."), ("api", "Think", "It thinks, then it writes."), ("say", "Whole", "The answer has all its words.")]),
                     ("It is busy", [("api", "Later, please", "Too many requests: wait seventeen seconds."), ("wait", "Wait in sight", "You see that I am waiting, and you can stop me."), ("api", "Ask again", "The same model, the same question."), ("say", "Answer", "Now it has time.")])],
                    [("here", "On this computer"), ("there", "Somewhere else")]),
        draw.graph("When a provider says no", "Not every refusal is worth waiting for.", [("a", "Refused", "Instead of an answer.", "start"), ("b", "Which kind?", "The provider's own words decide.", "decision"), ("c", "A word it does not know", "Asked again without it."), ("d", "Busy, or too fast", "Wait as it asks, twice at most."), ("e", "The day's quota", "Said at once, with when it starts again."), ("f", "A wrong key", "Said at once."), ("g", "Answer", "From the same model.", "end"), ("h", "You decide", "Another model is your choice.", "end")],
                   [("a", "b"), ("b", "c"), ("b", "d"), ("b", "e"), ("b", "f"), ("c", "g"), ("d", "g"), ("e", "h"), ("f", "h")]),
        draw.chart("bar_grouped", "Tokens for one reply", "The reply's own 1,024 and the room for thoughts, by the position of the knob.", ["At once or Brief", "Careful", "Deep"], [("Before", [1024, 1024, 1024]), ("Now", [3072, 9216, 25600])], y="Tokens at most", source="the limits in llm/remote.py"),
        draw.versus("The first day with a large online model", "What would have happened, and what happens now.", ["Before", "Now"], [("It thinks for long", "The answer is cut, or empty", "Thoughts have room of their own"), ("Thinking knob", "Does nothing", "Speaks the provider's word"), ("Too many requests", "An error", "Waits in sight, asks again"), ("Quota of the day used up", "The same error", "Says so, and until when"), ("Going to another model", "Never", "Never: your choice")]),
    ),
)
