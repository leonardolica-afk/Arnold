/* Labs on the space engine (Arnold's own): curves, knots, one-sided surfaces, water in a tank, a gravity well, spherical
 * harmonics, a charge in fields, shapes from four dimensions, currents, cloth, landscapes, life in a cube, trees, a flock
 * and a gyroscope. Each lab only says where its points are; space.js draws them, in 3D or with a pen. */
(function () {
  "use strict";
  var AV = window.AV, TAU = 2 * Math.PI;
  var BLUE = "#5cb2ff", CYAN = "#65d8e7", TEAL = "#3fd6b4", GREEN = "#7fdc74", AMBER = "#ffc046", ORANGE = "#ff8f4f", ROSE = "#ff7fae", VIOLET = "#a58bff", GREY = "#8b98a5", WHITE = "#f1f4f7";

  /* What every lab here does the same way. ``fresh``: controls that start the scene over; the others only redraw it. */
  function scene(L, o) {
    var S, now = L.p, fresh = o.fresh || [];              // the controls this lab has
    o.speed = o.speed || function () { return now.speed == null ? 1 : now.speed; };
    if (o.setup) o.setup(null);
    S = AV.space(L, o);
    if (o.tick) S.before = function (dt) { o.tick(dt, S); };
    var paint = S.draw, over = S.reset;
    S.draw = function (dt, t) { paint(dt, t); if (o.stats) o.stats(S); };
    S.change = function (id, v) {
      if (id === "speed") return;
      if (id === "spin") { S.spin(now.spin && !AV.quiet() ? 0.14 : 0); return; }
      if (o.setup) o.setup(id);
      if (id === "preset" && o.fresh || fresh.indexOf(id) >= 0) { if (o.begin) o.begin(S, id); S.restart(); } else S.stale();
    };
    S.press = function (id) { if (o.press) o.press(id, S); else { if (o.begin) o.begin(S); S.restart(); } };
    S.reset = function () { if (o.setup) o.setup("reset"); if (o.begin) o.begin(S); over(); };
    S.spin(!o.flat && now.spin && !AV.quiet() ? 0.14 : 0);
    return S;
  }
  function gcd(a, b) { while (b) { var t = a % b; a = b; b = t; } return a || 1; }
  /* A row of colours as one function of 0..1, in the light the shaders calculate with. */
  function ramp(stops) {
    var c = stops.map(function (s) { return [s[0], new THREE.Color(s[1])]; });
    return function (f, out) {
      var i = 1; while (i < c.length - 1 && f > c[i][0]) i++;
      var a = c[i - 1], b = c[i], t = AV.clamp((f - a[0]) / (b[0] - a[0] || 1), 0, 1);
      out[0] = a[1].r + (b[1].r - a[1].r) * t; out[1] = a[1].g + (b[1].g - a[1].g) * t; out[2] = a[1].b + (b[1].b - a[1].b) * t;
    };
  }
  /* Smooth noise on a plane (Perlin's), -1..1, always the same for the same seed. */
  function noise(seed) {
    var rnd = AV.random(seed), P = new Uint8Array(512), i, j, t;
    for (i = 0; i < 256; i++) P[i] = i;
    for (i = 255; i > 0; i--) { j = Math.floor(rnd() * (i + 1)); t = P[i]; P[i] = P[j]; P[j] = t; }
    for (i = 0; i < 256; i++) P[i + 256] = P[i];
    function g(h, x, y) { h &= 7; var a = h < 4 ? x : y, b = h < 4 ? y : x; return ((h & 1) ? -a : a) + ((h & 2) ? -b : b) * 0.5; }
    return function (x, y) {
      var X = Math.floor(x), Y = Math.floor(y), u, v, A, B; x -= X; y -= Y; X &= 255; Y &= 255;
      u = x * x * x * (x * (x * 6 - 15) + 10); v = y * y * y * (y * (y * 6 - 15) + 10); A = P[X] + Y; B = P[X + 1] + Y;
      var a = g(P[A], x, y), b = g(P[B], x - 1, y), c = g(P[A + 1], x, y - 1), d = g(P[B + 1], x - 1, y - 1);
      return (a + (b - a) * u + (c + (d - c) * u - a - (b - a) * u) * v) * 1.05;
    };
  }

  // -- curves drawn by two motions ---------------------------------------------------------------------------------
  AV.lab("curves", function (L) {
    var p = [0, 0, 0], S = null;
    function whole() { return Math.round(L.p.R * 10) / gcd(Math.round(L.p.R * 10), Math.round(L.p.r * 10)); }
    function end() {                                       // how far the angle runs before the line closes
      if (L.p.family === "swings") return TAU;
      if (L.p.family === "rose") { var g = gcd(L.p.n, L.p.d), n = L.p.n / g, d = L.p.d / g; return n * d % 2 ? Math.PI * d : TAU * d; }
      return TAU * Math.round(L.p.r * 10) / gcd(Math.round(L.p.R * 10), Math.round(L.p.r * 10));
    }
    function hub() { return L.p.outside ? L.p.R + L.p.r : L.p.R - L.p.r; }
    function at(s, out) {
      if (L.p.family === "swings") { out[0] = Math.sin(L.p.a * s + L.p.delay * Math.PI / 180); out[1] = Math.sin(L.p.b * s); }
      else if (L.p.family === "rose") { var r = Math.cos(L.p.n / L.p.d * s); out[0] = r * Math.cos(s); out[1] = r * Math.sin(s); }
      else { var h = hub(), q = h / L.p.r * s; out[0] = h * Math.cos(s) + (L.p.outside ? -1 : 1) * L.p.arm * Math.cos(q); out[1] = h * Math.sin(s) - L.p.arm * Math.sin(q); }
      out[2] = 0;
    }
    function lap() { return L.p.family === "swings" ? 9 : Math.max(8, end() * 1.1); }
    function now() { return (S ? S.lap(lap()) : 0) * end(); }
    function wheel() { return L.p.family !== "wheel"; }
    function show() {
      ["a", "b", "delay"].forEach(function (k) { L.show(k, L.p.family === "swings"); }); ["n", "d"].forEach(function (k) { L.show(k, L.p.family === "rose"); });
      ["R", "r", "arm", "outside"].forEach(function (k) { L.show(k, L.p.family === "wheel"); });
    }
    return scene(L, {
      flat: true, setup: show, made: function (s) { S = s; }, open: 1.8,
      objects: [
        {id: "ring", type: "curve", color: GREY, thick: 0.03, quiet: true, alpha: 0.7, hidden: wheel, from: function () { return 0; }, to: function () { return TAU; }, at: function (s, o) { o[0] = L.p.R * Math.cos(s); o[1] = L.p.R * Math.sin(s); o[2] = 0; }},
        {id: "line", type: "curve", color: BLUE, thick: 0.055, trace: true, get lap() { return lap(); }, from: function () { return 0; }, to: end, at: at},
        {id: "wheel", type: "curve", color: AMBER, thick: 0.035, quiet: true, moves: true, hidden: wheel, from: function () { return 0; }, to: function () { return TAU; }, at: function (s, o) { var t = now(), h = hub(); o[0] = h * Math.cos(t) + L.p.r * Math.cos(s); o[1] = h * Math.sin(t) + L.p.r * Math.sin(s); o[2] = 0; }},
        {id: "arm", type: "rod", color: AMBER, moves: true, max: 2, count: function () { return L.p.family === "swings" ? 2 : 1; }, size: function () { return 0.028; },
          ends: function (i, o) { var t = now(), h = hub(); at(t, p); o[0] = p[0]; o[1] = p[1]; o[2] = o[5] = 0; if (L.p.family === "swings") { o[3] = i ? -1.22 : p[0]; o[4] = i ? p[1] : -1.22; } else if (L.p.family === "rose") { o[3] = o[4] = 0; } else { o[3] = h * Math.cos(t); o[4] = h * Math.sin(t); } }},
        {id: "swing", type: "ball", color: AMBER, color2: ROSE, moves: true, max: 2, hidden: function () { return L.p.family !== "swings"; }, count: function () { return 2; }, size: function () { return 0.12; }, at: function (i, o) { at(now(), p); o[0] = i ? -1.22 : p[0]; o[1] = i ? p[1] : -1.22; o[2] = 0; }}
      ],
      stats: function () {
        var f = L.p.family, g, n, d;
        if (f === "swings") { g = gcd(L.p.a, L.p.b); L.stat("shape", L.p.a / g + " : " + L.p.b / g); L.stat("closes", "1"); return; }
        if (f === "rose") { g = gcd(L.p.n, L.p.d); n = L.p.n / g; d = L.p.d / g; L.stat("shape", (n * d % 2 ? n : 2 * n) + " " + L.t("petals~pétalas")); } else L.stat("shape", whole() + " " + L.t("points~pontas"));
        L.stat("closes", AV.fmt(end() / TAU));
      }
    });
  });

  // -- a line wound round a ring --------------------------------------------------------------------------------------
  AV.lab("knot", function (L) {
    var most = 6, rows = [], tones = [[BLUE, VIOLET], [AMBER, ORANGE], [TEAL, GREEN], [ROSE, VIOLET], [CYAN, BLUE], [WHITE, GREY]];
    function parts() { return Math.min(most, gcd(L.p.p, L.p.q)); }
    function strand(c) {
      return {id: c ? "line" + c : "line", type: "curve", color: tones[c][0], color2: tones[c][1], loop: true, trace: !c, lap: 11, get thick() { return L.p.tube; }, hidden: function () { return c >= parts(); }, from: function () { return 0; }, to: function () { return TAU; },
        at: function (s, o) { var g = gcd(L.p.p, L.p.q), a = L.p.p / g * s, b = L.p.q / g * s + TAU * c / L.p.p, r = L.p.R + L.p.r * Math.cos(b); o[0] = r * Math.cos(a); o[1] = r * Math.sin(a); o[2] = L.p.r * Math.sin(b); }};
    }
    for (var i = 0; i < most; i++) rows.push(strand(i));
    rows.push({id: "ring", type: "surface", color: "#9fb4c8", opacity: 0.13, nu: 72, nv: 36, wire: function () { return true; }, hidden: function () { return !L.p.ring; }, range: function () { return [0, TAU, 0, TAU]; }, at: function (u, v, o) { var k = L.p.r * 0.97, r = L.p.R + k * Math.cos(v); o[0] = r * Math.cos(u); o[1] = r * Math.sin(u); o[2] = k * Math.sin(v); }});
    var NAMES = {"2,3": "Trefoil~Trevo", "2,5": "Cinquefoil~Cinco folhas", "2,7": "Septafoil~Sete folhas", "3,4": "8₁₉", "3,5": "10₁₂₄"};
    return scene(L, {objects: rows, stats: function () {
      var a = Math.min(L.p.p, L.p.q), b = Math.max(L.p.p, L.p.q), g = gcd(a, b);
      L.stat("kind", g > 1 ? L.t("Chain of~Corrente de") + " " + g : a === 1 ? L.t("No knot~Sem nó") : L.t(NAMES[a + "," + b] || "Torus knot~Nó tórico") + " (" + L.p.p + ", " + L.p.q + ")");
      L.stat("cross", String(a < 2 ? 0 : a * b - b)); L.stat("aspect", AV.fixed(L.p.R / L.p.r, 2));
    }});
  });

  // -- surfaces with one side --------------------------------------------------------------------------------------------
  AV.lab("one_side", function (L) {
    var R = 2, S = null, n = [0, 0, 0];
    function strip() { return L.p.shape === "strip"; }
    function odd() { return L.p.twists % 2 === 1; }
    function up(u) {                                        // which way is up for somebody who walks along the middle
      var h = L.p.twists * u / 2, c = Math.cos(h), s = Math.sin(h); n[0] = -Math.cos(u) * s; n[1] = -Math.sin(u) * s; n[2] = c;
    }
    function walked() { return S ? S.t * 0.7 : 0; }
    function show() { L.show("twists", strip()); L.show("width", strip()); }
    function round(u) { return 0.5 - 0.5 * Math.cos(u); }
    return scene(L, {setup: show, made: function (s) { S = s; }, objects: [
      {id: "strip", type: "surface", color: BLUE, color2: ROSE, nu: 160, nv: 16, clip: false, hidden: function () { return !strip(); }, wire: function () { return L.p.mesh; }, shade: function (u) { return round(u); }, range: function () { return [0, TAU, -L.p.width, L.p.width]; },
        at: function (u, v, o) { var h = L.p.twists * u / 2, r = R + v * Math.cos(h); o[0] = r * Math.cos(u); o[1] = r * Math.sin(u); o[2] = v * Math.sin(h); }},
      {id: "bottle", type: "surface", color: VIOLET, color2: CYAN, opacity: 0.62, nu: 128, nv: 64, clip: false, hidden: strip, wire: function () { return L.p.mesh; }, shade: function (u, v) { return round(L.p.shape === "bottle" ? 2 * u : u); }, range: function () { return L.p.shape === "bottle" ? [0, Math.PI, 0, TAU] : [0, TAU, 0, TAU]; },
        at: function (u, v, o) {
          var c = Math.cos(u), s = Math.sin(u), C = Math.cos(v), D = Math.sin(v), k;
          if (L.p.shape === "eight") { k = 2 + Math.cos(u / 2) * D - Math.sin(u / 2) * Math.sin(2 * v); o[0] = k * c; o[1] = k * s; o[2] = Math.sin(u / 2) * D + Math.cos(u / 2) * Math.sin(2 * v); return; }
          var c2 = c * c, c3 = c2 * c, c4 = c2 * c2, c5 = c4 * c, c6 = c4 * c2, c7 = c6 * c;
          o[0] = -2 / 15 * c * (3 * C - 30 * s + 90 * c4 * s - 60 * c6 * s + 5 * c * C * s);
          o[2] = -s / 15 * (3 * C - 3 * c2 * C - 48 * c4 * C + 48 * c6 * C - 60 * s + 5 * c * C * s - 5 * c3 * C * s - 80 * c5 * C * s + 80 * c7 * C * s);
          o[1] = 2 / 15 * (3 + 5 * c * s) * D;
        }},
      {id: "start", type: "arrow", color: WHITE, outside: true, hidden: function () { return !strip(); }, size: function () { return 0.02; }, ends: function (i, o) { up(0); o[0] = R; o[1] = 0; o[2] = 0; o[3] = R + n[0] * 0.75; o[4] = n[1] * 0.75; o[5] = n[2] * 0.75; }},
      {id: "walker", type: "arrow", color: AMBER, moves: true, outside: true, hidden: function () { return !strip(); }, size: function () { return 0.05; }, ends: function (i, o) { var u = walked(); up(u); o[0] = R * Math.cos(u); o[1] = R * Math.sin(u); o[2] = 0; o[3] = o[0] + n[0] * 0.75; o[4] = o[1] + n[1] * 0.75; o[5] = n[2] * 0.75; }}
    ], stats: function () {
      var one = !strip() || odd();
      L.stat("sides", one ? "1" : "2"); L.stat("edges", strip() ? odd() ? "1" : "2" : "0");
      L.stat("walker", strip() ? odd() && Math.floor(walked() / TAU) % 2 ? L.t("Upside down~De cabeça para baixo") : L.t("Right way up~De pé") : "–");
    }});
  });

  // -- waves on water, in three dimensions ----------------------------------------------------------------------------------
  AV.lab("tank", function (L) {
    var H = 3, C = 1.6, S = null, sea = ramp([[0, "#0c2f63"], [0.42, "#1d6fc4"], [0.7, "#45c1ea"], [1, "#e9fbff"]]);
    function two() { return L.p.sources === "two"; }
    function lift(i) { return Math.sin(TAU * L.p.freq * (S ? S.t : 0) - (i ? L.p.phase * Math.PI / 180 : 0)); }
    function wave(x, y, i) { var dx = x - (two() ? (i ? 0.5 : -0.5) * L.p.gap : 0), r = Math.sqrt(dx * dx + y * y + 0.03), w = TAU * L.p.freq; return -Math.sin(w / C * r - w * (S ? S.t : 0) + (i ? L.p.phase * Math.PI / 180 : 0)) * Math.exp(-L.p.damping * r) / Math.sqrt(1 + 1.6 * r); }
    function high(x, y) { return L.p.height * (wave(x, y, 0) + (two() ? wave(x, y, 1) : 0)); }
    function spot(i) { return two() ? (i ? 0.5 : -0.5) * L.p.gap : 0; }
    function show() { L.show("gap", two()); L.show("phase", two()); }
    return scene(L, {half: H, wide: 1, tall: 0.42, high: 0.26, box: true, ground: -0.8, setup: show, made: function (s) { S = s; }, objects: [
      {id: "water", type: "surface", moves: true, color: "#1d6fc4", color2: "#bff3ff", nu: 120, nv: 120, clip: false, skin: {roughness: 0.16, clearcoat: 1, clearcoatRoughness: 0.1}, wire: function () { return L.p.mesh; }, wireAlpha: 0.12, range: function () { return [-H, H, -H, H]; }, at: function (x, y, o) { o[0] = x; o[1] = y; o[2] = high(x, y); },
        shade: function (x, y, a, b, z) { return 0.5 + z / (L.p.height * 1.7); }, paint: sea},
      {id: "dipper", type: "rod", color: AMBER, color2: ORANGE, moves: true, max: 2, count: function () { return two() ? 2 : 1; }, size: function () { return 0.05; }, ends: function (i, o) { o[0] = o[3] = spot(i); o[1] = o[4] = 0; o[2] = L.p.height * 0.9 * lift(i); o[5] = o[2] + 1.15; }},
      {id: "tip", type: "ball", color: AMBER, color2: ORANGE, moves: true, max: 2, count: function () { return two() ? 2 : 1; }, size: function () { return 0.17; }, at: function (i, o) { o[0] = spot(i); o[1] = 0; o[2] = L.p.height * 0.9 * lift(i); }}
    ], stats: function () {
      var l = C / L.p.freq, n = 0; for (var m = -40; m < 40; m++) if (Math.abs((m + 0.5 - L.p.phase / 360) * l) < L.p.gap) n++;
      L.stat("length", AV.fixed(l, 2)); L.stat("quiet", two() ? String(n) : "0"); L.stat("beat", AV.fixed(1 / L.p.freq, 2) + " s");
    }});
  });

  // -- a dent that bodies roll round ------------------------------------------------------------------------------------------
  AV.lab("well", function (L) {
    var R = 3.8, E = 0.42, S = null, B = [], TINT = [AMBER, ROSE, TEAL, VIOLET, GREEN, ORANGE], idle = 0;
    function pull() { return 7 * L.p.mass; }
    function deep(r) { return -L.p.depth * L.p.mass * (1 / Math.sqrt(r * r + E * E) - 1 / Math.sqrt(R * R + E * E)); }
    function round(r) { return Math.sqrt(pull() * r * r / Math.pow(r * r + E * E, 1.5)); }
    function send(a) { if (B.length > 5) B.shift(); var v = L.p.launch * round(L.p.from); B.push([L.p.from * Math.cos(a), L.p.from * Math.sin(a), -v * Math.sin(a), v * Math.cos(a)]); }
    function begin() { B = []; idle = 0; send(-0.9); }
    function tick(dt) {
      var n = Math.max(1, Math.ceil(dt * 240)), h = dt / n, g = pull(), gone = false;
      for (var j = 0; j < n; j++) B.forEach(function (b) {
        var r2 = b[0] * b[0] + b[1] * b[1] + E * E, f = g / (r2 * Math.sqrt(r2)), k = 1 - L.p.drag * h;
        b[2] = (b[2] - b[0] * f * h) * k; b[3] = (b[3] - b[1] * f * h) * k; b[0] += b[2] * h; b[1] += b[3] * h;
      });
      B = B.filter(function (b) { var r = Math.hypot(b[0], b[1]), stay = r < R * 0.99 && !(r < 0.3 && Math.hypot(b[2], b[3]) < round(0.3) * 1.2); if (!stay) gone = true; return stay; });
      if (gone && S) S.things.forEach(function (q) { if (q.ob.id === "body") q.clear(); });
      if (!B.length) { idle += dt; if (idle > 1.4) begin(); }
    }
    begin();
    return scene(L, {half: 3.3, phi: 0.92, center: [0, 0, -0.75], tall: 0.6, wide: 0.98, ground: -3.4, fresh: ["from"], begin: begin, tick: tick, made: function (s) { S = s; }, press: function (id) { if (id === "send") send(L.rnd() * TAU); else { begin(); S.restart(); } }, objects: [
      {id: "sheet", type: "surface", color: "#58c8ff", color2: "#14305c", nu: 72, nv: 96, clip: false, skin: {roughness: 0.6, clearcoat: 0.2}, wire: function () { return true; }, wireColor: 0x8fd0ff, wireAlpha: 0.42, shade: function (q) { return Math.pow(q, 0.55); }, range: function () { return [0.001, 1, 0, TAU]; }, at: function (q, a, o) { var r = R * Math.pow(q, 1.35); o[0] = r * Math.cos(a); o[1] = r * Math.sin(a); o[2] = deep(r); }},
      {id: "mass", type: "ball", color: AMBER, glow: true, get size() { return function () { return 0.3 + 0.16 * Math.cbrt(L.p.mass); }; }, at: function (i, o) { o[0] = o[1] = 0; o[2] = deep(0) + 0.3; }},
      {id: "body", type: "ball", tints: TINT, moves: true, max: 6, trail: 420, count: function () { return B.length; }, size: function () { return 0.17; }, at: function (i, o) { var b = B[i]; if (!b) { o[0] = NaN; return; } o[0] = b[0]; o[1] = b[1]; o[2] = deep(Math.hypot(b[0], b[1])) + 0.13; }}
    ], stats: function () {
      var b = B[B.length - 1]; if (!b) { L.stat("speed", "–"); L.stat("path", L.t("Gone~Foi embora")); L.stat("far", "–"); return; }
      var v = Math.hypot(b[2], b[3]), r = Math.hypot(b[0], b[1]), e = v * v / 2 - pull() / Math.sqrt(r * r + E * E);
      L.stat("speed", AV.fixed(v, 2)); L.stat("far", AV.fixed(r, 2)); L.stat("path", e < 0 ? L.t("Bound~Preso") : L.t("Escaping~Escapando"));
    }});
  });

  // -- how a sphere can swing --------------------------------------------------------------------------------------------------
  AV.lab("orbitals", function (L) {
    var NU = 128, NV = 72, T = new Float32Array((NU + 1) * (NV + 1)), S = null, sign = ramp([[0, "#ff9d3c"], [0.34, "#c9682a"], [0.5, "#24303c"], [0.66, "#2a78c8"], [1, "#74c8ff"]]);
    function legendre(l, m, x) {
      var p = 1, s = Math.sqrt(Math.max(0, 1 - x * x)), f = 1, i; for (i = 1; i <= m; i++) { p *= f * s; f += 2; } if (l === m) return p;
      var q = x * (2 * m + 1) * p; for (i = m + 2; i <= l; i++) { var n = ((2 * i - 1) * x * q - (i + m - 1) * p) / (i - m); p = q; q = n; } return q;
    }
    function order() { return AV.clamp(L.p.m, -L.p.l, L.p.l); }
    function table() {
      if (L.p.m !== order()) L.set("m", order(), true);
      L.show("height", L.p.view === "ball");
      var l = L.p.l, m = Math.abs(order()), top = 0, i, j, y;
      for (j = 0; j <= NV; j++) { y = legendre(l, m, Math.cos(Math.PI * j / NV)); for (i = 0; i <= NU; i++) { var a = TAU * i / NU, v = y * (order() < 0 ? Math.sin(m * a) : Math.cos(m * a)); T[i * (NV + 1) + j] = v; top = Math.max(top, Math.abs(v)); } }
      for (i = 0; i < T.length; i++) T[i] /= top || 1;
    }
    function read(u, v) { return T[Math.round(u) * (NV + 1) + Math.round(v)]; }
    return scene(L, {half: 2.1, tall: 0.9, floor: true, ground: -2.1, setup: table, made: function (s) { S = s; }, objects: [
      {id: "shape", type: "surface", color: ORANGE, color2: BLUE, moves: true, nu: NU, nv: NV, clip: false, wire: function () { return L.p.mesh; }, range: function () { return [0, NU, 0, NV]; }, paint: sign, shade: function (u, v) { return 0.5 + 0.5 * read(u, v) * (L.p.view === "ball" ? Math.cos(2.2 * (S ? S.t : 0)) : 1); },
        at: function (u, v, o) { var y = read(u, v), r = L.p.view === "ball" ? 1.35 * (1 + L.p.height * y * Math.cos(2.2 * (S ? S.t : 0))) : 2 * Math.abs(y), a = TAU * u / NU, b = Math.PI * v / NV; o[0] = r * Math.sin(b) * Math.cos(a); o[1] = r * Math.sin(b) * Math.sin(a); o[2] = r * Math.cos(b); }}
    ], stats: function () { L.stat("name", "spdfgh"[L.p.l] + (L.p.l ? "  (" + L.p.l + ", " + AV.fmt(order()) + ")" : "  (0, 0)")); L.stat("planes", String(Math.abs(order()))); L.stat("cones", String(L.p.l - Math.abs(order()))); }});
  });

  // -- a charge in an electric and a magnetic field -------------------------------------------------------------------------------
  AV.lab("lorentz", function (L) {
    var H = 3.6, F = [0, 0, 0];
    function wrap(x) { return ((x + H) % (2 * H) + 2 * H) % (2 * H) - H; }
    function across() { return L.p.v * Math.sin(L.p.pitch * Math.PI / 180); }
    function radius() { return L.p.B && L.p.q ? L.p.m * across() / Math.abs(L.p.q * L.p.B) : Infinity; }
    function force(y, out) { out[0] = L.p.q * ((L.p.along ? 0 : L.p.E) + y[4] * L.p.B); out[1] = -L.p.q * y[3] * L.p.B; out[2] = L.p.q * (L.p.along ? L.p.E : 0); }
    var S = null, at = function (o) { var y = S ? S.y : [0, 0, 0, 0, 0, 0]; o[0] = wrap(y[0]); o[1] = wrap(y[1]); o[2] = wrap(y[2]); };
    return scene(L, {half: H, tall: 0.92, wide: 0.95, box: true, ground: -H, lead: 16, fresh: ["v", "pitch"], made: function (s) { S = s; }, setup: function () {}, state: {
      y: function () { var r = Math.min(2.6, radius()); return [0, isFinite(radius()) ? r * Math.sign(L.p.q || 1) : 0, -H * 0.9, across(), 0, L.p.v * Math.cos(L.p.pitch * Math.PI / 180)]; },
      rate: function (t, y, d) { force(y, F); d[0] = y[3]; d[1] = y[4]; d[2] = y[5]; d[3] = F[0] / L.p.m; d[4] = F[1] / L.p.m; d[5] = F[2] / L.p.m; }}, objects: [
      {id: "magnetic", type: "arrow", color: "#3f86c8", max: 9, count: function () { return L.p.B ? 9 : 0; }, size: function () { return 0.014 + 0.007 * Math.abs(L.p.B); }, ends: function (i, o) { var x = (i % 3 - 1) * 2.7, y = (Math.floor(i / 3) - 1) * 2.7, s = Math.sign(L.p.B) * H * 0.92; o[0] = o[3] = x; o[1] = o[4] = y; o[2] = -s; o[5] = s; }},
      {id: "electric", type: "arrow", color: AMBER, max: 4, count: function () { return L.p.E ? 4 : 0; }, size: function () { return 0.045; }, ends: function (i, o) { var l = 2.4 * Math.abs(L.p.E) + 0.5, s = Math.sign(L.p.E) * l / 2, a = (i % 2 ? 1 : -1) * 2, b = (i > 1 ? 1 : -1) * 2; if (L.p.along) { o[0] = o[3] = a * 0.7; o[1] = o[4] = b * 0.7; o[2] = -s; o[5] = s; } else { o[0] = -s; o[3] = s; o[1] = o[4] = a; o[2] = o[5] = b; } }},
      {id: "charge", type: "ball", color: ROSE, color2: ORANGE, moves: true, trail: 1500, trailWidth: 3.2, glow: true, size: function () { return 0.2 + 0.05 * Math.cbrt(L.p.m); }, shade: function () { return 0; }, at: function (i, o) { at(o); }},
      {id: "velocity", type: "arrow", color: GREEN, moves: true, outside: true, size: function () { return 0.05; }, ends: function (i, o) { at(o); var y = S.y, k = 0.42; o[3] = o[0] + y[3] * k; o[4] = o[1] + y[4] * k; o[5] = o[2] + y[5] * k; }},
      {id: "force", type: "arrow", color: VIOLET, moves: true, outside: true, size: function () { return 0.05; }, ends: function (i, o) { at(o); force(S.y, F); var l = Math.hypot(F[0], F[1], F[2]), k = l ? Math.min(0.32, 1.5 / l) : 0; o[3] = o[0] + F[0] * k; o[4] = o[1] + F[1] * k; o[5] = o[2] + F[2] * k; }}
    ], stats: function (S) {
      var y = S.y; force(y, F); L.stat("speed", AV.fixed(Math.hypot(y[3], y[4], y[5]), 2)); L.stat("push", AV.fixed(Math.hypot(F[0], F[1], F[2]), 2));
      L.stat("radius", isFinite(radius()) ? AV.fixed(radius(), 2) : "∞"); L.stat("turn", L.p.B && L.p.q ? AV.fixed(TAU * L.p.m / Math.abs(L.p.q * L.p.B), 2) + " s" : "–");
    }});
  });

  // -- shapes from four dimensions -----------------------------------------------------------------------------------------------------
  AV.lab("tesseract", function (L) {
    var V = [], E = [], P = [], A = [0.5, 0.2, 0.3], CELLS = {cube: 8, simplex: 5, cross: 16, twenty: 24}, S = null;
    function corners() {
      var v = [], i, j, s, t;
      if (L.p.shape === "cube") for (i = 0; i < 16; i++) v.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1, i & 8 ? 1 : -1]);
      else if (L.p.shape === "cross") for (i = 0; i < 4; i++) for (s = -1; s < 2; s += 2) { var q = [0, 0, 0, 0]; q[i] = s; v.push(q); }
      else if (L.p.shape === "twenty") for (i = 0; i < 4; i++) for (j = i + 1; j < 4; j++) for (s = -1; s < 2; s += 2) for (t = -1; t < 2; t += 2) { var w = [0, 0, 0, 0]; w[i] = s; w[j] = t; v.push(w); }
      else { var h = 1 / Math.sqrt(5); v = [[1, 1, 1, -h], [1, -1, -1, -h], [-1, 1, -1, -h], [-1, -1, 1, -h], [0, 0, 0, 4 * h]]; }
      return v.map(function (q) { var l = Math.hypot(q[0], q[1], q[2], q[3]); return q.map(function (x) { return x / l; }); });
    }
    function build() {
      V = corners(); E = []; var i, j, d, least = Infinity, D = function (a, b) { return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2], a[3] - b[3]); };
      for (i = 0; i < V.length; i++) for (j = 0; j < i; j++) least = Math.min(least, D(V[i], V[j]));
      for (i = 0; i < V.length; i++) for (j = 0; j < i; j++) { d = D(V[i], V[j]); if (d < least * 1.01) E.push([j, i]); }
      project();
    }
    function project() {
      P = V.map(function (v) {
        var q = v.slice(), t; [0, 1, 2].forEach(function (a) { var c = Math.cos(A[a]), s = Math.sin(A[a]); t = q[a] * c - q[3] * s; q[3] = q[a] * s + q[3] * c; q[a] = t; });
        var k = L.p.eye / (L.p.eye - q[3]) * 2 * (L.p.eye - 1) / L.p.eye; return [q[0] * k, q[1] * k, q[2] * k, q[3], k];
      });
    }
    build();
    return scene(L, {half: 1.5, tall: 0.9, ground: -1.9, floor: true, setup: function (id) { if (id && id !== "xw" && id !== "yw" && id !== "zw") build(); }, begin: function (s, id) { if (!id) A = [0.5, 0.2, 0.3]; }, tick: function (dt) { A[0] += L.p.xw * dt; A[1] += L.p.yw * dt; A[2] += L.p.zw * dt; project(); }, objects: [
      {id: "edges", type: "rod", color: BLUE, color2: AMBER, moves: true, max: 96, count: function () { return E.length; }, size: function (i) { return 0.03 * (P[E[i][0]][4] + P[E[i][1]][4]) / 2 + 0.018; }, shade: function (i) { return 0.5 + (P[E[i][0]][3] + P[E[i][1]][3]) / 4 * 1.2; }, ends: function (i, o) { var a = P[E[i][0]], b = P[E[i][1]]; o[0] = a[0]; o[1] = a[1]; o[2] = a[2]; o[3] = b[0]; o[4] = b[1]; o[5] = b[2]; }},
      {id: "corners", type: "ball", color: BLUE, color2: AMBER, moves: true, max: 24, count: function () { return P.length; }, size: function (i) { return 0.06 + 0.055 * P[i][4]; }, shade: function (i) { return 0.5 + P[i][3] * 0.6; }, at: function (i, o) { o[0] = P[i][0]; o[1] = P[i][1]; o[2] = P[i][2]; }}
    ], stats: function () { L.stat("corners", String(V.length)); L.stat("edges", String(E.length)); L.stat("cells", String(CELLS[L.p.shape])); }});
  });

  // -- a current that never thins out ----------------------------------------------------------------------------------------------------
  AV.lab("curl", function (L) {
    var K = [], S = null, TONES = {aurora: [TEAL, VIOLET], fire: ["#ff5a3c", AMBER], ocean: ["#3d7bff", CYAN], candy: [ROSE, CYAN]};
    (function () { var r = AV.random(5); for (var i = 0; i < 9; i++) { var a = r() * TAU, z = r() * 2 - 1, s = Math.sqrt(1 - z * z), l = 0.7 + 1.5 * r() * (i > 4 ? 1.6 : 1), k = [l * s * Math.cos(a), l * s * Math.sin(a), l * z], b = [r() - 0.5, r() - 0.5, r() - 0.5], w = 1 / l; K.push([k, [(k[1] * b[2] - k[2] * b[1]) * w, (k[2] * b[0] - k[0] * b[2]) * w, (k[0] * b[1] - k[1] * b[0]) * w], r() * TAU, (r() - 0.5) * 0.7]); } })();
    return scene(L, {half: 2.6, tall: 0.95, box: true, ground: -2.6, made: function (s) { S = s; }, objects: [
      {id: "current", type: "flow", get color() { return TONES[L.p.tones][0]; }, get color2() { return TONES[L.p.tones][1]; }, reach: 2.6, max: 1400, trail: 26, dot: 0.15, count: function () { return L.p.count; }, rate: function () { return L.p.strength; },
        push: function (x, y, z, o) { var a = 0, b = 0, c = 0, s = L.p.scale, t = S ? S.t : 0; for (var i = 0; i < K.length; i++) { var q = K[i], f = 1.5 * Math.cos(s * (q[0][0] * x + q[0][1] * y + q[0][2] * z) + q[2] + q[3] * t); a += q[1][0] * f; b += q[1][1] * f; c += q[1][2] * f; } o[0] = a; o[1] = b; o[2] = c; }}
    ], stats: function () { L.stat("count", String(L.p.count)); L.stat("size", AV.fixed(TAU / (1.6 * L.p.scale), 1)); L.stat("gather", "0"); }});
  });

  // -- cloth --------------------------------------------------------------------------------------------------------------------------------
  AV.lab("cloth", function (L) {
    var W = 38, H = 28, N = W * H, X = new Float32Array(N * 3), O = new Float32Array(N * 3), F = new Float32Array(N * 3), pin = new Uint8Array(N), held = [], J = [], left = 0, gust = 0, S = null, time = 0, gap = 3.6 / (W - 1), BALL = [0, 0, -0.35, 1.02], worst = 0, LOW = -1.75;
    function id(i, j) { return i * H + j; }
    function lying() { return L.p.hang === "ball" || L.p.hang === "four"; }
    (function () {                                             // threads along, across, on the diagonal and over two: that is what makes it cloth
      [[1, 0, 1], [0, 1, 1], [1, 1, 0.55], [1, -1, 0.55], [2, 0, 0.16], [0, 2, 0.16]].forEach(function (q) { for (var i = 0; i < W; i++) for (var j = 0; j < H; j++) { var a = i + q[0], b = j + q[1]; if (a < W && b >= 0 && b < H) J.push([id(i, j) * 3, id(a, b) * 3, Math.hypot(q[0], q[1]) * gap, q[2]]); } });
    })();
    function begin() {
      held = []; pin.fill(0); gust = 0; left = 0; time = 0;
      for (var i = 0; i < W; i++) for (var j = 0; j < H; j++) {
        var n = id(i, j) * 3, slack = L.p.hang === "rail" ? 0.74 : L.p.hang === "corners" ? 0.9 : 1, x = (i - (W - 1) / 2) * gap * slack, y = (j - (H - 1) / 2) * gap;
        if (lying()) { X[n] = x; X[n + 1] = y; X[n + 2] = L.p.hang === "ball" ? 1.25 : 0.7; } else { X[n] = x; X[n + 1] = L.p.hang === "rail" ? 0.1 * Math.sin(i * TAU / 4 + 0.8) * Math.min(1, j / 3) : 0.02 * Math.sin(i * 0.9); X[n + 2] = 1.35 - j * gap; }
        var h = L.p.hang, on = h === "rail" ? j === 0 && i % 4 === 0 || j === 0 && i === W - 1 : h === "corners" ? j === 0 && (i === 0 || i === W - 1) : h === "flag" ? i === 0 && j % 3 === 0 : h === "four" ? (i === 0 || i === W - 1) && (j === 0 || j === H - 1) : false;
        if (on) { pin[id(i, j)] = 1; held.push(id(i, j)); }
      }
      O.set(X);
    }
    function tick(dt) {
      left += dt; var h = 1 / 120, n = 0; while (left >= h && n++ < 5) { left -= h; step(h); } if (n >= 5) left = 0;
    }
    function step(h) {
      var i, j, k, n, a, b; time += h; gust = Math.max(0, gust - h * 0.9);
      F.fill(0);
      var flow = (L.p.wind + gust * 9) * (L.p.hang === "flag" ? 2.1 : 1), wx = L.p.hang === "flag" ? 1 : 0.15, wy = L.p.hang === "flag" ? 0.3 : 1;
      if (flow) for (i = 0; i < W - 1; i++) for (j = 0; j < H - 1; j++) {  // the wind pushes on the area a patch turns to it
        a = id(i, j) * 3; b = id(i + 1, j) * 3; n = id(i, j + 1) * 3;
        var ux = X[b] - X[a], uy = X[b + 1] - X[a + 1], uz = X[b + 2] - X[a + 2], vx = X[n] - X[a], vy = X[n + 1] - X[a + 1], vz = X[n + 2] - X[a + 2], nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, l = Math.hypot(nx, ny, nz) || 1;
        var s = flow * (0.62 + 0.38 * Math.sin(time * 2.1 + X[a] * 1.7) * Math.sin(time * 1.3 + X[a + 2] * 2.3 + 1)), hit = ((wx * s - (X[a] - O[a]) / h * 0.4) * nx + (wy * s - (X[a + 1] - O[a + 1]) / h * 0.4) * ny - (X[a + 2] - O[a + 2]) / h * 0.4 * nz) / l;
        nx *= hit / l; ny *= hit / l; nz *= hit / l; F[a] += nx; F[a + 1] += ny; F[a + 2] += nz; F[b] += nx; F[b + 1] += ny; F[b + 2] += nz;
      }
      var keep = 1 - L.p.damping * h * 2.2;
      for (i = 0; i < N; i++) { if (pin[i]) continue; n = i * 3; for (k = 0; k < 3; k++) { var x = X[n + k], v = (x - O[n + k]) * keep; O[n + k] = x; X[n + k] = x + v + (F[n + k] * 0.9 - (k === 2 ? L.p.gravity : 0)) * h * h; } }
      worst = 0;
      for (var r = 0, all = 5 + Math.round(L.p.stiff * 13); r < all; r++) for (i = 0; i < J.length; i++) {
        var q = J[i], A = q[0], B = q[1], dx = X[B] - X[A], dy = X[B + 1] - X[A + 1], dz = X[B + 2] - X[A + 2], d = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1e-6, off = (d - q[2]) / d, pa = pin[A / 3], pb = pin[B / 3];
        if (off > worst && r === all - 1 && q[3] === 1) worst = off;
        if (pa && pb) continue; off *= q[3] * (0.35 + 0.65 * L.p.stiff) * (pa || pb ? 1 : 0.5);
        if (!pa) { X[A] += dx * off; X[A + 1] += dy * off; X[A + 2] += dz * off; } if (!pb) { X[B] -= dx * off; X[B + 1] -= dy * off; X[B + 2] -= dz * off; }
      }
      for (i = 0; i < N; i++) {
        n = i * 3;
        if (L.p.hang === "ball") { var ex = X[n] - BALL[0], ey = X[n + 1] - BALL[1], ez = X[n + 2] - BALL[2], e = Math.hypot(ex, ey, ez), R = BALL[3] + 0.035; if (e < R) { X[n] = BALL[0] + ex / e * R; X[n + 1] = BALL[1] + ey / e * R; X[n + 2] = BALL[2] + ez / e * R; for (k = 0; k < 3; k++) O[n + k] += (X[n + k] - O[n + k]) * 0.55; } }
        if (X[n + 2] < LOW + 0.03) { X[n + 2] = LOW + 0.03; O[n] += (X[n] - O[n]) * 0.7; O[n + 1] += (X[n + 1] - O[n + 1]) * 0.7; O[n + 2] = X[n + 2]; }
      }
    }
    begin();
    return scene(L, {half: 1.85, tall: 0.9, wide: 0.95, theta: 0.45, center: [0, 0, -0.15], ground: LOW, fresh: ["hang"], begin: begin, tick: tick, made: function (s) { S = s; }, press: function (what) { if (what === "gust") gust = 1; else { begin(); S.restart(); } }, objects: [
      {id: "cloth", type: "surface", color: ROSE, color2: VIOLET, moves: true, nu: W - 1, nv: H - 1, clip: false, skin: {roughness: 0.62, clearcoat: 0.12, sheen: 1, sheenRoughness: 0.5, sheenColor: new THREE.Color("#ffd7ea")}, wire: function () { return L.p.mesh; }, wireAlpha: 0.4, range: function () { return [0, W - 1, 0, H - 1]; }, shade: function (u, v) { return v / (H - 1); }, at: function (u, v, o) { var n = id(Math.round(u), Math.round(v)) * 3; o[0] = X[n]; o[1] = X[n + 1]; o[2] = X[n + 2]; }},
      {id: "rail", type: "rod", color: "#9aa8b6", hidden: function () { return lying(); }, size: function () { return 0.075; }, ends: function (i, o) { var flag = L.p.hang === "flag"; o[0] = flag ? -1.84 : -1.75; o[1] = o[4] = 0; o[2] = flag ? LOW : 1.42; o[3] = flag ? -1.84 : 1.75; o[5] = flag ? 1.5 : 1.42; }},
      {id: "rings", type: "ball", color: AMBER, max: 40, moves: true, count: function () { return held.length; }, size: function () { return 0.075; }, at: function (i, o) { var n = held[i] * 3; o[0] = X[n]; o[1] = X[n + 1]; o[2] = X[n + 2]; }},
      {id: "ball", type: "ball", color: "#3f7fd0", hidden: function () { return L.p.hang !== "ball"; }, sized: true, size: function () { return BALL[3]; }, at: function (i, o) { o[0] = BALL[0]; o[1] = BALL[1]; o[2] = BALL[2]; }}
    ], stats: function () { L.stat("points", String(N)); L.stat("threads", String(J.length)); L.stat("stretch", AV.fixed(worst * 100, 1) + " %"); }});
  });

  // -- a landscape out of noise -----------------------------------------------------------------------------------------------------------------
  AV.lab("terrain", function (L) {
    var n2 = noise(4), seed = 4, S = null, way = 0, land = 0, top = 0, seen = 0, dry = 0, M = 3;
    var soil = ramp([[0, "#12365e"], [0.3, "#1f5f8f"], [0.365, "#d9c48f"], [0.42, "#6fae5a"], [0.6, "#3c7a46"], [0.74, "#77716a"], [0.86, "#9aa0a6"], [0.93, "#eef5fb"], [1, "#ffffff"]]);
    function high(x, y) {
      var a = 1, f = L.p.scale, sum = 0, all = 0; x += 31.7; y += 12.3 + way;
      for (var i = 0; i < L.p.octaves; i++) { var v = n2(x * f + i * 17.1, y * f - i * 9.3); sum += a * (L.p.ridges ? 1 - 2.1 * Math.abs(v) : v * 1.25); all += a; a *= L.p.rough; f *= 2.03; }
      return sum / all;
    }
    function level() { return -1 + 2 * L.p.water; }
    return scene(L, {half: 3.1, tall: 0.55, wide: 1, ground: -1.5, floor: true, made: function (s) { S = s; }, setup: function () { }, tick: function (dt) { if (L.p.fly) way += dt * 0.5; }, press: function (id, s) { if (id === "seed") { seed++; n2 = noise(seed * 7 + 1); s.stale(); s.regrow(); } }, objects: [
      {id: "land", type: "surface", color: "#4f8a55", color2: WHITE, get moves() { return L.p.fly; }, nu: 128, nv: 128, clip: false, skin: {roughness: 0.86, clearcoat: 0.04}, wire: function () { return L.p.mesh; }, wireAlpha: 0.22, range: function () { return [-M, M, -M, M]; }, before: function () { land = top = 0; seen = 0; },
        at: function (x, y, o) { var z = high(x, y); seen++; if (z > level()) land++; if (z > top) top = z; o[0] = x; o[1] = y; o[2] = z * L.p.height; },
        shade: function (u, v, x, y, z) { var h = z / L.p.height, w = level(); return h < w ? 0.33 * Math.max(0, 1 - (w - h) * 1.1) : 0.345 + 0.655 * Math.pow((h - w) / Math.max(0.15, 0.95 - w), 0.95); }, paint: soil},
      {id: "water", type: "surface", color: "#2f8fdc", color2: "#6fd0ff", opacity: 0.55, nu: 24, nv: 24, clip: false, skin: {roughness: 0.08, clearcoat: 1}, hidden: function () { return L.p.water <= 0; }, range: function () { return [-M, M, -M, M]; }, shade: function () { return 0.3; }, at: function (x, y, o) { o[0] = x; o[1] = y; o[2] = level() * L.p.height; }}
    ], stats: function () { if (seen) dry = land / seen; L.stat("land", AV.fixed(dry * 100, 0) + " %"); L.stat("top", AV.fixed(Math.max(0, top - level()) * L.p.height, 2)); L.stat("layers", String(L.p.octaves)); }});
  });

  // -- the game of life in a cube -------------------------------------------------------------------------------------------------------------------
  AV.lab("life3d", function (L) {
    var RULES = {r4555: [[4, 5], [5]], r5766: [[5, 6, 7], [6]], clouds: [[13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26], [13, 14, 17, 18, 19]], crystal: [[0, 1, 2, 3, 4, 5, 6], [1, 3], true]};
    var N = 16, now, was, age, list = [], part = 0, turn = 0, live = 0, still = 0, S = null, MAX = 5200;
    function seed() {
      N = L.p.size; now = new Uint8Array(N * N * N); was = new Uint8Array(N * N * N); age = new Uint8Array(N * N * N); turn = 0; part = 0; still = 0;
      var c = (N - 1) / 2, i, j, k, c2 = c + 1;
      if (L.p.rule === "crystal") { var m = Math.floor(N / 2); now[(m * N + m) * N + m] = 1; }
      else for (i = 0; i < N; i++) for (j = 0; j < N; j++) for (k = 0; k < N; k++) if (Math.hypot(i - c, j - c, k - c) < c2 * 1.2 && L.rnd() < L.p.fill) now[(i * N + j) * N + k] = 1;
      gather();
    }
    function gather() { list = []; live = 0; for (var i = 0; i < now.length; i++) { if (now[i]) live++; if ((now[i] || was[i]) && list.length < MAX) list.push(i); } }
    function next() {
      var rule = RULES[L.p.rule], stay = new Uint8Array(27), birth = new Uint8Array(27), i, j, k, a, b, c, n, out = new Uint8Array(now.length), change = 0, wrap = !rule[2];
      rule[0].forEach(function (x) { stay[x] = 1; }); rule[1].forEach(function (x) { birth[x] = 1; });
      for (i = 0; i < N; i++) for (j = 0; j < N; j++) for (k = 0; k < N; k++) {
        n = 0;
        for (a = -1; a < 2; a++) for (b = -1; b < 2; b++) for (c = -1; c < 2; c++) {
          if (!a && !b && !c || rule[2] && Math.abs(a) + Math.abs(b) + Math.abs(c) !== 1) continue;
          var x = i + a, y = j + b, z = k + c; if (wrap) { x = (x + N) % N; y = (y + N) % N; z = (z + N) % N; } else if (x < 0 || y < 0 || z < 0 || x >= N || y >= N || z >= N) continue;
          n += now[(x * N + y) * N + z];
        }
        var q = (i * N + j) * N + k; out[q] = now[q] ? stay[n] : birth[n]; if (out[q] !== now[q]) change++; age[q] = out[q] ? now[q] ? Math.min(12, age[q] + 1) : 0 : age[q];
      }
      was = now; now = out; turn++; gather(); still = change ? 0 : still + 1;
    }
    seed();
    return scene(L, {half: 8.4, tall: 0.95, wide: 0.95, box: true, ground: -8.4, fresh: ["rule", "size", "fill"], begin: seed, made: function (s) { S = s; }, press: function (id) { if (id === "step") { next(); part = 1; S.stale(); } else { L.rnd(); seed(); S.restart(); } },
      tick: function (dt) { part += dt * L.p.pace; if (part >= 1) { part = Math.min(part - 1, 1); if (live && still < 3 && !(L.p.rule === "crystal" && turn > N * 1.4)) next(); else if (still++ > 3 * L.p.pace || !live && still > 2 * L.p.pace) { seed(); } else { was = now.slice(); gather(); } } }, objects: [
      {id: "cells", type: "ball", shape: "cube", color: "#d6f6ff", color2: "#3f5bff", moves: true, max: MAX, sized: true, count: function () { return list.length; }, shade: function (i) { return Math.min(1, age[list[i]] / 4 + 0.12); },
        size: function (i) { var q = list[i], f = Math.min(1, part * 1.8); return 0.43 * (15.6 / N) * (now[q] ? was[q] ? 1 : 0.15 + 0.85 * f : 1 - f); }, at: function (i, o) { var q = list[i], c = (N - 1) / 2, s = 15.6 / N; o[2] = (q % N - c) * s; o[1] = (Math.floor(q / N) % N - c) * s; o[0] = (Math.floor(q / N / N) - c) * s; }}
    ], stats: function () { L.stat("turn", String(turn)); L.stat("live", String(live)); L.stat("full", AV.fixed(100 * live / (N * N * N), 1) + " %"); }});
  });

  // -- a tree out of one rule ----------------------------------------------------------------------------------------------------------------------------
  AV.lab("tree", function (L) {
    var E = [], G = [], D = [], leaf = [], deep = 1, MAX = 5000, S = null, seed = 3, KIND = {
      oak: {arms: [[1, 0], [1, 120], [1, 240]], rule: "F → F[+F][+F][+F]"}, pine: {lead: 0.9, arms: [[2.6, 0, 0.62], [2.6, 72, 0.62], [2.6, 144, 0.62], [2.6, 216, 0.62], [2.6, 288, 0.62]], side: [[1.4, 0, 0.55], [1.4, 180, 0.55]], rule: "F → F[+S]⁵F"},
      bush: {arms: [[1, 0], [1, 90], [1, 180], [1, 270]], rule: "F → F[+F]⁴"}, fern: {lead: 0.88, bend: 6, arms: [[2, 0, 0.62], [2, 180, 0.62]], side: [[1.7, 0, 0.5], [1.7, 180, 0.5]], flat: true, rule: "F → F[+S][−S]F"}};
    function turned(d, u, tilt, about) {                        // lean ``tilt`` away from d, towards the side that lies ``about`` round it
      var w = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]], c = Math.cos(about), s = Math.sin(about), e = [u[0] * c + w[0] * s, u[1] * c + w[1] * s, u[2] * c + w[2] * s], a = Math.cos(tilt), b = Math.sin(tilt);
      return [[d[0] * a + e[0] * b, d[1] * a + e[1] * b, d[2] * a + e[2] * b], [e[0] * a - d[0] * b, e[1] * a - d[1] * b, e[2] * a - d[2] * b]];
    }
    function build() {
      var k = KIND[L.p.species], rnd = AV.random(seed), R = Math.PI / 180, row = [[[0, 0, 0], [0, 0, 1], [1, 0, 0], 1, 0.085, true]], level = 0; E = []; G = []; D = []; leaf = [];
      while (row.length && level < L.p.steps) {
        var more = [];
        for (var i = 0; i < row.length && D.length < MAX; i++) {
          var q = row[i], l = q[3] * (1 + L.p.wild * (rnd() - 0.5)), p = q[0], d = q[1], tip = [p[0] + d[0] * l, p[1] + d[1] * l, p[2] + d[2] * l], last = level === L.p.steps - 1, kids = q[5] || !k.side ? k.arms : k.side, twist = k.flat ? 0 : level * 137.5 * R + rnd() * 6 * L.p.wild;
          E.push(p[0], p[1], p[2], tip[0], tip[1], tip[2]); G.push(q[4]); D.push(level);
          if (last || q[3] < 0.05) { leaf.push(tip[0], tip[1], tip[2], level); continue; }
          if (k.lead) { var b = turned(d, q[2], (k.bend || 0) * R + L.p.wild * (rnd() - 0.5) * 0.35, 0); more.push([tip, b[0], b[1], q[3] * k.lead * (0.75 + L.p.decay * 0.32), q[4] * 0.86, q[5]]); }
          if (k.lead && !level) continue;
          kids.forEach(function (a) { var t = Math.min(1.9, L.p.angle * R * a[0] * (k.lead ? 0.9 : 1) + L.p.wild * (rnd() - 0.5) * 0.7), b = turned(d, q[2], t, a[1] * R + twist + L.p.wild * (rnd() - 0.5)); more.push([tip, b[0], b[1], q[3] * (a[2] || 1) * L.p.decay, q[4] * (k.lead ? 0.5 : 0.68), false]); });
        }
        row = more; level++;
      }
      deep = Math.max(1, level - 1);
    }
    build();
    return scene(L, {tall: 0.9, open: 2.6, made: function (s) { S = s; }, setup: function (id) { if (id && id !== "leaves") build(); }, begin: function (s) { s.regrow(); }, fresh: ["species"], press: function (id, s) { seed++; build(); s.stale(); s.regrow(); }, objects: [
      {id: "wood", type: "rod", color: "#c08a5a", color2: "#8fbf6a", taper: 0.72, max: MAX, count: function () { return D.length; }, size: function (i) { return Math.max(0.012, G[i]); }, shade: function (i) { return Math.pow(D[i] / deep, 1.6); }, when: function (i) { return D[i] / (deep + 1); }, ends: function (i, o) { for (var j = 0; j < 6; j++) o[j] = E[i * 6 + j]; }},
      {id: "leaves", type: "ball", color: "#5fc46f", color2: "#c8f07a", max: 3600, hidden: function () { return !L.p.leaves; }, count: function () { return leaf.length / 4; }, size: function (i) { return 0.07 + 0.05 * ((i * 7919) % 97) / 97; }, shade: function (i) { return ((i * 5231) % 89) / 89; }, when: function () { return 1; }, at: function (i, o) { o[0] = leaf[i * 4]; o[1] = leaf[i * 4 + 1]; o[2] = leaf[i * 4 + 2]; }}
    ], stats: function () { L.stat("branches", String(D.length)); L.stat("leaves", String(leaf.length / 4)); L.stat("rule", KIND[L.p.species].rule); }});
  });

  // -- a flock in the air ------------------------------------------------------------------------------------------------------------------------------------
  AV.lab("flock3d", function (L) {
    var MAX = 420, H = 3, P = new Float32Array(MAX * 3), V = new Float32Array(MAX * 3), A = new Float32Array(MAX * 3), near = new Float32Array(MAX), S = null, one = 0, rnd = AV.random(9), hawk = [2, 2, 1], swoop = [0, 0, 0];
    function begin() { for (var i = 0; i < MAX * 3; i++) { P[i] = (rnd() * 2 - 1) * H * 0.85; V[i] = (rnd() * 2 - 1) * 1.6; } }
    function tick(dt) {
      var n = L.p.count, i, j, k, sx = 0, sy = 0, sz = 0, R2 = 0.95 * 0.95, C2 = 0.38 * 0.38, top = 2.6, low = 1.2;
      for (i = 0; i < n; i++) {
        var a = i * 3, x = P[a], y = P[a + 1], z = P[a + 2], c = 0, cx = 0, cy = 0, cz = 0, vx = 0, vy = 0, vz = 0, px = 0, py = 0, pz = 0;
        for (j = 0; j < n; j++) {
          if (j === i) continue; var b = j * 3, dx = P[b] - x, dy = P[b + 1] - y, dz = P[b + 2] - z, d = dx * dx + dy * dy + dz * dz;
          if (d > R2) continue; c++; cx += dx; cy += dy; cz += dz; vx += V[b]; vy += V[b + 1]; vz += V[b + 2]; if (d < C2) { var s = 1 / (d + 0.02); px -= dx * s; py -= dy * s; pz -= dz * s; }
        }
        near[i] += (c - near[i]) * 0.1; A[a] = A[a + 1] = A[a + 2] = 0;
        if (c) { A[a] = cx / c * L.p.together * 2 + (vx / c - V[a]) * L.p.align * 1.6 + px * L.p.apart * 0.42; A[a + 1] = cy / c * L.p.together * 2 + (vy / c - V[a + 1]) * L.p.align * 1.6 + py * L.p.apart * 0.42; A[a + 2] = cz / c * L.p.together * 2 + (vz / c - V[a + 2]) * L.p.align * 1.6 + pz * L.p.apart * 0.42; }
        for (k = 0; k < 3; k++) { var e = P[a + k], w = H - 0.8; if (e > w) A[a + k] -= (e - w) * 9; if (e < -w) A[a + k] -= (e + w) * 9; A[a + k] += (rnd() - 0.5) * 0.8; }
        if (L.p.hawk) { var hx = x - hawk[0], hy = y - hawk[1], hz = z - hawk[2], hd = hx * hx + hy * hy + hz * hz; if (hd < 2.4) { hd = 9 / (hd + 0.25); A[a] += hx * hd; A[a + 1] += hy * hd; A[a + 2] += hz * hd; } }
      }
      for (i = 0; i < n; i++) { a = i * 3; for (k = 0; k < 3; k++) V[a + k] += A[a + k] * dt; var v = Math.hypot(V[a], V[a + 1], V[a + 2]) || 1e-6, f = v > top ? top / v : v < low ? low / v : 1; for (k = 0; k < 3; k++) { V[a + k] *= f; P[a + k] = AV.clamp(P[a + k] + V[a + k] * dt, -H, H); } v *= f; sx += V[a] / v; sy += V[a + 1] / v; sz += V[a + 2] / v; }
      one += (Math.hypot(sx, sy, sz) / n - one) * 0.06;
      if (L.p.hawk) { var m = [0, 0, 0]; for (i = 0; i < n; i++) for (k = 0; k < 3; k++) m[k] += P[i * 3 + k] / n; for (k = 0; k < 3; k++) { swoop[k] += ((m[k] - hawk[k]) * 1.5 + Math.sin(S.t * (0.7 + k * 0.23) + k) * 2.4) * dt; swoop[k] *= 1 - 0.55 * dt; hawk[k] = AV.clamp(hawk[k] + swoop[k] * dt, -H, H); } }
    }
    begin();
    return scene(L, {half: H, tall: 0.95, wide: 0.95, box: true, ground: -H, begin: function (s, id) { if (!id) begin(); }, tick: tick, made: function (s) { S = s; }, objects: [
      {id: "birds", type: "arrow", dart: true, color: BLUE, color2: "#e9fbff", moves: true, max: MAX, count: function () { return L.p.count; }, size: function () { return 0.05; }, shade: function (i) { return near[i] / 26; }, ends: function (i, o) { var a = i * 3, v = 0.145 / (Math.hypot(V[a], V[a + 1], V[a + 2]) || 1); for (var k = 0; k < 3; k++) { o[k] = P[a + k] - V[a + k] * v; o[k + 3] = P[a + k] + V[a + k] * v; } }},
      {id: "hawk", type: "ball", color: ORANGE, glow: true, moves: true, trail: 70, hidden: function () { return !L.p.hawk; }, size: function () { return 0.2; }, at: function (i, o) { o[0] = hawk[0]; o[1] = hawk[1]; o[2] = hawk[2]; }}
    ], stats: function () { var m = 0; for (var i = 0; i < L.p.count; i++) m += near[i]; L.stat("birds", String(L.p.count)); L.stat("order", AV.fixed(one * 100, 0) + " %"); L.stat("near", AV.fixed(m / L.p.count, 1)); }});
  });

  // -- a wheel that will not fall -------------------------------------------------------------------------------------------------------------------------------
  AV.lab("gyroscope", function (L) {
    var RAD = Math.PI / 180, S = null, spun = 0, low = 0, high = 0, WHEEL = 1.35, TOP = 2.05, a = 1, b = 0, u = [0, 0, 0], v = [0, 0, 0], w = [0, 0, 0], ago = 0, was = 0, rate = 0;
    function weight() { return 1.15 * L.p.gravity; }
    function first() {
      var th = L.p.tilt * RAD, c = Math.cos(th), s2 = Math.sin(th) * Math.sin(th), g = weight(), r = 0; a = 0.5 * L.p.rotor;
      if (L.p.start === "steady") r = Math.abs(c) < 1e-6 ? g / (a || 1e-6) : a * a > 4 * g * c ? (a - Math.sqrt(a * a - 4 * g * c)) / (2 * c) : g / (a || 1);
      if (L.p.start === "push") r = -1.1 * g / Math.max(2, a);
      b = r * s2 + a * c; low = high = th; ago = 0; was = 0; rate = r;
      return [th, 0, 0];
    }
    function turn(th) { var s = Math.max(0.0009, Math.sin(th) * Math.sin(th)); return (b - a * Math.cos(th)) / s; }
    function axis(y) { var s = Math.sin(y[0]), c = Math.cos(y[0]), p = Math.sin(y[2]), q = Math.cos(y[2]); w[0] = s * q; w[1] = s * p; w[2] = c; u[0] = c * q; u[1] = c * p; u[2] = -s; v[0] = -p; v[1] = q; v[2] = 0; }
    function wheel(angle, r, up, o, j) { var c = Math.cos(angle) * r, s = Math.sin(angle) * r; for (var k = 0; k < 3; k++) o[j + k] = w[k] * (WHEEL + up) + u[k] * c + v[k] * s; }
    function here() { axis(S ? S.y : [L.p.tilt * RAD, 0, 0]); }
    return scene(L, {half: 2.35, tall: 0.95, wide: 0.95, center: [0, 0, -0.1], ground: -2.05, lead: 6, fresh: ["rotor", "tilt", "gravity", "start"], made: function (s) { S = s; }, tick: function (dt) { spun += Math.min(9, L.p.rotor * 0.16) * dt; }, state: {y: first, rate: function (t, y, d) { var s = Math.sin(y[0]), c = Math.cos(y[0]), p = turn(y[0]); d[0] = y[1]; d[1] = p * p * s * c - a * p * s + weight() * s; d[2] = p; }}, objects: [
      {id: "stand", type: "rod", color: "#8796a5", max: 3, count: function () { return 3; }, shade: function () { return 0; }, size: function (i) { return [0.06, 0.95, 0.5][i]; }, ends: function (i, o) { o[0] = o[1] = o[3] = o[4] = 0; o[2] = [-1.95, -2.05, -1.99][i]; o[5] = [-0.05, -1.99, -1.93][i]; }},
      {id: "axle", type: "rod", color: WHITE, moves: true, size: function () { return 0.055; }, ends: function (i, o) { here(); for (var k = 0; k < 3; k++) { o[k] = 0; o[k + 3] = w[k] * TOP; } }},
      {id: "wheel", type: "surface", color: BLUE, color2: CYAN, moves: true, nu: 72, nv: 14, clip: false, skin: {roughness: 0.22, metalness: 0.35, clearcoat: 1}, before: here, range: function () { return [0, TAU, 0, TAU]; }, shade: function (p) { return 0.5 + 0.5 * Math.sin(3 * (p - spun)); }, at: function (p, q, o) { wheel(p, 1 + 0.13 * Math.cos(q), 0.13 * Math.sin(q), o, 0); }},
      {id: "spokes", type: "rod", color: CYAN, moves: true, max: 6, count: function () { here(); return 6; }, shade: function () { return 0; }, size: function () { return 0.04; }, ends: function (i, o) { wheel(spun + i * TAU / 6, 0.05, 0, o, 0); wheel(spun + i * TAU / 6, 0.95, 0, o, 3); }},
      {id: "tip", type: "ball", color: AMBER, color2: AMBER, glow: true, moves: true, trail: 1500, trailWidth: 3, size: function () { return 0.13; }, at: function (i, o) { here(); for (var k = 0; k < 3; k++) o[k] = w[k] * TOP; }}
    ], stats: function (S) {
      var th = S.y[0]; low = Math.min(low, th); high = Math.max(high, th); if (S.t - ago > 1.5) { rate = (S.y[2] - was) / Math.max(1e-6, S.t - ago); ago = S.t; was = S.y[2]; }
      L.stat("lap", Math.abs(rate) > 0.01 ? AV.fixed(TAU / Math.abs(rate), 1) + " s" : "–"); L.stat("nod", AV.fixed((high - low) / RAD, 1) + "°"); L.stat("lean", AV.fixed(th / RAD, 0) + "°");
    }});
  });
})();
