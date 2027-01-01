"""0.114: the search model as a part of its own in the Overview, and no graphics memory for models that do not use the card."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.114",
    short="The small model that finds things by meaning has its own place in the Overview now, tied to the Hippocampus. There you see how much it has read, switch it off, restart it, fetch it, or choose another search model. "
          "One that nobody has tested is marked so, and I measure it before I use it. And my two small helpers no longer hold graphics memory that they never used. "
          "I also know better when you ask about a part of me, and show the nearest picture when none has every word.",
    deep="past/meaning.py runs the search model in a server of its own. It turns a text into numbers; near numbers mean near meanings. It answers nothing and writes nothing.\n"
         "My limits for \u201cnear enough\u201d were set with EmbeddingGemma 2, and other models count differently. So another one first reads twelve questions and twelve sentences that belong together, all invented. measure finds how near two strangers are to it, and on_scale brings its numbers to mine. If it brings fewer than four of them together, it is not used, and the Overview says why.\n"
         "Each family of search models is asked in the words it was made with (way_of). Another model reads everything again, because the numbers of two models cannot be compared.\n"
         "The processor stays the rule. The graphics card can be chosen: it takes about 0.5 GB from the big model, and only when there is room.\n"
         "models/runtime.py hides the card from every server that runs on the processor. The load report used to open it, only to describe it, and kept 172 MB each time.\n"
         "speak.of_arnold leaves out to whom something shall be explained before it asks whether a question is about me. news.pointed finds \u201cthe second one\u201d in the list I just read. sources._lacks takes a title that names the thing and at least half of the words; a person's name has to be whole.",
    before="The search model was a button on the Memory page. The Overview did not show it, another one could only be set in a file, and that did nothing while a model ran. A small search model in the library could even have been taken for the small mind.",
    why="My owner asked what this 309 MB model is, and whether it can be a part to configure in the Overview. They chose a part beside Memory, tested models first and others with a warning, and the processor as the rule.",
    cost="My scale makes another model usable, not equal. With the two small ones I tried, something wrong came up beside 4 of 40 messages instead of 1, and a question in the other language often found the wrong sentence first. "
         "The card reads 96 texts in 0.8 s instead of 14, but a single question, which is what you wait for, gains only some 15 thousandths of a second.",
    checked="Three real search models, on invented sentences: changed while running, on the processor, on the card and back. The memory of the card was read before, during and after: 172 MB for each server on the processor before, 0 now. "
            "Tests for the scale, for a model that fails, for the links and the switches, and pictures of the Overview in three sizes. The real models were asked sixteen questions like those of my owner's last talk, with invented data: three went wrong in ways no test had, and came right after the repair. Nobody has used the new part in the real window yet.",
    files=("src/arnold/past/meaning.py", "src/arnold/ui/overview_page.py", "src/arnold/models/choices.py", "src/arnold/models/runtime.py", "tests/test_search_model.py", "src/arnold/record/speak.py"),
    see=("part.memory", "part.overview", "decision.no-second-tenant", "chapter.show"),
    words="search model embedding embeddinggemma 309 mb meaning entorhinal cortex hippocampus overview node choose untested graphics card vram processor modelo de busca significado mem\u00f3ria placa de v\u00eddeo",
    draw=(
        draw.system("How I find by meaning", "The search model stands between your words and my memory.",
                    [("say", "Your message", "In your words, in either language.", "text"), ("ent", "Entorhinal Cortex", "The search model: text into numbers.", "lens", "new"), ("hip", "Hippocampus", "What you said, facts, notes.", "database"),
                     ("bar", "Near enough?", "Below the limit, nothing comes.", "filter"), ("big", "The big mind", "Reads what was found.", "brain"), ("check", "Own check", "Twelve known pairs.", "gear", "new")],
                    [("say", "ent"), ("hip", "ent", "is read once"), ("ent", "bar"), ("bar", "big"), ("check", "ent", "another model")],
                    [("A question", [("say", "Ask", "You ask which wood is good for the hull."), ("ent", "Numbers", "The search model turns the question into numbers."), ("hip", "Compare", "Everything you told me has its numbers already."), ("bar", "Near enough", "The sentence about larch for the planks is near, although no word is the same."), ("big", "Answer", "The big mind gets that sentence beside your question.")]),
                     ("Another model", [("ent", "Choose", "You choose another search model in the Overview."), ("check", "Measure", "It has to bring known questions and sentences together."), ("bar", "Scale", "Then I bring its numbers to my scale, so that my limits hold."), ("hip", "Read again", "It reads everything again, in the background.")])],
                    [("new", "New in 0.114")]),
        draw.chart("bar_grouped", "Three search models on the same questions", "Finding more and disturbing less: the tested one is ahead in both.", ["Right one came first", "Something wrong came up"],
                   [("EmbeddingGemma 2", [65, 2.5]), ("bge-small", [30, 10]), ("MiniLM", [40, 10])], unit="%", source="scripts/meaning_trial.py: 20 questions; 40 messages where nothing belongs"),
        draw.chart("bar_grouped", "What a processor server took of the card", "It never used this memory.", ["Small mind", "Search model"], [("0.113", [172, 172]), ("0.114", [0, 0])], unit="MB",
                   source="measured with the search model's server; the small mind starts the same way"),
        draw.versus("Processor or graphics card?", "For the search model, as measured.", ["Processor", "Graphics card"],
                    [("One question", "22 ms", "8 ms"), ("Reading 96 texts", "14 s, in the background", "0.8 s"), ("Taken from the big model", "Nothing", "About 0.5 GB"), ("When the card is full", "Does not matter", "Stays on the processor")]),
    ),
)
