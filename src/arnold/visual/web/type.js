/* Formulas and words as loose glyphs (Arnold's own), so they can be written, moved and turned into one
 * another on a canvas, the way Manim does it. KaTeX lays a formula out once, out of sight; each character,
 * rule and root sign is then read back with its place. Everything is measured at 100 px and scaled. */
(function () {
  "use strict";
  var AV = window.AV, cache = Object.create(null), bench = null, probe = null, count = 0;
  var RULES = ".frac-line,.overline-line,.underline-line,.hline,.rule";

  function measure(font, c) {
    if (!probe) probe = document.createElement("canvas").getContext("2d");
    probe.font = font;
    return probe.measureText(c);
  }
  function keep(key, set) {
    if (++count > 400) { cache = Object.create(null); count = 0; }
    cache[key] = set;
    return set;
  }
  /* {w, h, glyphs: [{c, style, weight, family, size, x, y (baseline), w}], rules: [{x, y, w, h}],
     paths: [{d, x, y, sx, sy, clip}]}, all in px at a font size of 100. */
  AV.typeset = function (tex) {
    var key = "t" + tex;
    if (cache[key]) return cache[key];
    if (!bench) {
      bench = AV.el("div");
      bench.style.cssText = "position:absolute;left:0;top:0;visibility:hidden;pointer-events:none;white-space:nowrap;font-size:100px;line-height:1.2;z-index:-1";
      document.body.appendChild(bench);
    }
    var box = AV.el("div");
    box.style.display = "inline-block";
    bench.appendChild(box);
    AV.tex(tex, box, true);
    var at = box.getBoundingClientRect(), out = {w: at.width, h: at.height, glyphs: [], rules: [], paths: []};
    var walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT), node, range = document.createRange();
    while ((node = walk.nextNode())) {
      var s = node.nodeValue, cs = getComputedStyle(node.parentElement), size = parseFloat(cs.fontSize);
      var font = cs.fontStyle + " " + cs.fontWeight + " " + size + "px " + cs.fontFamily;
      for (var i = 0; i < s.length; i++) {
        var c = String.fromCodePoint(s.codePointAt(i)), n = c.length;
        if (!/[\s\u200b-\u200f\u2060-\u2064]/.test(c)) {
          range.setStart(node, i); range.setEnd(node, i + n);
          var r = range.getBoundingClientRect();
          if (r.height > 0) {
            var m = measure(font, c), up = m.fontBoundingBoxAscent, all = up + m.fontBoundingBoxDescent;
            out.glyphs.push({c: c, style: cs.fontStyle, weight: cs.fontWeight, family: cs.fontFamily, size: size,
                             x: r.left - at.left, y: r.top - at.top + (all ? r.height * up / all : r.height * 0.8), w: r.width});
          }
        }
        i += n - 1;
      }
    }
    Array.prototype.forEach.call(box.querySelectorAll(RULES), function (e) {
      var r = e.getBoundingClientRect(), q = getComputedStyle(e), b = parseFloat(q.borderBottomWidth) || parseFloat(q.borderTopWidth) || 0;
      if (r.width > 0) out.rules.push({x: r.left - at.left, y: (b ? r.bottom - b : r.top) - at.top, w: r.width, h: b || r.height || 4});
    });
    Array.prototype.forEach.call(box.querySelectorAll("svg"), function (e) {
      var v = (e.getAttribute("viewBox") || "").split(/\s+/).map(Number), r = e.getBoundingClientRect(), hold = (e.closest(".hide-tail") || e.parentElement).getBoundingClientRect();
      if (v.length !== 4 || !r.height) return;
      var k = r.height / v[3], stretch = e.getAttribute("preserveAspectRatio") === "none";
      Array.prototype.forEach.call(e.querySelectorAll("path"), function (p) {
        out.paths.push({d: new Path2D(p.getAttribute("d")), x: r.left - at.left, y: r.top - at.top, sx: stretch ? r.width / v[2] : k, sy: k,
                        clip: [hold.left - at.left, Math.min(r.top, hold.top) - at.top, Math.min(r.width, hold.width), Math.max(r.height, hold.height)]});
      });
    });
    bench.removeChild(box);
    return keep(key, out);
  };
  /* Plain words the same way. */
  AV.typesetText = function (text, weight) {
    var key = "w" + (weight || 500) + text;
    if (cache[key]) return cache[key];
    var font = (weight || 500) + " 100px " + AV.FONT, m = measure(font, text), out = {w: m.width, h: 120, glyphs: [], rules: [], paths: []};
    Array.from(text).reduce(function (sofar, c) {
      if (c.trim()) { var x = measure(font, sofar).width; out.glyphs.push({c: c, style: "normal", weight: String(weight || 500), family: AV.FONT, size: 100, x: x, y: 92, w: measure(font, sofar + c).width - x}); }
      return sofar + c;
    }, "");
    return keep(key, out);
  };

  function setFont(g, q, k) { g.font = q.style + " " + q.weight + " " + (q.size * k).toFixed(2) + "px " + q.family; }
  /* One glyph with its baseline start at x, y. ``written`` 0..1: first its outline is traced, then it fills. */
  AV.drawGlyph = function (g, q, x, y, k, color, alpha, written) {
    if (alpha <= 0.003) return;
    setFont(g, q, k);
    g.textAlign = "left"; g.textBaseline = "alphabetic";
    if (written == null || written >= 1) { g.globalAlpha = alpha; g.fillStyle = color; g.fillText(q.c, x, y); return; }
    if (written <= 0) return;
    var line = Math.min(1, written / 0.7), fill = Math.max(0, (written - 0.45) / 0.55), len = q.size * k * 3.2;
    g.strokeStyle = color; g.lineWidth = Math.max(0.7, q.size * k * 0.022); g.lineJoin = "round";
    g.globalAlpha = alpha * (1 - fill * fill); g.setLineDash([len * line, len]); g.strokeText(q.c, x, y); g.setLineDash([]);
    if (fill > 0) { g.globalAlpha = alpha * fill; g.fillStyle = color; g.fillText(q.c, x, y); }
  };
  function drawRest(g, set, x, y, k, color, alpha, grow) {
    g.globalAlpha = alpha; g.fillStyle = color;
    set.rules.forEach(function (r) { g.fillRect(x + r.x * k + r.w * k * (1 - grow) / 2, y + r.y * k, r.w * k * grow, Math.max(1, r.h * k)); });
    set.paths.forEach(function (p) {
      g.save();
      g.beginPath(); g.rect(x + p.clip[0] * k, y + p.clip[1] * k, p.clip[2] * k * grow, p.clip[3] * k); g.clip();
      g.translate(x + p.x * k, y + p.y * k); g.scale(p.sx * k, p.sy * k);
      g.fill(p.d);
      g.restore();
    });
  }
  /* A whole set with its top left corner at x, y. ``written`` 0..1 writes it from left to right. */
  AV.drawSet = function (g, set, x, y, k, color, alpha, written) {
    var a = alpha == null ? 1 : alpha, n = set.glyphs.length, w = written == null ? 1 : written, keepA = g.globalAlpha;
    set.glyphs.forEach(function (q, i) {
      var own = w >= 1 ? 1 : AV.clamp((w * 1.55 - i / Math.max(1, n)) / 0.55, 0, 1);
      AV.drawGlyph(g, q, x + q.x * k, y + q.y * k, k, color, a, own);
    });
    if (set.rules.length || set.paths.length) drawRest(g, set, x, y, k, color, a, AV.clamp(w * 1.6 - 0.3, 0, 1));
    g.globalAlpha = keepA;
  };
  /* Which glyph of one set becomes which glyph of the next: the longest run of equal characters in the same
     order first, then whatever equal characters are left (a term that changed sides). [[i, j], ...] */
  AV.matchGlyphs = function (A, B) {
    var a = A.glyphs, b = B.glyphs, n = a.length, m = b.length, D = [], i, j, pairs = [], ua = {}, ub = {};
    if (n * m > 90000) return pairs;
    for (i = 0; i <= n; i++) D.push(new Uint16Array(m + 1));
    for (i = n - 1; i >= 0; i--) for (j = m - 1; j >= 0; j--) D[i][j] = a[i].c === b[j].c ? D[i + 1][j + 1] + 1 : Math.max(D[i + 1][j], D[i][j + 1]);
    for (i = 0, j = 0; i < n && j < m;) {
      if (a[i].c === b[j].c && D[i][j] === D[i + 1][j + 1] + 1) { pairs.push([i, j]); ua[i] = ub[j] = 1; i++; j++; }
      else if (D[i + 1][j] >= D[i][j + 1]) i++; else j++;
    }
    for (j = 0; j < m; j++) if (!ub[j]) {
      var best = -1, d = 1e9;
      for (i = 0; i < n; i++) if (!ua[i] && a[i].c === b[j].c) { var e = Math.abs(a[i].x / A.w - b[j].x / B.w); if (e < d) { d = e; best = i; } }
      if (best >= 0) { pairs.push([best, j]); ua[best] = ub[j] = 1; }
    }
    return pairs;
  };
  /* One set turning into another at progress p. from/to: {set, x, y, k, color}. Equal characters travel on a
     slight arc; the rest of the old one leaves early and the rest of the new one arrives late. */
  AV.drawMorph = function (g, from, to, p, pairs, stay) {
    pairs = pairs || AV.matchGlyphs(from.set, to.set);
    var ua = {}, ub = {}, e = AV.ease.smooth(p), out = stay ? 0 : AV.clamp(1 - p / 0.45, 0, 1), into = AV.clamp((p - 0.5) / 0.5, 0, 1), old = g.globalAlpha;
    var far = Math.hypot(to.x - from.x, to.y - from.y) * 0.06 + 6;
    pairs.forEach(function (q) {
      ua[q[0]] = ub[q[1]] = 1;
      var a = from.set.glyphs[q[0]], b = to.set.glyphs[q[1]];
      var x0 = from.x + a.x * from.k, y0 = from.y + a.y * from.k, x1 = to.x + b.x * to.k, y1 = to.y + b.y * to.k;
      var size = AV.lerp(a.size * from.k, b.size * to.k, e), mine = Object.assign({}, b, {size: 1});
      AV.drawGlyph(g, mine, AV.lerp(x0, x1, e), AV.lerp(y0, y1, e) - Math.sin(Math.PI * e) * (Math.abs(x1 - x0) > 40 ? far : 0), size, AV.mix(from.color, to.color, e), old);
    });
    if (out > 0) {
      from.set.glyphs.forEach(function (q, i) { if (!ua[i]) AV.drawGlyph(g, q, from.x + q.x * from.k, from.y + q.y * from.k, from.k, from.color, old * out); });
      drawRest(g, from.set, from.x, from.y, from.k, from.color, old * out, 1);
    }
    if (into > 0) {
      to.set.glyphs.forEach(function (q, i) { if (!ub[i]) AV.drawGlyph(g, q, to.x + q.x * to.k, to.y + q.y * to.k + (1 - into) * 5, to.k, to.color, old * into); });
      drawRest(g, to.set, to.x, to.y, to.k, to.color, old * into, AV.ease.out(into));
    }
    g.globalAlpha = old;
  };

  // -- the playback bar: for everything that goes step by step ----------------------------------------------
  /* transport(body, {steps, at: [fractions], label(i), speed, onPlay(on), onStep(dir), onSeek(fraction), onSpeed(v)}):
     previous, play, next, a track with one mark per step, the count and the speed. */
  AV.transport = function (body, o) {
    var bar = AV.el("div", "av-trans"), track = AV.el("div", "av-track-bar"), fill = AV.el("i"), knob = AV.el("b"), count = AV.el("span", "n"), lang = o.lang || "en";
    var prev = AV.iconButton("prev", AV.tr("Previous step~Passo anterior", lang)), play = AV.iconButton("play", AV.tr("Play~Tocar", lang)), next = AV.iconButton("next", AV.tr("Next step~Próximo passo", lang));
    play.classList.add("main");
    body.classList.add("av-has-ctl");
    track.setAttribute("role", "slider"); track.tabIndex = 0; track.setAttribute("data-keys", "1");
    track.setAttribute("aria-label", AV.tr("Position~Posição", lang));
    track.appendChild(fill);
    (o.at || []).forEach(function (f, i) { if (!i) return; var m = AV.el("em"); m.style.left = (100 * f) + "%"; track.appendChild(m); });
    track.appendChild(knob);
    [prev, play, next, track, count].forEach(function (x) { bar.appendChild(x); });
    var speeds = [0.5, 1, 1.5, 2], sp = 1, spd = null;
    if (o.onSpeed) {
      spd = AV.el("button", "av-speed", "1×"); spd.type = "button"; spd.title = AV.tr("Speed~Velocidade", lang);
      spd.addEventListener("click", function () { sp = (sp + 1) % speeds.length; spd.textContent = speeds[sp] + "×"; o.onSpeed(speeds[sp]); });
      bar.appendChild(spd);
    }
    body.appendChild(bar);
    body.style.setProperty("--ctl", bar.offsetHeight + "px");
    prev.addEventListener("click", function () { o.onStep(-1); }); next.addEventListener("click", function () { o.onStep(1); });
    play.addEventListener("click", function () { o.onPlay(!T.on); });
    var held = false;
    function seek(e) { var r = track.getBoundingClientRect(); o.onSeek(AV.clamp((e.clientX - r.left) / Math.max(1, r.width), 0, 1)); }
    track.addEventListener("pointerdown", function (e) { held = true; try { track.setPointerCapture(e.pointerId); } catch (x) { /* synthetic */ } seek(e); e.preventDefault(); });
    track.addEventListener("pointermove", function (e) { if (held) seek(e); });
    ["pointerup", "pointercancel"].forEach(function (k) { track.addEventListener(k, function () { held = false; }); });
    track.addEventListener("keydown", function (e) { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); o.onStep(e.key === "ArrowRight" ? 1 : -1); } });
    var last = "";
    var T = {el: bar, on: false,
      set: function (fraction, step) {
        var f = (100 * AV.clamp(fraction, 0, 1)).toFixed(2) + "%", key = f + step;
        if (key === last) return;
        last = key;
        fill.style.width = f; knob.style.left = f;
        count.textContent = (step + 1) + " / " + o.steps;
        prev.disabled = step <= 0 && fraction <= 0; next.disabled = fraction >= 1;
        track.setAttribute("aria-valuenow", String(step + 1)); track.setAttribute("aria-valuemin", "1"); track.setAttribute("aria-valuemax", String(o.steps));
      },
      playing: function (on, ended) {
        T.on = on;
        play.setIcon(on ? "pause" : ended ? "reset" : "play", on ? AV.tr("Pause~Pausar", lang) : ended ? AV.tr("Again~De novo", lang) : AV.tr("Play~Tocar", lang));
      }};
    return T;
  };
})();
