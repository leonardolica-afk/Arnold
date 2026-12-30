/* Lab: a machine looks for one thing on a desk. Nothing here is acted: the desk is painted into a small picture,
 * that picture is searched by its colours, and every place that looks promising is cut out, sampled with a fixed
 * number of pixels and compared with a clean view of the thing, by the directions of its edges and by its colours.
 * Whether it finds it, and how sure it is, is what comes out. Texts and limits: arnold/visual/lab_catalog.py. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2, BLUE = AV.GLOW[0], AMBER = AV.GLOW[1], TEAL = AV.GLOW[2], ROSE = AV.GLOW[3];
  var W = 360, H = 240, DESK = "#121a24", BINS = 8, CELLS = 5, TURNS = [-0.34, -0.17, 0, 0.17, 0.34];

  // -- the things on the desk: painted round (0, 0), sizes in desk units --------------------------------------------------
  function box(g, x, y, w, h, r, fill, edge, line) {
    g.beginPath(); g.roundRect(x, y, w, h, r);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (edge) { g.strokeStyle = edge; g.lineWidth = line || 1.6; g.stroke(); }
  }
  function disc(g, x, y, r, fill, edge, line) {
    g.beginPath(); g.arc(x, y, r, 0, TAU);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (edge) { g.strokeStyle = edge; g.lineWidth = line || 1.6; g.stroke(); }
  }
  function rule(g, a, color, line) {
    g.beginPath(); g.moveTo(a[0], a[1]);
    for (var i = 2; i < a.length; i += 2) g.lineTo(a[i], a[i + 1]);
    g.strokeStyle = color; g.lineWidth = line || 1.6; g.lineCap = g.lineJoin = "round"; g.stroke();
  }
  var THINGS = {
    notebook: {w: 58, h: 72, name: "Notebook~Caderno", paint: function (g) {
      box(g, -28, -35, 56, 70, 8, "#2b3a4d", "#6b7f97", 2); box(g, -22, -30, 44, 60, 4, "#172231"); rule(g, [-16, -30, -16, 30], "#8fa3ba", 2);
      [-16, -5, 6, 17].forEach(function (y) { rule(g, [-10, y, 16, y], "#5d7188", 1.6); });
    }},
    camera: {w: 56, h: 44, name: "Camera~Câmera", paint: function (g) {
      box(g, -19, -22, 15, 8, 2, "#3a4858"); box(g, -28, -16, 56, 37, 6, "#273443", "#566a80", 1.8);
      disc(g, 2, 3, 14, "#101a28", "#4a93f0", 2.2); disc(g, 2, 3, 7.5, "#1d3f7d", "#7fb8ff", 1.2); disc(g, 21, -9, 2.2, "#ff8f8f");
    }},
    lens: {w: 34, h: 34, name: "Lens~Lente", paint: function (g) {
      disc(g, 0, 0, 16, "#1d1b38", "#8f86ef", 2.4); disc(g, 0, 0, 10.5, "#2b2a63", "#6f66cf", 1.4); disc(g, 0, 0, 5, "#0e0f24"); g.save(); g.translate(-4.5, -5); g.rotate(-0.7); g.scale(1, 0.55); disc(g, 0, 0, 2.6, "#cfcaff"); g.restore();
    }},
    cup: {w: 46, h: 40, name: "Coffee~Café", paint: function (g) {
      disc(g, 18, 0, 6.5, null, "#c96f28", 3.4); disc(g, -3, 0, 18, "#7a4216", "#e88a3a", 2.6); disc(g, -3, 0, 13, "#3a2210");
      g.beginPath(); g.arc(-3, 0, 8.5, 3.6, 5.2); g.strokeStyle = "#a8713f"; g.lineWidth = 1.8; g.stroke();
    }},
    watch: {w: 28, h: 52, name: "Watch~Relógio", paint: function (g) {
      box(g, -7, -25, 14, 50, 4, "#1c4a8c", "#3f82d8", 1.4); disc(g, 0, 0, 13, "#0f2536", "#4fc3e6", 2.6);
      for (var i = 0; i < 12; i++) { var a = i * TAU / 12; rule(g, [Math.cos(a) * 9, Math.sin(a) * 9, Math.cos(a) * 10.4, Math.sin(a) * 10.4], "#7fd6ee", 1); }
      rule(g, [0, 0, 0, -7.5], "#e6f6fb", 1.7); rule(g, [0, 0, 5.4, 2], "#e6f6fb", 1.7);
    }},
    card: {w: 34, h: 44, name: "Name card~Crachá", paint: function (g) {
      box(g, -16, -21, 32, 42, 3.5, "#aeb9c4", "#e2647c", 1.6); g.beginPath(); g.roundRect(-16, -21, 32, 11, [3.5, 3.5, 0, 0]); g.fillStyle = "#cf3350"; g.fill();
      box(g, -11, -5, 9, 11, 1.6, "#66768a"); rule(g, [3, -3, 11, -3], "#3e4c5c", 1.7); rule(g, [3, 2, 9, 2], "#3e4c5c", 1.7); box(g, -10, 11, 20, 4, 1.6, "#d9a522");
    }},
    stick: {w: 32, h: 20, name: "USB stick~Pen drive", paint: function (g) {
      box(g, 5, -5, 10, 10, 1.2, "#a9b6c2", "#dfe7ee", 1); box(g, -15, -8, 21, 16, 3.4, "#0c6b5c", "#2fd0ae", 1.8); disc(g, -8.5, 0, 2.4, "#7df0d6");
    }},
    glasses: {w: 58, h: 28, name: "Glasses~Óculos", paint: function (g) {
      box(g, -27, -11, 23, 22, 7, "#241d47", "#9a7ff0", 2.4); box(g, 4, -11, 23, 22, 7, "#241d47", "#9a7ff0", 2.4); rule(g, [-4, -3, 4, -3], "#9a7ff0", 2.4);
    }},
    plant: {w: 44, h: 44, name: "Plant~Planta", paint: function (g) {
      disc(g, 0, 0, 20, "#3b2416", "#8a5230", 2.2);
      for (var i = 0; i < 7; i++) { g.save(); g.rotate(i * TAU / 7); g.beginPath(); g.ellipse(0, -10.5, 5, 8.5, 0, 0, TAU); g.fillStyle = i % 2 ? "#17845a" : "#1fa06c"; g.fill(); g.strokeStyle = "#0b4a34"; g.lineWidth = 0.9; g.stroke(); g.restore(); }
      disc(g, 0, 0, 4.2, "#59d99b");
    }},
    phones: {w: 60, h: 52, name: "Headphones~Fones", paint: function (g) {
      g.beginPath(); g.arc(0, 2, 23, Math.PI, 0); g.strokeStyle = "#8a93a1"; g.lineWidth = 4.4; g.lineCap = "butt"; g.stroke();
      box(g, -29, 2, 13, 22, 5, "#4a5361", "#a7b1bf", 1.8); box(g, 16, 2, 13, 22, 5, "#4a5361", "#a7b1bf", 1.8);
    }},
    phone: {w: 32, h: 60, name: "Phone~Celular", paint: function (g) {
      box(g, -15, -29, 30, 58, 5.5, "#0c1118", "#9aa7b5", 2); box(g, -11.5, -22, 23, 40, 2, "#173a63");
      [[-6, -15, "#e24d8b"], [3, -15, "#ffc046"], [-6, -6, "#2fd0ae"], [3, -6, "#7fb8ff"]].forEach(function (q) { box(g, q[0] - 2.6, q[1] - 2.6, 6.4, 6.4, 1.6, q[2]); }); rule(g, [-4, 23.5, 4, 23.5], "#9aa7b5", 1.6);
    }},
    keys: {w: 40, h: 26, name: "Keys~Chaves", paint: function (g) {
      disc(g, -11, 0, 8, null, "#e0b04a", 3.2); rule(g, [-3, 0, 18, 0], "#e0b04a", 3.2); rule(g, [11, 0, 11, 6], "#e0b04a", 2.8); rule(g, [17, 0, 17, 7.5], "#e0b04a", 2.8);
    }}
  };
  var ALL = Object.keys(THINGS);

  // -- pictures and what is measured in them ----------------------------------------------------------------------------------
  function sheet(w, h) {
    var c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
    var g = c.getContext("2d", {willReadFrequently: true});
    g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
    return {c: c, g: g, w: c.width, h: c.height};
  }
  function place(g, o) { g.save(); g.translate(o.x, o.y); g.rotate(o.a); THINGS[o.id].paint(g); g.restore(); }
  /* Colours of one pixel: which of the bins it falls into, and how much it differs from the desk. */
  function shade(r, g, b, out) {
    var d = Math.abs(r - 18) + Math.abs(g - 26) + Math.abs(b - 36);
    out[1] = d < 34 ? 0 : Math.min(1, (d - 34) / 120);
    var hi = Math.max(r, g, b), lo = Math.min(r, g, b), s = hi ? (hi - lo) / hi : 0;
    if (s < 0.36) { out[0] = hi > 120 ? 7 : 6; return; }
    var h = hi === lo ? 0 : hi === r ? ((g - b) / (hi - lo) + 6) % 6 : hi === g ? (b - r) / (hi - lo) + 2 : (r - g) / (hi - lo) + 4;
    out[0] = Math.floor(h + 0.5) % 6;
  }
  /* Running sums, one table per bin: the total inside any rectangle is then four look-ups. */
  function sums(w, h, bins, each) {
    var S = [], k, x, y, W1 = w + 1;
    for (k = 0; k < bins; k++) S.push(new Float32Array(W1 * (h + 1)));
    var row = new Float32Array(bins), got = [0, 0, 0, 0];
    for (y = 0; y < h; y++) {
      row.fill(0);
      for (x = 0; x < w; x++) {
        each(x, y, got); row[got[0]] += got[1]; if (got[3]) row[got[2]] += got[3];
        for (k = 0; k < bins; k++) S[k][(y + 1) * W1 + x + 1] = S[k][y * W1 + x + 1] + row[k];
      }
    }
    return function (k, x0, y0, x1, y1) {
      x0 = AV.clamp(Math.round(x0), 0, w); x1 = AV.clamp(Math.round(x1), 0, w); y0 = AV.clamp(Math.round(y0), 0, h); y1 = AV.clamp(Math.round(y1), 0, h);
      var s = S[k]; return Math.max(0, s[y1 * W1 + x1] - s[y0 * W1 + x1] - s[y1 * W1 + x0] + s[y0 * W1 + x0]);      // never below zero by rounding
    };
  }
  function colours(p) {
    var d = p.g.getImageData(0, 0, p.w, p.h).data;
    return sums(p.w, p.h, BINS, function (x, y, out) { var i = (y * p.w + x) * 4; shade(d[i], d[i + 1], d[i + 2], out); out[3] = 0; });
  }
  function edges(p) {
    var d = p.g.getImageData(0, 0, p.w, p.h).data, w = p.w, h = p.h, v = new Float32Array(w * h);
    for (var i = 0; i < v.length; i++) v[i] = 0.3 * d[i * 4] + 0.59 * d[i * 4 + 1] + 0.11 * d[i * 4 + 2];
    return sums(w, h, BINS, function (x, y, out) {
      out[1] = out[3] = 0; out[0] = out[2] = 0;
      if (!x || !y || x === w - 1 || y === h - 1) return;
      var q = y * w + x, gx = v[q + 1] - v[q - 1], gy = v[q + w] - v[q - w], m = Math.hypot(gx, gy);
      if (m < 6) return;
      var a = (Math.atan2(gy, gx) / Math.PI + 1) % 1 * BINS, k = Math.floor(a), f = a - k;        // shared between the two nearest directions
      out[0] = k % BINS; out[1] = m * (1 - f); out[2] = (k + 1) % BINS; out[3] = m * f;
    });
  }
  function hist(at, x, y, w, h) { var a = []; for (var k = 0; k < BINS; k++) a.push(at(k, x - w / 2, y - h / 2, x + w / 2, y + h / 2)); return a; }
  /* How much two sets of colours have in common, 0 to 1. */
  function common(a, b) { var s = 0, A = 0, B = 0; for (var k = 0; k < a.length; k++) { s += Math.min(a[k], b[k]); A += a[k]; B += b[k]; } return s / (Math.max(A, B) || 1); }
  /* The edges of a square, cell by cell and direction by direction. */
  function outline(at, x, y, side) {
    var out = new Float32Array(CELLS * CELLS * BINS), c = side / CELLS, n = 0;
    for (var j = 0; j < CELLS; j++) for (var i = 0; i < CELLS; i++) for (var k = 0; k < BINS; k++) out[n++] = Math.sqrt(at(k, x - side / 2 + i * c, y - side / 2 + j * c, x - side / 2 + (i + 1) * c, y - side / 2 + (j + 1) * c));
    return out;
  }
  function correlation(a, b) {
    var n = a.length, ma = 0, mb = 0, i, s = 0, sa = 0, sb = 0;
    for (i = 0; i < n; i++) { ma += a[i]; mb += b[i]; } ma /= n; mb /= n;
    for (i = 0; i < n; i++) { s += (a[i] - ma) * (b[i] - mb); sa += (a[i] - ma) * (a[i] - ma); sb += (b[i] - mb) * (b[i] - mb); }
    return sa && sb ? s / Math.sqrt(sa * sb) : 0;
  }

  // -- the lab ------------------------------------------------------------------------------------------------------------------
  AV.lab("search", function (L) {
    var g = L.canvas(), pen = L.pen, on = [], looks = [], heat = null, seen = null, T = 0, over = false, still = null, stale = true, A = {}, B = {}, drag = null, grain = null, right = false, found = -1, due = 0, wish = L.p.step;
    var GLANCE = 1.7, LOOK = 2.1, MOVE = 0.6;

    function layout() {
      var pad = L.compact ? 8 : 14, tall = L.w < L.h * 1.05, gap = L.compact ? 14 : 34, s;
      if (tall) { s = Math.min((L.w - pad * 2) / W, (L.h - pad * 2 - gap) / (H * 1.62)); var c = H * 0.62 * s; A = {x: (L.w - W * s) / 2, y: (L.h - H * s - gap - c) / 2, s: s}; B = {x: (L.w - c * 1.5) / 2, y: A.y + H * s + gap, w: c * 1.5, h: c}; }
      else { s = Math.min((L.w - pad * 2 - gap) / (W * 1.62), (L.h - pad * 2) / H); var w = W * 0.62 * s; A = {x: (L.w - W * s - gap - w) / 2, y: (L.h - H * s) / 2, s: s}; B = {x: A.x + W * s + gap, y: A.y, w: w, h: H * s}; }
      stale = true;
    }
    function shuffled(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(L.rnd() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
    /* Put things on the desk: in rows with room between them, or in a heap with something lying on the one that is wanted. */
    function lay() {
      var want = L.p.target, n = {tidy: 6, busy: 10, heap: 11}[L.p.desk], cols = {tidy: 3, busy: 4, heap: 4}[L.p.desk], rows = Math.ceil((n + 0.1) / cols), squeeze = L.p.desk === "heap" ? 0.8 : 1;
      var others = shuffled(ALL.filter(function (x) { return x !== want; })), here = L.p.there ? [want].concat(others.slice(0, n - 1)) : others.slice(0, n), spots = [];
      for (var i = 0; i < cols * rows; i++) spots.push([(i % cols + 0.5) / cols - 0.5, (Math.floor(i / cols) + 0.5) / rows - 0.5]);
      spots = shuffled(spots);
      on = shuffled(here).map(function (id, i) {
        var d = THINGS[id], j = L.p.desk === "tidy" ? 5 : 8;
        return {id: id, x: AV.clamp(W / 2 + spots[i][0] * (W - 26) * squeeze + (L.rnd() - 0.5) * j * 2, 14 + d.w / 2, W - 14 - d.w / 2), y: AV.clamp(H / 2 + spots[i][1] * (H - 22) * squeeze + (L.rnd() - 0.5) * j, 12 + d.h / 2, H - 12 - d.h / 2), a: (L.rnd() - 0.5) * 0.56};
      });
      if (L.p.desk === "heap" && L.p.there) {
        var it = on.filter(function (o) { return o.id === want; })[0], top = on.filter(function (o) { return o !== it && o.id !== "notebook"; }).sort(function (a, b) { return Math.hypot(a.x - it.x, a.y - it.y) - Math.hypot(b.x - it.x, b.y - it.y); })[0], w = THINGS[want], t = THINGS[top.id];
        var side = it.x < W / 2 ? 1 : -1; top.x = it.x + side * (w.w * 0.2 + t.w * 0.5); top.y = it.y + (it.y < H / 2 ? 1 : -1) * w.h * 0.12;
        on.splice(on.indexOf(top), 1); on.push(top);
      }
    }
    /* The whole search, worked out at once; the lab then plays it back step by step. */
    function think() {
      var d = THINGS[L.p.target], side = Math.max(d.w, d.h) * 1.2, i, j, k;
      var full = sheet(W * 2, H * 2);                                                 // the photograph: two dots per desk unit
      full.g.fillStyle = DESK; full.g.fillRect(0, 0, full.w, full.h); full.g.save(); full.g.scale(2, 2); on.forEach(function (o) { place(full.g, o); }); full.g.restore();
      if (L.p.noise > 0) {
        var px = full.g.getImageData(0, 0, full.w, full.h), a = px.data, f = L.p.noise / 100 * 105, r = AV.random(11), bank = new Float32Array(4096);
        for (i = 0; i < 4096; i++) bank[i] = (r() + r() + r() + r() - 2) * 1.73;
        for (i = 0; i < a.length; i += 4) { j = (r() * 4096) | 0; var dim = 1 - L.p.noise / 100 * 0.35; a[i] = a[i] * dim + bank[j] * f; a[i + 1] = a[i + 1] * dim + bank[(j + 1301) & 4095] * f; a[i + 2] = a[i + 2] * dim + bank[(j + 2711) & 4095] * f; }
        full.g.putImageData(px, 0, 0);
      }
      grain = L.p.noise > 0 ? full : null;
      function small(from, w, h) { var q = sheet(w, h); q.g.drawImage(from.c, 0, 0, q.w, q.h); return q; }
      function alone(turn, reach) { var q = sheet(reach * 2, reach * 2); q.g.fillStyle = DESK; q.g.fillRect(0, 0, q.w, q.h); q.g.scale(2, 2); place(q.g, {id: L.p.target, x: reach / 2, y: reach / 2, a: turn}); return q; }

      // 1. a glance: a tiny picture, colours only
      var kx = 0.25, tiny = small(full, W * kx, H * kx), warm = colours(tiny), reach = side * 1.4, own = small(alone(0, reach), reach * kx, reach * kx), mine = hist(colours(own), own.w / 2, own.h / 2, d.w * kx, d.h * kx);
      var score = new Float32Array(tiny.w * tiny.h), best = 0;
      for (j = 0; j < tiny.h; j++) for (i = 0; i < tiny.w; i++) { k = common(hist(warm, i + 0.5, j + 0.5, d.w * kx, d.h * kx), mine); score[j * tiny.w + i] = k; if (k > best) best = k; }
      heat = sheet(tiny.w, tiny.h); var img = heat.g.createImageData(tiny.w, tiny.h);
      for (i = 0; i < score.length; i++) { var t = best ? Math.pow(score[i] / best, 1.6) : 0, c = AV.ramp(0.15 + 0.85 * t); img.data[i * 4] = c[0]; img.data[i * 4 + 1] = c[1]; img.data[i * 4 + 2] = c[2]; img.data[i * 4 + 3] = 235 * t; }
      heat.g.putImageData(img, 0, 0);
      var left = score.slice(), spots = [];
      while (spots.length < 6) {
        var m = 0; for (i = 1; i < left.length; i++) if (left[i] > left[m]) m = i;
        if (left[m] < 0.16) break;
        var X = m % tiny.w, Y = Math.floor(m / tiny.w), rx = d.w * kx * 0.75, ry = d.h * kx * 0.75; spots.push([(X + 0.5) / kx, (Y + 0.5) / kx]);
        for (j = 0; j < tiny.h; j++) for (i = 0; i < tiny.w; i++) if (Math.abs(i - X) < rx + 2 && Math.abs(j - Y) < ry + 2) left[j * tiny.w + i] = 0;
      }

      // 2. a closer look at each place: a fixed number of dots for the cut-out, edges and colours
      var dots = Math.round(12 * L.p.zoom), kf = dots / side, fine = small(full, W * kf, H * kf), lines = edges(fine), tint = colours(fine), wanted = TURNS.map(function (q) { var o = small(alone(q, side * 1.4), side * 1.4 * kf, side * 1.4 * kf); return outline(edges(o), o.w / 2, o.h / 2, dots); });
      own = small(alone(0, side * 1.4), side * 1.4 * kf, side * 1.4 * kf); mine = hist(colours(own), own.w / 2, own.h / 2, d.w * kf, d.h * kf);
      seen = {p: fine, k: kf, dots: dots};
      looks = []; found = -1;
      for (var n = 0; n < spots.length && found < 0; n++) {
        var top = null;
        for (var dy = -12; dy <= 12; dy += 3) for (var dx = -12; dx <= 12; dx += 3) {
          var x = AV.clamp(spots[n][0] + dx, 8, W - 8), y = AV.clamp(spots[n][1] + dy, 8, H - 8), v = outline(lines, x * kf, y * kf, dots), e = 0;
          for (k = 0; k < wanted.length; k++) e = Math.max(e, correlation(v, wanted[k]));
          if (!top || e > top.e) top = {x: x, y: y, e: e, v: v};
        }
        var h = common(hist(tint, top.x * kf, top.y * kf, d.w * kf, d.h * kf), mine), s = 0.6 * top.e + 0.4 * h;
        looks.push({x: top.x, y: top.y, side: side, edge: top.e, tint: h, score: s, lines: top.v, yes: s * 100 >= L.p.sure, name: under(top.x, top.y)});
        if (s * 100 >= L.p.sure) found = n;
      }
      right = found >= 0 && looks[found].name === L.p.target;
      T = 0; over = false; stale = true;
      due = 0; L.limit("step", 1 + Math.max(1, looks.length));
      if (wish > 1) { go(wish); wish = 1; } else { mark(1); if (AV.quiet()) go(total()); else if (!L.playing) L.play(true); }
      L.dirty = true;
    }
    function under(x, y) {
      var id = null, near = 1;
      on.forEach(function (o) { var d = THINGS[o.id], c = Math.cos(-o.a), s = Math.sin(-o.a), u = (x - o.x) * c - (y - o.y) * s, v = (x - o.x) * s + (y - o.y) * c, q = Math.hypot(u / (d.w / 2), v / (d.h / 2)); if (q < near) { near = q; id = o.id; } });
      return id;
    }
    function total() { return 1 + looks.length; }
    function end() { return GLANCE + looks.length * LOOK; }
    function mark(n) { if (L.p.step !== n) L.set("step", n, true); }
    function now() { return T < GLANCE ? 0 : Math.min(looks.length, 1 + Math.floor((T - GLANCE) / LOOK)); }         // 0: the glance, then one per place
    /* Straight to the end of one step, and stay there. */
    function go(n) { T = n <= 1 ? GLANCE - 0.02 : Math.min(end() - 0.01, GLANCE + (n - 1) * LOOK - 0.02); over = false; if (L.playing) L.play(false); mark(Math.min(total(), n)); L.dirty = true; }
    function fresh() { lay(); think(); }
    function later() { due = performance.now() + 130; L.dirty = true; }                // while a slider is still moving, nothing is searched again

    layout(); fresh();
    return {
      resize: layout,
      reset: function () { fresh(); },
      press: function (id) { if (id === "mix") fresh(); else { T = 0; over = false; if (!L.playing) L.play(true); L.dirty = true; } },
      change: function (id, v) {
        if (id === "step") { if (due) wish = v; else go(v); }
        else if (id === "pixels") L.dirty = true;
        else if (id === "zoom" || id === "sure" || id === "noise") later();
        else { wish = 1; L.rnd = AV.random(L.seed); fresh(); }
      },
      down: function (x, y) {
        var u = (x - A.x) / A.s, v = (y - A.y) / A.s, id = under(u, v);
        if (!id) return false;
        var o = on.filter(function (q) { return q.id === id; })[0]; on.splice(on.indexOf(o), 1); on.push(o);
        drag = {o: o, x: u - o.x, y: v - o.y}; stale = true; return true;
      },
      move: function (x, y) { if (drag) { drag.o.x = AV.clamp((x - A.x) / A.s - drag.x, 14, W - 14); drag.o.y = AV.clamp((y - A.y) / A.s - drag.y, 14, H - 14); grain = null; stale = true; } },
      up: function () { if (drag) { drag = null; think(); } },
      cursor: function (x, y) { return under((x - A.x) / A.s, (y - A.y) / A.s) ? "grab" : ""; },
      step: function (dt) {
        if (drag || due) return;
        if (over) { T = 0; over = false; }
        T += dt;
        if (T >= end() + 0.4) { T = end(); over = true; L.play(false); }
        mark(Math.min(total(), now() + 1));
      },
      busy: function () { return due > 0; },
      draw: function () {
        if (due && performance.now() >= due) think();
        L.clear();
        if (stale) { still = desk(); stale = false; }
        var n = drag ? -1 : now(), q = n > 0 ? looks[n - 1] : null, s = A.s, t = q ? T - GLANCE - (n - 1) * LOOK : 0, i;
        g.drawImage(still, A.x, A.y, W * s, H * s);
        // the glance: warm where the colours fit
        if (n >= 0 && heat) {
          var wipe = q ? 1 : AV.clamp(T / (GLANCE * 0.62), 0, 1), glow = (q ? 0.2 + 0.4 * Math.max(0, 1 - t / 0.5) : 0.62) + (L.sel === "heat" ? 0.25 : 0);
          g.save(); g.beginPath(); g.roundRect(A.x, A.y, W * s * wipe, H * s, 10); g.clip(); g.globalAlpha = Math.min(0.85, glow); g.globalCompositeOperation = "screen"; g.drawImage(heat.c, A.x, A.y, W * s, H * s); g.restore();
          if (!q && wipe < 1) pen.seg(A.x + W * s * wipe, A.y + 4, A.x + W * s * wipe, A.y + H * s - 4, BLUE, 1.6, {glow: true});
        }
        if (q) {
          var from = n > 1 ? looks[n - 2] : {x: W / 2, y: H / 2, side: H * 0.94}, m = AV.ease.inOut(AV.clamp(t / MOVE, 0, 1)), x = AV.lerp(from.x, q.x, m), y = AV.lerp(from.y, q.y, m), side = AV.lerp(from.side, q.side, m), read = AV.clamp((t - MOVE) / 0.7, 0, 1), told = read >= 1, tone = told ? (q.yes ? TEAL : ROSE) : AMBER;
          var bx = A.x + (x - side / 2) * s, by = A.y + (y - side / 2) * s, bw = side * s;
          g.save(); g.beginPath(); g.roundRect(A.x, A.y, W * s, H * s, 10); g.clip();
          g.beginPath(); g.rect(A.x, A.y, W * s, H * s); g.rect(bx, by, bw, bw); g.fillStyle = "rgba(6,9,13," + (0.36 * m).toFixed(3) + ")"; g.fill("evenodd");
          for (i = 0; i < n - 1; i++) { var o = looks[i], ox = A.x + (o.x - o.side / 2) * s, oy = A.y + (o.y - o.side / 2) * s; g.beginPath(); g.rect(ox, oy, o.side * s, o.side * s); g.fillStyle = AV.rgba(ROSE, 0.07); g.fill(); pen.ink(ROSE, 1.2, {dash: [5, 5], alpha: 0.6}); }
          g.fillStyle = AV.rgba(tone, 0.1); g.fillRect(bx, by, bw, bw);
          g.restore();
          // from the place on the desk to the cut-out
          var tall = B.y > A.y + H * s * 0.9, link = AV.rgba(tone, 0.55);
          if (tall) { pen.seg(bx, by + bw, B.x, B.y, link, 1, {dash: [4, 5]}); pen.seg(bx + bw, by + bw, B.x + B.w, B.y, link, 1, {dash: [4, 5]}); }
          else { pen.seg(bx + bw, by, B.x, B.y, link, 1, {dash: [4, 5]}); pen.seg(bx + bw, by + bw, B.x, B.y + B.h, link, 1, {dash: [4, 5]}); }
          g.beginPath(); g.rect(bx, by, bw, bw); pen.ink(tone, L.sel === "box" ? 3 : 2, {glow: told && q.yes});
          corners(bx, by, bw, Math.min(16, bw * 0.2));
          cut(q, x, y, side, tone, m, read);
          if (t > MOVE) pen.chip((told ? (q.yes ? L.t("Match~É este") : L.t("Rejected~Não é")) : L.t("Comparing~Comparando")) + " " + Math.round(100 * q.score * AV.ease.out(read)) + " %", AV.clamp(bx + bw / 2, A.x + 62, A.x + W * s - 62), by - 15 < A.y + 8 ? by + bw + 15 : by - 15, {edge: AV.rgba(tone, 0.8), size: L.compact ? 11 : 12.5});
        } else empty();
        L.stat("step", drag ? "–" : (n + 1) + " / " + total());
        L.stat("like", q && t > MOVE ? Math.round(100 * q.score) + " %" : "–");
        L.stat("dots", seen ? seen.dots + " × " + seen.dots : "–");
        L.stat("answer", drag || !(n === looks.length && (n === 0 || t > MOVE + 0.7)) ? "…" : found >= 0 ? (right ? L.t("found~achou") : L.t("fooled~enganou-se")) : L.t("not seen~não viu"));
      }
    };

    function corners(x, y, w, k) {
      g.beginPath();
      [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + w, 1, -1], [x + w, y + w, -1, -1]].forEach(function (c) { g.moveTo(c[0] + c[2] * k, c[1]); g.lineTo(c[0], c[1]); g.lineTo(c[0], c[1] + c[3] * k); });
      pen.ink("#f1f4f7", 2.6, {cap: "square"});
    }
    /* The desk as it is seen, at the size of the screen; painted again only when something moved. */
    function desk() {
      var k = L.c.dpr || 1, c = document.createElement("canvas"), q = c.getContext("2d"), z = A.s * k;
      c.width = Math.max(1, Math.round(W * z)); c.height = Math.max(1, Math.round(H * z)); q.scale(z, z);
      q.beginPath(); q.roundRect(0.5, 0.5, W - 1, H - 1, 7); q.fillStyle = DESK; q.fill(); q.save(); q.clip();
      if (grain) { q.imageSmoothingEnabled = true; q.drawImage(grain.c, 0, 0, W, H); } else on.forEach(function (o) { place(q, o); });
      q.strokeStyle = "rgba(120,150,180,.07)"; q.lineWidth = 0.6; q.beginPath();
      for (var x = 20; x < W; x += 20) { q.moveTo(x, 0); q.lineTo(x, H); } for (var y = 20; y < H; y += 20) { q.moveTo(0, y); q.lineTo(W, y); } q.stroke(); q.restore();
      q.beginPath(); q.roundRect(0.5, 0.5, W - 1, H - 1, 7); q.strokeStyle = "#263341"; q.lineWidth = 1; q.stroke();
      return c;
    }
    function frame(tone, line) { g.beginPath(); g.roundRect(B.x, B.y, B.w, B.h, 10); g.fillStyle = "#0a0f15"; g.fill(); pen.ink(tone, line); }
    function caption(text, color) { pen.text(text, B.x + B.w / 2, B.y + B.h - (L.compact ? 9 : 14), {align: "center", size: L.compact ? 11 : 13, weight: 500, color: color}); }
    /* Before the first cut-out: what is being looked for. */
    function empty() {
      var d = THINGS[L.p.target], z = Math.min(B.w / d.w, (B.h - 40) / d.h) * 0.62;
      frame("#263341", 1.2);
      g.save(); g.translate(B.x + B.w / 2, B.y + B.h / 2 - 6); g.scale(z, z); d.paint(g); g.restore();
      caption(L.t("Wanted: ~Procura-se: ") + L.t(d.name).toLowerCase(), AV.INK.soft);
    }
    /* The cut-out: the same place, larger, with the directions of the edges that are compared. */
    function cut(q, x, y, side, tone, m, read) {
      frame(tone, L.sel === "crop" ? 3 : 1.8);
      var z = Math.min(B.w, B.h - (L.compact ? 22 : 34)) / side, cx = B.x + B.w / 2, cy = B.y + (B.h - (L.compact ? 18 : 26)) / 2, i, j, k;
      g.save(); g.beginPath(); g.roundRect(B.x + 1, B.y + 1, B.w - 2, B.h - 2, 9); g.clip();
      g.translate(cx, cy); g.scale(z, z); g.translate(-x, -y);
      if (L.p.pixels && seen) { g.imageSmoothingEnabled = false; g.drawImage(seen.p.c, 0, 0, W, H); g.imageSmoothingEnabled = true; }
      else if (grain) g.drawImage(grain.c, 0, 0, W, H);
      else { g.fillStyle = DESK; g.fillRect(0, 0, W, H); on.forEach(function (o) { place(g, o); }); }
      g.restore();
      if (m < 1) return;
      g.save(); g.beginPath(); g.roundRect(B.x + 1, B.y + 1, B.w - 2, B.h - 2, 9); g.clip();
      var S = side * z, c = S / CELLS, most = 0; for (i = 0; i < q.lines.length; i++) most = Math.max(most, q.lines[i]);
      for (j = 0; j < CELLS; j++) for (i = 0; i < CELLS; i++) {
        if ((j * CELLS + i) / (CELLS * CELLS) > read) continue;
        var px = cx - S / 2 + (i + 0.5) * c, py = cy - S / 2 + (j + 0.5) * c;
        for (k = 0; k < BINS; k++) { var v = q.lines[(j * CELLS + i) * BINS + k] / (most || 1); if (v < 0.3) continue; var a = k / BINS * Math.PI + Math.PI / 2, r = c * 0.42 * v; pen.seg(px - Math.cos(a) * r, py - Math.sin(a) * r, px + Math.cos(a) * r, py + Math.sin(a) * r, "#9bdfff", 1.5, {alpha: 0.25 + 0.55 * v}); }
      }
      if (read < 1) { var sy = cy - S / 2 + S * read; pen.seg(B.x + 6, sy, B.x + B.w - 6, sy, tone, 1.4, {glow: true}); }
      g.fillStyle = "rgba(10,15,21,.84)"; g.fillRect(B.x, B.y + B.h - (L.compact ? 24 : 34), B.w, 40);
      g.restore();
      caption(q.name ? L.t(THINGS[q.name].name) : L.t("Nothing there~Nada ali"), read >= 1 ? tone : AV.INK.soft);
    }
  });
})();
