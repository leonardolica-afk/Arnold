"""Bug hunt: the 3D globe's highlights and detail (owner, 2026-12-24: "highlighted content flickers off and on";
"the 3D globe's world looks noticeably worse").

Measured in the real page (offscreen here; the same in a real window): highlighted countries glowed only in
the detailed drawing, and a globe turned by itself from the moment it appeared, which drew it light, without
the glow, for as long as it was on screen; each drag or turn switched the glow off and on. Labels moved
between spots and disappeared for a frame or two while the globe turned.

The page is watched from outside, as a viewer would: what each frame paints (glow, line segments, label
texts), recorded through the canvas API; nothing in the page is there for the test.
"""
from __future__ import annotations

import json

import pytest

from helpers import pump
from test_visual_host import env, js, show  # noqa: F401  (the real page, shared with test_visual_host)

pytestmark = pytest.mark.webengine

RECORD = r"""
(function () {
  if (window.__frames) return true;
  var cur = {glow: 0, texts: [], lines: 0, t: 0}, frames = window.__frames = [];
  var proto = CanvasRenderingContext2D.prototype;
  var blur = Object.getOwnPropertyDescriptor(proto, 'shadowBlur');
  Object.defineProperty(proto, 'shadowBlur', {configurable: true, get: function () { return blur.get.call(this); },
    set: function (v) { if (v > cur.glow) cur.glow = v; blur.set.call(this, v); }});
  var fillText = proto.fillText, lineTo = proto.lineTo;
  proto.fillText = function (t) { cur.texts.push(String(t)); return fillText.apply(this, arguments); };
  proto.lineTo = function () { cur.lines++; return lineTo.apply(this, arguments); };
  function tick(t) { cur.t = t; frames.push(cur); cur = {glow: 0, texts: [], lines: 0, t: 0}; requestAnimationFrame(tick); }
  requestAnimationFrame(tick);
  return true;
})()
"""

GLOBE_DRAWN = 1000      # a frame that drew the globe itself issues thousands of line segments (labels: none)


def globe(request: str) -> dict:
    from arnold.visual import planner

    return planner.plan(request, "auto", None).spec


def asia() -> dict:
    return globe("draw me a 3d globe with asia highlighted.")


def record(qapp, host, seconds: float) -> list[dict]:
    js(qapp, host, "window.__frames.splice(0).length")
    pump(qapp, seconds)
    return json.loads(js(qapp, host, "JSON.stringify(window.__frames.splice(0))"))


def blinks(frames: list[dict], labels: set[str], short_ms: float = 300) -> dict[str, int]:
    """Labels that were shown, or hidden, for less than short_ms between longer runs of the other."""
    out = {}
    drawn = [f for f in frames if f["texts"]]
    for label in labels:
        runs: list[list] = []                               # [shown?, first frame time, last frame time]
        for f in drawn:
            on = label in f["texts"]
            if runs and runs[-1][0] == on:
                runs[-1][2] = f["t"]
            else:
                if runs:
                    runs[-1][2] = f["t"]                    # a run lasts until the frame that ends it
                runs.append([on, f["t"], f["t"]])
        n = sum(1 for _, start, end in runs[1:-1] if end - start < short_ms)
        if n:
            out[label] = n
    return out


def test_highlighted_countries_glow_in_every_frame_that_draws_the_globe(qapp, env):  # noqa: F811
    host, log = env
    show(qapp, host, log, asia())
    js(qapp, host, RECORD)
    frames = record(qapp, host, 3.0)                       # the turn to Asia, then what follows
    globe = [f for f in frames if f["lines"] > GLOBE_DRAWN]
    assert globe, "the globe was never drawn"
    dark = [i for i, f in enumerate(globe) if f["glow"] <= 0]
    assert not dark, f"{len(dark)} of {len(globe)} frames drew Asia without its glow"


def test_a_globe_showing_places_stays_on_them_in_detail(qapp, env):  # noqa: F811
    host, log = env
    show(qapp, host, log, asia())
    js(qapp, host, RECORD)
    frames = record(qapp, host, 4.5)                        # the turn to Asia (1.3 s), then what follows
    globe = [f for f in frames if f["lines"] > GLOBE_DRAWN]
    assert len(globe) >= 3, "the globe did not turn to Asia"
    still_ms = frames[-1]["t"] - globe[-1]["t"]
    assert still_ms >= 1500, f"the globe kept turning away from Asia (last redraw {still_ms:.0f} ms before the end)"
    # Its last drawing, once still, is the detailed one: detailed coast and borders have many more segments.
    assert globe[-1]["lines"] > 2 * min(f["lines"] for f in globe[:3]), [f["lines"] for f in globe[-3:]]


def test_a_plain_globe_still_turns_by_itself(qapp, env):  # noqa: F811
    host, log = env
    spec = globe("show me the 3d globe")
    assert not spec.get("countries") and not spec.get("markers")
    show(qapp, host, log, spec)
    js(qapp, host, RECORD)
    frames = [f for f in record(qapp, host, 1.5) if f["lines"] > GLOBE_DRAWN]
    assert len(frames) >= 10, "a globe with nothing to show no longer turns by itself"


def test_labels_do_not_blink_while_the_globe_turns(qapp, env):  # noqa: F811
    host, log = env
    spec = asia()
    labels = {c["label"] for c in spec["countries"]}
    show(qapp, host, log, spec)
    js(qapp, host, RECORD)
    turn = record(qapp, host, 1.6)                          # the turn to Asia: labels sweep across each other
    js(qapp, host, "window.ArnoldViz.focus('country-392'); true")                  # Japan: another turn
    turn += record(qapp, host, 1.6)
    assert not blinks(turn, labels)


def test_no_label_appears_while_the_globe_turns_to_a_place(qapp, env):  # noqa: F811
    # 0.39: a spot free for 0.3 s mid-turn was often taken a frame or two after its label appeared (2 of 6 full
    # runs failed the test above on a busy machine). Labels that come into view wait for the turn to end.
    host, log = env
    show(qapp, host, log, asia())
    js(qapp, host, RECORD)
    record(qapp, host, 2.4)                                 # the turn to Asia, and its labels settling
    js(qapp, host, "window.ArnoldViz.focus('country-392'); true")                  # Japan, in the east
    record(qapp, host, 2.4)
    start = js(qapp, host, "window.ArnoldViz.focus('country-792'); performance.now()")     # Turkey: a long turn west
    # inside its 1.3 s by the page's own clock: on a busy machine the answer to this question comes later than asked
    drawn = [f for f in record(qapp, host, 1.3) if f["texts"] and start <= f["t"] <= start + 1250]
    assert len(drawn) >= 3
    before = set(drawn[0]["texts"])
    for f in drawn[1:]:
        assert set(f["texts"]) - {"Turkey"} <= before, (f["t"], sorted(set(f["texts"]) - before))
