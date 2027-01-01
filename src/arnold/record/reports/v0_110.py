"""0.110: what holds now, after months of talk: the keeper finds the old fact a new one ends, and quotes say what became of them."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.110",
    short="I now keep up with a life that changes. When you move, change jobs or finish something, I find the old fact among hundreds and end it, and an old quote tells me what became of it. "
          "I read your finished chats more than twice as fast. I was tried on four invented lives of five months each, in English and Portuguese. Of questions I had never seen I still miss about one in seven.",
    deep="past/keeper.py used to show the big model only the forty newest facts. Now _known picks those that belong to the chat being read, by meaning and by words, and the newest beside them, so a move after four months ends the old address. "
         "The form it must fill in is shown to it, which cut its thinking from 22 to 8.5 seconds a chat. A fact that replaces another carries it along: \u201cdrives line 12 (Before: drives a tram on line 7)\u201d. A trigger in the database takes those words away when the old fact is deleted.\n"
         "past/turn.py marks a quote whose fact was replaced (\u201cThat changed. What holds now: ...\u201d) or whose open plan is done. Days of the week and a hint about the language stand beside a message when the quotes are in the other language.\n"
         "llm/answer_now.py refuses a begun reply that says your message back on its first line: this model does that before it thinks aloud. A refused reply is asked again with thinking, and once more without; what comes then is taken, so it cannot go in circles. "
         "core/learn.py no longer lets facts about neighbours crowd out yours.",
    before="In a trial with eighteen facts nearly everything was found. After five invented months the keeper no longer saw what a new fact should replace, so I believed the old and the new at once. An old quote came without a word that it was over. And a refused reply whose thinking did not end was asked again and again, for minutes.",
    why="My owner said: you forget sometimes, and you bring up wrong things. A short test cannot show that, because both grow with time. So the test had to have months in it, and sentences nobody had tuned anything for.",
    cost="The keeper still needs some eight seconds of the big model for each finished chat, while you are away. A remark in one language does not bring up what you told me in the other, though a question does. One new fact can end only one older fact. "
         "Without the search model from the Memory page all of this is much weaker. Some Portuguese words come out wrong; that is the model, not my code.",
    checked="scripts/memory_months.py with the real models: about 25 chats of an invented person and 150 others around them, a restart, then about fifty questions. Each life was run once before anything was mended for it: 43 of 50 (with 0.109), 46 of 53, 42 of 49, and 43 of 50 for the fourth, after the mending for the other three. So mending cured what I had seen, and strangers' sentences go no better than before. "
            "With sentences known by then: 48 of 50, 48 of 53, 45 of 49 and 45 of 50. Two answers still told what was so once (a concert that was called off, an old job), and a job told without the word work was missed. The judge is code and kind; reading takes two to four more off a life. Nobody has lived with it for real months yet.",
    files=("src/arnold/past/keeper.py", "src/arnold/past/turn.py", "src/arnold/llm/answer_now.py", "scripts/memory_months.py", "scripts/memory_lives.py", "tests/test_months.py"),
    see=("part.memory", "next.recall", "decision.append-only"),
    words="months memory outdated fact replaced before what holds now keeper faster invented lives trial five months meses mem\u00f3ria mudou fato antigo substitu\u00eddo antes agora vidas inventadas teste",
    draw=(
        draw.system("How a new fact ends an old one", "Nothing is thrown away: the old one is marked, and the new one carries it.",
                    [("chat", "A finished chat", "You said: we moved last week.", "text"), ("known", "What I know near it", "By meaning and by words.", "lens", "new"), ("keeper", "The keeper", "Reads while you are away.", "brain"), ("check", "The check", "Your own words must prove it.", "filter"),
                     ("fact", "What holds now", "Carries what was before.", "database", "new"), ("old", "What held then", "Kept, but over.", "document"), ("quote", "An old quote", "Says what became of it.", "text", "new"), ("reply", "The answer", "The new address.", "speaker")],
                    [("chat", "known"), ("known", "keeper", "these facts"), ("chat", "keeper"), ("keeper", "check"), ("check", "fact", "proved"), ("fact", "old", "ends"), ("old", "quote", "marks"), ("fact", "reply"), ("quote", "reply")],
                    [("You moved", [("chat", "Talk", "You tell me that you moved last week."), ("known", "Look", "I look up what I know near that. Your old address is there, though it is months old."), ("keeper", "Read", "When you are away, my big mind reads the chat and says: this ends that."), ("check", "Prove", "My code looks for your own words. They are there."), ("fact", "Keep", "The new address holds now, and remembers the old one.")]),
                     ("You ask later", [("quote", "Find", "I find the day you told me of the old flat."), ("old", "See", "That fact is over."), ("fact", "Mark", "So the quote gets a line beside it: that changed, and this holds now."), ("reply", "Answer", "You hear the new address.")])],
                    [("new", "New in 0.110")]),
        draw.chart("bar_grouped", "Four invented lives, five months each", "The first bar is the honest one: nobody had seen the questions.", ["Life 1 (50)", "Life 2 (53)", "Life 3 (49)", "Life 4 (50)"], [("At first sight", [43, 46, 42, 43]), ("After the mending", [48, 48, 45, 45])], y="Right",
                   source="scripts/memory_months.py, 2026-12-31. Life 1 at first sight with 0.109"),
        draw.versus("What I did with an old fact", "The same life, before and after.", ["Before", "Now"], [("Facts the keeper sees", "The 40 newest", "Those near the chat, and the newest"), ("A new address", "The old and the new at once", "The new one, the old one marked"), ("An old quote", "Sounds as if it still held", "Says what changed since"),
                                                                                                          ("A finished plan", "Still to do", "Done or given up since"), ("Reading one chat", "22 seconds", "8.5 seconds")]),
        draw.numbers("What it was tried with", "All of it invented.", [("Lives", 4, "", "Three of them written after the code"), ("Months in each", 5, "", "The keeper reads after every month"), ("Chats in each", 175, "", "About 25 of the person, 150 around them"), ("Questions in all", 202, "", "In English and Portuguese")],
                     source="scripts/memory_lives.py"),
    ),
)
