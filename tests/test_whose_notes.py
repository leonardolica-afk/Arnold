"""Whose notes a drawing is made of. The owner's own notes are no answer to a question about somebody else: a "me" that only
speaks to Arnold ("as I asked you", "you didn't show me") brings none, a drawing is told what is a note and what is an answer,
it says where its figures come from, and what stands in the notes goes to no online model unless the owner shares it. Every note and
every person of the vault here is made up; the models are fixtures."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from helpers import pump, wait_until

from arnold.core.config import ConfigStore
from arnold.knowledge import whose
from arnold.knowledge.service import Knowledge
from arnold.visual import records, sets
from arnold.visual.composer import Job
from test_cortex_chat import cortex_server, world  # noqa: F401 - a chat with a big and a small stand-in model
from test_visual_desk import far  # noqa: F401 - the local server of a profile counts as another machine

NOTES = {
    "Me/Study and Photography.md": "---\ntype: education\ntags: [photography, education]\n---\n# Study and Photography\n\n## Education context\n- 2011: Riverside School, technical course\n"
                                   "- 2015-2016: Film course at Lakeside College\n\n## Photography interests\nI like night photography, light and composition.\n\n## Photo projects\nPhotos of old harbours, 2018.\n",
    "Me/Skills.md": "---\ntype: skills\ntags: [skills]\n---\n# Skills\n\n## Self-assessed strengths\n- Beekeeping 9/10\n- Photography 8/10\n- Welding 5/10\n",
    "Me/Career.md": "---\ntype: career\ntags: [career]\n---\n# Career\n\n## Jobs\n- 2017: Harbour Museum, camera operator\n- 2020: Freelance editor\n",
    "Projects/Lantern.md": "---\ntype: project\ntags: [film-project]\n---\n# Lantern\n\n## Plan\nLantern is my short film. Script in March, shooting in May, cut in July.\n",
}
OWN = ("Riverside", "Lakeside", "Harbour Museum", "Beekeeping 9", "Script in March")
SKILLS = {"title": "Skills", "summary": "Your strengths.", "unit": "/10", "categories": ["Beekeeping", "Photography", "Welding"], "series": [{"name": "Level", "values": [9, 8, 5]}]}


@pytest.fixture
def vault(qapp, tmp_path):
    root = tmp_path / "vault"
    for rel, text in NOTES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    cfg = ConfigStore()
    cfg.set("knowledge.path", str(root))
    k = Knowledge(cfg, data=tmp_path / "data")
    k.start()
    assert wait_until(qapp, lambda: len(k.index.notes) == len(NOTES), 8)
    yield k
    k.stop()


@pytest.fixture
def mind(world, vault):  # noqa: F811
    world.s.knowledge = vault
    vault.config = world.s.config
    world.s.config.set("cortex.answers", False)
    world.s.config.set("visual.small_model", False)
    return world


def ask(qapp, w, text, on_stage=None):
    """(the reply, what the drawing engine was sent, what the answering model was sent)."""
    before = len(w.model.posts())
    assert w.chat.send(text, visual=on_stage)
    assert wait_until(qapp, lambda: not w.chat.busy and w.chat._visual_job is None, 20)
    pump(qapp, 0.05)
    posts = [p["payload"] for p in w.model.posts()[before:]]
    drew = [json.dumps(p["messages"], ensure_ascii=False) for p in posts if p.get("response_format")]
    said = [json.dumps(p["messages"], ensure_ascii=False) for p in posts if not p.get("response_format")]
    return [m for m in w.chat.conversation.messages if m["role"] == "assistant"][-1], drew, said


def owned(text):
    return [w for w in OWN if w in text]


# -- whose is it? --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["what did I study?", "should I change jobs?", "am I good enough for the job of a pilot?", "I find it hard to get a job", "I want a better job", "I need a photo of my career",
                                  "compare my career with Marie Curie's career", "I was thinking of changing careers", "devo mudar de carreira?", "preciso de um emprego", "como eu pedi, um gráfico da minha carreira"])
def test_about_the_owner(text):
    assert whose.whose(text) == whose.OWNER


@pytest.mark.parametrize("text", ["you forgot to show me the photo of Tarkovsky I asked for", "you didnt gave me the photo of Bowie", "I want a timeline of Picasso's education", "I'm curious about Ada Lovelace's studies",
                                  "my teacher asked for a timeline of Bowie's career", "I love Kahlo's work, draw her life", "did I ask you about photo printing?", "draw the plan of a wedding for me", "my last question was about schools",
                                  "você não me mostrou a carreira da Elis Regina", "eu quero uma linha do tempo dos estudos do Santos Dumont", "eu te pedi um gráfico das habilidades de um piloto", "", "tell me a joke"])
def test_not_about_the_owner(text):
    assert whose.whose(text) != whose.OWNER


# -- a drawing about somebody else ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["draw the career of Marie Curie as i asked you", "draw me a timeline of Picasso's education, i need it", "can you draw the skills a pilot needs as a chart, i asked before",
                                  "mostre a carreira do Pelé em uma linha do tempo como eu pedi", "draw a bar chart of how popular Beekeeping is"])
def test_the_owners_notes_are_no_material_for_somebody_elses_drawing(qapp, mind, text):
    _reply, drew, _said = ask(qapp, mind, text)
    assert drew and not owned(" ".join(drew))


def test_a_complaint_about_a_photo_draws_nothing_of_the_owner(qapp, mind):
    mind.chat.conversation.add("user", "yes, Tarkovsky", status="ok")
    mind.chat.conversation.add("assistant", "This is the lead picture of the article: Andrei Tarkovsky, a film director.", status="ok")
    mind.s.config.set("visual.web_images", False)                       # no photo may be fetched
    reply, drew, said = ask(qapp, mind, "you forgot to show me the photo of Tarkovsky i asked for")
    assert drew == [] and not records.of(reply) and "knowledge" not in reply                    # a drawing is no photo
    assert not owned(" ".join(said)) and "Web images" in said[0]


# -- a drawing about the owner -------------------------------------------------------------------------------------------
def test_a_drawing_of_the_owners_own_is_told_what_is_a_note(qapp, mind):
    mind.model.script = [json.dumps(SKILLS), "Here are your strengths."]
    reply, drew, said = ask(qapp, mind, "show me my skills as a bar chart")
    assert "Beekeeping 9/10" in drew[0] and "user's own notes" in drew[0] and "Answer:" not in drew[0]
    first = sets.views(records.of(reply)[0]["spec"])[0]
    assert first["chart"].startswith("bar") and first["source"] == "From your notes" and "comes from the user's own notes" in said[-1] and reply["knowledge"][0]["name"] == "Skills"


def test_what_the_notes_do_not_state_is_called_an_estimate(qapp, mind):
    mind.model.script = [json.dumps(dict(SKILLS, categories=[*SKILLS["categories"], "Sailing"], series=[{"name": "Level", "values": [9, 8, 5, 7]}])), "Here."]
    reply, _drew, _said = ask(qapp, mind, "show me my skills as a bar chart")
    assert sets.views(records.of(reply)[0]["spec"])[0]["source"] == "3 of 4 values from your notes; the rest estimated by the model"


def test_the_last_reply_stays_the_material_beside_the_notes(qapp, mind):
    """"You didn't draw it": what the reply described is drawn, and the notes do not take its place."""
    mind.chat.conversation.add("user", "draw my skills as a bar chart", status="ok")
    mind.chat.conversation.add("assistant", "The chart shows Beekeeping first, then a new one: Sailing.", status="ok")
    _reply, drew, _said = ask(qapp, mind, "you didn't draw it")
    assert "Sailing" in drew[0] and "Beekeeping 9/10" in drew[0]


def test_a_complaint_that_names_its_subject_draws_that_subject(qapp, mind):
    mind.chat.conversation.add("user", "what is a lighthouse?", status="ok")
    mind.chat.conversation.add("assistant", "A tower with a lamp for ships.", status="ok")
    _reply, drew, _said = ask(qapp, mind, "you didn't draw the timeline of Picasso's education as i asked")
    assert "Picasso" in drew[0] and not owned(drew[0])


def test_a_chart_that_never_came_is_made_of_the_notes(qapp, mind):
    mind.chat.conversation.add("user", "draw my skills as a chart", status="ok")
    mind.chat.conversation.add("assistant", "Sure.", status="ok")
    _reply, drew, _said = ask(qapp, mind, "you didn't show it to me")
    assert "Beekeeping 9/10" in drew[0]


def test_a_message_that_goes_on_keeps_the_subject_before_it(qapp, mind):
    ask(qapp, mind, "what did I study?")
    _reply, drew, _said = ask(qapp, mind, "draw it as a timeline")
    assert "Riverside" in drew[0]


def test_the_owners_own_is_not_searched_on_the_web(qapp, mind):
    mind.s.config.set("search.mode", "auto")
    _reply, drew, _said = ask(qapp, mind, "draw my career as a timeline")
    assert mind.search["calls"] == [] and "Harbour Museum" in drew[0]
    ask(qapp, mind, "draw a timeline of Picasso's education")
    assert len(mind.search["calls"]) == 1


def test_a_changed_chart_still_says_that_it_comes_from_the_notes(qapp, mind):
    mind.model.script = [json.dumps(SKILLS), "Here are your strengths."]
    first, _drew, _said = ask(qapp, mind, "show me my skills as a bar chart")
    stage = {"conversation_id": mind.chat.conversation.id, "message_id": first["id"], "visual_id": records.of(first)[0]["id"], "rev": 1, "panel": 0}
    more = dict(SKILLS, categories=[*SKILLS["categories"], "Sailing"], series=[{"name": "Level", "values": [9, 8, 5, 7]}])
    mind.model.script = ["I added Sailing with 7.", json.dumps(more)]
    reply, _drew, _said = ask(qapp, mind, "add Sailing to this chart", stage)
    made = records.of(reply)[0]
    shown = next(v for v in sets.views(made["spec"]) if v.get("chart", "").startswith("bar"))
    assert made["origin"] == "edit" and "Sailing" in shown["categories"] and shown["source"] == "3 of 4 values from your notes; the rest estimated by the model"


# -- what may leave this computer ----------------------------------------------------------------------------------------
@pytest.fixture
def online(mind):
    profile = mind.s.config.upsert_api_profile({"name": "Far", "base_url": "https://api.example.com/v1", "model": "m", "context_tokens": 32000})
    mind.s.config.set("visual.frontier_profile", profile["id"])
    return mind


def local(w):
    return SimpleNamespace(url=w.model.url, profile_id="", is_remote=False, kind="local")


def test_notes_go_to_no_online_model_unless_they_are_shared(online, far):  # noqa: F811
    desk = online.chat.desk
    assert desk.equip(Job("Teach me how tides work", "The moon pulls."), local(online)).hands.frontier is not None
    assert desk.equip(Job("Teach me about my studies", notes="2011: Riverside School"), local(online)).hands.frontier is None
    said = online.chat.conversation.add("assistant", "You went to Riverside School in 2011.", status="ok", knowledge=[{"path": "Me/Study and Photography.md"}])
    assert desk.told_from_notes(online.chat.conversation, said["id"])
    online.s.config.set("knowledge.share_with_api", True)
    assert desk.told_from_notes(online.chat.conversation, said["id"])                               # (both switches are needed)
    online.s.config.set("privacy.share_profile_with_api", True)
    assert not desk.told_from_notes(online.chat.conversation, said["id"])
    assert desk.equip(Job("Teach me about my studies", notes="2011: Riverside School"), local(online)).hands.frontier is not None


def test_a_reply_made_of_notes_is_drawn_here(qapp, online, far):  # noqa: F811
    online.model.script = ["You studied at Riverside School, then film at Lakeside College."]
    seen = []
    real = online.chat.desk.equip
    online.chat.desk.equip = lambda job, *a, **k: seen.append(real(job, *a, **k)) or seen[-1]
    ask(qapp, online, "teach me something about what i studied, with a diagram")
    assert seen and all(j.hands.frontier is None for j in seen)
