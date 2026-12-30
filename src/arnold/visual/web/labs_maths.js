/* Labs: mathematics. Each engine is plain, readable maths on a canvas; its texts, limits and presets are
 * in arnold/visual/lab_catalog.py. See r_lab.js for the runtime (L). */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2;
  var BLUE = AV.GLOW[0], AMBER = AV.GLOW[1], TEAL = AV.GLOW[2], ROSE = AV.GLOW[3], VIOLET = AV.GLOW[4];
  function sci(v) { return !isFinite(v) ? "–" : Math.abs(v) < 0.001 && v !== 0 ? AV.sci(v) : AV.fixed(v, 3); }

  // -- Fourier epicycles ----------------------------------------------------------------------------------
  AV.lab("epicycles", function (L) {
    var g = L.canvas(), pen = L.pen, terms = [], table = null, N = 1024, t = 0;
    // harmonic n turns n times as fast; its circle has radius |r| and starts at the angle that makes a sine
    var SERIES = {
      square: function (k) { var n = 2 * k + 1; return [n, 4 / (Math.PI * n), 0]; },
      sawtooth: function (k) { var n = k + 1; return [n, (n % 2 ? 2 : -2) / (Math.PI * n), 0]; },
      triangle: function (k) { var n = 2 * k + 1; return [n, (k % 2 ? -8 : 8) / (Math.PI * Math.PI * n * n), 0]; },
      pulse: function (k) { var n = k + 1; return [n, 4 / (Math.PI * n) * Math.sin(n * Math.PI * 0.2), Math.PI / 2]; },
      rectified: function (k) { var n = 2 * (k + 1); return [n, -8 / (Math.PI * (n * n - 1)), Math.PI / 2]; }
    };
    var TARGET = {
      square: function (u) { return u < 0.5 ? 1 : -1; },
      sawtooth: function (u) { return u < 0.5 ? 2 * u : 2 * u - 2; },
      triangle: function (u) { return u < 0.25 ? 4 * u : u < 0.75 ? 2 - 4 * u : 4 * u - 4; },
      pulse: function (u) { return (u < 0.1 || u > 0.9 ? 2 : 0) - 0.4; },
      rectified: function (u) { return 2 * Math.abs(Math.sin(TAU * u)) - 4 / Math.PI; }
    };
    function build() {
      var make = SERIES[L.p.shape], goal = TARGET[L.p.shape], sum = 0, peak = 0, top = 0;
      terms = [];
      for (var k = 0; k < Math.round(L.p.harmonics); k++) terms.push(make(k));
      table = new Float32Array(N + 1);
      for (var i = 0; i <= N; i++) {
        var a = TAU * i / N, y = 0;
        for (var j = 0; j < terms.length; j++) y += terms[j][1] * Math.sin(terms[j][0] * a + terms[j][2]);
        table[i] = y;
        var w = goal((i / N) % 1);
        if (i < N) sum += (y - w) * (y - w);
        peak = Math.max(peak, y); top = Math.max(top, w);
      }
      L.stat("terms", String(terms.length));
      L.stat("error", AV.fixed(Math.sqrt(sum / N), 3));
      L.stat("overshoot", AV.fixed(Math.max(0, (peak - top) / (2 * top) * 100), 1) + " %");
    }
    build();
    return {
      step: function (dt) { t += dt * L.p.speed * 1.1; },
      change: function (id) { if (id !== "speed") build(); },
      reset: function () { t = 0; build(); },
      draw: function () {
        L.clear();
        var W = L.w, H = L.h, R = Math.min(W * 0.15, H * 0.25), cx = Math.max(R * 1.75, W * 0.2), cy = H * 0.5, wx = cx + R * 2.05;
        var x = cx, y = cy, i, lit = L.sel;
        pen.seg(16, cy, W - 10, cy, AV.INK.grid, 1);
        for (i = 0; i < terms.length; i++) {
          var r = terms[i][1] * R, a = terms[i][0] * t + terms[i][2];
          if (Math.abs(r) > 0.6) pen.ring(x, y, Math.abs(r), TEAL, i ? 1 : 1.4, {alpha: (lit === "circles" ? 1 : 0.7) * Math.max(0.25, 1 - i * 0.05)});
          var nx = x + r * Math.cos(a), ny = y - r * Math.sin(a);
          pen.seg(x, y, nx, ny, AMBER, i ? 1.3 : 1.8, {alpha: Math.max(0.35, 1 - i * 0.03)});
          if (i < 12) pen.dot(nx, ny, i ? 1.8 : 2.6, "#e9eef4");
          x = nx; y = ny;
        }
        // the paper moves to the right: the wave is what the tip has drawn
        var len = W - wx - 12, period = Math.min(len * 0.62, 420), pts = [], goal = [], base = t / TAU;
        for (var px = 0; px <= len; px += 2) {
          var u = base - px / period; u -= Math.floor(u);
          var q = u * N, k = Math.floor(q), v = table[k] + (table[Math.min(N, k + 1)] - table[k]) * (q - k);
          pts.push(wx + px, cy - v * R);
          goal.push(wx + px, cy - TARGET[L.p.shape](u) * R);
        }
        pen.line(goal, lit === "target" ? "#d5dde5" : AV.INK.dim, 1.2, {dash: [5, 5], alpha: 0.8});
        pen.line(pts, BLUE, 2.2, {glow: true});
        pen.seg(x, y, wx, y, "#7f8b97", 1, {dash: [3, 4]});
        pen.dot(wx, y, 4.5, "#ffffff", {glow: 3});
      }
    };
  });

  // -- draw anything: a closed path redrawn by turning circles (discrete Fourier transform) -----------------
  AV.lab("epicycle_draw", function (L) {
    var g = L.canvas(), pen = L.pen, coef = [], n = 256, t = 0, trail = [], raw = null, path = null, unit = 1;
    var SHAPES = {
      heart: function (a) { return [16 * Math.pow(Math.sin(a), 3) / 17, (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 17]; },
      star: function (a) { var k = a / TAU * 10, i = Math.floor(k), f = k - i, r0 = i % 2 ? 0.42 : 1, r1 = i % 2 ? 1 : 0.42, p = TAU * i / 10, q = TAU * (i + 1) / 10;
        return [AV.lerp(r0 * Math.sin(p), r1 * Math.sin(q), f), AV.lerp(r0 * Math.cos(p), r1 * Math.cos(q), f)]; },
      butterfly: function (a) { var r = (Math.exp(Math.cos(a)) - 2 * Math.cos(4 * a) + Math.pow(Math.sin(a / 12), 5)) / 4; return [r * Math.sin(a), r * Math.cos(a) - 0.1]; },
      treble: function (a) { return [0.62 * Math.sin(3 * a) * Math.cos(a) + 0.35 * Math.sin(2 * a), 0.95 * Math.cos(a) * Math.cos(2 * a) + 0.18 * Math.sin(5 * a)]; }
    };
    function transform(pts) {                       // pts: n complex samples -> circles, largest first
      coef = [];
      for (var k = -n / 2; k < n / 2; k++) {
        var re = 0, im = 0;
        for (var i = 0; i < n; i++) { var a = -TAU * k * i / n, c = Math.cos(a), s = Math.sin(a); re += pts[i][0] * c - pts[i][1] * s; im += pts[i][0] * s + pts[i][1] * c; }
        coef.push({k: k, re: re / n, im: im / n, r: Math.hypot(re, im) / n});
      }
      coef.sort(function (a, b) { return (a.k ? 0 : 1) - (b.k ? 0 : 1) || 0; });
      var zero = coef.filter(function (c) { return !c.k; }), rest = coef.filter(function (c) { return c.k; }).sort(function (a, b) { return b.r - a.r; });
      coef = zero.concat(rest);
      path = pts; trail = []; t = 0;
    }
    function sample() {
      var f = SHAPES[L.p.shape], pts = [];
      for (var i = 0; i < n; i++) pts.push(f(TAU * i / n));
      transform(pts);
    }
    function closed(list) {                           // even steps along the drawn line, joined to its start
      var d = [0], all = list.concat([list[0]]), i;
      for (i = 1; i < all.length; i++) d.push(d[i - 1] + Math.hypot(all[i][0] - all[i - 1][0], all[i][1] - all[i - 1][1]));
      var total = d[d.length - 1], out = [], j = 1;
      for (i = 0; i < n; i++) {
        var s = total * i / n;
        while (d[j] < s) j++;
        var f = (s - d[j - 1]) / ((d[j] - d[j - 1]) || 1);
        out.push([AV.lerp(all[j - 1][0], all[j][0], f), AV.lerp(all[j - 1][1], all[j][1], f)]);
      }
      return out;
    }
    sample();
    return {
      down: function (x, y) { raw = [[(x - L.w / 2) / unit, (L.h / 2 - y) / unit]]; return true; },
      move: function (x, y) { if (raw) raw.push([(x - L.w / 2) / unit, (L.h / 2 - y) / unit]); },
      up: function () {
        if (raw && raw.length > 8) { transform(closed(raw)); L.play(true); }
        raw = null;
      },
      cursor: function () { return "crosshair"; },
      step: function (dt) { if (!raw) t = (t + dt * L.p.speed * 0.09); },
      change: function (id) { if (id === "shape" || id === "preset") sample(); else trail = []; },
      press: function () { sample(); },
      reset: sample,
      draw: function () {
        L.clear();
        unit = Math.min(L.w, L.h) * 0.4;
        var cx = L.w / 2, cy = L.h / 2, m = Math.min(coef.length, Math.round(L.p.circles) + 1);
        function P(p) { return [cx + p[0] * unit, cy - p[1] * unit]; }
        if (raw) { pen.line([].concat.apply([], raw.map(P)), AMBER, 2.2, {glow: true}); L.stat("circles", "–"); return; }
        pen.line([].concat.apply([], path.map(P)), AV.INK.dim, 1.1, {dash: [4, 5], close: true, alpha: 0.7});
        var x = coef[0].re, y = coef[0].im, a = TAU * t, share = 0, all = 0;
        for (var i = 1; i < coef.length; i++) { all += coef[i].r * coef[i].r; if (i < m) share += coef[i].r * coef[i].r; }
        for (i = 1; i < m; i++) {
          var c = coef[i], ca = Math.cos(c.k * a), sa = Math.sin(c.k * a), nx = x + c.re * ca - c.im * sa, ny = y + c.re * sa + c.im * ca, A = P([x, y]), B = P([nx, ny]);
          if (c.r * unit > 1) pen.ring(A[0], A[1], c.r * unit, TEAL, 1, {alpha: Math.max(0.16, 0.6 - i * 0.012)});
          pen.seg(A[0], A[1], B[0], B[1], AMBER, 1.2, {alpha: Math.max(0.3, 0.95 - i * 0.015)});
          x = nx; y = ny;
        }
        var tip = P([x, y]);
        if (L.playing) { trail.push(x, y); if (trail.length > 6000) trail.splice(0, 2); }
        var pts = new Float32Array(trail.length);
        for (i = 0; i < trail.length; i += 2) { pts[i] = cx + trail[i] * unit; pts[i + 1] = cy - trail[i + 1] * unit; }
        pen.line(pts, BLUE, 2.2, {glow: true});
        pen.dot(tip[0], tip[1], 4, "#ffffff", {glow: 3});
        L.stat("circles", String(m - 1)); L.stat("energy", AV.fixed(100 * share / (all || 1), 1) + " %");
      }
    };
  });

  // -- a 2x2 matrix acting on the plane --------------------------------------------------------------------
  AV.lab("linear_map", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-4.2, 4.2], y: [-3.1, 3.1], near: 6, far: 6});
    var mix = 1;                                    // 0: nothing done yet, 1: the whole matrix
    function m() {
      var p = L.p; return {a: AV.lerp(1, p.a, mix), b: AV.lerp(0, p.b, mix), c: AV.lerp(0, p.c, mix), d: AV.lerp(1, p.d, mix)};
    }
    L.grips = [
      {id: "i_hat", at: function () { return [V.X(L.p.a), V.Y(L.p.c)]; }, to: function (x, y) { L.set("a", AV.clamp(+V.ix(x).toFixed(2), -3, 3)); L.set("c", AV.clamp(+V.iy(y).toFixed(2), -3, 3)); }},
      {id: "j_hat", at: function () { return [V.X(L.p.b), V.Y(L.p.d)]; }, to: function (x, y) { L.set("b", AV.clamp(+V.ix(x).toFixed(2), -3, 3)); L.set("d", AV.clamp(+V.iy(y).toFixed(2), -3, 3)); }}
    ];
    function eigen(M) {
      var tr = M.a + M.d, det = M.a * M.d - M.b * M.c, disc = tr * tr / 4 - det;
      if (disc < -1e-9) return {tr: tr, det: det, im: Math.sqrt(-disc)};
      var q = Math.sqrt(Math.max(0, disc)), l = [tr / 2 + q, tr / 2 - q];
      return {tr: tr, det: det, values: l, vectors: l.map(function (v) {
        var x = M.b, y = v - M.a;
        if (Math.hypot(x, y) < 1e-6) { x = v - M.d; y = M.c; }
        if (Math.hypot(x, y) < 1e-6) return null;                          // every direction is one
        var n = Math.hypot(x, y); return [x / n, y / n];
      })};
    }
    var anim = null;
    return {
      press: function () { if (anim) anim.stop(); mix = 0; anim = AV.tween(1500, function (p) { mix = p; L.dirty = true; }, null, AV.ease.inOut); },
      reset: function () { mix = 1; },
      draw: function () {
        L.clear();
        var M = m(), E = eigen(M), k;
        V.grid(g, {gap: 90});
        function P(x, y) { return [V.X(M.a * x + M.b * y), V.Y(M.c * x + M.d * y)]; }
        for (k = -9; k <= 9; k++) {
          var p = P(k, -12), q = P(k, 12), r = P(-12, k), s = P(12, k);
          pen.seg(p[0], p[1], q[0], q[1], BLUE, k ? 1 : 1.8, {alpha: k ? 0.3 : 0.75});
          pen.seg(r[0], r[1], s[0], s[1], VIOLET, k ? 1 : 1.8, {alpha: k ? 0.26 : 0.7});
        }
        var O = P(0, 0), I = P(1, 0), J = P(0, 1), IJ = P(1, 1), flip = E.det < 0;
        if (L.p.area) pen.line([O[0], O[1], I[0], I[1], IJ[0], IJ[1], J[0], J[1]], flip ? ROSE : AMBER, 1, {close: true, fill: AV.rgba(flip ? ROSE : AMBER, L.sel === "area" ? 0.34 : 0.18), alpha: 0.8});
        if (L.p.eigen && E.vectors && E.vectors[0]) {
          E.vectors.forEach(function (v, i) {
            if (!v || (i && Math.abs(E.values[0] - E.values[1]) < 1e-6)) return;
            var far = 30, col = i ? ROSE : AMBER;
            pen.seg(V.X(-v[0] * far), V.Y(-v[1] * far), V.X(v[0] * far), V.Y(v[1] * far), col, L.sel === "eigen" ? 2 : 1.3, {dash: [7, 6], alpha: 0.9});
            var room = Math.min(Math.abs((v[0] >= 0 ? L.w - 70 - O[0] : O[0] - 70) / (v[0] || 1e-9)), Math.abs((v[1] >= 0 ? O[1] - 46 : L.h - 26 - O[1]) / (v[1] || 1e-9)));
            var side = i ? -1 : 1;
            pen.chip("λ = " + AV.fixed(E.values[i], 2), O[0] + side * v[0] * room, O[1] - side * v[1] * room, {edge: AV.rgba(col, 0.6)});
          });
        }
        pen.arrow(O[0], O[1], I[0], I[1], TEAL, 3); pen.arrow(O[0], O[1], J[0], J[1], ROSE, 3);
        if (mix === 1) { pen.grip(I[0], I[1], TEAL, L.held === L.grips[0] || L.near === L.grips[0]); pen.grip(J[0], J[1], ROSE, L.held === L.grips[1] || L.near === L.grips[1]); }
        // the names sit outside the angle between the two arrows, so they never land on each other
        function name(s, tip, other, col) {
          var dx = tip[0] - O[0], dy = tip[1] - O[1], l = Math.hypot(dx, dy) || 1, nx = -dy / l, ny = dx / l, ox = other[0] - O[0], oy = other[1] - O[1];
          var away = nx * ox + ny * oy > 0 ? -1 : 1;
          pen.text(s, tip[0] + nx * away * 20 + dx / l * 8, tip[1] + ny * away * 20 + dy / l * 8, {size: 15, weight: 600, align: "center", base: "middle", color: col});
        }
        name("î", I, J, TEAL); name("ĵ", J, I, ROSE);
        L.stat("det", AV.fixed(E.det, 2)); L.stat("trace", AV.fixed(E.tr, 2));
        L.stat("eigen", E.values ? AV.fixed(E.values[0], 2) + ",  " + AV.fixed(E.values[1], 2) : AV.fixed(E.tr / 2, 2) + " ± " + AV.fixed(E.im, 2) + "i");
      }
    };
  });

  // -- power series of any formula: the arithmetic of truncated series ("jets") -----------------------------
  /* Taylor coefficients c0..cn of a formula tree at x = a, exactly (no finite differences). */
  AV.jet = function (tree, name, a, n) {
    function zero() { return new Float64Array(n + 1); }
    function K(v) { var r = zero(); r[0] = v; return r; }
    function add(p, q, s) { var r = zero(); for (var i = 0; i <= n; i++) r[i] = p[i] + s * q[i]; return r; }
    function mul(p, q) { var r = zero(); for (var i = 0; i <= n; i++) { if (!p[i]) continue; for (var j = 0; j <= n - i; j++) r[i + j] += p[i] * q[j]; } return r; }
    function div(p, q) { var r = zero(); for (var i = 0; i <= n; i++) { var s = p[i]; for (var j = 1; j <= i; j++) s -= q[j] * r[i - j]; r[i] = s / q[0]; } return r; }
    function exp(p) { var r = zero(); r[0] = Math.exp(p[0]); for (var i = 1; i <= n; i++) { var s = 0; for (var j = 1; j <= i; j++) s += j * p[j] * r[i - j]; r[i] = s / i; } return r; }
    function ln(p) { var r = zero(); r[0] = Math.log(p[0]); for (var i = 1; i <= n; i++) { var s = i * p[i]; for (var j = 1; j < i; j++) s -= j * r[j] * p[i - j]; r[i] = s / (i * p[0]); } return r; }
    function trig(p, hyper) {
      var s = zero(), c = zero(), e = hyper ? 1 : -1; s[0] = hyper ? Math.sinh(p[0]) : Math.sin(p[0]); c[0] = hyper ? Math.cosh(p[0]) : Math.cos(p[0]);
      for (var i = 1; i <= n; i++) { var x = 0, y = 0; for (var j = 1; j <= i; j++) { x += j * p[j] * c[i - j]; y += j * p[j] * s[i - j]; } s[i] = x / i; c[i] = e * y / i; }
      return [s, c];
    }
    function pow(p, k) {
      if (k % 1 === 0 && k >= 0 && k <= 64) { var r = K(1), b = p; while (k) { if (k & 1) r = mul(r, b); k >>= 1; if (k) b = mul(b, b); } return r; }
      var q = zero(); q[0] = Math.pow(p[0], k);
      for (var i = 1; i <= n; i++) { var s = 0; for (var j = 1; j <= i; j++) s += (k * j - (i - j)) * p[j] * q[i - j]; q[i] = s / (i * p[0]); }
      return q;
    }
    function integral(p, c0) { var r = zero(); r[0] = c0; for (var i = 1; i <= n; i++) r[i] = p[i - 1] / i; return r; }
    function diff(p) { var r = zero(); for (var i = 0; i < n; i++) r[i] = (i + 1) * p[i + 1]; return r; }
    function run(t) {
      if (t[0] === "num") return K(t[1]);
      if (t[0] === "var") { if (t[1] !== name) return K(0); var r = K(a); if (n) r[1] = 1; return r; }
      if (t[0] === "neg") return add(K(0), run(t[1]), -1);
      if (t[0] === "bin") {
        var l = run(t[2]);
        if (t[1] === "^" && t[3][0] === "num") return pow(l, t[3][1]);
        if (t[1] === "^" && t[3][0] === "neg" && t[3][1][0] === "num") return pow(l, -t[3][1][1]);
        var q = run(t[3]);
        if (t[1] === "+") return add(l, q, 1);
        if (t[1] === "-") return add(l, q, -1);
        if (t[1] === "*") return mul(l, q);
        if (t[1] === "/") return div(l, q);
        if (t[1] === "^") return exp(mul(q, ln(l)));
      }
      if (t[0] === "call") {
        var u = run(t[2][0]), one = K(1), w;
        switch (t[1]) {
          case "sin": return trig(u)[0]; case "cos": return trig(u)[1]; case "tan": w = trig(u); return div(w[0], w[1]);
          case "sinh": return trig(u, 1)[0]; case "cosh": return trig(u, 1)[1]; case "tanh": w = trig(u, 1); return div(w[0], w[1]);
          case "exp": return exp(u); case "ln": case "log": return ln(u); case "log10": return mul(ln(u), K(1 / Math.LN10)); case "log2": return mul(ln(u), K(1 / Math.LN2));
          case "sqrt": return pow(u, 0.5); case "cbrt": return pow(u, 1 / 3);
          case "atan": return integral(div(diff(u), add(one, mul(u, u), 1)), Math.atan(u[0]));
          case "asin": return integral(div(diff(u), pow(add(one, mul(u, u), -1), 0.5)), Math.asin(u[0]));
          case "acos": w = integral(div(diff(u), pow(add(one, mul(u, u), -1), 0.5)), 0); w[0] = -Math.acos(u[0]); return add(K(0), w, -1);
        }
      }
      throw new Error("no series for this formula");
    }
    return run(tree);
  };
  AV.lab("taylor", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-7.4, 7.4], y: [-3.6, 3.6], equal: false, near: 8, far: 8}), f = null, c = null, ok = true, pill = AV.el("div", "av-pill");
    pill.style.cssText = "left:50%;bottom:12px;transform:translateX(-50%)";
    L.view.appendChild(pill);
    function poly(x, n) { var u = x - L.p.center, s = 0; for (var i = Math.min(n, c.length - 1); i >= 0; i--) s = s * u + c[i]; return s; }
    var seen = null;
    function build() {
      f = AV.expr.compile(L.p.f, ["x"]);
      ok = true;
      try { c = AV.jet(f.tree, "x", L.p.center, Math.round(L.p.degree)); } catch (e) { ok = false; c = [f(L.p.center)]; }
      if (!isFinite(c[0])) ok = false;
      var key = L.p.f + "|" + L.p.center + "|" + L.p.degree;
      if (key !== seen) { seen = key; formula(); }
    }
    function formula() {
      pill.textContent = ""; pill.hidden = L.compact;
      if (!ok) { pill.textContent = L.t("No series at this point~Sem série neste ponto"); return; }
      var out = "", shown = 0, a = L.p.center, u = Math.abs(a) < 1e-9 ? "x" : "(x" + (a < 0 ? "+" : "-") + String(+Math.abs(a).toFixed(1)) + ")";
      for (var i = 0; i < c.length && shown < 5; i++) {
        if (Math.abs(c[i]) < 1e-10) continue;
        var v = Math.abs(c[i]), s = v >= 0.01 || i === 0 ? String(+v.toFixed(3)) : v.toExponential(1).replace(/e([+-]\d+)/, "\\!\\cdot\\!10^{$1}");
        out += (c[i] < 0 ? "-" : out ? "+" : "") + (s === "1" && i ? "" : s) + (i ? u + (i > 1 ? "^{" + i + "}" : "") : "");
        shown++;
      }
      AV.tex("P_{" + Math.round(L.p.degree) + "}(x)=" + (out || "0") + (shown >= 5 && c.length > 5 ? "+\\cdots" : ""), pill, false);
    }
    L.grips = [{id: "center", at: function () { var y = f(L.p.center); return isFinite(y) ? [V.X(L.p.center), V.Y(y)] : null; }, to: function (x) { L.set("center", AV.clamp(Math.round(V.ix(x) * 10) / 10, -6, 6)); }}];
    build();
    return {
      change: build, reset: build, resize: function () { pill.hidden = L.compact; },
      draw: function () {
        L.clear();
        V.grid(g, {});
        var n = Math.round(L.p.degree), F = [], P = [], low = [], band = [], x, px, y, q, far = 1e5;
        for (px = 0; px <= L.w; px += 2) {
          x = V.ix(px); y = f(x); q = ok ? poly(x, n) : NaN;
          var gap = !isFinite(y) || Math.abs(y) > 1e4;
          F.push(px, gap ? NaN : AV.clamp(V.Y(y), -far, far)); P.push(px, AV.clamp(V.Y(q), -far, far));
          if (n >= 2) low.push(px, AV.clamp(V.Y(poly(x, n - 2 >= 0 ? n - 2 : 0)), -far, far));
          if (!gap && Math.abs(V.Y(q)) < 4000) band.push([px, V.Y(y), V.Y(q)]);
        }
        if (L.p.error && ok && band.length > 1) {
          g.beginPath(); g.moveTo(band[0][0], band[0][1]);
          band.forEach(function (b) { g.lineTo(b[0], b[1]); });
          for (var i = band.length - 1; i >= 0; i--) g.lineTo(band[i][0], band[i][2]);
          g.closePath(); g.fillStyle = AV.rgba(ROSE, L.sel === "error" ? 0.26 : 0.12); g.fill();
        }
        if (L.p.lower && ok && n >= 2) pen.line(low, VIOLET, 1.4, {dash: [6, 5], alpha: 0.75});
        pen.line(F, BLUE, 2.2, {alpha: L.sel === "polynomial" ? 0.5 : 1});
        if (ok) pen.line(P, AMBER, 2.4, {glow: true});
        var a = L.p.center, fa = f(a), wx = 1, worst = 0;
        if (isFinite(fa)) { pen.seg(V.X(a), V.box.t, V.X(a), V.box.b, "#ffffff", 1, {alpha: 0.12, dash: [3, 5]}); pen.grip(V.X(a), V.Y(fa), TEAL, L.held || L.near); }
        for (x = a - wx; x <= a + wx + 1e-9; x += 0.05) { var e = Math.abs(f(x) - poly(x, n)); if (isFinite(e)) worst = Math.max(worst, e); }
        L.stat("degree", String(n)); L.stat("center", AV.fixed(a, 1)); L.stat("error", ok ? sci(worst) : "–");
      }
    };
  });

  // -- vector field with tracers ---------------------------------------------------------------------------
  AV.lab("vector_field", function (L) {
    var X = L.gl(), g = L.canvas(), pen = L.pen, V = L.plane({x: [-4.4, 4.4], y: [-3, 3], near: 6, far: 6}), fx, fy, P = [], probe = null, top = 1, T = X && AV.threads(X), D = new Float32Array(0), still = document.createElement("canvas");
    function build() { fx = AV.expr.compile(L.p.vx, ["x", "y"]); fy = AV.expr.compile(L.p.vy, ["x", "y"]); measure(); }
    function measure() {                              // a typical speed: colours and arrows are scaled by it
      var all = [];
      for (var i = 0; i < 15; i++) for (var j = 0; j < 11; j++) { var x = -4.2 + i * 0.6, y = -3 + j * 0.6, s = Math.hypot(fx(x, y), fy(x, y)); if (isFinite(s)) all.push(s); }
      all.sort(function (a, b) { return a - b; });
      top = all.length ? Math.max(1e-6, all[Math.floor(all.length * 0.85)]) : 1;
    }
    function born(p, fresh) {
      p.x = AV.lerp(V.left, V.right, L.rnd()); p.y = AV.lerp(V.bottom, V.top, L.rnd());
      p.life = fresh ? L.rnd() * 3.5 : 2 + L.rnd() * 3; p.tail = []; return p;
    }
    function fill() { var n = Math.round(L.p.tracers); while (P.length < n) P.push(born({}, true)); P.length = n; }
    /* Grid and arrows stand still until the view or a formula changes: they are painted once and kept. */
    function ground() {
      var key = [V.ox, V.oy, V.kx, L.w, L.h, L.c.dpr, L.p.vx, L.p.vy, L.p.arrows, L.sel === "tracers"].join();
      if (key !== still.key) {
        still.key = key; still.width = L.c.width; still.height = L.c.height;
        V.grid(g, {});
        if (L.p.arrows) {
          var step = AV.clamp(Math.sqrt(L.w * L.h) / 17, 38, 62), sx = AV.nice(step / V.kx * 0.8), size = sx * V.kx * 0.46;
          for (var x = Math.ceil(V.left / sx) * sx; x <= V.right; x += sx) for (var y = Math.ceil(V.bottom / sx) * sx; y <= V.top; y += sx) {
            var u = fx(x, y), v = fy(x, y), s = Math.hypot(u, v);
            if (!isFinite(s) || s < 1e-9) continue;
            var t = Math.min(1, s / top), c = AV.ramp(0.25 + 0.6 * t), l = size * (0.45 + 0.55 * t), X = V.X(x), Y = V.Y(y);
            pen.arrow(X - u / s * l, Y + v / s * l, X + u / s * l, Y - v / s * l, "rgb(" + c + ")", 1.4, {head: 5.5, alpha: L.sel === "tracers" ? 0.35 : 0.85});
          }
        }
        still.getContext("2d").drawImage(L.c, 0, 0);
      } else { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(still, 0, 0); g.restore(); }
    }
    /* All trails and their heads in two calls to the graphics card. */
    function trails() {
      var i, k, n = 0, m, a, b, x, y;
      if (D.length < P.length * 20 * 6) D = new Float32Array(P.length * 20 * 6);
      for (i = 0; i < P.length; i++) {
        var q = P[i].tail; m = q.length / 2; a = m ? V.X(q[0]) : 0; b = m ? V.Y(q[1]) : 0;
        for (k = 1; k <= m; k++) { x = V.X(k < m ? q[k * 2] : P[i].x); y = V.Y(k < m ? q[k * 2 + 1] : P[i].y); D[n++] = a; D[n++] = b; D[n++] = x; D[n++] = y; D[n++] = 0.85; D[n++] = 0.05 + 0.78 * k / m * k / m; a = x; b = y; }
      }
      T.clear(); T.draw(D, n / 6, AMBER, L.w, L.h, L.glc.dpr || 1);
      for (i = n = 0; i < P.length; i++) { x = V.X(P[i].x); y = V.Y(P[i].y); D[n++] = x; D[n++] = y; D[n++] = x; D[n++] = y; D[n++] = 1.7; D[n++] = 1; }
      T.draw(D, P.length, "#ffe3b8", L.w, L.h, L.glc.dpr || 1);
    }
    build(); fill();
    return {
      change: function (id) { if (id === "tracers") fill(); else if (id === "vx" || id === "vy" || id === "preset") { build(); if (id === "preset") P.forEach(function (p) { born(p, true); }); } },
      press: function () { P.forEach(function (p) { born(p, true); }); },
      reset: function () { build(); fill(); P.forEach(function (p) { born(p, true); }); probe = null; },
      hover: function (x, y) { probe = x == null ? null : [V.ix(x), V.iy(y)]; L.dirty = true; },
      down: function (x, y) { probe = [V.ix(x), V.iy(y)]; for (var i = 0; i < 24 && i < P.length; i++) { var p = P[(L.rnd() * P.length) | 0]; p.x = probe[0] + (L.rnd() - 0.5) * 0.3; p.y = probe[1] + (L.rnd() - 0.5) * 0.3; p.tail = []; p.life = 5; } return false; },
      step: function (dt) {
        var h = dt * L.p.speed * 0.9 / Math.max(0.35, Math.min(3, top)), mx = (V.right - V.left) * 0.06, my = (V.top - V.bottom) * 0.06;
        for (var i = 0; i < P.length; i++) {
          var p = P[i], u = fx(p.x, p.y), v = fy(p.x, p.y), a = p.x + u * h / 2, b = p.y + v * h / 2;   // midpoint rule
          u = fx(a, b); v = fy(a, b);
          p.tail.push(p.x, p.y); if (p.tail.length > 36) p.tail.splice(0, 2);
          p.x += u * h; p.y += v * h; p.s = Math.hypot(u, v); p.life -= dt;
          if (!(p.x === p.x) || p.life < 0 || p.x < V.left - mx || p.x > V.right + mx || p.y < V.bottom - my || p.y > V.top + my) born(p);
        }
      },
      draw: function () {
        L.clear();
        var i, b, k;
        ground();
        if (T) trails(); else {
        g.lineWidth = 1.7; g.lineCap = "round";
        for (b = 0; b < 3; b++) {                       // three batches: old, middle and new part of each tail
          g.strokeStyle = AV.rgba(AMBER, [0.12, 0.34, 0.8][b]); g.beginPath();
          for (i = 0; i < P.length; i++) {
            var q = P[i].tail, n = q.length / 2, from = Math.floor(n * b / 3), to = Math.floor(n * (b + 1) / 3);
            if (n < 2) continue;
            g.moveTo(V.X(q[from * 2]), V.Y(q[from * 2 + 1]));
            for (k = from + 1; k <= to && k < n; k++) g.lineTo(V.X(q[k * 2]), V.Y(q[k * 2 + 1]));
            if (b === 2) g.lineTo(V.X(P[i].x), V.Y(P[i].y));
          }
          g.stroke();
        }
        g.fillStyle = "#ffe3b8";
        for (i = 0; i < P.length; i++) { g.beginPath(); g.arc(V.X(P[i].x), V.Y(P[i].y), 1.7, 0, 7); g.fill(); }
        }
        var at = probe || [0, 0], e = 1e-3, du = (fx(at[0] + e, at[1]) - fx(at[0] - e, at[1])) / (2 * e), dv = (fy(at[0], at[1] + e) - fy(at[0], at[1] - e)) / (2 * e);
        var curl = (fy(at[0] + e, at[1]) - fy(at[0] - e, at[1]) - fx(at[0], at[1] + e) + fx(at[0], at[1] - e)) / (2 * e);
        if (probe) pen.ring(V.X(at[0]), V.Y(at[1]), 9, "#ffffff", 1.2, {alpha: 0.7});
        L.stat("at", AV.fixed(at[0], 1) + ", " + AV.fixed(at[1], 1)); L.stat("div", AV.fixed(du + dv, 2)); L.stat("curl", AV.fixed(curl, 2));
        L.stat("speed", AV.fixed(Math.hypot(fx(at[0], at[1]), fy(at[0], at[1])), 2));
      }
    };
  });

  // -- any function, with letters to move ------------------------------------------------------------------
  AV.lab("explorer", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-8, 8], y: [-4.6, 4.6], near: 60, far: 60}), f, names = ["x", "a", "b", "c", "d"], at = null;
    function build() {
      f = AV.expr.compile(L.p.f, names);
      ["a", "b", "c", "d"].forEach(function (k) { L.show(k, AV.expr.uses(f.tree, k)); });
      L.show("a", true);
    }
    function y(x) { return f.of([x, L.p.a, L.p.b, L.p.c, L.p.d]); }
    build();
    return {
      change: function (id) { if (id === "f" || id === "preset") build(); }, reset: build,
      hover: function (x) { at = x == null ? null : V.ix(x); L.dirty = true; },
      draw: function () {
        L.clear();
        V.grid(g, {});
        var F = [], last = NaN, px, x, v, area = 0;
        for (px = -2; px <= L.w + 2; px += 1.5) {
          x = V.ix(px); v = y(x);
          var Y = V.Y(v), jump = isFinite(last) && isFinite(Y) && Math.abs(Y - last) > L.h * 1.5;       // a pole, not a line
          if (jump || !isFinite(Y)) F.push(px, NaN);
          if (isFinite(Y)) F.push(px, AV.clamp(Y, -2e4, 2e4));
          last = Y;
        }
        if (L.p.area) {
          var x0 = 0, x1 = at == null ? 2 : at, n = 240, h = (x1 - x0) / n; g.beginPath(); g.moveTo(V.X(x0), V.Y(0));
          for (var i = 0; i <= n; i++) { v = y(x0 + h * i); if (!isFinite(v)) v = 0; g.lineTo(V.X(x0 + h * i), AV.clamp(V.Y(v), -2e4, 2e4)); area += v * h * (i === 0 || i === n ? 0.5 : 1); }
          g.lineTo(V.X(x1), V.Y(0)); g.closePath(); g.fillStyle = AV.rgba(TEAL, 0.2); g.fill();
        }
        pen.line(F, BLUE, 2.6, {glow: true});
        x = at == null ? 2 : at; v = y(x);
        var e = 1e-4 * Math.max(1, Math.abs(x)), m = (y(x + e) - y(x - e)) / (2 * e);
        if (isFinite(v)) {
          if (L.p.tangent && isFinite(m)) { var d = 260 / Math.hypot(V.kx, V.ky * m); pen.seg(V.X(x - d), V.Y(v - m * d), V.X(x + d), V.Y(v + m * d), AMBER, 1.8); }
          pen.seg(V.X(x), V.Y(v), V.X(x), V.Y(0), AV.INK.dim, 1, {dash: [3, 4]});
          pen.dot(V.X(x), V.Y(v), 5, "#ffffff", {ring: true});
        }
        L.stat("x", AV.fixed(x, 2)); L.stat("y", sci(v)); L.stat("slope", sci(m)); L.stat("area", L.p.area ? sci(area) : "–");
      }
    };
  });

  // -- derivative: the secant becomes the tangent -------------------------------------------------------------
  AV.lab("derivative", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-4.6, 4.6], y: [-3, 3.4], equal: false, near: 20, far: 12}), f, anim = null;
    function build() { f = AV.expr.compile(L.p.f, ["x"]); }
    function slope(x) { var e = 1e-4; return (f(x + e) - f(x - e)) / (2 * e); }
    build();
    L.grips = [{id: "point", at: function () { return [V.X(L.p.x), V.Y(f(L.p.x))]; }, to: function (x) { L.set("x", AV.clamp(+V.ix(x).toFixed(2), -4, 4)); }},
               {id: "second", at: function () { return L.p.h > 0.02 ? [V.X(L.p.x + L.p.h), V.Y(f(L.p.x + L.p.h))] : null; }, to: function (x) { L.set("h", AV.clamp(+(V.ix(x) - L.p.x).toFixed(2), 0.01, 3)); }}];
    return {
      change: function (id) { if (id === "f" || id === "preset") build(); }, reset: build,
      press: function () { if (anim) anim.stop(); var from = L.p.h < 0.4 ? 2.4 : L.p.h; anim = AV.tween(2600, function (p) { L.set("h", +Math.max(0.01, from * Math.pow(0.01 / from, p)).toFixed(3)); }, null, AV.ease.inOut); },
      draw: function () {
        L.clear();
        V.grid(g, {});
        var F = [], D = [], px, x = L.p.x, h = L.p.h, y0 = f(x), y1 = f(x + h), m = (y1 - y0) / h, exact = slope(x);
        for (px = 0; px <= L.w; px += 2) { var u = V.ix(px); F.push(px, AV.clamp(V.Y(f(u)), -1e4, 1e4)); D.push(px, AV.clamp(V.Y(slope(u)), -1e4, 1e4)); }
        if (L.p.curve) pen.line(D, VIOLET, 1.8, {alpha: 0.85});
        pen.line(F, BLUE, 2.6, {glow: true});
        function through(k, col, w, o) { pen.seg(0, V.Y(y0 + k * (V.ix(0) - x)), L.w, V.Y(y0 + k * (V.ix(L.w) - x)), col, w, o); }
        if (L.p.tangent) through(exact, TEAL, 1.4, {dash: [7, 6], alpha: 0.9});
        through(m, AMBER, 2);
        var A = [V.X(x), V.Y(y0)], B = [V.X(x + h), V.Y(y1)];
        if (B[0] - A[0] > 14) {
          pen.seg(A[0], A[1], B[0], A[1], "#dfe7ee", 1.2, {dash: [4, 4]}); pen.seg(B[0], A[1], B[0], B[1], "#dfe7ee", 1.2, {dash: [4, 4]});
          if (B[0] - A[0] > 40) { pen.text("h", (A[0] + B[0]) / 2, A[1] + (B[1] < A[1] ? 16 : -8), {align: "center", color: "#dfe7ee"}); pen.text("Δf", B[0] + 8, (A[1] + B[1]) / 2, {base: "middle", color: "#dfe7ee"}); }
          pen.grip(B[0], B[1], AMBER, L.held === L.grips[1] || L.near === L.grips[1]);
        }
        pen.grip(A[0], A[1], "#ffffff", L.held === L.grips[0] || L.near === L.grips[0]);
        L.stat("secant", AV.fixed(m, 3)); L.stat("exact", AV.fixed(exact, 3)); L.stat("gap", sci(Math.abs(m - exact)));
      }
    };
  });

  // -- integral: rectangles that close in on an area -----------------------------------------------------------
  AV.lab("integral", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-0.6, 6.6], y: [-1.8, 3.4], equal: false, near: 12, far: 8}), f, anim = null, exact = 0;
    function build() {
      f = AV.expr.compile(L.p.f, ["x"]);
      var n = 2000, a = L.p.a, b = L.p.b, h = (b - a) / n, s = f(a) + f(b);                       // Simpson, for comparison
      for (var i = 1; i < n; i++) s += f(a + h * i) * (i % 2 ? 4 : 2);
      exact = s * h / 3;
    }
    build();
    L.grips = [{id: "from", at: function () { return [V.X(L.p.a), V.Y(0)]; }, to: function (x) { L.set("a", AV.clamp(+V.ix(x).toFixed(1), 0, L.p.b - 0.2)); }},
               {id: "to", at: function () { return [V.X(L.p.b), V.Y(0)]; }, to: function (x) { L.set("b", AV.clamp(+V.ix(x).toFixed(1), L.p.a + 0.2, 6)); }}];
    return {
      change: build, reset: build,
      press: function () { if (anim) anim.stop(); anim = AV.tween(4200, function (p) { L.set("n", Math.max(1, Math.round(Math.pow(120, p)))); }, null, function (p) { return p; }); },
      draw: function () {
        L.clear();
        V.grid(g, {});
        var a = L.p.a, b = L.p.b, n = Math.round(L.p.n), h = (b - a) / n, sum = 0, F = [], i, px, rule = L.p.rule;
        for (i = 0; i < n; i++) {
          var x0 = a + i * h, x1 = x0 + h, y0 = f(x0), y1 = f(x1), y = rule === "left" ? y0 : rule === "right" ? y1 : rule === "middle" ? f((x0 + x1) / 2) : (y0 + y1) / 2;
          if (!isFinite(y)) continue;
          sum += y * h;
          var X = V.X(x0), W = V.X(x1) - X, gap = W > 7 ? 1 : 0, col = y >= 0 ? TEAL : ROSE;
          g.fillStyle = AV.rgba(col, 0.3); g.strokeStyle = AV.rgba(col, W > 4 ? 0.85 : 0.3); g.lineWidth = 1;
          g.beginPath();
          if (rule === "trapezoid") { g.moveTo(X + gap, V.Y(0)); g.lineTo(X + gap, V.Y(y0)); g.lineTo(X + W, V.Y(y1)); g.lineTo(X + W, V.Y(0)); g.closePath(); }
          else g.rect(X + gap, V.Y(Math.max(0, y)), W - gap, Math.abs(V.Y(y) - V.Y(0)));
          g.fill(); g.stroke();
        }
        for (px = 0; px <= L.w; px += 2) F.push(px, AV.clamp(V.Y(f(V.ix(px))), -1e4, 1e4));
        pen.line(F, BLUE, 2.6, {glow: true});
        L.grips.forEach(function (q, k) { var p = q.at(); pen.grip(p[0], p[1], AMBER, L.held === q || L.near === q); pen.text(k ? "b" : "a", p[0], p[1] + 28, {align: "center", size: 13, weight: 600, color: AV.INK.text}); });
        L.stat("sum", AV.fixed(sum, 4)); L.stat("exact", AV.fixed(exact, 4)); L.stat("error", sci(Math.abs(sum - exact)));
      }
    };
  });

  // -- unit circle -------------------------------------------------------------------------------------------
  AV.lab("unit_circle", function (L) {
    var g = L.canvas(), pen = L.pen, box = null;
    function set(deg) { L.set("angle", Math.round(((deg % 360) + 360) % 360 * 10) / 10); }
    L.grips = [{id: "angle", at: function () { if (!box) return null; var a = L.p.angle * Math.PI / 180; return [box.x + box.r * Math.cos(a), box.y - box.r * Math.sin(a)]; },
                to: function (x, y) { var d = Math.atan2(box.y - y, x - box.x) * 180 / Math.PI, near = Math.round(d / 15) * 15; set(Math.abs(d - near) < 2.4 ? near : d); }}];
    return {
      step: function (dt) { if (!L.held) set(L.p.angle + dt * 24); },
      draw: function () {
        L.clear();
        var W = L.w, H = L.h, wide = W > 620, r = Math.min(wide ? W * 0.2 : W * 0.34, H * 0.38), cx = wide ? r + 54 : W / 2, cy = H / 2, a = L.p.angle * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), i;
        box = {x: cx, y: cy, r: r};
        pen.seg(cx - r - 24, cy, cx + r + 24, cy, AV.INK.axis, 1); pen.seg(cx, cy - r - 24, cx, cy + r + 24, AV.INK.axis, 1);
        pen.ring(cx, cy, r, "#5c6a78", 1.4);
        for (i = 0; i < 24; i++) { var q = i * Math.PI / 12, m = i % 2 ? 4 : 7; pen.seg(cx + (r - m) * Math.cos(q), cy - (r - m) * Math.sin(q), cx + r * Math.cos(q), cy - r * Math.sin(q), "#5c6a78", 1); }
        g.beginPath(); g.moveTo(cx, cy); g.arc(cx, cy, r * 0.24, 0, -a, true); g.closePath(); g.fillStyle = AV.rgba(VIOLET, 0.24); g.fill();
        var px = cx + r * c, py = cy - r * s;
        pen.seg(cx, cy, px, py, "#e9eef4", 2);
        pen.seg(cx, cy, px, cy, AMBER, 3.4); pen.seg(px, cy, px, py, BLUE, 3.4);
        if (L.p.tangent && Math.abs(c) > 0.04) {
          var ty = cy - r * Math.tan(a), tx = cx + r;
          if (Math.abs(ty - cy) < H) { pen.seg(tx, cy, tx, ty, ROSE, 3); pen.seg(cx, cy, tx, ty, ROSE, 1, {dash: [4, 5], alpha: 0.6}); }
        }
        pen.grip(px, py, "#ffffff", L.held || L.near);
        if (wide) {                                  // the same height, unrolled along the angle
          var x0 = cx + r + 64, x1 = W - 20, k = (x1 - x0) / TAU, S = [], C = [];
          pen.seg(x0, cy, x1, cy, AV.INK.axis, 1); pen.seg(x0, cy - r, x0, cy + r, AV.INK.axis, 1);
          for (i = 0; i <= 160; i++) { var u = TAU * i / 160; S.push(x0 + u * k, cy - r * Math.sin(u)); C.push(x0 + u * k, cy - r * Math.cos(u)); }
          pen.line(C, AMBER, 1.6, {alpha: 0.55}); pen.line(S, BLUE, 2.2, {glow: true});
          var hx = x0 + (L.p.angle * Math.PI / 180) * k;
          pen.seg(px, py, hx, py, BLUE, 1, {dash: [3, 5], alpha: 0.7});
          pen.seg(hx, cy - r, hx, cy + r, "#ffffff", 1, {alpha: 0.15});
          pen.dot(hx, py, 5, BLUE, {ring: true}); pen.dot(hx, cy - r * c, 4, AMBER, {ring: true});
          ["0", "π/2", "π", "3π/2", "2π"].forEach(function (t, j) { pen.text(t, x0 + j * TAU / 4 * k, cy + 18, {align: "center", size: 12}); });
        }
        L.stat("deg", AV.fixed(L.p.angle, 1) + "°"); L.stat("rad", AV.fixed(L.p.angle / 180, 3) + " π"); L.stat("cos", AV.fixed(c, 3)); L.stat("sin", AV.fixed(s, 3));
        L.stat("tan", Math.abs(c) < 1e-3 ? "–" : AV.fixed(s / c, 3));
      }
    };
  });

  // -- Bézier curve built by sliding points --------------------------------------------------------------------
  AV.lab("bezier", function (L) {
    var g = L.canvas(), pen = L.pen, pts = [], t = 0, dir = 1;
    var SETS = {cubic: [[0.12, 0.78], [0.3, 0.14], [0.7, 0.12], [0.88, 0.78]], quadratic: [[0.14, 0.78], [0.5, 0.08], [0.86, 0.78]],
                loop: [[0.18, 0.72], [0.98, 0.1], [0.02, 0.1], [0.82, 0.72]], five: [[0.1, 0.5], [0.24, 0.08], [0.46, 0.92], [0.7, 0.08], [0.9, 0.6]]};
    function build() {
      pts = SETS[L.p.shape].map(function (p) { return p.slice(); });
      L.grips = pts.map(function (p) { return {id: "points", at: function () { return [p[0] * L.w, p[1] * L.h]; }, to: function (x, y) { p[0] = AV.clamp(x / L.w, 0.02, 0.98); p[1] = AV.clamp(y / L.h, 0.03, 0.97); }}; });
    }
    function levels(u) { var out = [pts.map(function (p) { return [p[0] * L.w, p[1] * L.h]; })]; while (out[out.length - 1].length > 1) { var a = out[out.length - 1], b = []; for (var i = 1; i < a.length; i++) b.push([AV.lerp(a[i - 1][0], a[i][0], u), AV.lerp(a[i - 1][1], a[i][1], u)]); out.push(b); } return out; }
    build();
    return {
      change: function (id, v) { if (id === "shape" || id === "preset") build(); if (id === "t") { t = v; L.play(false); } }, reset: function () { t = 0; build(); },
      step: function (dt) { t += dir * dt * 0.28; if (t > 1) { t = 1; dir = -1; } if (t < 0) { t = 0; dir = 1; } L.set("t", +t.toFixed(3), true); },
      draw: function () {
        L.clear();
        var C = [], D = [], i, u = L.p.t, cols = [AV.INK.dim, TEAL, VIOLET, AMBER, ROSE];
        for (i = 0; i <= 100; i++) { var q = levels(i / 100), e = q[q.length - 1][0]; C.push(e[0], e[1]); if (i / 100 <= u) D.push(e[0], e[1]); }
        pen.line(C, BLUE, 1.6, {alpha: 0.35});
        var S = levels(u);
        S.forEach(function (row, k) {
          if (row.length > 1) pen.line([].concat.apply([], row), cols[k % cols.length], k ? 1.6 : 1.2, {alpha: k ? 0.9 : 0.7, dash: k ? null : [5, 5]});
          if (k) row.forEach(function (p) { if (row.length > 1) pen.dot(p[0], p[1], 3.6, cols[k % cols.length], {ring: true}); });
        });
        var tip = S[S.length - 1][0];
        D.push(tip[0], tip[1]);
        pen.line(D, BLUE, 3.2, {glow: true});
        L.grips.forEach(function (q, k) { var p = q.at(); pen.grip(p[0], p[1], "#dfe7ee", L.held === q || L.near === q); pen.text("P" + k, p[0], p[1] - 18, {align: "center", size: 12.5, weight: 500, color: AV.INK.text}); });
        pen.dot(tip[0], tip[1], 6, "#ffffff", {glow: 4, ring: true});
        L.stat("t", AV.fixed(u, 2)); L.stat("degree", String(pts.length - 1));
      }
    };
  });

  // -- central limit theorem -----------------------------------------------------------------------------------
  AV.lab("central_limit", function (L) {
    var g = L.canvas(), pen = L.pen, bins = null, count = 0, sum = 0, sq = 0, falling = [], B = 61, unit = 0, join = 1, wide = 1 / 61, lo = 0, hi = 1;
    var DRAW = {dice: function (r) { return Math.floor(r() * 6) / 5; }, uniform: function (r) { return r(); }, skewed: function (r) { return Math.min(1, -Math.log(1 - r()) / 4); },
                two: function (r) { return r() < 0.5 ? r() * 0.25 : 0.75 + r() * 0.25; }, coin: function (r) { return r() < 0.5 ? 0 : 1; }};
    var KNOWN = {dice: [0.5, Math.sqrt(35 / 12) / 5], uniform: [0.5, Math.sqrt(1 / 12)], skewed: [0.2454, 0.2313], two: [0.5, 0.3819], coin: [0.5, 0.5]};
    /* One bar per average that can happen (or per few of them), so no bar holds more cases than the next:
       n dice give 5n + 1 averages, n coins n + 1; the other sources give any number. */
    function clear() {
      var n = Math.round(L.p.n);
      unit = L.p.source === "dice" ? 5 * n : L.p.source === "coin" ? n : 0;
      join = unit ? Math.ceil((unit + 1) / 61) : 1; B = unit ? Math.ceil((unit + 1) / join) : 61; wide = unit ? join / unit : 1 / 61;
      lo = unit ? -0.1 : -0.02; hi = 1 - lo;
      bins = new Float64Array(B); count = sum = sq = 0; falling = [];
    }
    function slot(m) { return AV.clamp(unit ? Math.floor(Math.round(m * unit) / join) : Math.floor(m * B), 0, B - 1); }
    function middle(i) { return unit ? (i * join + (join - 1) / 2) / unit : (i + 0.5) / B; }
    function mean() { var n = Math.round(L.p.n), f = DRAW[L.p.source], s = 0; for (var i = 0; i < n; i++) s += f(L.rnd); return s / n; }
    function add(m) { bins[slot(m)]++; count++; sum += m; sq += m * m; }
    clear();
    var due = 0;
    return {
      change: clear, reset: clear, press: clear,
      step: function (dt) {
        due += dt * L.p.rate;
        while (due >= 1) { due--; var m = mean(); if (falling.length < 60 && L.p.rate < 400) falling.push({m: m, y: 0, v: 0}); else add(m); }
        falling = falling.filter(function (q) { q.v += dt * 5; q.y += q.v * dt * 1.6; if (q.y >= 1) { add(q.m); return false; } return true; });
      },
      draw: function () {
        L.clear();
        var W = L.w, H = L.h, l = 14, r = W - 14, b = H - 26, t = 40, peak = 1, i, k = KNOWN[L.p.source], n = Math.round(L.p.n), sd = k[1] / Math.sqrt(n);
        var X = function (v) { return l + (v - lo) / (hi - lo) * (r - l); }, bw = Math.min(wide, 0.16) / (hi - lo) * (r - l), dice = L.p.source === "dice" ? 5 : 1;
        for (i = 0; i < B; i++) peak = Math.max(peak, bins[i]);
        // samples of the source, along the top: what one draw looks like
        var norm = count * wide / (sd * Math.sqrt(TAU));
        peak = Math.max(peak, norm, 8) * 1.1;
        for (i = 0; i < B; i++) { var h = (b - t) * bins[i] / peak; if (h > 0) { g.fillStyle = AV.rgba(BLUE, 0.75); g.beginPath(); g.roundRect(X(middle(i)) - bw / 2 + 1, b - h, Math.max(1, bw - 2), h, [Math.min(4, bw / 3), Math.min(4, bw / 3), 0, 0]); g.fill(); } }
        if (L.p.normal && count > 20) { var C = []; for (i = 0; i <= 240; i++) { var x = lo + (hi - lo) * i / 240, z = (x - k[0]) / sd; C.push(X(x), b - (b - t) * norm * Math.exp(-z * z / 2) / peak); } pen.line(C, AMBER, 2.2, {glow: true}); }
        falling.forEach(function (q) { pen.dot(X(middle(slot(q.m))), t - 14 + (b - t) * q.y, 3, "#e9f6ff", {glow: 3}); });
        pen.seg(l, b + 0.5, r, b + 0.5, AV.INK.axis, 1);
        (dice > 1 ? [0, 0.2, 0.4, 0.6, 0.8, 1] : [0, 0.25, 0.5, 0.75, 1]).forEach(function (v) { pen.text(String(dice > 1 ? Math.round(1 + v * 5) : v), X(v), b + 17, {align: "center", size: 11.5, color: AV.INK.dim}); });
        var m = count ? sum / count : 0;
        L.stat("count", AV.fmt(count)); L.stat("mean", count ? AV.fixed(dice > 1 ? 1 + 5 * m : m, 3) : "–"); L.stat("spread", count > 1 ? AV.fixed(dice * Math.sqrt(Math.max(0, sq / count - m * m)), 4) : "–"); L.stat("theory", AV.fixed(dice * sd, 4));
      }
    };
  });

  // -- pi from random points ----------------------------------------------------------------------------------
  AV.lab("monte_carlo", function (L) {
    var g = L.canvas(), pen = L.pen, inside = 0, all = 0, buf = document.createElement("canvas"), bg = buf.getContext("2d"), hist = [], due = 0, S = 480, side = 300, fresh = [];
    buf.width = buf.height = S * 2;
    function clear() { inside = all = 0; hist = []; fresh = []; bg.clearRect(0, 0, S * 2, S * 2); }
    return {
      change: function (id) { if (id !== "rate") clear(); }, reset: clear, press: clear,
      step: function (dt) {
        due += dt * L.p.rate;
        var n = Math.floor(due), q = S * 2 / side; due -= n;
        fresh = fresh.filter(function (f) { f.age += dt * 2.6; return f.age < 1; });
        for (var i = 0; i < n; i++) {
          var x = L.rnd(), y = L.rnd(), hit = x * x + y * y <= 1, r = q * (all < 1500 ? 1.5 : all < 9000 ? 1.05 : 0.7);
          all++; if (hit) inside++;
          bg.fillStyle = hit ? "rgba(143,208,255,.85)" : "rgba(255,143,177,.75)";
          bg.beginPath(); bg.arc(x * S * 2, (1 - y) * S * 2, r, 0, 7); bg.fill();
          if (fresh.length < 90) fresh.push({x: x, y: y, hit: hit, age: 0});
        }
        if (n && (hist.length < 2 || all > hist[hist.length - 2] * 1.012)) hist.push(all, 4 * inside / all);
      },
      draw: function () {
        L.clear();
        var wide = L.w > 640, s = Math.min(L.h - 16, wide ? L.w * 0.5 : L.w - 20), x0 = wide ? 8 : (L.w - s) / 2, y0 = (L.h - s) / 2;
        side = s;
        g.drawImage(buf, x0, y0, s, s);
        fresh.forEach(function (f) { pen.ring(x0 + f.x * s, y0 + (1 - f.y) * s, 2 + 9 * f.age, f.hit ? BLUE : ROSE, 1.4, {alpha: 0.8 * (1 - f.age)}); });
        g.strokeStyle = AV.INK.axis; g.lineWidth = 1; g.strokeRect(x0 + 0.5, y0 + 0.5, s, s);
        g.beginPath(); g.arc(x0, y0 + s, s, -Math.PI / 2, 0); pen.ink("#eaf6ff", 2, {glow: true});
        var est = all ? 4 * inside / all : 0;
        if (wide) {
          var l = x0 + s + 64, r = L.w - 16, t = y0 + 26, b = y0 + s - 26, lo = 2.9, hi = 3.4, most = Math.max(1000, all), Y = function (v) { return b - (AV.clamp(v, lo, hi) - lo) / (hi - lo) * (b - t); }, C = [];
          [3, 3.1, 3.2, 3.3].forEach(function (v) { pen.seg(l, Y(v), r, Y(v), AV.INK.grid, 1); pen.text(v.toFixed(1), l - 8, Y(v), {align: "right", base: "middle", size: 11, color: AV.INK.dim}); });
          pen.seg(l, Y(Math.PI), r, Y(Math.PI), AMBER, 1.5, {dash: [6, 4]}); pen.text("π = 3.14159", r, Y(Math.PI) - 8, {align: "right", size: 12, color: AV.INK.text});
          for (var i = 0; i < hist.length; i += 2) C.push(l + Math.log(Math.max(1, hist[i])) / Math.log(most) * (r - l), Y(hist[i + 1]));
          pen.line(C, BLUE, 2, {glow: true});
          pen.text(L.t("points (each step to the right is ten times more)~pontos (cada passo à direita é dez vezes mais)"), l, b + 20, {size: 11, color: AV.INK.dim});
        }
        L.stat("points", AV.fmt(all)); L.stat("inside", AV.fmt(inside)); L.stat("pi", all ? est.toFixed(5) : "–"); L.stat("error", all ? sci(Math.abs(est - Math.PI)) : "–");
      }
    };
  });

  // -- gradient descent on a landscape --------------------------------------------------------------------------
  AV.lab("gradient_descent", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-3.4, 3.4], y: [-2.5, 2.5], pan: false}), img = null, levels = null, key = "", runs = [], due = 0, lo = 0, hi = 1;
    var F = {
      bowl: function (x, y) { return 0.5 * x * x + 0.5 * y * y; }, valley: function (x, y) { return 0.12 * x * x + 1.4 * y * y; },
      banana: function (x, y) { var a = 1 - x, b = y + 0.6 - x * x; return Math.log(1 + a * a + 12 * b * b); },
      bumps: function (x, y) { return 0.18 * (x * x + y * y) + 0.9 * Math.sin(1.9 * x) * Math.cos(1.7 * y) + 1; }, saddle: function (x, y) { return 0.35 * x * x - 0.3 * y * y + 0.05 * y * y * y * y; }
    };
    var KINDS = [["sgd", BLUE], ["momentum", AMBER], ["adam", ROSE]];
    function f(x, y) { return F[L.p.surface](x, y); }
    function grad(x, y) { var e = 1e-4; return [(f(x + e, y) - f(x - e, y)) / (2 * e), (f(x, y + e) - f(x, y - e)) / (2 * e)]; }
    function start(x, y) { runs = KINDS.map(function (k) { return {kind: k[0], color: k[1], x: x, y: y, vx: 0, vy: 0, mx: 0, my: 0, n: 0, path: [x, y]}; }); }
    function paint() {
      var w = Math.round(L.w / 4), h = Math.round(L.h / 4), k = [L.p.surface, w, h].join();
      if (k === key || w < 4 || h < 4) return;
      key = k; img = document.createElement("canvas"); img.width = w; img.height = h;
      var c = img.getContext("2d"), d = c.createImageData(w, h), z = new Float32Array(w * h), i, j;
      lo = 1e9; hi = -1e9;
      for (j = 0; j < h; j++) for (i = 0; i < w; i++) { var v = f(V.ix((i + 0.5) / w * L.w), V.iy((j + 0.5) / h * L.h)); z[j * w + i] = v; lo = Math.min(lo, v); hi = Math.max(hi, v); }
      for (i = 0; i < w * h; i++) {
        var u = Math.pow((z[i] - lo) / (hi - lo), 0.6), q = AV.ramp(u * 0.72);
        for (j = 0; j < 3; j++) d.data[i * 4 + j] = q[j] * 0.46; d.data[i * 4 + 3] = 255;
      }
      c.putImageData(d, 0, 0);
      // level lines, as real curves
      levels = new Path2D();
      var at = d3.range(1, 20).map(function (n) { return lo + (hi - lo) * Math.pow(n / 20, 1 / 0.6); }), sx = L.w / w, sy = L.h / h;
      d3.contours().size([w, h]).thresholds(at)(z).forEach(function (m) { m.coordinates.forEach(function (poly) { poly.forEach(function (R) {
        for (var n = 0, up = true; n < R.length; n++) { var x = R[n][0], y = R[n][1]; if (x < 0.6 || y < 0.6 || x > w - 0.6 || y > h - 0.6) { up = true; continue; } if (up) levels.moveTo(x * sx, y * sy); else levels.lineTo(x * sx, y * sy); up = false; } }); }); });
    }
    start(-2.7, 1.9);
    return {
      change: function (id) { if (id !== "speed") { key = ""; var s = runs[0].path; start(s[0], s[1]); } }, reset: function () { key = ""; start(-2.7, 1.9); }, press: function () { start(AV.lerp(-3, 3, L.rnd()), AV.lerp(-2.2, 2.2, L.rnd())); },
      down: function (x, y) { start(V.ix(x), V.iy(y)); L.play(true); return true; }, move: function (x, y) { start(V.ix(x), V.iy(y)); }, cursor: function () { return "crosshair"; },
      step: function (dt) {
        due += dt * L.p.speed;
        while (due > 1) {
          due--;
          runs.forEach(function (r) {
            if (!L.p[r.kind] || r.n > 600) return;
            var q = grad(r.x, r.y), a = L.p.rate; r.n++;
            if (r.kind === "sgd") { r.x -= a * q[0]; r.y -= a * q[1]; }
            else if (r.kind === "momentum") { r.vx = 0.9 * r.vx - a * 0.35 * q[0]; r.vy = 0.9 * r.vy - a * 0.35 * q[1]; r.x += r.vx; r.y += r.vy; }
            else { r.mx = 0.9 * r.mx + 0.1 * q[0]; r.my = 0.9 * r.my + 0.1 * q[1]; r.vx = 0.999 * r.vx + 0.001 * q[0] * q[0]; r.vy = 0.999 * r.vy + 0.001 * q[1] * q[1];
              var c1 = 1 - Math.pow(0.9, r.n), c2 = 1 - Math.pow(0.999, r.n); r.x -= a * r.mx / c1 / (Math.sqrt(r.vx / c2) + 1e-8); r.y -= a * r.my / c1 / (Math.sqrt(r.vy / c2) + 1e-8); }
            r.x = AV.clamp(r.x, -30, 30); r.y = AV.clamp(r.y, -30, 30); r.path.push(r.x, r.y);
          });
        }
      },
      draw: function () {
        L.clear(); paint();
        g.imageSmoothingEnabled = true; g.drawImage(img, 0, 0, L.w, L.h);
        g.strokeStyle = "rgba(190,222,245,.17)"; g.lineWidth = 1; g.lineJoin = "round"; g.stroke(levels);
        runs.forEach(function (r) {
          if (!L.p[r.kind]) { L.stat(r.kind, "–"); return; }
          var P = new Float32Array(r.path.length); for (var i = 0; i < P.length; i += 2) { P[i] = V.X(r.path[i]); P[i + 1] = V.Y(r.path[i + 1]); }
          pen.line(P, r.color, 2.2, {glow: true}); for (i = 0; i < P.length && i < 120; i += 2) pen.dot(P[i], P[i + 1], 2, r.color);
          pen.dot(V.X(r.x), V.Y(r.y), 6, r.color, {ring: true, glow: 3}); L.stat(r.kind, AV.fixed(f(r.x, r.y), 3));
        });
        L.stat("steps", String(Math.max.apply(null, runs.map(function (r) { return r.n; }))));
      }
    };
  });

  // -- Mandelbrot and Julia sets ----------------------------------------------------------------------------------
  AV.lab("fractal", function (L) {
    var home = {mandelbrot: [-0.6, 0, 1.35], julia: [0, 0, 1.5]}, view = home.mandelbrot.slice(), want = view.slice(), X = L.gl(), prog = null, g = null, img = null, moving = 0;
    var FS = "uniform vec2 size,at,c;uniform float span,limit,julia,shift;vec3 pal(float t){vec3 a=vec3(.05,.09,.16),b=vec3(.18,.45,.8),d=vec3(.82,.95,1.),e=vec3(1.,.76,.42);" +
      "t=fract(t);return t<.4?mix(a,b,t/.4):t<.7?mix(b,d,(t-.4)/.3):t<.86?mix(d,e,(t-.7)/.16):mix(e,a,(t-.86)/.14);}" +
      "vec3 shade(vec2 p){vec2 z=julia>.5?p:vec2(0.),k=julia>.5?c:p;float n=0.,m=0.;for(int i=0;i<1200;i++){if(float(i)>=limit)break;z=vec2(z.x*z.x-z.y*z.y,2.*z.x*z.y)+k;m=dot(z,z);if(m>256.)break;n+=1.;}" +
      "if(m<=256.)return vec3(.012,.018,.026);float s=n+1.-log2(log2(m)*.5);return pal(s*.022+shift);}" +
      "void main(){vec3 s=vec3(0.);for(int i=0;i<4;i++){vec2 o=vec2(float(i&1),float(i>>1))*.5+.25;vec2 q=(gl_FragCoord.xy-.5+o-size*.5)/size.y*span*2.;s+=shade(at+q);}o_(s/4.);}";
    if (X) prog = X.pass(FS.replace("o_(s/4.)", "o=vec4(s/4.,1.)")); else g = L.canvas();
    var STOPS = [[0, 13, 23, 41], [0.4, 46, 115, 204], [0.7, 209, 242, 255], [0.86, 255, 194, 107], [1, 13, 23, 41]];
    function pal(t) { t = t - Math.floor(t); for (var i = 1; i < STOPS.length; i++) if (t <= STOPS[i][0]) { var a = STOPS[i - 1], b = STOPS[i], f = (t - a[0]) / (b[0] - a[0]); return [AV.lerp(a[1], b[1], f), AV.lerp(a[2], b[2], f), AV.lerp(a[3], b[3], f)]; } return [13, 23, 41]; }
    function cpu() {                                       // no graphics card: a small picture, scaled up
      var w = Math.min(260, Math.round(L.w / 3)), h = Math.round(w * L.h / L.w), c = document.createElement("canvas"), k = c.getContext("2d"), d, i, j;
      c.width = w; c.height = h; d = k.createImageData(w, h);
      for (j = 0; j < h; j++) for (i = 0; i < w; i++) {
        var px = view[0] + (i - w / 2) / h * 2 * view[2], py = view[1] - (j - h / 2) / h * 2 * view[2], x = L.p.set === "julia" ? px : 0, y = L.p.set === "julia" ? py : 0, cx = L.p.set === "julia" ? L.p.cx : px, cy = L.p.set === "julia" ? L.p.cy : py, n = 0;
        while (n < 120 && x * x + y * y < 16) { var t = x * x - y * y + cx; y = 2 * x * y + cy; x = t; n++; }
        var q = n >= 120 ? [3, 5, 7] : pal((n + 1 - Math.log2(Math.max(1, Math.log2(x * x + y * y) / 2))) * 0.022 + L.p.colour), o = (j * w + i) * 4; d.data[o] = q[0]; d.data[o + 1] = q[1]; d.data[o + 2] = q[2]; d.data[o + 3] = 255;
      }
      k.putImageData(d, 0, 0); return c;
    }
    var from = null;
    function iter() { return Math.round(L.p.detail + 46 * Math.max(0, Math.log2(1.35 / view[2]))); }
    function only() { L.show("cx", L.p.set === "julia"); L.show("cy", L.p.set === "julia"); }
    only();
    return {
      change: function (id) { if (id === "set" || id === "preset") { want = home[L.p.set].slice(); view = want.slice(); if (id === "preset" && L.preset === "seahorse") { want = [-0.7463, 0.1102, 0.005]; } if (id === "preset" && L.preset === "spiral") { want = [-0.761574, -0.0847596, 0.0011]; } } only(); img = null; },
      reset: function () { want = home[L.p.set].slice(); img = null; },
      down: function (x, y) { from = [x, y]; return true; },
      move: function (x, y) { var k = 2 * view[2] / L.h; want[0] = view[0] -= (x - from[0]) * k; want[1] = view[1] += (y - from[1]) * k; from = [x, y]; img = null; },
      wheel: function (d, x, y) {
        var f = Math.exp(AV.clamp(d, -120, 120) * 0.0022), k = 2 / L.h, px = want[0] + (x - L.w / 2) * k * want[2], py = want[1] - (y - L.h / 2) * k * want[2], s = AV.clamp(want[2] * f, 1.2e-5, 2.2);
        f = s / want[2]; want = [px + (want[0] - px) * f, py + (want[1] - py) * f, s]; return true;
      },
      busy: function () { return Math.abs(view[2] / want[2] - 1) > 0.002 || Math.hypot(view[0] - want[0], view[1] - want[1]) > want[2] * 0.002; },
      draw: function (dt) {
        var k = 1 - Math.exp(-dt * 6), z = Math.log(view[2]); view[2] = Math.exp(z + (Math.log(want[2]) - z) * k); view[0] += (want[0] - view[0]) * Math.min(1, k * 1.7); view[1] += (want[1] - view[1]) * Math.min(1, k * 1.7);
        if (X) X.draw(prog, null, {size: [L.glc.width, L.glc.height], at: [view[0], view[1]], c: [L.p.cx, L.p.cy], span: view[2], limit: iter(), julia: L.p.set === "julia", shift: L.p.colour});
        else { L.clear(); if (!img || this.busy()) img = cpu(); g.imageSmoothingEnabled = true; g.drawImage(img, 0, 0, L.w, L.h); }
        L.stat("zoom", AV.fmt(1.35 / view[2], view[2] < 0.1 ? 0 : 1) + "×"); L.stat("limit", String(iter())); L.stat("centre", AV.fixed(view[0], 5) + ", " + AV.fixed(view[1], 5));
      }
    };
  });
})();
