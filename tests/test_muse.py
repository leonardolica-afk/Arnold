"""Muse Glimmer 1.5 30B, adopted as a tested model (0.35): it thinks, switched by "reasoning_effort" rather than
"enable_thinking", and every request that asks for no thinking switches both.

Fixture evidence: GGUF headers written by tests/helpers.make_gguf with the templates' own wording, and requests
recorded by tests/helpers.FakeOpenAI. The real model was loaded on the bundled llama.cpp b12977 (STATUS (af))."""
from __future__ import annotations

from arnold.llm.thinking import EFFORTS, NO_THINKING, no_thinking
from arnold.models.gguf import template_thinks
from helpers import make_gguf

# Muse Glimmer 1.5's template: no <think>, no enable_thinking; a reasoning strength in the system prompt.
MUSE = ("{%- set reasoning_effort = reasoning_effort | default('xhigh', true) -%}"
        "{%- set reasoning_effort_map = {'low': 8, 'medium': 32, 'high': 256, 'xhigh': 512} -%}"
        "{{- '<|start|>system<|message|>Reasoning strength: ' ~ reasoning_effort_map[reasoning_effort] ~ '.' -}}"
        "{%- if add_generation_prompt -%}{{- '<|start|>assistant' -}}{%- endif -%}")


def test_a_template_with_a_reasoning_effort_thinks(tmp_path):
    assert template_thinks(make_gguf(tmp_path / "muse.gguf", arch="muse-glimmer", template=MUSE)) is True


def test_no_thinking_switches_both_kinds_of_template():
    assert NO_THINKING == {"enable_thinking": False, "reasoning_effort": "low"}
    assert no_thinking() == {"chat_template_kwargs": NO_THINKING} and no_thinking() is not no_thinking()
    # the values both Qwen3.8 ("xhigh", "medium", "low") and Muse ("low" ... "xhigh") accept: nothing else is sent
    assert EFFORTS == ("low", "medium", "xhigh")


def test_a_thinking_turn_asks_for_the_chosen_effort(qapp, fake_openai, keyring_backend, monkeypatch):
    from types import SimpleNamespace

    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime, wait_until

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("visual.mode", "off")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    monkeypatch.setattr(chat, "_local_thinks", lambda: True)
    sent = []
    for effort in ("", "medium", "high"):          # "high": Qwen3.8's template refuses it, so it is never sent
        cfg.set("reasoning.effort", effort)
        before = len(fake_openai.posts())
        # (an easy question would be asked with "low": tests/test_first_take.py)
        assert chat.send("Why is the sea salty while the rivers that run into it, year after year, are not?")
        assert wait_until(qapp, lambda: not chat.busy, 15)
        sent.append(fake_openai.posts()[before]["payload"].get("chat_template_kwargs"))
    assert sent == [None, {"reasoning_effort": "medium"}, None]
