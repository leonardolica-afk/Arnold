"""Bugs found by the real-window check of the Conversational Cortex beside the reasoning model (0.34).

Fixture evidence: GGUF headers written by tests/helpers.make_gguf, with the chat templates' own wording."""
from __future__ import annotations

import pytest

from arnold.models.gguf import template_thinks
from arnold.voice.segmenter import looks_portuguese
from helpers import make_gguf

# Qwen3-4B-Instruct-2507 (a model that does not think): earlier replies' reasoning is re-shown from the
# history, but the generation prompt opens no <think> block.
REPLAYS_OLD_THINKING = (
    "{%- for message in messages %}{%- if message.role == 'assistant' %}{%- if '</think>' in content %}"
    "{%- set reasoning_content = ((content.split('</think>')|first).rstrip('\\n').split('<think>')|last) %}"
    "{%- set content = (content.split('</think>')|last).lstrip('\\n') %}{%- endif %}"
    "{{- '<|im_start|>' + message.role + '\\n<think>\\n' + reasoning_content + '\\n</think>\\n\\n' + content }}"
    "{%- endif %}{%- endfor %}\n{%- if add_generation_prompt %}\n    {{- '<|im_start|>assistant\\n' }}\n"
    "{%- endif %}")
# QwQ / DeepSeek-R1: the generation prompt opens the thinking block itself.
OPENS_THINKING = ("{%- for message in messages %}{{ message.content }}{%- endfor %}\n"
                  "{%- if add_generation_prompt %}\n    {{- '<|im_start|>assistant\\n<think>\\n' }}\n{%- endif %}")
R1 = ("{% for message in messages %}{{ message['content'] }}{% endfor %}"
      "{% if add_generation_prompt %}{{'<\uff5cAssistant\uff5c><think>\\n'}}{% endif %}")
# Qwen3 / Qwen3.8 hybrids: thinking is switched by enable_thinking.
SWITCHED = ("{%- if add_generation_prompt %}{{- '<|im_start|>assistant\\n' }}"
            "{%- if enable_thinking is defined and enable_thinking is false %}{{- '<think>\\n\\n</think>\\n\\n' }}"
            "{%- endif %}{%- endif %}")


def test_a_template_that_only_replays_old_thinking_does_not_think(tmp_path):
    # Before 0.34 this said True: every 4B turn counted as slow and got an opener it did not need.
    assert template_thinks(make_gguf(tmp_path / "instruct.gguf", template=REPLAYS_OLD_THINKING)) is False


def test_templates_that_open_a_think_block_or_switch_it_think(tmp_path):
    for name, template in (("qwq", OPENS_THINKING), ("r1", R1), ("hybrid", SWITCHED)):
        assert template_thinks(make_gguf(tmp_path / f"{name}.gguf", template=template)) is True, name


def test_a_plain_template_does_not_think(tmp_path):
    plain = "{%- if add_generation_prompt %}\n    {{- '<|im_start|>assistant\\n' }}\n{%- endif %}"
    assert template_thinks(make_gguf(tmp_path / "plain.gguf", template=plain)) is False
    assert template_thinks(make_gguf(tmp_path / "none.gguf", template=None)) is False


@pytest.mark.parametrize("text", ["De nada!", "De nada! Se precisar de algo, fique à vontade.", "Valeu!", "Tchau!",
                                  "Beleza, até mais!", "Pode deixar!", "Durma bem!", "Igualmente!", "Que bom!",
                                  "Fico feliz em ajudar.", "Noite boa! Oi, como vai?", "Oi! Tudo certo?"])
def test_the_cortexs_short_portuguese_replies_are_portuguese(text):
    # Real 1.5B, 0.34: "De nada! Se precisar de algo, fique à vontade." counted as English, so the voice would
    # have read it with the English voice
    assert looks_portuguese(text), text


@pytest.mark.parametrize("text", ["Glad to hear that!", "Good night! Sleep well.", "You're welcome! Have a great day!",
                                  "No problem!", "Sure thing.", "See you later!", "Take care!", "Hello there!",
                                  "That's legal now.", "Nada, I said nothing."])
def test_the_cortexs_short_english_replies_stay_english(text):
    assert not looks_portuguese(text), text


@pytest.mark.parametrize("text", ["366 dias. Tem um dia extra, o 29 de fevereiro.", "Tem 366 dias.",
                                  "Hoje faz sol.", "Dois anos atrás, em março."])
def test_short_portuguese_answers_with_dates_are_portuguese(text):
    # Muse Glimmer in the model check, 0.35: "366 dias. Tem um dia extra, o 29 de fevereiro." had no word the
    # detector knew, so the voice would have read a Portuguese answer with the English voice
    assert looks_portuguese(text), text


@pytest.mark.parametrize("text", ["The 29th of February is a leap day.", "Diaz scored in the 90th minute.",
                                  "Today it is sunny.", "Tempo is the speed of a piece of music."])
def test_english_dates_and_names_stay_english(text):
    assert not looks_portuguese(text), text
