"""The Conversational Cortex (bicameral mind, stage 1): routing, the opener guard and the prompts (pure)."""
from __future__ import annotations

import pytest

from arnold.cortex import guard, prompts
from arnold.cortex.route import Route, is_small_talk, route


@pytest.mark.parametrize("text", ["hi", "Hello Arnold!", "thanks!", "how are you?", "ok cool 👍", "bom dia",
                                  "tudo bem?", "valeu Arnold", "good morning, Arnold", "haha nice",
                                  "obrigado, você é demais", "see you later!"])
def test_small_talk_in_both_languages_goes_to_the_cortex(text):
    assert is_small_talk(text), text
    r = route(text)
    assert isinstance(r, Route) and r.by == "cortex" and not r.opener, (text, r)


@pytest.mark.parametrize("text, kwargs", [
    ("what is the capital of France?", {}),
    ("yes", {"last_reply": "Should I search the web?"}),
    ("sim", {}),
    ("no thanks", {"last_reply": "Should I search?"}),
    ("ok", {"last_reply": "Want me to draw it as a bar chart?"}),
    ("hi", {"planned": True}),
    ("hi Arnold, thanks so much, you are the best friend", {}),       # ten words: not a quick reply
    ("Arnold?", {}),
    ("hello, what is 2+2", {}),
])
def test_questions_answers_and_planned_turns_go_to_the_model(text, kwargs):
    r = route(text, **kwargs)
    assert r.by == "model", (text, kwargs, r)


def test_slow_turns_get_an_opener_and_switches_turn_parts_off():
    r = route("who won the 2022 world cup?", slow="search")
    assert r.by == "model" and r.opener and "search" in r.why
    assert not route("who won the 2022 world cup?", slow="search", openers=False).opener
    assert not route("who won the 2022 world cup?").opener          # not slow: the model alone
    assert route("hi", small_talk=False).by == "model"


def test_the_guard_refuses_numbers_new_names_and_links():
    assert guard.clean("Let me look that up for you!", "who won") == "Let me look that up for you!"
    assert guard.clean("It was Argentina, 3-3.", "who won the world cup") == ""
    assert guard.clean("Argentina, probably!", "who won the world cup") == ""
    assert guard.clean("Searching for Brazil now.", "president of brazil") == "Searching for Brazil now."
    assert guard.clean("see https://x.y for more", "hi") == ""
    assert guard.clean("**Sure thing!** I'm on it.", "draw a chart") == "Sure thing! I'm on it."
    long = " ".join(["word"] * 40) + "."
    cut = guard.clean("Hold on a second. " + long, "hi")
    assert cut == "Hold on a second."
    assert guard.clean(long, "hi") == ""


def test_fallbacks_speak_the_users_language():
    pt = guard.fallback("search", True)
    assert pt != guard.fallback("search", False) and "pesquis" in pt.lower()
    assert "draw" in guard.fallback("visual", False).lower()
    assert guard.fallback("thinking", False)
    assert guard.fallback("anything else", False)                    # never empty


def test_the_opener_prompt_gives_only_the_message_and_the_action():
    system = prompts.system("Arnold", 60, "Sam", "Portuguese", ["never use emojis"])
    for needed in ("Arnold", "Sam", "Portuguese", "never use emojis"):
        assert needed in system, needed
    low = system.lower()
    assert "facts" in low and "numbers" in low and "dates" in low and "names" in low
    action = prompts.action_line("search", "president of brazil", "", False)
    assert "president of brazil" in action and "search" in action.lower()
    msgs = prompts.opener_messages(system, "who is the president of brazil?", action)
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "who is the president of brazil?" in msgs[1]["content"] and action in msgs[1]["content"]
    history = [{"role": "user", "content": "earlier question"}, {"role": "assistant", "content": "earlier answer"}]
    talk = prompts.small_talk_messages(system, history * 5, "thanks!")
    assert talk[0]["role"] == "system" and talk[-1] == {"role": "user", "content": "thanks!"}
    assert len(talk) == 1 + 6 + 1                                    # the last six messages only
    assert "Portuguese" in prompts.action_line("visual", "", "line chart", True)
    assert "line chart" in prompts.action_line("visual", "", "line chart", False)
