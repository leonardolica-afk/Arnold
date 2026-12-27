/* Labs: algorithms, living systems, learning and data. Everything here is computed step by step while it is
 * shown; nothing is a recording. Texts, limits and presets: arnold/visual/lab_catalog.py. Runtime: r_lab.js. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2;
  var BLUE = AV.GLOW[0], AMBER = AV.GLOW[1], TEAL = AV.GLOW[2], ROSE = AV.GLOW[3], VIOLET = AV.GLOW[4];

  // -- sorting -------------------------------------------------------------------------------------------------
  /* Each algorithm runs once on a copy and writes down what it does: ["c", i, j] compares two places,
     ["p", element, place, ...] puts elements into places, ["k", i] marks a place as finished. The lab plays
     that list back, so what is seen is exactly what the algorithm did. */
  var SORTS = {
    bubble: function (a, less, put, keep) { for (var n = a.length; n > 1; n--) { var moved = false; for (var i = 1; i < n; i++) if (less(i, i - 1)) { put(i, i - 1); moved = true; } keep(n - 1); if (!moved) break; } },
    insertion: function (a, less, put) { for (var i = 1; i < a.length; i++) for (var j = i; j > 0 && less(j, j - 1); j--) put(j, j - 1); },
    selection: function (a, less, put, keep) { for (var i = 0; i < a.length; i++) { var m = i; for (var j = i + 1; j < a.length; j++) if (less(j, m)) m = j; if (m !== i) put(i, m); keep(i); } },
    shell: function (a, less, put) { for (var gap = a.length >> 1; gap > 0; gap >>= 1) for (var i = gap; i < a.length; i++) for (var j = i; j >= gap && less(j, j - gap); j -= gap) put(j, j - gap); },
    quick: function (a, less, put, keep) {
      (function part(lo, hi) {
        if (lo >= hi) { if (lo === hi) keep(lo); return; }
        put(lo + ((hi - lo) >> 1), hi);                     // the middle one is the pivot, kept at the end
        var s = lo; for (var i = lo; i < hi; i++) if (less(i, hi)) { if (i !== s) put(i, s); s++; }
        put(s, hi); keep(s); part(lo, s - 1); part(s + 1, hi);
      })(0, a.length - 1);
    },
    heap: function (a, less, put, keep) {
      function sift(i, n) { for (;;) { var m = i, l = 2 * i + 1; if (l < n && less(m, l)) m = l; if (l + 1 < n && less(m, l + 1)) m = l + 1; if (m === i) return; put(i, m); i = m; } }
      for (var i = (a.length >> 1) - 1; i >= 0; i--) sift(i, a.length);
      for (var n = a.length - 1; n > 0; n--) { put(0, n); keep(n); sift(0, n); } keep(0);
    },
    merge: function (a, less, put, keep, write) {
      (function part(lo, hi) {
        if (hi - lo < 1) return; var mid = (lo + hi) >> 1; part(lo, mid); part(mid + 1, hi);
        var out = [], i = lo, j = mid + 1; while (i <= mid && j <= hi) out.push(less(j, i) ? a[j++] : a[i++]); while (i <= mid) out.push(a[i++]); while (j <= hi) out.push(a[j++]);
        write(lo, out);
      })(0, a.length - 1);
    }
  };
  AV.lab("sorting", function (L) {
    var g = L.canvas(), pen = L.pen, E = [], ops = [], at = 0, acc = 0, slot = [], hot = {}, done = [], C = 0, M = 0, party = 0;
    function deal() {
      var n = Math.round(L.p.count), i, v = [];
      for (i = 0; i < n; i++) v.push(L.p.order === "few" ? 1 + Math.floor(i / n * 5) * (n / 5) : i + 1);
      if (L.p.order === "reversed") v.reverse();
      else if (L.p.order === "nearly") for (i = 0; i < n / 8; i++) { var p = Math.floor(L.rnd() * (n - 2)), t = v[p]; v[p] = v[p + 2]; v[p + 2] = t; }
      else for (i = n - 1; i > 0; i--) { var j = Math.floor(L.rnd() * (i + 1)); t = v[i]; v[i] = v[j]; v[j] = t; }
      E = v.map(function (x, i) { return {v: x, x: i, y: 0, k: 0}; }); plan();
    }
    function plan() {
      var a = E.map(function (_, i) { return i; }), order = E.slice().sort(function (p, q) { return p.x - q.x; }).map(function (e) { return E.indexOf(e); });
      a = order; slot = a.slice(); ops = []; at = 0; C = M = 0; done = []; hot = {}; party = 0;
      var less = function (i, j) { ops.push(["c", i, j]); return E[a[i]].v < E[a[j]].v; };
      var put = function (i, j) { if (i === j) return; var t = a[i]; a[i] = a[j]; a[j] = t; ops.push(["p", a[i], i, a[j], j]); };
      var write = function (lo, out) { out.forEach(function (e, k) { a[lo + k] = e; ops.push(["p", e, lo + k]); }); };
      SORTS[L.p.algorithm](a, less, put, function (i) { ops.push(["k", i]); }, write);
      E.forEach(function (e, i) { e.y = e.v; });
    }
    deal();
    return {
      change: function (id) { if (id === "speed") return; deal(); L.play(true); }, press: function () { deal(); L.play(true); }, reset: deal,
      step: function (dt) {
        acc += dt * L.p.speed; var n = Math.floor(acc); acc -= n;
        while (n-- > 0 && at < ops.length) {
          var o = ops[at++]; if (o[0] === "c") { C++; hot = {a: o[1], b: o[2], c: AMBER}; } else if (o[0] === "p") { M++; hot = {a: o[2], b: o[4], c: ROSE}; for (var k = 1; k < o.length; k += 2) slot[o[k + 1]] = o[k]; } else { done[o[1]] = true; n++; }
        }
        if (at >= ops.length) { hot = {}; party = Math.min(1.4, party + dt * 1.1); }
        var place = {}; slot.forEach(function (e, i) { place[e] = i; }); var q = 1 - Math.exp(-dt * Math.max(14, L.p.speed / 3));
        E.forEach(function (e, i) { if (place[i] != null) e.x += (place[i] - e.x) * q; });
      },
      draw: function () {
        L.clear(); var n = E.length, w = (L.w - 24) / n, top = L.h * 0.9, big = 0, i; E.forEach(function (e) { big = Math.max(big, e.v); });
        var pos = {}; slot.forEach(function (e, i) { pos[e] = i; });
        E.forEach(function (e, i) {
          var h = Math.max(3, e.v / big * top), x = 12 + e.x * w, gap = w > 6 ? 2 : w > 3 ? 1 : 0, s = pos[i], c = hot.a === s || hot.b === s ? hot.c : at >= ops.length ? (s / n < party ? TEAL : BLUE) : done[s] ? TEAL : BLUE;
          g.globalAlpha = c === BLUE ? 0.55 + 0.4 * e.v / big : 1; g.fillStyle = c; g.beginPath(); g.roundRect(x + gap / 2, L.h - h, Math.max(1, w - gap), h + 6, Math.min(4, w / 3)); g.fill();
          if (w > 26) { g.globalAlpha = 1; pen.text(String(Math.round(e.v)), x + w / 2, L.h - h - 7, {align: "center", size: 12, color: AV.INK.soft}); }
        });
        g.globalAlpha = 1; L.stat("compare", AV.fmt(C)); L.stat("move", AV.fmt(M)); L.stat("done", Math.round(ops.length ? at / ops.length * 100 : 100) + " %");
      }
    };
  });

  // -- finding a way ------------------------------------------------------------------------------------------------
  AV.lab("pathfinding", function (L) {
    var g = L.canvas(), pen = L.pen, W = 0, H = 0, c = 20, ox = 0, oy = 0, wall = [], start = 0, goal = 0, seen = [], from = [], open = [], order = 0, found = false, over = false, way = [], drawn = 0, acc = 0, brush = null, last = -1;
    function shape(kind) {
      c = Math.max(13, Math.round(Math.min(L.w / 44, L.h / 22))); W = Math.max(11, Math.floor((L.w - 8) / c)); H = Math.max(7, Math.floor((L.h - 8) / c)); if (!(W % 2)) W--; if (!(H % 2)) H--; ox = (L.w - W * c) / 2; oy = (L.h - H * c) / 2; wall = new Uint8Array(W * H);
      var mid = (H >> 1) | 1, x, y, i; start = mid * W + (kind === "maze" ? 1 : Math.round(W * 0.14)); goal = mid * W + (kind === "maze" ? W - 2 : Math.round(W * 0.86));
      if (kind === "maze") {
        wall.fill(1); var st = [[1, 1]]; wall[W + 1] = 0;
        while (st.length) { var p = st[st.length - 1], n = [[2, 0], [-2, 0], [0, 2], [0, -2]].filter(function (d) { var X = p[0] + d[0], Y = p[1] + d[1]; return X > 0 && Y > 0 && X < W - 1 && Y < H - 1 && wall[Y * W + X]; }); if (!n.length) { st.pop(); continue; } var d = n[Math.floor(L.rnd() * n.length)]; wall[(p[1] + d[1] / 2) * W + p[0] + d[0] / 2] = 0; wall[(p[1] + d[1]) * W + p[0] + d[0]] = 0; st.push([p[0] + d[0], p[1] + d[1]]); }
        for (i = 0; i < W * H * 0.02; i++) { x = 1 + Math.floor(L.rnd() * (W - 2)); y = 1 + Math.floor(L.rnd() * (H - 2)); wall[y * W + x] = 0; }      // a few extra doors: more than one way through
      } else if (kind === "scatter") { for (i = 0; i < W * H; i++) wall[i] = L.rnd() < 0.27 ? 1 : 0; }
      else if (kind === "walls") { [0.3, 0.44, 0.58, 0.72].forEach(function (q, k) { x = Math.round(W * q); for (y = 0; y < H; y++) if (k % 2 ? y > 2 : y < H - 3) wall[y * W + x] = 1; }); }
      else if (kind === "trap") { x = Math.round(W * 0.66); for (y = 3; y < H - 3; y++) wall[y * W + x] = 1; for (i = Math.round(W * 0.34); i <= x; i++) { wall[3 * W + i] = 1; wall[(H - 4) * W + i] = 1; } }
      wall[start] = wall[goal] = 0; run();
    }
    function run() { seen = new Int32Array(W * H).fill(-1); from = new Int32Array(W * H).fill(-1); var G = new Float32Array(W * H).fill(1e9); run.g = G; G[start] = 0; open = [[0, start, 0]]; order = 0; found = over = false; way = []; drawn = 0; run.n = 0; L.dirty = true; if (!L.playing && !AV.quiet()) L.play(true); }
    function guess(i) { var dx = Math.abs(i % W - goal % W), dy = Math.abs(((i / W) | 0) - ((goal / W) | 0)); return L.p.diagonal ? Math.max(dx, dy) + 0.4142 * Math.min(dx, dy) : dx + dy; }
    function visit() {
      if (!open.length) { over = true; return; }
      var a = L.p.algorithm, k = 0, i; if (a === "depth") k = open.length - 1; else if (a !== "breadth") for (i = 1; i < open.length; i++) if (open[i][0] < open[k][0] || (open[i][0] === open[k][0] && open[i][2] > open[k][2])) k = i;
      var at = open.splice(k, 1)[0][1]; if (seen[at] >= 0) return visit(); seen[at] = order++;
      if (at === goal) { found = over = true; for (i = goal; i >= 0; i = from[i]) way.unshift(i); return; }
      var x = at % W, y = (at / W) | 0, D = L.p.diagonal ? [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, 1], [-1, -1], [1, -1]] : [[1, 0], [0, 1], [-1, 0], [0, -1]];
      D.forEach(function (d) { var X = x + d[0], Y = y + d[1], j = Y * W + X; if (X < 0 || Y < 0 || X >= W || Y >= H || wall[j] || seen[j] >= 0) return; if (d[0] && d[1] && (wall[y * W + X] || wall[Y * W + x])) return; var q = run.g[at] + Math.hypot(d[0], d[1]); if (a === "depth" || q < run.g[j] - 1e-6) { run.g[j] = q; from[j] = at; open.push([a === "dijkstra" ? q : a === "greedy" ? guess(j) : a === "astar" ? q + guess(j) : 0, j, q]); } });
    }
    function cell(x, y) { var X = Math.floor((x - ox) / c), Y = Math.floor((y - oy) / c); return X < 0 || Y < 0 || X >= W || Y >= H ? -1 : Y * W + X; }
    function mid(i) { return [ox + (i % W + 0.5) * c, oy + (((i / W) | 0) + 0.5) * c]; }
    shape(L.p.map);
    L.grips = [{id: "start", r: 16, at: function () { return mid(start); }, to: function (x, y) { var i = cell(x, y); if (i >= 0 && !wall[i] && i !== goal && i !== start) { start = i; run(); } }}, {id: "goal", r: 16, at: function () { return mid(goal); }, to: function (x, y) { var i = cell(x, y); if (i >= 0 && !wall[i] && i !== start && i !== goal) { goal = i; run(); } }}];
    var size = L.w + "x" + L.h;
    return {
      resize: function () { if (size !== L.w + "x" + L.h) { size = L.w + "x" + L.h; shape(L.p.map); } }, reset: function () { shape(L.p.map); }, press: function (id) { if (id === "again") run(); else shape(L.p.map); },
      change: function (id) { if (id === "map" || id === "preset") shape(L.p.map); else if (id !== "speed") run(); },
      down: function (x, y) { var i = cell(x, y); if (i < 0 || i === start || i === goal) return false; brush = wall[i] ? 0 : 1; wall[i] = brush; last = i; run(); return true; },
      move: function (x, y) { var i = cell(x, y); if (i >= 0 && i !== last && i !== start && i !== goal) { wall[i] = brush; last = i; run(); } }, up: function () { brush = null; }, cursor: function () { return "crosshair"; },
      step: function (dt) { acc += dt * L.p.speed; var n = Math.floor(acc); acc -= n; while (n-- > 0 && !over) visit(); if (found) drawn = Math.min(1, drawn + dt * 1.3); },
      draw: function () {
        L.clear(); var i, p, n = Math.max(40, order), a = L.p.algorithm;
        for (i = 0; i < W * H; i++) {
          p = [ox + (i % W) * c, oy + ((i / W) | 0) * c]; if (wall[i]) { g.fillStyle = "#33404c"; g.fillRect(p[0], p[1], c + 0.5, c + 0.5); continue; }
          if (seen[i] < 0) { g.fillStyle = "#10161d"; g.fillRect(p[0] + 0.5, p[1] + 0.5, c - 1, c - 1); continue; }
          var age = order - seen[i], t = 0.18 + 0.62 * seen[i] / n, q = AV.ramp(t), fresh = AV.clamp(1 - age / 26, 0, 1); g.fillStyle = "rgba(" + q.map(function (v) { return Math.round(v * 0.72 + 90 * fresh); }) + ",.92)"; g.fillRect(p[0] + 0.5, p[1] + 0.5, c - 1, c - 1);
        }
        if (!over) { g.fillStyle = AV.rgba(BLUE, 0.4); open.forEach(function (o) { if (seen[o[1]] < 0) g.fillRect(ox + (o[1] % W) * c + 0.5, oy + ((o[1] / W) | 0) * c + 0.5, c - 1, c - 1); }); }
        if (found) { var P = [], m = Math.max(2, Math.ceil(way.length * drawn)); for (i = 0; i < m && i < way.length; i++) { p = mid(way[i]); P.push(p[0], p[1]); } pen.line(P, "#ffe2a6", Math.max(3, c * 0.24), {glow: true}); }
        [[start, TEAL], [goal, ROSE]].forEach(function (q, k) { var p = mid(q[0]), h = L.held === L.grips[k] || L.near === L.grips[k]; pen.dot(p[0], p[1], c * (h ? 0.55 : 0.42), q[1], {glow: 3, ring: true}); });
        L.stat("visited", AV.fmt(order)); L.stat("length", found ? AV.fixed(run.g[goal], a && L.p.diagonal ? 1 : 0) : over ? L.t("no way~sem saída") : "…"); L.stat("waiting", over ? "–" : AV.fmt(open.length));
      }
    };
  });

  // -- the game of life ------------------------------------------------------------------------------------------------
  AV.lab("life", function (L) {
    var g = L.canvas(), W = 0, H = 0, A, B, glow, gen = 0, acc = 0, brush = null, img = document.createElement("canvas"), ic = img.getContext("2d"), alive = 0;
    var RULES = {conway: ["3", "23"], highlife: ["36", "23"], daynight: ["3678", "34678"], seeds: ["2", ""], maze: ["3", "12345"]};
    var ART = {
      glider: ["010", "001", "111"], pulsar: ["0011100011100", "0000000000000", "1000010100001", "1000010100001", "1000010100001", "0011100011100", "0000000000000", "0011100011100", "1000010100001", "1000010100001", "1000010100001", "0000000000000", "0011100011100"], acorn: ["0100000", "0001000", "1100111"],
      gun: ["000000000000000000000000100000000000", "000000000000000000000010100000000000", "000000000000110000001100000000000011", "000000000001000100001100000000000011", "110000000010000010001100000000000000", "110000000010001011000010100000000000", "000000000010000010000000100000000000", "000000000001000100000000000000000000", "000000000000110000000000000000000000"],
      ship: ["01001", "10000", "10001", "11110"]
    };
    function stamp(a, x, y) { a.forEach(function (r, j) { for (var i = 0; i < r.length; i++) if (r[i] === "1") A[((y + j + H) % H) * W + (x + i + W) % W] = 1; }); }
    function seed() {
      var c = L.p.cell; W = Math.max(20, Math.floor(L.w / c)); H = Math.max(14, Math.floor(L.h / c)); A = new Uint8Array(W * H); B = new Uint8Array(W * H); glow = new Float32Array(W * H); gen = 0; img.width = W; img.height = H;
      var s = L.p.pattern, x = W >> 1, y = H >> 1, i;
      if (s === "random") for (i = 0; i < W * H; i++) A[i] = L.rnd() < 0.24 ? 1 : 0;
      else if (s === "gun") stamp(ART.gun, Math.max(2, Math.round(W * 0.14)), Math.max(2, Math.round(H * 0.2)));
      else if (s === "pulsar") { for (i = -1; i <= 1; i++) stamp(ART.pulsar, x - 6 + i * 22, y - 6); } else if (s === "acorn") stamp(ART.acorn, x - 3, y - 1);
      else for (i = 0; i < 9; i++) stamp(i % 3 ? ART.glider : ART.ship, Math.floor(L.rnd() * W * 0.7), Math.floor(L.rnd() * H * 0.8));
      count();
    }
    function count() { alive = 0; for (var i = 0; i < A.length; i++) { alive += A[i]; if (A[i]) glow[i] = 1; } }
    function next() {
      var r = RULES[L.p.rule], b = 0, s = 0, i, x, y; r[0].split("").forEach(function (n) { if (n) b |= 1 << +n; }); r[1].split("").forEach(function (n) { if (n) s |= 1 << +n; });
      for (y = 0; y < H; y++) { var u = ((y + H - 1) % H) * W, m = y * W, d = ((y + 1) % H) * W; for (x = 0; x < W; x++) { var l = x ? x - 1 : W - 1, q = x === W - 1 ? 0 : x + 1, n = A[u + l] + A[u + x] + A[u + q] + A[m + l] + A[m + q] + A[d + l] + A[d + x] + A[d + q]; B[m + x] = ((A[m + x] ? s : b) >> n) & 1; } }
      var t = A; A = B; B = t; gen++;
    }
    seed();
    var size = L.w + "x" + L.h;
    function paint(x, y) { var X = Math.floor(x / L.w * W), Y = Math.floor(y / L.h * H); if (X >= 0 && Y >= 0 && X < W && Y < H) { A[Y * W + X] = brush; count(); } }
    return {
      resize: function () { if (size !== L.w + "x" + L.h) { size = L.w + "x" + L.h; seed(); } }, change: function (id) { if (id === "pattern" || id === "cell" || id === "preset") seed(); }, reset: seed, press: function (id) { if (id === "clear") { A.fill(0); glow.fill(0); gen = 0; count(); } else { next(); count(); } },
      down: function (x, y) { brush = A[Math.floor(y / L.h * H) * W + Math.floor(x / L.w * W)] ? 0 : 1; paint(x, y); return true; }, move: paint, up: function () { brush = null; }, cursor: function () { return "crosshair"; },
      step: function (dt) { acc += dt * L.p.speed; var n = Math.min(12, Math.floor(acc)); acc -= Math.floor(acc); while (n-- > 0) next(); var k = Math.exp(-dt * 2.6); for (var i = 0; i < glow.length; i++) glow[i] = A[i] ? 1 : glow[i] * k; alive = 0; for (i = 0; i < A.length; i++) alive += A[i]; },
      draw: function () {
        L.clear(); var im = ic.createImageData(W, H), d = im.data, i, cw = L.w / W, ch = L.h / H;
        for (i = 0; i < A.length; i++) { var o = i * 4, v = glow[i]; if (A[i]) { d[o] = 176; d[o + 1] = 230; d[o + 2] = 255; } else { var c = AV.ramp(v * 0.55); d[o] = c[0]; d[o + 1] = c[1]; d[o + 2] = c[2]; } d[o + 3] = A[i] ? 255 : v < 0.02 ? 0 : 235 * Math.min(1, v * 1.5); }
        ic.putImageData(im, 0, 0); g.imageSmoothingEnabled = false; g.drawImage(img, 0, 0, L.w, L.h);
        if (cw > 5) { g.strokeStyle = "#0a0e13"; g.lineWidth = 1; g.beginPath(); for (i = 1; i < W; i++) { g.moveTo(Math.round(i * cw) + 0.5, 0); g.lineTo(Math.round(i * cw) + 0.5, L.h); } for (i = 1; i < H; i++) { g.moveTo(0, Math.round(i * ch) + 0.5); g.lineTo(L.w, Math.round(i * ch) + 0.5); } g.stroke(); }
        L.stat("generation", AV.fmt(gen)); L.stat("alive", AV.fmt(alive)); L.stat("cells", W + " × " + H);
      }
    };
  });

  // -- an epidemic -------------------------------------------------------------------------------------------------------
  AV.lab("epidemic", function (L) {
    var g = L.canvas(), pen = L.pen, P = [], hist = [], day = 0, last = 0, caused = [], R = 0, COL = {S: BLUE, I: ROSE, R: "#7f8f9f", V: TEAL};
    function start() {
      P = []; hist = []; day = last = 0; caused = []; R = 0; var n = Math.round(L.p.people);
      for (var i = 0; i < n; i++) { var a = L.rnd() * TAU; P.push({x: L.rnd(), y: L.rnd(), a: a, s: L.rnd() * 100 < L.p.vaccinated ? "V" : "S", t: 0, gave: 0, still: L.rnd() * 100 < L.p.distance}); }
      for (i = 0; i < 4; i++) { P[i].s = "I"; P[i].t = 0; P[i].still = false; P[i].x = 0.3 + 0.4 * L.rnd(); P[i].y = 0.3 + 0.4 * L.rnd(); } note();
    }
    function tally() { var c = {S: 0, I: 0, R: 0, V: 0}; P.forEach(function (p) { c[p.s]++; }); return c; }
    function note() { var c = tally(); hist.push([c.I, c.S, c.V, c.R]); if (hist.length > 1200) hist = hist.filter(function (_, i) { return i % 2 === 0; }); }
    function area() { var h = Math.max(70, L.h * 0.3), top = 30; return {w: L.w, h: L.h - h - 14 - top, top: top, y: L.h - h, ch: h}; }     // the legend has the top row to itself
    start();
    return {
      change: function (id) { if (id === "people" || id === "vaccinated" || id === "preset") start(); else if (id === "distance") P.forEach(function (p) { p.still = L.rnd() * 100 < L.p.distance; }); }, reset: start, press: start,
      step: function (dt) {
        var A = area(), d = dt * L.p.speed * 1.6, r = 11, cells = {}, sick = []; day += d;
        P.forEach(function (p, i) {
          if (!p.still) { p.a += (L.rnd() - 0.5) * 5 * d; var v = 34 * d; p.x += Math.cos(p.a) * v / A.w * 2.6; p.y += Math.sin(p.a) * v / A.h * 2.6; if (p.x < 0.01 || p.x > 0.99) { p.a = Math.PI - p.a; p.x = AV.clamp(p.x, 0.01, 0.99); } if (p.y < 0.02 || p.y > 0.98) { p.a = -p.a; p.y = AV.clamp(p.y, 0.02, 0.98); } }
          if (p.s === "I") { p.t += d; sick.push(p); if (p.t > L.p.days) { p.s = "R"; caused.push(p.gave); if (caused.length > 40) caused.shift(); } } else if (p.s === "S") { var k = ((p.x * A.w / r) | 0) + ":" + ((p.y * A.h / r) | 0); (cells[k] = cells[k] || []).push(p); }
        });
        sick.forEach(function (p) { var cx = (p.x * A.w / r) | 0, cy = (p.y * A.h / r) | 0; for (var i = -1; i <= 1; i++) for (var j = -1; j <= 1; j++) (cells[(cx + i) + ":" + (cy + j)] || []).forEach(function (q) { if (q.s === "S" && Math.hypot((q.x - p.x) * A.w, (q.y - p.y) * A.h) < r && L.rnd() < 1 - Math.exp(-L.p.spread * d)) { q.s = "I"; q.t = 0; q.flash = 1; p.gave++; } }); });
        if (day - last > 0.25) { last = day; note(); }
        if (caused.length) R = caused.reduce(function (a, b) { return a + b; }, 0) / caused.length;
      },
      draw: function () {
        L.clear(); var A = area(), n = P.length, s = n > 900 ? 2.1 : 2.8;
        ["S", "V", "R", "I"].forEach(function (k) { g.fillStyle = COL[k]; g.globalAlpha = k === "R" ? 0.6 : 0.95; g.beginPath(); P.forEach(function (p) { if (p.s === k) { var x = p.x * A.w, y = A.top + p.y * A.h; g.moveTo(x + s, y); g.arc(x, y, s, 0, 7); } }); g.fill(); }); g.globalAlpha = 1;
        P.forEach(function (p) { if (p.flash > 0) { pen.ring(p.x * A.w, A.top + p.y * A.h, 4 + 12 * (1 - p.flash), ROSE, 1.4, {alpha: p.flash}); p.flash -= 0.035; } });
        var X = function (i) { return i / Math.max(60, hist.length - 1) * L.w; }, base = new Float32Array(hist.length);
        [[0, ROSE], [1, BLUE], [2, TEAL], [3, "#5c6a77"]].forEach(function (q) { g.beginPath(); for (var i = 0; i < hist.length; i++) g[i ? "lineTo" : "moveTo"](X(i), L.h - base[i] / n * A.ch); for (i = hist.length - 1; i >= 0; i--) { base[i] += hist[i][q[0]]; g.lineTo(X(i), L.h - base[i] / n * A.ch); } g.closePath(); g.fillStyle = AV.rgba(q[1], q[0] ? 0.34 : 0.85); g.fill(); });
        pen.seg(0, A.y - 0.5, L.w, A.y - 0.5, AV.INK.line, 1); var c = tally(), peak = 0; hist.forEach(function (h) { peak = Math.max(peak, h[0]); });
        L.stat("day", AV.fixed(day, 0)); L.stat("sick", AV.fmt(c.I)); L.stat("peak", AV.fixed(peak / n * 100, 0) + " %"); L.stat("rate", caused.length > 3 ? AV.fixed(R, 2) : "–"); L.stat("total", AV.fixed((c.I + c.R) / n * 100, 0) + " %");
      }
    };
  });

  // -- a neural network that learns while you watch --------------------------------------------------------------------------
  AV.lab("neural_net", function (L) {
    var g = L.canvas(), pen = L.pen, net = null, D = [], epoch = 0, loss = 1, acc = 0, curve = [], map = document.createElement("canvas"), mc = map.getContext("2d"), K = 56, fresh = 0;
    var ACT = {tanh: [Math.tanh, function (y) { return 1 - y * y; }], relu: [function (x) { return x > 0 ? x : 0.03 * x; }, function (y) { return y > 0 ? 1 : 0.03; }], sigmoid: [function (x) { return 1 / (1 + Math.exp(-x)); }, function (y) { return y * (1 - y); }]};
    function data() {
      D = []; var r = L.rnd, n = 220, z = L.p.noise * 0.42, k = L.p.data;
      for (var i = 0; i < n; i++) {
        var c = i % 2, x, y, a, q;
        if (k === "circle") { a = r() * TAU; q = c ? 0.34 * Math.sqrt(r()) : 0.62 + 0.28 * r(); x = q * Math.cos(a); y = q * Math.sin(a); }
        else if (k === "xor") { x = r() * 1.7 - 0.85; y = r() * 1.7 - 0.85; x += x > 0 ? 0.06 : -0.06; y += y > 0 ? 0.06 : -0.06; c = x * y > 0 ? 1 : 0; }
        else if (k === "spiral") { q = i / n; a = q * 1.72 * TAU + (c ? Math.PI : 0); x = (0.08 + 0.84 * q) * Math.sin(a); y = (0.08 + 0.84 * q) * Math.cos(a); }
        else if (k === "moons") { a = r() * Math.PI; x = c ? 0.5 - 0.56 * Math.cos(a) - 0.22 : 0.56 * Math.cos(a) - 0.26; y = c ? 0.2 - 0.6 * Math.sin(a) : 0.6 * Math.sin(a) - 0.16; }
        else { x = (c ? 0.42 : -0.42) + 0.22 * AV.gauss(r); y = (c ? 0.4 : -0.4) + 0.22 * AV.gauss(r); }
        D.push([x + z * AV.gauss(r) * 0.5, y + z * AV.gauss(r) * 0.5, c]);
      }
    }
    function build() {
      var s = [2], i, j, k; for (i = 0; i < Math.round(L.p.layers); i++) s.push(Math.round(L.p.neurons)); s.push(1); net = {s: s, w: [], m: [], v: [], a: [], d: []}; epoch = 0; curve = []; fresh = 0;
      for (i = 0; i < s.length; i++) { net.a.push(new Float64Array(s[i])); net.d.push(new Float64Array(s[i])); }
      for (i = 1; i < s.length; i++) { var n = (s[i - 1] + 1) * s[i], w = new Float64Array(n); for (j = 0; j < n; j++) w[j] = AV.gauss(L.rnd) * Math.sqrt(1.6 / (s[i - 1] + 1)); net.w.push(w); net.m.push(new Float64Array(n)); net.v.push(new Float64Array(n)); } net.t = 0; judge();
    }
    function run(x, y) {                                    // forward: each layer is a weighted sum, then a bend
      var a = net.a, f = ACT[L.p.activation][0]; a[0][0] = x; a[0][1] = y;
      for (var l = 1; l < net.s.length; l++) { var n = net.s[l - 1], w = net.w[l - 1], top = l === net.s.length - 1; for (var j = 0; j < net.s[l]; j++) { var o = j * (n + 1), z = w[o + n]; for (var i = 0; i < n; i++) z += w[o + i] * a[l - 1][i]; a[l][j] = top ? 1 / (1 + Math.exp(-z)) : f(z); } }
      return a[net.s.length - 1][0];
    }
    function learn(times) {                                 // backward: the error is shared out, Adam moves the weights
      var g1 = net.w.map(function (w) { return new Float64Array(w.length); }), df = ACT[L.p.activation][1], B = 24, l, i, j, q;
      while (times--) {
        g1.forEach(function (x) { x.fill(0); });
        for (var b = 0; b < B; b++) {
          var p = D[(L.rnd() * D.length) | 0], top = net.s.length - 1; net.d[top][0] = run(p[0], p[1]) - p[2];
          for (l = top; l > 0; l--) { var n = net.s[l - 1], w = net.w[l - 1]; if (l > 1) net.d[l - 1].fill(0); for (j = 0; j < net.s[l]; j++) { var o = j * (n + 1), e = net.d[l][j]; for (i = 0; i < n; i++) { g1[l - 1][o + i] += e * net.a[l - 1][i]; if (l > 1) net.d[l - 1][i] += e * w[o + i] * df(net.a[l - 1][i]); } g1[l - 1][o + n] += e; } }
        }
        net.t++; var c1 = 1 - Math.pow(0.9, net.t), c2 = 1 - Math.pow(0.999, net.t);
        for (l = 0; l < net.w.length; l++) for (q = 0; q < net.w[l].length; q++) { var G = g1[l][q] / B; net.m[l][q] = 0.9 * net.m[l][q] + 0.1 * G; net.v[l][q] = 0.999 * net.v[l][q] + 0.001 * G * G; net.w[l][q] -= L.p.rate * net.m[l][q] / c1 / (Math.sqrt(net.v[l][q] / c2) + 1e-8); }
        epoch += B / D.length;
      }
    }
    function judge() { var s = 0, ok = 0; D.forEach(function (p) { var y = AV.clamp(run(p[0], p[1]), 1e-6, 1 - 1e-6); s -= p[2] ? Math.log(y) : Math.log(1 - y); ok += (y > 0.5) === (p[2] === 1) ? 1 : 0; }); loss = s / D.length; acc = ok / D.length; }
    function start() { data(); build(); }
    start();
    return {
      change: function (id) { if (id === "rate" || id === "speed") return; if (id === "data" || id === "noise" || id === "preset") data(); build(); }, reset: start, press: function () { L.rnd = AV.random(Math.floor(Math.random() * 1e6)); build(); },
      step: function () { learn(Math.round(L.p.speed)); if (++fresh % 6 === 0) { judge(); curve.push(loss); if (curve.length > 700) curve = curve.filter(function (_, i) { return i % 2; }); } },
      draw: function () {
        L.clear(); var side = Math.min(L.h - 8, L.w * 0.44), x0 = L.w - side - 46, y0 = (L.h - side) / 2, i, j, l, im;
        if (map.width !== K) { map.width = map.height = K; } im = mc.createImageData(K, K); var A = AV.rgb("#2f78c4"), B = AV.rgb("#c77f31"), Z = AV.rgb("#0d1319");
        for (j = 0; j < K; j++) for (i = 0; i < K; i++) { var y = run((i + 0.5) / K * 2.2 - 1.1, 1.1 - (j + 0.5) / K * 2.2), q = Math.abs(y - 0.5) * 2, c = y > 0.5 ? B : A, o = (j * K + i) * 4; for (l = 0; l < 3; l++) im.data[o + l] = Z[l] + (c[l] - Z[l]) * q * 0.72; im.data[o + 3] = 255; }
        mc.putImageData(im, 0, 0); g.save(); g.beginPath(); g.roundRect(x0, y0, side, side, 10); g.clip(); g.imageSmoothingEnabled = true; g.drawImage(map, x0, y0, side, side);
        D.forEach(function (p) { pen.dot(x0 + (p[0] + 1.1) / 2.2 * side, y0 + (1.1 - p[1]) / 2.2 * side, Math.max(2.2, side / 110), p[2] ? "#ffd9a0" : "#a9d8ff", {}); }); g.restore();
        // the network itself: width and colour are the weights
        var w = x0 - 26, n = net.s.length, pos = net.s.map(function (s, l) { var a = []; for (var k = 0; k < s; k++) a.push([28 + (w - 52) * l / (n - 1), 26 + (L.h * 0.74 - 40) * (s === 1 ? 0.5 : (k + 0.5) / s)]); return a; });
        for (l = 1; l < n; l++) for (j = 0; j < net.s[l]; j++) for (i = 0; i < net.s[l - 1]; i++) { var v = net.w[l - 1][j * (net.s[l - 1] + 1) + i], m = Math.min(1, Math.abs(v) / 2.4), a = pos[l - 1][i], b = pos[l][j], h = (b[0] - a[0]) * 0.45; g.beginPath(); g.moveTo(a[0], a[1]); g.bezierCurveTo(a[0] + h, a[1], b[0] - h, b[1], b[0], b[1]); pen.ink(v > 0 ? AMBER : BLUE, 0.5 + 3 * m, {alpha: 0.12 + 0.7 * m}); }
        var r = Math.min(11, L.h * 0.3 / Math.max.apply(null, net.s)); pos.forEach(function (c, l) { c.forEach(function (p, k) { pen.dot(p[0], p[1], r, l === n - 1 ? "#f1f4f7" : "#1b2530", {ring: true}); pen.ring(p[0], p[1], r, "#8fa2b4", 1.3); if (!l) pen.text(k ? "y" : "x", p[0], p[1] + 0.5, {align: "center", base: "middle", size: 11.5, halo: false, color: AV.INK.text}); }); });
        var cy = L.h * 0.8, ch = L.h * 0.17, C = [], big = 0.75; curve.forEach(function (v, i) { C.push(28 + (w - 52) * i / Math.max(60, curve.length - 1), cy + ch * (1 - Math.min(1, v / big))); }); pen.seg(28, cy + ch, w - 24, cy + ch, AV.INK.line, 1); pen.line(C, TEAL, 1.8); pen.text(L.t("error~erro"), 28, cy + 2, {size: 11.5, color: AV.INK.soft});
        L.stat("epoch", AV.fmt(Math.floor(epoch))); L.stat("loss", AV.fixed(loss, 3)); L.stat("accuracy", AV.fixed(acc * 100, 0) + " %"); L.stat("weights", AV.fmt(net.w.reduce(function (s, w) { return s + w.length; }, 0)));
      }
    };
  });

  // -- a flock --------------------------------------------------------------------------------------------------------------
  AV.lab("boids", function (L) {
    var g = L.canvas(), n = 0, X, Y, U, V, hawk = null, order = 0;
    function start() { n = Math.round(L.p.count); X = new Float32Array(n); Y = new Float32Array(n); U = new Float32Array(n); V = new Float32Array(n); for (var i = 0; i < n; i++) { var a = L.rnd() * TAU; X[i] = L.rnd() * L.w; Y[i] = L.rnd() * L.h; U[i] = Math.cos(a) * 90; V[i] = Math.sin(a) * 90; } }
    start();
    return {
      change: function (id) { if (id === "count" || id === "preset") { if (Math.round(L.p.count) !== n) start(); } }, reset: start, press: function () { for (var i = 0; i < n; i++) { var a = L.rnd() * TAU; U[i] = Math.cos(a) * 160; V[i] = Math.sin(a) * 160; } },
      hover: function (x, y) { hawk = x == null ? null : [x, y]; }, cursor: function () { return "crosshair"; },
      step: function (dt) {
        dt = Math.min(dt, 0.033); var R = L.p.sight, r2 = R * R, near = R * 0.42, n2 = near * near, W = Math.ceil(L.w / R) + 1, H = Math.ceil(L.h / R) + 1, head = new Int32Array(W * H).fill(-1), next = new Int32Array(n), i, c, sx = 0, sy = 0, fast = 150 * L.p.speed;
        for (i = 0; i < n; i++) { c = AV.clamp((Y[i] / R) | 0, 0, H - 1) * W + AV.clamp((X[i] / R) | 0, 0, W - 1); next[i] = head[c]; head[c] = i; }
        for (i = 0; i < n; i++) {
          var cx = AV.clamp((X[i] / R) | 0, 0, W - 1), cy = AV.clamp((Y[i] / R) | 0, 0, H - 1), k = 0, ax = 0, ay = 0, mx = 0, my = 0, vx = 0, vy = 0;
          for (var a = Math.max(0, cx - 1); a <= Math.min(W - 1, cx + 1); a++) for (var b = Math.max(0, cy - 1); b <= Math.min(H - 1, cy + 1); b++) for (var j = head[b * W + a]; j >= 0; j = next[j]) { if (j === i || k > 40) continue; var dx = X[j] - X[i], dy = Y[j] - Y[i], d = dx * dx + dy * dy; if (d > r2) continue; k++; mx += dx; my += dy; vx += U[j]; vy += V[j]; if (d < n2) { var q = 1 - Math.sqrt(d) / near, l = Math.sqrt(d) + 0.01; ax -= dx / l * q * 900 * L.p.separation; ay -= dy / l * q * 900 * L.p.separation; } }
          if (k) { ax += mx / k * 4.2 * L.p.cohesion + (vx / k - U[i]) * 3.4 * L.p.alignment; ay += my / k * 4.2 * L.p.cohesion + (vy / k - V[i]) * 3.4 * L.p.alignment; }
          if (hawk) { var hx = X[i] - hawk[0], hy = Y[i] - hawk[1], hd = Math.hypot(hx, hy) + 1; if (hd < 130) { var f = (L.p.pointer === "scare" ? 1 : -0.6) * (1 - hd / 130) * 2600; ax += hx / hd * f; ay += hy / hd * f; } }
          var e = 60; if (X[i] < e) ax += (e - X[i]) * 14; if (X[i] > L.w - e) ax -= (X[i] - L.w + e) * 14; if (Y[i] < e) ay += (e - Y[i]) * 14; if (Y[i] > L.h - e) ay -= (Y[i] - L.h + e) * 14;
          U[i] += ax * dt; V[i] += ay * dt; var s = Math.hypot(U[i], V[i]) || 1, want = AV.clamp(s, fast * 0.6, fast * 1.25); U[i] *= want / s; V[i] *= want / s; sx += U[i] / want; sy += V[i] / want;
        }
        for (i = 0; i < n; i++) { X[i] += U[i] * dt; Y[i] += V[i] * dt; } order = Math.hypot(sx, sy) / n;
      },
      draw: function () {
        L.clear(); var B = [[], [], [], [], [], []], z = n > 700 ? 5 : 6.5, i; for (i = 0; i < n; i++) B[Math.floor((Math.atan2(V[i], U[i]) / TAU + 1) % 1 * 6)].push(i);
        B.forEach(function (list, k) { g.fillStyle = [BLUE, TEAL, "#b9ecff", VIOLET, "#7fa8ff", "#cfe6f7"][k]; g.beginPath(); list.forEach(function (i) { var s = Math.hypot(U[i], V[i]) || 1, c = U[i] / s, d = V[i] / s; g.moveTo(X[i] + c * z * 1.25, Y[i] + d * z * 1.25); g.lineTo(X[i] - c * z * 0.8 - d * z * 0.55, Y[i] - d * z * 0.8 + c * z * 0.55); g.lineTo(X[i] - c * z * 0.35, Y[i] - d * z * 0.35); g.lineTo(X[i] - c * z * 0.8 + d * z * 0.55, Y[i] - d * z * 0.8 - c * z * 0.55); g.closePath(); }); g.fill(); });
        if (hawk) L.pen.ring(hawk[0], hawk[1], 14, L.p.pointer === "scare" ? ROSE : AMBER, 1.4, {alpha: 0.7});
        L.stat("birds", AV.fmt(n)); L.stat("order", AV.fixed(order * 100, 0) + " %"); L.stat("sight", AV.fixed(L.p.sight, 0) + " px");
      }
    };
  });

  // -- a line through points you can move -----------------------------------------------------------------------------------------
  AV.lab("regression", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-0.6, 10.6], y: [-0.8, 10.8], equal: false, pad: [6, 6, 6, 6]}), P = [], fit = [], show = [];
    var SET = {line: function (x, r) { return 1.2 + 0.78 * x + r() * 0.75; }, curve: function (x, r) { return 0.9 + 0.32 * (x - 4.4) * (x - 4.4) + r() * 0.6; }, wave: function (x, r) { return 5 + 3.2 * Math.sin(x * 0.95) + r() * 0.5; }, none: function (x, r) { return 5 + r() * 2.6; }, outlier: function (x, r) { return 1.2 + 0.7 * x + r() * 0.4; }};
    function start() { var r = function () { return AV.gauss(L.rnd); }; P = []; for (var i = 0; i < 14; i++) { var x = 0.5 + 9.2 * (i + 0.2 + 0.6 * L.rnd()) / 14; P.push([x, AV.clamp(SET[L.p.data](x, r), 0, 10)]); } if (L.p.data === "outlier") P[12][1] = 0.7; solve(true); grips(); }
    function solve(now) {                                    // least squares by the normal equations, x scaled to -1..1
      var n = Math.min(Math.round(L.p.degree), Math.max(1, P.length - 1)) + 1, A = [], i, j, k; for (i = 0; i < n; i++) { A.push(new Float64Array(n + 1)); }
      P.forEach(function (p) { var x = (p[0] - 5) / 5, a = [1]; for (i = 1; i < n; i++) a.push(a[i - 1] * x); for (i = 0; i < n; i++) { for (j = 0; j < n; j++) A[i][j] += a[i] * a[j]; A[i][n] += a[i] * p[1]; } });
      for (i = 0; i < n; i++) A[i][i] += 1e-9;
      for (i = 0; i < n; i++) { var m = i; for (j = i + 1; j < n; j++) if (Math.abs(A[j][i]) > Math.abs(A[m][i])) m = j; var t = A[i]; A[i] = A[m]; A[m] = t; for (j = 0; j < n; j++) if (j !== i && A[i][i]) { var f = A[j][i] / A[i][i]; for (k = i; k <= n; k++) A[j][k] -= f * A[i][k]; } }
      fit = []; for (i = 0; i < 9; i++) fit.push(i < n ? A[i][n] / A[i][i] : 0); if (now || show.length !== 9) show = fit.slice(); L.dirty = true;
    }
    function f(x, c) { var u = (x - 5) / 5, s = 0; for (var i = c.length - 1; i >= 0; i--) s = s * u + c[i]; return s; }
    function grips() { L.grips = P.map(function (p, i) { return {id: "points", r: 16, at: function () { return [V.X(p[0]), V.Y(p[1])]; }, to: function (x, y) { p[0] = AV.clamp(V.ix(x), 0, 10); p[1] = AV.clamp(V.iy(y), 0, 10); solve(); }}; }); }
    start(); var easing = true;
    return {
      change: function (id) { if (id === "data" || id === "preset") start(); else solve(); }, reset: start, press: function (id) { if (id === "add") { if (P.length < 40) P.push([L.rnd() * 10, L.rnd() * 10]); } else if (P.length > 2) P.pop(); grips(); solve(); }, busy: function () { return easing; },
      draw: function (dt) {
        L.clear(); var i, q = 1 - Math.exp(-(dt || 0.016) * 14), left = 0; for (i = 0; i < 9; i++) { show[i] += (fit[i] - show[i]) * q; left += Math.abs(fit[i] - show[i]); } easing = left > 1e-3; if (!easing) show = fit.slice(); V.grid(g);
        var C = [], mean = P.reduce(function (s, p) { return s + p[1]; }, 0) / P.length, ss = 0, tot = 0; for (i = 0; i <= 300; i++) { var x = V.left + (V.right - V.left) * i / 300, y = f(x, show); C.push(V.X(x), V.Y(AV.clamp(y, V.bottom - 20, V.top + 20))); }
        P.forEach(function (p) { var y = f(p[0], show), e = p[1] - y; ss += e * e; tot += (p[1] - mean) * (p[1] - mean); var a = V.X(p[0]), b = V.Y(p[1]), c = V.Y(y); if (L.p.squares) { var s = Math.abs(c - b); g.fillStyle = AV.rgba(AMBER, 0.12); g.fillRect(a, Math.min(b, c), s, s); g.strokeStyle = AV.rgba(AMBER, 0.45); g.lineWidth = 1; g.strokeRect(a, Math.min(b, c), s, s); } pen.seg(a, b, a, c, AMBER, 1.4, {alpha: 0.75}); });
        pen.line(C, BLUE, 2.6, {glow: true}); P.forEach(function (p, i) { var h = L.held === L.grips[i] || L.near === L.grips[i]; pen.dot(V.X(p[0]), V.Y(p[1]), h ? 8 : 5.5, "#f1f4f7", {ring: true}); });
        L.stat("points", String(P.length)); L.stat("error", AV.fixed(Math.sqrt(ss / P.length), 3)); L.stat("r2", tot ? AV.fixed(1 - ss / tot, 3) : "–"); L.stat("slope", Math.round(L.p.degree) === 1 ? AV.fixed(fit[1] / 5, 3) : "–");
      }
    };
  });

  // -- a string that is plucked -----------------------------------------------------------------------------------------------------
  AV.lab("string", function (L) {
    var g = L.canvas(), pen = L.pen, N = 320, y = new Float64Array(N + 1), v = new Float64Array(N + 1), pull = null, amp = [], shape = [], t = 0;
    function mode(k) { var s = 0; for (var i = 1; i < N; i++) s += y[i] * Math.sin(Math.PI * k * i / N); return 2 * s / N; }
    function speed(k) { var s = 0; for (var i = 1; i < N; i++) s += v[i] * Math.sin(Math.PI * k * i / N); return 2 * s / N; }
    function pluck(x, h) { v.fill(0); for (var i = 0; i <= N; i++) { var u = i / N; y[i] = u < x ? h * u / x : h * (1 - u) / (1 - x); } split(); }
    function start() { t = 0; var s = L.p.start; if (s === "pluck") pluck(0.22, 0.8); else { v.fill(0); for (var i = 0; i <= N; i++) { var u = i / N; y[i] = s === "pulse" ? 0.85 * Math.exp(-Math.pow((u - 0.2) / 0.045, 2)) : 0.8 * Math.sin(Math.PI * Math.round(L.p.mode) * u); } y[0] = y[N] = 0; split(); } L.show("mode", s === "mode"); }
    var A = [], B = [], F = [], M = 90;
    /* The exact answer: every pure shape swings at its own pitch (stiffness raises the high ones a little). */
    function split() { A = []; B = []; F = []; t = 0; for (var k = 1; k <= M; k++) { var f = k * Math.sqrt(1 + L.p.stiff * 0.0009 * k * k); A.push(mode(k)); B.push(speed(k) / (TAU * f || 1)); F.push(f); } }
    function shapeAt() { var a = [], i, k; for (k = 0; k < M; k++) { var d = Math.exp(-L.p.damping * 0.16 * t * (1 + 0.012 * k * k)), w = TAU * F[k] * t; amp[k] = d * Math.hypot(A[k], B[k]); a[k] = d * (A[k] * Math.cos(w) + B[k] * Math.sin(w)); } for (i = 0; i <= N; i++) { var s = 0; for (k = 0; k < M; k++) if (a[k] > 1e-5 || a[k] < -1e-5) s += a[k] * SIN[(i * (k + 1)) % (2 * N)]; y[i] = s; } }
    var SIN = new Float64Array(2 * N); for (var q = 0; q < 2 * N; q++) SIN[q] = Math.sin(Math.PI * q / N);
    start();
    return {
      change: function (id) { if (id === "start" || id === "mode" || id === "preset") start(); else if (id === "stiff") split(); }, reset: start, press: start,
      down: function (x, yy) { pull = [x, yy]; return true; }, move: function (x, yy) { pull = [x, yy]; }, up: function () { if (pull) { t = 0; L.play(true); } pull = null; }, cursor: function () { return "grab"; },
      step: function (dt) { if (!pull) { t += dt * L.p.speed; shapeAt(); } },
      draw: function () {
        L.clear(); var h = L.h * 0.62, cy = h * 0.52, x0 = 34, w = L.w - 68, k = h * 0.42, P = [], i;
        if (pull) { pluck(AV.clamp((pull[0] - x0) / w, 0.03, 0.97), AV.clamp((cy - pull[1]) / k, -1, 1)); for (i = 0; i < M; i++) amp[i] = Math.hypot(A[i], B[i]); }
        pen.seg(x0, cy, x0 + w, cy, AV.INK.line, 1); for (i = 0; i <= N; i++) P.push(x0 + w * i / N, cy - y[i] * k);
        if (L.p.modes) for (var m = 0; m < 5; m++) { var Q = [], d = Math.exp(-L.p.damping * 0.16 * t * (1 + 0.012 * m * m)), c = d * (A[m] * Math.cos(TAU * F[m] * t) + B[m] * Math.sin(TAU * F[m] * t)); for (i = 0; i <= N; i += 4) Q.push(x0 + w * i / N, cy - c * SIN[(i * (m + 1)) % (2 * N)] * k); pen.line(Q, AV.GLOW[(m + 1) % 8], 1.4, {alpha: 0.65}); }
        pen.line(P, BLUE, 3, {glow: true}); pen.dot(x0, cy, 6, "#8fa2b4"); pen.dot(x0 + w, cy, 6, "#8fa2b4"); if (pull) pen.grip(AV.clamp(pull[0], x0, x0 + w), cy - AV.clamp((cy - pull[1]) / k, -1, 1) * k, AMBER, true);
        var by = L.h - 22, bh = L.h * 0.26, n = 16, bw = w / n, top = 0; for (i = 0; i < n; i++) top = Math.max(top, amp[i] || 0); shape.length = n;
        for (i = 0; i < n; i++) { var a = (amp[i] || 0) / Math.max(0.12, Math.max(Math.abs(A[0] || 0), top)) * bh; g.fillStyle = L.p.modes && i < 5 ? AV.GLOW[(i + 1) % 8] : BLUE; g.globalAlpha = 0.9; g.beginPath(); g.roundRect(x0 + i * bw + bw * 0.22, by - a, bw * 0.56, a, [Math.min(4, a), Math.min(4, a), 0, 0]); g.fill(); g.globalAlpha = 1; pen.text(String(i + 1), x0 + (i + 0.5) * bw, by + 15, {align: "center", size: 11.5, color: AV.INK.dim, halo: false}); }
        pen.seg(x0, by + 0.5, x0 + w, by + 0.5, AV.INK.axis, 1); var f0 = L.p.tone, e = 0; for (i = 0; i < M; i++) e += (amp[i] || 0) * (amp[i] || 0) * (i + 1) * (i + 1);
        L.stat("pitch", AV.fixed(f0, 0) + " Hz"); L.stat("second", AV.fixed(f0 * F[1] / F[0], 1) + " Hz"); L.stat("energy", AV.fixed(e * 100, 0));
      }
    };
  });

  // -- sand on a plate that sings -------------------------------------------------------------------------------------------------------
  AV.lab("chladni", function (L) {
    var g = L.canvas(), n = 0, X, Y, im = null, px = document.createElement("canvas"), pc = px.getContext("2d"), hush = 0, S = 0, now = {m: L.p.m, n: L.p.n};
    function start() { n = Math.round(L.p.grains); X = new Float32Array(n); Y = new Float32Array(n); for (var i = 0; i < n; i++) { X[i] = L.rnd(); Y[i] = L.rnd(); } }
    function f(x, y) { var a = Math.PI * now.m, b = Math.PI * now.n; return L.p.shape === "minus" ? Math.cos(a * x) * Math.cos(b * y) - Math.cos(b * x) * Math.cos(a * y) : Math.cos(a * x) * Math.cos(b * y) + Math.cos(b * x) * Math.cos(a * y); }
    start();
    return {
      change: function (id) { if (id === "grains") start(); }, reset: start, press: start,
      step: function (dt) {
        var q = 1 - Math.exp(-dt * 5); now.m += (L.p.m - now.m) * q; now.n += (L.p.n - now.n) * q; var k = 0.03 * L.p.strength * Math.sqrt(dt * 60), r = L.rnd, moved = 0;
        for (var i = 0; i < n; i++) { var a = Math.abs(f(X[i], Y[i])), s = a * k + 0.0007; moved += a; var x = X[i] + (r() + r() - 1) * s, y = Y[i] + (r() + r() - 1) * s; X[i] = x < 0 ? -x : x > 1 ? 2 - x : x; Y[i] = y < 0 ? -y : y > 1 ? 2 - y : y; }
        hush = moved / n;
      },
      draw: function () {
        L.clear(); var D = L.c.dpr, s = Math.min(L.h - 6, L.w - 6), x0 = (L.w - s) / 2, y0 = (L.h - s) / 2, m = Math.max(40, Math.min(900, Math.round(s * D))), i;
        if (px.width !== m) { px.width = px.height = m; im = null; } if (!im) im = pc.createImageData(m, m); var d = im.data; d.fill(0); for (i = 0; i < n; i++) { var o = (Math.min(m - 1, (Y[i] * m) | 0) * m + Math.min(m - 1, (X[i] * m) | 0)) * 4; d[o] = 255; d[o + 1] = 232; d[o + 2] = 196; d[o + 3] = Math.min(255, d[o + 3] + 150); if (D > 1 && o + 7 < d.length) { d[o + 4] = 255; d[o + 5] = 232; d[o + 6] = 196; d[o + 7] = Math.min(255, d[o + 7] + 90); } }
        pc.putImageData(im, 0, 0); g.fillStyle = "#10171f"; g.beginPath(); g.roundRect(x0, y0, s, s, 8); g.fill();
        if (L.p.waves) { var c = 56, t = L.time * 9; for (var a = 0; a < c; a++) for (var b = 0; b < c; b++) { var v = f((a + 0.5) / c, (b + 0.5) / c) * Math.sin(t); g.fillStyle = AV.rgba(v > 0 ? BLUE : VIOLET, Math.min(0.42, Math.abs(v) * 0.24)); g.fillRect(x0 + a * s / c, y0 + b * s / c, s / c + 0.6, s / c + 0.6); } }
        g.imageSmoothingEnabled = true; g.drawImage(px, x0, y0, s, s); g.strokeStyle = "#2f3b47"; g.lineWidth = 1.5; g.beginPath(); g.roundRect(x0, y0, s, s, 8); g.stroke();
        L.stat("figure", AV.fixed(L.p.m, 0) + " : " + AV.fixed(L.p.n, 0)); L.stat("grains", AV.fmt(n)); L.stat("motion", AV.fixed(hush * 100, 0) + " %");
      }
    };
  });
})();
