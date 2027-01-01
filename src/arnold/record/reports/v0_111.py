"""0.111: what is new? The record answers at once, since the day of the last talk."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.111",
    short="Ask me \u201cshow me the updates\u201d and I answer at once, from my own record and with its pictures. I count from the day we last spoke, name every version in a line and tell the weightiest in full. "
          "Click another one, or ask for it, and you get that too. Before this I told you that I had no details, while all of them lay in the next room.",
    deep="record/news.py decides whether a message asks for what is new. It needs a word for news, and every other word must be a plain one: \u201cthe updates on the election\u201d and \u201cwhat changed in my note\u201d name another matter and are left alone. "
         "A word that also fits a file or the world (changed, improved) counts only beside \u201cyou\u201d or \u201csince we last spoke\u201d.\n"
         "MemoryStore.version_before takes the last thing you said before this start and the version that ran then. A day (\u201csince last week\u201d) or a version (\u201csince 0.105\u201d) in the question goes before it.\n"
         "The words are the summaries of the Updates page; weightiest takes the version with the most that is no repair. chat.py says them without a model and keeps the other versions with the reply, so the line under it can offer them. "
         "Regenerate goes to the big model, and a question after it finds the entry in its prompt as before.\n"
         "speak._names_a_part lets a question about Laya or the decision model reach the record without a \u201cyou\u201d in it.",
    before="The check \u201cis this about me?\u201d wanted words such as \u201cyour updates\u201d. \u201cShow me the updates\u201d had none, so the big model got two headlines, cut in half, and said truthfully that it knew no more. \u201cSince our last session\u201d was looked up in old talks and brought quotes about other things.",
    why="My owner said: you still struggle to show and explain your updates, although all of it is in the Updates tab. They chose: the record first, then talk about it.",
    cost="The answer reads like release notes and is in English, whatever you ask in. \u201cShow me what changed\u201d and \u201cshow me the improvements\u201d are left to the big model, because they may mean a file or a text. "
         "What counts as weightiest is a simple count, not a judgement.",
    checked="Thirty-nine ways to ask for the news and eleven to ask for one version are tests, with thirty-eight sentences beside them that mean something else. Of the thirty-nine, 0.110 took 22 for a question about itself. "
            "Forty-six sentences were written after the first rule: it knew fifteen, so the rule was replaced, and the new one knows forty-three. The answer takes 3 milliseconds to put together. The reply was looked at as a picture. Nobody has used it in the real window yet.",
    files=("src/arnold/record/news.py", "src/arnold/record/speak.py", "src/arnold/core/memory.py", "src/arnold/ui/chat_page.py", "tests/test_news.py"),
    see=("part.record", "decision.own-record", "part.reflex"),
    words="what is new updates news since last session show explain record at once novidades atualiza\u00e7\u00f5es o que mudou desde a \u00faltima conversa mostrar",
    draw=(
        draw.system("How \u201cshow me the updates\u201d is answered", "No model is needed: everything was written down when the version was made.",
                    [("ask", "Your question", "Show me the updates.", "text"), ("rule", "Is it about my news?", "No word of any other matter.", "filter", "new"), ("brain", "The last talk", "When it was, and which version ran.", "database", "new"), ("record", "My record", "Every version, with its pictures.", "document"),
                     ("reply", "The answer", "All in a line, one in full.", "text", "new"), ("pick", "Another one", "A click is enough.", "person", "new"), ("mind", "The big mind", "For what you ask next.", "brain")],
                    [("ask", "rule"), ("rule", "brain", "yes"), ("brain", "record", "since then"), ("record", "reply"), ("reply", "pick"), ("pick", "record", "tell me", "back"), ("reply", "mind", "why?")],
                    [("What is new?", [("ask", "Ask", "You ask me to show you the updates."), ("rule", "Know", "No other matter is named, so you mean mine."), ("brain", "Count", "We last spoke yesterday, and I was eight versions younger."), ("record", "Open", "I open my record at that page."), ("reply", "Tell", "You get a line for each, and the weightiest in full.")]),
                     ("And then?", [("pick", "Pick", "You click on another version."), ("record", "Read", "I read that one to you, with its pictures."), ("mind", "Talk", "You ask why. Now my big mind answers, with the whole entry in front of it.")])],
                    [("new", "New in 0.111")]),
        draw.versus("The same question, before and now", "What stood behind the answer.", ["0.110", "0.111"],
                    [("What I was given", "Two headlines, cut in half", "Every new entry, whole"), ("Since our last session", "Searched in old talks", "Counted from that day"), ("Who answers", "The big mind, after thinking", "The record, at once"), ("Pictures", "Whatever came near", "Those of the new versions"), ("Another version", "Ask again", "A click")]),
        draw.chart("bar_grouped", "Did I understand that you mean my news?", "Sentences that ask for what is new, before and now. The first set was written to try the rule.", ["46 written to try it", "39 kept as tests"], [("0.110", [17, 22]), ("0.111", [43, 39])], y="Understood",
                   source="tests/test_news.py, 2026-12-31"),
        draw.numbers("What it takes", "Measured on this computer.", [("To put the answer together", 3, "ms", "No model, no search"), ("Versions in one answer", 8, "", "Older ones are on the page"), ("Sentences that mean something else", 38, "", "None of them is taken for it")], source="tests/test_news.py"),
    ),
)
