/* Boolean logic (Arnold's own): a reader for formulas (the twin of arnold/visual/logic_expr.py), a circuit
 * whose signals travel gate by gate, and the truth table beside it. */
(function () {
  "use strict";
  var AV = window.AV, own = function (o) { return Object.assign(Object.create(null), o); };
  var WORDS = own({and: "and", e: "and", or: "or", ou: "or", not: "not", nao: "not", "não": "not", xor: "xor", nand: "nand", nor: "nor", xnor: "xnor", "implies": "->", iff: "<->"});
  var SIGNS = own({"&": "and", "&&": "and", "*": "and", "·": "and", "∧": "and", ".": "and", "|": "or", "||": "or", "+": "or", "∨": "or", "^": "xor", "⊕": "xor", "!": "not", "~": "not", "¬": "not", "'": "'",
                   "->": "->", "=>": "->", "→": "->", "⇒": "->", "<->": "<->", "<=>": "<->", "↔": "<->", "⇔": "<->", "(": "(", ")": ")"});
  function err(m) { throw new Error(m); }
  function tokens(text, names) {
    var s = String(text == null ? "" : text).trim(), out = [], known = Object.create(null), exact = Object.create(null);
    if (!s) err("write a formula");
    if (s.length > 200) err("the formula is too long");
    names.forEach(function (n) { known[n.toLowerCase()] = n; exact[n] = 1; });
    function put(k, v) {                                    // AB and A(B+C): written side by side means "and"
      var l = out[out.length - 1];
      if (l && (l[0] !== "op" || l[1] === ")" || l[1] === "'") && (k !== "op" || v === "(" || v === "not")) out.push(["op", "and"]);
      out.push([k, v]);
    }
    var re = /\s*(?:([^\W\d_\u0000-\u001f]|[\u00c0-\u024f])([\w\u00c0-\u024f]*)|([01])(?!\w)|(<->|<=>|->|=>|&&|\|\||[&|^!~'()*+.·∧∨⊕¬→⇒↔⇔]))/y, m;
    re.lastIndex = 0;
    while (re.lastIndex < s.length) {
      var at = re.lastIndex; m = re.exec(s);
      if (!m) { var left = s.slice(at).trim(); if (!left) break; err("unexpected " + left[0]); }
      if (m[1]) {
        var w = m[1] + m[2], low = w.toLowerCase();
        if (exact[w]) put("var", w); else if (WORDS[low] && !known[low]) put("op", WORDS[low]); else if (low === "true" || low === "false") put("const", low === "true"); else if (known[low]) put("var", known[low]);
        else if (Array.from(w).every(function (c) { return exact[c]; })) Array.from(w).forEach(function (c) { put("var", c); });
        else err("unknown name " + w.slice(0, 16));
      } else if (m[3]) put("const", m[3] === "1"); else put("op", SIGNS[m[4]]);
    }
    return out;
  }
  function parse(text, names) {
    var t = tokens(text, names), i = 0, depth = 0;
    function at() { var q = t[i]; if (!q || q[0] !== "op") return null; for (var k = 0; k < arguments.length; k++) if (q[1] === arguments[k]) return q[1]; return null; }
    function left(ops, below) { var a = below(), op; while ((op = at.apply(null, ops))) { i++; a = [op, a, below()]; } return a; }
    function iff() { return left(["<->"], implies); }
    function implies() { var a = either(); if (at("->")) { i++; return ["->", a, implies()]; } return a; }
    function either() { return left(["or", "nor"], exclusive); }
    function exclusive() { return left(["xor", "xnor"], both); }
    function both() { return left(["and", "nand"], unary); }
    function deeper(fn) { if (++depth > 30) err("the formula is too deep"); var a = fn(); depth--; return a; }
    function unary() { if (at("not")) { i++; return deeper(function () { return ["not", unary()]; }); } var a = atom(); while (at("'")) { i++; a = ["not", a]; } return a; }
    function atom() {
      var q = t[i]; if (!q) err("the formula is not finished");
      if (q[0] !== "op") { i++; return q; }
      if (q[1] === "(") { i++; var a = deeper(iff); if (!at(")")) err("the formula is not finished"); i++; return a; }
      return err("unexpected " + q[1]);
    }
    var tree = iff(); if (i < t.length) err("unexpected " + t[i][1]);
    return tree;
  }
  var DO = {and: function (a, b) { return a && b; }, or: function (a, b) { return a || b; }, xor: function (a, b) { return a !== b; }, nand: function (a, b) { return !(a && b); }, nor: function (a, b) { return !(a || b); },
            xnor: function (a, b) { return a === b; }, "->": function (a, b) { return !a || b; }, "<->": function (a, b) { return a === b; }};
  function value(n, v) { return n[0] === "var" ? !!v[n[1]] : n[0] === "const" ? n[1] : n[0] === "not" ? !value(n[1], v) : DO[n[0]](value(n[1], v), value(n[2], v)); }
  var RANK = {"<->": 1, "->": 2, or: 3, nor: 3, xor: 4, xnor: 4, and: 5, nand: 5, not: 6}, TEX = {and: "\\land", or: "\\lor", xor: "\\oplus", "->": "\\to", "<->": "\\leftrightarrow"};
  function tex(n) {
    if (n[0] === "var") return n[1].length === 1 ? n[1] : "\\mathrm{" + n[1].replace(/_/g, "\\_") + "}";
    if (n[0] === "const") return n[1] ? "1" : "0";
    // brackets where the rules need them, and around "and" inside "or", where readers do
    function wrap(x, least) { return (RANK[x[0]] || 9) < least || ((n[0] === "or" || n[0] === "xor") && (x[0] === "and" || x[0] === "xor") && x[0] !== n[0]) ? "(" + tex(x) + ")" : tex(x); }
    if (n[0] === "not") return "\\lnot " + wrap(n[1], 6);
    if (n[0] === "nand" || n[0] === "nor" || n[0] === "xnor") return "\\overline{" + tex([{nand: "and", nor: "or", xnor: "xor"}[n[0]], n[1], n[2]]) + "}";
    var r = RANK[n[0]]; return wrap(n[1], r + (n[0] === "->" ? 0.5 : 0)) + " " + TEX[n[0]] + " " + wrap(n[2], n[0] === "<->" ? r + 0.5 : r);
  }
  AV.logic = {parse: parse, value: value, tex: tex};

  AV.semantics.logic = function (spec) {
    var names = spec.inputs.map(function (i) { return i.id; }), seen = Object.create(null);
    names.forEach(function (n) { if (seen[n.toLowerCase()]) AV.fail("logic", "repeats an input"); seen[n.toLowerCase()] = 1; });
    spec.outputs.forEach(function (o) { parse(o.formula, names); });
  };

  var LABEL = {and: "AND", or: "OR", xor: "XOR", nand: "NAND", nor: "NOR", xnor: "XNOR", "->": "→", "<->": "↔", not: "NOT"};
  /* The gate's outline around 0,0 (its output at +w/2). */
  function gate(g, kind, w, h) {
    var x = -w / 2, y = -h / 2, base = kind === "nand" ? "and" : kind === "nor" ? "or" : kind === "xnor" ? "xor" : kind, dot = /^(nand|nor|xnor|not)$/.test(kind) ? 4.5 : 0, r = w / 2 - dot * 2;
    g.beginPath();
    if (base === "and") { g.moveTo(x, y); g.lineTo(r - h / 2, y); g.arc(r - h / 2, 0, h / 2, -Math.PI / 2, Math.PI / 2); g.lineTo(x, -y); g.closePath(); }
    else if (base === "or" || base === "xor") { g.moveTo(x, y); g.quadraticCurveTo(r - w * 0.25, y, r, 0); g.quadraticCurveTo(r - w * 0.25, -y, x, -y); g.quadraticCurveTo(x + w * 0.22, 0, x, y); g.closePath(); }
    else if (base === "not") { g.moveTo(x, y); g.lineTo(r, 0); g.lineTo(x, -y); g.closePath(); }
    else g.roundRect(x, y, w, h, 8);
    return dot;
  }

  AV.renderers.logic = function (body, spec, ctx) {
    var lang = spec.lang || "en", T = function (s) { return AV.tr(s, lang); }, names = spec.inputs.map(function (i) { return i.id; }), gone = false;
    var mode = spec.view || "both", wrap = AV.el("div", "av-logic"), left = AV.el("div", "av-logic-circuit"), right = AV.el("div", "av-table av-logic-table"), c, g, pen;
    wrap.appendChild(left); wrap.appendChild(right); body.appendChild(wrap);
    c = AV.canvas(left); g = c.getContext("2d"); pen = AV.pen(g);
    var on = Object.create(null); spec.inputs.forEach(function (i) { on[i.id] = !!i.on; });

    // -- the formulas as one net: a part used twice is drawn once --
    var nodes = [], keys = Object.create(null), trees = spec.outputs.map(function (o) { return parse(o.formula, names); });
    function add(kind, from, extra) { var n = Object.assign({kind: kind, from: from, depth: from.length ? 1 + Math.max.apply(null, from.map(function (f) { return f.depth; })) : 0, i: nodes.length, x: 0, y: 0, lit: false, p: 0, due: 0}, extra); nodes.push(n); return n; }
    spec.inputs.forEach(function (i, k) { keys["v" + i.id] = add("in", [], {name: i.id, label: i.label || i.id, id: "in-" + k}); });
    function net(t) {
      if (t[0] === "var") return keys["v" + t[1]];
      if (t[0] === "const") return keys["c" + t[1]] || (keys["c" + t[1]] = add("const", [], {is: t[1]}));
      var kids = t[0] === "not" ? [net(t[1])] : [net(t[1]), net(t[2])], key = t[0] + "(" + kids.map(function (k) { return k.i; }).join(",") + ")";
      return keys[key] || (keys[key] = add(t[0], kids));
    }
    var outs = trees.map(function (t, k) { return [net(t), k]; }).map(function (q) { return add("out", [q[0]], {label: spec.outputs[q[1]].label, id: "out-" + q[1]}); });
    var deep = Math.max.apply(null, nodes.map(function (n) { return n.depth; })); outs.forEach(function (o) { o.depth = Math.max(2, deep); });
    deep = Math.max(2, deep);
    function is(n) { return n.kind === "in" ? on[n.name] : n.kind === "const" ? n.is : n.kind === "out" ? is(n.from[0]) : n.kind === "not" ? !is(n.from[0]) : DO[n.kind](is(n.from[0]), is(n.from[1])); }
    var clock = 0, dirty = true, near = null;
    /* A change runs through the net from left to right, one column after the other. */
    function settle(instant) { nodes.forEach(function (n) { var v = is(n); if (instant) { n.lit = v; n.p = v ? 1 : 0; n.next = null; } else if (v !== n.lit || n.next != null) { n.next = v; n.due = clock + n.depth * 0.17; } }); row(); dirty = true; }

    var W = 0, H = 0, gw = 62, gh = 40, cols = null;
    /* Columns by depth. A wire that skips a column gets a lane of its own there, so it never runs behind a gate;
       each column is then ordered to leave as few crossings as a few sweeps can. */
    function columns() {
      var lanes = Object.create(null), links = []; cols = [];
      for (var d = 0; d <= deep; d++) { cols.push(nodes.filter(function (n) { return n.depth === d; })); links.push([]); }
      nodes.forEach(function (n) {
        n.via = n.from.map(function (f) {
          var way = [], last = f;
          for (var d = f.depth + 1; d < n.depth; d++) {
            var key = f.i + ":" + d, q = lanes[key];
            if (!q) { q = lanes[key] = {pass: true, depth: d, from: [last], x: 0, y: 0}; cols[d].push(q); links[d - 1].push([last, q]); }
            way.push(q); last = q;
          }
          links[n.depth - 1].push([last, n]); return way;
        });
      });
      function index() { cols.forEach(function (c) { c.forEach(function (n, k) { n.o = k; }); }); }
      function crossings() { var s = 0; links.forEach(function (L) { for (var i = 0; i < L.length; i++) for (var j = i + 1; j < L.length; j++) if ((L[i][0].o - L[j][0].o) * (L[i][1].o - L[j][1].o) < 0) s++; }); return s; }
      index(); var best = null;
      for (var turn = 0; turn < 12; turn++) {
        var c = crossings(); if (!best || c < best.c) best = {c: c, order: cols.map(function (q) { return q.slice(); })};
        var up = turn % 2, from = up ? deep - 1 : 1, to = up ? 0 : deep;
        for (d = from; up ? d > to : d <= to; d += up ? -1 : 1) {
          cols[d].forEach(function (n) { var mates = links[up ? d : d - 1].filter(function (l) { return l[up ? 0 : 1] === n; }).map(function (l) { return l[up ? 1 : 0].o; }); n.w = mates.length ? mates.reduce(function (s, v) { return s + v; }, 0) / mates.length : n.o; });
          cols[d].sort(function (a, b) { return a.w - b.w || a.o - b.o; }); cols[d].forEach(function (n, k) { n.o = k; });
        }
      }
      cols = best.order; index();
    }
    function place() {
      if (!cols) columns();
      c.fit(); W = c.cssW; H = c.cssH;
      var label = Math.min(150, Math.max.apply(null, spec.inputs.map(function (i) { return AV.textWidth(i.label || i.id, 13.5, 500); })) + 66), end = Math.min(150, Math.max.apply(null, spec.outputs.map(function (o) { return AV.textWidth(o.label, 13.5, 600); })) + 48);
      var gap = (W - label - end - 24) / deep, most = Math.max.apply(null, cols.map(function (q) { return q.length; }));
      gw = AV.clamp(gap * 0.52, 30, 72); gh = AV.clamp(Math.min(gw * 0.66, H / (most * 1.6)), 18, 48);
      cols.forEach(function (q, d) {
        var step = Math.min(H / q.length, 104), top = (H - step * q.length) / 2;
        q.forEach(function (n, k) {
          n.y = d ? n.from.reduce(function (s, f, i) { var w = n.via && n.via[i].length ? n.via[i][n.via[i].length - 1] : f; return s + w.y; }, 0) / n.from.length : top + step * (k + 0.5);
          n.x = n.kind === "in" || n.kind === "const" ? label : n.kind === "out" ? W - end : label + gap * d;
        });
        if (d) for (var pass = 0; pass < 60; pass++) {                    // keep the order, open the gaps
          for (var k = 1; k < q.length; k++) { var least = Math.min(gh * (q[k].pass || q[k - 1].pass ? 1.25 : 1.75), (H - 20) / q.length), over = q[k - 1].y + least - q[k].y; if (over > 0.1) { q[k - 1].y -= over / 2; q[k].y += over / 2; } }
          q.forEach(function (n) { n.y = AV.clamp(n.y, gh / 2 + 8, H - gh / 2 - 8); });
        }
      });
      // the two legs of a gate take the wires in the order they arrive (for gates where the order means nothing)
      nodes.forEach(function (n) { var y = n.from.map(function (f, i) { return n.via[i].length ? n.via[i][n.via[i].length - 1].y : f.y; }); n.leg = n.kind !== "->" && y.length === 2 && y[0] > y[1] ? [1, 0] : [0, 1]; });
      dirty = true;
    }
    var ON = "#5ee0c4", OFF = "#3b4753";
    function wire(a, b, k, of) {
      var x0 = a.x + (a.kind === "in" || a.kind === "const" ? 12 : gw / 2), x1 = b.x - (b.kind === "out" ? 13 : gw / 2) + (/or|xor|nor/.test(b.kind) ? gw * 0.08 : 0), y1 = b.y + (of > 1 ? (b.leg[k] - 0.5) * gh * 0.5 : 0), long = 0;
      function path() {
        var x = x0, y = a.y; long = 0; g.beginPath(); g.moveTo(x, y);
        function to(X, Y) { var m = Math.max(14, (X - x) * 0.5); g.bezierCurveTo(x + m, y, X - m, Y, X, Y); long += Math.hypot(X - x, Y - y) * 1.2; x = X; y = Y; }
        b.via[k].forEach(function (q) { to(q.x - gw / 2, q.y); g.lineTo(q.x + gw / 2, q.y); x = q.x + gw / 2; long += gw; });
        to(x1, y1);
      }
      path(); pen.ink(OFF, 2);
      if (a.p <= 0.01) return;
      path(); g.setLineDash([long * a.p, long * 2]); g.strokeStyle = ON; g.lineWidth = 2.2; g.stroke(); g.globalAlpha = 0.16; g.lineWidth = 7; g.stroke(); g.globalAlpha = 1; g.setLineDash([]);
      if (a.p >= 1 && !AV.quiet()) { path(); g.setLineDash([3, 23]); g.lineDashOffset = -clock * 46; g.strokeStyle = "#e9fffa"; g.lineWidth = 2.4; g.globalAlpha = 0.85; g.stroke(); g.setLineDash([]); g.lineDashOffset = 0; g.globalAlpha = 1; }
    }
    function lamp(n, r) { pen.dot(n.x, n.y, r, AV.mix("#1b242d", ON, n.p), n.p > 0.5 ? {glow: 2.6} : {}); pen.ring(n.x, n.y, r, AV.mix("#51606e", "#d8fff5", n.p), 1.6); }
    function draw() {
      g.setTransform(c.dpr, 0, 0, c.dpr, 0, 0); g.clearRect(0, 0, W, H);
      nodes.forEach(function (n) { n.from.forEach(function (f, k) { wire(f, n, k, n.from.length); }); });
      nodes.forEach(function (n) {
        if (n.kind === "in" || n.kind === "const") {
          lamp(n, n === near ? 12 : 11); pen.text(n.lit ? "1" : "0", n.x, n.y + 0.5, {align: "center", base: "middle", size: 12, weight: 600, halo: false, color: n.p > 0.5 ? "#06231c" : AV.INK.soft});
          if (n.label) pen.text(n.label, n.x - 22, n.y + 0.5, {align: "right", base: "middle", size: 13.5, weight: 500, color: AV.INK.text, halo: false});
        } else if (n.kind === "out") { lamp(n, 12); pen.text(n.lit ? "1" : "0", n.x, n.y + 0.5, {align: "center", base: "middle", size: 12.5, weight: 600, halo: false, color: n.p > 0.5 ? "#06231c" : AV.INK.soft}); pen.text(n.label, n.x + 23, n.y + 0.5, {base: "middle", size: 13.5, weight: 600, color: AV.INK.text, halo: false}); }
        else {
          g.save(); g.translate(n.x, n.y); var dot = gate(g, n.kind, gw, gh); g.fillStyle = AV.mix("#131b23", "#15362f", n.p); g.fill(); g.strokeStyle = AV.mix("#6d7f90", ON, n.p); g.lineWidth = 1.7; g.lineJoin = "round"; g.stroke();
          if (/xor|xnor/.test(n.kind)) { g.beginPath(); g.moveTo(-gw / 2 - 6, -gh / 2); g.quadraticCurveTo(-gw / 2 - 6 + gw * 0.22, 0, -gw / 2 - 6, gh / 2); g.stroke(); }
          if (dot) { g.beginPath(); g.arc(gw / 2 - dot, 0, dot, 0, 7); g.fill(); g.stroke(); }
          g.restore();
          if (gw > 44 || LABEL[n.kind].length < 3) pen.text(LABEL[n.kind], n.x - (dot || /or/.test(n.kind) ? 5 : 3) - (n.kind === "not" ? 5 : 0), n.y + 0.5, {align: "center", base: "middle", size: AV.clamp(gw * 0.17, 8.5, n.kind.length > 2 ? 11 : 15), weight: 600, color: AV.INK.text, halo: false});
        }
      });
    }

    // -- the truth table --
    var table = AV.el("table"), rows = [];
    (function () {
      var head = AV.el("tr"); names.forEach(function (n) { head.appendChild(AV.el("th", null, n)); });
      spec.outputs.forEach(function (o, k) { var th = AV.el("th", "out"), l = AV.el("div", null, o.label), f = AV.el("div", "f"); AV.tex(tex(trees[k]), f, false); th.appendChild(l); th.appendChild(f); head.appendChild(th); });
      var h = AV.el("thead"), b = AV.el("tbody"); h.appendChild(head); table.appendChild(h); table.appendChild(b); right.appendChild(table);
      for (var m = 0; m < 1 << names.length; m++) (function (m) {
        var v = Object.create(null), tr = AV.el("tr"); names.forEach(function (n, k) { v[n] = !!(m >> (names.length - 1 - k) & 1); tr.appendChild(AV.el("td", v[n] ? "one" : "zero", v[n] ? 1 : 0)); });
        trees.forEach(function (t) { var r = value(t, v); tr.appendChild(AV.el("td", "out " + (r ? "one" : "zero"), r ? 1 : 0)); });
        tr.style.animationDelay = Math.min(600, m * 22) + "ms";
        tr.addEventListener("click", function () { names.forEach(function (n) { on[n] = v[n]; }); settle(); });
        b.appendChild(tr); rows.push(tr);
      })(m);
    })();
    function row() { var m = names.reduce(function (s, n) { return s * 2 + (on[n] ? 1 : 0); }, 0); rows.forEach(function (r, i) { r.classList.toggle("sel", i === m); }); if (rows[m] && !ctx.quiet()) rows[m].scrollIntoView({block: "nearest"}); }

    var seg = AV.segmented(AV.tools(body), [["circuit", T("Circuit~Circuito")], ["both", T("Both~Os dois")], ["table", T("Table~Tabela")]], mode, function (v) { mode = v; AV.morph(layout, wrap, null); });
    seg.field.classList.add("bare");
    function layout() { wrap.className = "av-logic " + mode + (body.clientWidth < 640 ? " narrow" : ""); place(); }
    function at(e) { var r = c.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; return nodes.filter(function (n) { return n.kind === "in" && Math.abs(y - n.y) < 20 && x < n.x + 22; })[0] || null; }
    c.addEventListener("pointermove", function (e) { var n = at(e); if (n !== near) { near = n; c.style.cursor = n ? "pointer" : ""; dirty = true; } });
    c.addEventListener("click", function (e) { var n = at(e); if (n) { on[n.name] = !on[n.name]; settle(); ctx.select(n.id); } });
    layout(); settle(AV.quiet());
    var loop = AV.loop(function (dt) {
      if (gone || !ctx.shown() || mode === "table") return;
      clock += dt; var moving = false;
      nodes.forEach(function (n) { if (n.next != null && clock >= n.due) { n.lit = n.next; n.next = null; } if (n.next != null) moving = true; var to = n.lit ? 1 : 0; if (n.p !== to) { n.p = AV.quiet() ? to : AV.clamp(n.p + (to ? 1 : -1) * dt * 5.5, 0, 1); moving = true; } });
      if (dirty || moving || (!AV.quiet() && nodes.some(function (n) { return n.p >= 1; }))) { dirty = false; draw(); }
    });
    return {
      items: spec.inputs.map(function (x, i) { return {id: "in-" + i, label: x.label || x.id, detail: T("Input ~Entrada ") + x.id}; }).concat(spec.outputs.map(function (x, i) { return {id: "out-" + i, label: x.label, detail: x.formula}; })),
      hint: T("Click an input to switch it, or a row of the table.~Clique em uma entrada para mudá-la, ou em uma linha da tabela."), ready: Promise.resolve(),
      about: {lang: lang, tex: spec.outputs.map(function (o, k) { return "\\text{" + o.label.replace(/[\\{}$%#&_^~]/g, " ") + "}=" + tex(trees[k]); }), how: [T("Each gate waits for the signals on its left; a change runs through the circuit one column at a time.~Cada porta espera os sinais à esquerda; uma mudança atravessa o circuito coluna por coluna.")]},
      focus: function (id) { var n = nodes.filter(function (x) { return x.id === id; })[0]; near = n || null; dirty = true; },
      reset: function () { spec.inputs.forEach(function (i) { on[i.id] = !!i.on; }); near = null; settle(); },
      resize: layout, snapshot: function () { return {inputs: Object.assign({}, on)}; }, dispose: function () { gone = true; loop.stop(); }
    };
  };
})();
