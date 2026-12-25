"""Memory relevance beyond shared words (HANDOFF 3.2 #5): a question can need a fact it shares no word with.

"What's the weather like?" needs the city the user lives in; "dinner ideas?" needs the user's diet. The
facts a question does not need are still left out (a fact the model is not given cannot leak into a reply)."""
from __future__ import annotations

import pytest

from arnold.core import learn

FACTS = ["The user lives in Lisbon.",                          # 0
         "The user's favourite programming language is Rust.",  # 1
         "The user is vegetarian.",                            # 2
         "O usuário mora em Lisboa.",                          # 3
         "O usuário é alérgico a amendoim.",                   # 4
         "The user learned Rust from a book."]                 # 5


@pytest.mark.parametrize("asked, wanted", [
    ("What's the weather like today?", [0, 3]),
    ("Will it rain tomorrow?", [0, 3]),
    ("Como está o tempo hoje?", [0, 3]),
    ("What time is it?", [0, 3]),
    ("Any ideas for dinner tonight?", [2, 4]),
    ("O que eu posso comer no almoço?", [2, 4]),
    ("Find me a good restaurant near me", [0, 2, 3, 4]),
    ("Quanto tempo leva para aprender Rust?", [1, 5]),     # "how long": time, not the weather
    ("Which local model should I use?", []),               # "local" alone is not about where the user lives
    ("What is 2 + 2?", []),
])
def test_a_question_gets_the_facts_its_topic_needs(asked, wanted):
    assert learn.relevant_facts(FACTS, asked) == [FACTS[i] for i in wanted]
