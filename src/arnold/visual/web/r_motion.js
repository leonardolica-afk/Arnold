/* Animated explanations (Arnold's own): objects on a 14 x 8 stage and what they do, step by step, in the
 * spirit of Manim. The whole animation is a function of time: a frame at any moment is worked out from the
 * list of actions, so it can be played, stopped, scrubbed and run backwards without drifting.
 * A visual only lists objects and actions; every movement here is this page's own code. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2, W0 = 14.4, H0 = 8.2, N = 120;
  var COLORS = {white: "#eef4f9", grey: "#8b98a5", blue: "#8fd0ff", amber: "#ffc46b", teal: "#5ee0c4", rose: "#ff8fb1", violet: "#b39dff", orange: "#ff9b73", green: "#9be38a"};
  var NEEDS = {text: ["text"], tex: ["tex"], dot: [], circle: ["r"], rect: ["w", "h"], line: ["x2", "y2"], arrow: ["x2", "y2"], polygon: ["points"],
               axes: ["w", "h", "from", "to", "low", "high"], curve: ["on", "formula"], area: ["on", "from", "to"]};
  var ACTS = {draw: [], fade_in: [], fade_out: [], move: ["x", "y"], morph: ["to"], turn: ["by"], grow: ["by"], paint: ["color"], flash: [], travel: ["at"], wait: []};

  AV.semantics.motion = function (spec) {
    var by = Object.create(null), total = 0;
    spec.objects.forEach(function (o) { if (by[o.id]) AV.fail("motion", "repeats an object"); by[o.id] = o; });
    spec.objects.forEach(function (o) {
      NEEDS[o.type].forEach(function (k) { if (!(k in o)) AV.fail(o.type, "is missing " + k); });
      if (o.type === "polygon" && o.points.length % 2) AV.fail("polygon", "has half a point");
      if (o.type === "axes" && !(o.from < o.to && o.low < o.high)) AV.fail("axes", "have a reversed range");
      var host = by[o.on || ""];
      if (o.type === "curve") { if (!host || host.type !== "axes") AV.fail("curve", "needs axes"); AV.expr.compile(o.formula, ["x"]); }
      else if (o.type === "area" && (!host || host.type !== "curve")) AV.fail("area", "needs a curve");
      else if (o.type === "dot" && "on" in o && (!host || (host.type !== "curve" && host.type !== "axes"))) AV.fail("dot", "rides on something that is not a curve");
      if ("from" in o && "to" in o && !(o.from < o.to)) AV.fail(o.type, "has a reversed range");
    });
    spec.steps.forEach(function (s) {
      s.actions.forEach(function (a) {
        ACTS[a.do].concat(a.do === "wait" ? [] : ["id"]).forEach(function (k) { if (!(k in a)) AV.fail(a.do, "is missing " + k); });
        ["id", "to"].forEach(function (k) { if (k in a && !by[a[k]]) AV.fail("action", "uses an object that is not on the stage"); });
        if (a.do === "travel" && !("on" in by[a.id])) AV.fail("travel", "needs a dot on a curve");
        total += a.seconds || 1;
      });
    });
    if (total > 240) AV.fail("motion", "is too long");
  };

  /* When everything happens: actions of a step run together, "after" ones wait for those before them; each step
     then holds long enough for its sentence to be read. */
  function schedule(spec) {
    var t = 0.15;
    return spec.steps.map(function (s) {
      var start = t, from = 0, end = 0;
      var acts = s.actions.map(function (a) { var d = a.seconds || 1; if (a.after) from = end; var q = {a: a, t: start + from, d: d}; end = Math.max(end, from + d); return q; });
      var read = AV.clamp(0.9 + AV.plainText(s.note).length * 0.052 - end, 0.55, 6);
      t = start + end + read;
      return {start: start, end: start + end, stop: t, acts: acts, note: s.note};
    });
  }

  // -- outlines ---------------------------------------------------------------------------------------------
  function dense(P, closed) {                              // N points at equal distances along a path
    var n = P.length / 2, L = [0], i, all = 0, out = new Float32Array(N * 2), m = closed ? n : n - 1;
    for (i = 0; i < m; i++) { var a = i * 2, b = ((i + 1) % n) * 2; all += Math.hypot(P[b] - P[a], P[b + 1] - P[a + 1]); L.push(all); }
    if (!all) { for (i = 0; i < N; i++) { out[i * 2] = P[0]; out[i * 2 + 1] = P[1]; } return out; }
    for (var k = 0, s = 0; k < N; k++) {
      var want = all * k / (closed ? N : N - 1);
      while (s < m - 1 && L[s + 1] < want) s++;
      var f = (want - L[s]) / ((L[s + 1] - L[s]) || 1), p = s * 2, q = ((s + 1) % n) * 2;
      out[k * 2] = P[p] + (P[q] - P[p]) * f; out[k * 2 + 1] = P[p + 1] + (P[q + 1] - P[p + 1]) * f;
    }
    return out;
  }
  function turnSense(P) { var s = 0; for (var i = 0; i < N; i++) { var j = (i + 1) % N; s += P[i * 2] * P[j * 2 + 1] - P[j * 2] * P[i * 2 + 1]; } return s; }
  /* Line the second outline up with the first, so points do not cross over on the way. */
  function align(A, B) {
    if (turnSense(A) * turnSense(B) < 0) { var R = new Float32Array(N * 2); for (var i = 0; i < N; i++) { R[i * 2] = B[(N - 1 - i) * 2]; R[i * 2 + 1] = B[(N - 1 - i) * 2 + 1]; } B = R; }
    function centre(P) { var x = 0, y = 0; for (var i = 0; i < N; i++) { x += P[i * 2]; y += P[i * 2 + 1]; } return [x / N, y / N]; }
    var a = centre(A), b = centre(B), best = 0, least = 1e18;
    for (var s = 0; s < N; s += 2) { var d = 0; for (i = 0; i < N; i += 4) { var j = ((i + s) % N) * 2; d += Math.pow(A[i * 2] - a[0] - B[j] + b[0], 2) + Math.pow(A[i * 2 + 1] - a[1] - B[j + 1] + b[1], 2); } if (d < least) { least = d; best = s; } }
    var out = new Float32Array(N * 2); for (i = 0; i < N; i++) { out[i * 2] = B[((i + best) % N) * 2]; out[i * 2 + 1] = B[((i + best) % N) * 2 + 1]; }
    return out;
  }

  AV.renderers.motion = function (body, spec, ctx) {
    var lang = spec.lang || "en", T = function (s) { return AV.tr(s, lang); };
    var plan = schedule(spec), total = plan[plan.length - 1].stop, by = Object.create(null), born = Object.create(null);
    spec.objects.forEach(function (o) { by[o.id] = o; });
    spec.steps.forEach(function (s) { s.actions.forEach(function (a) { if (a.do === "draw" || a.do === "fade_in") born[a.id] = 1; if (a.do === "morph") born[a.to] = 1; }); });
    var acts = []; plan.forEach(function (s) { acts = acts.concat(s.acts); });
    var fns = Object.create(null); spec.objects.forEach(function (o) { if (o.type === "curve") fns[o.id] = AV.expr.compile(o.formula, ["x"]); });

    var view = AV.el("div", "av-view av-motion"), cap = AV.el("div", "av-cap"), capText = AV.el("p"), c = AV.canvas(view), g = c.getContext("2d"), pen = AV.pen(g);
    cap.appendChild(capText); view.appendChild(cap); body.appendChild(view);
    var t = 0, playing = !AV.quiet(), speed = 1, dirty = true, U = 60, ox = 0, oy = 0, step = -1, morphs = Object.create(null), hover = null;

    // -- places: stage units to pixels; what stands on axes uses the axes' own numbers --
    function X(x) { return ox + x * U; }
    function Y(y) { return oy - y * U; }
    function axesPoint(ax, x, y) { return [(ax.x || 0) + ((x - ax.from) / (ax.to - ax.from) - 0.5) * ax.w, (ax.y || 0) + ((y - ax.low) / (ax.high - ax.low) - 0.5) * ax.h]; }
    function centre(o) {
      if (o.type === "line" || o.type === "arrow") return [((o.x || 0) + o.x2) / 2, ((o.y || 0) + o.y2) / 2];
      if (o.type === "polygon") { var x = 0, y = 0, n = o.points.length / 2; for (var i = 0; i < n; i++) { x += o.points[i * 2]; y += o.points[i * 2 + 1]; } return [x / n, y / n]; }
      if (o.type === "curve" || o.type === "area") { var a = axesOf(o); return [a.x || 0, a.y || 0]; }
      return [o.x || 0, o.y || 0];
    }
    function axesOf(o) { var h = by[o.on]; return h && h.type === "curve" ? by[h.on] : h; }
    /* The outline in stage units, before moves and turns; null for words and axes. */
    function outline(o, s) {
      var P = [], i, a, f;
      if (o.type === "circle" || o.type === "dot") { var r = o.type === "dot" ? 0.09 * (o.size || 1) : o.r, q = o.type === "dot" ? spot(o, s) : [o.x || 0, o.y || 0]; for (i = 0; i < 72; i++) P.push(q[0] + r * Math.cos(TAU * i / 72 + Math.PI / 2), q[1] + r * Math.sin(TAU * i / 72 + Math.PI / 2)); return {p: P, closed: true}; }
      if (o.type === "rect") { var x = o.x || 0, y = o.y || 0, w = o.w / 2, h = o.h / 2; return {p: [x - w, y + h, x + w, y + h, x + w, y - h, x - w, y - h], closed: true}; }
      if (o.type === "polygon") return {p: o.points, closed: true};
      if (o.type === "line" || o.type === "arrow") return {p: [o.x || 0, o.y || 0, o.x2, o.y2], closed: false};
      if (o.type === "curve") { a = by[o.on]; f = fns[o.id]; var from = Math.max(a.from, o.from == null ? a.from : o.from), to = Math.min(a.to, o.to == null ? a.to : o.to); for (i = 0; i <= 240; i++) { var u = from + (to - from) * i / 240, v = f(u); if (isFinite(v) && v >= a.low - (a.high - a.low) * 0.02 && v <= a.high + (a.high - a.low) * 0.02) P.push.apply(P, axesPoint(a, u, v)); else if (P.length) P.push(NaN, NaN); } return {p: P, closed: false, curve: true}; }
      if (o.type === "area") { var cu = by[o.on]; a = by[cu.on]; f = fns[cu.id]; var base = AV.clamp(0, a.low, a.high); P.push.apply(P, axesPoint(a, o.from, base)); for (i = 0; i <= 160; i++) { u = o.from + (o.to - o.from) * i / 160; v = f(u); P.push.apply(P, axesPoint(a, u, isFinite(v) ? AV.clamp(v, a.low, a.high) : base)); } P.push.apply(P, axesPoint(a, o.to, base)); return {p: P, closed: true}; }
      return null;
    }
    function spot(o, s) {                                   // where a dot is: free, or at x = at on its curve or axes
      if (!o.on) return [o.x || 0, o.y || 0];
      var h = by[o.on], at = s ? s.at : o.at || 0;
      if (h.type === "axes") return axesPoint(h, at, o.y || 0);
      var a = by[h.on], v = fns[h.id](at); return axesPoint(a, at, isFinite(v) ? AV.clamp(v, a.low, a.high) : a.low);
    }
    function words(o) { return o.type === "tex" ? AV.typeset(o.tex) : AV.typesetText(o.text, 500); }

    /* What every object looks like at time t. */
    function state(t) {
      var S = Object.create(null);
      spec.objects.forEach(function (o) { S[o.id] = {show: o.hidden || born[o.id] ? 0 : 1, drawn: 1, dx: 0, dy: 0, turn: 0, size: 1, color: COLORS[o.color || (o.type === "axes" ? "grey" : o.type === "text" || o.type === "tex" ? "white" : "blue")], at: o.at || 0, flash: 0, into: null, p: 0}; });
      for (var i = 0; i < acts.length; i++) {
        var q = acts[i], a = q.a; if (q.t > t || a.do === "wait") continue;
        var r = AV.clamp((t - q.t) / q.d, 0, 1), e = AV.ease.smooth(r), s = S[a.id], o = by[a.id];
        if (a.do === "draw") { s.show = 1; s.drawn = r; }
        else if (a.do === "fade_in") { s.show = Math.max(s.show, e); s.drawn = 1; }
        else if (a.do === "fade_out") s.show *= 1 - e;
        else if (a.do === "move") { var m = centre(o); s.dx = AV.lerp(s.dx, a.x - m[0], e); s.dy = AV.lerp(s.dy, a.y - m[1], e); }
        else if (a.do === "turn") s.turn += a.by * e;
        else if (a.do === "grow") s.size *= AV.lerp(1, Math.max(0.01, a.by), e);
        else if (a.do === "paint") s.color = AV.mix(s.color, COLORS[a.color], e);
        else if (a.do === "travel") s.at = AV.lerp(s.at, a.at, e);
        else if (a.do === "flash") s.flash = r < 1 ? Math.sin(Math.PI * r) : 0;
        else if (a.do === "morph") { if (r >= 1) { s.show = 0; S[a.to].show = 1; S[a.to].drawn = 1; } else { s.into = a.to; s.p = r; } }
      }
      // what stands on something moves with it
      spec.objects.forEach(function (o) { if (!o.on) return; var h = by[o.on], a = h.type === "curve" ? by[h.on] : h, s = S[o.id], A = S[a.id]; s.dx += A.dx; s.dy += A.dy; if (o.type !== "dot") { s.pivot = centre(a); s.size *= A.size; s.turn += A.turn; } });
      return S;
    }

    // -- drawing --
    function moved(o, s, P) {                              // stage units -> pixels, with the object's own moves
      var m = s.pivot || (o.type === "dot" ? spot(o, s) : centre(o)), a = s.turn * Math.PI / 180, ca = Math.cos(a) * s.size, sa = Math.sin(a) * s.size, out = new Float32Array(P.length);
      for (var i = 0; i < P.length; i += 2) { var x = P[i] - m[0], y = P[i + 1] - m[1]; out[i] = X(m[0] + s.dx + x * ca - y * sa); out[i + 1] = Y(m[1] + s.dy + x * sa + y * ca); }
      return out;
    }
    function trace(P, closed) { g.beginPath(); for (var i = 0, up = true; i < P.length; i += 2) { if (P[i] !== P[i]) { up = true; continue; } if (up) g.moveTo(P[i], P[i + 1]); else g.lineTo(P[i], P[i + 1]); up = false; } if (closed) g.closePath(); }
    function lengthOf(P, closed) { var l = 0; for (var i = 2; i < P.length; i += 2) { var d = Math.hypot(P[i] - P[i - 2], P[i + 1] - P[i - 1]); if (d === d) l += d; } if (closed) l += Math.hypot(P[0] - P[P.length - 2], P[1] - P[P.length - 1]); return l; }
    function stroke(o, s, P, closed, color, width, drawn) {
      trace(P, closed);
      if (drawn < 1) { var l = lengthOf(P, closed); g.setLineDash([l * AV.ease.inOut(drawn), l]); pen.inkRaw(color, width); g.setLineDash([]); }
      else pen.ink(color, width, {glow: true, dash: o.dashed ? [U * 0.12, U * 0.1] : null, cap: o.dashed ? "butt" : "round"});
    }
    pen.inkRaw = function (color, width) { g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = color; g.lineWidth = width; g.stroke(); };
    /* Where words stand and how large: their own size, or what fits a narrow stage; they never hang over its edge
       (unless they were sent off it on purpose). */
    function wordBox(o, s) {
      var set = words(o), k = (o.size || (o.type === "tex" ? 0.62 : 0.5)) * U * s.size / 100, cx = (o.x || 0) + s.dx, cy = (o.y || 0) + s.dy, x = X(cx), y = Y(cy), room = c.cssW - 16, low = c.cssH - 62;
      if (Math.abs(cx) <= W0 / 2 && Math.abs(cy) <= H0 / 2) {
        if (set.w * k > room) k = room / set.w;
        var hw = set.w * k / 2, hh = set.h * k / 2; x = AV.clamp(x, 8 + hw, Math.max(8 + hw, c.cssW - 8 - hw)); y = AV.clamp(y, 4 + hh, Math.max(4 + hh, low - hh));
      }
      return {set: set, k: k, x: x, y: y};
    }
    function paintWords(o, s) {
      var q = wordBox(o, s), set = q.set, k = q.k, x = q.x, y = q.y;
      if (s.turn) { g.save(); g.translate(x, y); g.rotate(-s.turn * Math.PI / 180); AV.drawSet(g, set, -set.w * k / 2, -set.h * k / 2, k, s.color, s.show, s.drawn); g.restore(); }
      else AV.drawSet(g, set, x - set.w * k / 2, y - set.h * k / 2, k, s.color, s.show, s.drawn);
    }
    function wordPlace(o, s) { var q = wordBox(o, s); return {set: q.set, x: q.x - q.set.w * q.k / 2, y: q.y - q.set.h * q.k / 2, k: q.k, color: s.color}; }
    function paintAxes(o, s) {
      var p = AV.ease.inOut(s.drawn), n = 12, i, v, q;
      var zx = AV.clamp(0, o.from, o.to), zy = AV.clamp(0, o.low, o.high), A = moved(o, s, [].concat(axesPoint(o, o.from, zy), axesPoint(o, o.to, zy), axesPoint(o, zx, o.low), axesPoint(o, zx, o.high)));
      pen.arrow(A[0], A[1], AV.lerp(A[0], A[2] + U * 0.18, p), AV.lerp(A[1], A[3], p), s.color, 1.6, {head: 9}); pen.arrow(A[4], A[5], AV.lerp(A[4], A[6], p), AV.lerp(A[5], A[7] - U * 0.18, p), s.color, 1.6, {head: 9});
      var sx = AV.nice((o.to - o.from) / Math.min(n, Math.max(2, o.w * 1.1))), sy = AV.nice((o.high - o.low) / Math.min(n, Math.max(2, o.h * 1.2))), size = AV.clamp(U * 0.2, 9.5, 15), keep = g.globalAlpha;
      g.globalAlpha = keep * AV.clamp(s.drawn * 2 - 1, 0, 1);
      for (i = Math.ceil(o.from / sx - 1e-9); i * sx <= o.to + 1e-9; i++) { v = i * sx; if (Math.abs(v - zx) < sx * 0.01) continue; q = moved(o, s, axesPoint(o, v, zy)); pen.seg(q[0], q[1] - 4, q[0], q[1] + 4, s.color, 1.2); pen.text(AV.fmt(v), q[0], q[1] + size + 7, {align: "center", size: size, color: s.color, halo: false}); }
      for (i = Math.ceil(o.low / sy - 1e-9); i * sy <= o.high + 1e-9; i++) { v = i * sy; if (Math.abs(v - zy) < sy * 0.01) continue; q = moved(o, s, axesPoint(o, zx, v)); pen.seg(q[0] - 4, q[1], q[0] + 4, q[1], s.color, 1.2); pen.text(AV.fmt(v), q[0] - 9, q[1] + 0.5, {align: "right", base: "middle", size: size, color: s.color, halo: false}); }
      g.globalAlpha = keep;
    }
    function paint(o, s, S) {
      if (s.show <= 0.003 && !s.into) return;
      g.globalAlpha = s.show; g.globalCompositeOperation = "source-over";
      if (s.into) { morph(o, s, by[s.into], S[s.into], s.p); g.globalAlpha = 1; return; }
      var width = Math.max(2, U * 0.042);
      if (o.type === "text" || o.type === "tex") paintWords(o, s);
      else if (o.type === "axes") paintAxes(o, s);
      else {
        var sh = outline(o, s), P = moved(o, s, sh.p), fill = o.type === "area" ? 0.3 : o.type === "dot" ? 1 : o.fill ? 0.28 : 0;
        if (o.type === "arrow") { var e = AV.ease.inOut(s.drawn); pen.arrow(P[0], P[1], AV.lerp(P[0], P[2], e), AV.lerp(P[1], P[3], e), s.color, width, {glow: true, head: U * 0.24}); }
        else if (o.type === "dot") { var q = moved(o, s, spot(o, s)); pen.dot(q[0], q[1], Math.max(3.5, U * 0.09 * (o.size || 1) * s.size) * AV.ease.back(s.drawn), s.color, {glow: 3.2}); }
        else {
          if (fill) { trace(P, true); g.globalAlpha = s.show * fill * AV.clamp(s.drawn * 1.8 - 0.8, 0, 1); g.fillStyle = s.color; g.fill(); g.globalAlpha = s.show; }
          stroke(o, s, P, sh.closed, s.color, o.type === "area" ? 1.2 : width, s.drawn);
        }
      }
      if (s.flash) {
        var m = o.type === "dot" ? spot(o, s) : centre(o), r = (o.type === "text" || o.type === "tex" ? wordPlace(o, s).set.w * wordPlace(o, s).k / 2 / U : o.r || Math.max(o.w || 0.6, o.h || 0.6) / 2) * U;
        pen.ring(X(m[0] + s.dx), Y(m[1] + s.dy), r + 6 + U * 0.35 * s.flash, s.color, 2, {glow: true, alpha: s.flash});
      }
      g.globalAlpha = 1;
    }
    function isWords(o) { return o.type === "text" || o.type === "tex"; }
    function morph(a, sa, b, sb, p) {
      var key = a.id + ">" + b.id, goal = Object.assign({}, sb, {show: 1, drawn: 1});
      g.globalAlpha = 1;
      if (isWords(a) && isWords(b)) { if (!morphs[key]) morphs[key] = AV.matchGlyphs(words(a), words(b)); AV.drawMorph(g, wordPlace(a, sa), wordPlace(b, goal), p, morphs[key]); return; }
      var A = outline(a, sa), B = outline(b, goal), e = AV.ease.smooth(p);
      if (!A || !B || A.closed !== B.closed) {               // nothing to match: one fades into the other
        var f = Object.assign({}, sa, {into: null, show: 1 - e}); paint(a, f); paint(b, Object.assign(goal, {show: e})); return;
      }
      var P = dense(clean(moved(a, sa, A.p)), A.closed), Q = dense(clean(moved(b, goal, B.p)), B.closed); if (A.closed) Q = align(P, Q);
      var M = new Float32Array(N * 2); for (var i = 0; i < N * 2; i++) M[i] = P[i] + (Q[i] - P[i]) * e;
      var color = AV.mix(sa.color, sb.color, e), fa = a.fill || a.type === "dot" || a.type === "area" ? 0.28 : 0, fb = b.fill || b.type === "dot" || b.type === "area" ? 0.28 : 0, fill = AV.lerp(fa, fb, e);
      trace(M, A.closed); if (fill > 0.01) { g.globalAlpha = fill; g.fillStyle = color; g.fill(); g.globalAlpha = 1; } pen.ink(color, Math.max(2, U * 0.042), {glow: true});
    }
    function clean(P) { var out = []; for (var i = 0; i < P.length; i += 2) if (P[i] === P[i]) out.push(P[i], P[i + 1]); return out.length > 2 ? out : [0, 0, 1, 1]; }

    function size() { c.fit(); var room = c.cssH - 58; U = Math.max(8, Math.min(c.cssW / W0, room / H0)); ox = c.cssW / 2; oy = room / 2 + 4; dirty = true; }
    function frame() {
      g.setTransform(c.dpr, 0, 0, c.dpr, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, c.cssW, c.cssH);
      var S = state(t);
      spec.objects.forEach(function (o) { paint(o, S[o.id], S); });
      var i = stepAt(t); if (i !== step) { step = i; caption(i); }
      bar.set(t / total, i);
    }
    function stepAt(t) { for (var i = plan.length - 1; i > 0; i--) if (t >= plan[i].start - 0.001) return i; return 0; }
    function caption(i) {
      var fresh = AV.el("p"); AV.rich(plan[i].note, fresh);
      var old = capText; capText = fresh; cap.appendChild(fresh);
      if (AV.quiet()) { cap.removeChild(old); return; }
      fresh.animate([{opacity: 0, transform: "translateY(5px)"}, {opacity: 1, transform: "none"}], {duration: 300, easing: "ease-out"});
      old.animate([{opacity: 1}, {opacity: 0}], {duration: 160, fill: "forwards"}).finished.then(function () { if (old.parentNode) cap.removeChild(old); }, function () {});
    }
    function seek(x) { t = AV.clamp(x, 0, total); dirty = true; }
    function play(on) { if (on && t >= total - 0.01) t = 0; playing = on; bar.playing(on, !on && t >= total - 0.01); dirty = true; }
    /* ‹ and ›: to the start of the step and play it; back from inside a step returns to its start. */
    function go(d) { var i = stepAt(t); if (d > 0) { if (i + 1 < plan.length) { seek(plan[i + 1].start); play(true); } else { play(false); seek(total); bar.playing(false, true); } } else { seek(t - plan[i].start > 0.8 || !i ? plan[i].start : plan[i - 1].start); play(!AV.quiet()); } }
    var bar = AV.transport(body, {steps: plan.length, lang: lang, at: plan.map(function (s) { return s.start / total; }), onPlay: play, onStep: go,
      onSeek: function (f) { seek(f * total); play(false); }, onSpeed: function (v) { speed = v; }});
    size(); if (AV.quiet()) t = total; bar.playing(playing, !playing);
    var loop = AV.loop(function (dt) {
      if (!ctx.shown()) return;
      if (playing) { t += dt * speed; dirty = true; if (t >= total) { t = total; play(false); } }
      if (!dirty) return;
      dirty = false; frame();
    });
    c.addEventListener("click", function () { play(!playing); });
    return {
      items: spec.steps.map(function (s, i) { return {id: "scene-" + i, label: String(i + 1), detail: AV.plainText(s.note)}; }),
      hint: T("Click to pause; drag the bar to go back.~Clique para pausar; arraste a barra para voltar."), ready: Promise.resolve(),
      about: {lang: lang, how: spec.steps.map(function (s) { return AV.plainText(s.note); }), tex: spec.objects.filter(function (o) { return o.type === "tex"; }).slice(0, 3).map(function (o) { return o.tex; })},
      focus: function (id) { var i = +id.slice(6); if (stepAt(t) !== i || !playing) { seek(plan[i].start); play(!AV.quiet()); if (AV.quiet()) seek(plan[i].end); } },
      reset: function () { seek(0); play(!AV.quiet()); },
      resize: size,
      snapshot: function () { return {step: stepAt(t), playing: playing, time: +t.toFixed(2)}; },
      dispose: function () { loop.stop(); }
    };
  };
})();
