/* Arnold visual page: validation, the responsive board, selection and the host contract.
 *
 * The host (Python) only ever calls window.ArnoldViz.{present, focus, story, grid, history, reset,
 * snapshot, setReducedMotion, setImages, dispose} with validated data (setImages: the pixels of an
 * image visual, {digest: "data:image/png|jpeg;base64,..."}; anything else is dropped), and only hears "arnold-viz" events of
 * five types: select, close, change, page (the user turned a board's page) and history (the user
 * asked for the previous/next visual of the conversation). Nothing here fetches, evaluates or
 * navigates anything.
 *
 * A board shows its panels either together ("grid": as many per page as fit) or one at a time
 * ("story": each panel full size, in the order the answer talks about them; the host turns the
 * pages as the voice reaches each part, until the user turns one).
 * Renderers register in AV.renderers[kind] = function (body, spec, ctx) -> instance, where an
 * instance is {ready: Promise, items: [{id, label, detail}], hint, resize(), focus(id), reset(),
 * snapshot(), dispose()} (everything but ready/items optional).
 */
(function () {
  "use strict";
  var AV = window.AV = window.AV || {};
  AV.renderers = AV.renderers || {};
  AV.PALETTE = ["#7cc4ff", "#b39dff", "#5ee0c4", "#ffc46b", "#ff8fb1", "#9be38a", "#ff9b73", "#7fa8ff"];
  AV.ACCENT = "#8fd6ff";
  var SCHEMA = window.ARNOLD_SCHEMA;
  var URLISH = /\b[a-z][a-z0-9+.-]{1,15}:\/\/|\bjavascript:|\bdata:[a-z]+\//i;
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
  function check(node, rule, path) {
    if ("const" in rule) { if (node !== rule.const) fail(path, "must be " + rule.const); return; }
    if ("enum" in rule) { if (rule.enum.indexOf(node) < 0) fail(path, "is not allowed"); return; }
    var t = rule.type;
    if (t === "object") {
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
    }
  }
  AV.validate = function (spec) {
    if (!spec || typeof spec !== "object" || Array.isArray(spec)) throw new Error("a visual must be an object");
    if (JSON.stringify(spec).length > MAX_CHARS) throw new Error("the visual is too large");
    check(spec, branch(spec.kind), "visual");
    if (spec.kind === "board") {
      spec.panels.forEach(function (p, i) {
        if (!p || p.kind === "board") fail("board", "panels cannot nest");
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
  AV.color = function (i) { return AV.PALETTE[((i % AV.PALETTE.length) + AV.PALETTE.length) % AV.PALETTE.length]; };
  /* Magnitude: one hue, dark to light for low to high (the sequential blue of the dataviz palette, stepped
     for a dark stage). Surfaces and maps read "more" the same way; never a rainbow. */
  AV.RAMP = ["#0f4a96", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"];
  AV.ramp = function (t) {                          // [r, g, b] at t in 0..1
    t = Math.max(0, Math.min(1, isFinite(t) ? t : 0.5)) * (AV.RAMP.length - 1);
    var i = Math.min(AV.RAMP.length - 2, Math.floor(t)), f = t - i;
    var a = parseInt(AV.RAMP[i].slice(1), 16), b = parseInt(AV.RAMP[i + 1].slice(1), 16);
    return [16, 8, 0].map(function (s) { var x = (a >> s) & 255, y = (b >> s) & 255; return Math.round(x + (y - x) * f); });
  };
  AV.fmt = function (v, digits) {
    if (typeof v !== "number" || !isFinite(v)) return String(v);
    var a = Math.abs(v);
    // small magnitudes keep two significant digits (0.0012, not 0)
    var d = digits != null ? digits : (a >= 100 ? 0 : a >= 10 ? 1 : a >= 0.01 || a === 0 ? 2 :
                                       Math.min(8, Math.ceil(-Math.log10(a)) + 1));
    return v.toLocaleString("en-US", {maximumFractionDigits: d}).replace(/,/g, " ");
  };
  AV.short = function (v) {
    if (typeof v !== "number" || !isFinite(v)) return String(v);
    var a = Math.abs(v), units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "k"]];
    for (var i = 0; i < units.length; i++) if (a >= units[i][0]) return AV.fmt(v / units[i][0], 1) + units[i][1];
    return AV.fmt(v);
  };
  AV.quiet = function () { return document.body.classList.contains("quiet"); };
  /* Width in px of text in the page font (canvas measure, cached): renderers size labels with it. */
  AV.textWidth = (function () {
    var ctx = null, cache = {};
    return function (s, size, weight) {
      var key = (weight || 400) + "|" + size + "|" + s;
      if (cache[key] == null) {
        if (!ctx) ctx = document.createElement("canvas").getContext("2d");
        ctx.font = (weight || 400) + " " + size + 'px "Segoe UI", Inter, system-ui, sans-serif';
        cache[key] = ctx.measureText(String(s)).width;
      }
      return cache[key];
    };
  })();
  AV.webgl = (function () {
    var cached = null;
    return function () {
      if (cached !== null) return cached;
      try {
        var c = document.createElement("canvas");
        cached = !!(window.WebGL2RenderingContext && c.getContext("webgl2"));
      } catch (e) { cached = false; }
      return cached;
    };
  })();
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
  /* Controls strip at the bottom of a panel body. */
  AV.controls = function (body) {
    body.classList.add("av-has-ctl");
    var bar = AV.el("div", "av-ctl");
    body.appendChild(bar);
    new ResizeObserver(function () { body.style.setProperty("--ctl", (bar.offsetHeight + 6) + "px"); }).observe(bar);
    return bar;
  };
  AV.slider = function (bar, o) {
    var lab = AV.el("label"), head = AV.el("span"), name = AV.el("span", null, o.label), val = AV.el("b");
    var input = document.createElement("input");
    input.type = "range"; input.min = o.min; input.max = o.max; input.step = o.step || 0.01; input.value = o.value;
    if (o.cls) input.className = o.cls;
    input.setAttribute("aria-label", o.label);
    function show() { val.textContent = (o.fmt || AV.fmt)(parseFloat(input.value)); }
    input.addEventListener("input", function () { show(); if (o.onInput) o.onInput(parseFloat(input.value)); });
    input.addEventListener("change", function () { if (o.onChange) o.onChange(parseFloat(input.value)); });
    show();
    head.appendChild(name); head.appendChild(val); lab.appendChild(head); lab.appendChild(input); bar.appendChild(lab);
    input.refresh = show;
    return input;
  };
  AV.playButton = function (bar, onToggle) {
    var b = AV.el("button", "av-play", "Pause");
    b.type = "button";
    b.playing = true;
    b.addEventListener("click", function () {
      b.playing = !b.playing;
      b.textContent = b.playing ? "Pause" : "Play";
      onToggle(b.playing);
    });
    bar.appendChild(b);
    return b;
  };
  AV.segmented = function (bar, options, value, onPick) {
    var seg = AV.el("div", "av-seg"), buttons = [];
    options.forEach(function (o) {
      var b = AV.el("button", null, o[1]);
      b.type = "button";
      b.setAttribute("aria-pressed", String(o[0] === value));
      b.addEventListener("click", function () {
        buttons.forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
        b.setAttribute("aria-pressed", "true");
        onPick(o[0]);
      });
      buttons.push(b);
      seg.appendChild(b);
    });
    bar.appendChild(seg);
    return seg;
  };
  /* A canvas that tracks its CSS size at device-pixel resolution. */
  AV.canvas = function (body) {
    var c = AV.el("canvas", "av-canvas");
    body.appendChild(c);
    c.fit = function () {
      var r = c.getBoundingClientRect(), dpr = Math.min(2, window.devicePixelRatio || 1);
      var w = Math.max(1, Math.round(r.width * dpr)), h = Math.max(1, Math.round(r.height * dpr));
      if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
      c.dpr = dpr; c.cssW = r.width; c.cssH = r.height;
      return c;
    };
    c.fit();
    return c;
  };

  // -- the board --------------------------------------------------------------------------
  var main, head, foot, stage, track, titleEl, summaryEl, details, pager, dots, countEl, modeBtn, hist, histCount;
  var state = {spec: null, panels: [], page: 0, pages: 1, sel: null, active: 0, gen: 0, ro: null, layoutKey: "",
               mode: "grid"};

  function emit(type, extra) {
    var d = {type: type};
    if (extra) Object.keys(extra).forEach(function (k) { d[k] = extra[k]; });
    window.dispatchEvent(new CustomEvent("arnold-viz", {detail: d}));
  }
  function isBoard() { return state.spec && state.spec.kind === "board"; }
  function gid(pi, id) { return isBoard() ? "p" + pi + "." + id : id; }
  function parseGid(g) {
    if (!isBoard()) return {pi: 0, id: g};
    var m = /^p(\d)\.(.+)$/.exec(g || "");
    return m ? {pi: +m[1], id: m[2]} : null;
  }

  /* Grid for n panels in W x H: as many per page as fit at a readable size, the most balanced
     shape (aspect near 1.45, few empty cells), last row stretched, extra panels on more pages. */
  AV.layout = function (n, W, H) {
    var gap = 14, minW = 330, minH = 250;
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
  function storyMode() { return state.mode === "story" && state.panels.length > 1; }

  function relayout() {
    if (!state.spec) return;
    var W = stage.clientWidth, H = stage.clientHeight;
    if (W < 2 || H < 2) return;
    var story = storyMode();
    var L = story ? AV.storyLayout(state.panels.length, W, H) : AV.layout(state.panels.length, W, H);
    main.classList.toggle("av-story", story);
    state.pages = L.pages;
    if (state.page >= state.pages) state.page = state.pages - 1;     // before aria-hidden is decided
    if (state.page < 0) state.page = 0;
    state.panels.forEach(function (p, i) {
      var r = L.rects[i];
      p.page = r.page;
      var s = p.el.style;
      s.left = (r.page * (W + 48) + r.x) + "px"; s.top = r.y + "px"; s.width = r.w + "px"; s.height = r.h + "px";
      p.el.setAttribute("aria-hidden", String(r.page !== state.page));
    });
    track.style.transform = "translateX(" + (-state.page * (W + 48)) + "px)";
    drawPager();
  }
  /* The board's pager: always there for 2+ panels (one dot per panel in story mode, per page in
     grid mode), a counter and the All/One switch. */
  function drawPager() {
    var n = state.panels.length;
    pager.hidden = n < 2;
    if (n < 2) return;
    var story = storyMode();
    dots.textContent = "";
    for (var k = 0; k < state.pages; k++) {
      var d = AV.el("button", "av-dot" + (k === state.page ? " on" : ""));
      d.type = "button";
      var title = story && state.panels[k] ? state.panels[k].spec.title : "Page " + (k + 1);
      d.setAttribute("aria-label", (story ? "Panel " : "") + (k + 1) + ": " + title);
      d.title = title;
      d.setAttribute("aria-current", String(k === state.page));
      (function (page) { d.addEventListener("click", function () { userPage(page); }); })(k);
      dots.appendChild(d);
    }
    countEl.textContent = (state.page + 1) + " / " + state.pages;
    countEl.hidden = state.pages < 2;
    modeBtn.textContent = story ? "All" : "One by one";
    modeBtn.setAttribute("aria-label", story ? "Show all panels together" : "Show one panel at a time");
    document.getElementById("av-pprev").disabled = state.page <= 0;
    document.getElementById("av-pnext").disabled = state.page >= state.pages - 1;
  }
  function goPage(p) {
    if (p < 0 || p >= state.pages || p === state.page) return false;
    state.page = p;
    if (storyMode()) {
      state.active = p;                       // the panel on screen is the one ‹ › step through
      if (!state.sel || state.sel.pi !== p) { state.sel = null; setDetails(null); }
      markActive();
    }
    relayout();
    return true;
  }
  /* The user turned the page: the host stops turning pages with the voice. */
  function userPage(p) {
    if (goPage(p)) emit("page", {index: storyMode() ? p : firstPanelOn(p)});
  }
  function firstPanelOn(page) {
    for (var i = 0; i < state.panels.length; i++) if (state.panels[i].page === page) return i;
    return 0;
  }
  function setMode(mode, fromUser) {
    if (mode !== "story" && mode !== "grid") return;
    var keep = state.active;
    state.mode = mode;
    relayout();
    var target = storyMode() ? keep : (state.panels[keep] ? state.panels[keep].page : 0);
    if (state.page !== target) { state.page = -1; goPage(target); }
    if (fromUser) emit("page", {index: keep});
  }

  function setDetails(item) {
    details.textContent = "";
    if (!item) {
      var p = state.panels[state.active];
      var b = AV.el("b", null, "Explore");
      details.appendChild(b);
      details.appendChild(document.createTextNode((p && p.inst && p.inst.hint) || "Select an item for details."));
      return;
    }
    details.appendChild(AV.el("b", null, item.label));
    details.appendChild(document.createTextNode(item.detail || ""));
  }
  function markActive() {
    state.panels.forEach(function (p, i) { p.el.classList.toggle("active", isBoard() && i === state.active); });
  }
  function selectItem(pi, id, fromUser) {
    var p = state.panels[pi];
    if (!p || !p.inst) return false;
    var item = null;
    (p.inst.items || []).forEach(function (x) { if (x.id === id) item = x; });
    if (!item) return false;
    state.sel = {pi: pi, id: id};
    state.active = pi;
    if (p.page !== state.page) goPage(p.page);
    try { if (p.inst.focus) p.inst.focus(id); } catch (e) { /* highlight is cosmetic */ }
    setDetails(item);
    markActive();
    if (fromUser) emit("select", {id: gid(pi, id)});
    return true;
  }
  function step(dir) {
    var p = state.panels[state.active];
    if (!p || !p.inst || !(p.inst.items || []).length) return;
    var items = p.inst.items, idx = -1;
    if (state.sel && state.sel.pi === state.active) {
      items.forEach(function (x, i) { if (x.id === state.sel.id) idx = i; });
    }
    var next = idx < 0 ? (dir > 0 ? 0 : items.length - 1) : (idx + dir + items.length) % items.length;
    selectItem(state.active, items[next].id, true);
  }

  function teardown() {
    state.mode = "grid";
    state.panels.forEach(function (p) {
      if (p.ro) p.ro.disconnect();
      try { if (p.inst && p.inst.dispose) p.inst.dispose(); } catch (e) { /* already gone */ }
    });
    state.panels = [];
    state.sel = null;
    state.active = 0;
    state.page = 0;
    track.textContent = "";
  }

  function panelError(p, err) {
    p.body.textContent = "";
    p.body.appendChild(AV.el("div", "av-error av-fill", "This view could not be drawn (" + String((err && err.message) || err).slice(0, 80) + ")."));
  }

  function mountPanel(spec, index) {
    var el = AV.el("div", "av-panel"), ph = AV.el("div", "av-panel-head"), body = AV.el("div", "av-body"), src = AV.el("div", "av-src");
    ph.appendChild(AV.el("h2", null, spec.title));
    ph.appendChild(AV.el("span", null, spec.summary));
    el.appendChild(ph); el.appendChild(body); el.appendChild(src);
    if (spec.source) src.textContent = (spec.illustrative ? "Illustrative example · " : "") + spec.source;
    track.appendChild(el);
    var p = {el: el, body: body, spec: spec, index: index, page: 0, inst: null, ready: null};
    el.addEventListener("pointerdown", function () {
      if (state.active !== index) { state.active = index; markActive(); if (!state.sel) setDetails(null); }
    });
    var ctx = {
      index: index,
      single: !isBoard(),
      select: function (id) { selectItem(index, id, true); },
      change: function (values) { if (!isBoard() && spec.kind === "orbit") emit("change", values); },
      quiet: AV.quiet
    };
    try {
      var make = AV.renderers[spec.kind];
      if (!make) throw new Error("no renderer for " + spec.kind);
      p.inst = make(body, spec, ctx) || {};
      p.ready = Promise.resolve(p.inst.ready);
    } catch (err) {
      p.inst = {items: []};
      p.ready = Promise.reject(err);
    }
    var pending = false;
    p.ro = new ResizeObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () {
        pending = false;
        try { if (p.inst && p.inst.resize) p.inst.resize(); } catch (e) { /* next frame */ }
      });
    });
    p.ro.observe(body);
    return p;
  }

  function withTimeout(promise, ms) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(function () { reject(new Error("timed out")); }, ms);
      promise.then(function (v) { clearTimeout(t); resolve(v); }, function (e) { clearTimeout(t); reject(e); });
    });
  }

  var api = {
    present: function (spec, opts) {
      try { AV.validate(spec); } catch (err) { return Promise.reject(err); }
      var gen = ++state.gen;
      teardown();
      state.spec = spec;
      var panels = spec.kind === "board" ? spec.panels : [spec];
      state.mode = opts && opts.story && panels.length > 1 ? "story" : "grid";
      main.classList.toggle("av-board", panels.length > 1);
      main.classList.toggle("av-single", panels.length === 1);
      head.hidden = false; foot.hidden = false;
      titleEl.textContent = spec.title;
      summaryEl.textContent = spec.summary;
      state.panels = panels.map(mountPanel);
      relayout();
      setDetails(null);
      markActive();
      var waits = state.panels.map(function (p) {
        return withTimeout(p.ready, 15000).then(function () { return true; }, function (err) {
          panelError(p, err);
          return false;
        });
      });
      return Promise.all(waits).then(function (oks) {
        if (gen !== state.gen) throw new Error("superseded");
        if (!oks.some(Boolean)) throw new Error("nothing could be drawn");
        main.classList.add("on");
        return new Promise(function (res) { requestAnimationFrame(function () { requestAnimationFrame(res); }); });
      });
    },
    focus: function (g) {
      var ref = parseGid(g);
      return !!ref && selectItem(ref.pi, ref.id, false);
    },
    /* Story mode on panel i (the host follows the voice through a board). */
    story: function (i) {
      if (!isBoard() || typeof i !== "number" || i < 0 || i >= state.panels.length) return false;
      if (state.mode !== "story") { state.active = i; setMode("story", false); }
      goPage(i);
      return state.page === i;
    },
    grid: function () { if (isBoard()) setMode("grid", false); return true; },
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
      state.sel = null;
      state.panels.forEach(function (p) { try { if (p.inst && p.inst.reset) p.inst.reset(); } catch (e) { /* cosmetic */ } });
      goPage(0);
      setDetails(null);
    },
    snapshot: function () {
      var snap = {selected: state.sel ? gid(state.sel.pi, state.sel.id) : null, mode: state.mode,
                  page: state.page, pages: state.pages};
      if (!isBoard() && state.panels[0] && state.panels[0].inst && state.panels[0].inst.snapshot) {
        var extra = state.panels[0].inst.snapshot() || {};
        Object.keys(extra).forEach(function (k) { snap[k] = extra[k]; });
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
      state.gen++;
      teardown();
      state.spec = null;
      main.classList.remove("on");
      head.hidden = true; foot.hidden = true;
    }
  };

  function init() {
    main = document.getElementById("av");
    head = main.querySelector(".av-head");
    foot = main.querySelector(".av-foot");
    stage = document.getElementById("av-stage");
    track = document.getElementById("av-track");
    titleEl = document.getElementById("av-title");
    summaryEl = document.getElementById("av-summary");
    details = document.getElementById("av-details");
    pager = document.getElementById("av-pager");
    dots = document.getElementById("av-dots");
    countEl = document.getElementById("av-count");
    modeBtn = document.getElementById("av-mode");
    hist = document.getElementById("av-hist");
    histCount = document.getElementById("av-hcount");
    document.getElementById("av-close").addEventListener("click", function () { emit("close"); });
    document.getElementById("av-reset").addEventListener("click", function () { api.reset(); });
    document.getElementById("av-prev").addEventListener("click", function () { step(-1); });
    document.getElementById("av-next").addEventListener("click", function () { step(1); });
    document.getElementById("av-pprev").addEventListener("click", function () { userPage(state.page - 1); });
    document.getElementById("av-pnext").addEventListener("click", function () { userPage(state.page + 1); });
    modeBtn.addEventListener("click", function () { setMode(storyMode() ? "grid" : "story", true); });
    document.getElementById("av-hprev").addEventListener("click", function () { emit("history", {dir: -1}); });
    document.getElementById("av-hnext").addEventListener("click", function () { emit("history", {dir: 1}); });
    window.addEventListener("keydown", function (e) {
      var tag = (e.target && e.target.tagName) || "";
      if (e.key === "Escape") { emit("close"); return; }
      if (tag === "INPUT") return;
      if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "PageDown") userPage(state.page + 1);
      else if (e.key === "PageUp") userPage(state.page - 1);
    });
    var pending = false;
    new ResizeObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; relayout(); });
    }).observe(stage);
    window.ArnoldViz = api;
  }
  AV.init = init;
})();
