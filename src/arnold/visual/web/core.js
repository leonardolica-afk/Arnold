/* Arnold visual page: validation, scenes, selection and the host contract.
 *
 * The host (Python) only ever calls window.ArnoldViz.{present, focus, story, grid, history, reset,
 * snapshot, setReducedMotion, setImages, dispose} with validated data (setImages: the pixels of the
 * pictures a visual names, {digest: "data:image/png|jpeg;base64,..."}; anything else is dropped), and only
 * hears "arnold-viz" events of five types: select, close, change, page (the user turned a board's page)
 * and history (the user asked for the previous/next visual of the conversation). Nothing here fetches,
 * evaluates or navigates anything.
 *
 * A scene is one visual on screen: its titles, its stage and its panels. A new scene is built behind the
 * one on screen and takes over when it has drawn, so the user never sees an empty page between two
 * visuals. A board shows its panels either together ("grid": as many per page as fit) or one at a time
 * ("story": each panel full size, in the order the answer talks about them; the host turns the pages as
 * the voice reaches each part, until the user turns one).
 *
 * Renderers register in AV.renderers[kind] = function (body, spec, ctx) -> instance, where an instance is
 * {ready: Promise, items: [{id, label, detail}], hint, resize(), focus(id), reset(), snapshot(), dispose(),
 * about: {how, look, tex}, code: [{name, lang, text}]} (everything but ready/items optional).
 */
(function () {
  "use strict";
  var AV = window.AV = window.AV || {};
  AV.renderers = AV.renderers || {};
  /* Categories of data: the application's own eight (ui/palette.py, CHART; a test compares them). The order keeps neighbours apart for colour-blind
     readers and every step has at least 3:1 contrast on the dark stage (checked with a palette validator). */
  AV.PALETTE = ["#3facd6", "#cf9e4c", "#8f66ad", "#4a8c4e", "#e088ab", "#6375be", "#b36043", "#2eb5a4"];
  /* Light on dark: brighter inks for glowing lines and marks that also carry a written label. */
  AV.GLOW = ["#8fd0ff", "#ffc46b", "#5ee0c4", "#ff8fb1", "#b39dff", "#ff9b73", "#9be38a", "#7fa8ff"];
  AV.ACCENT = "#9bdfff";
  AV.INK = {text: "#c0c5ca", soft: "#989ea4", dim: "#82888f", line: "#262d35", grid: "#161c23", axis: "#3a4450", bg: "#06080b"};
  AV.FONT = '"Hubot Sans","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif';
  AV.MONO = '"JetBrains Mono","Cascadia Mono",Consolas,monospace';
  var SCHEMA = window.ARNOLD_SCHEMA;
  var URLISH = /\b[a-z][a-z0-9+.-]{1,15}:\/\/|\bjavascript:|\bdata:[a-z]+\//i;
  var TEX_BAD = /\\(?:href|url|html\w*|includegraphics|def|gdef|edef|xdef|let|futurelet|global|newcommand|renewcommand|providecommand|csname|char|input|write|require)(?![A-Za-z])/;
  var FORMULA = /^[A-Za-z0-9_ .,+\-*\/^()|<>=!&~'²³·×÷√−–≤≥≠¬∧∨⊕→↔⇒⇔\u0370-\u03ff]*$/;
  var MAX_CHARS = 262144;

  // -- validation (the same schema file Python enforces) ------------------------------------
  function branch(kind) {
    for (var i = 0; i < SCHEMA.oneOf.length; i++) {
      var b = SCHEMA.oneOf[i];
      if (b.properties.kind.const === kind) return b;
    }
    throw new Error("unsupported visual kind");
  }
  function fail(path, msg) { throw new Error(path + " " + msg); }
  function plain(node, path) { if (/[<>\x00-\x1F\x7F]/.test(node) || URLISH.test(node)) fail(path, "has characters that are not allowed"); }
  function texOk(node, path) { if (/[\x00-\x1F\x7F]/.test(node) || TEX_BAD.test(node) || URLISH.test(node)) fail(path, "has a command that is not allowed"); }
  function check(node, rule, path) {
    if ("const" in rule) { if (node !== rule.const) fail(path, "must be " + rule.const); return; }
    if ("enum" in rule) { if (rule.enum.indexOf(node) < 0) fail(path, "is not allowed"); return; }
    var t = rule.type;
    if (t === "object" && rule["x-values"]) {
      // named settings: short ids with one plain value each (their meaning is checked in semantic())
      if (!node || typeof node !== "object" || Array.isArray(node)) fail(path, "must be an object");
      var keys = Object.keys(node);
      if (keys.length > (rule.maxProperties || 32)) fail(path, "has too many fields");
      keys.forEach(function (k) {
        var v = node[k];
        if (!/^[A-Za-z][A-Za-z0-9_]{0,23}$/.test(k)) fail(path, "has a bad field name");
        if (typeof v === "number") { if (!isFinite(v)) fail(path + "." + k, "must be a finite number"); }
        else if (typeof v === "string") { if (v.length > 160) fail(path + "." + k, "is too long"); plain(v, path + "." + k); }
        else if (typeof v !== "boolean") fail(path + "." + k, "must be a number, a word or true/false");
      });
    } else if (t === "object") {
      if (!node || typeof node !== "object" || Array.isArray(node)) fail(path, "must be an object");
      var props = rule.properties || {};
      Object.keys(node).forEach(function (k) {
        if (rule.additionalProperties === false && !(k in props)) fail(path, "has an unknown field");
      });
      (rule.required || []).forEach(function (k) { if (!(k in node)) fail(path, "is missing " + k); });
      Object.keys(node).forEach(function (k) { if (k in props) check(node[k], props[k], path + "." + k); });
    } else if (t === "array") {
      if (!Array.isArray(node)) fail(path, "must be a list");
      if (node.length < (rule.minItems || 0)) fail(path, "is too short");
      if ("maxItems" in rule && node.length > rule.maxItems) fail(path, "is too long");
      node.forEach(function (v, i) { check(v, rule.items, path + "[" + i + "]"); });
    } else if (t === "string" && rule["x-verbatim"]) {
      // a line of a code panel: shown as written, as text (never run, never a link)
      if (typeof node !== "string") fail(path, "must be text");
      if (node.length > (rule.maxLength || 1e9)) fail(path, "has a bad length");
      if (/[\x00-\x08\x0A-\x1F\x7F]/.test(node)) fail(path, "has characters that are not allowed");
    } else if (t === "string" && rule["x-tex"]) {
      // a formula in TeX: typeset by KaTeX (trust off); commands that define, load or link are refused
      if (typeof node !== "string" || !node.trim()) fail(path, "must be text");
      if (node.length > (rule.maxLength || 1e9)) fail(path, "has a bad length");
      texOk(node, path);
    } else if (t === "string" && rule["x-rich"]) {
      // text with formulas between dollar signs: each half follows its own rule
      if (typeof node !== "string" || !node.trim()) fail(path, "must be text");
      if (node.length > (rule.maxLength || 1e9)) fail(path, "has a bad length");
      node.split("$").forEach(function (part, i) { if (i % 2) texOk(part, path); else plain(part, path); });
    } else if (t === "string" && rule["x-formula"]) {
      // a formula for Arnold's own reader (AV.expr or AV.logic); whether it can be read is checked per kind
      if (typeof node !== "string" || !node.trim()) fail(path, "must be a formula");
      if (node.length > (rule.maxLength || 1e9)) fail(path, "has a bad length");
      if (!FORMULA.test(node)) fail(path, "has characters that are not allowed");
    } else if (Array.isArray(t)) {
      // a cell of a sheet: a number, a short text or nothing
      if (node === null) return;
      if (typeof node === "number") { if (!isFinite(node)) fail(path, "must be a finite number"); }
      else if (typeof node === "string") { if (node.length > (rule.maxLength || 1e9)) fail(path, "is too long"); plain(node, path); }
      else fail(path, "must be a number or a text");
    } else if (t === "string") {
      if (typeof node !== "string" || !node.trim()) fail(path, "must be text");
      if (node.length > (rule.maxLength || 1e9) || node.length < (rule.minLength || 0)) fail(path, "has a bad length");
      if (rule.pattern && !new RegExp(rule.pattern).test(node)) fail(path, "has characters that are not allowed");
      if (URLISH.test(node)) fail(path, "must not contain links");
    } else if (t === "number") {
      if (typeof node !== "number" || !isFinite(node)) fail(path, "must be a finite number");
      if (("minimum" in rule && node < rule.minimum) || ("maximum" in rule && node > rule.maximum)) fail(path, "is out of range");
    } else if (t === "boolean") {
      if (typeof node !== "boolean") fail(path, "must be true or false");
    } else {
      fail(path, "unsupported rule");
    }
  }
  /* Rules a schema cannot say, per kind; the newer kinds add theirs in their own file (AV.semantics[kind]). */
  AV.semantics = AV.semantics || {};
  AV.fail = fail;
  function semantic(spec) {
    if (spec.kind === "graph") {
      var ids = {}, seen = {};
      spec.nodes.forEach(function (n) { if (ids[n.id]) fail("graph", "repeats a node id"); ids[n.id] = 1; });
      spec.edges.forEach(function (e) {
        if (!ids[e.source] || !ids[e.target]) fail("graph", "has a dangling edge");
        if (e.source === e.target) fail("graph", "has a self-loop");
        var k = e.source + "\u0000" + e.target;
        if (seen[k]) fail("graph", "repeats an edge");
        seen[k] = 1;
      });
    } else if (spec.kind === "chart") {
      var labels = {};
      spec.points.forEach(function (p) { if (labels[p.label]) fail("chart", "repeats a category"); labels[p.label] = 1; });
    } else if (spec.kind === "plot" && spec.series && spec.categories) {
      spec.series.forEach(function (s) {
        if (s.values.length !== spec.categories.length) fail("plot", "series and categories differ in length");
      });
    } else if (spec.kind === "scene" && spec.scene === "molecule") {
      var m = spec.molecule, pairs = {};
      if (!m) fail("scene", "needs its molecule");
      m.bonds.forEach(function (b) {
        if (b.a % 1 || b.b % 1 || b.a >= m.atoms.length || b.b >= m.atoms.length || b.a === b.b) fail("molecule", "has a bad bond");
        var k = Math.min(b.a, b.b) + "-" + Math.max(b.a, b.b);
        if (pairs[k]) fail("molecule", "repeats a bond");
        pairs[k] = 1;
      });
    } else if (spec.kind === "code") {
      if (!spec.lines.some(function (l) { return l.trim(); })) fail("code", "has no code");
    } else if (spec.kind === "scene" && spec.scene === "model") {
      if (!spec.parts) fail("scene", "needs its parts");
    } else if (spec.kind === "scene" && spec.scene === "surface") {
      var s = spec.surface;
      if (!s) fail("scene", "needs its surface");
      if (s.n % 1 || s.z.length !== s.n * s.n) fail("surface", "grid is incomplete");
      if (!(s.x_max > s.x_min) || !(s.y_max > s.y_min) || s.z_max < s.z_min) fail("surface", "has bad ranges");
      (s.holes || []).forEach(function (h) { if (h % 1 || h >= s.n * s.n) fail("surface", "lists a gap outside its grid"); });
    } else if (AV.semantics[spec.kind]) {
      AV.semantics[spec.kind](spec);
    }
  }
  AV.validate = function (spec) {
    if (!spec || typeof spec !== "object" || Array.isArray(spec)) throw new Error("a visual must be an object");
    if (JSON.stringify(spec).length > MAX_CHARS) throw new Error("the visual is too large");
    check(spec, branch(spec.kind), "visual");
    if (spec.kind === "board") {
      spec.panels.forEach(function (p, i) {
        if (!p || p.kind === "board" || p.kind === "lesson") fail("board", "has a panel that needs the whole stage");
        check(p, branch(p.kind), "panel" + i);
        semantic(p);
      });
    } else {
      semantic(spec);
    }
    return spec;
  };

  // -- small helpers shared by renderers ------------------------------------------------------
  AV.el = function (tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = String(text);
    return e;
  };
  AV.clamp = function (v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; };
  AV.lerp = function (a, b, t) { return a + (b - a) * t; };
  /* 0.00021 as 2.1·10⁻⁴ */
  AV.sci = function (v, digits) {
    var p = v.toExponential(digits == null ? 1 : digits).split("e");
    return p[0].replace("-", "\u2212") + "\u00b710" + String(+p[1]).replace(/[-\d]/g, function (c) { return c === "-" ? "\u207b" : "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"[+c]; });
  };
  AV.color = function (i) { return AV.PALETTE[((i % AV.PALETTE.length) + AV.PALETTE.length) % AV.PALETTE.length]; };
  AV.glow = function (i) { return AV.GLOW[((i % AV.GLOW.length) + AV.GLOW.length) % AV.GLOW.length]; };
  /* Interface text written "English~Português": the half for a language. */
  AV.tr = function (s, lang) {
    var parts = String(s == null ? "" : s).split("~");
    return lang === "pt" && parts.length > 1 ? parts[1] : parts[0];
  };
  /* Magnitude: one hue, dark to light for low to high (Arnold's blue, stepped
     for a dark stage). Surfaces and maps read "more" the same way; never a rainbow. */
  AV.RAMP = ["#025570", "#076381", "#0a7da1", "#009ac7", "#56b3da", "#95cde7", "#cce3fd"];
  AV.ramp = function (t) {                          // [r, g, b] at t in 0..1
    t = Math.max(0, Math.min(1, isFinite(t) ? t : 0.5)) * (AV.RAMP.length - 1);
    var i = Math.min(AV.RAMP.length - 2, Math.floor(t)), f = t - i;
    var a = parseInt(AV.RAMP[i].slice(1), 16), b = parseInt(AV.RAMP[i + 1].slice(1), 16);
    return [16, 8, 0].map(function (s) { var x = (a >> s) & 255, y = (b >> s) & 255; return Math.round(x + (y - x) * f); });
  };
  AV.rgb = function (hex) { var v = parseInt(hex.slice(1, 7), 16); return [(v >> 16) & 255, (v >> 8) & 255, v & 255]; };
  AV.rgba = function (hex, a) { var c = AV.rgb(hex); return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a + ")"; };
  AV.mix = function (a, b, t) {
    var x = AV.rgb(a), y = AV.rgb(b);
    return "#" + [0, 1, 2].map(function (i) { return ("0" + Math.round(x[i] + (y[i] - x[i]) * t).toString(16)).slice(-2); }).join("");
  };
  AV.fmt = function (v, digits) {
    if (typeof v !== "number" || !isFinite(v)) return String(v);
    var a = Math.abs(v);
    // small magnitudes keep two significant digits (0.0012, not 0)
    var d = digits != null ? digits : (a >= 100 ? 0 : a >= 10 ? 1 : a >= 0.01 || a === 0 ? 2 :
                                       Math.min(8, Math.ceil(-Math.log10(a)) + 1));
    return v.toLocaleString("en-US", {maximumFractionDigits: d}).replace(/,/g, " ");
  };
  /* A live number: always the same number of decimals, so it does not jump about while it changes. */
  AV.fixed = function (v, d) {
    if (typeof v !== "number" || !isFinite(v)) return "–";
    var s = v.toFixed(d == null ? 2 : d);
    return /^-0(?:\.0*)?$/.test(s) ? s.slice(1) : s.replace(/^-/, "\u2212");
  };
  AV.short = function (v) {
    if (typeof v !== "number" || !isFinite(v)) return String(v);
    var a = Math.abs(v), units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "k"]];
    for (var i = 0; i < units.length; i++) if (a >= units[i][0]) return AV.fmt(v / units[i][0], 1) + units[i][1];
    return AV.fmt(v);
  };
  AV.quiet = function () { return document.body.classList.contains("quiet"); };
  /* Repeatable random numbers, so the same visual looks the same twice. */
  AV.random = function (seed) {
    var a = seed | 0;
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  };
  AV.gauss = function (rnd) {
    var u = Math.max(1e-12, rnd()), v = rnd();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  };
  /* Width in px of text in the page font (canvas measure, cached): renderers size labels with it. */
  AV.textWidth = (function () {
    var ctx = null, cache = {};
    var measure = function (s, size, weight) {
      var key = (weight || 400) + "|" + size + "|" + s;
      if (cache[key] == null) {
        if (!ctx) ctx = document.createElement("canvas").getContext("2d");
        ctx.font = (weight || 400) + " " + size + "px " + AV.FONT;
        cache[key] = ctx.measureText(String(s)).width;
      }
      return cache[key];
    };
    measure.forget = function () { cache = {}; };       // widths measured before the page's font had loaded
    return measure;
  })();
  AV.webgl = (function () {
    var cached = null;
    return function () {
      if (cached !== null) return cached;
      try {
        var c = document.createElement("canvas"), g = window.WebGL2RenderingContext && c.getContext("webgl2");
        cached = !!g;
        if (g) { var x = g.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); }
      } catch (e) { cached = false; }
      return cached;
    };
  })();
  /* Bring an item into view inside its own scroller, and nowhere else. scrollIntoView also moves every box around
     it: on a storyboard it dragged the whole stage along to the wrong view. */
  AV.bring = function (el, smooth) {
    var box = el.parentElement;
    while (box && !box.classList.contains("av-body")) {
      var s = getComputedStyle(box);
      if (/auto|scroll/.test(s.overflowX + s.overflowY)) {
        var a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
        var off = function (lo, hi, from, to) { return lo < from || hi - lo > to - from ? lo - from : hi > to ? hi - to : 0; };
        var x = off(a.left, a.right, b.left, b.right), y = off(a.top, a.bottom, b.top, b.bottom);
        if (Math.abs(x) > 1 || Math.abs(y) > 1) box.scrollBy({left: x, top: y, behavior: smooth && !AV.quiet() ? "smooth" : "auto"});
        return;
      }
      box = box.parentElement;
    }
  };
  /* A requestAnimationFrame loop that pauses while the page is hidden; fn(dt seconds, t). */
  AV.loop = function (fn) {
    var id = 0, last = 0, stopped = false;
    function frame(t) {
      if (stopped) return;
      var dt = last ? Math.min(0.05, (t - last) / 1000) : 0;
      last = t;
      try { fn(dt, t / 1000); } catch (e) { stopped = true; throw e; }
      id = requestAnimationFrame(frame);
    }
    id = requestAnimationFrame(frame);
    return {stop: function () { stopped = true; cancelAnimationFrame(id); }};
  };
  /* A value that eases from 0 to 1 once: fn(progress), then done(). Reduced motion jumps to the end. */
  AV.tween = function (ms, fn, done, ease) {
    if (AV.quiet() || ms <= 0) { fn(1); if (done) done(); return {stop: function () {}}; }
    var t0 = 0, id = 0, stopped = false;
    function step(t) {
      if (stopped) return;
      if (!t0) t0 = t;
      var p = Math.min(1, (t - t0) / ms);
      fn(p >= 1 ? 1 : (ease || AV.ease.out)(p));
      if (p < 1) id = requestAnimationFrame(step); else if (done) done();
    }
    id = requestAnimationFrame(step);
    return {stop: function () { stopped = true; cancelAnimationFrame(id); }};
  };
  AV.ease = {
    out: function (p) { return 1 - Math.pow(1 - p, 3); },
    inOut: function (p) { return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; },
    smooth: function (p) { return p * p * p * (p * (p * 6 - 15) + 10); },
    back: function (p) { var c = 1.4; return 1 + (c + 1) * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2); }
  };
  /* A canvas that tracks its CSS size at device-pixel resolution. */
  AV.canvas = function (body) {
    var c = AV.el("canvas", "av-canvas");
    body.appendChild(c);
    c.fit = function () {
      var w0 = c.clientWidth, h0 = c.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
      var w = Math.max(1, Math.round(w0 * dpr)), h = Math.max(1, Math.round(h0 * dpr));
      if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
      c.dpr = dpr; c.cssW = w0; c.cssH = h0;
      return c;
    };
    c.fit();
    return c;
  };

  // -- scenes -----------------------------------------------------------------------------
  var main, scenes, foot, details, pager, dots, countEl, modeBtn, hist, histCount;
  var S = null, coming = null, gen = 0;          // the scene on screen, the one being built, the newest request
  var EASE = "cubic-bezier(.22,.8,.24,1)", TURN_MS = 500;

  function emit(type, extra) {
    var d = {type: type};
    if (extra) Object.keys(extra).forEach(function (k) { d[k] = extra[k]; });
    window.dispatchEvent(new CustomEvent("arnold-viz", {detail: d}));
  }
  AV.close = function () { emit("close"); };
  AV.scene = function () { return S; };
  AV.activePanel = function () { return S ? S.panels[S.active] : null; };
  function isBoard(sc) { return !!sc && sc.spec.kind === "board"; }
  function gid(pi, id) { return isBoard(S) ? "p" + pi + "." + id : id; }
  function parseGid(g) {
    if (!isBoard(S)) return {pi: 0, id: g};
    var m = /^p(\d)\.(.+)$/.exec(g || "");
    return m ? {pi: +m[1], id: m[2]} : null;
  }

  /* Grid for n panels in W x H: as many per page as fit at a readable size, the most balanced
     shape (aspect near 1.45, few empty cells), last row stretched, extra panels on more pages. */
  AV.layout = function (n, W, H) {
    var gap = 12, minW = 330, minH = 250;
    if (n <= 1) return {per: 1, pages: 1, rects: [{page: 0, x: 0, y: 0, w: W, h: H}]};
    var colsMax = Math.max(1, Math.floor((W + gap) / (minW + gap)));
    var rowsMax = Math.max(1, Math.floor((H + gap) / (minH + gap)));
    var per = Math.min(n, colsMax * rowsMax);
    function grid(count) {
      var best = null;
      for (var c = 1; c <= Math.min(colsMax, count); c++) {
        var r = Math.ceil(count / c);
        if (r > rowsMax) continue;
        var w = (W - (c - 1) * gap) / c, h = (H - (r - 1) * gap) / r;
        var score = Math.abs(Math.log((w / h) / 1.45)) + (c * r - count) * 0.35;
        if (!best || score < best.score) best = {c: c, r: r, score: score};
      }
      return best || {c: 1, r: Math.min(count, rowsMax)};
    }
    var pages = Math.ceil(n / per), rects = [];
    for (var p = 0; p < pages; p++) {
      var count = Math.min(per, n - p * per), g = grid(count);
      var h = (H - (g.r - 1) * gap) / g.r;
      for (var i = 0; i < count; i++) {
        var row = Math.floor(i / g.c), inRow = Math.min(g.c, count - row * g.c), col = i - row * g.c;
        var w = (W - (inRow - 1) * gap) / inRow;
        rects.push({page: p, x: col * (w + gap), y: row * (h + gap), w: w, h: h});
      }
    }
    return {per: per, pages: pages, rects: rects};
  };

  /* One panel per page, full size: the storyboard Arnold walks through while it speaks. */
  AV.storyLayout = function (n, W, H) {
    var rects = [];
    for (var i = 0; i < n; i++) rects.push({page: i, x: 0, y: 0, w: W, h: H});
    return {per: 1, pages: Math.max(1, n), rects: rects};
  };
  function storyMode(sc) { return !!sc && sc.mode === "story" && sc.panels.length > 1; }

  /* Lay the views out. ``glide``: the arrangement itself changed (a view joined, all of them side by side), so each
     one travels from where it was; its content is drawn once, at its new size. A resized window just refits. */
  function place(sc, glide) {
    var W = sc.stage.clientWidth, H = sc.stage.clientHeight, n = sc.count;
    if (W < 2 || H < 2) return false;
    var story = sc.mode === "story" && n > 1;
    var L = story ? AV.storyLayout(n, W, H) : AV.layout(n, W, H);
    sc.el.classList.toggle("av-story", story);
    sc.pages = L.pages;
    if (sc.page >= sc.pages) sc.page = sc.pages - 1;     // before aria-hidden is decided
    if (sc.page < 0) sc.page = 0;
    sc.panels.forEach(function (p, i) {
      var r = L.rects[i], s = p.el.style, x = r.page * (W + 48) + r.x, was = p.rect;
      p.page = r.page;
      p.rect = {x: x, y: r.y, w: r.w, h: r.h};
      s.left = x + "px"; s.top = r.y + "px"; s.width = r.w + "px"; s.height = r.h + "px";
      p.el.setAttribute("aria-hidden", String(r.page !== sc.page));
      if (glide && was && !AV.quiet() && (was.x !== x || was.y !== r.y || was.w !== r.w || was.h !== r.h)) {
        p.el.animate([{transformOrigin: "0 0", transform: "translate(" + (was.x - x) + "px," + (was.y - r.y) + "px) scale(" + was.w / r.w + "," + was.h / r.h + ")"},
          {transformOrigin: "0 0", transform: "none"}], {duration: TURN_MS, easing: EASE});
      }
    });
    sc.track.style.transform = sc.page ? "translateX(" + (-sc.page * (W + 48)) + "px)" : "none";
    return true;
  }
  function relayout(glide) {
    if (!S) return;
    drawHead(S);
    if (!place(S, glide === true)) return;
    drawPager();
    enter(S);
  }

  /* The head names what is in front: one view of a storyboard, else the visual as a whole. It keeps the height of
     its longest text, so that turning a page never changes the size of the stage. */
  function headOf(sc) { var p = storyMode(sc) ? sc.panels[sc.page] : null; return p ? p.spec : sc.spec; }
  function drawHead(sc) {
    // a set is mostly named after its first view: that view does not say the same again right under it
    sc.panels.forEach(function (p) {
      p.el.classList.toggle("av-told", isBoard(sc) && p.spec.title === sc.spec.title && p.spec.summary === sc.spec.summary);
    });
    var q = headOf(sc), key = q.title + "\n" + q.summary, live = sc.el.classList.contains("on") && !AV.quiet();
    var W = sc.stage.clientWidth;
    function put(s) { sc.h1.textContent = s.title; sc.sum.textContent = sc.sum.title = s.summary; }
    if (sc.panels.length > 1 && (sc.headW !== W || sc.headN !== sc.panels.length)) {
      var most = 0;
      sc.head.style.minHeight = "";
      [sc.spec].concat(sc.panels.map(function (p) { return p.spec; })).forEach(function (s) { put(s); most = Math.max(most, sc.head.offsetHeight); });
      sc.head.style.minHeight = most + "px";
      sc.headW = W; sc.headN = sc.panels.length;
      put(sc.headNow || q);
    }
    if (sc.headKey === key) return;
    var first = !sc.headKey;
    sc.headKey = key; sc.headNow = q;
    clearTimeout(sc.headT);
    if (first || !live) { put(q); return; }
    var out = {opacity: 0, transform: "translateY(-3px)"}, rest = {opacity: 1, transform: "none"};
    sc.head.animate([rest, out], {duration: 120, easing: "ease-in", fill: "forwards"});
    sc.headT = setTimeout(function () {
      put(q);
      sc.head.animate([{opacity: 0, transform: "translateY(5px)"}, rest], {duration: 300, easing: EASE, fill: "forwards"});
    }, 120);
  }

  /* Views come to life when they are first needed: those in front at once, the rest of a storyboard one by one while
     nothing else wants the time. A view that waits for its entrance (a derivation) hears of it here. */
  function visibleFirst(sc) { return sc.panels.filter(function (p) { return p.page === sc.page && !p.ready; }); }
  function enter(sc) {
    visibleFirst(sc).forEach(function (p) { appear(sc, p); });
    sc.panels.forEach(function (p) {
      if (p.page !== sc.page || !p.inst || p.entered || !sc.el.classList.contains("on")) return;
      p.entered = true;
      try { if (p.inst.enter) p.inst.enter(); } catch (e) { /* it plays from its start anyway */ }
    });
    rest(sc);
  }
  function appear(sc, p) {
    draw(sc, p);
    var seenNow = p.page === sc.page && sc.el.classList.contains("on");
    return withTimeout(p.ready, 15000).then(function () {
      if (seenNow && !AV.quiet()) p.body.animate([{opacity: 0}, {opacity: 1}], {duration: 260, easing: "ease-out"});
      return true;
    }, function (err) { if (!sc.gone) panelError(p, err); return false; });
  }
  function rest(sc) {
    if (sc.resting || sc.gone || sc !== S) return;
    var next = sc.panels.filter(function (p) { return !p.ready; })[0];
    if (!next) return;
    sc.resting = true;
    var idle = window.requestIdleCallback || function (fn) { return setTimeout(fn, 200); };
    setTimeout(function () {
      idle(function () {
        sc.resting = false;
        if (sc.gone || sc !== S) return;
        if (!next.ready) appear(sc, next).then(function () { rest(sc); }); else rest(sc);
      }, {timeout: 1500});
    }, 700);
  }

  /* The board's pager: always there for 2+ panels (one dot per panel in story mode, per page in
     grid mode), a counter and the All/One switch. */
  function drawPager() {
    var n = S ? S.panels.length : 0;
    pager.hidden = n < 2;
    if (n < 2) return;
    var story = storyMode(S);
    dots.textContent = "";
    for (var k = 0; k < S.pages; k++) {
      if (k === S.page && story && S.panels[k]) S.panels[k].fresh = false;
      var d = AV.el("button", "av-dot" + (k === S.page ? " on" : "") + (story && S.panels[k] && S.panels[k].fresh ? " fresh" : ""));
      d.type = "button";
      var title = story && S.panels[k] ? S.panels[k].spec.title : "Page " + (k + 1);
      d.setAttribute("aria-label", (story ? "Panel " : "") + (k + 1) + ": " + title);
      d.title = title;
      d.setAttribute("aria-current", String(k === S.page));
      (function (page) { d.addEventListener("click", function () { userPage(page); }); })(k);
      dots.appendChild(d);
    }
    countEl.textContent = (S.page + 1) + " / " + S.pages;
    countEl.hidden = S.pages < 2;
    modeBtn.textContent = story ? "All" : "One by one";
    modeBtn.setAttribute("aria-label", story ? "Show all panels together" : "Show one panel at a time");
    document.getElementById("av-pprev").disabled = S.page <= 0;
    document.getElementById("av-pnext").disabled = S.page >= S.pages - 1;
  }
  function goPage(p) {
    if (!S || p < 0 || p >= S.pages || p === S.page) return false;
    S.page = p;
    if (storyMode(S)) {
      S.active = p;                       // the panel on screen is the one ‹ › step through
      if (!S.sel || S.sel.pi !== p) { S.sel = null; setDetails(null); }
      markActive();
    }
    relayout();
    return true;
  }
  /* The user turned the page: the host stops turning pages with the voice. */
  function userPage(p) {
    if (goPage(p)) emit("page", {index: storyMode(S) ? p : firstPanelOn(p)});
  }
  function firstPanelOn(page) {
    for (var i = 0; i < S.panels.length; i++) if (S.panels[i].page === page) return i;
    return 0;
  }
  function setMode(mode, fromUser) {
    if (!S || (mode !== "story" && mode !== "grid")) return;
    var keep = S.active;
    S.mode = mode;
    relayout(true);
    var target = storyMode(S) ? keep : (S.panels[keep] ? S.panels[keep].page : 0);
    if (S.page !== target) { S.page = -1; goPage(target); }
    if (fromUser) emit("page", {index: keep});
  }

  function setDetails(item) {
    details.textContent = "";
    if (!item) {
      var p = AV.activePanel();
      details.appendChild(AV.el("b", null, "Explore"));
      details.appendChild(document.createTextNode((p && p.inst && p.inst.hint) || "Select an item for details."));
      return;
    }
    details.appendChild(AV.el("b", null, item.label));
    details.appendChild(document.createTextNode(item.detail || ""));
  }
  function markActive() {
    S.panels.forEach(function (p, i) { p.el.classList.toggle("active", isBoard(S) && i === S.active); });
    if (AV.side) AV.side.refresh();
  }
  function selectItem(pi, id, fromUser) {
    var p = S && S.panels[pi];
    if (!p) return false;
    if (!p.ready) appear(S, p);                          // a view of the set nobody has turned to yet
    if (!p.inst) return false;                           // (it could not be drawn)
    var item = null;
    (p.inst.items || []).forEach(function (x) { if (x.id === id) item = x; });
    if (!item) return false;
    S.sel = {pi: pi, id: id};
    var moved = S.active !== pi;
    S.active = pi;
    if (p.page !== S.page) goPage(p.page);
    try { if (p.inst.focus) p.inst.focus(id, !!fromUser); } catch (e) { /* highlight is cosmetic */ }
    setDetails(item);
    if (moved) markActive(); else p.el.classList.toggle("active", isBoard(S));
    if (fromUser) emit("select", {id: gid(pi, id)});
    return true;
  }
  function step(dir) {
    var p = AV.activePanel();
    if (!p || !p.inst || !(p.inst.items || []).length) return;
    var items = p.inst.items, idx = -1;
    if (S.sel && S.sel.pi === S.active) {
      items.forEach(function (x, i) { if (x.id === S.sel.id) idx = i; });
    }
    var next = idx < 0 ? (dir > 0 ? 0 : items.length - 1) : (idx + dir + items.length) % items.length;
    selectItem(S.active, items[next].id, true);
  }

  function drop(p) {
    p.gone = true;
    if (p.ro) p.ro.disconnect();
    try { if (p.inst && p.inst.dispose) p.inst.dispose(); } catch (e) { /* already gone */ }
  }
  function discard(sc) {
    if (!sc) return;
    sc.gone = true;
    sc.panels.forEach(drop);
    if (sc.el.parentNode) sc.el.parentNode.removeChild(sc.el);
  }

  function panelError(p, err) {
    p.body.textContent = "";
    p.body.appendChild(AV.el("div", "av-error av-fill", "This view could not be drawn (" + String((err && err.message) || err).slice(0, 80) + ")."));
  }

  function label(p) {
    p.h2.textContent = p.spec.title; p.sum.textContent = p.spec.summary;
    p.src.textContent = p.spec.source ? (p.spec.illustrative ? "Illustrative example · " : "") + p.spec.source : "";
  }
  function mountPanel(sc, spec, index, apart) {
    var el = AV.el("div", "av-panel"), ph = AV.el("div", "av-panel-head"), body = AV.el("div", "av-body");
    var p = {el: el, body: body, spec: spec, index: index, page: 0, inst: null, ready: null, h2: AV.el("h2"), sum: AV.el("span"), src: AV.el("div", "av-src")};
    ph.appendChild(p.h2); ph.appendChild(p.sum);
    el.appendChild(ph); el.appendChild(body); el.appendChild(p.src);
    label(p);
    sc.track.appendChild(el);
    el.addEventListener("pointerdown", function () {
      if (sc === S && S.active !== index) { S.active = index; markActive(); if (!S.sel) setDetails(null); }
    });
    if (!apart) sc.panels.push(p);
    return p;
  }
  function draw(sc, p) {
    var spec = p.spec;
    var ctx = {
      index: p.index,
      single: !isBoard(sc),
      select: function (id) { if (sc === S) selectItem(p.index, id, true); },
      change: function (values) { if (sc === S && !isBoard(sc) && spec.kind === "orbit") emit("change", values); },
      quiet: AV.quiet,
      mine: function () { sc.mine = true; },                            // the user set something: nothing else moves it now
      shown: function () { return !sc.gone && p.page === sc.page; },    // false on another page of a board
      details: function () { if (sc === S && !S.sel) setDetails(null); }
    };
    try {
      var make = AV.renderers[spec.kind];
      if (!make) throw new Error("no renderer for " + spec.kind);
      p.inst = make(p.body, spec, ctx) || {};
      p.ready = Promise.resolve(p.inst.ready);
    } catch (err) {
      p.inst = {items: []};
      p.ready = Promise.reject(err);
    }
    p.pick = ctx.select;
    var pending = false;
    p.ro = new ResizeObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () {
        pending = false;
        try { if (!sc.gone && !p.gone && p.inst && p.inst.resize) p.inst.resize(); } catch (e) { /* next frame */ }
      });
    });
    p.ro.observe(p.body);
  }

  function build(spec, opts) {
    var panels = spec.kind === "board" ? spec.panels : [spec];
    var sc = {spec: spec, panels: [], count: panels.length, page: 0, pages: 1, sel: null, active: 0, gone: false,
              mode: opts && opts.story && panels.length > 1 ? "story" : "grid"};
    sc.el = AV.el("article", "av-scene " + (panels.length > 1 ? "av-board" : "av-single"));
    sc.head = AV.el("header", "av-head");
    sc.h1 = AV.el("h1", null, spec.title); sc.sum = AV.el("p", null, spec.summary);
    sc.sum.title = spec.summary;
    sc.head.appendChild(sc.h1); sc.head.appendChild(sc.sum);
    sc.stage = AV.el("section", "av-stage");
    sc.track = AV.el("div", "av-track");
    sc.stage.appendChild(sc.track);
    sc.el.appendChild(sc.head); sc.el.appendChild(sc.stage);
    scenes.insertBefore(sc.el, scenes.firstChild);
    panels.forEach(function (p, i) { mountPanel(sc, p, i); });
    drawHead(sc);
    place(sc);                                         // the renderers measure their final size
    return sc;
  }

  function withTimeout(promise, ms) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(function () { reject(new Error("timed out")); }, ms);
      promise.then(function (v) { clearTimeout(t); resolve(v); }, function (e) { clearTimeout(t); reject(e); });
    });
  }
  function frames(n) {
    return new Promise(function (res) { (function next() { if (n-- <= 0) res(); else requestAnimationFrame(next); })(); });
  }
  function seen() {
    var o = document.documentElement.style.opacity;
    return document.visibilityState === "visible" && main.classList.contains("on") && (o === "" || parseFloat(o) > 0.5);
  }

  /* The new scene takes over: at once on an empty or hidden page, else in one short crossfade during which
     both keep moving. Resolves when only the new one is left. */
  function takeOver(sc) {
    var old = S, fade = old && seen() && !AV.quiet();
    S = sc;
    coming = null;
    foot.hidden = false;
    main.classList.add("on");
    sc.el.classList.add("on");
    if (AV.menu) AV.menu.close();
    relayout();
    setDetails(null);
    markActive();
    if (!old) return Promise.resolve();
    if (!fade) { discard(old); return Promise.resolve(); }
    old.el.classList.add("leaving");
    sc.el.animate([{opacity: 0, transform: "scale(1.014)"}, {opacity: 1, transform: "none"}], {duration: 380, easing: EASE});
    old.el.animate([{opacity: 1, transform: "none"}, {opacity: 0, transform: "scale(.99)"}], {duration: 260, easing: "ease-out", fill: "forwards"});
    return new Promise(function (res) { setTimeout(function () { discard(old); res(); }, 280); });
  }

  // -- the same visual with something added or changed: only the difference is drawn ----------------------------
  function panelsOf(spec) { return spec.kind === "board" ? spec.panels : [spec]; }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
  /* What turns the visual on screen into this one: per view "keep", "update" (it moves there by itself), "swap" or
     "new"; null when it is another visual, which is built apart and faded in. */
  function growth(spec) {
    if (!S || coming || !seen()) return null;
    var next = panelsOf(spec), kept = 0;
    if (next.length < S.panels.length) return null;
    var plan = next.map(function (q, i) {
      var p = S.panels[i];
      if (!p) return "new";
      if (same(p.spec, q)) { kept++; return "keep"; }
      if (p.inst && p.inst.update && p.spec.kind === q.kind && p.inst.update(q, true)) { kept++; return "update"; }
      return "swap";
    });
    return kept ? plan : null;
  }
  function grow(spec, plan, opts) {
    var sc = S, wasBoard = isBoard(sc), next = panelsOf(spec), board = spec.kind === "board", waits = [];
    if (board && !wasBoard) sc.mode = (opts && opts.story) || !handsOff() ? "story" : "grid";
    sc.spec = spec; sc.count = next.length;
    sc.el.classList.toggle("av-board", board); sc.el.classList.toggle("av-single", !board);
    plan.forEach(function (what, i) {
      var p = sc.panels[i];
      if (what === "keep") return;
      if (what === "update") { p.spec = next[i]; label(p); p.inst.update(next[i]); return; }
      if (what === "new") { p = mountPanel(sc, next[i], i); p.fresh = true; return; }
      waits.push(swap(sc, i, next[i]));
    });
    relayout(true);
    markActive();
    setDetails(null);
    sc.panels.forEach(function (p) { if (p.page === sc.page && p.ready) waits.push(p.ready.catch(function () {})); });
    return withTimeout(Promise.all(waits), 15000).catch(function () { /* shown as it is */ });
  }
  /* One view of a set replaced by another: the new one is drawn over it, then the old one goes. */
  function swap(sc, i, spec) {
    var old = sc.panels[i], p = mountPanel(sc, spec, i, true);
    sc.panels[i] = p;
    p.rect = old.rect; p.page = old.page;
    ["left", "top", "width", "height"].forEach(function (k) { p.el.style[k] = old.el.style[k]; });
    var gone = function () { drop(old); if (old.el.parentNode) old.el.parentNode.removeChild(old.el); };
    if (old.page !== sc.page) { gone(); return Promise.resolve(); }
    p.el.style.opacity = 0;
    return appear(sc, p).then(function () {
      p.el.style.opacity = "";
      if (AV.quiet()) { gone(); return; }
      p.el.animate([{opacity: 0}, {opacity: 1}], {duration: 340, easing: EASE});
      old.el.animate([{opacity: 1}, {opacity: 0}], {duration: 260, easing: "ease-out", fill: "forwards"});
      setTimeout(gone, 280);
    });
  }

  // -- following the voice ----------------------------------------------------------------------------------------
  /* While the user has a hand on the visual, the next part of a tour waits; once they have set a control, the
     visual is theirs and no part moves it any more. */
  var hand = -1e9, held = false, due = null, dueT = 0;
  function handsOff() { return !held && performance.now() - hand > 2400; }
  function playBeat() {
    dueT = 0;
    if (!due || due.scene !== S || S.mine) { due = null; return; }
    if (!handsOff()) { dueT = setTimeout(playBeat, 300); return; }
    var b = due, p = S.panels[b.i];
    due = null;
    if (isBoard(S)) api.story(b.i);
    if (!b.change || !p) return;
    if (!p.ready) appear(S, p);
    p.ready.then(function () { if (p.inst && p.inst.tune && !S.mine) p.inst.tune(b.change); }, function () { /* it could not be drawn */ });
  }

  var api = {
    present: function (spec, opts) {
      try { AV.validate(spec); } catch (err) { return Promise.reject(err); }
      var mine = ++gen;
      if (coming) { discard(coming); coming = null; }
      return (AV.fontsReady ? AV.fontsReady() : Promise.resolve()).then(function () {
        if (mine !== gen) throw new Error("superseded");
        var plan = growth(spec);
        if (plan) return grow(spec, plan, opts);
        foot.hidden = false;                               // its height counts when the stage is measured
        var sc = coming = build(spec, opts);
        return Promise.all(visibleFirst(sc).map(function (p) { return appear(sc, p); })).then(function (oks) {
          if (mine !== gen || oks.some(Boolean)) return oks;
          // the view in front cannot be drawn: any other of the set will do
          return Promise.all(sc.panels.filter(function (p) { return !p.ready; }).map(function (p) { return appear(sc, p); }));
        }).then(function (oks) {
          if (mine !== gen) throw new Error("superseded");
          if (!oks.some(Boolean)) { discard(sc); coming = null; throw new Error("nothing could be drawn"); }
          return frames(1).then(function () {
            if (mine !== gen) throw new Error("superseded");
            return takeOver(sc);
          }).then(function () { return frames(2); });
        });
      });
    },
    focus: function (g) {
      var ref = parseGid(g);
      if (!ref || !S || !S.panels[ref.pi]) return false;
      if (S.mine && S.panels[ref.pi].page !== S.page) return false;      // the user is busy with the view in front: it stays
      return selectItem(ref.pi, ref.id, false);
    },
    /* Story mode on panel i (the host follows the voice through a board). */
    story: function (i) {
      if (!isBoard(S) || typeof i !== "number" || i < 0 || i >= S.panels.length) return false;
      if (S.mode !== "story") { S.active = i; setMode("story", false); }
      goPage(i);
      return S.page === i;
    },
    grid: function () { if (isBoard(S)) setMode("grid", false); return true; },
    /* The voice has reached the next part: view i in front, its simulation set as ``change`` says ({preset, params}). */
    beat: function (i, change) {
      if (!S || S.mine || typeof i !== "number" || i < 0 || i >= S.panels.length) return false;
      due = {scene: S, i: i, change: change || null};
      if (!dueT) playBeat();
      return true;
    },
    /* The conversation's visuals: index (0-based) of the one on screen and how many there are. */
    history: function (index, count) {
      var ok = typeof index === "number" && typeof count === "number" && count >= 2 && index >= 0 && index < count;
      hist.hidden = !ok;
      if (!ok) return false;
      histCount.textContent = (index + 1) + " / " + count;
      document.getElementById("av-hprev").disabled = index <= 0;
      document.getElementById("av-hnext").disabled = index >= count - 1;
      return true;
    },
    reset: function () {
      if (!S) return;
      S.sel = null; S.mine = false;
      S.panels.forEach(function (p) { try { if (p.inst && p.inst.reset) p.inst.reset(); } catch (e) { /* cosmetic */ } });
      goPage(0);
      setDetails(null);
    },
    snapshot: function () {
      if (!S) return {selected: null, mode: "grid", page: 0, pages: 1};
      var snap = {selected: S.sel ? gid(S.sel.pi, S.sel.id) : null, mode: S.mode, page: S.page, pages: S.pages};
      if (!isBoard(S) && S.panels[0] && S.panels[0].inst && S.panels[0].inst.snapshot) {
        var extra = S.panels[0].inst.snapshot() || {};
        Object.keys(extra).forEach(function (k) { snap[k] = extra[k]; });
      }
      if (isBoard(S)) {                                    // which view is in front, and how each simulation of the set is set
        snap.panel = S.mode === "story" ? S.page : S.active;
        snap.views = S.panels.map(function (p) { var q = p.inst && p.inst.snapshot ? p.inst.snapshot() || {} : {}; return {values: q.values || {}, figures: q.figures || {}, speed: q.speed, gravity: q.gravity}; });
      }
      return snap;
    },
    setReducedMotion: function (on) { document.body.classList.toggle("quiet", !!on); },
    setImages: function (map) {
      AV.images = {};
      if (!map || typeof map !== "object") return 0;
      var n = 0;
      Object.keys(map).forEach(function (ref) {
        var uri = map[ref];
        if (/^[0-9a-f]{16}$/.test(ref) && typeof uri === "string" && uri.length < 12000000 &&
            /^data:image\/(png|jpeg);base64,[A-Za-z0-9+\/=]+$/.test(uri)) { AV.images[ref] = uri; n++; }
      });
      return n;
    },
    dispose: function () {
      gen++;
      discard(coming); discard(S);
      coming = S = null;
      if (AV.menu) AV.menu.close();
      if (AV.side) AV.side.close(true);
      main.classList.remove("on", "av-max");
      foot.hidden = true;
    }
  };

  function init() {
    main = document.getElementById("av");
    scenes = document.getElementById("av-scenes");
    foot = main.querySelector(".av-foot");
    details = document.getElementById("av-details");
    pager = document.getElementById("av-pager");
    dots = document.getElementById("av-dots");
    countEl = document.getElementById("av-count");
    modeBtn = document.getElementById("av-mode");
    hist = document.getElementById("av-hist");
    histCount = document.getElementById("av-hcount");
    if (AV.initKit) AV.initKit(main, api);
    main.addEventListener("pointerdown", function () { held = true; hand = performance.now(); }, true);
    ["pointerup", "pointercancel"].forEach(function (t) { window.addEventListener(t, function () { if (held) { held = false; hand = performance.now(); } }, true); });
    main.addEventListener("wheel", function () { hand = performance.now(); }, {capture: true, passive: true});
    document.getElementById("av-close").addEventListener("click", function () { emit("close"); });
    document.getElementById("av-reset").addEventListener("click", function () { api.reset(); });
    document.getElementById("av-prev").addEventListener("click", function () { step(-1); });
    document.getElementById("av-next").addEventListener("click", function () { step(1); });
    document.getElementById("av-pprev").addEventListener("click", function () { if (S) userPage(S.page - 1); });
    document.getElementById("av-pnext").addEventListener("click", function () { if (S) userPage(S.page + 1); });
    modeBtn.addEventListener("click", function () { setMode(storyMode(S) ? "grid" : "story", true); });
    document.getElementById("av-hprev").addEventListener("click", function () { emit("history", {dir: -1}); });
    document.getElementById("av-hnext").addEventListener("click", function () { emit("history", {dir: 1}); });
    window.addEventListener("keydown", function (e) {
      var tag = (e.target && e.target.tagName) || "";
      if (e.key === "Escape") {
        if (AV.escape && AV.escape(e)) return;            // a menu, the side panel or the wide view goes first
        emit("close");
        return;
      }
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(tag) || (e.target && e.target.closest && e.target.closest("[data-keys]"))) return;
      if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "PageDown" && S) userPage(S.page + 1);
      else if (e.key === "PageUp" && S) userPage(S.page - 1);
    });
    var pending = false;
    new ResizeObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; relayout(); if (coming) place(coming); });
    }).observe(scenes);
    window.ArnoldViz = api;
  }
  AV.init = init;
})();
