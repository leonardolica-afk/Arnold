/* How a thing works, part by part (Arnold's own; the rules of the data are in arnold/visual/system.py).
 * The parts are laid out in the order things pass through them, groups get a frame, links are routed round the
 * parts, and a point of light walks each way through the system, step by step, while its figures count along. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2;
  var LOOKS = {}, ROW = 1, COLOURS = AV.SPACE_COLOURS;

  AV.semantics.system = function (spec) {
    var ids = Object.create(null), groups = Object.create(null), seen = Object.create(null), nf = (spec.figures || []).length;
    (spec.groups || []).forEach(function (g) { if (groups[g.id]) AV.fail("groups", "repeats " + g.id); groups[g.id] = 1; });
    spec.parts.forEach(function (p) { if (ids[p.id]) AV.fail("parts", "repeats " + p.id); ids[p.id] = 1; if (p.group && !groups[p.group]) AV.fail("parts", "is in an unknown group"); });
    spec.links.forEach(function (a) { var k = a.from + " " + a.to; if (!ids[a.from] || !ids[a.to] || a.from === a.to || seen[k]) AV.fail("links", "is not a link between two parts"); seen[k] = 1; });
    (spec.modes || []).forEach(function (m) { m.steps.forEach(function (s) { if (!ids[s.at]) AV.fail("steps", "is at an unknown part"); if (s.values && s.values.length !== nf) AV.fail("steps", "needs one value per figure"); }); });
  };

  // -- the little pictures: each fills a box of w by h round (0, 0); ``a`` is how busy the part is, ``t`` the time ---------
  function chance(k) { var v = Math.sin(k * 127.1 + 11.7) * 43758.5453; return v - Math.floor(v); }
  function strokes(g, c, w) { g.strokeStyle = c; g.lineWidth = w; g.lineCap = "round"; g.lineJoin = "round"; }
  function path(g, a, close) { g.beginPath(); for (var i = 0; i < a.length; i += 2) if (i) g.lineTo(a[i], a[i + 1]); else g.moveTo(a[0], a[1]); if (close) g.closePath(); }
  function disc(g, x, y, r) { g.beginPath(); g.arc(x, y, r, 0, TAU); }
  function bar(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r == null ? Math.min(w, h) / 2 : r); g.fill(); }
  LOOKS.box = function (g, w, h, c) { var s = Math.min(w, h) * 0.36; strokes(g, c, 2); path(g, [0, -s, s, -s / 2, s, s / 2, 0, s, -s, s / 2, -s, -s / 2], true); g.stroke(); path(g, [-s, -s / 2, 0, 0, s, -s / 2]); g.stroke(); path(g, [0, 0, 0, s]); g.stroke(); };
  LOOKS.person = function (g, w, h, c) { var s = Math.min(w, h); g.fillStyle = c; disc(g, 0, -s * 0.17, s * 0.15); g.fill(); g.beginPath(); g.arc(0, s * 0.38, s * 0.29, Math.PI, TAU); g.closePath(); g.fill(); };
  LOOKS.screen = function (g, w, h, c, a, t) {
    var s = Math.min(w * 0.72, h * 1.15), k = s * 0.6; strokes(g, c, 2); g.beginPath(); g.roundRect(-s / 2, -k * 0.62, s, k, 4); g.stroke(); path(g, [-s * 0.16, k * 0.56, s * 0.16, k * 0.56]); g.stroke();
    g.fillStyle = c; for (var i = 0; i < 3; i++) bar(g, -s * 0.38, -k * 0.44 + i * k * 0.25, s * (0.3 + 0.34 * chance(i + 3) + a * 0.1 * Math.sin(t * 3 + i * 2)), 3);
  };
  LOOKS.document = function (g, w, h, c) { var s = Math.min(w, h) * 0.8, k = s * 0.38, e = s / 2; strokes(g, c, 2); path(g, [-k, -e, k * 0.4, -e, k, -e + k * 0.6, k, e, -k, e], true); g.stroke(); path(g, [k * 0.4, -e, k * 0.4, -e + k * 0.6, k, -e + k * 0.6]); g.stroke(); g.fillStyle = AV.rgba(c, 0.8); for (var i = 0; i < 3; i++) bar(g, -k * 0.6, -s * 0.06 + i * s * 0.15, k * (i === 2 ? 0.7 : 1.2), 2.5); };
  LOOKS.text = function (g, w, h, c, a, t) { var s = Math.min(w * 0.72, 92), n = 4, gap = Math.min(11, h / 5); g.fillStyle = c; for (var i = 0; i < n; i++) { var full = [1, 0.82, 0.94, 0.55][i], typed = a > 0.02 ? AV.clamp((t * 1.4) % 5 - i * 0.7, 0, 1) : 1; bar(g, -s / 2, (i - (n - 1) / 2) * gap - 2, s * full * AV.lerp(1, typed, a), 4); } };
  LOOKS.image = function (g, w, h, c, a, t) {
    var s = Math.min(w * 0.76, h * 1.15), k = Math.min(h * 0.82, s * 0.7), x = -s / 2, y = -k / 2, i;
    g.save(); g.beginPath(); g.roundRect(x, y, s, k, 5); g.fillStyle = AV.rgba(c, 0.13); g.fill(); g.clip();
    g.fillStyle = AV.rgba("#ffc46b", 0.9); disc(g, x + s * 0.68, y + k * 0.32, k * 0.13); g.fill();
    g.fillStyle = AV.rgba(c, 0.62); g.beginPath(); g.moveTo(x, y + k); for (i = 0; i <= 20; i++) g.lineTo(x + s * i / 20, y + k * (0.66 - 0.2 * Math.sin(i / 20 * 5.2 + 0.4))); g.lineTo(x + s, y + k); g.fill();
    g.restore(); strokes(g, AV.rgba(c, 0.75), 1.4); g.beginPath(); g.roundRect(x, y, s, k, 5); g.stroke();
    if (a > 0.02) { var q = (t * 0.45) % 1, b = k * (0.62 - 0.2 * q); strokes(g, AV.rgba("#ff9b73", a), 1.6); g.setLineDash([4, 3]); g.strokeRect(x + s * (0.18 + 0.28 * q), y + k * (0.12 + 0.14 * q), b * 1.1, b); g.setLineDash([]); }
  };
  LOOKS.table = function (g, w, h, c) { var s = Math.min(w * 0.7, h * 1.2), k = s * 0.62, i, j; g.fillStyle = c; for (j = 0; j < 4; j++) for (i = 0; i < 3; i++) { g.fillStyle = AV.rgba(c, j ? 0.34 + 0.2 * chance(i * 3 + j) : 0.95); bar(g, -s / 2 + i * s / 3 + 1.5, -k / 2 + j * k / 4 + 1.5, s / 3 - 3, k / 4 - 3, 2); } };
  LOOKS.database = function (g, w, h, c, a, t) {
    var s = Math.min(w * 0.44, h * 0.7), e = s * 0.17, k = Math.min(h * 0.74, s * 1.08), i; strokes(g, c, 2);
    g.fillStyle = AV.rgba(c, 0.13); g.beginPath(); g.ellipse(0, -k / 2 + e, s / 2, e, 0, Math.PI, TAU); g.lineTo(s / 2, k / 2 - e); g.ellipse(0, k / 2 - e, s / 2, e, 0, 0, Math.PI); g.closePath(); g.fill(); g.stroke();
    g.beginPath(); g.ellipse(0, -k / 2 + e, s / 2, e, 0, 0, Math.PI); g.stroke();
    for (i = 1; i < 3; i++) { g.strokeStyle = AV.rgba(c, 0.55 + 0.45 * a * (0.5 + 0.5 * Math.sin(t * 5 - i * 1.6))); g.beginPath(); g.ellipse(0, -k / 2 + e + i * (k - 2 * e) / 3, s / 2, e, 0, 0, Math.PI); g.stroke(); }
  };
  LOOKS.chart = function (g, w, h, c, a, t) { var s = Math.min(w * 0.62, h * 1.1), k = s * 0.62; g.fillStyle = c; for (var i = 0; i < 5; i++) { var v = [0.4, 0.62, 0.5, 0.82, 1][i] * (1 + 0.12 * a * Math.sin(t * 4 + i * 1.3)); bar(g, -s / 2 + i * s / 5 + 1.5, k / 2 - k * v, s / 5 - 3, k * v, 2.5); } };
  LOOKS.layers = function (g, w, h, c, a, t) { var n = w > 90 ? 5 : 4, s = Math.min(w * 0.62, 96), k = Math.min(h * 0.84, 74), b = s / n * 0.52; for (var i = 0; i < n; i++) { g.fillStyle = AV.rgba(c, 0.45 + 0.4 * (1 - i / n) + 0.55 * a * Math.max(0, Math.sin(t * 4.2 - i * 1.1))); bar(g, -s / 2 + (i + 0.5) * s / n - b / 2, -k / 2, b, k, 3); } };
  LOOKS.network = function (g, w, h, c, a, t) {
    var L = [3, 4, 2], s = Math.min(w * 0.66, 96), k = Math.min(h * 0.86, 72), at = function (l, i) { return [-s / 2 + l * s / 2, (i - (L[l] - 1) / 2) * k / 3.6]; }, l, i, j, p, q; strokes(g, AV.rgba(c, 0.34), 1);
    for (l = 0; l < 2; l++) for (i = 0; i < L[l]; i++) for (j = 0; j < L[l + 1]; j++) { p = at(l, i); q = at(l + 1, j); path(g, [p[0], p[1], q[0], q[1]]); g.stroke(); }
    for (l = 0; l < 3; l++) for (i = 0; i < L[l]; i++) { p = at(l, i); g.fillStyle = AV.mix(c, "#ffffff", 0.7 * a * Math.max(0, Math.sin(t * 5 - l * 1.7 - i * 0.6))); disc(g, p[0], p[1], 3.6); g.fill(); }
  };
  LOOKS.brain = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.4; strokes(g, c, 2); [-1, 1].forEach(function (m) { g.beginPath(); g.moveTo(m * 1.5, -s * 0.86); g.bezierCurveTo(m * s * 0.75, -s * 1.2, m * s * 1.15, -s * 0.5, m * s, -s * 0.12); g.bezierCurveTo(m * s * 1.3, s * 0.35, m * s * 0.85, s * 0.95, m * s * 0.4, s * 0.82); g.quadraticCurveTo(m * s * 0.1, s * 1.02, m * 1.5, s * 0.7); g.stroke(); g.strokeStyle = AV.rgba(c, 0.55 + 0.45 * a * Math.sin(t * 5 + m)); g.beginPath(); g.moveTo(m * s * 0.36, -s * 0.52); g.quadraticCurveTo(m * s * 0.72, -s * 0.2, m * s * 0.3, s * 0.02); g.quadraticCurveTo(m * s * 0.66, s * 0.26, m * s * 0.36, s * 0.48); g.stroke(); g.strokeStyle = c; }); };
  LOOKS.chip = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.27, i; strokes(g, c, 2); g.beginPath(); g.roundRect(-s, -s, 2 * s, 2 * s, 4); g.stroke(); g.fillStyle = AV.rgba(c, 0.3 + 0.6 * a * (0.5 + 0.5 * Math.sin(t * 6))); bar(g, -s * 0.45, -s * 0.45, s * 0.9, s * 0.9, 2.5); for (i = -1; i < 2; i++) { var o = i * s * 0.62, e = s * 1.42; path(g, [o, -s, o, -e]); g.stroke(); path(g, [o, s, o, e]); g.stroke(); path(g, [-s, o, -e, o]); g.stroke(); path(g, [s, o, e, o]); g.stroke(); } };
  LOOKS.cloud = function (g, w, h, c) { var s = Math.min(w * 0.5, h) * 0.5; strokes(g, c, 2); g.fillStyle = AV.rgba(c, 0.13); g.beginPath(); g.moveTo(-s * 0.9, s * 0.5); g.arc(-s * 0.85, s * 0.08, s * 0.42, Math.PI * 0.55, Math.PI * 1.55); g.arc(-s * 0.1, -s * 0.28, s * 0.6, Math.PI * 1.12, Math.PI * 1.86); g.arc(s * 0.8, s * 0.06, s * 0.44, Math.PI * 1.42, Math.PI * 0.5); g.closePath(); g.fill(); g.stroke(); };
  LOOKS.globe = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.38, i; strokes(g, c, 1.8); disc(g, 0, 0, s); g.stroke(); path(g, [-s, 0, s, 0]); g.stroke(); for (i = 0; i < 3; i++) { var k = Math.cos(((t * a * 0.4 + i / 3) % 1) * Math.PI); g.beginPath(); g.ellipse(0, 0, Math.abs(k) * s, s, 0, 0, TAU); g.strokeStyle = AV.rgba(c, 0.6); g.stroke(); } };
  LOOKS.gear = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.38, n = 8, i, q = [], r = t * a * 0.8; for (i = 0; i < n * 4; i++) { var e = i % 4 < 2 ? s : s * 0.76, b = (i + 0.5) / (n * 4) * TAU + r; q.push(e * Math.cos(b), e * Math.sin(b)); } strokes(g, c, 2); path(g, q, true); g.fillStyle = AV.rgba(c, 0.13); g.fill(); g.stroke(); disc(g, 0, 0, s * 0.3); g.stroke(); };
  LOOKS.lens = function (g, w, h, c) { var s = Math.min(w, h) * 0.27; strokes(g, c, 2.4); disc(g, -s * 0.3, -s * 0.3, s); g.fillStyle = AV.rgba(c, 0.13); g.fill(); g.stroke(); path(g, [s * 0.44, s * 0.44, s * 1.25, s * 1.25]); g.lineWidth = 4; g.stroke(); };
  LOOKS.filter = function (g, w, h, c, a, t) { var s = Math.min(w * 0.6, h) * 0.45; strokes(g, c, 2); path(g, [-s, -s * 0.8, s, -s * 0.8, s * 0.24, s * 0.1, s * 0.24, s * 0.8, -s * 0.24, s * 0.55, -s * 0.24, s * 0.1], true); g.fillStyle = AV.rgba(c, 0.13); g.fill(); g.stroke(); if (a > 0.02) { g.fillStyle = AV.rgba("#f1f4f7", a); disc(g, 0, -s * 0.5 + ((t * 0.9) % 1) * s * 1.5, 2.4); g.fill(); } };
  LOOKS.lock = function (g, w, h, c) { var s = Math.min(w, h) * 0.36; strokes(g, c, 2.2); g.fillStyle = AV.rgba(c, 0.2); g.beginPath(); g.roundRect(-s * 0.72, -s * 0.12, s * 1.44, s * 1.1, 4); g.fill(); g.stroke(); g.beginPath(); g.arc(0, -s * 0.16, s * 0.46, Math.PI, TAU); g.stroke(); g.fillStyle = c; disc(g, 0, s * 0.42, s * 0.13); g.fill(); };
  LOOKS.clock = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.38, q = t * a * 1.6 - 1.1; strokes(g, c, 2); disc(g, 0, 0, s); g.stroke(); path(g, [0, 0, Math.cos(q) * s * 0.7, Math.sin(q) * s * 0.7]); g.stroke(); path(g, [0, 0, Math.cos(q / 12 + 0.4) * s * 0.42, Math.sin(q / 12 + 0.4) * s * 0.42]); g.stroke(); };
  LOOKS.mic = function (g, w, h, c) { var s = Math.min(w, h) * 0.4; strokes(g, c, 2); g.fillStyle = AV.rgba(c, 0.25); g.beginPath(); g.roundRect(-s * 0.3, -s * 0.95, s * 0.6, s * 1.15, s * 0.3); g.fill(); g.stroke(); g.beginPath(); g.arc(0, -s * 0.05, s * 0.6, 0.12, Math.PI - 0.12); g.stroke(); path(g, [0, s * 0.56, 0, s * 0.92, -s * 0.32, s * 0.92, s * 0.32, s * 0.92]); g.stroke(); };
  LOOKS.speaker = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.4; strokes(g, c, 2); path(g, [-s * 0.95, -s * 0.3, -s * 0.5, -s * 0.3, 0, -s * 0.75, 0, s * 0.75, -s * 0.5, s * 0.3, -s * 0.95, s * 0.3], true); g.fillStyle = AV.rgba(c, 0.25); g.fill(); g.stroke(); for (var i = 1; i < 3; i++) { g.strokeStyle = AV.rgba(c, 0.45 + 0.55 * AV.lerp(0.6, 0.5 + 0.5 * Math.sin(t * 7 - i * 1.4), a)); g.beginPath(); g.arc(s * 0.05, 0, s * 0.38 * i, -0.8, 0.8); g.stroke(); } };
  LOOKS.eye = function (g, w, h, c, a, t) { var s = Math.min(w * 0.7, h) * 0.5; strokes(g, c, 2); g.beginPath(); g.moveTo(-s, 0); g.quadraticCurveTo(0, -s * 1.05, s, 0); g.quadraticCurveTo(0, s * 1.05, -s, 0); g.closePath(); g.stroke(); g.fillStyle = c; disc(g, s * 0.16 * a * Math.sin(t * 1.8), 0, s * 0.27); g.fill(); };
  LOOKS.code = function (g, w, h, c) { var s = Math.min(w, h) * 0.36; strokes(g, c, 2.4); path(g, [-s * 0.5, -s * 0.62, -s * 1.1, 0, -s * 0.5, s * 0.62]); g.stroke(); path(g, [s * 0.5, -s * 0.62, s * 1.1, 0, s * 0.5, s * 0.62]); g.stroke(); path(g, [s * 0.2, -s * 0.8, -s * 0.2, s * 0.8]); g.stroke(); };
  LOOKS.idea = function (g, w, h, c, a) { var s = Math.min(w, h) * 0.34; strokes(g, c, 2); g.fillStyle = AV.rgba(c, 0.16 + 0.4 * a); g.beginPath(); g.arc(0, -s * 0.25, s * 0.78, Math.PI * 0.74, Math.PI * 2.26); g.lineTo(s * 0.32, s * 0.72); g.lineTo(-s * 0.32, s * 0.72); g.closePath(); g.fill(); g.stroke(); path(g, [-s * 0.26, s * 1.04, s * 0.26, s * 1.04]); g.stroke(); };
  LOOKS.queue = function (g, w, h, c, a, t) { var n = 4, s = Math.min(w * 0.72, 100), k = Math.min(h * 0.5, s / n - 4), q = a * ((t * 0.8) % 1); for (var i = 0; i < n; i++) { g.fillStyle = AV.rgba(c, i === n - 1 ? 0.95 : 0.3 + 0.16 * i); bar(g, -s / 2 + (i + (i < n - 1 ? q * 0.25 : 0)) * s / n + 2, -k / 2, s / n - 4, k, 4); } };
  LOOKS.wave = function (g, w, h, c, a, t) { var s = Math.min(w * 0.72, 110), k = Math.min(h * 0.36, 22); strokes(g, c, 2); g.beginPath(); for (var i = 0; i <= 48; i++) { var x = i / 48; g[i ? "lineTo" : "moveTo"](-s / 2 + s * x, -k * Math.sin(Math.PI * x) * Math.sin(x * 17 - t * 5 * a) * (0.7 + 0.3 * Math.sin(x * 41))); } g.stroke(); };
  LOOKS.energy = function (g, w, h, c, a, t) { var s = Math.min(w, h) * 0.42; strokes(g, c, 2); path(g, [s * 0.16, -s, -s * 0.52, s * 0.14, -s * 0.02, s * 0.14, -s * 0.16, s, s * 0.52, -s * 0.16, s * 0.02, -s * 0.16], true); g.fillStyle = AV.rgba(c, 0.22 + 0.5 * a * (0.5 + 0.5 * Math.sin(t * 6))); g.fill(); g.stroke(); };
  AV.LOOKS = LOOKS;

  // -- where everything goes, in columns (the way things pass) and rows; pure, so it can be tested ----------------------------
  AV.systemLayout = function (spec) {
    var P = spec.parts, at = Object.create(null), n = P.length, out = {}, i;
    P.forEach(function (p, k) { at[p.id] = k; });
    var links = spec.links.map(function (l) { return {a: at[l.from], b: at[l.to], back: l.kind === "back"}; }), rank = P.map(function () { return 0; });
    // a link that closes a circle counts as one that goes back
    var next = P.map(function () { return []; }), state = P.map(function () { return 0; });
    links.forEach(function (l) { if (!l.back) next[l.a].push(l); });
    (function () { function walk(v) { state[v] = 1; next[v].forEach(function (l) { if (state[l.b] === 1) l.back = true; else if (!state[l.b]) walk(l.b); }); state[v] = 2; } for (i = 0; i < n; i++) if (!state[i]) walk(i); })();
    var ahead = links.filter(function (l) { return !l.back; });
    for (i = 0; i < n; i++) ahead.forEach(function (l) { if (rank[l.b] <= rank[l.a]) rank[l.b] = rank[l.a] + 1; });
    // a source stands right before what it feeds, not at the far left
    for (i = 0; i < n; i++) P.forEach(function (_, v) { var from = ahead.some(function (l) { return l.b === v; }), to = ahead.filter(function (l) { return l.a === v; }); if (!from && to.length) rank[v] = Math.max(rank[v], Math.min.apply(null, to.map(function (l) { return rank[l.b]; })) - 1); });
    // blocks: a group is one block over its columns, every other part a block of its own
    var blocks = [], ofPart = [];
    (spec.groups || []).forEach(function (g) { var m = []; P.forEach(function (p, k) { if (p.group === g.id) m.push(k); }); if (m.length) blocks.push({group: g, m: m}); });
    P.forEach(function (p, k) { if (!p.group) blocks.push({m: [k]}); });
    blocks.forEach(function (b, k) {
      b.lo = Math.min.apply(null, b.m.map(function (v) { return rank[v]; })); b.hi = Math.max.apply(null, b.m.map(function (v) { return rank[v]; }));
      b.cols = {}; b.m.forEach(function (v) { (b.cols[rank[v]] = b.cols[rank[v]] || []).push(v); ofPart[v] = b; });
      b.rows = Math.max.apply(null, Object.keys(b.cols).map(function (c) { return b.cols[c].length; })); b.size = b.rows * ROW + (b.group ? 0.34 : 0); b.first = Math.min.apply(null, b.m); b.y = null;
    });
    blocks.sort(function (a, b) { return a.lo - b.lo || (b.group ? 1 : 0) - (a.group ? 1 : 0) || a.first - b.first; });
    function near(b) { var s = 0, c = 0; links.forEach(function (l) { var o = ofPart[l.a] === b ? ofPart[l.b] : ofPart[l.b] === b ? ofPart[l.a] : null; if (o && o !== b && o.y != null) { var w = l.back ? 0.3 : 1; s += w * o.y; c += w; } }); return c ? s / c : 0; }
    function free(b, y) { return blocks.every(function (o) { return o === b || o.y == null || o.hi < b.lo || o.lo > b.hi || Math.abs(o.y - y) >= (o.size + b.size) / 2 + (o.group || b.group ? 0.12 : 0) - 1e-6; }); }
    function place(b) { var want = near(b), best = null; b.y = null; for (var d = 0; d < 80 && best == null; d++) [want + d * 0.125, want - d * 0.125].forEach(function (y) { if (best == null && free(b, y)) best = y; }); b.y = best == null ? 0 : best; }
    // brothers fan out evenly round what feeds them, in the order they are listed; one that sends or gets a link back stands
    // at the outer end, where that link runs: otherwise it would pass behind its brothers
    function turns(b) { return links.some(function (l) { return l.back && (ofPart[l.a] === b) !== (ofPart[l.b] === b); }) ? 1 : 0; }
    var done = {};
    blocks.forEach(function (b) {
      if (done[blocks.indexOf(b)]) return;
      var kin = blocks.filter(function (o) { return !done[blocks.indexOf(o)] && !o.group && !b.group && o.lo === b.lo && o.hi === b.hi; });
      if (kin.length < 2) { place(b); done[blocks.indexOf(b)] = 1; return; }
      var mid = kin.reduce(function (s, o) { return s + near(o); }, 0) / kin.length, order = kin.map(function (o, k) { return {o: o, w: Math.round(near(o) * 4), t: turns(o), k: k}; }).sort(function (x, y) { return x.w - y.w || x.t - y.t || x.k - y.k; });
      order.forEach(function (q, k) { q.o.y = null; done[blocks.indexOf(q.o)] = 1; var want = mid + (k - (order.length - 1) / 2) * ROW, best = null; for (var d = 0; d < 80 && best == null; d++) [want + d * 0.125, want - d * 0.125].forEach(function (y) { if (best == null && free(q.o, y)) best = y; }); q.o.y = best == null ? want : best; });
    });
    for (i = 0; i < 3; i++) blocks.slice().reverse().forEach(function (b) { if (blocks.some(function (o) { return o !== b && o.lo === b.lo && !b.group; })) return; place(b); });
    var pos = P.map(function () { return [0, 0]; });
    blocks.forEach(function (b) { Object.keys(b.cols).forEach(function (c) { var m = b.cols[c]; m.forEach(function (v, k) { pos[v] = [rank[v], b.y + (b.group ? 0.1 : 0) + (k - (m.length - 1) / 2) * ROW]; }); }); });
    var lo = Infinity, hi = -Infinity; blocks.forEach(function (b) { lo = Math.min(lo, b.y - b.size / 2); hi = Math.max(hi, b.y + b.size / 2); });
    pos.forEach(function (p) { p[1] -= lo; });
    out.pos = pos; out.cols = Math.max.apply(null, rank) + 1; out.rows = hi - lo; out.links = links; out.rank = rank;
    out.groups = blocks.filter(function (b) { return b.group; }).map(function (b) { return {id: b.group.id, label: b.group.label, lo: b.lo, hi: b.hi, y0: b.y - b.size / 2 - lo, y1: b.y + b.size / 2 - lo}; });
    return out;
  };

  function wrapped(s, width, size, weight, most) {
    var out = [""], words = [];
    s.split(" ").forEach(function (w) { (AV.textWidth(w, size, weight) > width ? w.split(/(?<=-)/) : [w]).forEach(function (p, i) { words.push([p, i ? "" : " "]); }); });     // a long word may break at its hyphen
    words.forEach(function (w) { var last = out[out.length - 1], q = last ? last + w[1] + w[0] : w[0]; if (!last || AV.textWidth(q, size, weight) <= width) out[out.length - 1] = q; else out.push(w[0]); });
    if (out.length > most) { out = out.slice(0, most); var l = out[most - 1]; while (l.length > 1 && AV.textWidth(l + "…", size, weight) > width) l = l.slice(0, -1); out[most - 1] = l + "…"; }
    return out;
  }
  /* A name inside its box: two lines at the usual size, then a little smaller, and cut only when even that is too wide. */
  function fitted(s, width, size) {
    for (var z = size; ; z -= 0.5) {
      var lines = wrapped(s, width, z, 500, 9), wide = Math.max.apply(null, lines.map(function (l) { return AV.textWidth(l, z, 500); }));
      if (lines.length <= 2 && wide <= width) return {size: z, lines: lines};
      if (z <= 9.5) break;
    }
    return {size: z, lines: wrapped(s, width, z, 500, 2).map(function (l) { if (AV.textWidth(l, z, 500) <= width) return l; while (l.length > 1 && AV.textWidth(l + "…", z, 500) > width) l = l.slice(0, -1); return l + "…"; })};
  }

  function engine(L, spec) {
    var g = L.canvas(), pen = L.pen, P = spec.parts, M = spec.modes || [], F = spec.figures || [], N = P.length, at = Object.create(null), plan = AV.systemLayout(spec), quiet = AV.quiet;
    P.forEach(function (p, i) { at[p.id] = i; });
    var tones = ["amber", "teal", "violet", "rose", "orange"], ofGroup = Object.create(null);
    (spec.groups || []).forEach(function (q, i) { ofGroup[q.id] = COLOURS[tones[i % 5]]; });
    var sends = P.map(function (_, i) { return plan.links.some(function (l) { return l.a === i && !l.back; }); });
    var color = P.map(function (p, i) { return p.color ? COLOURS[p.color] : p.group ? ofGroup[p.group] : !sends[i] && N > 2 ? COLOURS.green : COLOURS.blue; });
    var flip = false, S = 1, strip = 0, box = [], names = [], frames = [], curves = [], tags = [], lit = P.map(function () { return 0; }), warm = P.map(function () { return 0; }), used = plan.links.map(function () { return 0; }), hover = -1, born = null, still = 0;
    var way = null, dist = 0, long = 0, spot = [0, 0], here = M.length ? at[M[0].steps[0].at] : -1, wait = 0, led = 0, shownStep = 0, vals = F.map(function () { return 0; }), said = 1, sayNow = "", sayOld = "";

    function mode() { return M[Math.min(M.length - 1, +L.p.mode || 0)]; }
    function step() { return Math.min(mode().steps.length, Math.max(1, Math.round(L.p.step))) - 1; }

    // -- layout in pixels
    function lay() {
      var foot = M.length ? 46 : 10, head = L.def.legend ? 24 : 0, W = L.w - 20, H = L.h - foot - head - 14, C = plan.cols, R = Math.max(1, plan.rows), CW = 132, CH = 96, best = 0, title = plan.groups.length ? 21 : 0;      // from top to bottom, a group's name needs a line of its own between two rows
      [false, true].forEach(function (f) { var s = Math.min(W / ((f ? R * 1.14 : C * 1.36) * CW), f ? (H - C * title) / (C * 1.44 * CH) : H / (R * 1.28 * CH)); if (s > best * (f ? 1.12 : 1)) { best = s; flip = f; } });
      S = AV.clamp(best, 0.36, 1.5); strip = flip ? title : 0;
      var cw = CW * S, ch = CH * S, alongN = C, stepA = flip ? ch * 1.44 + strip : cw * 1.36, stepB = flip ? cw * 1.14 : ch * 1.28, roomA = flip ? H : W, roomB = flip ? W : H;
      stepA = Math.min(roomA / alongN, stepA * 1.5); stepB = Math.min(roomB / R, stepB * 1.75);
      // room to spare makes the pictures larger, not the gaps
      if (!flip) ch = Math.max(ch, Math.min(ch * 1.75, stepB * 0.72, cw * 1.12));
      else { cw = Math.max(cw, Math.min(cw * 1.5, stepB * 0.86)); ch = Math.max(Math.min(ch, stepA - strip - 16), Math.min(ch * 1.6, stepA - strip - 34, cw * 0.86)); }
      var offA = 10 + (roomA - stepA * alongN) / 2, offB = 10 + (roomB - stepB * R) / 2;
      if (flip) offA += head; else offB += head;
      function pt(a, b) { return flip ? [b, a] : [a, b]; }
      box = plan.pos.map(function (p) { var a = offA + (p[0] + 0.5) * stepA + strip / 2, c = pt(a, offB + p[1] * stepB); return {x: c[0], y: c[1], w: cw, h: ch, a: a, b: offB + p[1] * stepB}; });
      names = P.map(function (p) { return fitted(p.label, cw - 10, Math.max(11, Math.min(14, 12.5 * S))); });
      frames = plan.groups.map(function (q) {
        var pad = Math.min(16, 14 * S), a0 = offA + (q.lo + 0.5) * stepA + strip / 2 - (flip ? ch / 2 + strip : cw / 2 + pad), a1 = offA + (q.hi + 0.5) * stepA + strip / 2 + (flip ? ch / 2 + Math.min(8, pad) : cw / 2 + pad), b0 = offB + q.y0 * stepB + 2, b1 = offB + q.y1 * stepB - 2;
        var p0 = pt(a0, b0), p1 = pt(a1, b1); return {x: p0[0], y: p0[1], w: p1[0] - p0[0], h: p1[1] - p0[1], label: q.label, color: ofGroup[q.id]};
      });
      // links: each side of a part shares its places among the links that use it
      var half = flip ? ch / 2 : cw / 2, side = flip ? cw : ch, outs = {}, ins = {};
      plan.links.forEach(function (l, k) { if (l.back || plan.rank[l.a] === plan.rank[l.b]) return; (outs[l.a] = outs[l.a] || []).push(k); (ins[l.b] = ins[l.b] || []).push(k); });
      function slot(list, k, other) { var q = list.slice().sort(function (x, y) { return box[plan.links[x][other]].b - box[plan.links[y][other]].b; }), i = q.indexOf(k); return (i - (q.length - 1) / 2) * Math.min(side * 0.24, side * 0.7 / q.length); }
      function sampled(c) { var o = []; for (var i = 0; i <= 44; i++) { var t = i / 44, u = 1 - t, a = u * u * u * c[0] + 3 * u * u * t * c[2] + 3 * u * t * t * c[4] + t * t * t * c[6], b = u * u * u * c[1] + 3 * u * u * t * c[3] + 3 * u * t * t * c[5] + t * t * t * c[7], q = pt(a, b); o.push(q[0], q[1]); } return o; }
      function hits(o, l) { var n = 0; for (var i = 4; i < o.length - 4; i += 2) for (var v = 0; v < N; v++) if (v !== l.a && v !== l.b && Math.abs(o[i] - box[v].x) < box[v].w / 2 + 5 && Math.abs(o[i + 1] - box[v].y) < box[v].h / 2 + 5) n++; return n; }
      function outside(o) { var n = 0, top = (flip ? 6 : 6 + head), end = (flip ? W : head + H) + 8; for (var i = flip ? 0 : 1; i < o.length; i += 2) if (o[i] < top || o[i] > end) n++; return n; }
      var bends = 0, gap = 5, blocked = [];
      curves = plan.links.map(function (l, k) {
        var A = box[l.a], B = box[l.b], c, o, best = null, i;
        if (!l.back && plan.rank[l.a] < plan.rank[l.b]) {
          var a0 = A.a + half + gap, b0 = A.b + slot(outs[l.a], k, "b"), a1 = B.a - half - gap - 3, b1 = B.b + slot(ins[l.b], k, "a"), d = Math.max(16, (a1 - a0) * 0.46);
          for (i = 0; i < 9 && (best == null || best.n); i++) { var bow = (i % 2 ? 1 : -1) * Math.ceil(i / 2) * side * 0.62; o = sampled([a0, b0, a0 + d, b0 + bow, a1 - d, b1 + bow, a1, b1]); var n = hits(o, l) + outside(o); if (best == null || n < best.n) best = {n: n, o: o}; }
          if (best.n) blocked.push(k);
          return best.o;
        }
        if (plan.rank[l.a] === plan.rank[l.b] && Math.abs(A.b - B.b) < side * 2.2) {              // neighbours in one column
          var s = B.b > A.b ? 1 : -1, off = l.back ? half * 0.36 : 0; return sampled([A.a + off, A.b + s * (side / 2 + gap), A.a + off, A.b + s * (side / 2 + 14), B.a + off, B.b - s * (side / 2 + 14), B.a + off, B.b - s * (side / 2 + gap + 3)]);
        }
        // back to an earlier part: round the outside, below the row (or above it when that is clearer)
        [1, -1].forEach(function (s) { for (i = 0; i < 5; i++) { var deep = side * ([0.75, 0.45, 1.17, 1.59, 2.01][i] + 0.16 * bends), y0 = A.b + s * (side / 2 + gap), y1 = B.b + s * (side / 2 + gap + 3), far = (s > 0 ? Math.max(y0, y1) : Math.min(y0, y1)) + s * deep;
          var limit = s > 0 ? roomB + 8 + (flip ? 0 : head) : 14 + (flip ? 0 : head); o = sampled([A.a - half * 0.2, y0, A.a - half * 0.2 - Math.abs(A.a - B.a) * 0.16, far, B.a + half * 0.2 + Math.abs(A.a - B.a) * 0.16, far, B.a + half * 0.2, y1]); var over = 0; for (var q = 0; q < o.length; q += 2) { var b = flip ? o[q] : o[q + 1]; if (s > 0 ? b > limit : b < limit) over++; } var bad = hits(o, l) + over, cost = bad + i * 0.4 + (s < 0 ? 0.3 : 0); if (best == null || cost < best.n) best = {n: cost, o: o, bad: bad}; } });
        if (best.bad) blocked.push(k); else bends++;
        return best.o;
      });
      if (blocked.length) {                                                                    // no curve is free: along the lanes between the parts
        var lanes = AV.lanes(box, {ha: half, hb: side / 2, ma: AV.clamp((stepA - 2 * half) * 0.38, 8, 20), mb: AV.clamp((stepB - side) * 0.42, 8, 20),
          room: flip ? [head + 4, 6, head + H + 10, W + 14] : [4, head + 8, W + 16, head + H + 10],
          titles: plan.groups.map(function (q, i) { var f = frames[i], w = Math.min(f.w, AV.textWidth(f.label, 12.5, 600) + 10) / 2, x = f.x + f.w / 2, r = [x - w, f.y, x + w, f.y + topline() + 5]; return flip ? [r[1], r[0], r[3], r[2]] : r; })});
        plan.links.forEach(function (l, k) { if (!outs[l.a] || outs[l.a].indexOf(k) < 0) return; lanes.uses(l.a, 0, Math.abs(slot(outs[l.a], k, "b")) + 3); lanes.uses(l.b, 1, Math.abs(slot(ins[l.b], k, "a")) + 3); });
        blocked.forEach(function (k) { var l = plan.links[k], w = lanes.way(l.a, l.b, l.back, l.back ? null : [slot(outs[l.a], k, "b"), slot(ins[l.b], k, "a")]); if (w) curves[k] = [].concat.apply([], AV.rounded(w, 16 * Math.min(1.2, S + 0.2), gap, gap + 3).map(function (p) { return pt(p[0], p[1]); })); });
      }
      tags = named();
      if (here >= 0 && !way) spot = rest(here);
      way = null;
    }
    /* Where the word of each link stands: near the middle of its way, over no part and no other word, and if it can be beside the
       other links and the names of the groups. */
    function named() {
      var words = [], heads = frames.map(function (f) { var w = AV.textWidth(f.label, 12.5, 600) / 2 + 4; return [f.x + f.w / 2 - w, f.y, f.x + f.w / 2 + w, f.y + topline() + 5]; });
      function meet(r, q) { return r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1]; }
      return spec.links.map(function (l, k) {
        if (!l.label || S <= 0.5) return null;
        var o = curves[k], last = o.length / 2 - 1, size = Math.max(10.5, 11 * Math.min(1.1, S)), tw = AV.textWidth(l.label, size, 400) / 2 + 3, best = null;
        [0.5, 0.41, 0.59, 0.32, 0.68, 0.23, 0.77, 0.15, 0.85].forEach(function (f, n) {
          var i = Math.round(f * last), x = o[2 * i], y = o[2 * i + 1], p = Math.max(0, i - 2), q = Math.min(last, i + 2), lies = Math.abs(o[2 * q] - o[2 * p]) >= Math.abs(o[2 * q + 1] - o[2 * p + 1]);
          (lies ? plan.links[k].back ? [[0, 14], [0, -7]] : [[0, -7], [0, 14]] : [[tw + 5, 4], [-tw - 5, 4], [0, 4]]).forEach(function (d, m) {
            var X = x + d[0], Y = y + d[1], r = [X - tw, Y - size, X + tw, Y + 3], cost = n * 0.8 + m * 1.2;
            if (r[0] < 2 || r[2] > L.w - 2 || box.some(function (b) { return meet(r, [b.x - b.w / 2 - 2, b.y - b.h / 2 - 3, b.x + b.w / 2 + 2, b.y + b.h / 2 + 3]); }) || words.some(function (w) { return meet(r, w); })) return;
            if (heads.some(function (h) { return meet(r, h); })) cost += 8;
            curves.forEach(function (c, v) { if (v === k && lies) return; for (var j = 0; j < c.length; j += 2) if (c[j] > r[0] && c[j] < r[2] && c[j + 1] > r[1] && c[j + 1] < r[3]) { cost += v === k ? 1 : 3; return; } });
            if (best == null || cost < best.cost) best = {cost: cost, x: X, y: Y, size: size, r: r};
          });
        });
        if (best) words.push(best.r);
        return best;
      });
    }
    function topline() { return strip ? 15 : 8 + 9 * Math.min(1, S); }                      // the baseline of a group's name, under the top of its frame
    function rest(i) { return [box[i].x, box[i].y - box[i].h / 2 + 11 * Math.min(1, S)]; }
    /* The way from one part to another along the links (either direction); a straight line when they are not joined. */
    function route(a, b) {
      var from = Object.create(null), q = [a]; from[a] = null;
      while (q.length && from[b] === undefined) { var v = q.shift(); plan.links.forEach(function (l, k) { [[l.a, l.b, 1], [l.b, l.a, -1]].forEach(function (e) { if (e[0] === v && from[e[1]] === undefined) { from[e[1]] = [v, k, e[2]]; q.push(e[1]); } }); }); }
      var hops = [], c = b; if (from[b] !== undefined) while (from[c]) { hops.unshift(from[c]); c = from[c][0]; }
      var direct = null; plan.links.forEach(function (l, k) { if (l.a === a && l.b === b) direct = [a, k, 1]; }); if (direct) hops = [direct];
      if (hops.length > 3) hops = [];
      var pts = [spot[0], spot[1]];
      hops.forEach(function (h) { var o = curves[h[1]], i; if (h[2] > 0) for (i = 0; i < o.length; i += 2) pts.push(o[i], o[i + 1]); else for (i = o.length - 2; i >= 0; i -= 2) pts.push(o[i], o[i + 1]); });
      var r = rest(b); pts.push(r[0], r[1]);
      var len = [0]; for (var i = 2; i < pts.length; i += 2) len.push(len[len.length - 1] + Math.hypot(pts[i] - pts[i - 2], pts[i + 1] - pts[i - 1]));
      return {pts: pts, len: len, links: hops.map(function (h) { return h[1]; }), to: b, time: AV.clamp(0.45 + len[len.length - 1] / 620, 0.5, 1.5), t: 0};
    }
    function along(w, d) { var i = 1; while (i < w.len.length - 1 && w.len[i] < d) i++; var k = (d - w.len[i - 1]) / ((w.len[i] - w.len[i - 1]) || 1); k = AV.clamp(k, 0, 1); return [AV.lerp(w.pts[2 * i - 2], w.pts[2 * i], k), AV.lerp(w.pts[2 * i - 1], w.pts[2 * i + 1], k)]; }
    function speak(s) { if (s === sayNow) return; sayOld = sayNow; sayNow = s; said = quiet() ? 1 : 0; }
    function go() {
      if (!M.length) return;
      var s = mode().steps[step()], to = at[s.at];
      speak(s.say || ""); shownStep = step(); wait = 0;
      if (to !== here || !born) { if (quiet() || !born) { here = to; spot = rest(to); way = null; } else { way = route(here, to); here = to; } }
      if (quiet() && s.values) vals = s.values.slice();
    }
    function limits() { if (M.length) L.limit("step", mode().steps.length); }
    function number(v, i) { var a = AV.fixed(v, F[i].whole ? 0 : 1); return a + (F[i].unit ? (/^[%°]/.test(F[i].unit) ? "" : " ") + F[i].unit : ""); }
    F.forEach(function (f, i) { f = F[i] = Object.assign({}, f); f.whole = M.every(function (m) { return m.steps.every(function (s) { return s.values[i] % 1 === 0; }); }); });
    if (M.length && F.length) vals = mode().steps[0].values.slice();
    lay(); limits(); go();
    var own = false;                                            // true while this engine moves its own controls

    function card(i, grown, t) {
      var b = box[i], p = P[i], c = color[i], a = lit[i], v = warm[i], up = hover === i || L.sel === p.id, k = 0.94 + 0.06 * AV.ease.out(grown), w = b.w * k, h = b.h * k, x = b.x - w / 2, y = b.y - h / 2;
      g.save(); g.globalAlpha = AV.ease.out(grown);
      if (a > 0.02) { g.save(); g.shadowColor = AV.rgba(c, 0.55 * a); g.shadowBlur = 26 * S; g.fillStyle = AV.mix("#111820", c, 0.2); g.beginPath(); g.roundRect(x, y, w, h, 11 * S); g.fill(); g.restore(); }
      var q = g.createLinearGradient(0, y, 0, y + h), base = 0.17 + 0.09 * v + 0.17 * a + (up ? 0.07 : 0);
      q.addColorStop(0, AV.mix("#121920", c, base + 0.05)); q.addColorStop(1, AV.mix("#0f151b", c, base * 0.62));
      g.beginPath(); g.roundRect(x, y, w, h, 11 * S); g.fillStyle = q; g.fill();
      g.strokeStyle = AV.rgba(c, 0.42 + 0.14 * v + 0.44 * a + (up ? 0.25 : 0)); g.lineWidth = 1 + 0.8 * a; g.stroke();
      var size = names[i].size, lines = names[i].lines, foot = lines.length * size * 1.2 + 7 * S, room = h - foot - 11 * S;
      if (room > 15) { g.save(); g.translate(b.x, y + 5 * S + room / 2); g.globalAlpha *= 0.78 + 0.22 * Math.max(a, v); (LOOKS[p.look] || LOOKS.box)(g, w - 14 * S, room, AV.mix(c, "#ffffff", 0.12 + 0.18 * a), quiet() ? 0 : a, t + i); g.restore(); }
      lines.forEach(function (s, n) { pen.text(s, b.x, y + h - foot + 5 * S + (n + 0.78) * size * 1.2 - 3, {size: size, weight: 500, align: "center", color: a > 0.4 || up ? AV.INK.text : "#cfd9e2", halo: false}); });
      g.restore();
    }
    function link(k, grown, t) {
      var l = spec.links[k], o = curves[k], back = plan.links[k].back, u = used[k], near = hover >= 0 && (plan.links[k].a === hover || plan.links[k].b === hover), c = back ? "#ff9b73" : l.kind === "control" ? "#ffc46b" : "#8fd0ff", n = Math.max(4, Math.floor(o.length / 2 * grown) * 2), a = 0.55 + 0.45 * Math.max(u, near ? 1 : 0);
      if (hover >= 0 && !near) a *= 0.45;
      var dash = back || l.kind === "control" ? [6, 5] : null, lw = (1.5 + 0.8 * u) * Math.min(1, 0.4 + S * 0.7);
      if (dash) { g.lineDashOffset = quiet() ? 0 : -t * 16; }
      pen.line(o, c, lw, {n: n, dash: dash, alpha: a, glow: u > 0.3, cap: "butt"}); g.lineDashOffset = 0;
      if (grown < 1) return;
      var e = o.length, x = o[e - 2], y = o[e - 1], dx = x - o[e - 4], dy = y - o[e - 3], m = Math.hypot(dx, dy) || 1, s = 8 * Math.min(1.1, 0.5 + S * 0.6); dx /= m; dy /= m;
      g.save(); g.globalAlpha = Math.min(1, a + 0.2); g.fillStyle = c; g.beginPath(); g.moveTo(x + dx * 4, y + dy * 4); g.lineTo(x - dx * s - dy * s * 0.5, y - dy * s + dx * s * 0.5); g.lineTo(x - dx * s + dy * s * 0.5, y - dy * s - dx * s * 0.5); g.closePath(); g.fill(); g.restore();
      if (!M.length && !dash && !quiet()) { var d = ((t * 0.32 + k * 0.37) % 1), i = Math.min(e / 2 - 2, Math.floor(d * (e / 2 - 1))), f = d * (e / 2 - 1) - i; g.globalAlpha = Math.sin(Math.PI * d); pen.dot(AV.lerp(o[2 * i], o[2 * i + 2], f), AV.lerp(o[2 * i + 1], o[2 * i + 3], f), 2.6, "#dff1ff", {glow: true}); g.globalAlpha = 1; }
      if (tags[k]) pen.text(l.label, tags[k].x, tags[k].y, {size: tags[k].size, align: "center", color: u > 0.4 ? AV.INK.text : AV.INK.soft});
    }
    function chip(s, x, y, k) {
      if (!s) return;
      var size = Math.max(11, Math.min(13.5, 12.5 * S)), w = AV.textWidth(s, size, 500) + 22, h = size + 13, X = AV.clamp(x - w / 2, 6, L.w - w - 6), Y = Math.max(4, y - h - 13);
      g.save(); g.globalAlpha = k; g.beginPath(); g.roundRect(X, Y, w, h, 7); g.fillStyle = "#0c131b"; g.fill(); g.strokeStyle = "#a9defc"; g.lineWidth = 1.8; g.stroke();
      pen.text(s, X + w / 2, Y + h / 2 + 0.5, {size: size, weight: 500, align: "center", base: "middle", color: AV.INK.text, halo: false}); g.restore();
    }
    function settled() { var i; if (way || said < 1 || born == null || L.time < 0) return false; if (performance.now() / 1000 - born < 1.2 + plan.cols * 0.12) return false; for (i = 0; i < N; i++) if (Math.abs(lit[i] - (i === here && M.length ? 1 : 0)) > 0.01) return false; return true; }
    return {
      resize: function () { lay(); if (M.length) spot = rest(here); },
      change: function (id) {
        if (id === "mode" || id === "preset") { limits(); if (!own) L.set("step", 1, true); go(); if (F.length && quiet()) vals = mode().steps[step()].values.slice(); }
        else if (id === "step" && step() !== shownStep) { if (!own) L.play(false); go(); }
      },
      reset: function () { born = null; way = null; led = 0; warm = warm.map(function () { return 0; }); limits(); here = M.length ? at[mode().steps[0].at] : -1; lay(); go(); L.play(!quiet()); },
      busy: function () { return !settled(); },
      step: function (dt) {
        if (!M.length || way || born == null) return;
        if (led > 0) { led -= dt; return; }                                                   // the voice leads: the next step waits for it
        var m = mode(), s = m.steps[step()], last = step() === m.steps.length - 1; wait += dt;
        if (wait < 1.1 + (s.say || s.do).length / 21 + (last ? 1.6 : 0)) return;
        own = true; if (last) warm = warm.map(function () { return 0; }); L.set("step", last ? 1 : step() + 2); own = false;
      },
      geometry: function () { return {flip: flip, scale: S, cards: box.map(function (b, i) { var l = names[i]; return {id: P[i].id, x: b.x - b.w / 2, y: b.y - b.h / 2, w: b.w, h: b.h, size: l.size, wide: Math.max.apply(null, l.lines.map(function (s) { return AV.textWidth(s, l.size, 500); }))}; }), frames: frames.map(function (f) { return {x: f.x, y: f.y, w: f.w, h: f.h, title: f.y + topline()}; }), links: plan.links.map(function (l, k) { return {a: l.a, b: l.b, back: !!l.back, points: curves[k], word: tags[k] ? tags[k].r : null}; })}; },
      hover: function (x, y) { var h = -1; if (x != null) box.forEach(function (b, i) { if (Math.abs(x - b.x) < b.w / 2 && Math.abs(y - b.y) < b.h / 2) h = i; }); if (h !== hover) { hover = h; L.dirty = true; } },
      cursor: function () { return hover >= 0 ? "pointer" : ""; },
      /* Arnold names a part while it explains: the light goes to the next step that happens there, and waits for the words. */
      focus: function (id, user) {
        if (user || !M.length || at[id] == null) return;
        var s = mode().steps, n = step(), k = 0;
        while (k < s.length && s[(n + k) % s.length].at !== id) k++;
        if (k === s.length) return;
        led = 7;
        if (k) { own = true; L.set("step", (n + k) % s.length + 1); own = false; }
      },
      down: function (x, y) { this.hover(x, y); if (hover >= 0) L.choose(P[hover].id); return false; },
      draw: function (dt, now) {
        if (born == null) { born = quiet() ? now - 99 : now; }
        var age = now - born, t = quiet() ? 0 : now, i, k, late = 1 - Math.exp(-dt * 7);
        L.clear();
        if (way) { way.t += dt; var e = AV.ease.inOut(AV.clamp(way.t / way.time, 0, 1)); spot = along(way, e * way.len[way.len.length - 1]); }
        var moving = way && way.t < way.time;
        for (i = 0; i < N; i++) { var goal = M.length && i === here && !moving ? 1 : 0; lit[i] += (goal - lit[i]) * late; if (Math.abs(goal - lit[i]) < 0.004) lit[i] = goal; if (goal) warm[i] = 1; }
        for (k = 0; k < used.length; k++) { var on = moving && way.links.indexOf(k) >= 0 ? 1 : 0; used[k] += (on - used[k]) * (on ? late : late * 0.4); if (used[k] < 0.004) used[k] = 0; }
        frames.forEach(function (f) { g.save(); g.globalAlpha = AV.clamp(age / 0.5, 0, 1); g.beginPath(); g.roundRect(f.x, f.y, f.w, f.h, 14); g.fillStyle = AV.rgba(f.color, 0.055); g.fill(); g.strokeStyle = AV.rgba(f.color, 0.2); g.lineWidth = 1; g.stroke(); pen.text(f.label, f.x + f.w / 2, f.y + topline(), {size: Math.max(11, Math.min(13, 12 * S)), weight: 500, align: "center", color: AV.mix(f.color, "#dfe8ef", 0.45), halo: false}); g.restore(); });
        curves.forEach(function (o, k) { var gr = AV.clamp((age - 0.25 - plan.rank[plan.links[k].a] * 0.11) / 0.5, 0, 1); if (gr > 0) link(k, AV.ease.out(gr), t); });
        for (i = 0; i < N; i++) { var gr = AV.clamp((age - plan.rank[i] * 0.11) / 0.42, 0, 1); if (gr > 0) card(i, gr, t); }
        if (M.length && age > 0.5) {
          var s = mode().steps[step()], q = AV.clamp((age - 0.5) / 0.3, 0, 1);
          g.globalAlpha = q; pen.dot(spot[0], spot[1], 5.2 * Math.max(0.8, Math.min(1.15, S)), "#cfeaff", {glow: 4.6}); g.strokeStyle = "#0c131b"; g.globalAlpha = 1;
          chip(s.do, spot[0], spot[1], q);
          if (said < 1) said = Math.min(1, said + dt / 0.32);
          var size = L.w < 460 ? 11.5 : 13, lines = wrapped(sayNow, Math.min(L.w - 28, 640), size, 400, 2), y0 = L.h - 12 - (lines.length - 1) * size * 1.35;
          g.save(); g.globalAlpha = q * AV.ease.out(said); lines.forEach(function (x, n) { pen.text(x, L.w / 2, y0 + n * size * 1.35 + (1 - AV.ease.out(said)) * 5, {size: size, align: "center", color: "#d6dadd", halo: false}); }); g.restore();
          if (F.length) { s.values.forEach(function (v, n) { var d = v - vals[n]; vals[n] = Math.abs(d) < Math.max(1e-6, Math.abs(v) * 0.002) ? v : vals[n] + d * (1 - Math.exp(-dt * 6)); L.stat("f" + n, number(vals[n], n)); }); }
        }
        if (way && way.t >= way.time) way = null;
      }
    };
  }

  AV.renderers.system = function (body, spec, ctx) {
    var M = spec.modes || [], lang = spec.lang || "en", most = M.reduce(function (n, m) { return Math.max(n, m.steps.length); }, 1), controls = [], names = Object.create(null);
    spec.parts.forEach(function (p) { names[p.id] = p.label; });
    if (M.length > 1) controls.push({id: "mode", t: M.length > 3 ? "select" : "seg", label: "Way through~Caminho", value: 0, options: M.map(function (m, i) { return [i, m.label]; })});
    if (M.length) controls.push({id: "step", t: "slider", label: "Step~Passo", min: 1, max: Math.max(2, most), step: 1, value: 1});
    var hasBack = spec.links.some(function (l) { return l.kind === "back"; }), hasControl = spec.links.some(function (l) { return l.kind === "control"; }), py = function (s) { return JSON.stringify(s); };
    var def = {id: "system", controls: controls, wide: true, stats: (spec.figures || []).map(function (f, i) { return ["f" + i, f.label]; }),
      parts: spec.parts.map(function (p) { var to = spec.links.filter(function (l) { return l.from === p.id; }).map(function (l) { return names[l.to]; }); return [p.id, p.label, p.detail || (to.length ? "→ " + to.join(", ") : p.label)]; }),
      how: M.filter(function (m) { return m.steps.some(function (s) { return s.say; }); }).map(function (m) { return "**" + m.label + ".** " + m.steps.map(function (s) { return s.say || s.do; }).join(" "); }).concat(spec.notes || []), look: [], tex: [],
      legend: hasBack || hasControl ? [["#8fd0ff", "What flows on~O que segue", "line"]].concat(hasControl ? [["#ffc46b", "Signals~Sinais", "line"]] : [], hasBack ? [["#ff9b73", "What comes back~O que volta", "line"]] : []) : null,
      code: ["import networkx as nx", "", "G = nx.DiGraph()"].concat(spec.parts.map(function (p) { return "G.add_node(" + py(p.id) + ", label=" + py(p.label) + ")"; }), spec.links.map(function (l) { return "G.add_edge(" + py(l.from) + ", " + py(l.to) + (l.label ? ", label=" + py(l.label) : "") + ")"; }),
        ["", "# every way from a first part to a last one", "first = [n for n in G if G.in_degree(n) == 0]", "last = [n for n in G if G.out_degree(n) == 0]", "for a in first:", "    for b in last:", "        for way in nx.all_simple_paths(G, a, b):", "            print(\" -> \".join(G.nodes[n][\"label\"] for n in way))"]),
      hint: M.length ? "Play it, or take the steps one by one with the slider. Click a part to read about it.~Reproduza, ou siga passo a passo no controle. Clique em uma parte para ler sobre ela." : "Point at a part to see what it is joined to.~Aponte para uma parte para ver com o que ela se liga."};
    var made, inst = AV.runLab(body, ctx, def, function (L) { return (made = engine(L, spec)); }, {lang: lang, source: engine});
    inst.geometry = function () { return made.geometry(); };
    inst.update = function (next, asked) { return JSON.stringify(next) === JSON.stringify(spec) && (asked || true); };
    var snap = inst.snapshot;
    inst.snapshot = function () { var s = snap(); s.system = true; delete s.lab; if (M.length) { var m = M[Math.min(M.length - 1, +s.values.mode || 0)], k = Math.min(m.steps.length, Math.max(1, Math.round(s.values.step))) - 1; s.at = m.steps[k].at; } return s; };
    return inst;
  };
})();
