"""0.117: no thought before telling what was just looked up or drawn, and no guess before a search."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.117",
    short="When I have looked something up on the web, or a drawing you asked for is finished, I now tell you about it at once instead of thinking first. In the trial the first word after a search came after 1.4 to 3.6 seconds, before it took 7 to 21. "
          "And I no longer guess before I search, so my answers stop beginning with an apology for the guess.",
    deep="My big model cannot be told to stop thinking. Since 0.89 an easy question is answered at once because I write the first empty line of the reply myself (llm/answer_now.py). Two kinds of turns were left out, because nobody had tried them: those with a web search, and those where a visual is drawn first.\n"
         "scripts/begun_trial.py tried them. It sends messages through my real chat with invented web pages, then sends the very same prompt again with the reply begun. Now chat._begins asks only whether the question is easy: twelve words at most, and nothing to count, compare, weigh or program (thinking.at_once). Everything else still thinks first.\n"
         "Before a search the small model used to guess. It cannot know what has to be looked up, and the big one then spent its first sentence on taking the guess back. chat._start_opener now says a fixed line.\n"
         "answer_now.recites throws away a begun reply that reads out my instructions. It took facts from a web page for such a recital. Everything between the marks of a web result is left out of that comparison now; the warning around it is not.",
    before="A search was followed by 3 to 15 seconds of thought about pages that already held the answer. A drawing of 20 to 60 seconds was followed by 5 to 15 more. The small model guessed while the web was being read.",
    why="The late first word is the most frequent trouble in my owner's conversations. The log of the newest one showed where it came from this time: four of the five slow replies were \u201cshow me\u201d requests, one was a long thought, and none was a web search.",
    cost="A short question that is harder than it looks may get a hasty answer, now also about web pages. The drawing itself is as slow as before, and it is now the largest part of the wait. "
         "Two invented pages that contradicted common knowledge were believed in some runs and doubted in others, with a thought and without one.",
    checked="Real models and invented pages. With the reply begun, 16 of 16 answers after a search that were asked both ways were as good as after a thought, and 6 of 6 beside a drawing, judged by code and read by eye: a missing answer was called missing, and an order hidden in a page was not followed. "
            "Then the changed chat itself, all eight messages. Nobody has used it in the real window yet.",
    files=("src/arnold/chat.py", "src/arnold/llm/answer_now.py", "scripts/begun_trial.py", "tests/test_cortex_chat.py", "tests/test_answer_now.py"),
    see=("chapter.direct", "chapter.own", "decision.thinking-ends", "decision.first-take"),
    words="first word slow fast web search drawing show me thinking at once guess first take begun reply trial seconds lento r\u00e1pido pesquisa web desenho pensar palpite",
    draw=(
        draw.system("Found, so said", "What happens between your question and my first word when I search the web.",
                    [("ask", "Your question", "Short and easy.", "text"), ("small", "Small mind", "Says that it looks it up.", "speaker"), ("web", "Web search", "Pages, cleaned and fenced.", "globe"),
                     ("easy", "Easy?", "Nothing to count or weigh.", "filter", "new"), ("big", "Big mind", "Reads the pages and answers.", "brain"), ("think", "Thought", "Only when it needs care.", "gear")],
                    [("ask", "small"), ("ask", "web"), ("web", "easy"), ("easy", "big", "yes: at once"), ("easy", "think", "no"), ("think", "big")],
                    [("An easy question", [("ask", "Ask", "You ask who won a race this year."), ("small", "Say so", "The small mind says that it looks it up, and guesses nothing."), ("web", "Search", "Two pages come back."), ("easy", "Decide", "There is nothing to count or to weigh."), ("big", "Answer", "The big mind tells you what stands there, with its source.")]),
                     ("One that needs care", [("ask", "Ask", "You ask which of two boats is better for you."), ("web", "Search", "The pages come back."), ("easy", "Decide", "This has to be weighed up."), ("think", "Think", "So it thinks first, as before."), ("big", "Answer", "Then it answers.")])],
                    [("new", "New in 0.117")]),
        draw.chart("bar_grouped", "First word after a web search", "The same five messages, before and after.", ["Race", "Capital", "Library", "Telescope", "Tram"],
                   [("0.116", [10.8, 17.7, 9.1, 9.5, 7.2]), ("0.117", [3.6, 1.5, 1.7, 1.6, 1.4])], unit="s", source="scripts/begun_trial.py, one run each, real model, invented pages"),
        draw.chart("bar_grouped", "First word when a drawing was asked for", "The drawing comes first, and it is now most of the wait.", ["Violin string", "Water cycle", "Planets"],
                   [("0.116", [73.6, 34.6, 60.8]), ("0.117", [59.2, 23.8, 35.2])], unit="s", source="scripts/begun_trial.py, one run each; drawing times differ from run to run"),
        draw.versus("While the web is searched", "What the small mind says, and what the big one makes of it.", ["0.116", "0.117"],
                    [("The small mind", "Guesses the answer", "Says that it looks it up"), ("The big mind hears", "The guess", "Only the pages"), ("The reply begins with", "\u201cMy guess was wrong\u201d", "The answer")]),
    ),
)
