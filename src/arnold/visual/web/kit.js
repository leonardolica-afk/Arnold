/* The visual page's control kit (Arnold's own): the control dock that slides up under a visual, its
 * sliders, drop-downs, switches, segments, buttons and formula fields; the live figures strip; the
 * legend; the side panel (About / Code / Data); and the wide view. Every renderer uses these, so every
 * visual behaves the same way. Text is always set with textContent. */
(function () {
  "use strict";
  var AV = window.AV;

  // -- icons (24 px strokes) -----------------------------------------------------------------
  var ICONS = {
    play: "M8 5.5v13l10.5-6.5z", pause: "M9 6v12M15 6v12", reset: "M4 5v5h5M4.6 10A8 8 0 1 1 4 13.2",
    code: "M9 7l-5 5 5 5M15 7l5 5-5 5", info: "M12 11v6M12 7.6v.1M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z",
    close: "M6 6l12 12M18 6L6 18", down: "M7 10l5 5 5-5", up: "M7 14l5-5 5 5", left: "M14 7l-5 5 5 5", right: "M10 7l5 5-5 5",
    wide: "M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5", narrow: "M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5",
    sliders: "M4 8h9M17 8h3M4 16h3M11 16h9M15 8m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M9 16m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
    dice: "M5 5h14v14H5zM9 9v.1M15 15v.1M15 9v.1M9 15v.1", step: "M7 6l8 6-8 6zM18 6v12", table: "M4 5h16v14H4zM4 10h16M10 10v9",
    check: "M5 12.5l4.5 4.5L19 7.5", bulb: "M9.5 18h5M10.5 21h3M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z",
    spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM18.5 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z",
    aside: "M4 5h16v14H4zM14.5 5v14", below: "M4 5h16v14H4zM4 13.5h16",
    prev: "M17 6l-8 6 8 6zM6.5 6v12", next: "M7 6l8 6-8 6zM17.5 6v12",
    plus: "M12 6v12M6 12h12", trash: "M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"
  };
  AV.icon = function (name, size) {
    var ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
    s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", size || 18); s.setAttribute("height", size || 18);
    s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "av-ico");
    p.setAttribute("d", ICONS[name] || ""); p.setAttribute("fill", /^(play|step|prev|next)$/.test(name) ? "currentColor" : "none");
    p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", name === "pause" ? 2.4 : 1.6);
    p.setAttribute("stroke-linecap", "round"); p.setAttribute("stroke-linejoin", "round");
    s.appendChild(p);
    return s;
  };
  AV.iconButton = function (name, label, onClick) {
    var b = AV.el("button", "av-ib");
    b.type = "button"; b.title = label; b.setAttribute("aria-label", label);
    b.appendChild(AV.icon(name));
    b.setIcon = function (n, l) { b.textContent = ""; b.appendChild(AV.icon(n)); if (l) { b.title = l; b.setAttribute("aria-label", l); } };
    if (onClick) b.addEventListener("click", onClick);
    return b;
  };

  // -- the dock: controls under a visual or beside it, folded away with one click ------------------
  // hidden; all rows shown; where the user put it ("side", "below", or null = by the visual's shape).
  // All three are remembered for the visuals that follow.
  var folded = false, unfolded = false, placed = null;
  AV.dock = function (body, opts) {
    opts = opts || {};
    body.classList.add("av-has-ctl");
    var dock = AV.el("div", "av-dock"), bar = AV.el("div", "av-dock-bar"), wrap = AV.el("div", "av-dock-wrap"), grid = AV.el("div", "av-ctl");
    var fold = AV.el("button", "av-fold"), more = AV.el("button", "av-fold av-more"), put = AV.el("button", "av-fold av-put");
    fold.type = more.type = put.type = "button";
    more.hidden = true;
    bar.appendChild(fold); bar.appendChild(more); bar.appendChild(put);
    wrap.appendChild(grid);
    dock.appendChild(bar); dock.appendChild(wrap);
    body.appendChild(dock);
    var open = true, all = unfolded, anim = null, side = false, WIDE = 284;
    function measure() { body.style.setProperty("--ctl", (side ? 0 : dock.offsetHeight) + "px"); }
    /* Beside the visual when the space is wide and low, so the visual keeps its height; under it otherwise. */
    function beside() {
      var w = body.clientWidth, h = body.clientHeight;
      if (opts.side === false || w < 640 || h < 260) return false;
      return placed ? placed === "side" : w >= 860 && w / h >= (opts.wide ? 2.1 : 1.6);
    }
    function width(px) { body.style.setProperty("--ctlw", px + "px"); }
    function place() {
      var now = beside();
      if (now === side) return false;
      side = now;
      body.classList.toggle("av-ctl-side", side);
      dock.classList.toggle("side", side);
      wrap.style.height = side ? "" : wrap.style.height;
      width(side && open ? WIDE : 0);
      Array.prototype.forEach.call(grid.children, function (k) { k.classList.remove("under"); });
      show();
      return true;
    }
    /* The height the controls should have now: whole rows, up to about a quarter of the visual unless the
       user asked for all of them. Rows below that wait behind "N more". */
    function goal() {
      var top = grid.getBoundingClientRect().top, rows = [], cells = [];
      Array.prototype.forEach.call(grid.children, function (k) {
        if (k.hidden) return;
        var y = Math.round(k.getBoundingClientRect().bottom - top);
        cells.push([k, y]);
        if (rows.indexOf(y) < 0) rows.push(y);
      });
      rows.sort(function (a, b) { return a - b; });
      var limit = Math.max(60, body.clientHeight * 0.27), last = rows[rows.length - 1] || 0, shown = rows[0] || 0, under = 0;
      rows.forEach(function (y) { if (y <= limit) shown = y; });
      if (all || last <= shown) shown = last;
      cells.forEach(function (c) { var out = c[1] > shown + 1; c[0].classList.toggle("under", out); if (out) under++; });
      more.hidden = !open || !(under || (all && last > limit && rows.length > 1));
      more.textContent = "";
      more.appendChild(AV.icon(under ? "up" : "down", 14));
      more.appendChild(document.createTextNode(under ? under + " " + (opts.more || "more") : opts.less || "Fewer"));
      more.setAttribute("aria-expanded", String(!under));
      return !open ? 0 : under ? shown + 6 : grid.offsetHeight;
    }
    function move(instant) {
      if (anim) anim.stop();
      if (side) {
        more.hidden = true; wrap.style.height = "";
        var a = parseFloat(body.style.getPropertyValue("--ctlw")) || 0, b = open ? WIDE : 0;
        measure();
        if (instant || a === b) { width(b); return; }
        anim = AV.tween(260, function (p) { width(a + (b - a) * p); }, function () { anim = null; });
        return;
      }
      var from = wrap.offsetHeight, to = goal();
      if (instant || from === to) { wrap.style.height = to + "px"; measure(); return; }
      anim = AV.tween(260, function (p) { wrap.style.height = (from + (to - from) * p) + "px"; measure(); }, function () { anim = null; measure(); });
    }
    function show() {
      fold.textContent = "";
      fold.appendChild(AV.icon(open ? (side ? "right" : "down") : "sliders", 16));
      if (!open) fold.appendChild(document.createTextNode(opts.label || "Controls"));
      fold.setAttribute("aria-expanded", String(open));
      fold.title = open ? "Hide the controls" : "Show the controls";
      fold.setAttribute("aria-label", fold.title);
      put.textContent = "";
      put.appendChild(AV.icon(side ? "below" : "aside", 14));
      put.title = side ? "Put the controls below" : "Put the controls beside the visual";
      put.setAttribute("aria-label", put.title);
      put.hidden = !open || opts.side === false || body.clientWidth < 640 || body.clientHeight < 260;
    }
    function set(on, instant) {
      if (open === on && !instant) return;
      open = on;
      show();
      dock.classList.toggle("shut", !on);
      move(instant);
    }
    fold.addEventListener("click", function () { set(!open); if (body.clientHeight >= 420) folded = !open; });
    more.addEventListener("click", function () { all = !all; if (body.clientHeight >= 420) unfolded = all; move(); });
    put.addEventListener("click", function () {
      placed = side ? "below" : "side";
      AV.morph(function () { if (anim) { anim.stop(); anim = null; } place(); move(true); }, body);
    });
    var watch = new ResizeObserver(function () { if (place()) move(true); else if (!anim) { show(); move(true); } });
    watch.observe(grid); watch.observe(body);
    place();
    show();
    if (folded || body.clientHeight < 300 || body.clientWidth < 300) set(false, true);
    measure();
    return {el: dock, bar: bar, grid: grid, set: set, before: function (node) { dock.insertBefore(node, bar); },
      /* Take the final size now: a renderer that builds a world to fit its canvas calls this first. */
      fit: function () { place(); move(true); }, get side() { return side; }};
  };
  /* A change of layout as one smooth picture change (the browser's own view transition), or at once where
     that is missing or motion is reduced. Only `part` changes its picture; `keep` (its row of tools) and the
     rest of the page stand still. */
  var morphing = null;
  AV.morph = function (change, part, keep) {
    if (AV.quiet() || !document.startViewTransition || document.hidden) { change(); return; }
    if (morphing) morphing();
    part = part || document.querySelector("#av-scenes");
    part.style.viewTransitionName = "av-part"; if (keep) keep.style.viewTransitionName = "av-keep";
    var clear = morphing = function () { part.style.viewTransitionName = ""; if (keep) keep.style.viewTransitionName = ""; if (morphing === clear) morphing = null; };
    try { document.startViewTransition(change).finished.then(clear, clear); } catch (e) { clear(); change(); }
  };
  /* The strip a renderer adds its controls to. */
  AV.controls = function (body) { return AV.dock(body).grid; };

  function field(bar, cls, label) {
    var f = AV.el("div", "av-f " + cls);
    if (label) f.appendChild(AV.el("span", "l", label));
    bar.appendChild(f);
    return f;
  }

  AV.slider = function (bar, o) {
    var lab = AV.el("label", "av-f av-f-slider"), head = AV.el("span"), name = AV.el("span", "l", o.label), val = AV.el("b");
    var input = document.createElement("input");
    input.type = "range"; input.min = o.min; input.max = o.max; input.step = o.step || 0.01; input.value = o.value;
    if (o.cls) input.className = o.cls;
    input.setAttribute("aria-label", o.label);
    function show() {
      var v = parseFloat(input.value), span = (o.max - o.min) || 1;
      val.textContent = (o.fmt || AV.fmt)(v) + (o.unit ? " " + o.unit : "");
      input.style.setProperty("--p", (100 * (v - o.min) / span).toFixed(2) + "%");
    }
    input.addEventListener("input", function () { show(); if (o.onInput) o.onInput(parseFloat(input.value)); });
    input.addEventListener("change", function () { if (o.onChange) o.onChange(parseFloat(input.value)); });
    // the figure is a field too: click it to type an exact value
    val.title = "Type a value";
    val.addEventListener("click", function (e) {
      e.preventDefault();
      if (val.firstElementChild) return;
      var box = document.createElement("input");
      box.type = "text"; box.inputMode = "decimal"; box.className = "av-exact"; box.value = String(parseFloat(input.value));
      val.textContent = ""; val.appendChild(box); box.focus(); box.select();
      var done = false;
      function end(ok) {
        if (done) return;
        done = true;
        var v = parseFloat(box.value.replace(",", ".").replace("\u2212", "-"));
        if (ok && isFinite(v)) {
          input.value = AV.clamp(v, o.min, o.max);
          if (o.onInput) o.onInput(parseFloat(input.value));
          if (o.onChange) o.onChange(parseFloat(input.value));
        }
        show();
      }
      box.addEventListener("keydown", function (k) { k.stopPropagation(); if (k.key === "Enter") end(true); else if (k.key === "Escape") end(false); });
      box.addEventListener("blur", function () { end(true); });
    });
    show();
    head.appendChild(name); head.appendChild(val); lab.appendChild(head); lab.appendChild(input); bar.appendChild(lab);
    input.refresh = show;
    input.limit = function (max) { o.max = max; input.max = max; if (parseFloat(input.value) > max) input.value = max; show(); };
    input.field = lab;
    return input;
  };

  /* Play / pause: a round button over the visual, top right. ``set(on)`` moves it without calling back. */
  AV.playButton = function (bar, onToggle) {
    var host = (bar.closest && bar.closest(".av-body")) || bar;
    var b = AV.iconButton("pause", "Pause");
    b.classList.add("av-play");
    b.playing = true;
    b.set = function (on) { b.playing = !!on; b.setIcon(on ? "pause" : "play", on ? "Pause" : "Play"); };
    b.addEventListener("click", function () { b.set(!b.playing); onToggle(b.playing); });
    AV.tools(host).appendChild(b);
    return b;
  };
  /* The small tools over a visual's top right corner (made once per visual). */
  AV.tools = function (body) {
    var t = body.querySelector(":scope > .av-tools");
    if (!t) { t = AV.el("div", "av-tools"); body.appendChild(t); }
    return t;
  };

  AV.segmented = function (bar, options, value, onPick, label) {
    var f = field(bar, "av-f-seg", label), seg = AV.el("div", "av-seg"), mark = AV.el("i"), buttons = [];
    var need = options.reduce(function (n, o) { return n + AV.textWidth(o[1], 12.5, 500) + 17; }, 8);
    if (need > 186) f.classList.add("wide");               // two columns of a dock under the visual
    if (need > 244) f.classList.add("wrap");               // two rows in a dock beside it
    seg.setAttribute("role", "group");
    seg.appendChild(mark);
    function move(instant) {
      var b = buttons.filter(function (x) { return x.getAttribute("aria-pressed") === "true"; })[0];
      if (!b || !b.offsetWidth) { mark.style.opacity = 0; return; }
      if (instant) mark.style.transition = "none";
      mark.style.opacity = 1;
      mark.style.width = b.offsetWidth + "px";
      mark.style.height = b.offsetHeight + "px";
      mark.style.transform = "translate(" + b.offsetLeft + "px," + b.offsetTop + "px)";
      if (instant) { void mark.offsetWidth; mark.style.transition = ""; }
    }
    options.forEach(function (o) {
      var b = AV.el("button", null, o[1]);
      b.type = "button";
      b.setAttribute("aria-pressed", String(o[0] === value));
      b.addEventListener("click", function () { seg.set(o[0]); onPick(o[0]); });
      b.key = o[0];
      buttons.push(b);
      seg.appendChild(b);
    });
    seg.set = function (v) {
      buttons.forEach(function (x) { x.setAttribute("aria-pressed", String(x.key === v)); });
      move();
    };
    f.appendChild(seg);
    new ResizeObserver(function () { move(true); }).observe(seg);
    seg.field = f;
    return seg;
  };

  AV.button = function (bar, o) {
    var b = AV.el("button", "av-btn" + (o.primary ? " primary" : ""));
    b.type = "button";
    if (o.icon) b.appendChild(AV.icon(o.icon, 16));
    b.appendChild(AV.el("span", null, o.label));
    b.setLabel = function (t) { b.lastChild.textContent = t; };
    b.addEventListener("click", function () { o.onClick(b); });
    var f = o.bare ? bar : field(bar, "av-f-btn");
    f.appendChild(b);
    b.field = f;
    return b;
  };

  AV.toggle = function (bar, o) {
    var f = field(bar, "av-f-toggle", o.label), b = AV.el("button", "av-switch");
    b.type = "button";
    b.setAttribute("role", "switch");
    b.setAttribute("aria-label", o.label);
    b.appendChild(AV.el("i"));
    b.set = function (on) { b.on = !!on; b.setAttribute("aria-checked", String(!!on)); };
    b.set(o.value);
    function flip() { b.set(!b.on); o.onChange(b.on); }
    f.addEventListener("click", function (e) { e.preventDefault(); flip(); });
    f.appendChild(b);
    b.field = f;
    return b;
  };

  // -- drop-down: a button with the choice, a list that opens beside it ----------------------------
  var menu = null;
  AV.menu = {
    close: function () { if (menu) { var m = menu; menu = null; m.close(); } },
    open: function () { return !!menu; }
  };
  AV.select = function (bar, o) {
    var f = field(bar, "av-f-select", o.label), b = AV.el("button", "av-select"), t = AV.el("span");
    b.type = "button";
    b.setAttribute("aria-haspopup", "listbox"); b.setAttribute("aria-expanded", "false");
    b.setAttribute("aria-label", o.label || "Choose");
    b.setAttribute("data-keys", "1");
    b.appendChild(t); b.appendChild(AV.icon("down", 16));
    f.appendChild(b);
    b.value = o.value;
    function text(v) {
      for (var i = 0; i < o.options.length; i++) if (o.options[i][0] === v) return o.options[i][1];
      return o.placeholder || "Choose";
    }
    b.set = function (v) { b.value = v; t.textContent = text(v); };
    b.set(o.value);
    function pick(v) { AV.menu.close(); b.focus(); if (v !== b.value || o.again) { b.set(v); o.onChange(v); } }
    function show() {
      AV.menu.close();
      var list = AV.el("div", "av-menu"), rows = [], at = 0;
      list.setAttribute("role", "listbox");
      o.options.forEach(function (op, i) {
        var r = AV.el("button", "av-opt");
        r.type = "button";
        r.setAttribute("role", "option");
        r.setAttribute("aria-selected", String(op[0] === b.value));
        r.appendChild(AV.el("span", null, op[1]));
        if (op[0] === b.value) { at = i; r.appendChild(AV.icon("check", 15)); }
        r.addEventListener("click", function () { pick(op[0]); });
        r.addEventListener("pointerenter", function () { mark(i); });
        rows.push(r);
        list.appendChild(r);
      });
      function mark(i) {
        at = (i + rows.length) % rows.length;
        rows.forEach(function (r, k) { r.classList.toggle("on", k === at); });
      }
      document.body.appendChild(list);
      var r = b.getBoundingClientRect(), H = window.innerHeight, W = window.innerWidth;
      var below = H - r.bottom - 16, above = r.top - 16, up = below < Math.min(280, list.scrollHeight) && above > below;
      list.style.minWidth = Math.max(150, r.width) + "px";
      list.style.maxHeight = Math.max(120, Math.min(340, up ? above : below)) + "px";
      list.style.left = Math.max(8, Math.min(r.left, W - list.offsetWidth - 8)) + "px";
      if (up) list.style.bottom = (H - r.top + 6) + "px"; else list.style.top = (r.bottom + 6) + "px";
      list.style.transformOrigin = up ? "bottom" : "top";
      mark(at);
      if (rows[at]) rows[at].scrollIntoView({block: "nearest"});
      b.setAttribute("aria-expanded", "true");
      function outside(e) { if (!list.contains(e.target) && !b.contains(e.target)) AV.menu.close(); }
      function key(e) {
        if (["ArrowDown", "ArrowUp", "Enter", "Home", "End", "Tab"].indexOf(e.key) < 0) return;
        e.preventDefault(); e.stopPropagation();
        if (e.key === "ArrowDown") mark(at + 1); else if (e.key === "ArrowUp") mark(at - 1);
        else if (e.key === "Home") mark(0); else if (e.key === "End") mark(rows.length - 1);
        else if (e.key === "Tab") AV.menu.close();
        else pick(o.options[at][0]);
        if (rows[at]) rows[at].scrollIntoView({block: "nearest"});
      }
      window.addEventListener("pointerdown", outside, true);
      window.addEventListener("keydown", key, true);
      menu = {close: function () {
        window.removeEventListener("pointerdown", outside, true);
        window.removeEventListener("keydown", key, true);
        b.setAttribute("aria-expanded", "false");
        if (list.parentNode) list.parentNode.removeChild(list);
      }};
    }
    b.addEventListener("click", function () { if (b.getAttribute("aria-expanded") === "true") AV.menu.close(); else show(); });
    b.addEventListener("keydown", function (e) {
      if (!menu && (e.key === "ArrowDown" || e.key === "ArrowUp")) { e.preventDefault(); e.stopPropagation(); show(); }
    });
    b.field = f;
    return b;
  };

  /* A formula the user can type. It is read by AV.expr (never evaluated as code); a formula that does not
     parse is marked and the last good one stays in use. */
  AV.formula = function (bar, o) {
    var f = field(bar, "av-f-formula", o.label), i = document.createElement("input"), note = AV.el("em");
    i.type = "text"; i.spellcheck = false; i.autocomplete = "off"; i.value = o.value; i.maxLength = 120;
    i.setAttribute("aria-label", o.label);
    f.appendChild(i); f.appendChild(note);
    function read() {
      try {
        var fn = AV.expr.compile(i.value, o.vars);
        f.classList.remove("bad"); note.textContent = "";
        o.onChange(i.value, fn);
      } catch (e) {
        f.classList.add("bad"); note.textContent = String(e.message || e).slice(0, 60);
      }
    }
    i.addEventListener("input", read);
    i.set = function (v) { i.value = v; f.classList.remove("bad"); note.textContent = ""; };
    i.field = f;
    return i;
  };

  // -- live figures -------------------------------------------------------------------------------
  /* A strip of live figures between two hairlines: stats([[id, label], ...]) -> set(id, text). */
  /* A live number: each digit keeps its own fixed-width cell, so the figure does not tremble as it changes. */
  function figure(el, text) {
    el.textContent = "";
    String(text).split(/(\d)/).forEach(function (s, i) { if (s) el.appendChild(i % 2 ? AV.el("i", null, s) : document.createTextNode(s)); });
    el.title = text;
  }
  AV.figures = function (parent, defs) {
    var el = AV.el("div", "av-figs"), cells = {};
    defs.forEach(function (d) {
      var c = AV.el("div"), v = AV.el("b", null, "–");
      c.appendChild(AV.el("span", null, d[1])); c.appendChild(v);
      el.appendChild(c);
      cells[d[0]] = {v: v, text: "–", box: c};
    });
    if (parent) parent.appendChild(el);
    return {el: el, set: function (id, text) {
      var c = cells[id];
      if (c && c.text !== text) { c.text = text; figure(c.v, text); }
    }, get: function (id) { return cells[id] ? cells[id].text : null; }};
  };
  /* Keys over a visual's top left corner: legend(body, [[color, label, "dot"|"line"|"dash"], ...]). */
  AV.legend = function (body, rows) {
    var el = body.querySelector(":scope > .av-legend");
    if (!el) { el = AV.el("div", "av-legend"); body.appendChild(el); }
    el.textContent = "";
    rows.forEach(function (r) {
      var s = AV.el("span"), k = AV.el("i", r[2] || "dot");
      k.style.setProperty("--c", r[0]);
      s.appendChild(k); s.appendChild(document.createTextNode(r[1]));
      el.appendChild(s);
    });
    return el;
  };

  // -- code, as text ---------------------------------------------------------------------------------
  var KEYWORDS = /^(?:and|as|async|await|break|case|catch|class|const|continue|def|default|del|do|elif|else|enum|except|export|extends|false|False|finally|fn|for|from|func|function|if|impl|import|in|interface|is|let|match|mut|new|nil|none|None|not|null|or|package|pass|pub|raise|return|self|static|struct|super|switch|this|throw|true|True|try|type|typeof|use|var|void|while|with|yield)$/;
  var TOKEN = /(\/\/.*$|#.*$|--.*$)|("(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?|`(?:[^`\\]|\\.)*`?)|(\b\d[\d_.]*(?:e[+-]?\d+)?\b)|([A-Za-z_]\w*)/g;
  function colourLine(row, text, language) {
    if (/^(?:csv|ics|xyz|markdown|md|mermaid|latex|tex|text|json)$/i.test(language || "") && !/^json$/i.test(language)) { row.appendChild(document.createTextNode(text)); return; }
    var hashComments = !/^(?:c|cpp|c\+\+|cs|csharp|java|javascript|js|json|ts|typescript|go|rust|swift|kotlin|php|css)$/i.test(language || "");
    var pos = 0, m;
    TOKEN.lastIndex = 0;
    while ((m = TOKEN.exec(text)) !== null) {
      if (m[1] && m[1][0] === "#" && !hashComments) { TOKEN.lastIndex = m.index + 1; continue; }
      if (m[1] && m[1].slice(0, 2) === "--" && !/^(?:sql|lua|haskell)$/i.test(language || "")) { TOKEN.lastIndex = m.index + 2; continue; }
      if (m.index > pos) row.appendChild(document.createTextNode(text.slice(pos, m.index)));
      var cls = m[1] ? "c" : m[2] ? "s" : m[3] ? "n" : KEYWORDS.test(m[4]) ? "k" : null;
      if (cls) row.appendChild(AV.el("span", "tk-" + cls, m[0])); else row.appendChild(document.createTextNode(m[0]));
      pos = m.index + m[0].length;
      if (m[0].length === 0) TOKEN.lastIndex++;
    }
    if (pos < text.length) row.appendChild(document.createTextNode(text.slice(pos)));
  }
  /* A listing: the lines as written, numbered and lightly coloured. Shown as text only (every piece is a
     text node); nothing in it is run, parsed as markup or opened as a link. */
  AV.listing = function (lines, language, tag) {
    var wrap = AV.el("div", "av-code"), table = AV.el("div", "av-code-lines");
    if (tag) wrap.appendChild(AV.el("div", "av-code-lang", tag));
    lines.forEach(function (line, i) {
      var row = AV.el("div", "av-code-row");
      row.appendChild(AV.el("span", "av-code-no", i + 1));
      var text = AV.el("span", "av-code-text");
      colourLine(text, line.replace(/\t/g, "    "), language);
      if (!line) text.textContent = "\u00a0";
      row.appendChild(text);
      table.appendChild(row);
    });
    wrap.appendChild(table);
    return wrap;
  };
  /* Pretty JSON that keeps short lists on one line, so a visual's data can be read. */
  AV.pretty = function (v, pad) {
    pad = pad || "";
    var one = JSON.stringify(v);
    if (v === null || typeof v !== "object" || one.length <= 78 - pad.length) return one;
    var inner = pad + "  ";
    if (Array.isArray(v)) {
      if (v.every(function (x) { return typeof x !== "object" || x === null; })) {       // many plain values: wrapped
        var rows = [], row = "";
        v.forEach(function (x, i) {
          var t = JSON.stringify(x) + (i < v.length - 1 ? ", " : "");
          if ((row + t).length > 74 - pad.length) { rows.push(inner + row.trimEnd()); row = ""; }
          row += t;
        });
        if (row) rows.push(inner + row);
        return "[\n" + rows.join("\n") + "\n" + pad + "]";
      }
      return "[\n" + v.map(function (x) { return inner + AV.pretty(x, inner); }).join(",\n") + "\n" + pad + "]";
    }
    return "{\n" + Object.keys(v).map(function (k) { return inner + JSON.stringify(k) + ": " + AV.pretty(v[k], inner); }).join(",\n") + "\n" + pad + "}";
  };
  /* A function's own source as lines, with its common indentation removed. */
  AV.sourceOf = function (fn) {
    var lines = String(fn).replace(/\r/g, "").split("\n"), cut = 1e9;
    lines.slice(1).forEach(function (l) { if (l.trim()) cut = Math.min(cut, l.length - l.trimStart().length); });
    return lines.map(function (l, i) { return i ? l.slice(Math.min(cut, l.length - l.trimStart().length)) : l; });
  };

  // -- the side panel: what this is, the code underneath, its data --------------------------------------
  var main, side, sideBody, sideTabs, buttons = {}, tab = null, tween = null, codeTab = 0;
  function listOf(items, cls) {
    var ul = AV.el("ul", cls);
    items.forEach(function (t) {
      if (typeof t !== "string") { ul.appendChild(t); return; }
      // "**A few words.** The rest": the lead is set in bold, everything stays text
      var m = /^\*\*([^*]{1,60})\*\*\s*/.exec(t), li = AV.el("li", null, m ? null : t);
      if (m) { li.appendChild(AV.el("strong", null, m[1])); li.appendChild(document.createTextNode(" " + t.slice(m[0].length))); }
      ul.appendChild(li);
    });
    return ul;
  }
  function aboutView(p) {
    var box = AV.el("div", "av-about"), about = (p.inst && p.inst.about) || {}, pt = about.lang === "pt";
    box.appendChild(AV.el("h2", null, p.spec.title));
    box.appendChild(AV.el("p", "sum", p.spec.summary));
    if (about.tex && about.tex.length) {
      var m = AV.el("div", "av-model");
      about.tex.forEach(function (t) { var d = AV.el("div"); AV.tex(t, d, true); m.appendChild(d); });
      box.appendChild(m);
    }
    if (about.how && about.how.length) { box.appendChild(AV.el("h3", null, pt ? "Como funciona" : "How it works")); box.appendChild(listOf(about.how)); }
    if (about.credits && about.credits.length) { box.appendChild(AV.el("h3", null, pt ? "Imagens" : "Pictures")); box.appendChild(listOf(about.credits)); }
    if (about.look && about.look.length) { box.appendChild(AV.el("h3", null, pt ? "O que observar" : "What to look for")); box.appendChild(listOf(about.look)); }
    var items = (p.inst && p.inst.items) || [];
    if (items.length) {
      box.appendChild(AV.el("h3", null, pt ? "Partes" : "Parts"));
      var ul = AV.el("ul", "parts");
      items.slice(0, 60).forEach(function (it) {
        var b = AV.el("button");
        b.type = "button";
        b.appendChild(AV.el("b", null, it.label));
        if (it.detail) b.appendChild(AV.el("span", null, it.detail));
        b.addEventListener("click", function () { p.pick(it.id); });
        var li = AV.el("li"); li.appendChild(b); ul.appendChild(li);
      });
      box.appendChild(ul);
    }
    if (p.spec.source) { box.appendChild(AV.el("h3", null, pt ? "Fonte" : "Source")); box.appendChild(AV.el("p", null, p.spec.source)); }
    return box;
  }
  function codeView(p) {
    var list = ((p.inst && p.inst.code) || []).slice();
    if (AV.codegen) list = AV.codegen(p.spec).concat(list);
    // last, the function of this page that draws it
    if (!list.some(function (c) { return c.name === "JavaScript"; })) list.push({name: "JavaScript", lang: "javascript", lines: AV.sourceOf(AV.renderers[p.spec.kind]), note: "The part of Arnold's own engine that draws this."});
    var box = AV.el("div", "av-codes"), seg = AV.el("div", "av-minitabs"), view = AV.el("div", "av-codebox");
    if (codeTab >= list.length) codeTab = 0;
    function show(i) {
      codeTab = i;
      Array.prototype.forEach.call(seg.children, function (b, k) { b.setAttribute("aria-pressed", String(k === i)); });
      view.textContent = "";
      var c = list[i];
      if (c.note) view.appendChild(AV.el("p", "note", c.note));
      view.appendChild(AV.listing(c.lines || String(c.text || "").split("\n"), c.lang));
    }
    list.forEach(function (c, i) {
      var b = AV.el("button", null, c.name);
      b.type = "button";
      b.addEventListener("click", function () { show(i); });
      seg.appendChild(b);
    });
    box.appendChild(seg); box.appendChild(view);
    show(codeTab);
    return box;
  }
  function dataView(p) {
    var box = AV.el("div", "av-codes"), view = AV.el("div", "av-codebox"), text = AV.pretty(p.spec), lines = text.split("\n");
    var note = lines.length > 1500 ? "The first 1500 of " + lines.length + " lines. " : "";
    view.appendChild(AV.el("p", "note", note + "This is everything the visual was given: plain data, checked before it was drawn."));
    view.appendChild(AV.listing(lines.slice(0, 1500), "json"));
    box.appendChild(view);
    return box;
  }
  var VIEWS = {about: aboutView, code: codeView, data: dataView};
  AV.side = {
    tab: function () { return tab; },
    refresh: function () {
      if (!tab) return;
      var p = AV.activePanel();
      sideBody.textContent = "";
      Array.prototype.forEach.call(sideTabs.children, function (b) { if (b.key) b.setAttribute("aria-selected", String(b.key === tab)); });
      if (!p) return;
      try { sideBody.appendChild(VIEWS[tab](p)); } catch (e) { sideBody.appendChild(AV.el("p", "note", "Nothing to show here.")); }
      sideBody.scrollTop = 0;
    },
    open: function (name) {
      var was = tab;
      tab = name;
      side.hidden = false;
      AV.side.refresh();
      Object.keys(buttons).forEach(function (k) { buttons[k].setAttribute("aria-pressed", String(k === tab)); });
      if (!was) slide(true);
    },
    close: function (instant) {
      if (!tab) return;
      tab = null;
      Object.keys(buttons).forEach(function (k) { buttons[k].setAttribute("aria-pressed", "false"); });
      slide(false, instant);
    },
    toggle: function (name) { if (tab === name) AV.side.close(); else AV.side.open(name); }
  };
  /* Wide pages make room for the panel; narrow ones show it over the visual. */
  function slide(open, instant) {
    if (tween) tween.stop();
    var w = side.offsetWidth || 380, over = main.clientWidth < 900;
    var from = parseFloat(main.style.getPropertyValue("--side")) || 0, to = open && !over ? w + 16 : 0;
    side.classList.toggle("open", open);
    side.classList.toggle("over", over);
    function end() { if (!tab) { side.hidden = true; sideBody.textContent = ""; } }
    if (instant) { main.style.setProperty("--side", to + "px"); end(); return; }
    tween = AV.tween(260, function (p) { main.style.setProperty("--side", (from + (to - from) * p).toFixed(1) + "px"); }, end);
  }

  /* The wide view: the visual alone, with nothing around it. */
  function setWide(on) {
    main.classList.toggle("av-max", on);
    buttons.wide.setIcon(on ? "narrow" : "wide", on ? "Leave the wide view" : "Wide view");
  }
  AV.escape = function () {
    if (AV.menu.open()) { AV.menu.close(); return true; }
    if (tab) { AV.side.close(); return true; }
    if (main.classList.contains("av-max")) { setWide(false); return true; }
    return false;
  };

  AV.initKit = function (root) {
    main = root;
    side = document.getElementById("av-side");
    var bar = document.getElementById("av-tools-main"), before = document.getElementById("av-reset");
    sideTabs = AV.el("div", "av-side-tabs");
    [["about", "About"], ["code", "Code"], ["data", "Data"]].forEach(function (t) {
      var b = AV.el("button", null, t[1]);
      b.type = "button"; b.key = t[0]; b.setAttribute("role", "tab");
      b.addEventListener("click", function () { AV.side.open(t[0]); });
      sideTabs.appendChild(b);
    });
    var x = AV.iconButton("close", "Close the panel", function () { AV.side.close(); });
    x.classList.add("end");
    sideTabs.appendChild(x);
    sideBody = AV.el("div", "av-side-body");
    side.appendChild(sideTabs); side.appendChild(sideBody);
    buttons.about = AV.iconButton("info", "About this visual", function () { AV.side.toggle("about"); });
    buttons.code = AV.iconButton("code", "The code underneath", function () { AV.side.toggle("code"); });
    buttons.wide = AV.iconButton("wide", "Wide view", function () { setWide(!main.classList.contains("av-max")); });
    ["about", "code", "wide"].forEach(function (k) { buttons[k].id = "av-b-" + k; bar.insertBefore(buttons[k], before); });
    buttons.about.setAttribute("aria-pressed", "false"); buttons.code.setAttribute("aria-pressed", "false");
    document.getElementById("av-reset").appendChild(AV.icon("reset"));
    document.getElementById("av-close").appendChild(AV.icon("close"));
    document.getElementById("av-prev").appendChild(AV.icon("left"));
    document.getElementById("av-next").appendChild(AV.icon("right"));
    document.getElementById("av-hprev").appendChild(AV.icon("left"));
    document.getElementById("av-hnext").appendChild(AV.icon("right"));
    document.getElementById("av-pprev").appendChild(AV.icon("left"));
    document.getElementById("av-pnext").appendChild(AV.icon("right"));
  };
})();
