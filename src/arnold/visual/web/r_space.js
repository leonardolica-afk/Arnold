/* Scenes written as formulas (Arnold's own): curves, surfaces, balls, rods, arrows and currents whose positions are
 * formulas of the sliders, of time and of quantities that change by rules of their own. A model writes the data, in the
 * grammar of expr.js; this file turns it into the objects of space.js. Nothing in it runs as code.
 *
 * Names a formula may use: every parameter and state id, t (seconds), pi, e, tau, and
 *   curve: s   surface: u, v   ball, rod, arrow: i (0, 1, 2...) and n (how many)   flow, field: x, y, z (the place). */
(function () {
  "use strict";
  var AV = window.AV;
  var OWN = {curve: ["s"], surface: ["u", "v"], ball: ["i", "n"], rod: ["i", "n"], arrow: ["i", "n"], flow: ["x", "y", "z"], field: ["x", "y", "z"]};
  var NEED = {curve: ["x", "y"], surface: ["x", "y", "z"], ball: ["x", "y"], rod: ["x", "y", "x2", "y2"], arrow: ["x", "y", "x2", "y2"], flow: ["dx", "dy"], field: ["dx", "dy"]};
  var PARTS = ["x", "y", "z", "x2", "y2", "z2", "dx", "dy", "dz", "size", "shade", "count", "from", "to", "from2", "to2"];
  AV.SPACE_COLOURS = {white: "#f1f4f7", grey: "#8b98a5", blue: "#5cb2ff", cyan: "#65d8e7", teal: "#3fd6b4", green: "#7fdc74", amber: "#ffc046", orange: "#ff8f4f", red: "#ff6f6f", rose: "#ff7fae", violet: "#a58bff", indigo: "#6f8bff"};
  function idOf(x) { return x.id; }
  /* The names a formula of this object may use, in the order its values are laid out. */
  function order(spec) { return (spec.parameters || []).map(idOf).concat("t", (spec.state || []).map(idOf)); }
  function scope(spec, type) {
    var all = order(spec), own = OWN[type] || [];
    // the place of a flow or a field hides a state quantity of the same name
    return all.map(function (n) { return own.indexOf(n) >= 0 ? "" : n; }).concat(own);
  }
  AV.semantics.space = function (spec) {
    var seen = Object.create(null), names = order(spec);
    (spec.parameters || []).concat(spec.state || []).forEach(function (r) { if (seen[r.id]) AV.fail("space", "repeats a name"); seen[r.id] = 1; });
    (spec.parameters || []).forEach(function (p) {
      if (p.choices ? !(p.value >= 0 && p.value < p.choices.length && p.value % 1 === 0) : !(p.min < p.max) || p.value < p.min || p.value > p.max) AV.fail("space", "has a control that does not contain its value");
    });
    (spec.state || []).forEach(function (q) { AV.expr.compile(q.start, names); AV.expr.compile(q.rate, names); });
    var ids = Object.create(null);
    spec.objects.forEach(function (o) {
      if (ids[o.id]) AV.fail("space", "repeats an object"); ids[o.id] = 1;
      NEED[o.type].forEach(function (k) { if (!(k in o)) AV.fail(o.id, "needs " + k); });
      PARTS.forEach(function (k) { if (k in o) AV.expr.compile(o[k], scope(spec, k === "count" || /^(?:from|to)2?$/.test(k) ? "" : o.type)); });
      if (spec.view === "flat" && o.type === "surface") AV.fail(o.id, "needs a scene in 3D");
    });
    (spec.figures || []).forEach(function (f) { AV.expr.compile(f.formula, names); });
    (spec.presets || []).forEach(function (p) { Object.keys(p.set).forEach(function (k) { if (!(spec.parameters || []).some(function (q) { return q.id === k; })) AV.fail("space", "has a preset for a control it does not have"); }); });
  };

  function engine(L, spec) {
    var P = spec.parameters || [], Q = spec.state || [], flat = spec.view === "flat", np = P.length, S = null, one = spec.objects.reduce(function (m, o) { return Math.max(m, o.type === "ball" && o.trail || 0); }, 0);
    /* One formula as a function: the row of values is shared, so a point costs three calls and no memory. */
    var row = new Float64Array(np + 1 + Q.length + 3), base = np + 1 + Q.length, animated = {t: 1};
    Q.forEach(function (q) { animated[q.id] = 1; });
    function load() { for (var i = 0; i < np; i++) row[i] = +L.p["p_" + P[i].id]; row[np] = S ? S.t : 0; if (S && S.y) for (i = 0; i < Q.length; i++) row[np + 1 + i] = S.y[i]; }
    function read(src, type) { return src == null ? null : AV.expr.compile(src, scope(spec, type)); }
    function alive(o) { return PARTS.some(function (k) { return k in o && Object.keys(animated).some(function (n) { return (OWN[o.type].indexOf(n) < 0) && AV.expr.uses(AV.expr.parse(o[k], scope(spec, o.type)), n); }); }); }
    var col = AV.SPACE_COLOURS, auto = ["blue", "amber", "teal", "rose", "violet", "orange", "green", "cyan"], moves = Q.length > 0;
    var objects = spec.objects.map(function (o, i) {
      var f = {}, live = alive(o), type = o.type;
      moves = moves || live || type === "flow" || !!o.trace;
      ["x", "y", "z", "x2", "y2", "z2", "dx", "dy", "dz", "size", "shade"].forEach(function (k) { f[k] = read(o[k], type); });
      ["count", "from", "to", "from2", "to2"].forEach(function (k) { f[k] = read(o[k], ""); });
      function v(fn, other) { return fn ? fn.of(row) : other; }
      function setup(fn, other) { return function () { load(); return v(fn, other); }; }
      function count() { load(); return AV.clamp(Math.round(v(f.count, 1)), 0, type === "flow" ? 900 : 600); }
      var n = 1, out = {id: o.id, type: type, label: o.label, name: o.name ? o.label : null, color: col[o.color] || col[auto[i % auto.length]], color2: o.color2 ? col[o.color2] : null, moves: live, trail: o.trail};
      if (type === "curve") {
        out.from = setup(f.from, 0); out.to = setup(f.to, 2 * Math.PI); out.thick = o.thick || (flat ? 0.05 : 0.07); out.trace = !!o.trace; out.loop = o.color2 ? true : false;
        out.before = load;
        out.at = function (s, r) { row[base] = s; r[0] = f.x.of(row); r[1] = f.y.of(row); r[2] = v(f.z, 0); };
      } else if (type === "surface") {
        var range = [0, 0, 0, 0];
        out.nu = 108; out.nv = 72; out.opacity = o.opacity; out.wire = function () { return L.p.mesh !== false; };
        out.range = function () { load(); range[0] = v(f.from, 0); range[1] = v(f.to, 2 * Math.PI); range[2] = v(f.from2, 0); range[3] = v(f.to2, 2 * Math.PI); return range; };
        out.at = function (a, b, r) { row[base] = a; row[base + 1] = b; r[0] = f.x.of(row); r[1] = f.y.of(row); r[2] = f.z.of(row); };
        if (f.shade) out.shade = function (a, b) { row[base] = a; row[base + 1] = b; return f.shade.of(row); };
        if (!o.color2) out.color2 = AV.mix(out.color, "#ffffff", 0.55);
      } else if (type === "ball" || type === "rod" || type === "arrow") {
        out.count = function () { n = count(); return n; }; out.max = f.count ? 600 : 1;
        if (type === "ball") out.at = function (i2, r) { load(); row[base] = i2; row[base + 1] = n; r[0] = f.x.of(row); r[1] = f.y.of(row); r[2] = v(f.z, 0); };
        else out.ends = function (i2, r) { load(); row[base] = i2; row[base + 1] = n; r[0] = f.x.of(row); r[1] = f.y.of(row); r[2] = v(f.z, 0); r[3] = f.x2.of(row); r[4] = f.y2.of(row); r[5] = v(f.z2, 0); };
        if (f.size) { out.sized = type === "ball"; out.size = type === "ball" ? function (i2) { row[base] = i2; row[base + 1] = n; return f.size.of(row); } : function (i2) { row[base] = i2; row[base + 1] = n; return AV.clamp(f.size.of(row), 0, 1) * 0.3; }; }
        if (f.shade) out.shade = function (i2) { row[base] = i2; row[base + 1] = n; return f.shade.of(row); };
      } else {
        out.reach = o.reach || 2; out.count = f.count ? count : function () { return flat ? 420 : 600; };
        out.push = function (x, y, z, r) { row[base] = x; row[base + 1] = y; row[base + 2] = z; r[0] = f.dx.of(row); r[1] = f.dy.of(row); r[2] = v(f.dz, 0); };
        out.before = load; if (type === "field") out.outside = false;
        if (!o.color2) out.color2 = "#ffffff";
      }
      return out;
    });
    var starts = Q.map(function (q) { return AV.expr.compile(q.start, order(spec)).of; }), rates = Q.map(function (q) { return AV.expr.compile(q.rate, order(spec)).of; });
    var figs = (spec.figures || []).map(function (f) { return AV.expr.compile(f.formula, order(spec)).of; });
    var firsts = Object.create(null);
    P.forEach(function (p) { Q.forEach(function (q) { if (AV.expr.uses(AV.expr.parse(q.start, order(spec)), p.id)) firsts["p_" + p.id] = 1; }); });
    var o = {objects: objects, flat: flat, floor: spec.floor !== false && !flat, box: !!spec.box, speed: function () { return L.p.speed == null ? 1 : L.p.speed; }, lead: one ? AV.clamp(one / 110, 3, 14) : 0};
    if (Q.length) o.state = {y: function () { load(); return starts.map(function (f) { var v = f(row); return isFinite(v) ? v : 0; }); }, pace: function () { return spec.pace || 1; },
      rate: function (t, y, d) { for (var i = 0; i < Q.length; i++) row[np + 1 + i] = y[i]; row[np] = t; for (i = 0; i < Q.length; i++) d[i] = rates[i](row); }};
    load();
    S = AV.space(L, o);
    if (objects.some(function (q) { return q.type === "flow"; })) S.before = load;
    var draw = S.draw;
    S.draw = function (dt, t) {
      load();
      draw(dt, t);
      load();
      figs.forEach(function (f, i) { var d = spec.figures[i], v = f(row); L.stat("f" + i, !isFinite(v) ? "–" : (d.digits != null ? AV.fixed(v, d.digits) : AV.fmt(v)) + (d.unit ? " " + d.unit : "")); });
    };
    S.change = function (id) {
      if (id === "spin") { S.spin(L.p.spin ? 0.16 : 0); return; }
      if (id === "speed") return;
      load();
      if (id === "preset" || firsts[id]) S.restart(); else S.stale();
    };
    S.press = function () { load(); S.restart(); };
    if (!flat) S.spin(L.p.spin && !AV.quiet() ? 0.16 : 0);
    S.moves = moves;
    return S;
  }

  /* Does anything move by itself? Without that there is nothing to play. */
  function lively(spec) {
    if ((spec.state || []).length) return true;
    return spec.objects.some(function (o) { return o.type === "flow" || o.trace || PARTS.some(function (k) { return k in o && AV.expr.uses(AV.expr.parse(o[k], scope(spec, k === "count" || /^(?:from|to)2?$/.test(k) ? "" : o.type)), "t"); }); });
  }
  function nice(v) { var m = Math.pow(10, Math.floor(Math.log10(v))), f = v / m; return +((f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * m).toPrecision(3); }

  // -- the same scene as Python ----------------------------------------------------------------------------------
  var KEEP = /^(?:as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|import|in|is|nonlocal|pass|raise|return|try|while|with|yield|None|True|False|np|plt|ax|sol|f|y0)$/;
  function py(id) { return id === "lambda" ? "lam" : KEEP.test(id) ? id + "_" : id; }
  function safe(tree) { return tree.map(function (x, i) { return Array.isArray(x) ? safe(x) : i === 1 && tree[0] === "var" ? py(x) : x; }); }
  function listing(spec) {
    var P = spec.parameters || [], Q = spec.state || [], flat = spec.view === "flat", out = ["import numpy as np"], names = order(spec);
    function text(src, type) { return AV.expr.python(safe(AV.expr.parse(src, scope(spec, type)))); }
    if (Q.length) out.push("from scipy.integrate import solve_ivp");
    out.push("import matplotlib.pyplot as plt", "");
    P.forEach(function (p) { out.push(py(p.id) + " = {{p_" + p.id + "}}  # " + p.label + (p.unit ? " (" + p.unit + ")" : "")); });
    out.push("t = 0", "");
    if (Q.length) out = out.concat(["def f(t, y0):", "    " + Q.map(function (q) { return py(q.id); }).join(", ") + (Q.length === 1 ? ", = y0" : " = y0"), "    return ["], Q.map(function (q) { return "        " + text(q.rate, "") + ",  # " + py(q.id) + "'"; }), ["    ]", "", "t = np.linspace(0, " + 20 * (spec.pace || 1) + ", 6000)", "start = [" + Q.map(function (q) { return text(q.start, ""); }).join(", ") + "]",
      Q.map(function (q) { return py(q.id); }).join(", ") + (Q.length === 1 ? ", " : "") + " = solve_ivp(f, (0, t[-1]), start, t_eval=t, rtol=1e-6).y", ""]);
    out.push(flat ? "ax = plt.figure().add_subplot(aspect=\"equal\")" : "ax = plt.figure().add_subplot(projection=\"3d\")");
    spec.objects.forEach(function (o) {
      var T = function (k, d) { return k in o ? text(o[k], o.type) : d; }, R = function (k, d) { return k in o ? text(o[k], "") : d; }, name = ", label=" + JSON.stringify(o.label), z = flat ? "" : ", " + T("z", "0") + " + 0 * s";
      out.push("");
      if (o.type === "curve") out.push("s = np.linspace(" + R("from", "0") + ", " + R("to", "2 * np.pi") + ", 1200)", "ax.plot(" + T("x") + " + 0 * s, " + T("y") + " + 0 * s" + z + name + ")");
      else if (o.type === "surface") out.push("u, v = np.meshgrid(np.linspace(" + R("from", "0") + ", " + R("to", "2 * np.pi") + ", 120),", "                   np.linspace(" + R("from2", "0") + ", " + R("to2", "2 * np.pi") + ", 80))", "ax.plot_surface(" + ["x", "y", "z"].map(function (k) { return T(k) + " + 0 * u"; }).join(", ") + (o.opacity ? ", alpha=" + o.opacity : "") + ")");
      else if (o.type === "flow" || o.type === "field") {
        var r = o.reach || 2;
        out.push(flat ? "x, y = np.meshgrid(*[np.linspace(-" + r + ", " + r + ", 15)] * 2)" : "x, y, z = np.meshgrid(*[np.linspace(-" + r + ", " + r + ", 6)] * 3)", "ax.quiver(x, y, " + (flat ? "" : "z, ") + T("dx") + " + 0 * x, " + T("dy") + " + 0 * x" + (flat ? "" : ", " + T("dz", "0") + " + 0 * x, length=0.3") + ")");
      } else {
        var moving = Q.length && !("count" in o);
        if (!moving) out.push("n = int(" + R("count", "1") + ")", "i = np.arange(n)");
        var w = moving ? " + 0 * t" : " + 0 * i", zz = flat ? "" : ", " + T("z", "0") + w;
        if (o.type === "ball") out.push((moving ? "ax.plot(" : "ax.scatter(") + T("x") + w + ", " + T("y") + w + zz + name + ")");
        else out.push("ends = [" + ["x", "x2", "y", "y2"].concat(flat ? [] : ["z", "z2"]).map(function (k) { return "(" + T(k, "0") + w + ")[-1:]"; }).join(", ") + "]", "ax.plot(ends[0:2], ends[2:4]" + (flat ? "" : ", ends[4:6]") + ", lw=2)");
      }
    });
    out.push("", "plt.show()");
    return out;
  }

  AV.renderers.space = function (body, spec, ctx) {
    var P = spec.parameters || [], Q = spec.state || [], lang = spec.lang || "en", flat = spec.view === "flat", names = order(spec), live = lively(spec), controls = [];
    P.forEach(function (p) {
      if (p.choices) controls.push({id: "p_" + p.id, t: p.choices.length > 3 ? "select" : "seg", label: p.label, value: p.value, options: p.choices.map(function (c, i) { return [i, c]; })});
      else { var step = p.step || nice((p.max - p.min) / 200); if (p.step == null && p.max - p.min >= 4 && [p.min, p.max, p.value].every(function (v) { return v % 1 === 0; }) && p.max - p.min <= 24) step = 1; controls.push({id: "p_" + p.id, t: "slider", label: p.label, min: p.min, max: p.max, step: step, value: p.value, unit: p.unit || ""}); }
    });
    if (live) controls.push({id: "speed", t: "slider", label: P.some(function (p) { return /^(?:speed|velocidade)$/i.test(p.label); }) ? "Playback~Ritmo" : "Speed~Velocidade", min: 0, max: 3, step: 0.05, value: 1, unit: "×"});
    if (spec.objects.some(function (o) { return o.type === "surface"; })) controls.push({id: "mesh", t: "toggle", label: "Mesh lines~Linhas da malha", value: spec.objects.some(function (o) { return o.wire; })});
    if (!flat) controls.push({id: "spin", t: "toggle", label: "Turn slowly~Girar devagar", value: spec.spin !== false});
    if (Q.length) controls.push({id: "again", t: "button", label: "Start again~Recomeçar", icon: "reset"});
    var firstOf = {curve: "x", surface: "z", ball: "x", rod: "x", arrow: "x2", flow: "dx", field: "dx"}, tex = [];
    Q.forEach(function (q) { tex.push("\\frac{d" + AV.expr.texName(q.id) + "}{dt} = " + AV.expr.tex(q.rate, names)); });
    spec.objects.forEach(function (o) {
      if (tex.length > 7) return;
      var keys = o.type === "flow" || o.type === "field" ? ["dx", "dy", "dz"] : ["x", "y", "z"];
      if (o.type === "surface" && o.x === "u" && o.y === "v") keys = ["z"];
      if (o.type === "ball" && Q.length && keys.every(function (k) { return !(k in o) || /^\w+$/.test(o[k]); })) return;
      keys.forEach(function (k) { if (k in o && o[k] !== "0") tex.push({dx: "\\dot x", dy: "\\dot y", dz: "\\dot z"}[k] ? {dx: "\\dot x", dy: "\\dot y", dz: "\\dot z"}[k] + " = " + AV.expr.tex(o[k], scope(spec, o.type)) : k + " = " + AV.expr.tex(o[k], scope(spec, o.type))); });
    });
    var rows = spec.objects.filter(function (o) { return !o.name; }), auto = ["blue", "amber", "teal", "rose", "violet", "orange", "green", "cyan"];
    var def = {id: "space", controls: controls, still: !live, stats: (spec.figures || []).map(function (f, i) { return ["f" + i, f.label]; }),
      presets: (spec.presets || []).map(function (p, i) { var set = {}; Object.keys(p.set).forEach(function (k) { set["p_" + k] = p.set[k]; }); return {id: "preset-" + i, label: p.label, set: set, glide: !Q.length}; }),
      legend: rows.length > 1 || spec.objects.length > 1 ? spec.objects.map(function (o, i) { return [AV.SPACE_COLOURS[o.color] || AV.SPACE_COLOURS[auto[i % auto.length]], o.label, o.type === "curve" || o.type === "rod" || o.type === "arrow" ? "line" : "dot"]; }) : null,
      parts: spec.objects.map(function (o) { return [o.id, o.label, o.detail || (firstOf[o.type] + " = " + o[firstOf[o.type]])]; }),
      how: spec.notes || [], look: spec.look || [], tex: tex, code: listing(spec),
      hint: flat ? "Move the controls; drag to pan, scroll to zoom.~Mexa nos controles; arraste para mover, role para aproximar." : "Drag to turn the scene, scroll to come closer, move the controls.~Arraste para girar a cena, role para aproximar, mexa nos controles."};
    if (def.presets.length) {
      var same = {id: "own", label: "As drawn~Como desenhado", set: {}};
      P.forEach(function (p) { same.set["p_" + p.id] = p.value; });
      if (!spec.presets.some(function (q) { return P.every(function (p) { return !(p.id in q.set) || q.set[p.id] === p.value; }); })) def.presets.unshift(same);
    }
    var inst = AV.runLab(body, ctx, def, function (L) { return engine(L, spec); }, {lang: lang, source: engine});
    /* Values a talk or an edit sets are named by the scene's own ids. */
    var tune = inst.tune;
    inst.tune = function (to) { var set = {}; Object.keys(to.params || {}).forEach(function (k) { set[k === "speed" || k === "spin" || k === "mesh" ? k : "p_" + k] = to.params[k]; }); tune({preset: to.preset, params: set}); };
    inst.update = function (next, asked) {
      var plain = function (q) { return JSON.stringify(Object.assign({}, q, {title: 0, summary: 0, parameters: (q.parameters || []).map(function (p) { return Object.assign({}, p, {value: 0}); })})); };
      if (plain(next) !== plain(spec)) return false;
      if (!asked) { var set = {}; (next.parameters || []).forEach(function (p) { set[p.id] = p.value; }); inst.tune({params: set}); }
      return true;
    };
    var snap = inst.snapshot;
    inst.snapshot = function () { var s = snap(); s.space = true; delete s.lab; return s; };
    return inst;
  };
})();
