"""The small model's first take, the questions it may answer alone, the answers no model is needed for, and how long a local
model may think. Pure functions only."""
from __future__ import annotations

import datetime as dt

import pytest

from arnold.core import quick
from arnold.cortex import guard, prompts, triage
from arnold.llm import thinking
from arnold.llm.sse import SSEParser

NOW = dt.datetime(2026, 12, 27, 23, 5)


@pytest.mark.parametrize("text, said", [
    ("what's 15% of 80?", "That's 12."), ("0.1 + 0.2", "That's 0.3."), ("hey Arnold, how much is 1,234.5 * 3?", "That's 3,703.5."),
    ("quanto é 7 vezes 8?", "Dá 56."), ("quanto dá 10,5 + 2?", "Dá 12,5."), ("what is the square root of 144", "That's 12."),
    ("10 / 3", "That's about 3.3333."), ("convert 5 miles to km", "5 miles is about 8.05 km."), ("100 f in c", "100 °F is about 37.8 °C."),
    ("quantos km são 5 milhas?", "5 milhas são cerca de 8,05 km."), ("how many ounces are in a pound", "1 pound is 16 ounces."),
    ("what time is it?", "It's 23:05."), ("que dia é hoje?", "Hoje é domingo, 27 de dezembro de 2026."),
    ("what day is tomorrow", "Tomorrow is Monday, 28 December 2026.")])
def test_exact_answers(text, said):
    assert quick.answer(text, now=NOW) == said


@pytest.mark.parametrize("text", ["5 divided by 0", "2026-12-27", "24/7", "9**9**9", "what is 7", "5 apples in a basket", "covid-19", "windows 11 + office",
                                  "what's 5 in binary", "how many legs in a spider", "what time is it in Tokyo?", "i have 5 minutes to go",
                                  "what is 2+2 and why?", "x + 2", "what day is Christmas?", ""])
def test_anything_else_belongs_to_a_model(text):
    assert quick.answer(text, now=NOW) is None


@pytest.mark.parametrize("text", ["what is the capital of France?", "who wrote Hamlet?", "what does ubiquitous mean?", "how many legs does a spider have?",
                                  "how do you say good morning in Japanese?", "translate 'it is raining' to french", "is a tomato a fruit?",
                                  "qual é a capital da Austrália?", "o que significa saudade?", "hey arnold, what is the plural of ox"])
def test_simple_questions(text):
    assert triage.simple(text)


@pytest.mark.parametrize("text", ["why is the sky blue?", "what is the capital of France and why?", "who is the president of france?", "what colour is it?",
                                  "what's your favourite colour?", "what is the price of gold?", "what is the best language?", "what is a monad. explain with code",
                                  "how does an engine work?", "what is a good diet?", "tell me a story", "compare rust and go", "qual é o preço do ouro?",
                                  "what is the capital of the country we talked about, the one with the kangaroos and the deserts?"])
def test_questions_for_the_big_model(text):
    assert not triage.simple(text)


def test_sure_reads_the_models_own_probabilities():
    assert triage.sure([-0.01, -0.2, -0.05], "Paris.")
    assert not triage.sure([], "Paris.")                              # no probabilities: it cannot be known
    assert not triage.sure([-0.9, -0.4, -0.8], "Sydney.")
    assert not triage.sure([-0.01] * 20 + [-3.0], "It was Bell.")      # one word was a guess
    assert not triage.sure([-0.01, -0.01], "Not sure.") and not triage.sure([-0.01], "Não sei.")


TAKES = [
    ("I think they purr because they're content, like a tiny engine idling with pride. Let me look into it properly.", None),
    ("I'm thinking it's a motor of joy, badly tuned. Let me check.", None),
    ("Cats purr when they are happy, and to calm themselves", "My first guess: Cats purr when they are happy, and to calm themselves. But let me have a proper look."),
    ("**Probably** a small motor of joy. It hums. What do you think?", "Probably a small motor of joy. It hums. But let me have a proper look."),
]


@pytest.mark.parametrize("raw, said", TAKES)
def test_a_first_take_is_marked_as_a_guess_and_promises_a_look(raw, said):
    assert guard.take(raw, "why do cats purr?", "Arnold") == (said or raw)


@pytest.mark.parametrize("raw", ["Let me think about that for a moment.", "Good question! I'll look into why cats purr.", "Why do cats purr?", "As an AI language model, I cannot purr.",
                                 "The user wants to know why cats purr, I think.", "Arnold thinks it is a motor of joy.", "I'm pondering the mysteries of cats and their charming noises.", "See https://cats.example for the answer, I think.",
                                 "I reckon it's the air scattering sunlight about, the blue most of all.", "", "Hmm."])
def test_what_is_no_first_take(raw):
    assert guard.take(raw, "why do cats purr?", "Arnold") == ""


def test_no_figure_just_before_looking_it_up():
    line = "I think it costs about 4,000 dollars, give or take a yacht."
    assert guard.take(line, "what does gold cost?", "Arnold", "search") == ""
    assert guard.take(line, "what does gold cost?", "Arnold", "thinking")


def test_the_words_around_a_take_take_turns_and_speak_the_users_language():
    said = {guard.take("Cats purr when they are happy or in pain.", "why do cats purr?", "Arnold", turn=n) for n in range(4)}
    assert len(said) == 4
    assert guard.take("Eles ronronam quando estão felizes ou com dor.", "por que gatos ronronam?", "Arnold", portuguese=True).startswith("Meu primeiro palpite: ")


def test_a_take_is_masked_when_the_model_echoes_the_note():
    from arnold.visual import claims

    echoed = f"{prompts.take_note('I think it hums. Let me check.')} They purr to breathe out and in."
    assert claims.strip(echoed).strip() == "They purr to breathe out and in."


def test_how_long_a_model_may_think():
    easy, hard = "why is the sky blue?", "compare quicksort with mergesort step by step"
    assert thinking.budget("medium", easy) == 512 and thinking.budget("medium", hard) == 1024
    assert thinking.budget("low", hard) == 256 and thinking.budget("", hard) == 3072
    assert thinking.budget("medium", hard, tok_s=1.9, limit_s=45) == thinking.LEAST     # the owner's 27B when it overfilled the card
    assert thinking.budget("medium", hard, tok_s=10, limit_s=45) == 450
    assert thinking.budget("medium", hard, tok_s=43, limit_s=45) == 1024
    assert thinking.budget("medium", easy, tok_s=10, limit_s=45) == 150                 # an easy question: fifteen seconds, not the whole limit


def test_the_stream_tells_its_id_and_how_much_was_read():
    p = SSEParser()
    events = list(p.parse(b'data: {"id": "chatcmpl-9", "prompt_progress": {"total": 1000, "cache": 200, "processed": 600, "time_ms": 5}, "choices": []}\n'
                          b'data: {"id": "chatcmpl-9", "prompt_progress": {"total": 200, "cache": 200, "processed": 200}, "choices": []}\n'))
    assert events == [("progress", "0.500")] and p.id == "chatcmpl-9"


def test_how_strongly_a_model_is_asked_to_think():
    from arnold.llm.thinking import allowed_s, strength

    plain = "tell me what this update lets you do and what was repaired since the last one, in your own words"
    hard = plain + ", step by step"
    assert strength("medium", "fair enough") == "low" and strength("medium", plain) == "medium"
    assert strength("medium", plain, runs_on=True) == "low" and strength("medium", hard, runs_on=True) == "medium"
    assert strength("xhigh", "fair enough", runs_on=True) == "xhigh"                    # the user's own wish
    assert strength("", plain) == "" and strength("", "fair enough", runs_on=True) == ""
    assert allowed_s("fair enough", 45) == 15 and allowed_s(plain, 45) == 45 and allowed_s("hi", 0) == 0
