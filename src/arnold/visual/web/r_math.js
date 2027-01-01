/* A derivation, one line at a time (Arnold's own). Each new line grows out of the one above it: equal
 * symbols travel to their new place and the rest is written, so the eye sees what changed. */
(function () {
  "use strict";
  var AV = window.AV;
  AV.semantics.math = function (spec) {
    if (!spec.plot) return;
    if (!(spec.plot.from < spec.plot.to)) AV.fail("math", "has a reversed plot range");
    AV.expr.compile(spec.plot.formula, ["x"]);
  };

  /* A small plot of one function on a 2D context: grid, axes, curve drawn up to ``p``. */
  AV.miniPlot = function (g, f, from, to, W, H, p, color) {
    var pen = AV.pen(g), n = 400, P = [], ys = [], i, x, y, pad = [12, 14, 24, 40];
    for (i = 0; i <= n; i++) { y = f(from + (to - from) * i / n); if (isFinite(y)) ys.push(y); }
    if (!ys.length) return null;
    ys.sort(function (a, b) { return a - b; });
    var lo = ys[Math.floor(ys.length * 0.02)], hi = ys[Math.floor(ys.length * 0.98)], room = (hi - lo) * 0.12 || Math.abs(hi) * 0.2 || 1;
    lo = Math.min(lo - room, lo > 0 && lo < (hi - lo) * 0.6 ? 0 : lo - room); hi += room;
    var X = function (v) { return pad[3] + (v - from) / (to - from) * (W - pad[1] - pad[3]); }, Y = function (v) { return pad[0] + (hi - v) / (hi - lo) * (H - pad[0] - pad[2]); };
    var sx = AV.nice((to - from) / Math.max(2, W / 80)), sy = AV.nice((hi - lo) / Math.max(2, H / 48)), k, v;
    g.lineWidth = 1; g.strokeStyle = AV.INK.grid; g.beginPath();
    for (k = Math.ceil(from / sx); k * sx <= to + 1e-9; k++) { v = Math.round(X(k * sx)) + 0.5; g.moveTo(v, pad[0]); g.lineTo(v, H - pad[2]); }
    for (k = Math.ceil(lo / sy); k * sy <= hi; k++) { v = Math.round(Y(k * sy)) + 0.5; g.moveTo(pad[3], v); g.lineTo(W - pad[1], v); }
    g.stroke();
    g.strokeStyle = AV.INK.axis; g.beginPath();
    if (from <= 0 && to >= 0) { v = Math.round(X(0)) + 0.5; g.moveTo(v, pad[0]); g.lineTo(v, H - pad[2]); }
    v = Math.round(Y(AV.clamp(0, lo, hi))) + 0.5; g.moveTo(pad[3], v); g.lineTo(W - pad[1], v); g.stroke();
    for (k = Math.ceil(from / sx); k * sx <= to + 1e-9; k++) pen.text(AV.fmt(k * sx), X(k * sx), H - 8, {size: 11, align: "center", color: AV.INK.dim, halo: false});
    for (k = Math.ceil(lo / sy); k * sy <= hi; k++) pen.text(AV.fmt(k * sy), pad[3] - 7, Y(k * sy), {size: 11, align: "right", base: "middle", color: AV.INK.dim, halo: false});
    var last = null;
    for (i = 0; i <= n * p; i++) {
      x = from + (to - from) * i / n; y = f(x);
      if (!isFinite(y) || (last != null && Math.abs(y - last) > (hi - lo) * 1.5)) P.push(NaN, NaN); else P.push(X(x), Y(y));
      last = isFinite(y) ? y : null;
    }
    g.save(); g.beginPath(); g.rect(pad[3], pad[0], W - pad[1] - pad[3], H - pad[0] - pad[2]); g.clip();
    pen.line(P, color || AV.GLOW[0], 2.2, {glow: true}); g.restore();
    return {X: X, Y: Y, lo: lo, hi: hi};
  };

  AV.renderers.math = function (body, spec, ctx) {
    var lang = spec.lang || "en", n = spec.steps.length, T = function (s) { return AV.tr(s, lang); };
    var view = AV.el("div", "av-view av-math"), list = AV.el("div", "av-math-list"), side = null, plot = null, over = null, g = null;
    view.appendChild(list); body.appendChild(view);
    var rows = spec.steps.map(function (s, i) {
      var row = AV.el("button", "av-math-row"), f = AV.el("div", "f"), t = AV.el("div", "t");
      row.type = "button"; f.appendChild(AV.tex(s.tex, AV.el("div"), true));
      if (s.note) AV.rich(s.note, t);
      row.appendChild(AV.el("span", "n", i + 1)); row.appendChild(f); row.appendChild(t);
      row.addEventListener("click", function () { ctx.select("step-" + i); });
      list.appendChild(row);
      return {el: row, f: f, box: f.firstChild, note: t, set: null};
    });
    if (spec.plot) {
      side = AV.el("div", "av-math-plot"); view.appendChild(side); plot = AV.canvas(side);
      view.classList.add("has-plot");
    }
    var few = n <= 3 && !spec.plot;                      // one to three lines have the stage to themselves: large, each with its words under it
    view.classList.toggle("few", few);
    over = AV.canvas(view); over.classList.add("over"); g = over.getContext("2d");
    var fn = spec.plot ? AV.expr.compile(spec.plot.formula, ["x"]) : null, drawn = 0;
    var shown = 0, playing = false, flight = null, after = null, wait = null, size = 24, gone = false, plotTween = null, begun = false;

    function fit() {                                     // the largest size at which the widest line fits
      var most = 1; spec.steps.forEach(function (s) { most = Math.max(most, AV.typeset(s.tex).w); });
      var room = list.clientWidth - (few ? 72 : view.clientWidth > 720 ? 330 : 64);
      size = AV.clamp(100 * room / most, 13, few ? Math.min(58, 12 + view.clientHeight / (9 + 4 * n)) : Math.min(30, 12 + view.clientHeight / 26));
      list.style.setProperty("--tex", size.toFixed(1) + "px");
      // and at which all of the lines are in view, if that keeps them readable
      for (var k = 0; k < 9 && size > 16 && list.scrollHeight > list.clientHeight + 1; k++) { size = Math.max(16, size * 0.93); list.style.setProperty("--tex", size.toFixed(1) + "px"); }
      if (plot) drawPlot(drawn);
    }
    function drawPlot(p) {
      drawn = p; plot.fit(); var c = plot.getContext("2d");
      c.setTransform(plot.dpr, 0, 0, plot.dpr, 0, 0); c.clearRect(0, 0, plot.cssW, plot.cssH);
      AV.miniPlot(c, fn, spec.plot.from, spec.plot.to, plot.cssW, plot.cssH, p);
    }
    function mark() {
      rows.forEach(function (r, i) { r.el.classList.toggle("on", i < shown); r.el.classList.toggle("now", i === shown - 1); });
      bar.set(n > 1 ? (shown - 1) / (n - 1) : 1, shown - 1);
    }
    function reach(row, smooth) { AV.bring(row.el, smooth); }
    function clear() { g.setTransform(over.dpr, 0, 0, over.dpr, 0, 0); g.clearRect(0, 0, over.cssW, over.cssH); }
    /* End the line being written at once; returns what was to follow it. */
    function land() { var then = after; after = null; if (flight) { flight.stop(); flight = null; } rows.forEach(function (r) { r.box.style.opacity = ""; }); clear(); return then; }
    function place(r, i) {
      var a = r.box.getBoundingClientRect(), v = view.getBoundingClientRect();
      return {set: AV.typeset(spec.steps[i].tex), x: a.left - v.left, y: a.top - v.top, k: size / 100, color: "#d6dadd"};
    }
    /* Line i grows out of line i - 1 (the first one is written). */
    function reveal(i, then) {
      land();
      shown = i + 1; mark();
      var r = rows[i];
      reach(r, true);
      if (AV.quiet()) { if (then) then(); return; }
      r.box.style.opacity = "0";
      if (r.set == null) r.set = i ? AV.matchGlyphs(AV.typeset(spec.steps[i - 1].tex), AV.typeset(spec.steps[i].tex)) : [];
      var glyphs = AV.typeset(spec.steps[i].tex).glyphs.length;
      after = then;
      flight = AV.tween(i ? 950 : AV.clamp(500 + glyphs * 34, 700, 2000), function (p) {
        if (gone) return;
        over.fit(); clear();
        var to = place(r, i);
        if (!i) AV.drawSet(g, to.set, to.x, to.y, to.k, to.color, 1, p);
        else AV.drawMorph(g, place(rows[i - 1], i - 1), to, p, r.set, true);
      }, function () { flight = null; after = null; r.box.style.opacity = ""; clear(); if (then) then(); }, function (p) { return p; });
    }
    function pause() { return 900 + 34 * AV.clamp((spec.steps[shown - 1].note || "").length + spec.steps[shown - 1].tex.length * 0.4, 16, 150); }
    function run(on) {
      if (wait) { clearTimeout(wait); wait = null; }
      playing = on && shown < n;
      bar.playing(playing, !playing && shown >= n);
      if (playing) wait = setTimeout(function () { if (gone || !playing) return; if (!ctx.shown()) { run(true); return; } reveal(shown, function () { run(true); }); }, AV.quiet() ? 0 : pause());
    }
    function go(i, still) { i = AV.clamp(i, 0, n - 1); if (i === shown - 1) return; if (i === shown && !still) reveal(i); else { land(); shown = i + 1; mark(); reach(rows[i], true); } }
    var bar = AV.transport(body, {steps: n, lang: lang, at: spec.steps.map(function (_, i) { return n > 1 ? i / (n - 1) : 0; }),
      onPlay: function (on) { if (on && shown >= n) { shown = 0; reveal(0, function () { run(true); }); bar.playing(true); } else run(on); },
      onStep: function (d) { run(false); go(shown - 1 + d); }, onSeek: function (f) { run(false); go(Math.round(f * (n - 1)), true); }});
    if (n < 2) bar.el.hidden = true;
    if (n < 2) body.style.setProperty("--ctl", "0px");
    fit(); over.fit();
    /* The first line is written when the derivation comes into view, which on a storyboard may be much later. */
    function begin() {
      if (begun) return;
      begun = true;
      reveal(0, function () { run(true); });
      if (plot) plotTween = AV.tween(1700, drawPlot, null, AV.ease.inOut);
    }
    if (AV.quiet()) { begun = true; shown = n; mark(); drawn = 1; if (plot) drawPlot(1); bar.playing(false, true); }
    else if (ctx.shown()) begin(); else mark();
    return {
      items: spec.steps.map(function (s, i) { return {id: "step-" + i, label: String(i + 1), detail: s.note ? plainText(s.note) : s.tex}; }),
      hint: T("Step through with ‹ › or press play.~Avance com ‹ › ou aperte tocar."), ready: Promise.resolve(),
      about: {lang: lang, tex: spec.steps.length > 1 ? [spec.steps[0].tex, spec.steps[n - 1].tex] : [spec.steps[0].tex]},
      enter: begin,
      focus: function (id) { begun = true; run(false); go(+id.slice(5)); },
      reset: function () { if (!begun) return; land(); shown = 0; reveal(0, function () { run(true); }); bar.playing(true); },
      resize: function () { var then = land(); fit(); over.fit(); if (then) then(); },
      snapshot: function () { return {step: shown - 1, playing: playing}; },
      dispose: function () { gone = true; land(); if (wait) clearTimeout(wait); if (plotTween) plotTween.stop(); }
    };
  };
  function plainText(s) { return s.replace(/\$([^$]*)\$/g, function (_, t) { return t.replace(/\\[a-zA-Z]+ ?/g, "").replace(/[{}]/g, ""); }); }
  AV.plainText = plainText;
})();
