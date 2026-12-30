"""The Conversational Cortex (bicameral mind, stage 1): routing, the opener guard and the prompts (pure)."""
from __future__ import annotations

import re

import pytest

from arnold.cortex import guard, prompts
from arnold.cortex.route import Route, is_small_talk, portuguese, route


@pytest.mark.parametrize("text", ["hi", "Hello Arnold!", "thanks!", "how are you?", "ok cool 👍", "bom dia",
                                  "tudo bem?", "valeu Arnold", "good morning, Arnold", "haha nice",
                                  "obrigado, você é demais", "see you later!", "thanks, that helps",
                                  "very helpful, thank you", "valeu, ajudou muito"])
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


# Found in the real check (scripts/cortex_check.py, Qwen2.5-1.5B on the CPU): 8 of 10 openers were refused, most
# for numbers and names the user had given, and the kept ones narrated ("The user asks about ...").
def test_the_guard_keeps_numbers_and_names_the_user_gave():
    assert guard.clean("I'm looking up who was the president of the USSR in 1960.",
                       "show me who was the president of the USSR in 1960") != ""
    assert guard.clean("Your 3D globe with Asia highlighted is coming up.",
                       "draw me a 3d globe with asia highlighted.") != ""
    assert guard.clean("Okay, drawing wages versus productivity since the 60s.",
                       "can you show me wages vs the productivity since the 60s") != ""
    assert guard.clean("I'm drawing a graph of Brazil's population.",
                       "show me a graph of the population of Brazil") != ""
    assert guard.clean("You asked about the Eiffel Tower's height, let me think.", "how tall is the Eiffel Tower") != ""
    assert guard.clean("It was 1961, I think.", "who was the president in 1960") == ""      # a number not given
    assert guard.clean("About 330 metres, I believe.", "how tall is the Eiffel Tower") == ""


def test_the_guard_refuses_answers_and_narration():
    assert guard.clean("Yes, Lula is!", "is Lula the president?") == ""
    assert guard.clean("Sim, é o Lula.", "o Lula é o presidente?") == ""
    assert guard.clean("Nope, not Lula.", "is Lula the president?") == ""
    assert guard.clean("The user asks about the war in Sudan.", "tell me about the war in Sudan") == ""
    assert guard.clean("O usuário quer saber do Brasil.", "quem é o presidente do Brasil?") == ""
    assert guard.clean("Entendido, já estou pesquisando.", "quem é o presidente do Brasil?") != ""
    assert guard.clean("Agradeço a pergunta! Ainda estou procurando.", "qual é a capital da Hungria?") != ""


def test_the_prompts_speak_as_arnold_in_the_first_person():
    system = prompts.system("Arnold", 50, "", "", [])
    assert "first person" in system and "quick voice" not in system and "mind" not in system
    for slow, query, kind in (("search", "president of brazil", ""), ("visual", "", "globe"), ("thinking", "", "")):
        action = prompts.action_line(slow, query, kind, False)
        assert "Arnold" not in action and "mind" not in action and "you are" in action.lower(), action
    assert "first person" in prompts.voice("Arnold", 50, "", "", []).lower()


def test_portuguese_small_talk_is_answered_in_portuguese():
    # the real check: "valeu!" and "obrigado" got English replies from the 1.5B model
    for text in ("valeu!", "obrigado", "tchau", "beleza", "e ai", "boa noite Arnold", "oi, tudo bem?"):
        assert portuguese(text), text
    for text in ("thanks!", "hi", "ok perfect", "Hello Arnold", "good night"):
        assert not portuguese(text), text
    assert "Reply in Portuguese." in prompts.small_talk_messages("sys", [], "valeu!", portuguese=True)[0]["content"]
    assert "Portuguese" not in prompts.small_talk_messages("sys", [], "thanks!")[0]["content"]


def test_fallbacks_speak_the_users_language():
    pt = guard.fallback("search", True)
    assert pt != guard.fallback("search", False) and "pesquis" in pt.lower()
    assert "draw" in guard.fallback("visual", False).lower()
    assert len({guard.fallback("search", False, n) for n in range(3)}) == 3      # another one each time
    assert guard.fallback("thinking", False) == ""                   # the screen shows that it thinks: no announcement


def test_the_opener_prompt_gives_only_the_message_and_the_action():
    system = prompts.system("Arnold", 60, "Sam", "Portuguese", ["never use emojis"])
    for needed in ("Arnold", "Sam", "Portuguese", "never use emojis"):
        assert needed in system, needed
    low = system.lower()
    assert "facts" in low and "numbers" in low and "dates" in low and "names" in low
    action = prompts.action_line("search", "president of brazil", "", False)
    assert "president of brazil" in action and "search" in action.lower()
    voice = prompts.voice("Arnold", 60, "Sam", "Portuguese", ["never use emojis"])
    for needed in ("Arnold", "Sam", "Portuguese", "never use emojis", "British"):
        assert needed in voice, needed
    msgs = prompts.take_messages(voice, "and in winter?", "search", earlier=("why is the sky blue?", "Scattered light."))
    assert [m["role"] for m in msgs] == ["system"] + ["user", "assistant"] * 3 + ["user"]       # three examples, then the message
    assert "why is the sky blue?" in msgs[-1]["content"] and "Scattered light." in msgs[-1]["content"]
    assert "and in winter?" in msgs[-1]["content"] and "look it up on the web" in msgs[-1]["content"]
    assert prompts.take_messages(voice, "hi", "thinking")[-1]["content"] == "hi"
    history = [{"role": "user", "content": "earlier question"}, {"role": "assistant", "content": "earlier answer"}]
    talk = prompts.small_talk_messages(system, history * 5, "thanks!")
    assert talk[0]["role"] == "system" and talk[-1] == {"role": "user", "content": "thanks!"}
    assert len(talk) == 1 + 6 + 1                                    # the last six messages only
    assert "Portuguese" in prompts.action_line("visual", "", "line chart", True)
    assert "line chart" in prompts.action_line("visual", "", "line chart", False)


def test_small_talk_goes_to_the_cortex_beside_a_thinking_model():
    # Real window, 0.34: with a thinking 27B every turn was "slow", so no small talk ever reached the Cortex.
    for text in ("hi Arnold", "valeu!", "boa noite Arnold"):
        r = route(text, slow="thinking")
        assert r.by == "cortex" and not r.opener, (text, r)
    assert route("hi", slow="search").by == "model"          # a search was asked for: the model's job
    assert route("hi", slow="visual").by == "model"
    assert route("what is the capital of France?", slow="thinking").opener


def test_an_opener_never_says_its_own_name():
    # Real window, 0.34: "Agradeço sua boa noite, Arnold." passed because the user had written "Arnold".
    given = "boa noite Arnold Right now you are thinking it over."
    assert guard.clean("Agradeço sua boa noite, Arnold. Até amanhã.", given, own="Arnold") == ""
    assert guard.clean("Let me look that up, Arnold's way.", "Arnold look it up", own="Arnold") == ""
    assert guard.clean("Let me think about that, Sam.", "hi I am Sam", own="Arnold") == \
        "Let me think about that, Sam."


def test_small_talk_reaches_the_cortex_without_its_own_name_and_with_the_language_last():
    # Real window and real 1.5B, 0.34: "boa noite Arnold" got "Goodnight, Arnold!" (the user called by its own
    # name), and Portuguese thanks after an English history got English replies 10 times in 30. Without the name
    # and with the language asked again in the line itself: 0 and 1 in 30 (the one was Portuguese too).
    msgs = prompts.small_talk_messages("sys", [{"role": "user", "content": "hi Arnold"}], "boa noite Arnold",
                                       portuguese=True, own="Arnold")
    assert msgs[-1] == {"role": "user", "content": "boa noite\n\n(Reply in Portuguese.)"}
    assert msgs[1] == {"role": "user", "content": "hi Arnold"}               # the history is left as it was
    assert "Reply in Portuguese." in msgs[0]["content"]
    for text, sent in (("hi Arnold!", "hi!"), ("thanks, Arnold, you rock", "thanks, you rock"),
                       ("Arnold, bom dia", "bom dia"), ("good morning", "good morning")):
        assert prompts.small_talk_messages("sys", [], text, own="Arnold")[-1]["content"] == sent, text
    assert prompts.small_talk_messages("sys", [], "hi Arnold")[-1]["content"] == "hi Arnold"   # no name given


def test_an_opener_loses_a_quote_left_open():
    # Real window, 0.34: 'I am searching for "who is the current president of Brazil.' (the model copied the
    # action line's quotes and ended without closing them)
    given = 'who is the current president of Brazil? Right now you are searching the web for "current president".'
    assert guard.clean('I am searching for "who is the current president of Brazil.', given) == \
        "I am searching for who is the current president of Brazil."
    assert guard.clean('Let me search for "current president".', given) == 'Let me search for "current president".'


@pytest.mark.parametrize("line", [
    "Encontrei sites sobre passagens aéreas de São Paulo para Lisboa. Estou lendo agora.",
    "Descobri páginas sobre voos de São Paulo para Lisboa e estou lendo.",
    "Achei algumas páginas sobre isso, lendo agora.",
    "Starting with how the hydrogen bonds hold the molecules apart.",
    "Now I'm weighing the lattice against the liquid.",
])
def test_progress_lines_may_begin_with_what_is_being_done(line):
    # real 1.5B, 0.35: good progress lines refused for their first word alone
    given = "quanto custa um voo de São Paulo para Lisboa? hydrogen bonds"
    assert guard.clean(line, given) == line


def test_a_progress_line_cannot_state_the_number_its_material_gave():
    material = "Ice is about 9% less dense than water."
    given = f"why does ice float on water? {re.sub(r'[0-9]', '', material)}"
    assert guard.clean("I'm working out why ice is 9% less dense.", given) == ""


def test_the_progress_prompt_carries_what_was_said_and_the_material():
    sent = prompts.progress_messages("SYSTEM", "why does ice float?", ["Ice floating, good one."],
                                     "hydrogen bonds hold the molecules apart", "thinking", portuguese=True)
    assert [m["role"] for m in sent] == ["system", "user"]
    body = sent[1]["content"]
    assert "why does ice float?" in body and "Ice floating, good one." in body
    assert "hydrogen bonds hold the molecules apart" in body and "a draft, may be wrong" in body
    assert "do not say any number" in body and body.endswith("(Reply in Portuguese.)")
    results = prompts.progress_messages("SYSTEM", "q", ["Looking."], "- Brazil (example.org)", "results")
    assert "untrusted" in results[1]["content"] and "- Brazil (example.org)" in results[1]["content"]


def test_a_line_may_begin_with_the_but_not_with_a_name_after_it():
    given = "Show me how voice input becomes an answer. diagram"
    assert guard.clean("The diagram is up, and I'm explaining it now.", given) != ""
    assert guard.clean("The president is Lula.", given) == ""


@pytest.mark.parametrize("said,heard", [
    ("I'm considering why ice floats on water.", "Let me work out why ice floats on water."),
    ("I'm pondering how tall the Eiffel Tower is.", "Let me work out how tall the Eiffel Tower is."),
    ("I am considering the physics behind sky color and sunsets.", "Let me look at the physics behind sky color "
                                                                  "and sunsets."),
    ("I'm thinking about what makes onions sting.", "Let me work out what makes onions sting."),
    ("I'm crafting a short poem about autumn in Porto.", "I'm crafting a short poem about autumn in Porto."),
    ("I'm thinking of composing a poem.", "I'm thinking of composing a poem."),
])
def test_the_stock_im_considering_becomes_an_active_line(said, heard):
    # the owner, 0.34: the small model "is most of the time just saying 'ok i will think about this'"; the real
    # 1.5B began 6 of 24 openers with "I'm considering" or "I'm pondering"
    given = "why does ice float on water? how tall is the Eiffel Tower? sky color sunsets onions Porto"
    assert guard.clean(said, given) == heard


def test_small_talk_to_a_renamed_assistant_is_still_small_talk():
    # the brain can be renamed (Settings): "hi Jarvis" counted "jarvis" as a word with meaning, so the
    # reasoning model got it instead of the Cortex; only "arnold" was a filler
    assert is_small_talk("hi Jarvis!", name="Jarvis") and is_small_talk("valeu, Jarvis", name="Jarvis")
    assert route("thanks Jarvis", name="Jarvis").by == "cortex"
    assert not is_small_talk("hi Jarvis!")                           # a stranger's name is not a filler
    assert not is_small_talk("Jarvis, open the browser", name="Jarvis")


@pytest.mark.parametrize("said, fixed", [
    ("Bom noite, Sam!", "Boa noite, Sam!"),            # the real 1.5B, 0.36
    ("Oi! bom tarde pra você.", "Oi! boa tarde pra você."),
    ("Boa dia! Tudo bem?", "Bom dia! Tudo bem?"),
    ("Boa noite e bom dia.", "Boa noite e bom dia."),  # already right
    ("Bombom noite", "Bombom noite"),                  # not the word
    ("Good evening!", "Good evening!"),
])
def test_portuguese_greetings_agree_in_gender(said, fixed):
    out = guard.greetings(said)
    assert out == fixed and len(out) == len(said)      # same length: the voice keeps its place in the text


def test_an_opener_greets_in_the_right_gender_too():
    assert guard.clean("Bom noite! Deixa eu pesquisar isso.", "boa noite, quem ganhou o jogo?") == \
        "Boa noite! Deixa eu pesquisar isso."
