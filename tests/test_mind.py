"""How a reply comes about (0.64): ideas read out of running thoughts, the trace of a turn, the map made from it.

Fixture evidence only: the thoughts are written by hand, the "models" are tests/helpers.FakeOpenAI servers."""
from __future__ import annotations

import pytest

from arnold.core import thoughts
from arnold.core.mind import KEEP, Mind, MindWatcher, Trace, host
from arnold.core.thoughts import Reader, alike, kind_of, name, words
from helpers import wait_until
from test_cortex_chat import OPENER, cortex_server, turn, world  # noqa: F401 - fixtures

THOUGHT = """The user asks why rainbows are curved.

Sunlight is refracted, reflected and dispersed inside raindrops. The refraction angle follows Snell's law.

Wait, is the angle measured from the sun or from the antisolar point?

Alternatively I could explain the curve with a compass drawing.

Let me verify the numbers: 180 - 137.6 = 42.4 degrees.

```python
def rainbow_angle(n):
    return n * 2
```

So the final explanation is: a cone of raindrops around the antisolar point."""


def ideas(text: str, size: int = 9999, question: str = "Why are rainbows curved?") -> list:
    reader = Reader(question)
    out = []
    for i in range(0, len(text), size):
        out += reader.feed(text[i:i + size])
    return out + reader.close()


# -- ideas ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, kind", [
    ("The user wants a short explanation.", "goal"), ("Wait, that is not right.", "doubt"), ("Hmm, the sign looks odd.", "doubt"),
    ("Alternatively we could use energy.", "turn"), ("Let me double-check the second step.", "check"), ("So the answer is 12.", "result"),
    ("Then 3 * 4 = 12 metres.", "sum"), ("Water is denser than ice.", "idea"),
    ("O usuário quer uma explicação curta.", "goal"), ("Espera, isso está errado.", "doubt"), ("Vou conferir o segundo passo.", "check"),
    ("Portanto a resposta é 12.", "result"), ("Outra forma seria usar energia.", "turn"),
])
def test_the_kind_of_a_step_comes_from_its_own_words(text, kind):
    assert kind_of(text) == kind


def test_a_thought_becomes_ideas_in_its_own_words():
    found = ideas(THOUGHT)
    assert [i.kind for i in found] == ["goal", "idea", "doubt", "turn", "sum", "code", "result"] or \
        {"goal", "doubt", "turn", "code", "result"} <= {i.kind for i in found}
    for i in found:
        assert i.label and len(i.label) <= 26
        assert i.label.casefold() in " ".join(i.text.split()).casefold()               # nothing is made up
    assert next(i for i in found if i.kind == "code").label == "rainbow_angle"


@pytest.mark.parametrize("size", [1, 3, 7, 40])
def test_it_does_not_matter_how_the_text_is_cut(size):
    whole, parts = ideas(THOUGHT), ideas(THOUGHT, size)
    assert [(i.kind, i.label) for i in parts] == [(i.kind, i.label) for i in whole]


def test_a_reader_says_what_it_is_still_waiting_for():
    r = Reader()
    assert r.feed("Sunlight is refracted inside") == []
    assert "refracted" in r.pending
    r.close()
    assert r.pending == ""


def test_names_leave_out_the_small_words():
    assert name("The secondary rainbow comes from two reflections inside the drop.") == "Secondary rainbow"
    assert name("Snell's law: the ratio of the sines is constant.") == "Snell's law"
    assert name("o céu é azul por causa da dispersão de Rayleigh").lower() in ("dispersão de rayleigh", "céu", "azul")
    assert name("and so it is what it was") == ""


def test_words_that_differ_by_an_ending_are_one():
    assert words("raindrops refract") & words("a raindrop refracts") == words("raindrop refract")
    assert alike(words("light in raindrops"), words("raindrop light")) == 1.0
    assert alike(words("light"), words("sound")) == 0.0


# -- the trace -----------------------------------------------------------------------------------------------------------------
class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def told(events: list, live: bool = False) -> tuple[Trace, Mind, list]:
    clock = Clock()
    trace = Trace(clock)
    mind, beats = Mind(trace), []
    for at, kind, data in events:
        clock.t = at
        trace.add(kind, **data)
        if live:
            beats += mind.follow()
    beats += mind.follow()
    return trace, mind, beats


def a_turn(size: int = 25) -> list:
    out = [(0.0, "ask", dict(text="Why are rainbows curved?", via="typed")),
           (0.1, "recall", dict(rules=["Explain with pictures."], facts=["I like watching storms."])),
           (0.2, "call", dict(who="cortex", name="Small 1.5B", alone=False)),
           (0.5, "search", dict(query="rainbow curve")),
           (1.0, "take", dict(text="Round drops, I'd bet. Let me see it better.")),
           (1.4, "found", dict(sources=[dict(title="Rainbow", url="https://en.wikipedia.org/wiki/Rainbow"), dict(title="Snell's law", url="https://www.britannica.com/x")], error="")),
           (1.5, "call", dict(who="core", name="Big 27B", alone=False))]
    t = 2.0
    for i in range(0, len(THOUGHT), size):
        out.append((t, "think", dict(text=THOUGHT[i:i + size])))
        t += 0.1
    for part in ("Sunlight is refracted inside raindrops. ", "All raindrops that send you colour lie on a cone around the antisolar point. "):
        out.append((t, "said", dict(text=part)))
        t += 0.1
    return [*out, (t, "draw", dict(on=True)), (t + 1, "visual", dict(title="A cone of drops", kind="scene", id="v1")), (t + 1, "draw", dict(on=False)),
            (t + 2, "end", dict(status="ok"))]


def test_a_long_thought_stays_one_event():
    trace, _mind, _beats = told(a_turn())
    assert len(trace.of("think")) == 1 and trace.text("think") == THOUGHT
    assert len(trace.of("said")) == 1


def test_a_pause_begins_a_new_event():
    clock = Clock()
    trace = Trace(clock)
    trace.add("think", text="a")
    clock.t = 5.0
    trace.add("think", text="b")
    assert len(trace.events) == 2 and trace.text("think") == "ab"


# -- the map ---------------------------------------------------------------------------------------------------------------------
def test_the_map_holds_what_the_turn_was_made_of():
    _trace, mind, _beats = told(a_turn())
    kinds = [n.kind for n in mind.nodes.values()]
    for kind in ("question", "rule", "memory", "small", "take", "web", "article", "model", "goal", "doubt", "turn", "code", "result", "answer", "visual"):
        assert kind in kinds, kind
    labels = {n.kind: n.label for n in mind.nodes.values()}
    assert labels["model"] == "Big 27B" and labels["small"] == "Small 1.5B" and labels["visual"] == "A cone of drops"
    assert {n.label for n in mind.nodes.values() if n.kind == "article"} == {"en.wikipedia.org", "britannica.com"}
    assert ("web", "article0") in mind.links and ("article0", "core") in mind.links and ("take", "core") in mind.links
    assert mind.done


def test_what_the_answer_says_lights_up_the_ideas_it_came_from():
    _trace, mind, _beats = told(a_turn())
    used = [n for n in mind.nodes.values() if n.used]
    assert used and any(n.kind == "result" for n in used)
    assert all((n.id, "answer") in mind.links for n in used)
    assert not next(n for n in mind.nodes.values() if n.kind == "turn").used             # the compass did not make it


def test_without_thoughts_the_points_of_the_answer_are_the_ideas():
    events = [(0.0, "ask", dict(text="Why is the sky blue?", via="typed")), (0.1, "call", dict(who="cortex", name="Small", alone=True)),
              (0.5, "said", dict(text="Sunlight is scattered by air molecules. Short wavelengths are scattered more than long ones. ")), (1.0, "end", dict(status="ok"))]
    _trace, mind, _beats = told(events)
    points = [n for n in mind.nodes.values() if n.thought]
    assert points and all(n.used for n in points)
    assert mind.thinker == "cortex"


def test_beats_only_speak_of_what_is_there_and_end_at_the_map():
    """Whoever follows the beats one by one has the same map as the one who looks at the end."""
    _trace, mind, beats = told(a_turn(11), live=True)
    nodes, links = set(), set()
    for b in beats:
        if b.what == "node":
            assert b.node not in nodes and (not b.other or b.other in nodes)
            nodes.add(b.node)
        elif b.what == "link":
            assert {b.node, b.other} <= nodes
            links.add((b.node, b.other))
        elif b.what == "merge":
            assert {b.node, b.other} <= nodes
            nodes.discard(b.node)
        elif b.what in ("pulse", "fire", "work"):
            assert b.node in nodes and (not b.other or b.other in nodes)
    assert nodes == set(mind.nodes)


def test_a_very_long_thought_keeps_a_map_one_can_read():
    subjects = ["gravity", "rotation", "friction", "magnetism", "pressure", "humidity", "refraction", "diffraction", "polarisation", "convection", "radiation",
                "viscosity", "turbulence", "resonance", "elasticity", "capillarity", "buoyancy", "torsion", "inertia", "entropy"]
    text = "".join(f"{subjects[i].capitalize()} drives {subjects[(i + 3) % 20]} through {subjects[(i + 7) % 20]}, and {subjects[(i + 12) % 20]} shapes "
                   f"{subjects[(i + 18) % 20]} afterwards. " for i in range(20))
    _trace, mind, beats = told([(0.0, "ask", dict(text="Explain the machine.", via="typed")), (0.1, "call", dict(who="core", name="Big", alone=False)),
                                (1.0, "think", dict(text=text)), (2.0, "end", dict(status="ok"))])
    thoughts_ = [n for n in mind.nodes.values() if n.thought]
    assert len(thoughts_) <= mind.most and any(b.what == "merge" for b in beats)
    assert sum(n.count for n in thoughts_) == len(subjects)                                # nothing is dropped: it joins another one
    for a, b in mind.links:
        assert a in mind.nodes and b in mind.nodes


def test_only_web_addresses_can_be_opened():
    events = a_turn()
    events[5] = (1.4, "found", dict(sources=[dict(title="x", url="javascript:alert(1)"), dict(title="y", url="file:///c:/x")], error=""))
    _trace, mind, _beats = told(events)
    assert all(n.url == "" for n in mind.nodes.values() if n.kind == "article")
    assert host("https://www.example.org/a") == "example.org"


# -- a real turn of the chat -------------------------------------------------------------------------------------------------------
def watch(world) -> MindWatcher:  # noqa: F811
    return MindWatcher(world.chat, model_name=lambda who: "Big 27B" if who == "core" else "Small 1.5B")


def test_a_turn_of_the_chat_is_traced_with_its_thoughts(qapp, world):  # noqa: F811
    watcher = watch(world)
    world.cortex.reply = OPENER
    world.model.script = [("think", "The user asks about Brazil. The president is elected for four years.", "The president is Lula.", "stop")] * 2
    reply = turn(qapp, world, "who is the president of Brazil, and since when? explain how elections work there", search=True)
    trace = watcher.of(reply["id"])
    assert trace is not None and trace.done and trace is watcher.now
    kinds = [e.kind for e in trace.events]
    assert kinds[0] == "ask" and "end" in kinds                                             # (a visual may come after the end)
    for kind in ("call", "search", "found", "think", "said"):
        assert kind in kinds, (kind, kinds)
    assert "four years" in trace.text("think") and trace.text("said") == reply["content"]
    assert trace.of("found")[0].data["sources"][0]["url"] == "https://example.org/b"
    assert "think" not in str(reply.get("content")) and "four years" not in str(world.chat.conversation.messages)     # kept in memory only


def test_the_small_model_alone_is_told_apart(qapp, world):  # noqa: F811
    watcher = watch(world)
    world.cortex.reply = "Hi Sam! Good to see you."
    reply = turn(qapp, world, "hi Arnold")
    call = watcher.of(reply["id"]).of("call")
    assert len(call) == 1 and call[0].data["who"] == "cortex" and call[0].data["name"] == "Small 1.5B"


def test_only_the_last_turns_are_kept_and_another_chat_ends_the_running_one(qapp, world):  # noqa: F811
    watcher = watch(world)
    world.cortex.reply = "Hello!"
    first = turn(qapp, world, "hi")
    for i in range(KEEP):
        watcher.traces[f"old{i}"] = Trace()
    turn(qapp, world, "hello")
    assert len(watcher.traces) == KEEP and watcher.of(first["id"]) is None
    world.chat.new_conversation()
    assert wait_until(qapp, lambda: watcher.now is None, 2)


def test_the_kinds_of_ideas_have_a_look():
    from arnold.ui.mind_view import LOOK

    for kind in (*thoughts.KINDS, "question", "model", "small", "take", "web", "article", "memory", "rule", "record", "visual", "voice", "answer"):
        icon, color, radius, label = LOOK[kind]
        from arnold.ui.icons import _PATHS

        assert icon in _PATHS and color.startswith("#") and 10 < radius < 40 and label
