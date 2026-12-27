/* Labs: things that move. Chaos, pendulums, gravity, gases and two physics engines (matter.js in the plane,
 * cannon-es in space). Texts, limits and presets are in arnold/visual/lab_catalog.py; the runtime is r_lab.js. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2;
  var BLUE = AV.GLOW[0], AMBER = AV.GLOW[1], TEAL = AV.GLOW[2], ROSE = AV.GLOW[3], VIOLET = AV.GLOW[4];
  function sky(L, n, seed) {                           // quiet stars that do not move
    var r = AV.random(seed || 11), s = [];
    for (var i = 0; i < n; i++) s.push([r(), r(), 0.4 + r() * 0.9, 0.15 + r() * 0.5]);
    return function (g) { for (var i = 0; i < n; i++) { g.fillStyle = "rgba(205,222,240," + s[i][3] + ")"; g.beginPath(); g.arc(s[i][0] * L.w, s[i][1] * L.h, s[i][2], 0, 7); g.fill(); } };
  }

  // -- strange attractors ------------------------------------------------------------------------------------
  AV.lab("attractor", function (L) {
    var SYS = {
      lorenz: {f: function (x, y, z, o) { o[0] = L.p.sigma * (y - x); o[1] = x * (L.p.rho - z) - y; o[2] = x * y - L.p.beta * z; }, at: [1, 1, 20], h: 0.006, k: 0.32, c: [0, 0, 25]},
      rossler: {f: function (x, y, z, o) { o[0] = -y - z; o[1] = x + 0.2 * y; o[2] = 0.2 + z * (x - 5.7); }, at: [4, 0, 0.1], h: 0.022, k: 0.52, c: [0.5, -0.5, 6]},
      thomas: {f: function (x, y, z, o) { var b = 0.19; o[0] = Math.sin(y) - b * x; o[1] = Math.sin(z) - b * y; o[2] = Math.sin(x) - b * z; }, at: [1.1, 1.1, -0.01], h: 0.09, k: 1.9, c: [0, 0, 0]},
      aizawa: {f: function (x, y, z, o) { o[0] = (z - 0.7) * x - 3.5 * y; o[1] = 3.5 * x + (z - 0.7) * y; o[2] = 0.6 + 0.95 * z - z * z * z / 3 - (x * x + y * y) * (1 + 0.25 * z) + 0.1 * z * x * x * x; }, at: [0.1, 0, 0], h: 0.012, k: 5.2, c: [0, 0, 0.6]},
      halvorsen: {f: function (x, y, z, o) { var a = 1.89; o[0] = -a * x - 4 * y - 4 * z - y * y; o[1] = -a * y - 4 * z - 4 * x - z * z; o[2] = -a * z - 4 * x - 4 * y - x * x; }, at: [-1.48, -1.51, 2.04], h: 0.005, k: 0.72, c: [-2.5, -2.5, -2.5]},
      chen: {f: function (x, y, z, o) { o[0] = 35 * (y - x); o[1] = -7 * x - x * z + 28 * y; o[2] = x * y - 3 * z; }, at: [-0.1, 0.5, -0.6], h: 0.0022, k: 0.3, c: [0, 0, 24]}
    };
    var MAX = 5200, st = null, A, B, a, b, s, o = [0, 0, 0], q = [0, 0, 0], r = [0, 0, 0], w = [0, 0, 0], turn = 0.6, g = null, pts = [[], []];
    function step(p) {                                 // one Runge-Kutta 4 step
      var f = s.f, h = s.h * 0.9;
      f(p[0], p[1], p[2], o); f(p[0] + o[0] * h / 2, p[1] + o[1] * h / 2, p[2] + o[2] * h / 2, q);
      f(p[0] + q[0] * h / 2, p[1] + q[1] * h / 2, p[2] + q[2] * h / 2, r); f(p[0] + r[0] * h, p[1] + r[1] * h, p[2] + r[2] * h, w);
      for (var i = 0; i < 3; i++) p[i] += h / 6 * (o[i] + 2 * q[i] + 2 * r[i] + w[i]);
    }
    function start() {
      s = SYS[L.p.system];
      a = s.at.slice(); b = s.at.slice();
      for (var i = 0; i < 300; i++) step(a);
      b = a.slice(); b[0] += L.p.gap;
      if (A) { A.ribbon.clear(); B.ribbon.clear(); }
      pts = [[], []];
      ["sigma", "rho", "beta"].forEach(function (k) { L.show(k, L.p.system === "lorenz"); });
      run(420);
    }
    function put(line, p, i) {
      var x = (p[0] - s.c[0]) * s.k, y = (p[2] - s.c[2]) * s.k, z = -(p[1] - s.c[1]) * s.k;
      if (line) line.ribbon.push(x, y, z); else { pts[i].push(x, y, z); if (pts[i].length > 4500) pts[i].splice(0, 3); }
    }
    function run(n) { for (var i = 0; i < n; i++) { step(a); step(b); if (!isFinite(a[0]) || Math.abs(a[0]) > 1e4) { a = s.at.slice(); b = a.slice(); b[0] += L.p.gap; } put(A, a, 0); if (L.p.twin) put(B, b, 1); } }
    if (AV.webgl()) {
      st = L.three({radius: 25, theta: 0.7, phi: 1.2, minR: 5, maxR: 90, auto: 0, fov: 42});
      A = AV.ribbon(MAX, BLUE, {width: 1.9, gain: 0.9}); B = AV.ribbon(MAX, AMBER, {width: 1.7, gain: 0.8});
      st.scene.add(A, B);
      var ha = AV.scene3.glow("#dff2ff", 1.1), hb = AV.scene3.glow("#ffd9a0", 1.1); st.scene.add(ha, hb);
      st.frame(function () {
        [A, B].forEach(function (x) { x.ribbon.material.uniforms.size.value.set(st.canvas.width, st.canvas.height); x.ribbon.update(); });
        B.visible = hb.visible = L.p.twin;
        ha.position.set((a[0] - s.c[0]) * s.k, (a[2] - s.c[2]) * s.k, -(a[1] - s.c[1]) * s.k); hb.position.set((b[0] - s.c[0]) * s.k, (b[2] - s.c[2]) * s.k, -(b[1] - s.c[1]) * s.k);
        st.cam.auto = L.p.spin ? 0.16 : 0;
      });
    } else g = L.canvas();
    function look() {
      if (!st) return;
      var v = {free: [0.7, 1.2], front: [0, Math.PI / 2 - 0.001], top: [0, 0.13], side: [Math.PI / 2, Math.PI / 2 - 0.001]}[L.p.view];
      var c = st.cam, t0 = c.theta, p0 = c.phi; AV.tween(620, function (t) { c.theta = AV.lerp(t0, v[0], t); c.phi = AV.lerp(p0, v[1], t); L.dirty = true; }, null, AV.ease.inOut);
    }
    start();
    return {
      change: function (id) { if (id === "view") look(); else if (id === "system" || id === "preset" || id === "gap") start(); },
      press: start, reset: function () { start(); look(); },
      step: function (dt) { run(Math.max(1, Math.round(dt * 420 * L.p.speed))); turn += dt * 0.16; },
      draw: function () {
        if (g) {
          L.clear();
          var k = Math.min(L.w, L.h) / 24, c = Math.cos(turn), z = Math.sin(turn);
          pts.forEach(function (P, j) { if (j && !L.p.twin) return; var out = new Float32Array(P.length / 3 * 2); for (var i = 0, m = 0; i < P.length; i += 3) { out[m++] = L.w / 2 + (P[i] * c + P[i + 2] * z) * k; out[m++] = L.h / 2 - P[i + 1] * k; } L.pen.line(out, j ? AMBER : BLUE, 1.2, {alpha: 0.8}); });
        }
        var d = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
        L.stat("gap", L.p.twin ? d < 0.01 ? AV.sci(d) : AV.fixed(d, 2) : "–");
        L.stat("place", a.map(function (v) { return AV.fixed(v, 1); }).join(", ")); L.stat("time", AV.fixed(L.time, 0) + " s");
      }
    };
  });

  // -- double pendulum -------------------------------------------------------------------------------------------
  AV.lab("double_pendulum", function (L) {
    var g = L.canvas(), pen = L.pen, A, B, trail = [], other = [], box = {x: 0, y: 0, k: 1};
    function make(e) { return [L.p.a1 * Math.PI / 180 + e, L.p.a2 * Math.PI / 180, 0, 0]; }
    function start() { A = make(0); B = make(0.001); trail = []; other = []; }
    function f(s, d) {                                 // the exact equations of motion
      var p = L.p, m1 = p.m1, m2 = p.m2, l1 = p.l1, l2 = p.l2, G = p.gravity, D = s[0] - s[1], den = 2 * m1 + m2 - m2 * Math.cos(2 * D), sd = Math.sin(D), cd = Math.cos(D);
      d[0] = s[2]; d[1] = s[3];
      d[2] = (-G * (2 * m1 + m2) * Math.sin(s[0]) - m2 * G * Math.sin(s[0] - 2 * s[1]) - 2 * sd * m2 * (s[3] * s[3] * l2 + s[2] * s[2] * l1 * cd)) / (l1 * den) - p.damping * s[2];
      d[3] = 2 * sd * (s[2] * s[2] * l1 * (m1 + m2) + G * (m1 + m2) * Math.cos(s[0]) + s[3] * s[3] * l2 * m2 * cd) / (l2 * den) - p.damping * s[3];
    }
    var k1 = [0, 0, 0, 0], k2 = k1.slice(), k3 = k1.slice(), k4 = k1.slice(), t = k1.slice();
    function rk(s, h) {
      var i; f(s, k1); for (i = 0; i < 4; i++) t[i] = s[i] + k1[i] * h / 2; f(t, k2); for (i = 0; i < 4; i++) t[i] = s[i] + k2[i] * h / 2; f(t, k3);
      for (i = 0; i < 4; i++) t[i] = s[i] + k3[i] * h; f(t, k4); for (i = 0; i < 4; i++) s[i] += h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]);
    }
    function spots(s) { var x1 = L.p.l1 * Math.sin(s[0]), y1 = L.p.l1 * Math.cos(s[0]); return [x1, y1, x1 + L.p.l2 * Math.sin(s[1]), y1 + L.p.l2 * Math.cos(s[1])]; }
    function energy(s) { var p = L.p, q = spots(s), a = p.l1 * s[2], b = p.l2 * s[3]; return 0.5 * p.m1 * a * a + 0.5 * p.m2 * (a * a + b * b + 2 * a * b * Math.cos(s[0] - s[1])) - p.gravity * (p.m1 * q[1] + p.m2 * q[3]); }
    function px(q, i) { return [box.x + q[i] * box.k, box.y + q[i + 1] * box.k]; }
    function hold(i) { return function (x, y) { var q = spots(A), ox = i ? q[0] : 0, oy = i ? q[1] : 0, a = Math.atan2((x - box.x) / box.k - ox, (y - box.y) / box.k - oy); A[i] = a; A[2] = A[3] = 0; L.set(i ? "a2" : "a1", Math.round(a * 180 / Math.PI), true); B = A.slice(); B[0] += 0.001; trail = []; other = []; }; }
    start();
    L.grips = [{id: "first", r: 30, at: function () { return px(spots(A), 0); }, to: hold(0)}, {id: "second", r: 30, at: function () { return px(spots(A), 2); }, to: hold(1)}];
    function fade(T, col) {
      var n = T.length / 2, parts = 14;
      for (var j = 0; j < parts; j++) {
        var from = Math.floor(n * j / parts), to = Math.min(n - 1, Math.floor(n * (j + 1) / parts)), P = [];
        for (var i = from; i <= to; i++) P.push(box.x + T[i * 2] * box.k, box.y + T[i * 2 + 1] * box.k);
        pen.line(P, col, 1.2 + 1.3 * j / parts, {alpha: Math.pow((j + 1) / parts, 1.7), glow: j > parts * 0.6});
      }
    }
    return {
      change: function (id) { if (id === "a1" || id === "a2" || id === "preset") start(); }, reset: start,
      press: function (id) { if (id === "clear") { trail = []; other = []; } else start(); },
      step: function (dt) {
        if (L.held) return;
        for (var i = 0, n = 12, h = dt * L.p.speed / n; i < n; i++) { rk(A, h); if (L.p.twin) rk(B, h); if (i % 4 === 3) { var q = spots(A); trail.push(q[2], q[3]); if (L.p.twin) { q = spots(B); other.push(q[2], q[3]); } } }
        if (trail.length > 1500) trail.splice(0, trail.length - 1500); if (other.length > 1500) other.splice(0, other.length - 1500);
      },
      draw: function () {
        L.clear();
        var reach = L.p.l1 + L.p.l2; box = {x: L.w / 2, y: L.h * 0.47, k: Math.min(L.h * 0.485, L.w * 0.47) / reach};
        if (L.p.twin) { fade(other, ROSE); arms(B, 0.45); }
        fade(trail, BLUE);
        arms(A, 1);
        pen.dot(box.x, box.y, 4.5, "#c5d0da", {ring: true});
        pen.arrow(26, 34, 26, 34 + 34 * Math.min(1.7, L.p.gravity / 9.81), AV.INK.dim, 1.6); pen.text("g", 36, 58, {size: 13, color: AV.INK.dim});
        var q = spots(A), w = spots(B);
        L.stat("energy", AV.fixed(energy(A), 2) + " J"); L.stat("spin", AV.fixed(A[3] * 180 / Math.PI, 0) + "°/s"); L.stat("gap", L.p.twin ? AV.fixed(Math.hypot(q[2] - w[2], q[3] - w[3]), 3) + " m" : "–");
      }
    };
    function arms(s, alpha) {
      var q = spots(s), a = px(q, 0), b = px(q, 2); g.globalAlpha = alpha;
      pen.seg(box.x, box.y, a[0], a[1], "#c9d6e2", 2.4); pen.seg(a[0], a[1], b[0], b[1], "#c9d6e2", 2.4);
      pen.dot(a[0], a[1], 6 + 4.5 * Math.cbrt(L.p.m1), alpha < 1 ? "#6b5a66" : AMBER, {ring: true}); pen.dot(b[0], b[1], 6 + 4.5 * Math.cbrt(L.p.m2), alpha < 1 ? ROSE : BLUE, {ring: true, glow: alpha === 1 ? 2.6 : 0});
      g.globalAlpha = 1;
    }
  });

  // -- pendulum wave ------------------------------------------------------------------------------------------------
  AV.lab("pendulum_wave", function (L) {
    var t = 0, st = null, n = 0, group = null, balls = null, strings = null, g = null, jump = null, base = 20, colors = [];
    function hue(i) { var u = n > 1 ? i / (n - 1) : 0; return u < 0.5 ? AV.mix("#7fd4ff", "#a79bff", u * 2) : AV.mix("#a79bff", "#ff9fbf", (u - 0.5) * 2); }
    function build() {
      n = Math.round(L.p.count);
      colors = []; for (var i = 0; i < n; i++) colors.push(hue(i));
      if (!st) return;
      if (group) { st.scene.remove(group); group.traverse(function (o) { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); }); }
      group = new THREE.Group();
      balls = new THREE.InstancedMesh(new THREE.SphereGeometry(0.36, 40, 26), new THREE.MeshPhysicalMaterial({roughness: 0.22, metalness: 0.05, clearcoat: 1, clearcoatRoughness: 0.12, emissive: 0xffffff, emissiveIntensity: 0}), n);
      for (i = 0; i < n; i++) balls.setColorAt(i, new THREE.Color(colors[i]));
      strings = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({color: 0x9fb2c4, transparent: true, opacity: 0.38}));
      strings.geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 4 * 3), 3)); strings.frustumCulled = false; balls.frustumCulled = false;
      var metal = new THREE.MeshStandardMaterial({color: 0x39444f, roughness: 0.35, metalness: 0.9}), len = (n - 1) * 0.78 + 1.6;
      [-1, 1].forEach(function (s) { var rail = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, len, 12), metal); rail.rotation.x = Math.PI / 2; rail.position.set(s * 1.1, 6.4, 0); group.add(rail); });
      group.add(balls, strings); st.scene.add(group);
      st.cam.wantRadius = 9.6 + n * 0.44;
    }
    function angle(i) { return L.p.swing * Math.PI / 180 * Math.cos(TAU * (base + i) * t / L.p.cycle); }
    function length(i) { var per = L.p.cycle / (base + i); return 5.6 * (per * per) / Math.pow(L.p.cycle / base, 2); }
    if (AV.webgl()) {
      st = L.three({radius: 17, theta: 0.52, phi: 1.28, minR: 6, maxR: 60, fov: 38}); st.cam.target.set(0, 3.1, 0);
      AV.scene3.studio(st); st.scene.add(new THREE.AmbientLight(0xffffff, 0.35)); var d = new THREE.DirectionalLight(0xffffff, 2.4); d.position.set(4, 9, 6); st.scene.add(d);
    } else g = L.canvas();
    build();
    var m = new THREE.Matrix4(), v = new THREE.Vector3();
    return {
      change: function (id, x) {
        if (id === "count" || id === "preset") build();
        if (id === "moment") { var goal = {aligned: 0, wave: 0.045, thirds: 1 / 3, opposite: 0.5}[x] * L.p.cycle, from = t % L.p.cycle; if (jump) jump.stop(); if (goal < from) goal += L.p.cycle; jump = AV.tween(1500, function (p) { t = AV.lerp(from, goal, p); L.dirty = true; }, function () { jump = null; }, AV.ease.inOut); }
      },
      reset: function () { t = 0; build(); },
      busy: function () { return !!jump; },
      step: function (dt) { if (!jump) t += dt * L.p.speed; },
      draw: function () {
        var i, a, u = (t % L.p.cycle) / L.p.cycle, wrap = Math.min(u, 1 - u);
        if (st) {
          var P = strings.geometry.attributes.position.array;
          for (i = 0; i < n; i++) {
            var z = (i - (n - 1) / 2) * 0.78, l = length(i); a = angle(i); v.set(Math.sin(a) * l, 6.4 - Math.cos(a) * l, z);
            balls.setMatrixAt(i, m.makeTranslation(v.x, v.y, v.z));
            P.set([-1.1, 6.4, z, v.x, v.y, v.z, 1.1, 6.4, z, v.x, v.y, v.z], i * 12);
          }
          balls.instanceMatrix.needsUpdate = true; strings.geometry.attributes.position.needsUpdate = true;
        } else {
          L.clear();
          var k = Math.min(L.w / 16, L.h / 9), step = Math.min(L.w * 0.8 / n, 46);
          for (i = 0; i < n; i++) { a = angle(i); var x0 = L.w / 2 + (i - (n - 1) / 2) * step, y0 = L.h * 0.12, r = length(i) * k; L.pen.seg(x0, y0, x0 + Math.sin(a) * r * 0.7, y0 + Math.cos(a) * r, "#9fb2c4", 1, {alpha: 0.4}); L.pen.dot(x0 + Math.sin(a) * r * 0.7, y0 + Math.cos(a) * r, Math.min(11, step * 0.36), colors[i], {glow: 2.4}); }
        }
        L.stat("cycle", AV.fixed(u * 100, 0) + " %"); L.stat("count", String(n));
        L.stat("pattern", L.t(wrap < 0.012 ? "In step~Em fase" : wrap < 0.1 ? "Travelling wave~Onda viajante" : Math.abs(u - 0.5) < 0.012 ? "Two rows~Duas filas" : Math.abs(wrap - 1 / 3) < 0.01 ? "Three groups~Três grupos" : Math.abs(wrap - 0.25) < 0.01 ? "Four groups~Quatro grupos" : "Weaving~Entrelaçada"));
      }
    };
  });

  // -- gravity between many bodies ------------------------------------------------------------------------------------
  AV.lab("gravity", function (L) {
    var g = L.canvas(), pen = L.pen, V = L.plane({x: [-2.6, 2.6], y: [-1.7, 1.7], near: 30, far: 12}), stars = sky(L, 170), B = [], dust = null, t = 0, aim = null, e0 = null, flash = [];
    var COL = [AMBER, BLUE, TEAL, ROSE, VIOLET, "#d7e3ee"];
    function body(x, y, vx, vy, m, c) { return {x: x, y: y, vx: vx, vy: vy, m: m, c: c, ax: 0, ay: 0, tail: []}; }
    function radius(m) { return AV.clamp(3.2 + 5.2 * Math.cbrt(Math.abs(m)), 3, 22); }
    function round(M, r) { return Math.sqrt(L.p.G * M / r); }
    var SET = {
      eight: function () { var a = 0.97000436, b = -0.24308753, c = 0.93240737, d = 0.86473146, q = Math.sqrt(L.p.G); return [body(a, b, c * q / 2, d * q / 2, 1, AMBER), body(-a, -b, c * q / 2, d * q / 2, 1, BLUE), body(0, 0, -c * q, -d * q, 1, TEAL)]; },
      planets: function () { var out = [body(0, 0, 0, 0, 6, AMBER)]; [[0.42, 0.004], [0.72, 0.012], [1.08, 0.016], [1.6, 0.05]].forEach(function (p, i) { var a = i * 2.1, v = round(6, p[0]); out.push(body(p[0] * Math.cos(a), p[0] * Math.sin(a), -v * Math.sin(a), v * Math.cos(a), p[1], COL[i + 1])); }); return out; },
      binary: function () { var v = Math.sqrt(L.p.G * 2 / 0.9) / 2 * 1.02, r = 1.55, w = round(4, r); return [body(-0.45, 0, 0, v, 2, AMBER), body(0.45, 0, 0, -v, 2, BLUE), body(r, 0, 0, w, 0.01, TEAL)]; },
      triangle: function () { var out = [], r = 0.9, v = Math.sqrt(L.p.G * 1.0 / (r * Math.sqrt(3))); for (var i = 0; i < 3; i++) { var a = TAU * i / 3 + 0.5; out.push(body(r * Math.cos(a), r * Math.sin(a), -v * Math.sin(a), v * Math.cos(a), 1, COL[i])); } return out; },
      chaos: function () { return [body(-0.9, 0.5, 0.1, 0, 1.2, AMBER), body(0.8, 0.7, -0.1, -0.2, 0.9, BLUE), body(0.1, -0.8, 0, 0.25, 1.4, ROSE)]; },
      galaxies: function () { return [body(-1.25, -0.42, 0.62, 0.16, 5, AMBER), body(1.25, 0.42, -0.62, -0.16, 5, BLUE)]; }
    };
    function start() {
      B = SET[L.p.setup](); t = 0; e0 = null; flash = []; dust = null;
      if (L.p.setup === "galaxies") {
        dust = []; B.forEach(function (c, j) { for (var i = 0; i < (AV.webgl() ? 900 : 300); i++) { var r = 0.1 + 0.62 * Math.sqrt(L.rnd()), a = L.rnd() * TAU, v = round(c.m, r) * (j ? -1 : 1); dust.push({x: c.x + r * Math.cos(a), y: c.y + r * Math.sin(a), vx: c.vx - v * Math.sin(a), vy: c.vy + v * Math.cos(a), c: j}); } });
      }
      pull();
    }
    function pull() {
      var i, j, eps = 0.0009, G = L.p.G;
      for (i = 0; i < B.length; i++) B[i].ax = B[i].ay = 0;
      for (i = 0; i < B.length; i++) for (j = i + 1; j < B.length; j++) { var a = B[i], b = B[j], dx = b.x - a.x, dy = b.y - a.y, r2 = dx * dx + dy * dy + eps, k = G / (r2 * Math.sqrt(r2)); a.ax += dx * k * b.m; a.ay += dy * k * b.m; b.ax -= dx * k * a.m; b.ay -= dy * k * a.m; }
    }
    function leap(h) {                                  // velocity Verlet: energy stays put over long runs
      var i, b;
      for (i = 0; i < B.length; i++) { b = B[i]; b.vx += b.ax * h / 2; b.vy += b.ay * h / 2; b.x += b.vx * h; b.y += b.vy * h; }
      pull();
      for (i = 0; i < B.length; i++) { b = B[i]; b.vx += b.ax * h / 2; b.vy += b.ay * h / 2; }
    }
    function drift(h) { for (var i = 0; i < dust.length; i++) { var p = dust[i], ax = 0, ay = 0; for (var j = 0; j < B.length; j++) { var dx = B[j].x - p.x, dy = B[j].y - p.y, r2 = dx * dx + dy * dy + 0.004, k = L.p.G * B[j].m / (r2 * Math.sqrt(r2)); ax += dx * k; ay += dy * k; } p.vx += ax * h; p.vy += ay * h; p.x += p.vx * h; p.y += p.vy * h; } }
    function merge() {
      for (var i = 0; i < B.length; i++) for (var j = i + 1; j < B.length; j++) {
        var a = B[i], b = B[j]; if (Math.hypot(a.x - b.x, a.y - b.y) > 0.011 * (radius(a.m) + radius(b.m)) * 0.36) continue;
        var m = a.m + b.m, big = a.m >= b.m ? a : b; flash.push({x: big.x, y: big.y, t: 0});
        big.vx = (a.vx * a.m + b.vx * b.m) / m; big.vy = (a.vy * a.m + b.vy * b.m) / m; big.x = (a.x * a.m + b.x * b.m) / m; big.y = (a.y * a.m + b.y * b.m) / m; big.m = m;
        B.splice(big === a ? j : i, 1); e0 = null; pull(); return;
      }
    }
    function energy() { var e = 0; for (var i = 0; i < B.length; i++) { var a = B[i]; e += 0.5 * a.m * (a.vx * a.vx + a.vy * a.vy); for (var j = i + 1; j < B.length; j++) e -= L.p.G * a.m * B[j].m / Math.sqrt(Math.pow(a.x - B[j].x, 2) + Math.pow(a.y - B[j].y, 2) + 0.0009); } return e; }
    start();
    return {
      change: function (id) { if (id === "setup" || id === "preset") { start(); V.home(); } else if (id === "G") e0 = null; }, reset: start, press: function () { B.forEach(function (b) { b.tail = []; }); },
      down: function (x, y, e) { if (e.shiftKey) return false; aim = {x: x, y: y, x1: x, y1: y}; return true; }, move: function (x, y) { aim.x1 = x; aim.y1 = y; },
      up: function () {
        if (!aim) return;
        var x = V.ix(aim.x), y = V.iy(aim.y), vx = (aim.x - aim.x1) / 70, vy = (aim.y1 - aim.y) / 70;
        if (Math.hypot(aim.x - aim.x1, aim.y - aim.y1) < 5) { var c = B.reduce(function (a, b) { return !a || b.m > a.m ? b : a; }, null); if (c) { var dx = x - c.x, dy = y - c.y, r = Math.max(0.05, Math.hypot(dx, dy)), s = round(c.m, r); vx = c.vx - s * dy / r; vy = c.vy + s * dx / r; } else vx = vy = 0; }
        if (B.length < 40) B.push(body(x, y, vx, vy, L.p.mass, COL[B.length % COL.length])); aim = null; e0 = null; pull();
      },
      cursor: function () { return "crosshair"; },
      step: function (dt) {
        var n = dust ? 6 : 24, h = dt * L.p.speed * 0.55 / n;
        for (var i = 0; i < n; i++) { leap(h); if (dust && i % 2) drift(h * 2); }
        t += dt * L.p.speed; if (L.p.merge && !dust) merge();
        B.forEach(function (b) { b.tail.push(b.x, b.y); if (b.tail.length > 520) b.tail.splice(0, 2); });
        flash = flash.filter(function (f) { f.t += dt * 1.6; return f.t < 1; });
      },
      draw: function () {
        L.clear(); stars(g);
        if (dust) dust.forEach(function (p) { g.fillStyle = p.c ? "rgba(143,208,255,.62)" : "rgba(255,196,107,.62)"; g.fillRect(V.X(p.x) - 0.8, V.Y(p.y) - 0.8, 1.6, 1.6); });
        B.forEach(function (b) {
          var n = b.tail.length / 2, parts = 8; if (dust) return;
          for (var j = 0; j < parts; j++) { var P = [], from = Math.floor(n * j / parts), to = Math.min(n - 1, Math.floor(n * (j + 1) / parts)); for (var i = from; i <= to; i++) P.push(V.X(b.tail[i * 2]), V.Y(b.tail[i * 2 + 1])); pen.line(P, b.c, 1.8, {alpha: 0.85 * Math.pow((j + 1) / parts, 1.6)}); }
        });
        flash.forEach(function (f) { pen.ring(V.X(f.x), V.Y(f.y), 8 + 46 * AV.ease.out(f.t), "#fff3d6", 2, {alpha: 1 - f.t}); });
        B.forEach(function (b) { pen.dot(V.X(b.x), V.Y(b.y), radius(b.m) * Math.min(1.5, Math.sqrt(V.kx / 260)), b.c, {glow: 3.4}); });
        if (aim) {                                       // where it would go, if you let go now
          var x = V.ix(aim.x), y = V.iy(aim.y), vx = (aim.x - aim.x1) / 70, vy = (aim.y1 - aim.y) / 70, P = [];
          for (var i = 0; i < 260; i++) { var ax = 0, ay = 0; B.forEach(function (c) { var dx = c.x - x, dy = c.y - y, r2 = dx * dx + dy * dy + 0.0009, k = L.p.G * c.m / (r2 * Math.sqrt(r2)); ax += dx * k; ay += dy * k; }); vx += ax * 0.012; vy += ay * 0.012; x += vx * 0.012; y += vy * 0.012; P.push(V.X(x), V.Y(y)); }
          pen.line(P, "#ffffff", 1.4, {dash: [4, 6], alpha: 0.6}); pen.arrow(aim.x, aim.y, aim.x * 2 - aim.x1, aim.y * 2 - aim.y1, "#ffffff", 1.6); pen.dot(aim.x, aim.y, radius(L.p.mass), "#ffffff");
        }
        var e = energy(); if (e0 == null) e0 = e;
        L.stat("bodies", String(B.length)); L.stat("time", AV.fixed(t, 0) + " s"); L.stat("energy", AV.fixed(e, 3)); L.stat("drift", AV.fixed(Math.abs((e - e0) / (e0 || 1)) * 100, 3) + " %");
      }
    };
  });

  // -- curved space ---------------------------------------------------------------------------------------------------
  AV.lab("spacetime", function (L) {
    var g = null, st = null, t = 0, grid = null, spheres = [], light = [], N = 56, S = 11, masses = [], uni = null, bend = 0;
    var COL = [AMBER, BLUE, TEAL, ROSE];
    function depth(x, z) { var h = 0; for (var i = 0; i < masses.length; i++) { var m = masses[i]; h -= m.m * 0.62 / Math.sqrt((x - m.x) * (x - m.x) + (z - m.z) * (z - m.z) + m.s * m.s); } if (L.p.system === "binary") h += ripple(x, z); return h; }
    function ripple(x, z) { var r = Math.hypot(x, z) + 1e-6, w = 2.6; return 0.1 * L.p.mass * Math.cos(2 * Math.atan2(z, x) - w * (t - r * 0.75)) * (1 - Math.exp(-r * r / 3)) / (0.6 + r * 0.42); }
    function place() {
      var M = L.p.mass, sys = L.p.system;
      if (sys === "star") {
        masses = [{x: 0, z: 0, m: M, s: 0.55, r: 0.42 + 0.12 * Math.cbrt(M)}];
        [[2.4, 0.1], [4.1, 0.16], [6.6, 0.3]].forEach(function (p, i) { var w = Math.sqrt(M) * 1.1 / Math.pow(p[0], 1.5), a = t * w * 1.6 + i * 2.2; masses.push({x: p[0] * Math.cos(a), z: p[0] * Math.sin(a), m: p[1], s: 0.28, r: 0.13 + p[1] * 0.42}); });
      } else if (sys === "binary") { var a = t * 1.3; masses = [{x: 1.25 * Math.cos(a), z: 1.25 * Math.sin(a), m: M * 0.62, s: 0.42, r: 0.42}, {x: -1.25 * Math.cos(a), z: -1.25 * Math.sin(a), m: M * 0.62, s: 0.42, r: 0.42}]; }
      else masses = [{x: 0, z: 0, m: M * 1.5, s: 0.32, r: 0.16 + 0.09 * M}];
    }
    function rays() {                                      // light keeps its speed; only its direction bends
      light.forEach(function (p, i) {
        if (p.wait > 0) { p.wait -= 0.016; return; }
        for (var k = 0; k < 4; k++) {
          var h = 0.016, ax = 0, az = 0;
          masses.forEach(function (m) { var dx = m.x - p.x, dz = m.z - p.z, r2 = dx * dx + dz * dz + 0.03, q = 0.42 * m.m / (r2 * Math.sqrt(r2)); ax += dx * q; az += dz * q; });
          p.vx += ax * h * 4; p.vz += az * h * 4; var v = Math.hypot(p.vx, p.vz); p.vx *= 4.2 / v; p.vz *= 4.2 / v; p.x += p.vx * h; p.z += p.vz * h;
        }
        if (masses[0] && L.p.system === "hole" && Math.hypot(p.x, p.z) < masses[0].r * 1.1) { p.gone = true; }
        if (!p.gone) { p.path.push(p.x, depth(p.x, p.z) + 0.05, p.z); if (p.path.length > 600) p.path.splice(0, 3); }
        if (i === 2 && Math.abs(p.x) > 6) bend = Math.abs(Math.atan2(p.vz, p.vx)) * 180 / Math.PI;
        if (p.gone || Math.abs(p.x) > S + 1 || Math.abs(p.z) > S + 1) { p.old = (p.old || 0) + 1; if (p.old > 46) send(p, i); }
      });
    }
    function send(p, i) { p.x = -S; p.z = (i - 5.5) * 0.62; p.vx = 4.2; p.vz = 0; p.path = []; p.gone = false; p.old = 0; p.wait = 0; }
    for (var i = 0; i < 12; i++) { light.push({}); send(light[i], i); light[i].wait = i * 0.02; }
    place();
    if (AV.webgl()) {
      st = L.three({radius: 19, theta: 0.5, phi: 0.98, minR: 5, maxR: 60, fov: 42}); st.cam.target.set(0, -0.8, 0);
      AV.scene3.stars(st.scene, 900, 240);
      var P = [], k, j, seg = 128;
      for (k = 0; k <= N; k++) for (j = 0; j < seg; j++) { var a0 = -S + 2 * S * j / seg, a1 = -S + 2 * S * (j + 1) / seg, c = -S + 2 * S * k / N; P.push(a0, 0, c, a1, 0, c, c, 0, a0, c, 0, a1); }
      var geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(P), 3));
      uni = {m: {value: [0, 1, 2, 3].map(function () { return new THREE.Vector4(); })}, wave: {value: 0}, t: {value: 0}, mass: {value: 1}};
      grid = new THREE.LineSegments(geo, new THREE.ShaderMaterial({transparent: true, depthWrite: false, uniforms: uni,
        vertexShader: "uniform vec4 m[4];uniform float wave,t,mass;varying float h,edge;void main(){vec3 p=position;h=0.;for(int i=0;i<4;i++){vec2 d=p.xz-m[i].xy;h-=m[i].z*.62/sqrt(dot(d,d)+m[i].w*m[i].w);}" +
          "if(wave>.5){float r=length(p.xz)+1e-6;h+=.1*mass*cos(2.*atan(p.z,p.x)-2.6*(t-r*.75))*(1.-exp(-r*r/3.))/(.6+r*.42);}p.y=h;edge=1.-smoothstep(8.,11.,length(position.xz));gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}",
        fragmentShader: "varying float h,edge;void main(){float d=clamp(-h*.32,0.,1.);vec3 c=mix(vec3(.16,.36,.6),vec3(.62,.88,1.),d);gl_FragColor=vec4(c,(.3+.55*d)*edge);}"}));
      grid.frustumCulled = false; st.scene.add(grid);
      AV.scene3.studio(st); st.scene.add(new THREE.AmbientLight(0xffffff, 0.7)); var sun = new THREE.DirectionalLight(0xffffff, 2); sun.position.set(5, 9, 6); st.scene.add(sun);
      for (k = 0; k < 4; k++) { var ball = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 26), new THREE.MeshStandardMaterial({color: COL[k], roughness: 0.4, emissive: COL[k], emissiveIntensity: k ? 0.12 : 0.75})), halo = AV.scene3.glow(COL[k], 1); ball.add(halo); halo.scale.set(5, 5, 1); halo.visible = !k; st.scene.add(ball); spheres.push(ball); }
      light.forEach(function (p) { p.line = AV.ribbon(220, "#ffe7b0", {width: 1.6, gain: 0.8}); st.scene.add(p.line); });
    } else g = L.canvas();
    return {
      change: function () { light.forEach(send); place(); }, reset: function () { t = 0; light.forEach(send); place(); },
      step: function (dt) { t += dt * L.p.speed; place(); if (L.p.light) rays(); },
      draw: function () {
        var i;
        if (st) {
          var hole = L.p.system === "hole";
          for (i = 0; i < 4; i++) {
            var m = masses[i], b = spheres[i], v = uni.m.value[i];
            b.visible = !!m; if (!m) { v.set(0, 0, 0, 1); continue; }
            v.set(m.x, m.z, m.m, m.s); b.position.set(m.x, depth(m.x, m.z) + m.r * (hole ? 0.2 : 0.9), m.z); b.scale.setScalar(m.r);
            if (!i) { b.material.color.set(hole ? "#000000" : AMBER); b.material.emissiveIntensity = hole ? 0 : 0.75; b.material.roughness = hole ? 1 : 0.4; b.children[0].visible = !hole; }
            if (i === 1) b.material.emissiveIntensity = L.p.system === "binary" ? 0.6 : 0.12;
          }
          uni.wave.value = L.p.system === "binary" ? 1 : 0; uni.t.value = t; uni.mass.value = L.p.mass;
          light.forEach(function (p) { p.line.visible = L.p.light; if (p.path) { p.line.ribbon.material.uniforms.size.value.set(st.canvas.width, st.canvas.height); p.line.ribbon.set(p.path.slice(-660), Math.min(220, p.path.length / 3)); p.line.ribbon.update(); } });
          st.cam.auto = L.p.spin ? 0.06 : 0;
        } else {                                           // the same surface, drawn as lines from above
          L.clear();
          var kx = L.w / (S * 2.1), ky = L.h / (S * 2.2), Q = function (x, z) { return [L.w / 2 + (x - z * 0.25) * kx, L.h * 0.42 + z * ky * 0.62 - depth(x, z) * ky * 1.6]; };
          for (i = 0; i <= 22; i++) { var c = -S + 2 * S * i / 22, A = [], B = []; for (var j = 0; j <= 44; j++) { var u = -S + 2 * S * j / 44; A = A.concat(Q(u, c)); B = B.concat(Q(c, u)); } L.pen.line(A, "#4d86b8", 1, {alpha: 0.5}); L.pen.line(B, "#4d86b8", 1, {alpha: 0.5}); }
          masses.forEach(function (m, i) { var p = Q(m.x, m.z); L.pen.dot(p[0], p[1], 5 + m.r * 12, COL[i], {glow: 2}); });
          if (L.p.light) light.forEach(function (p) { var A = []; for (var i = 0; i < (p.path || []).length; i += 3) A = A.concat(Q(p.path[i], p.path[i + 2])); L.pen.line(A, "#ffe7b0", 1.4); });
        }
        L.stat("mass", AV.fixed(L.p.mass, 1) + " M☉"); L.stat("depth", AV.fixed(-Math.min.apply(null, masses.map(function (m) { return depth(m.x, m.z); })), 2)); L.stat("bend", L.p.light && L.p.system !== "binary" ? AV.fixed(bend, 1) + "°" : "–");
      }
    };
  });

  // -- ideal gas ----------------------------------------------------------------------------------------------------------
  AV.lab("gas", function (L) {
    var g = L.canvas(), pen = L.pen, P = [], wall = 1, hits = 0, press = 0, clock = 0, R = 0.0075, H = 0.62, cells = {}, bins = new Float32Array(26), trace = null;
    function heat() { return Math.sqrt(L.p.temperature / 300) * 0.34; }
    function make() { var n = Math.round(L.p.count); while (P.length < n) { var a = L.rnd() * TAU, s = heat() * Math.sqrt(-Math.log(1 - L.rnd())); P.push({x: L.rnd() * wall * 0.94 + 0.01, y: L.rnd() * H * 0.94 + 0.01, vx: s * Math.cos(a), vy: s * Math.sin(a)}); } P.length = n; }
    function rescale() { var e = 0, goal = heat(); P.forEach(function (p) { e += p.vx * p.vx + p.vy * p.vy; }); var k = goal / Math.sqrt(e / P.length || 1); P.forEach(function (p) { p.vx *= k; p.vy *= k; }); }
    wall = L.p.volume; make(); rescale(); bins.fill(0);
    L.grips = [{id: "piston", r: 40, at: function () { var b = box(); return [b.x + wall * b.k, b.y + H * b.k / 2]; }, to: function (x) { var b = box(); L.set("volume", AV.clamp(+((x - b.x) / b.k).toFixed(2), 0.35, 1)); }}];
    function box() { var wide = L.w > 640, k = Math.min((wide ? L.w * 0.6 : L.w - 40), (L.h - 30) / H); return {x: 14, y: Math.max(28, (L.h - H * k) / 2), k: k, wide: wide}; }
    return {
      change: function (id) { if (id === "temperature") rescale(); else if (id === "count") { make(); rescale(); } else if (id === "preset") { make(); rescale(); } }, reset: function () { P = []; wall = L.p.volume; make(); rescale(); trace = null; },
      step: function (dt) {
        var i, j, sub = 2, h = dt * L.p.speed / sub, w0 = wall; clock += dt;
        for (var s = 0; s < sub; s++) {
          var move = AV.clamp(L.p.volume - wall, -0.35 * h * 2, 0.35 * h * 2); wall += move; var vw = move / (h || 1), size = R * 2.05, nx = Math.ceil(1 / size); cells = {};
          for (i = 0; i < P.length; i++) {
            var p = P[i]; p.x += p.vx * h; p.y += p.vy * h;
            if (p.x < R) { p.x = R; p.vx = Math.abs(p.vx); } if (p.x > wall - R) { hits += Math.abs(p.vx - vw) * 2; p.x = wall - R; p.vx = -Math.abs(p.vx) + 2 * vw; }
            if (p.y < R) { p.y = R; p.vy = Math.abs(p.vy); } if (p.y > H - R) { p.y = H - R; p.vy = -Math.abs(p.vy); }
            var key = ((p.x / size) | 0) + ((p.y / size) | 0) * nx; (cells[key] || (cells[key] = [])).push(i);
          }
          for (i = 0; i < P.length; i++) {                 // equal discs trade the speed along the line between them
            var a = P[i], cx = (a.x / size) | 0, cy = (a.y / size) | 0;
            for (var dx = -1; dx <= 1; dx++) for (var dy = -1; dy <= 1; dy++) { var c = cells[cx + dx + (cy + dy) * nx]; if (!c) continue; for (j = 0; j < c.length; j++) { if (c[j] <= i) continue; var b = P[c[j]], ex = b.x - a.x, ey = b.y - a.y, d2 = ex * ex + ey * ey; if (d2 > 4 * R * R || d2 < 1e-12) continue; var d = Math.sqrt(d2), ux = ex / d, uy = ey / d, rel = (a.vx - b.vx) * ux + (a.vy - b.vy) * uy; if (rel <= 0) continue; a.vx -= rel * ux; a.vy -= rel * uy; b.vx += rel * ux; b.vy += rel * uy; } }
          }
        }
        if (L.p.thermostat && Math.abs(wall - w0) > 1e-7) rescale();
        var top = 1.35, k = 1 - Math.exp(-dt * 2.2), now = new Float32Array(26); P.forEach(function (p) { now[Math.min(25, (Math.hypot(p.vx, p.vy) / top * 26) | 0)]++; }); for (i = 0; i < 26; i++) bins[i] += (now[i] / P.length - bins[i]) * k;
        if (clock > 0.5) { var q = hits / clock / H / L.p.speed; press = press ? press * 0.6 + q * 0.4 : q; hits = 0; clock = 0; }
        if (L.p.trace && P[0]) { trace = trace || []; trace.push(P[0].x, P[0].y); if (trace.length > 900) trace.splice(0, 2); } else trace = null;
      },
      draw: function () {
        L.clear();
        var b = box(), i, k = b.k, e = 0;
        g.fillStyle = "#0b1016"; g.fillRect(b.x, b.y, wall * k, H * k);
        P.forEach(function (p) { e += p.vx * p.vx + p.vy * p.vy; });
        for (i = 0; i < P.length; i++) { var p = P[i], s = Math.hypot(p.vx, p.vy), c = s < 0.3 ? AV.mix("#2f74c4", BLUE, s / 0.3) : AV.mix(BLUE, "#ffd08a", Math.min(1, (s - 0.3) / 0.7)); g.fillStyle = c; g.beginPath(); g.arc(b.x + p.x * k, b.y + p.y * k, Math.max(1.6, R * k), 0, 7); g.fill(); }
        if (trace) { var T = []; for (i = 0; i < trace.length; i += 2) T.push(b.x + trace[i] * k, b.y + trace[i + 1] * k); pen.line(T, ROSE, 1.6, {alpha: 0.9}); pen.dot(b.x + P[0].x * k, b.y + P[0].y * k, 4.4, ROSE, {ring: true}); }
        g.strokeStyle = "#51606e"; g.lineWidth = 2; g.beginPath(); g.moveTo(b.x + k, b.y); g.lineTo(b.x, b.y); g.lineTo(b.x, b.y + H * k); g.lineTo(b.x + k, b.y + H * k); g.stroke();
        var X = b.x + wall * k; g.fillStyle = L.held || L.near ? "#8fa2b4" : "#66788a"; g.beginPath(); g.roundRect(X, b.y + 2, 10, H * k - 4, 3); g.fill(); pen.seg(X + 10, b.y + H * k / 2, X + 34, b.y + H * k / 2, "#66788a", 6, {cap: "butt"});
        if (b.wide) {
          var l = b.x + k + 64, r = L.w - 14, y1 = b.y + H * k - 8, y0 = b.y + 34, bw = (r - l) / 26, peak = 0.16, a2 = heat() * heat();
          for (i = 0; i < 26; i++) { var v = (i + 0.5) / 26 * 1.35, h = (y1 - y0) * Math.min(1, bins[i] / peak); g.fillStyle = v < 0.3 ? AV.mix("#2f74c4", BLUE, v / 0.3) : AV.mix(BLUE, "#ffd08a", Math.min(1, (v - 0.3) / 0.7)); g.globalAlpha = 0.85; g.beginPath(); g.roundRect(l + i * bw + 1, y1 - h, bw - 2, h, [3, 3, 0, 0]); g.fill(); g.globalAlpha = 1; }
          var C = []; for (i = 0; i <= 90; i++) { var u = i / 90 * 1.35; C.push(l + i / 90 * (r - l), y1 - (y1 - y0) * Math.min(1, 2 * u / a2 * Math.exp(-u * u / a2) * 1.35 / 26 / peak)); }
          pen.line(C, "#eef5fb", 1.6, {dash: [6, 4]}); pen.seg(l, y1, r, y1, AV.INK.axis, 1); pen.text(L.t("speed~velocidade"), r, y1 + 17, {align: "right", size: 11.5, color: AV.INK.dim}); pen.text(L.t("How many move at each speed~Quantas têm cada velocidade"), l, b.y + 14, {size: 12.5});
        }
        var T1 = e / P.length / (0.34 * 0.34) * 300, area = wall * H, ideal = P.length * (e / P.length) / 2 / area;
        L.stat("temperature", AV.fixed(T1, 0) + " K"); L.stat("volume", AV.fixed(area / H * 100, 0) + " %"); L.stat("pressure", press ? AV.fixed(press, 1) : "–"); L.stat("ideal", AV.fixed(ideal, 1));
      }
    };
  });

  // -- Galton board -----------------------------------------------------------------------------------------------------------
  AV.lab("galton", function (L) {
    var g = L.canvas(), pen = L.pen, balls = [], bins = [], total = 0, due = 0, n = 12, q = null;
    function clear() { n = Math.round(L.p.rows); bins = new Array(n + 1).fill(0); balls = []; total = 0; }
    function geo() { var dx = Math.min((L.w - 40) / (n + 2), (L.h * 0.56) / n * 1.1, 58), dy = Math.min(dx * 0.92, L.h * 0.56 / n), top = 34; q = {dx: dx, dy: dy, x: L.w / 2, top: top, bottom: L.h - 24, floor: top + dy * (n + 0.55)}; return q; }
    function px(row, k) { return q.x + (k - row / 2) * q.dx; }
    clear();
    return {
      change: function (id) { if (id !== "rate") clear(); }, reset: clear, press: function (id) { if (id === "burst") due += 200; else clear(); },
      step: function (dt) {
        due += dt * L.p.rate; var fresh = Math.min(Math.floor(due), 14); due -= fresh;
        while (fresh--) balls.push({row: -1, k: 0, f: -L.rnd() * 0.5, dir: 0});
        var v = dt * 7.5;
        balls = balls.filter(function (b) { b.f += v; while (b.f >= 1) { b.f -= 1; b.row++; b.k += b.dir; if (b.row >= n) { bins[b.k]++; total++; return false; } b.dir = L.rnd() < L.p.lean ? 1 : 0; } return true; });
      },
      draw: function () {
        L.clear(); geo();
        var i, k, r = Math.max(2, q.dx * 0.085), peak = 1, mean = 0, sq = 0, H = q.bottom - q.floor - 6;
        var P = [], c = 1; for (k = 0; k <= n; k++) { P.push(c * Math.pow(L.p.lean, k) * Math.pow(1 - L.p.lean, n - k)); c = c * (n - k) / (k + 1); }
        for (k = 0; k <= n; k++) { peak = Math.max(peak, bins[k], P[k] * total); mean += k * bins[k]; sq += k * k * bins[k]; }
        peak = Math.max(peak * 1.06, 12);
        for (k = 0; k <= n; k++) { var x = px(n, k), h = H * bins[k] / peak; g.fillStyle = AV.mix("#2a6db8", BLUE, bins[k] / peak); g.beginPath(); g.roundRect(x - q.dx * 0.42, q.bottom - h, q.dx * 0.84, h, [4, 4, 0, 0]); g.fill(); if (bins[k] && q.dx > 30) pen.text(String(bins[k]), x, q.bottom - h - 5, {align: "center", size: 11, color: AV.INK.dim}); }
        pen.seg(px(n, 0) - q.dx * 0.6, q.bottom + 0.5, px(n, n) + q.dx * 0.6, q.bottom + 0.5, AV.INK.axis, 1);
        if (total > 10) { var C = []; P.forEach(function (p, k) { C.push(px(n, k), q.bottom - H * p * total / peak); }); pen.line(C, AMBER, 2.2, {glow: true}); for (k = 0; k <= n; k++) pen.dot(C[k * 2], C[k * 2 + 1], 3, AMBER, {ring: true}); }
        g.fillStyle = "#8495a6"; for (i = 0; i < n; i++) for (k = 0; k <= i; k++) { g.beginPath(); g.arc(px(i, k), q.top + i * q.dy, r, 0, 7); g.fill(); }
        balls.forEach(function (b) { var f = Math.max(0, b.f), x0 = b.row < 0 ? q.x : px(b.row, b.k), x1 = b.row < 0 ? q.x : px(b.row + 1, b.k + b.dir), y0 = q.top + b.row * q.dy - r * 2.4, y = y0 + q.dy * (f * f * 1.25 - f * 0.25); pen.dot(AV.lerp(x0, x1, f), b.row < 0 ? AV.lerp(6, q.top - r * 2.4, f) : y, r * 1.25, "#ffe0ad"); });
        mean = total ? mean / total : 0; L.stat("balls", AV.fmt(total)); L.stat("mean", total ? AV.fixed(mean, 2) : "–"); L.stat("spread", total ? AV.fixed(Math.sqrt(Math.max(0, sq / total - mean * mean)), 2) : "–"); L.stat("theory", AV.fixed(n * L.p.lean, 2) + " ± " + AV.fixed(Math.sqrt(n * L.p.lean * (1 - L.p.lean)), 2));
      }
    };
  });

  // -- worlds: the same bodies under another sky ---------------------------------------------------------------------------------
  /* g in m/s2, drag, sky colours and the ground, shared by the two physics sandboxes. */
  AV.WORLDS = {
    earth: {g: 9.81, drag: 0.01, sky: ["#0a1622", "#132a3c"], ground: "#2c3b34", edge: "#6fae86"}, moon: {g: 1.62, drag: 0, sky: ["#05070a", "#0c1015"], ground: "#33373c", edge: "#aab2ba", stars: 1},
    mars: {g: 3.72, drag: 0.004, sky: ["#1a0f0c", "#3a2118"], ground: "#4a2a1c", edge: "#d98a5c"}, jupiter: {g: 24.8, drag: 0.03, sky: ["#1a140d", "#3a2c1c"], ground: "#4d3a26", edge: "#e0b884"},
    space: {g: 0, drag: 0, sky: ["#04060a", "#090d15"], ground: "#1b232c", edge: "#5d7186", stars: 1}, water: {g: 9.81, drag: 0.09, lift: 0.86, sky: ["#062a3c", "#041824"], ground: "#0d3240", edge: "#4fb6cf", bubbles: 1}
  };

  // -- a physics sandbox in the plane (matter.js) ----------------------------------------------------------------------------------
  AV.lab("sandbox", function (L) {
    var M = window.Matter, g = L.canvas(), pen = L.pen, engine = null, K = 100, W = 0, H = 0, grab = null, stars = sky(L, 120, 5), left = 0, bubbles = [], parts = [], COL = ["#5aa9f5", "#f0a35c", "#3fc2a4", "#e58ab0", "#a597f2", "#d9e4ee"];
    function opt(o) { return Object.assign({restitution: L.p.bounce, friction: L.p.friction, frictionStatic: L.p.friction * 1.5, frictionAir: 0.0008, density: 0.001, slop: 0.02}, o || {}); }
    function paint(b, i) { b.col = COL[(i == null ? parts.length : i) % COL.length]; parts.push(b); return b; }
    function rnd(a, b) { return a + (b - a) * L.rnd(); }
    function any(x, y, s) { var k = L.rnd(); s = s || rnd(20, 40); return k < 0.36 ? M.Bodies.rectangle(x, y, s * 1.7, s * 1.4, opt()) : k < 0.72 ? M.Bodies.circle(x, y, s * 0.86, opt()) : k < 0.86 ? M.Bodies.polygon(x, y, 3, s * 1.1, opt()) : M.Bodies.polygon(x, y, 6, s, opt()); }
    var SCENES = {
      mix: function (add) { for (var i = 0; i < 26; i++) add(paint(any(rnd(W * 0.2, W * 0.8), -i * 46 + H * 0.4))); },
      tower: function (add) { var s = Math.min(46, H / 13), n = Math.floor(H * 0.62 / s); for (var i = 0; i < n; i++) for (var j = 0; j < 3; j++) add(paint(M.Bodies.rectangle(W * 0.62 + (j - 1) * s * 1.02, H - s * 0.5 - i * s, s, s, opt({restitution: 0.02})), i)); var ball = M.Bodies.circle(W * 0.14, H - 60, 38, opt({density: 0.006})); M.Body.setVelocity(ball, {x: 0, y: 0}); add(paint(ball, 1)); },
      pyramid: function (add) { var s = Math.min(44, W / 18), n = 9; for (var i = 0; i < n; i++) for (var j = 0; j < n - i; j++) add(paint(M.Bodies.rectangle(W * 0.5 + (j - (n - i - 1) / 2) * s * 1.05, H - s * 0.5 - i * s, s, s * 0.98, opt({restitution: 0.02})), i)); },
      cradle: function (add) { var r = Math.min(34, W / 24), n = 5, l = Math.min(H * 0.56, 360), y = H * 0.14; for (var i = 0; i < n; i++) { var x = W / 2 + (i - (n - 1) / 2) * r * 2.004, b = M.Bodies.circle(x, y + l, r, {inertia: Infinity, restitution: 1, friction: 0, frictionAir: 0, slop: 0.5, density: 0.004}); add(paint(b, 0)); add(M.Constraint.create({pointA: {x: x, y: y}, bodyB: b, stiffness: 1, length: l})); if (!i) { M.Body.setPosition(b, {x: x - l * Math.sin(0.8), y: y + l * Math.cos(0.8)}); } } },
      bridge: function (add) { var n = 13, s = W * 0.62 / n, y = H * 0.46, last = null, group = M.Body.nextGroup(true); for (var i = 0; i < n; i++) { var b = M.Bodies.rectangle(W * 0.19 + s * (i + 0.5), y, s * 1.06, 16, opt({collisionFilter: {group: group}, density: 0.004, frictionAir: 0.01})); b.chamfered = 1; add(paint(b, 5)); add(M.Constraint.create(last ? {bodyA: last, pointA: {x: s / 2, y: 0}, bodyB: b, pointB: {x: -s / 2, y: 0}, stiffness: 0.9, length: 2} : {pointA: {x: W * 0.19, y: y}, bodyB: b, pointB: {x: -s / 2, y: 0}, stiffness: 0.9, length: 2})); last = b; } add(M.Constraint.create({pointA: {x: W * 0.81, y: y}, bodyB: last, pointB: {x: s / 2, y: 0}, stiffness: 0.9, length: 2})); for (i = 0; i < 9; i++) add(paint(any(rnd(W * 0.35, W * 0.65), -i * 70, rnd(16, 28)))); },
      wrecking: function (add) { var s = Math.min(40, H / 15), y = H * 0.06, l = H * 0.62, b = M.Bodies.circle(W * 0.42 - l * 0.94, y + l * 0.36, 44, opt({density: 0.02, frictionAir: 0})); add(paint(b, 5)); add(M.Constraint.create({pointA: {x: W * 0.42, y: y}, bodyB: b, stiffness: 1, length: l})); for (var i = 0; i < 9; i++) for (var j = 0; j < 4; j++) add(paint(M.Bodies.rectangle(W * 0.62 + j * s * 1.02, H - s / 2 - i * s, s, s, opt({restitution: 0.02})), i)); },
      soup: function (add) { for (var i = 0; i < 170; i++) add(paint(M.Bodies.circle(rnd(W * 0.1, W * 0.9), rnd(-H, H * 0.7), rnd(8, 17), opt()), i)); }
    };
    function build() {
      if (engine) M.Engine.clear(engine);
      engine = M.Engine.create({positionIterations: 8, velocityIterations: 7, constraintIterations: 4}); parts = []; grab = null; left = 0;
      W = Math.max(500, L.w); H = Math.max(300, L.h - 26);
      var wall = {isStatic: true, restitution: L.p.bounce, friction: L.p.friction};
      M.Composite.add(engine.world, [M.Bodies.rectangle(W / 2, H + 60, W * 3, 120, wall), M.Bodies.rectangle(-60, 0, 120, H * 6, wall), M.Bodies.rectangle(W + 60, 0, 120, H * 6, wall)].concat(L.p.world === "space" ? [M.Bodies.rectangle(W / 2, -60, W * 3, 120, wall)] : []));
      SCENES[L.p.scene](function (b) { M.Composite.add(engine.world, b); }); climate();
      if (L.p.world === "space") parts.forEach(function (b) { M.Body.setVelocity(b, {x: rnd(-1.6, 1.6), y: rnd(-1.6, 1.6)}); M.Body.setAngularVelocity(b, rnd(-0.03, 0.03)); });
    }
    function climate() { var w = AV.WORLDS[L.p.world]; engine.gravity.scale = 0.001; engine.gravity.y = L.p.gravity / 9.81; engine.gravity.x = 0; parts.forEach(function (b) { b.frictionAir = 0.0008 + w.drag * 0.35; b.restitution = L.p.scene === "cradle" ? 1 : L.p.bounce; b.friction = L.p.scene === "cradle" ? 0 : L.p.friction; }); }
    build();
    return {
      resize: function () { if (Math.abs(Math.max(500, L.w) - W) > 60 || Math.abs(Math.max(300, L.h - 26) - H) > 40) build(); },
      change: function (id, v) { if (id === "world") { L.set("gravity", AV.WORLDS[v].g, true); build(); } else if (id === "scene" || id === "preset") build(); else climate(); }, reset: build,
      press: function (id) { if (id === "drop") for (var i = 0; i < 8 && parts.length < 260; i++) { var b = any(rnd(W * 0.25, W * 0.75), -40 - i * 40); M.Composite.add(engine.world, paint(b)); climate(); } else if (id === "shake") parts.forEach(function (b) { M.Body.setVelocity(b, {x: rnd(-9, 9), y: rnd(-13, -3)}); M.Body.setAngularVelocity(b, rnd(-0.2, 0.2)); }); },
      down: function (x, y) { var hit = M.Query.point(parts, {x: x, y: y})[0]; if (hit) { var d = {x: x - hit.position.x, y: y - hit.position.y}; grab = M.Constraint.create({pointA: {x: x, y: y}, bodyB: hit, pointB: d, stiffness: 0.12, damping: 0.08, length: 0}); M.Composite.add(engine.world, grab); L.play(true); } else if (parts.length < 260) { M.Composite.add(engine.world, paint(any(x, y))); climate(); } return true; },
      move: function (x, y) { if (grab) { grab.pointA.x = x; grab.pointA.y = y; } }, up: function () { if (grab) M.Composite.remove(engine.world, grab); grab = null; },
      cursor: function (x, y) { return M.Query.point(parts, {x: x, y: y}).length ? "grab" : "copy"; },
      step: function (dt) {
        left += dt * 1000 * L.p.speed; var h = 1000 / 120, w = AV.WORLDS[L.p.world], n = 0;
        while (left >= h && n++ < 8) { if (w.lift) parts.forEach(function (b) { b.force.y -= b.mass * engine.gravity.y * engine.gravity.scale * w.lift * (b.position.y > H * 0.12 ? 1 : 0.2); }); M.Engine.update(engine, h); left -= h; }
        if (n >= 8) left = 0;
        if (w.bubbles) { if (bubbles.length < 46 && L.rnd() < 0.3) bubbles.push({x: L.rnd() * L.w, y: H, r: 1 + L.rnd() * 3.4}); bubbles = bubbles.filter(function (b) { b.y -= dt * (26 + b.r * 14); b.x += Math.sin(b.y * 0.04 + b.r) * 0.35; return b.y > 0; }); }
      },
      draw: function () {
        L.clear();
        var w = AV.WORLDS[L.p.world], s = g.createLinearGradient(0, 0, 0, L.h), e = 0, i, j;
        s.addColorStop(0, w.sky[0]); s.addColorStop(1, w.sky[1]); g.fillStyle = s; g.fillRect(0, 0, L.w, L.h);
        if (w.stars) stars(g);
        if (w.bubbles) bubbles.forEach(function (b) { pen.ring(b.x, b.y, b.r, "#8fe3f5", 1, {alpha: 0.45}); });
        g.fillStyle = w.ground; g.fillRect(0, H, L.w, L.h - H); pen.seg(0, H + 0.5, L.w, H + 0.5, w.edge, 1.5, {alpha: 0.8});
        g.lineJoin = "round";
        M.Composite.allConstraints(engine.world).forEach(function (c) { if (c === grab || (c.length < 5 && c.bodyA)) return; var a = c.bodyA ? M.Vector.add(c.bodyA.position, c.pointA) : c.pointA, b = c.bodyB ? M.Vector.add(c.bodyB.position, c.pointB) : c.pointB; pen.seg(a.x, a.y, b.x, b.y, "#93a5b6", 1.6, {alpha: 0.8}); if (!c.bodyA) pen.dot(a.x, a.y, 4, "#c5d0da"); });
        for (i = 0; i < parts.length; i++) {
          var b = parts[i]; e += 0.5 * b.mass * b.speed * b.speed;
          g.beginPath(); if (b.circleRadius) g.arc(b.position.x, b.position.y, b.circleRadius, 0, 7); else { g.moveTo(b.vertices[0].x, b.vertices[0].y); for (j = 1; j < b.vertices.length; j++) g.lineTo(b.vertices[j].x, b.vertices[j].y); g.closePath(); }
          g.fillStyle = AV.rgba(b.col, 0.88); g.fill(); g.strokeStyle = "rgba(255,255,255,.22)"; g.lineWidth = 1.2; g.stroke();
          if (b.circleRadius && b.circleRadius > 12) pen.seg(b.position.x, b.position.y, b.position.x + Math.cos(b.angle) * b.circleRadius * 0.82, b.position.y + Math.sin(b.angle) * b.circleRadius * 0.82, "rgba(6,8,11,.45)", 2);
          if (L.p.arrows && b.speed > 0.4) pen.arrow(b.position.x, b.position.y, b.position.x + b.velocity.x * 6, b.position.y + b.velocity.y * 6, "#ffffff", 1.4, {alpha: 0.75});
        }
        if (L.p.contacts) engine.pairs.list.forEach(function (p) { if (p.isActive) for (j = 0; j < p.contactCount; j++) { var v = p.contacts[j].vertex; pen.dot(v.x, v.y, 2.6, ROSE); } });
        if (grab) { var a = M.Vector.add(grab.bodyB.position, grab.pointB); pen.seg(grab.pointA.x, grab.pointA.y, a.x, a.y, "#ffffff", 1.4, {dash: [3, 4]}); }
        L.stat("bodies", String(parts.length)); L.stat("gravity", AV.fixed(L.p.gravity, 2) + " m/s²"); L.stat("energy", AV.fixed(e, 1)); L.stat("contacts", String(engine.pairs.list.filter(function (p) { return p.isActive; }).length));
      }
    };
  });

  // -- a physics sandbox in space (cannon-es) -----------------------------------------------------------------------------------------
  AV.lab("sandbox3d", function (L) {
    var C = window.CANNON, world = null, st = null, g = null, items = [], mesh = {}, left = 0, MAXN = 420, mats = null, ground = null, dummy = new THREE.Object3D(), COL = ["#5aa9f5", "#f0a35c", "#3fc2a4", "#e58ab0", "#a597f2", "#dfe8f0"], turn = 0.6, cm = null, rail = null;
    function rnd(a, b) { return a + (b - a) * L.rnd(); }
    function add(kind, size, x, y, z, o) {
      o = o || {};
      if (items.length >= MAXN) return null;
      var shape = kind === "ball" ? new C.Sphere(size[0]) : new C.Box(new C.Vec3(size[0] / 2, size[1] / 2, size[2] / 2));
      var b = new C.Body({mass: o.mass == null ? 1 : o.mass, shape: shape, position: new C.Vec3(x, y, z), material: mats.item, linearDamping: 0.01, angularDamping: 0.03, allowSleep: true, sleepSpeedLimit: 0.14, sleepTimeLimit: 0.7});
      if (o.ry) b.quaternion.setFromEuler(0, o.ry, 0); if (o.v) b.velocity.set(o.v[0], o.v[1], o.v[2]); if (o.rz) b.quaternion.setFromEuler(0, o.ry || 0, o.rz);
      world.addBody(b); items.push({b: b, kind: kind, size: size, col: new THREE.Color(o.col || COL[items.length % COL.length])}); return b;
    }
    var SCENES = {
      dominoes: function () { var n = 64; for (var i = 0; i < n; i++) { var a = i * 0.235, r = 7.2 - i * 0.078, x = r * Math.cos(a), z = r * Math.sin(a); add("box", [0.18, 1.5, 0.8], x, 0.75, z, {ry: -a + Math.PI / 2, col: AV.mix("#7fd4ff", "#ff9fbf", i / n), mass: 0.6}); } var f = items[0].b; f.wakeUp(); f.angularVelocity.set(-Math.cos(0) * 0, 0, 0); var t = new C.Vec3(-Math.sin(0), 0, Math.cos(0)); add("ball", [0.36], 7.2 - t.x * 1.7, 1.3, -1.7, {v: [0, 0, 4.4], col: "#ffc46b", mass: 1.4}); },
      tower: function () { for (var i = 0; i < 15; i++) for (var j = 0; j < 3; j++) { var o = (j - 1) * 1.02, flip = i % 2; add("box", flip ? [1, 0.6, 3.04] : [3.04, 0.6, 1], flip ? o : 0, 0.3 + i * 0.602, flip ? 0 : o, {col: AV.mix("#e7c08a", "#c98f52", L.rnd()), mass: 0.8}); } },
      wall: function () { for (var y = 0; y < 8; y++) for (var x = 0; x < 11; x++) add("box", [1.18, 0.6, 0.7], (x - 5) * 1.2 + (y % 2) * 0.6, 0.3 + y * 0.601, 0, {col: AV.mix("#5aa9f5", "#a597f2", (x + y) / 18), mass: 0.7}); },
      balls: function () { for (var i = 0; i < 170; i++) add("ball", [rnd(0.24, 0.52)], rnd(-2.6, 2.6), 2 + i * 0.12, rnd(-2.6, 2.6)); },
      mix: function () { for (var i = 0; i < 80; i++) if (L.rnd() < 0.5) add("ball", [rnd(0.3, 0.6)], rnd(-3, 3), 2 + i * 0.22, rnd(-3, 3)); else add("box", [rnd(0.5, 1.2), rnd(0.5, 1.2), rnd(0.5, 1.2)], rnd(-3, 3), 2 + i * 0.22, rnd(-3, 3), {ry: rnd(0, 3), rz: rnd(0, 3)}); }
    };
    function build() {
      world = new C.World({gravity: new C.Vec3(0, -L.p.gravity, 0), allowSleep: L.p.gravity > 0.1}); world.broadphase = new C.SAPBroadphase(world); world.solver.iterations = 14; world.defaultContactMaterial.contactEquationStiffness = 5e7;
      mats = {item: new C.Material("item"), floor: new C.Material("floor")}; cm = [new C.ContactMaterial(mats.item, mats.item, {friction: L.p.friction, restitution: L.p.bounce}), new C.ContactMaterial(mats.item, mats.floor, {friction: Math.max(0.3, L.p.friction), restitution: L.p.bounce})]; cm.forEach(function (c) { world.addContactMaterial(c); });
      var floor = new C.Body({mass: 0, shape: new C.Plane(), material: mats.floor}); floor.quaternion.setFromEuler(-Math.PI / 2, 0, 0); world.addBody(floor); items = []; left = 0; SCENES[L.p.scene]();
      if (L.p.scene === "balls") [[-3.4, 0], [3.4, 0], [0, -3.4], [0, 3.4]].forEach(function (p) { var w = new C.Body({mass: 0, shape: new C.Box(new C.Vec3(p[0] ? 0.1 : 3.5, 1.3, p[0] ? 3.5 : 0.1)), position: new C.Vec3(p[0], 1.3, p[1])}); world.addBody(w); });
      if (rail) rail.visible = L.p.scene === "balls"; climate();
      if (L.p.world === "space") items.forEach(function (q) { q.b.velocity.set(rnd(-0.7, 0.7), rnd(0, 0.9), rnd(-0.7, 0.7)); q.b.angularVelocity.set(rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)); });
    }
    function climate() {
      var w = AV.WORLDS[L.p.world], pull = L.p.gravity * (1 - (w.lift || 0) * 0.8); world.gravity.set(0, -pull, 0); world.allowSleep = pull > 0.1; cm.forEach(function (c, i) { c.friction = i ? Math.max(0.3, L.p.friction) : L.p.friction; c.restitution = L.p.bounce; });
      items.forEach(function (q) { q.b.linearDamping = 0.01 + Math.min(0.7, w.drag * 6); q.b.angularDamping = 0.03 + Math.min(0.6, w.drag * 5); q.b.wakeUp(); });
      if (ground) { ground.material.color.set(w.ground); st.scene.fog.color.set(w.sky[1]); stage.stars.visible = !!w.stars; stage.light.intensity = L.p.world === "water" ? 1.5 : 2.6; }
    }
    var stage = {};
    if (AV.webgl()) {
      st = L.three({radius: 19, theta: 0.7, phi: 1.12, minR: 5, maxR: 50, fov: 42}); st.cam.target.set(0, 2.2, 0); AV.scene3.studio(st); st.scene.fog = new THREE.Fog(0x0c1218, 26, 70);
      st.renderer.shadowMap.enabled = true; st.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      st.scene.add(new THREE.HemisphereLight(0xbfdcff, 0x20262c, 0.8)); var d = stage.light = new THREE.DirectionalLight(0xffffff, 2.6); d.position.set(7, 14, 5); d.castShadow = true; d.shadow.mapSize.set(2048, 2048); d.shadow.bias = -0.0006; d.shadow.normalBias = 0.03; Object.assign(d.shadow.camera, {left: -13, right: 13, top: 13, bottom: -13, near: 1, far: 40}); st.scene.add(d);
      AV.scene3.stars(st.scene, 700, 200); stage.stars = st.scene.children[st.scene.children.length - 1];
      ground = new THREE.Mesh(new THREE.CircleGeometry(60, 64), new THREE.MeshStandardMaterial({roughness: 0.95, metalness: 0})); ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; st.scene.add(ground);
      rail = new THREE.Group(); [[-3.4, 0], [3.4, 0], [0, -3.4], [0, 3.4]].forEach(function (p) { var w = new THREE.Mesh(new THREE.BoxGeometry(p[0] ? 0.1 : 6.9, 2.6, p[0] ? 6.9 : 0.1), new THREE.MeshPhysicalMaterial({color: 0xbfe6ff, transparent: true, opacity: 0.13, roughness: 0.1, depthWrite: false})); w.position.set(p[0], 1.3, p[1]); rail.add(w); }); st.scene.add(rail);
      var skin = {roughness: 0.36, metalness: 0.04, clearcoat: 0.55, clearcoatRoughness: 0.3};
      mesh.box = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshPhysicalMaterial(skin), MAXN); mesh.ball = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 32, 20), new THREE.MeshPhysicalMaterial(skin), MAXN);
      ["box", "ball"].forEach(function (k) { mesh[k].castShadow = mesh[k].receiveShadow = true; mesh[k].frustumCulled = false; mesh[k].setColorAt(0, new THREE.Color("#ffffff")); st.scene.add(mesh[k]); });
      st.click(function (x, y) { var dir = new THREE.Vector3(x, y, 0.5).unproject(st.camera).sub(st.camera.position).normalize(), p = st.camera.position; var b = add("ball", [0.5], p.x + dir.x * 2, Math.max(0.6, p.y + dir.y * 2), p.z + dir.z * 2, {v: [dir.x * 24, dir.y * 24 + 1.5, dir.z * 24], mass: 5, col: "#ffc46b"}); if (b) { climate(); L.play(true); } });
    } else g = L.canvas();
    build();
    return {
      change: function (id, v) { if (id === "world") { L.set("gravity", AV.WORLDS[v].g, true); build(); } else if (id === "scene" || id === "preset") build(); else climate(); }, reset: build,
      press: function (id) { if (id === "drop") for (var i = 0; i < 10; i++) add(L.rnd() < 0.5 ? "ball" : "box", L.rnd() < 0.5 ? [0.5, 0.8, 0.7] : [0.42, 0.9, 0.6], rnd(-2, 2), 9 + i * 0.9, rnd(-2, 2)); else items.forEach(function (q) { q.b.wakeUp(); q.b.velocity.set(rnd(-5, 5), rnd(3, 9), rnd(-5, 5)); }); climate(); },
      step: function (dt) { left += dt * L.p.speed; var h = 1 / 120, n = 0; while (left >= h && n++ < 5) { world.step(h); left -= h; } if (n >= 5) left = 0; turn += dt * 0.1; },
      draw: function () {
        var i, n = {box: 0, ball: 0}, awake = 0;
        items.forEach(function (q) { if (q.b.sleepState !== 2) awake++; });
        if (st) {
          items.forEach(function (q) { var m = mesh[q.kind], b = q.b; dummy.position.set(b.position.x, b.position.y, b.position.z); dummy.quaternion.set(b.quaternion.x, b.quaternion.y, b.quaternion.z, b.quaternion.w); if (q.kind === "ball") dummy.scale.setScalar(q.size[0]); else dummy.scale.set(q.size[0], q.size[1], q.size[2]); dummy.updateMatrix(); m.setMatrixAt(n[q.kind], dummy.matrix); m.setColorAt(n[q.kind]++, q.col); });
          ["box", "ball"].forEach(function (k) { mesh[k].count = n[k]; mesh[k].instanceMatrix.needsUpdate = true; mesh[k].instanceColor.needsUpdate = true; });
        } else {                                        // no graphics card: the same bodies as flat outlines
          L.clear();
          var k = Math.min(L.w / 20, L.h / 12), c = Math.cos(turn), s = Math.sin(turn), P = function (p) { var x = p.x * c - p.z * s, z = p.x * s + p.z * c; return [L.w / 2 + x * k, L.h * 0.86 - p.y * k * 0.95 + z * k * 0.3, z]; }, v = new C.Vec3();
          L.pen.seg(0, L.h * 0.86, L.w, L.h * 0.86, AV.INK.axis, 1);
          items.slice().sort(function (a, b) { return P(a.b.position)[2] - P(b.b.position)[2]; }).forEach(function (q) { var col = "#" + q.col.getHexString(), p = P(q.b.position); if (q.kind === "ball") { L.pen.dot(p[0], p[1], q.size[0] * k, col); return; } var hull = []; for (i = 0; i < 8; i++) { v.set((i & 1 ? 0.5 : -0.5) * q.size[0], (i & 2 ? 0.5 : -0.5) * q.size[1], (i & 4 ? 0.5 : -0.5) * q.size[2]); q.b.quaternion.vmult(v, v); v.vadd(q.b.position, v); var w = P(v); hull.push([w[0], w[1]]); } var h = d3.polygonHull(hull); if (h) L.pen.line([].concat.apply([], h), "rgba(255,255,255,.3)", 1, {close: true, fill: col}); });
        }
        L.stat("bodies", String(items.length)); L.stat("awake", String(awake)); L.stat("gravity", AV.fixed(L.p.gravity, 2) + " m/s²");
      }
    };
  });
})();
