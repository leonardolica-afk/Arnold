"""What Arnold can and cannot do, said in one exact line when a message asks: which wordings are about an ability, which only look
like it, what each state says, and that the words it tells the user to say really work. Every message here is made up."""
from __future__ import annotations

import ast
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from arnold.core import abilities, about, learn, performance, websearch
from arnold.core.config import DEFAULTS
from arnold.knowledge import scribe, turn
from arnold.record import speak
from arnold.visual import images, intent

SRC = Path(abilities.__file__).resolve().parents[1]
UI = {p.name: p.read_text(encoding="utf-8") for p in (SRC / "ui").glob("*.py")}
BY_ID = {a.id: a for a in abilities.ABILITIES}


def ids(text: str) -> list[str]:
    return [a.id for a in abilities.matches(text)]


class Config:
    """``services.config`` as the module may use it: a dotted path and a default."""

    def __init__(self, **values) -> None:
        self.values = {k.replace("__", "."): v for k, v in values.items()}

    def get(self, dotted, default=None):
        if dotted in self.values:
            return self.values[dotted]
        node = DEFAULTS
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def services(config: dict | None = None, **parts) -> SimpleNamespace:
    return SimpleNamespace(config=Config(**(config or {})), **parts)


def vault(exists=True, unlocked=False, old=False):
    return SimpleNamespace(exists=lambda: exists, unlocked=unlocked, needs_new_password=old)


def registry(*missing):
    return SimpleNamespace(entries=lambda: [{"key": str(i), "missing": m} for i, m in enumerate(missing)])


# -- which messages are about an ability -------------------------------------------------------------------------------------
LIMITS = [
    # earlier conversations
    ("do you remember our last conversation?", "recall"), ("What did we talk about yesterday?", "recall"), ("can you recall what I told you last week?", "recall"),
    ("você lembra da nossa última conversa?", "recall"), ("o que a gente conversou ontem?", "recall"), ("can you access our previous chats?", "recall"),
    # with the window closed
    ("can you run in the background?", "background"), ("keep working on this while I sleep", "background"), ("Can you keep running when I close the window?", "background"),
    ("você continua funcionando com a janela fechada?", "background"), ("você consegue rodar em segundo plano?", "background"),
    # at a set time
    ("remind me tomorrow at 9 to call the dentist", "schedule"), ("Can you set a reminder for me?", "schedule"), ("Hey Arnold, wake me up at 7", "schedule"),
    ("are you able to create scheduled tasks?", "schedule"), ("me lembre amanhã de comprar pão", "schedule"), ("você consegue criar lembretes?", "schedule"),
    ("tomorrow at 8, remind me to water the plants", "schedule"), ("agende uma reunião para sexta", "schedule"), ("set a timer for 10 minutes", "schedule"),
    # files
    ("open my file C:\\Users\\someone\\report.docx", "files"), ("can you read files on my computer?", "files"), ("Are you capable of reading PDFs?", "files"),
    ("save this to my desktop", "files"), ("você consegue abrir arquivos?", "files"), ("abra o arquivo C:\\dados\\lista.txt", "files"), ("leia a pasta de downloads, os meus arquivos", None),
    ("can I upload a file here?", "files"), ("please create a file called todo.txt", "files"), ("do you have access to my files?", "files"), ("dá para você editar um arquivo meu?", "files"),
    ('open "D:\\work\\plan.xlsx" for me', "files"),
    # screen and pictures
    ("take a screenshot", "see"), ("can you see my screen?", "see"), ("Can I send you a picture?", "see"), ("can you see images?", "see"), ("what do you see in this photo?", "see"),
    ("tira um print da tela", "see"), ("você consegue ver minha tela?", "see"), ("posso te mandar uma foto?", "see"),
    # the computer
    ("can you control my computer?", "computer"), ("open Spotify", "computer"), ("open Chrome and search for shoes", "computer"), ("abra o Chrome", "computer"),
    ("você consegue controlar o meu computador?", "computer"), ("shut down my computer", "computer"), ("could you please install programs for me?", "computer"),
    # code
    ("can you run code?", "code"), ("run this script", "code"), ("why can't you run the code you write?", "code"), ("execute this python code", "code"),
    ("você consegue executar código?", "code"), ("rode esse script pra mim", "code"), ("Can you run this code in Python?", "code"),
    # mail and messages
    ("send an email to my boss", "send"), ("can you check my inbox?", "send"), ("can you send messages?", "send"), ("text my wife that I am late", "send"),
    ("manda um e-mail para o meu chefe", "send"), ("você consegue mandar mensagem no WhatsApp?", "send"), ("send my sister a message", "send"), ("post this on LinkedIn", "send"),
    ("could you take a look at my files?", "files"), ("salva isso num arquivo", "files"), ("Could you take a look at this photo?", "see"), ("can you see me?", "see"), ("por que você não consegue ver imagens?", "see"),
    ("will you remember this conversation tomorrow?", "recall"), ("você consegue lembrar das nossas conversas?", "recall"), ("are you capable of sending emails?", "send"), ("me avisa às 9", "schedule"),
]
LIMITS = [(t, i) for t, i in LIMITS if i]


@pytest.mark.parametrize("text, wanted", LIMITS)
def test_a_limit_is_found_when_it_is_asked_about_or_simply_ordered(text, wanted):
    assert ids(text)[:1] == [wanted]


@pytest.mark.parametrize("text, wanted", [
    ("can you search the web?", "web"), ("do you have access to the internet?", "web"), ("você consegue pesquisar na internet?", "web"), ("can you google it?", "web"),
    ("can you open websites?", "browser"), ("are you able to fill out forms?", "browser"), ("você consegue abrir um site?", "browser"), ("can you book me a flight?", "browser"),
    ("can you take notes?", "notes"), ("are you able to write notes?", "notes"), ("você consegue anotar coisas?", "notes"), ("can you read my notes?", "notes"), ("você sabe criar notas?", "notes"),
    ("can you keep my passwords?", "vault"), ("você consegue guardar minhas senhas?", "vault"),
    ("can you remember things about me?", "memory"), ("do you have a memory?", "memory"), ("você consegue lembrar do meu nome?", "memory"), ("can you follow rules I give you?", "memory"),
    ("can you keep this chat off the record?", "memory"), ("can you forget this conversation?", "memory"), ("você consegue esquecer esta conversa?", "memory"),
    ("do you know how to draw charts?", "visuals"), ("can you simulate a pendulum?", "visuals"), ("você consegue desenhar gráficos?", "visuals"), ("dá para você fazer um mapa?", "visuals"),
    ("can you show me pictures?", "pictures"), ("você consegue mostrar fotos?", "pictures"), ("can you generate images?", "images"), ("você consegue gerar imagens?", "images"),
    ("can you speak?", "voice"), ("can you hear me?", "voice"), ("can you read this aloud?", "voice"), ("você consegue falar em voz alta?", "voice"),
    ("can you test your speed?", "performance"), ("você consegue testar sua velocidade?", "performance"), ("can you organize my chats into projects?", "projects"),
    ("can you use an API?", "api"), ("can you connect to Gemini?", "api"), ("você consegue usar uma API?", "api"),
    ("can you switch to another model?", "models"), ("tem como você trocar de modelo?", "models"), ("can you tell me about your last updates?", "updates"),
])
def test_an_ability_is_found_when_the_message_asks_whether_arnold_has_it(text, wanted):
    assert abilities.asked(text) and wanted in ids(text)


@pytest.mark.parametrize("text", [
    "can you explain how screenshots work?", "write a note to my boss", "can you compare Python files and modules?", "what is a scheduled task in Windows?", "can you help me run a marathon?",
    "how do I take a screenshot?", "how can you take a screenshot on a Mac?", "remind me how photosynthesis works", "can you remind me what a noun is?", "Remind me of the difference between TCP and UDP",
    "write an email to my boss", "can you write an email to a client?", "can you help me write a message for my mother?", "how do I open a file in Python?", "can you open a file in Python with one line?",
    "what does it mean to run code?", "explain how to open Excel and take a screenshot", "can you explain how to run a script and send an email?", "write a script that takes a screenshot every hour",
    "can you create a timer app?", "make me a schedule for the week", "what happened yesterday in the news?", "what did Lincoln talk about yesterday in the play?", "describe the painting The Scream",
    "how does a computer mouse work?", "what is on the test?", "send me the recipe again", "call me Lia", "open the discussion with a joke", "can you see why this is wrong?", "can you open my eyes to philosophy?",
    "run a simulation of a pendulum", "the file menu has moved", "I read files all day at work", "I took a screenshot yesterday", "Can you read between the lines?", "save time in the morning",
    "como tiro um print no Windows?", "me lembre como funciona a fotossíntese", "o que é uma tarefa agendada?", "escreva um e-mail para o meu chefe", "você pode explicar como abrir um arquivo?",
    "me explica como rodar código em Python", "crie uma mensagem de aniversário", "como mandar mensagem no WhatsApp?", "faça um print(\"oi\") em Python",
    "Translate this: Please open the file C:\\a.txt and take a screenshot", 'What does "take a screenshot" mean?', "translate to Portuguese:\nSend an email to Ana. Remind me tomorrow.",
    "use the computer analogy again", "search the files of history for clues", "send a message in morse code", "describe this picture of the economy", "write a function to read a file",
    "list the files a Flask app needs", "remind me again how this works", "can you summarize this document? Once upon a time there was a fox.", "check my email for typos", "what did you say?",
    "keep working on the plan", "can you do this in the background?", "imagine you can see my screen", "my boss said: send an email to Bob", "tomorrow at 9 I have an exam", "me avise se estiver errado",
    "rode a simulação", "manda uma mensagem motivacional", "como faço para enviar um e-mail?",
    "can you run through the plan again?", "can you send me the list again?", "can you change the subject?", "can you play chess?", "what can you do?", "", "   ", "??",
])
def test_look_alikes_match_no_limit(text):
    assert not [i for i in ids(text) if BY_ID[i].limit]


@pytest.mark.parametrize("text", [
    "draw a chart of rainfall", "note this", "search the web for shoes", "show me a picture of a fox", "generate an image of a fox", "remember that I like tea", "test your speed", "open the website example.com",
    "mostre um gráfico das vendas", "anota isso", "what version are you?", "hello", "how do people take notes?", "simulate a pendulum"])
def test_an_ordinary_request_leaves_the_prompt_as_it_was(text):
    assert not abilities.asked(text)
    assert abilities.for_prompt(services(), text) == ""


@pytest.mark.parametrize("text", ["can you write a note to my boss?", "can you talk about politics?", "can you follow the argument?", "can you use a model of the solar system?", "can you explain what an API is?",
                                  "can you create an API in Python?", "can you keep a secret?", "can you draw a conclusion?", "can you help me with my project?", "você pode explicar notas musicais?"])
def test_a_question_that_only_shares_a_word_names_no_ability(text):
    assert ids(text) == []


@pytest.mark.parametrize("text, wanted", [
    ("can you swim?", True), ("Could you do that?", True), ("are you able to fly?", True), ("Do you know how to dance?", True), ("Arnold, can you sing?", True), ("you can't run code, can you?", True),
    ("why can’t you open files?", True), ("tell me if you can hear me", True), ("você consegue cantar?", True), ("vc sabe dançar?", True), ("dá para você cantar?", True), ("tem como você me ajudar?", True),
    ("oi Arnold, você pode ajudar?", True), ("how can you tell?", False), ("what is the capital of France?", False), ("como você pode ver, está certo", False), ("can dogs swim?", False),
    ("dá para ir a pé?", False), ("do you like tea?", False), ("take a screenshot", False), ("", False)])
def test_what_counts_as_asking(text, wanted):
    assert abilities.asked(text) is wanted


def test_nothing_strange_breaks_the_reading():
    for text in (None, "can you " * 4000, "a" * 50_000, "can you \x00 open files", "remind me " + "of " * 9000):
        assert isinstance(abilities.asked(text), bool) and isinstance(abilities.matches(text), list)


def test_two_things_in_one_message_are_both_found_and_never_more_than_asked_for():
    assert ids("Can you take a screenshot and send an email to my boss?") == ["see", "send"]
    assert ids("Can you search the web? Can you run code?") == ["code", "web"]             # a limit first: that is where a model pretends
    many = "Can you take a screenshot? Can you run code? Can you send emails? Can you open files?"
    assert len(abilities.matches(many)) == 3 and len(abilities.matches(many, 1)) == 1 and abilities.matches(many, 0) == []


# -- the table ---------------------------------------------------------------------------------------------------------------
def test_the_table_is_whole():
    assert 15 <= len(abilities.ABILITIES) <= 22 and len(BY_ID) == len(abilities.ABILITIES)
    for a in abilities.ABILITIES:
        assert a.what.startswith("I ") and a.what.endswith(".") and a.ask.endswith(".") and "\n" not in a.what + a.ask, a.id
        assert isinstance(a.cues, re.Pattern) and callable(a.state)
    assert {a.id for a in abilities.ABILITIES if a.limit} == {"recall", "background", "schedule", "files", "see", "computer", "code", "send"}


READY = dict(web_search=True, knowledge=SimpleNamespace(ready=True), vault=vault(unlocked=True), memory=object(), selftest=object(), projects=object(), record=object(), registry=registry(False, False),
             runtime=SimpleNamespace(is_ready=lambda: True, model_key="k"), voice=SimpleNamespace(state="ready", tts=True, stt=True), browser=SimpleNamespace(availability=lambda: (True, "")))
PROFILE = {"reasoning__api_profiles": [{"id": "p", "name": "SECRET-NAME", "model": "SECRET-MODEL"}]}


@pytest.mark.parametrize("ident, change, config, state", [
    ("web", {}, {}, "ready"), ("web", {"web_search": False}, {}, "off"), ("web", {}, {"search__mode": "ask"}, "ready"),
    ("browser", {}, {}, "ready"), ("browser", {"browser": SimpleNamespace(availability=lambda: (False, "C:\\SECRET"))}, {}, "setup"),
    ("notes", {}, {}, "ready"), ("notes", {"knowledge": SimpleNamespace(ready=False)}, {}, "setup"), ("notes", {}, {"knowledge__core": False}, "ready"),
    ("vault", {}, {}, "ready"), ("vault", {"vault": vault()}, {}, "off"), ("vault", {"vault": vault(exists=False)}, {}, "setup"), ("vault", {"vault": vault(old=True)}, {}, "setup"),
    ("memory", {}, {}, "ready"), ("memory", {}, {"memory__auto": False}, "off"), ("memory", {}, {"memory__recall": False}, "off"),
    ("visuals", {}, {}, "ready"), ("visuals", {}, {"visual__mode": "off"}, "off"),
    ("pictures", {}, {}, "ready"), ("pictures", {"web_search": False}, {}, "ready"), ("pictures", {}, {"visual__web_images": False}, "ready"), ("pictures", {}, {"visual__mode": "off"}, "off"),
    ("pictures", {"web_search": False, "knowledge": SimpleNamespace(ready=False)}, {}, "off"), ("pictures", {"knowledge": SimpleNamespace(ready=False)}, {"visual__web_images": False}, "off"), ("images", {}, {}, "setup"),
    ("voice", {}, {}, "ready"), ("voice", {}, {"voice__output": False, "voice__input": False}, "off"), ("voice", {"voice": SimpleNamespace(state="not_installed")}, {}, "setup"),
    ("voice", {"voice": SimpleNamespace(state="no_models")}, {}, "setup"), ("performance", {}, {}, "ready"),
    ("performance", {"runtime": SimpleNamespace(is_ready=lambda: False, model_key="")}, {}, "off"), ("projects", {}, {}, "ready"), ("api", {}, {}, "setup"), ("api", {}, PROFILE, "ready"),
    ("models", {}, {}, "ready"), ("models", {"registry": registry(False, True)}, {}, "setup"), ("models", {"registry": registry(False)}, PROFILE, "ready"),
    ("updates", {}, {}, "ready"), ("updates", {}, {"record__core": False}, "off"),
    ("recall", {}, {}, "planned"), ("background", {}, {}, "planned"), ("schedule", {}, {}, "planned"), ("files", {}, {}, "planned"), ("see", {}, {}, "planned"), ("computer", {}, {}, "planned"),
    ("code", {}, {}, "planned"), ("send", {}, {}, "planned")])
def test_the_state_is_the_one_of_this_moment(ident, change, config, state):
    assert abilities.state_of(BY_ID[ident], services(config, **{**READY, **change}))[0] == state


def test_an_image_model_makes_generating_ready(tmp_path):
    exe, model = tmp_path / "sd.exe", tmp_path / "private-name.gguf"
    exe.write_bytes(b"x")
    model.write_bytes(b"x")
    s = services({"visual__image_runtime": str(exe), "visual__image_model": str(model)}, **READY)
    said = abilities.for_prompt(s, "can you generate images?")
    assert abilities.state_of(BY_ID["images"], s)[0] == "ready" and "private-name" not in said and str(tmp_path) not in said


def every_state() -> dict[str, set[str]]:
    """Every line each ability can come out as, over all the settings its state looks at."""
    lines: dict[str, set[str]] = {a.id: set() for a in abilities.ABILITIES}
    configs = [{}, PROFILE, {"search__mode": "ask"}, {"visual__mode": "off"}, {"visual__mode": "request"}, {"visual__web_images": False}, {"memory__auto": False}, {"memory__recall": False}, {"knowledge__core": False},
               {"record__core": False}, {"voice__output": False}, {"voice__input": False}, {"voice__output": False, "voice__input": False}, {"voice__muted": True}, {"browser__mode": "interactive"},
               {"vault__share_with_local": True}, {**PROFILE, "reasoning__mode": "api"}]
    parts = [READY, {**READY, "web_search": False}, {**READY, "knowledge": SimpleNamespace(ready=False)}, {**READY, "vault": vault()}, {**READY, "vault": vault(exists=False)}, {**READY, "vault": vault(old=True)},
             {**READY, "browser": SimpleNamespace(availability=lambda: (False, ""))}, {**READY, "registry": registry()}, {**READY, "runtime": None}, {}]
    parts += [{**READY, "voice": SimpleNamespace(state=x, tts=True, stt=False)} for x in ("not_installed", "no_models", "failed", "starting", "off", "ready", "odd")]
    for config, part in itertools.product(configs, parts):
        for a in abilities.ABILITIES:
            lines[a.id].add(abilities.line(a, services(config, **part)))
    return lines


def test_any_three_abilities_fit_in_every_state(monkeypatch):
    longest = {ident: max(lines, key=len) for ident, lines in every_state().items()}
    for ident, text in longest.items():
        assert len(text) <= abilities.LINE, (ident, len(text), text)
    for three in itertools.combinations(abilities.ABILITIES, 3):
        said = abilities.HEAD + "".join("\n" + longest[a.id] for a in three)
        assert len(said) <= abilities.ROOM == 700
        monkeypatch.setattr(abilities, "matches", lambda text, most=3, three=three: list(three))
        said = abilities.for_prompt(services(**READY), "x")
        assert len(said) <= 700 and said.count("\n") == 3, [a.id for a in three]


def test_the_prompt_says_it_plainly():
    said = abilities.for_prompt(services(**READY), "remind me tomorrow at 9 to call the dentist")
    assert said.startswith(abilities.HEAD) and "language" in abilities.HEAD and "Not possible yet" in said and "I cannot" in said and "dentist" not in said
    said = abilities.for_prompt(services(**{**READY, "web_search": False}), "can you search the web?")
    assert "Switched off" in said and "Web search switch" in said
    assert abilities.for_prompt(services(**READY), "what is the capital of France?") == ""


def test_nothing_of_the_user_is_repeated():
    said = "".join(x for lines in every_state().values() for x in lines)
    assert "SECRET" not in said
    s = services(PROFILE, **{**READY, "browser": SimpleNamespace(availability=lambda: (False, "C:\\SECRET"))})
    assert "SECRET" not in abilities.for_prompt(s, "can you open websites? can you use an API?")


class Broken:
    def __getattr__(self, name):
        raise RuntimeError("closed")


@pytest.mark.parametrize("s", [SimpleNamespace(), None, Broken(), SimpleNamespace(config=Broken()), SimpleNamespace(config=None, vault=Broken(), voice=Broken(), registry=Broken(), browser=Broken(), knowledge=Broken())],
                         ids=["empty", "none", "broken", "broken settings", "broken parts"])
def test_a_missing_or_broken_part_never_raises(s):
    for a in abilities.ABILITIES:
        state, why = abilities.state_of(a, s)
        assert state in ("ready", "off", "setup", "planned") and isinstance(why, str)
    assert "Not possible yet" in abilities.for_prompt(s, "take a screenshot")
    assert "Ready" not in abilities.for_prompt(s, "can you read my notes?")                 # what cannot be seen is not promised


def test_an_error_stays_inside(monkeypatch):
    def broken(*_a, **_k):
        raise RuntimeError("no")

    monkeypatch.setattr(abilities, "matches", broken)
    assert abilities.for_prompt(services(), "take a screenshot") == ""


# -- what it tells the user to do must exist --------------------------------------------------------------------------------------
def test_the_words_it_teaches_do_what_it_says():
    said = {a.id: re.findall(r"\u201c([^\u201d]+)\u201d", a.ask) for a in abilities.ABILITIES}
    fill = {ident: [w.replace("\u2026", "the garden fence").strip() for w in words] for ident, words in said.items()}
    assert said["notes"] == ["note this", "create me a note about \u2026", "add to my notes: \u2026"]
    assert scribe.wish(fill["notes"][0]) == "" and scribe.wish(fill["notes"][1]) == "the garden fence"
    adds = [w for words in fill.values() for w in words if w.startswith("add to my notes")]
    assert len(adds) == 2 and all(any(p.match(w) for p in turn._ADD) for w in adds)
    assert websearch.wants_search(fill["web"][0])
    assert images.wants_picture(fill["pictures"][0]) and images.wants_generation(fill["images"][0])
    assert performance.wants(fill["performance"][0]) == "test"
    assert speak.of_arnold(fill["updates"][0])
    facts, rules = ([p[0] for p in table] for table in (learn._FACT_PATTERNS, learn._RULE_PATTERNS))
    assert len(fill["memory"]) == 2 and any(re.match(p, fill["memory"][0], re.I) for p in facts) and any(re.match(p, fill["memory"][1], re.I) for p in rules)
    assert fill["visuals"] and intent.read(fill["visuals"][0].replace("the garden fence", "a chart of rainfall")) is not None


@pytest.mark.parametrize("ident, words, file, source", [
    ("web", "Web search switch in the header", "chrome.py", 'setAccessibleName("Web search")'), ("browser", "Authorize and run", "chat_page.py", '"Authorize and run"'),
    ("browser", "browser button", "chat_page.py", 'IconButton("browser"'), ("vault", "Vault page", "main_window.py", '"Vault")'), ("memory", "Memory page", "main_window.py", '"Memory")'),
    ("visuals", "Library page", "main_window.py", '"Library")'), ("pictures", "Web search switch", "chrome.py", 'setAccessibleName("Web search")'),
    ("voice", "Ctrl+Space", "main_window.py", 'QKeySequence("Ctrl+Space"), self, activated=self.activity.toggle_listening'), ("performance", "Test now", "replies.py", '"Test now"'),
    ("performance", "Ctrl+M", "main_window.py", 'QKeySequence("Ctrl+M"), self, activated=self.toggle_monitor'), ("projects", "New project\u2026", "chat_page.py", '"New project\u2026"'),
    ("projects", "History", "chat_page.py", '"History"'), ("recall", "History", "chat_page.py", '"History"'), ("models", "Models page", "main_window.py", '"Models")'),
    ("updates", "Updates page", "main_window.py", '"Updates"'), ("api", "model's name in the header", "model_bubble.py", "class ModelBubble"), ("models", "model's name in the header", "model_bubble.py", "class ModelBubble")])
def test_pages_buttons_and_keys_it_names_are_in_the_window(ident, words, file, source):
    assert words in BY_ID[ident].ask and source in UI[file]


def test_settings_it_names_exist():
    said = "".join(x for lines in every_state().values() for x in lines)
    settings = UI["settings_page.py"]
    sections = ast.literal_eval(re.search(r"^SECTIONS = (\[.*?\])", settings, re.S | re.M).group(1))
    named = set(re.findall(r"Settings, ([A-Z][\w &]*?)(?=[.,;)]| allows)", said))
    assert named and named <= set(sections), named
    for words in ("Show visuals", "Image generator", "Image model"):
        assert words in said and words in settings
    assert "Voice Engine" in said and "Voice Engine" in UI["kit.py"] and '"Discover"' in UI["models_page.py"]
    for script in re.findall(r"scripts/\S+?\.py", said):
        assert (SRC.parents[1] / script).is_file()


def test_the_settings_it_reads_exist():
    keys = set(re.findall(r'_cfg\(\w+, "([\w.]+)"', Path(abilities.__file__).read_text(encoding="utf-8")))
    assert len(keys) > 10
    for key in keys:
        node = DEFAULTS
        for part in key.split("."):
            assert part in node, key
            node = node[part]


def test_the_limits_agree_with_the_list_in_about():
    limits = " ".join(about.CANNOT)
    for ident, words in (("recall", "earlier conversations"), ("background", "window is closed"), ("code", "run code it writes")):
        assert words in limits and BY_ID[ident].limit


def test_the_limits_in_about_name_what_a_model_likes_to_promise():
    limits = " ".join(about.CANNOT)
    assert all(w in limits for w in ("reminders", "e-mail", "screenshots", "operate the computer", "files outside"))


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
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
    chat = ChatSession(SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(),
                                       tasks=T.TaskStore(), runtime=FakeRuntime(fake_openai.url, ready=True)))

    def sent(text: str) -> list[dict]:
        assert chat.send(text) and wait_until(qapp, lambda: not chat.busy, 15)
        return fake_openai.posts()[-1]["payload"]["messages"]

    return SimpleNamespace(chat=chat, sent=sent)


def test_the_line_stands_beside_the_message_and_not_in_the_transcript(world):
    messages = world.sent("remind me tomorrow at 9 to call the dentist")
    assert messages[-1]["content"].startswith("remind me tomorrow") and "I cannot set reminders" in messages[-1]["content"]
    assert abilities.HEAD not in messages[0]["content"]                 # the system prompt stays as it was read
    assert all(abilities.HEAD not in m["content"] for m in world.chat.conversation.messages)
    assert abilities.HEAD not in world.sent("how do I take a screenshot on Windows?")[-1]["content"]
    assert "I cannot take screenshots" in world.sent("can you take a screenshot?")[-1]["content"]


def test_what_the_turn_already_does_is_not_explained():
    s = services(**READY)
    assert "search the web" in abilities.for_prompt(s, "can you search the web for the news?")
    assert abilities.for_prompt(s, "can you search the web for the news?", {"web"}) == ""


def test_it_needs_no_window_toolkit():
    code = f"import sys, json; sys.path.insert(0, {str(SRC.parent)!r}); import arnold.core.abilities as a; a.for_prompt(None, 'can you generate images? take a screenshot'); " \
           "print(json.dumps([m for m in sys.modules if m.startswith('PySide')]))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert json.loads(done.stdout) == [], done.stderr
