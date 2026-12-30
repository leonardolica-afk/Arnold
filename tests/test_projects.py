"""Projects: folders for conversations, with optional instructions sent with that project's chats."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.core.projects import ProjectStore, project_prompt
from helpers import FakeRuntime, instructions, pump, wait_until


def test_the_store_creates_renames_and_deletes_and_survives_a_restart(tmp_path):
    store = ProjectStore(tmp_path / "projects.json")
    thesis = store.create("  Thesis   work ", "Answer in Portuguese.")
    assert thesis["name"] == "Thesis work"
    with pytest.raises(ValueError):
        store.create("thesis WORK")                  # names are unique, case-insensitively
    with pytest.raises(ValueError):
        store.create("   ")
    store.create("Home")
    store.update(thesis["id"], name="Thesis", instructions="Be brief.")
    again = ProjectStore(tmp_path / "projects.json")
    assert [p["name"] for p in again.list()] == ["Home", "Thesis"]
    assert again.get(thesis["id"])["instructions"] == "Be brief."
    assert again.delete(thesis["id"]) and not again.delete(thesis["id"])
    assert ProjectStore(tmp_path / "projects.json").get(thesis["id"]) is None


def test_the_prompt_names_the_project_and_its_instructions():
    assert project_prompt(None) == ""
    text = project_prompt({"name": "Garden", "instructions": "Metric units."})
    assert '"Garden"' in text and "Metric units." in text


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, tmp_path):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("reasoning.stream", False)
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               projects=ProjectStore(tmp_path / "projects.json"),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai)


def send(qapp, world, text):
    assert world.chat.send(text)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    pump(qapp, 0.05)


def test_a_projects_chats_carry_its_instructions_and_new_chats_stay_in_it(qapp, world):
    garden = world.s.projects.create("Garden", "Always use metric units.")
    world.chat.new_conversation(garden["id"])
    send(qapp, world, "how tall do tomatoes grow?")
    system = world.server.posts()[-1]["payload"]["messages"][0]["content"]
    assert '"Garden"' in system and "Always use metric units." in system
    first = world.chat.conversation.id
    world.chat.new_conversation()                    # "+" inside a project stays in it
    assert world.chat.conversation.project == garden["id"]
    listed = {i["id"]: i["project"] for i in world.s.conversations.list()}
    assert listed[first] == garden["id"]
    world.chat.new_conversation("")                  # a chat without a project
    send(qapp, world, "hello")
    assert "Garden" not in instructions(world.server.posts()[-1]["payload"]["messages"][0]["content"])


def test_moving_and_deleting_a_project_keeps_the_conversations(qapp, world):
    work = world.s.projects.create("Work")
    send(qapp, world, "a loose chat")
    conv = world.chat.conversation.id
    world.chat.move_to_project(work["id"])
    assert {i["id"]: i["project"] for i in world.s.conversations.list()}[conv] == work["id"]
    with pytest.raises(ValueError):
        world.chat.move_to_project("no-such-project")
    world.chat.delete_project(work["id"])
    assert world.s.projects.get(work["id"]) is None
    assert world.chat.conversation.project == ""
    item = next(i for i in world.s.conversations.list() if i["id"] == conv)
    assert item["project"] == "" and item["messages"] == 2      # the chat itself is untouched


def test_the_history_menu_groups_chats_by_project(qapp, keyring_backend):
    from arnold.services import Services
    from arnold.ui.chat_page import ChatPage
    from PySide6.QtWidgets import QMenu

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    page = ChatPage(services)
    garden = services.projects.create("Garden")
    services.chat.move_to_project(garden["id"])
    services.chat.conversation.add("user", "tomatoes", status="ok")
    services.conversations.save(services.chat.conversation)
    services.chat.new_conversation("")
    services.chat.conversation.add("user", "loose one", status="ok")
    services.conversations.save(services.chat.conversation)
    menu = QMenu()
    page._fill_history(menu)
    texts = [a.text() for a in menu.actions()]
    sub = next(a.menu() for a in menu.actions() if a.text() == "Garden")
    sub_texts = [a.text() for a in sub.actions()]
    assert texts[0] == "Projects" and "New project…" in texts and "Move this chat to" in texts
    assert any(t.startswith("tomatoes") for t in sub_texts) and "New chat in this project" in sub_texts
    assert any("loose one" in t for t in texts) and not any("tomatoes" in t for t in texts)
    services.chat.open(next(i["id"] for i in services.conversations.list() if i["project"] == garden["id"]))
    assert page.title.text() == "Chat · Garden"
    services.shutdown()
