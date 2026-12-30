/* Quantities that change by formulas (Arnold's own): a system of ordinary differential equations solved in the
 * page every time a slider moves (Dormand-Prince 5(4) with a step that adapts), drawn over time and as a path in
 * the plane of two of its quantities, with the field that pushes it. Quantities in different units, or of very
 * different size, get charts of their own (never two scales on one chart). The model is the spec's formulas, read
 * by AV.expr; nothing in it runs as code. */
(function () {
  "use strict";
  var AV = window.AV;
  function idOf(x) { return x.id; }
  AV.semantics.dynamics = function (spec) {
    var V = spec.variables, P = spec.parameters || [], D = spec.derived || [], seen = Object.create(null);
    V.concat(P, D).forEach(function (r) { if (seen[r.id]) AV.fail("dynamics", "repeats a name"); seen[r.id] = 1; });
    var names = V.map(idOf).concat(P.map(idOf), "t");
    V.forEach(function (v) { AV.expr.compile(v.rate, names); });
    D.forEach(function (d) { AV.expr.compile(d.formula, names); });
    P.forEach(function (p) { if (!(p.min < p.max) || p.value < p.min || p.value > p.max) AV.fail("dynamics", "has a slider that does not contain its value"); });
    if (spec.view === "phase" && V.length < 2) AV.fail("dynamics", "needs two quantities for a phase view");
  };

  // Dormand and Prince's coefficients: a fifth order step and, from the same seven slopes, its error.
  var A = [[], [1 / 5], [3 / 40, 9 / 40], [44 / 45, -56 / 15, 32 / 9], [19372 / 6561, -25360 / 2187, 64448 / 6561, -212 / 729],
           [9017 / 3168, -355 / 33, 46732 / 5247, 49 / 176, -5103 / 18656], [35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84]];
  var C = [0, 1 / 5, 3 / 10, 4 / 5, 8 / 9, 1, 1], E = [71 / 57600, 0, -71 / 16695, 71 / 1920, -17253 / 339200, 22 / 525, -1 / 40];
  /* Solve y' = f(t, y) from 0 to T: N + 1 even samples. ``end`` is where it had to stop (T when it did not). */
  function solve(f, y0, T, N) {
    var n = y0.length, t = 0, h = T / 400, most = T / 90, y = Float64Array.from(y0), z = new Float64Array(n), next = 1, tries = 0, k = [], out = [], i, j, s;
    for (s = 0; s < 7; s++) k.push(new Float64Array(n));
    for (i = 0; i < n; i++) { out.push(new Float64Array(N + 1).fill(NaN)); out[i][0] = y[i]; }
    f(0, y, k[0]);
    while (next <= N && tries++ < 14000) {
      h = Math.min(h, most, T - t + T * 1e-12);
      for (s = 1; s < 7; s++) {
        for (i = 0; i < n; i++) { var sum = 0; for (j = 0; j < s; j++) sum += A[s][j] * k[j][i]; z[i] = y[i] + h * sum; }
        f(t + C[s] * h, z, k[s]);
      }
      var err = 0;                                     // after the last stage z is the new state
      for (i = 0; i < n; i++) { var e = 0; for (j = 0; j < 7; j++) e += E[j] * k[j][i]; e *= h / (1e-9 + 1e-6 * Math.max(Math.abs(y[i]), Math.abs(z[i]), 1e-3)); err += e * e; }
      err = Math.sqrt(err / n);
      if (!(err <= 1)) { h *= isFinite(err) ? Math.max(0.2, 0.9 * Math.pow(err, -0.2)) : 0.2; if (h < T * 1e-13) break; continue; }
      while (next <= N && next * T / N <= t + h * (1 + 1e-9)) {              // samples inside this step, by a cubic
        var u = AV.clamp((next * T / N - t) / h, 0, 1), a = u * u * (3 - 2 * u), b = u * (1 - u) * (1 - u), c = u * u * (u - 1);
        for (i = 0; i < n; i++) out[i][next] = y[i] + (z[i] - y[i]) * a + h * (b * k[0][i] + c * k[6][i]);
        next++;
      }
      t += h;
      var wild = false;
      for (i = 0; i < n; i++) { y[i] = z[i]; k[0][i] = k[6][i]; if (!(Math.abs(y[i]) < 1e14)) wild = true; }
      if (wild) break;
      h *= Math.min(5, 0.9 * Math.pow(Math.max(err, 1e-9), -0.2));
    }
    return {y: out, count: next, end: next > N ? T : (next - 1) * T / N};
  }
  AV.solveOde = solve;

  function digits(span) { return AV.clamp(2 - Math.floor(Math.log10(span || 1)), 0, 4); }
  function round125(x) { return AV.nice(x); }
  function tidy(v, step) {
    if (Math.abs(v) < step * 1e-6) return "0";
    if (Math.abs(step) >= 1000 || Math.abs(v) >= 1e5) return AV.short(v);
    var d = Math.max(0, Math.min(6, -Math.floor(Math.log10(step) + 1e-9)));
    return step < 1e-4 ? AV.sci(v, 1) : v.toFixed(d).replace(/^-/, "\u2212");
  }

  /* The engine: solve, then draw. ``L`` is the lab runtime's handle, ``spec`` the visual's data. */
  function engine(L, spec) {
    var T = L.t, V = spec.variables, P = spec.parameters || [], D = spec.derived || [], n = V.length, all = V.concat(D), m = all.length, N = 1400, span = spec.duration;
    var names = V.map(idOf).concat(P.map(idOf), "t"), rate = V.map(function (v) { return AV.expr.compile(v.rate, names).of; }), extra = D.map(function (d) { return AV.expr.compile(d.formula, names).of; });
    var row = new Array(names.length).fill(0), S = null, stale = true, head = L.playing ? 0 : 1, wait = 0, mouse = null, groups = null, eased = {}, moving = false, boxes = [], plane = null, scrub = false, top = 30;
    function load(y, k, t) { for (var i = 0; i < n; i++) row[i] = y[i]; for (i = 0; i < P.length; i++) row[n + i] = L.p["p_" + P[i].id]; row[row.length - 1] = t; }
    function slopes(t, y, out) { load(y, 0, t); for (var i = 0; i < n; i++) out[i] = rate[i](row); }
    function run() {
      stale = false;
      S = solve(slopes, V.map(function (_, i) { return L.p["s_" + i]; }), span, N);
      extra.forEach(function (f) {
        var a = new Float64Array(N + 1).fill(NaN), y = new Array(n);
        for (var k = 0; k < S.count; k++) { for (var i = 0; i < n; i++) y[i] = S.y[i][k]; load(y, 0, k * span / N); var v = f(row); a[k] = isFinite(v) ? v : NaN; }
        S.y.push(a);
      });
      var use = S.end < span ? Math.max(3, Math.floor(S.count * 0.92)) : S.count;
      S.range = S.y.map(function (a) { var lo = Infinity, hi = -Infinity; for (var k = 0; k < use; k++) { if (a[k] < lo) lo = a[k]; if (a[k] > hi) hi = a[k]; } return lo <= hi ? [lo, hi] : [0, 1]; });
      if (!groups) sort();
    }
    /* One chart for the quantities that share a unit and a size. */
    function sort() {
      groups = [];
      all.forEach(function (q, i) {
        var size = Math.max(Math.abs(S.range[i][0]), Math.abs(S.range[i][1])) || 1e-9, g = groups.filter(function (x) { return x.unit === (q.unit || "") && Math.max(x.size / size, size / x.size) < 14; })[0];
        if (g) { g.list.push(i); g.size = Math.max(g.size, size); } else groups.push({unit: q.unit || "", size: size, list: [i], key: "g" + groups.length});
      });
    }
    /* The range to show, a little wider than the data and with 0 when the data comes near it; it glides. */
    function range(key, list) {
      var lo = Infinity, hi = -Infinity;
      list.forEach(function (i) { lo = Math.min(lo, S.range[i][0]); hi = Math.max(hi, S.range[i][1]); });
      if (hi - lo < 1e-9 * Math.max(1, Math.abs(hi))) { var w = Math.abs(hi) * 0.2 || 1; lo -= w; hi += w; }
      var pad = (hi - lo) * 0.07, a = lo >= 0 && lo < 0.4 * hi ? 0 : lo - pad, b = hi <= 0 && hi > 0.4 * lo ? 0 : hi + pad, r = eased[key];
      if (!r || AV.quiet()) { eased[key] = [a, b]; return eased[key]; }
      var gap = (Math.abs(r[0] - a) + Math.abs(r[1] - b)) / (b - a);
      if (gap < 0.002) { r[0] = a; r[1] = b; } else { r[0] += (a - r[0]) * 0.22; r[1] += (b - r[1]) * 0.22; moving = true; }
      return r;
    }
    function ink(i) { return AV.color(i); }
    function dim(i) { return L.sel && /^var-/.test(L.sel) && L.sel !== "var-" + i ? 0.28 : 1; }
    function sample(i, f) { var x = AV.clamp(f, 0, 1) * N, k = Math.min(N - 1, Math.floor(x)), a = S.y[i][k], b = S.y[i][k + 1]; return b === b ? a + (b - a) * (x - k) : a; }
    function path(g, X, Y, ix, iy, from, to) {
      var up = true, step = Math.max(1, Math.floor((to - from) / 1400));
      g.beginPath();
      for (var k = from; k <= to; k += step) {
        var x = ix < 0 ? X(k * span / N) : X(S.y[ix][k]), y = Y(S.y[iy][k]);
        if (!(x === x && y === y)) { up = true; continue; }
        y = AV.clamp(y, -4000, 6000);
        if (up) { g.moveTo(x, y); up = false; } else g.lineTo(x, y);
      }
    }
    /* Values over time, one group of quantities. */
    function overTime(g, b, q, last) {
      var pen = L.pen, r = range(q.key, q.list), X = function (t) { return b.l + (b.r - b.l) * t / span; }, Y = function (v) { return b.b - (b.b - b.t) * (v - r[0]) / (r[1] - r[0]); };
      var sy = round125((r[1] - r[0]) / Math.max(2, (b.b - b.t) / 46)), sx = round125(span / Math.max(2, (b.r - b.l) / 96)), v, k;
      g.lineWidth = 1;
      for (k = Math.ceil(r[0] / sy - 1e-9); k * sy <= r[1] + 1e-9 * sy; k++) {
        v = Math.round(Y(k * sy)) + 0.5; g.strokeStyle = k === 0 ? AV.INK.axis : AV.INK.grid; g.beginPath(); g.moveTo(b.l, v); g.lineTo(b.r, v); g.stroke();
        pen.text(tidy(k * sy, sy), b.l - 9, v, {size: 11.5, align: "right", base: "middle", color: AV.INK.dim, halo: false});
      }
      if (q.unit) pen.text(q.unit, b.l, b.t - 8, {size: 11.5, color: AV.INK.dim, halo: false});
      if (last) for (k = 0; k * sx <= span * 1.0001; k++) pen.text(tidy(k * sx, sx) + (spec.time_unit && (k + 1) * sx > span * 1.0001 ? " " + spec.time_unit : ""), X(k * sx), b.b + 17, {size: 11.5, align: k ? ((k + 1) * sx > span * 1.0001 && X(k * sx) > b.r - 30 ? "right" : "center") : "left", color: AV.INK.dim, halo: false});
      var at = Math.floor(head * N), hx = X(head * span);
      g.save(); g.beginPath(); g.rect(b.l - 3, b.t - 6, b.r - b.l + 9, b.b - b.t + 12); g.clip();
      q.list.forEach(function (i) {
        var o = {dash: i >= n ? [6, 5] : null, cap: i >= n ? "butt" : "round"};
        path(g, X, Y, -1, i, 0, S.count - 1); pen.ink(ink(i), 1.6, {alpha: 0.26 * dim(i), dash: o.dash});
        if (at > 0) { path(g, X, Y, -1, i, 0, Math.min(at, S.count - 1)); pen.ink(ink(i), 2.2, {alpha: dim(i), dash: o.dash, cap: o.cap}); }
      });
      if (S.end < span) { var ex = X(S.end); pen.seg(ex, b.t, ex, b.b, AV.INK.axis, 1, {dash: [3, 4]}); }
      pen.seg(hx, b.t, hx, b.b, "#ffffff", 1, {alpha: 0.16});
      q.list.forEach(function (i) { var y = Y(sample(i, head)); if (y === y) { g.globalAlpha = dim(i); pen.dot(hx, y, 4.5, ink(i), {ring: true}); g.globalAlpha = 1; } });
      g.restore();
      boxes.push({b: b, q: q, X: X, Y: Y});
    }
    /* One quantity against another, with the pushes of the model around the path. */
    function against(g, b) {
      var pen = L.pen, i = +(L.p.px || 0), j = L.p.py != null ? +L.p.py : 1, rx = range("px" + i, [i]), ry = range("py" + j, [j]);
      var X = function (v) { return b.l + (b.r - b.l) * (v - rx[0]) / (rx[1] - rx[0]); }, Y = function (v) { return b.b - (b.b - b.t) * (v - ry[0]) / (ry[1] - ry[0]); };
      var sx = round125((rx[1] - rx[0]) / Math.max(2, (b.r - b.l) / 84)), sy = round125((ry[1] - ry[0]) / Math.max(2, (b.b - b.t) / 52)), k, p;
      g.lineWidth = 1;
      for (k = Math.ceil(rx[0] / sx); k * sx <= rx[1]; k++) { p = Math.round(X(k * sx)) + 0.5; g.strokeStyle = k ? AV.INK.grid : AV.INK.axis; g.beginPath(); g.moveTo(p, b.t); g.lineTo(p, b.b); g.stroke(); pen.text(tidy(k * sx, sx), p, b.b + 17, {size: 11.5, align: "center", color: AV.INK.dim, halo: false}); }
      for (k = Math.ceil(ry[0] / sy); k * sy <= ry[1]; k++) { p = Math.round(Y(k * sy)) + 0.5; g.strokeStyle = k ? AV.INK.grid : AV.INK.axis; g.beginPath(); g.moveTo(b.l, p); g.lineTo(b.r, p); g.stroke(); pen.text(tidy(k * sy, sy), b.l - 9, p, {size: 11.5, align: "right", base: "middle", color: AV.INK.dim, halo: false}); }
      pen.text(all[j].label + (all[j].unit ? " (" + all[j].unit + ")" : ""), b.l, b.t - 9, {size: 12, color: AV.INK.soft, halo: false});
      pen.text(all[i].label + (all[i].unit ? " (" + all[i].unit + ")" : ""), b.r, b.b + 34, {size: 12, align: "right", color: AV.INK.soft, halo: false});
      var gap = 36, F = [], big = 0, y = new Array(n), out = new Array(n), now = V.map(function (_, q) { return sample(q, head); });
      for (var py = b.t + gap / 2; py < b.b; py += gap) for (var px = b.l + gap / 2; px < b.r; px += gap) {
        for (k = 0; k < n; k++) y[k] = now[k];
        y[i] = rx[0] + (px - b.l) / (b.r - b.l) * (rx[1] - rx[0]); y[j] = ry[0] + (b.b - py) / (b.b - b.t) * (ry[1] - ry[0]);
        slopes(head * span, y, out);
        var ux = out[i] * (b.r - b.l) / (rx[1] - rx[0]), uy = -out[j] * (b.b - b.t) / (ry[1] - ry[0]), l = Math.hypot(ux, uy);
        if (l > 0 && isFinite(l)) { F.push([px, py, ux / l, uy / l, l]); big = Math.max(big, l); }
      }
      F.forEach(function (q) { var s = Math.pow(q[4] / big, 0.4), r = 5 + 8 * s; pen.arrow(q[0] - q[2] * r, q[1] - q[3] * r, q[0] + q[2] * r, q[1] + q[3] * r, "#8ea6ba", 1.2, {head: 5, alpha: 0.16 + 0.34 * s}); });
      g.save(); g.beginPath(); g.rect(b.l - 6, b.t - 6, b.r - b.l + 12, b.b - b.t + 12); g.clip();
      path(g, X, Y, i, j, 0, S.count - 1); pen.ink(AV.GLOW[0], 1.4, {alpha: 0.3});
      path(g, X, Y, i, j, 0, Math.min(Math.floor(head * N), S.count - 1)); pen.ink(AV.GLOW[0], 2.2, {glow: true});
      pen.dot(X(sample(i, head)), Y(sample(j, head)), 5, "#ffffff", {glow: 4});
      g.restore();
      plane = {X: X, Y: Y, b: b, i: i, j: j, ix: function (q) { return rx[0] + (q - b.l) / (b.r - b.l) * (rx[1] - rx[0]); }, iy: function (q) { return ry[0] + (b.b - q) / (b.b - b.t) * (ry[1] - ry[0]); }};
      if (i < n && j < n) { var sxp = X(L.p["s_" + i]), syp = Y(L.p["s_" + j]); pen.grip(sxp, syp, AV.GLOW[1], L.held); if (!L.held) pen.text(T("start~início"), sxp + 13, syp - 9, {size: 12, color: AV.INK.soft}); }
    }
    /* The values under the pointer. */
    function read(g) {
      if (!mouse || scrub) return;
      var hit = boxes.filter(function (o) { return mouse[0] >= o.b.l && mouse[0] <= o.b.r && mouse[1] >= o.b.t - 8 && mouse[1] <= o.b.b + 8; })[0];
      if (!hit) return;
      var pen = L.pen, f = (mouse[0] - hit.b.l) / (hit.b.r - hit.b.l), rows = hit.q.list.map(function (i) { return [ink(i), all[i].label, AV.fmt(sample(i, f)) + (all[i].unit ? " " + all[i].unit : "")]; });
      var w = 0; rows.forEach(function (r) { w = Math.max(w, AV.textWidth(r[1], 12.5) + AV.textWidth(r[2], 12.5, 600) + 52); });
      var h = 30 + rows.length * 19, x = mouse[0] + 14 + w > L.w - 4 ? mouse[0] - 14 - w : mouse[0] + 14, y = AV.clamp(mouse[1] - h / 2, 4, L.h - h - 4);
      pen.seg(mouse[0], hit.b.t, mouse[0], hit.b.b, "#ffffff", 1, {alpha: 0.24});
      hit.q.list.forEach(function (i) { var v = hit.Y(sample(i, f)); if (v === v) pen.dot(mouse[0], v, 3.5, ink(i), {ring: true}); });
      g.beginPath(); g.roundRect(x, y, w, h, 9); g.fillStyle = "#11171ef2"; g.fill(); g.strokeStyle = "#2f3a46"; g.lineWidth = 1; g.stroke();
      pen.text(AV.fmt(f * span) + (spec.time_unit ? " " + spec.time_unit : ""), x + 12, y + 18, {size: 12, color: AV.INK.dim, halo: false});
      rows.forEach(function (r, k) { var yy = y + 37 + k * 19; pen.dot(x + 16, yy - 4, 4, r[0]); pen.text(r[1], x + 27, yy, {size: 12.5, color: AV.INK.soft, halo: false}); pen.text(r[2], x + w - 12, yy, {size: 12.5, weight: 600, align: "right", color: AV.INK.text, halo: false}); });
    }
    function inside(x, y) { return boxes.filter(function (o) { return x >= o.b.l - 6 && x <= o.b.r + 6 && y >= o.b.t - 10 && y <= o.b.b + 22; })[0]; }
    function seek(x, o) { head = AV.clamp((x - o.b.l) / (o.b.r - o.b.l), 0, 1); wait = 0; }
    L.grips = [{id: null, r: 24, at: function () { return plane && plane.i < n && plane.j < n ? [plane.X(L.p["s_" + plane.i]), plane.Y(L.p["s_" + plane.j])] : null; },
      to: function (x, y) { [[plane.i, plane.ix(x)], [plane.j, plane.iy(y)]].forEach(function (q) { var c = L.def.controls.filter(function (z) { return z.id === "s_" + q[0]; })[0]; L.set("s_" + q[0], AV.clamp(q[1], c.min, c.max), true); }); stale = true; head = 1; wait = 0; }}];
    return {
      step: function (dt) {
        if (scrub) return;
        if (L.held) return;
        if (head >= 1) { wait += dt; if (wait > 2.2) { head = 0; wait = 0; } } else head = Math.min(1, head + dt / 9);
      },
      draw: function () {
        moving = false;
        if (stale) run();
        var g = L.clear(), W = L.w, H = L.h, view = n < 2 ? "time" : L.p.view, small = W < 520, left = 52, foot = 26, gap = 30, keep;
        boxes = []; keep = plane; plane = null;
        var wide = W > 700 || (W > 520 && W / H > 1.45), tw = view === "both" && wide ? W * 0.56 : W, th = view === "both" && !wide ? H * 0.5 : H;
        if (view !== "phase") {
          var cols = groups.length > 2 && (th - top - foot) / groups.length < 92 && tw > 640 ? 2 : 1, rows = Math.ceil(groups.length / cols), cw = tw / cols, rh = (th - top - foot - (rows - 1) * gap) / rows;
          groups.forEach(function (q, k) { var c = k % cols, r = Math.floor(k / cols), t = top + r * (rh + gap); overTime(g, {l: c * cw + left, r: (c + 1) * cw - (small ? 10 : 20), t: t, b: t + rh}, q, r === rows - 1 || k + cols >= groups.length); });
        }
        if (view === "phase") against(g, {l: 56, r: W - 18, t: top + 10, b: H - 44});
        else if (view === "both") against(g, wide ? {l: tw + 56, r: W - 14, t: top + 10, b: H - 44} : {l: 56, r: W - 18, t: th + 34, b: H - 44});
        if (S.end < span) L.pen.text(T("It runs away here: the model stops at ~Daqui ela dispara: o modelo para em ") + AV.fmt(S.end) + (spec.time_unit ? " " + spec.time_unit : ""), W - 18, top + 4, {size: 12, align: "right", color: "#e8c18a"});
        read(g);
        L.stat("t", AV.fixed(head * span, digits(span)) + (spec.time_unit ? " " + spec.time_unit : ""));
        all.forEach(function (q, i) { L.stat("v" + i, AV.fixed(sample(i, head), digits(S.range[i][1] - S.range[i][0])) + (q.unit ? " " + q.unit : "")); });
      },
      change: function (id) { if (id === "view") this.resize(); if (id !== "view" && id !== "px" && id !== "py") stale = true; if (id === "preset") stale = true; },
      reset: function () { stale = true; eased = {}; head = L.playing ? 0 : 1; wait = 0; },
      resize: function () { var k = L.body.querySelector(":scope > .av-legend"); top = (k ? k.offsetHeight + 8 : 0) + (all.some(function (q) { return q.unit; }) || L.p.view !== "time" ? 26 : 16); },
      busy: function () { return moving || stale; },
      down: function (x, y) { var o = inside(x, y); if (!o) return false; scrub = true; L.play(false); seek(x, o); return true; },
      move: function (x) { if (scrub && boxes.length) { var o = boxes[0]; seek(x, inside(x, (o.b.t + o.b.b) / 2) || o); } },
      up: function () { scrub = false; },
      hover: function (x, y) { mouse = x == null ? null : [x, y]; L.dirty = true; },
      cursor: function (x, y) { return inside(x, y) ? "ew-resize" : ""; }
    };
  }

  /* Names Python keeps for itself get an underscore in the listing. */
  var KEEP = /^(?:as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|import|in|is|nonlocal|pass|raise|return|try|while|with|yield|None|True|False|np|plt|sol|f|y)$/;
  function safe(tree) { return tree.map(function (x, i) { return Array.isArray(x) ? safe(x) : i === 1 && tree[0] === "var" && KEEP.test(x) ? x + "_" : x; }); }
  function py(id) { return id === "lambda" ? "lam" : KEEP.test(id) ? id + "_" : id; }
  function listing(spec) {
    var V = spec.variables, P = spec.parameters || [], D = spec.derived || [], names = V.map(idOf).concat(P.map(idOf), "t"), Q = function (s) { return JSON.stringify(s); };
    function text(src) { return AV.expr.python(safe(AV.expr.parse(src, names))); }
    return ["import numpy as np", "from scipy.integrate import solve_ivp", "import matplotlib.pyplot as plt", ""].concat(
      P.map(function (p) { return py(p.id) + " = {{p_" + p.id + "}}  # " + p.label + (p.unit ? " (" + p.unit + ")" : ""); }), P.length ? [""] : [],
      ["def f(t, y):", "    " + V.map(function (v) { return py(v.id); }).join(", ") + (V.length === 1 ? ", = y" : " = y"), "    return ["], V.map(function (v) { return "        " + text(v.rate) + ",  # " + py(v.id) + "'"; }), ["    ]", "",
        "sol = solve_ivp(f, (0, " + spec.duration + "), [" + V.map(function (_, i) { return "{{s_" + i + "}}"; }).join(", ") + "],", "                rtol=1e-6, atol=1e-9, dense_output=True)", "t = np.linspace(0, sol.t[-1], 1000)", V.map(function (v) { return py(v.id); }).join(", ") + (V.length === 1 ? ", = sol.sol(t)" : " = sol.sol(t)")],
      V.map(function (v) { return "plt.plot(t, " + py(v.id) + ", label=" + Q(v.label) + ")"; }), D.map(function (d) { return "plt.plot(t, " + text(d.formula) + " + 0 * t, \"--\", label=" + Q(d.label) + ")"; }),
      ["plt.xlabel(" + Q(spec.time_unit || "t") + ")", "plt.legend()", "plt.show()"]);
  }

  /* A slider around a start value: from nothing to a few times the value, on both sides of 0 when it may cross it. */
  function around(v, size) {
    var a = Math.abs(v) || size || 1, top = round125(a * 3), lo = v >= 0 && !(size > a * 1.5) ? 0 : -top, hi = v > 0 || size > a * 1.5 || v === 0 ? top : 0;
    if (v === 0) { lo = -round125(a * 1.5); hi = -lo; }
    return {min: Math.min(lo, v), max: Math.max(hi, v), step: round125(top / 300)};
  }
  AV.renderers.dynamics = function (body, spec, ctx) {
    var V = spec.variables, P = spec.parameters || [], D = spec.derived || [], n = V.length, names = V.map(idOf).concat(P.map(idOf), "t"), lang = spec.lang || "en";
    // how far each quantity travels with the given numbers: it sizes the sliders of the start values
    var first = solve((function () {
      var fs = V.map(function (v) { return AV.expr.compile(v.rate, names).of; }), row = new Array(names.length);
      return function (t, y, out) { for (var i = 0; i < n; i++) row[i] = y[i]; P.forEach(function (p, k) { row[n + k] = p.value; }); row[row.length - 1] = t; for (i = 0; i < n; i++) out[i] = fs[i](row); };
    })(), V.map(function (v) { return v.start; }), spec.duration, 200);
    function reach(i) { var hi = 0, neg = false; first.y[i].forEach(function (v) { if (v === v) { hi = Math.max(hi, Math.abs(v)); neg = neg || v < 0; } }); return {hi: Math.min(hi, 1e9) || 1, neg: neg}; }
    function named(q) { return q.label.toLowerCase() === q.id.toLowerCase() || new RegExp("(^|[^A-Za-z])" + q.id + "$").test(q.label) ? q.label : q.label + ", " + q.id; }
    var controls = [];
    if (n > 1) controls.push({id: "view", t: "seg", label: "", value: spec.view || "time", options: [["time", "Over time~No tempo"], ["phase", "Phase plane~Plano de fase"], ["both", "Both~Os dois"]]});
    if (n > 2) ["px", "py"].forEach(function (k, a) { controls.push({id: k, t: "select", label: a ? "Phase plane, up~Plano de fase, vertical" : "Phase plane, across~Plano de fase, horizontal", value: a, options: V.map(function (v, i) { return [i, v.label]; })}); });
    P.forEach(function (p) { controls.push({id: "p_" + p.id, t: "slider", label: named(p), min: p.min, max: p.max, step: round125((p.max - p.min) / 300), value: p.value, unit: p.unit || ""}); });
    V.forEach(function (v, i) { var r = reach(i), a = around(v.start, r.neg || v.start < 0 ? r.hi : 0); if (v.start === 0 && !r.neg) { a.min = 0; a.max = round125(r.hi * 1.5); a.step = round125(a.max / 300); } controls.push({id: "s_" + i, t: "slider", label: AV.tr("Start: ~Início: ", lang) + v.label, min: a.min, max: a.max, step: a.step, value: v.start, unit: v.unit || ""}); });
    controls.forEach(function (c) { if (c.t === "slider") c.digits = Math.max(0, Math.min(6, Math.ceil(-Math.log10(c.step) - 1e-9))); });
    var def = {id: "dynamics", controls: controls, stats: [["t", "Time~Tempo"]].concat(V.concat(D).map(function (q, i) { return ["v" + i, q.label]; })),
      legend: V.concat(D).map(function (q, i) { return [AV.color(i), q.label, i >= n ? "dash" : "line"]; }), parts: V.map(function (v, i) { return ["var-" + i, v.label, v.id + "\u2032 = " + v.rate + (AV.tr(", starts at ~, começa em ", lang)) + AV.fmt(v.start) + (v.unit ? " " + v.unit : "")]; }),
      how: spec.notes || [], look: [], hint: "Drag along the chart to move through time; move a slider and the model is solved again.~Arraste no gráfico para andar no tempo; mexa em um controle e o modelo é resolvido de novo.",
      tex: V.map(function (v) { return "\\frac{d" + AV.expr.texName(v.id) + "}{dt} = " + AV.expr.tex(v.rate, names); }).concat(D.map(function (d) { return AV.expr.texName(d.id) + " = " + AV.expr.tex(d.formula, names); })), code: listing(spec)};
    if (n === 1 && !D.length) def.legend = null;
    return AV.runLab(body, ctx, def, function (L) { return engine(L, spec); }, {lang: lang, source: engine});
  };
})();
