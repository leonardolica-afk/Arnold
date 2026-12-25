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


FAMILY = ["The user lives in Porto.",                          # 0
          "The user's wife is called Ana.",                    # 1
          "The user has two daughters.",                       # 2
          "A namorada do usuário gosta de jazz.",              # 3
          "The user works as a nurse."]                        # 4


@pytest.mark.parametrize("asked, wanted", [
    ("What should I wear today?", [0]),                     # 0.40: what to wear depends on the weather there
    ("Do I need an umbrella?", [0]),
    ("O que eu visto hoje?", [0]),
    ("Gift ideas for our anniversary?", [1, 2, 3]),         # a gift or an anniversary: the people close to them
    ("Me dá uma ideia de presente de aniversário", [1, 2, 3]),
    ("Plan a birthday party", [1, 2, 3]),
    ("Wear and tear on car tyres", []),                     # "wear" alone is not about clothes
    ("What is a good present tense exercise?", []),         # nor "present" alone
])
def test_clothes_and_gifts_get_the_facts_they_need(asked, wanted):
    assert learn.relevant_facts(FAMILY, asked) == [FAMILY[i] for i in wanted]
