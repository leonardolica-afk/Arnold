"""0.107: something earlier is brought up without being asked for, and Arnold keeps a diary."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.107",
    short="You no longer have to ask me to remember. Say that you need a ladder, and I say that yours is at the neighbour's. I do it only when something you told me really belongs to what you say now, "
          "and \u201cNot relevant\u201d under the reply stops it for good. And I keep a diary: a few lines about each day we talked, which you can read and erase.",
    deep="past/turn.py looks at every message for the local model, also at a remark. Something earlier comes along only if it is near in meaning (0.78 or more) and shares a word that is not an everyday one, or if a name you gave is in both. "
         "At most two quotes and 700 letters, never twice in one chat, never what you sent away. If something was left open there, that goes along too. The model is told to say it where it changes what you should do, and to leave it out otherwise. "
         "Under the reply stands \u201cRelated\u201d with the chat and the day.\n"
         "The diary is written by past/keeper.py when a day is over and you are away: at most 110 words are asked for, in my own voice, and up to three opinions I gave, each with my exact words behind it. "
         "Code drops every sentence with a private matter, and every name or figure that did not come up. I read it when you ask how my week was, and my earlier opinion when you ask what I think of the same thing again.\n"
         "The diary is never a source for facts about you. Erase a day and it stays empty. Delete a chat, and the page of that day goes with it and is written again without it. An online model gets neither, whatever the switches say.",
    before="I looked back only when a message asked something. \u201cI want to clean the gutters, so I need a ladder\u201d got advice about ladders, although you had told me where yours was. Asked how my day was, I had nothing to tell.",
    why="My owner wanted it from the first day of the plan: \u201cIt brings it up itself\u201d, and a diary of my own. Research warned that memory in the wrong place does more harm than none, so the bar came first and was measured.",
    cost="About a third of a second more before the first word when something is brought up. Without the search model only names bring something up. Of 22 messages that had something behind them, 13 get it; the others stay without: I would rather be silent than wrong. "
         "The diary costs one request to the big model for each day of talk.",
    checked="The bar was set with 22 messages that belong to something said and 70 ordinary ones. Of the 70 five got something: four spoke of the same thing as before, one did not belong (a film about pilots, beside a friend who is one). Near alone would have been 11. Then the real models and an invented person: 30 of 37 at the first run, 36 of 37 at the second, and 21 of 21 messages written afterwards that the code had never seen. After the last change 25 of 27 and 20 of 21. "
            "The questions of the earlier versions again: 29 of 29, 31 of 31, and 26 of 26 for the keeper. 81 new tests. A plain remark such as \u201cThe bus was late again\u201d is answered after 0.2 s; it took 6, because the small mind guessed first and the big one thought about the guess. Nobody has lived with it yet. Whether it is welcome or a nuisance after a week, only my owner can say.",
    files=("src/arnold/past/turn.py", "src/arnold/past/keeper.py", "src/arnold/past/search.py", "src/arnold/core/memory.py", "src/arnold/ui/memory_page.py", "tests/test_by_itself.py"),
    see=("part.memory", "next.recall", "decision.only-your-words", "chapter.recall"),
    words="unasked by itself bring up related not relevant diary journal page day opinion how was your day di\u00e1rio sozinho lembrar sem pedir relacionado opini\u00e3o como foi seu dia",
    draw=(
        draw.system("When I bring something up", "Two things must hold before anything is laid beside your message.",
                    [("say", "What you say", "A remark, no question.", "text"), ("near", "Near in meaning?", "The small search model.", "lens"), ("word", "A name or rare word?", "In both of them.", "filter", "new"), ("before", "Brought up before?", "Or sent away by you?", "lock", "new"),
                     ("book", "Our talks", "Your own words.", "database"), ("mind", "The big mind", "Says it, or leaves it.", "brain"), ("under", "Related", "The chat, the day, and a no.", "eye", "new")],
                    [("say", "near"), ("book", "near"), ("near", "word"), ("word", "before"), ("before", "mind"), ("mind", "under")],
                    [("The ladder", [("say", "Today", "You want to clean the gutters and need a ladder."), ("near", "Search", "Weeks ago you noted that the ladder is at your neighbour's."), ("word", "Compare", "The word ladder is in both."), ("before", "Look", "I have not said it in this chat, and you never sent it away."), ("mind", "Answer", "Yours is at the neighbour's. Get it back first.")]),
                     ("A good day", [("say", "Today", "You had a good day at the office."), ("near", "Search", "Near to it stands your stiff back after a day at the desk."), ("word", "Compare", "They share only the word day, and everybody says that. Nothing is brought up.")])],
                    [("new", "New in 0.107")]),
        draw.chart("bar_grouped", "Why one sign is not enough", "Messages beside which something would be laid, by which rule is used.", ["Belongs together (22)", "Ordinary (70)"], [("Near alone", [16, 11]), ("Near and a word in common", [13, 5])], y="Messages",
                   source="Measured on 2026-12-30 with the search model and invented messages; near means 0.78 or more"),
        draw.graph("A page of my diary", "Written once for every day of talk.", [("a", "The day is over", "And you are away.", "start"), ("b", "Write", "The big mind, 110 words at most."), ("c", "Did it come up?", "Every name and figure.", "decision"), ("d", "Out", "Private or made up.", "end"), ("e", "The page", "With the opinions I gave."), ("f", "You ask me", "How was your week?", "end"), ("g", "You erase it", "It stays empty.", "end")],
                   [("a", "b"), ("b", "c"), ("c", "d", "no"), ("c", "e", "yes"), ("e", "f"), ("e", "g")]),
        draw.versus("Three things I keep", "And what each of them is good for.", ["Your words", "Facts about you", "My diary"], [("Who wrote it", "You", "I, with your quote", "I"), ("Answers", "What did I say?", "Who are you?", "How was it with us?"), ("Proves a fact?", "Yes", "Points to your words", "Never"), ("To an online model", "Only if you allow it", "Only if you allow it", "Never"), ("Take it back", "Delete the chat", "Forget", "Forget this day")]),
    ),
)
