"""0.105: what means the same is found in other words and in the other language; and the fast way of 0.104 works."""
from .. import draw
from . import Report

TRIAL = "scripts/memory_trial.py, the real models with an invented person, 57 messages, 2026-12-30"

REPORT = Report(
    version="0.105",
    short="I find what you told me when you ask in other words now, or in your other language. \u201cWhich wood is the hull?\u201d finds the larch you chose for the planks. "
          "A small search model does it, on the processor. The Memory page has a button that fetches it (309 MB). Without it I look for the same words, as before.",
    deep="past/meaning.py runs a third llama-server with EmbeddingGemma 2, on the processor only, so the big model loses nothing. The model turns a text into 256 numbers that lie near each other when the meanings do.\n"
         "What you told, what you asked and what I replied are kept apart, beside the facts and the passages of your notes. The numbers stand in arnold.db and go with the text they belong to. They are made between replies, never beside one.\n"
         "In a turn, one question costs about 30 ms, and after 450 ms I go on without it. How near a find must be depends on whose question it is: 0.70 for one about you, 0.73 where you are only spoken of, 0.78 for one about the world. "
         "A message that asks nothing gets nothing. Of two texts that say the same, one is enough. The big model then judges what stands beside the message.\n"
         "The fast way: 0.104 sent a field value that my own server refuses, so after the first message everything was thought about. The value is right now, and a refusal of that field costs only the field.",
    before="0.104 found the same words only. In the trial, 46 of 57 messages were answered right (47 before I made one check stricter), and nearly all the misses needed another word or the other language. "
           "The begun replies of 0.104 did not work with the real server at all, because I had changed one number after the last trial and only tests had seen it.",
    why="My owner asked for a memory that finds a thing however it is said, without getting slower.",
    cost="309 MB to fetch, about 640 MB of memory while I run (measured), and a few seconds of the processor after a long talk. There is no number that parts right finds from wrong ones: right ones had 0.71 to 0.87 and wrong ones up to 0.76. "
         "So now and then something that does not belong still stands beside a question, and the big model has to leave it out.",
    checked="The trial with the real models: 57 of 57 (28 told, then 29 asked again after the last change). I had tuned with those questions, so I wrote 31 new ones that the code had never seen: 30 right at the first try, 30 after the last change. "
            "First word after 0.7 to 1.1 s for nearly every kind of question. The search alone, on invented chats: 20 of 20 questions in other words among the first five, where words alone found none. "
            "Something would be laid beside 1 of 40 messages that need nothing; it was 10 before I looked at whether anything is asked. Nobody has pressed the button in the window yet, and the download itself has only been tested with a stand-in.",
    files=("src/arnold/past/meaning.py", "src/arnold/past/turn.py", "src/arnold/core/memory.py", "scripts/meaning_trial.py", "tests/test_meaning.py"),
    see=("part.memory", "next.recall", "chapter.recall"),
    words="meaning search embedding synonym other words language find vector similar significado sentido busca sin\u00f4nimo outras palavras idioma encontrar",
    draw=(
        draw.system("How I find what means the same", "Two searches look at once. The big mind judges what they bring.",
                    [("msg", "Your question", "In any words, in two languages.", "text"), ("ask", "Is something asked?", "A remark gets nothing.", "filter", "new"), ("words", "Same words", "Rare ones weigh most.", "lens"), ("mean", "Same meaning", "A small model, 30 ms.", "chip", "new"),
                     ("book", "The book", "What you told, with its numbers.", "database"), ("few", "A few quotes", "Each with its day.", "clock"), ("big", "The big mind", "Answers, or leaves them out.", "brain")],
                    [("msg", "ask"), ("ask", "words"), ("ask", "mean"), ("book", "words"), ("book", "mean"), ("words", "few"), ("mean", "few"), ("few", "big")],
                    [("Which wood is the hull?", [("msg", "Ask", "You say hull. In December you said planks."), ("words", "Words", "The word was never said. This search finds nothing."), ("mean", "Meaning", "A sentence about larch for the planks lies very near."), ("few", "Quote", "It goes beside your question, with its day."), ("big", "Answer", "Larch, because oak was too heavy.")]),
                     ("Why is the sky blue?", [("msg", "Ask", "This is about the world, and not about you."), ("mean", "Meaning", "Your blue boat is the nearest thing I have."), ("ask", "Too far", "For such a question that is not near enough."), ("big", "Answer", "So the boat stays out of it.")])],
                    [("new", "New in 0.105")]),
        draw.chart("bar_grouped", "Right answers in the trial", "The same messages before and after. The invented person told these things in other words.", ["Asked in English (13)", "Asked in Portuguese (6)", "About earlier talks (4)", "Never told (6)"], [("0.104", [7, 3, 3, 6]), ("0.105", [13, 6, 4, 6])], y="Questions answered right", source=TRIAL),
        draw.numbers("What it takes", "Measured on the processor of this computer.", [("One question", 30, "ms"), ("184 texts read", 6, "s"), ("Found in other words", 20, "of 20", "Among the first five; words alone found none."), ("Disturbed for nothing", 1, "of 40", "It was ten before.")], source="scripts/meaning_trial.py, invented chats, 2026-12-30"),
        draw.versus("The same question, two searches", "Neither is enough alone.", ["By words", "By meaning"], [("\u201cthe name of the kite\u201d", "Finds the rare word", "Finds it"), ("hull, for planks", "Nothing", "Finds it"), ("gatos, for cats", "Nothing", "Finds it"), ("Never said", "Knows that it is nothing", "Always has a nearest"), ("Without the model", "Works", "Off")]),
    ),
)
