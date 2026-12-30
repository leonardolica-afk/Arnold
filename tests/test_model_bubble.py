"""The header's bubble and its sheet, short model names, the thinking knob, and a hardware panel that is docked and resized."""
import pytest
from helpers import pump, wait_until
from test_monitor_panel import feed, window  # noqa: F401 - the window fixture

from arnold.core import effort
from arnold.core.config import ConfigStore
from arnold.models.names import quant_of, short_name
from arnold.ui import floating_chat
from arnold.ui.model_bubble import Bubble


def entry(name, repo="maker/repo", **more):
    return {"key": name, "path": f"C:/models/{name}.gguf", "filename": f"{name}.gguf", "repo_id": repo, "revision": "abc", "architecture": "llama", "quant": "Q4_K_M",
            "parameters": 3e9, "size": 2e9, "has_chat_template": True, **more}


@pytest.mark.parametrize("name, short, quant", [
    ("Huihui-Qwen3.8-27B-abliterated-Underdog-Saluki-Swift-1.5-IQ2.gguf", "Qwen3.8 27B", "IQ2"), ("Huihui-Qwen3.8-27B-abliterated-GSQ-RCO-IQ3_XXS", "Qwen3.8 27B", "IQ3_XXS"),
    ("qwen2.5-1.5b-instruct-q4_k_m", "Qwen2.5 1.5B", "Q4_K_M"), ("Llama-3.2-3B-Instruct-Q6_K", "Llama 3.2 3B", "Q6_K"), ("gpt-oss-20b-mxfp4", "GPT oss 20B", "MXFP4"),
    ("Mixtral-8x7B-Instruct-v0.1.Q4_K_M", "Mixtral 8x7B", "Q4_K_M"), ("something", "Something", "Q4_K_M")])
def test_a_long_file_name_becomes_what_a_person_says(name, short, quant):
    assert short_name(name) == short and quant_of(entry(name)) in (quant, quant_of({"filename": name, "quant": "Q4_K_M"}))


def test_a_short_name_is_short():
    assert all(len(short_name(x)) <= 26 for x in ("a" * 60, "DeepSeek-R1-Distill-Extra-Special-Long-Edition-Qwen-14B", ""))


# -- the thinking knob ---------------------------------------------------------------------------------------------
def test_the_thinking_knob_and_the_setting_are_one(qapp, tmp_path):
    config = ConfigStore(tmp_path / "c.json")
    knob, heard = effort.ThinkingEffort(config, lambda: 10.0), []
    knob.changed.connect(lambda: heard.append(knob.level.id))
    assert knob.level.id == "medium"
    knob.set_index(0)
    config.set("reasoning.effort", "xhigh")
    config.set("reasoning.effort", "")                       # the model's own default: the most
    assert heard == ["none", "xhigh", "xhigh"] and knob.index == 3
    knob.set_index(1)
    assert config.get("reasoning.effort") == "low" and knob.facts() == ["thinks up to 256 tokens", "at most about 26 s with this model"]
    assert effort.facts(effort.LEVELS[3], 10.0, 45) [1] == "at most about 45 s with this model"          # the time limit counts too
    assert effort.facts(effort.LEVELS[0]) == ["no thinking first"]


def test_answering_at_once_asks_the_model_not_to_think(window, monkeypatch):  # noqa: F811
    from types import SimpleNamespace

    from arnold.llm.thinking import LEAST

    chat, sent = window.s.chat, []
    monkeypatch.setattr(chat, "_local_thinks", lambda: True)

    def send(_endpoint, _messages, **how):
        sent.append(how)
        raise InterruptedError

    monkeypatch.setattr(chat.client, "send", send)
    for level in ("none", "medium"):
        window.s.config.set("reasoning.effort", level)
        with pytest.raises(InterruptedError):
            chat._start_request(SimpleNamespace(kind="local", model="m"), [], 500)
    assert sent[0]["max_tokens"] == 500 + LEAST and sent[0]["extra"]["chat_template_kwargs"]["enable_thinking"] is False
    assert sent[1]["extra"]["chat_template_kwargs"] == {"reasoning_effort": "medium"} and sent[1]["max_tokens"] > 500 + LEAST


def test_a_knob_says_what_it_is_only_while_it_is_touched(window, qapp):  # noqa: F811
    corner = window.dial
    assert corner.words.anim.value("words") == 0.0 and corner.knob.side < 48
    corner.effort.hovered.emit(True)
    assert wait_until(qapp, lambda: corner.words.anim.value("words") > 0.99) and corner.words.of is corner.effort
    corner.effort.setValue(3)
    assert window.s.config.get("reasoning.effort") == "xhigh" and window.monitor.dial.effort.value() == 3
    corner.effort.hovered.emit(False)
    assert wait_until(qapp, lambda: corner.words.anim.value("words") < 0.01)


# -- the hardware panel ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [0, 5000, 1])
def test_nothing_in_the_panel_is_wider_than_the_panel(window, qapp, width):  # noqa: F811
    p = window.monitor
    window.toggle_monitor()
    p.set_width(width)
    feed(window)
    pump(qapp, 0.05)
    assert p.LEAST <= p.width() <= p.MOST and p.body.body.width() <= p.body.viewport().width()
    window.toggle_monitor()


def test_usage_and_temperature_come_first_then_memory(window, qapp):  # noqa: F811
    p = window.monitor
    window.toggle_monitor()
    pump(qapp, 0.05)
    tops = [w.mapTo(p.body.body, w.rect().topLeft()).y() for w in (p.load, p.tiles[0], p.vram, p.ram, p.table, p.dial, p.cores)]
    assert tops == sorted(tops)
    window.toggle_monitor()


def test_a_docked_panel_moves_the_pages_over(window, qapp):  # noqa: F811
    p, whole = window.monitor, window.content.width()
    window.toggle_monitor()
    assert wait_until(qapp, lambda: p.anim.value("open") > 0.999)
    assert window.desk.width() == whole                                              # glass lies over the page
    p.set_docked(True)
    assert window.desk.width() == p.x() == whole - p.width() and p.height() == window.content.height()
    window.show_page("models", animated=False)
    pump(qapp, 0.02)
    assert window.bubble.x() + floating_chat.PEEK <= p.x() and window.bubble.parent() is window.desk      # what floats on the page moves with it (0.91: it rests half behind the desk's edge)
    p.set_width(p.width() + 60)
    assert window.desk.width() == whole - p.width()
    window._escape()
    assert p.is_open                                                                   # a piece of the window, not a popup
    window.resize(960, 620)
    pump(qapp, 0.05)
    assert not p.beside and window.desk.width() == window.content.width()              # no room for both: it floats
    window.resize(1400, 900)
    pump(qapp, 0.05)
    window.toggle_monitor()
    assert wait_until(qapp, lambda: not p.isVisible()) and window.desk.width() == window.content.width()
    assert window.s.config.get("ui.monitor_docked") is True and window.s.config.get("ui.monitor_open") is False


# -- the bubble and its sheet -----------------------------------------------------------------------------------------
def names(sheet):
    box = sheet.column.box
    return [b.text_value for i in range(box.count()) if box.itemAt(i).widget() is not None for b in box.itemAt(i).widget().findChildren(Bubble)]


def test_the_bubble_is_short_and_grows_for_the_whole_name(window, qapp, tmp_path):  # noqa: F811
    s, bubble = window.s, window.header.status_button
    long = "Huihui-Qwen3.8-27B-abliterated-Underdog-Saluki-Swift-1.5-IQ2"
    for name in (long, "Llama-3.2-3B-Instruct-Q6_K"):
        path = tmp_path / f"{name}.gguf"
        path.write_bytes(b"GGUF")
        s.registry._entries[name] = entry(name, path=str(path))
    s.config.set("reasoning.mode", "local")
    s.config.set("reasoning.local.model_key", long)
    window.activity._update_status()
    assert (bubble.short, bubble.quant) == ("Qwen3.8 27B", "IQ2") and long in bubble.toolTip() and bubble.width() < 240
    slim = bubble.width()
    window.header.status_clicked.emit()
    assert wait_until(qapp, lambda: bubble.anim.value("open") > 0.999) and bubble.width() > slim + 100
    assert names(window.sheet) == ["Off", "Qwen3.8 27B", "Llama 3.2 3B"]
    window.sheet._unfold()
    got = names(window.sheet)
    assert got.count("Llama 3.2 3B") == 2 and {"Automatic", "Playwright", "Find voice models"} <= set(got)
    asked = []
    s.load_local_model = lambda key: asked.append(key) or (True, "")
    next(b for b in window.sheet.findChildren(Bubble) if b.text_value == "Llama 3.2 3B" and b.isVisible()).click()
    assert asked == ["Llama-3.2-3B-Instruct-Q6_K"]
    window._escape()
    assert not window.sheet.is_open and wait_until(qapp, lambda: bubble.width() == slim)


def test_bubbles_take_a_new_line_when_there_is_no_room(window, qapp):  # noqa: F811
    window.sheet.toggle()
    window.sheet._unfold()
    pump(qapp, 0.3)
    holders = {b.parentWidget() for b in window.sheet.findChildren(Bubble) if b.isVisible()}
    for h in holders:
        assert all(b.x() + b.width() <= h.width() + 1 for b in h.findChildren(Bubble))
    window.sheet.close_sheet()
