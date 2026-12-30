"""0.79: the wait before the first word, shortened where the first real measurements showed it."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.79",
    short="The first word comes sooner. Short, easy messages get only a light thought, and a model that goes on thinking after it is told to stop is remembered and treated accordingly. When room appears on the graphics card, I load the big model again by myself while nobody is waiting.",
    deep="Before I ask the big model, I now decide how strongly it should think. A message of at most twelve words that asks for no careful work gets a light thought and a third of the time. Questions that ask to prove, compare, solve or plan keep the strength you set.\n"
         "Some models do not stop when they are told to. If one stays silent for six seconds after the order, I remember it. From then on it gets a light thought for everything but careful work, and when it still passes its time I ask again at once instead of waiting twelve seconds more.\n"
         "The second half is about place. While less than 85 percent of the big model is on the graphics card, I look every half minute whether clearly more of it would fit. After four such looks in a row, with nobody waiting, I load it again. A reply, speech, typing, a browser task, a test or a full-screen program comes first. "
         "Then I rest for half an hour, and twice as long each time it brought nothing. A message you send during the loading waits a few seconds and is then answered.",
    before="A two-word message could take over a minute, because the model thought about it as long as about a hard one, passed its limit, was given twelve more seconds and was then asked again. A badly placed model stayed where it was until somebody loaded it again.",
    why="The first real log of my own performance showed it: with 43 of 53 layers on the card the writing was steady, but four of five replies let the first word wait for about a minute. The model had ignored its thinking budget and the order to stop.",
    cost="A light thought is a weaker one: a short question that is harder than it looks may get a shallower answer. Hard work is recognised by words, which is a rule and not understanding. Loading by myself uses the disk and the card for some seconds without being asked; one switch turns it off.",
    checked="The times are from five real replies before the change. The change itself is covered by tests with a scripted model: strength, time, the second request, each reason to stay still, and a message sent while the model loads. Nobody has yet measured a real model with it; the performance log will show whether the wait is shorter.",
    files=("src/arnold/llm/thinking.py", "src/arnold/core/placer.py", "src/arnold/chat.py", "src/arnold/core/selfwatch.py"),
    see=("part.governor", "version.0.78"),
    words="faster first word thinking time wait slow light thought strength graphics card reload by itself idle espera primeira palavra raciocínio mais rápido placa de vídeo recarregar",
    draw=(
        draw.system("From your message to the first word", "What decides how long you wait.",
                    [("you", "Your message", "Short, long, easy or hard.", "person", "ask"), ("look", "How hard is it?", "Length and a few words.", "filter", "ask"), ("know", "What I know", "Does this model stop in time?", "database", "ask"),
                     ("model", "Big model", "Thinks as strongly as asked.", "brain", "work"), ("clock", "Clock", "A third for easy ones.", "clock", "work"), ("again", "Ask again", "With a light thought.", "queue", "work"), ("word", "First word", "The wait is over.", "document", "end")],
                    [("you", "look"), ("look", "model", "strength"), ("know", "model", "", "control"), ("look", "clock", "time"), ("clock", "model", "stop", "control"), ("model", "word", "done"), ("model", "again", "goes on"), ("again", "word"), ("again", "know", "remember", "control")],
                    [("An easy message", [("look", "Judge", "Your message is short and asks for no careful work."), ("model", "Think a little", "The model is asked for a light thought."), ("word", "Answer", "The first word comes soon.")]),
                     ("A model that runs on", [("clock", "Time is up", "The model has used its time, and I tell it to stop."), ("model", "It goes on", "It keeps thinking all the same."), ("again", "Ask again", "I ask once more, with a light thought."), ("know", "Remember", "Next time I ask it for less from the start.")])],
                    [("ask", "Before"), ("work", "While it thinks"), ("end", "The answer")]),
        draw.chart("bar", "How long the first word took before", "Five replies of one model in 0.78, in the order they came.", ["First", "Second", "Third", "Fourth", "Fifth"], [("Seconds", [12.8, 58.3, 86.1, 65.1, 69.8])], source="my performance log, 29 December 2026"),
        draw.graph("Shall I load the model again?", "Every half minute, while it sits badly.", [("a", "Is anybody waiting?", "A reply, speech, typing, a film.", "decision"), ("b", "Does clearly more fit?", "At least 15 percent of its layers.", "decision"), ("c", "Four times in a row?", "Two minutes of room.", "decision"),
                                                                                              ("s", "Stay", "Nothing changes.", "end"), ("w", "Look again later", "In half a minute.", "end"), ("k", "Keep looking", "It may not last.", "end"), ("l", "Load it again", "Then rest for half an hour.", "end")],
                   [("a", "s", "yes"), ("a", "b", "no"), ("b", "w", "no"), ("b", "c", "yes"), ("c", "k", "no"), ("c", "l", "yes")], layout="flow"),
    ),
)
