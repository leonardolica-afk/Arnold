/* Interactive simulations on a 2D canvas, each with sliders and play/pause. The physics is fixed
 * here; a spec only chooses which simulation and its starting parameters (validated ranges). */
(function () {
  "use strict";
  var AV = window.AV;
  var PARTS = {
    double_slit: [["source", "Light source", "A single wave of one wavelength arrives at the barrier."],
                  ["slits", "Slits", "Each slit acts as a new source; with two, their waves overlap."],
                  ["pattern", "Screen pattern", "Bright fringes where the paths differ by whole wavelengths, dark where they differ by half."]],
    pendulum: [["bob", "Bob", "Its swing period depends on length and gravity, not on mass (for small angles)."],
               ["period", "Period", "For small swings T = 2π√(L/g)."]],
    projectile: [["path", "Trajectory", "A parabola without air resistance: horizontal speed stays constant, gravity bends the path."],
                 ["range", "Range", "R = v² sin(2θ) / g, largest at 45 degrees on flat ground."]],
    vectorscope: [["trace", "Trace", "x and y are two sine waves; their frequency ratio and phase draw the figure."],
                  ["ratio", "Frequency ratio", "Whole-number ratios give closed, stable figures."]],
    harmonics: [["circles", "Rotating circles", "Each circle is one sine harmonic; adding them builds the wave."],
                ["wave", "Resulting wave", "More harmonics get closer to the target shape (Fourier series)."]],
    spring: [["mass", "Mass", "Pulled by the spring toward rest; heavier masses oscillate more slowly."],
             ["trace", "Position over time", "T = 2π√(m/k); damping makes the swing die out."]],
    wave: [["waves", "Two travelling waves", "Equal waves moving in opposite directions."],
           ["standing", "Standing wave", "Their sum has fixed nodes and antinodes."]]
  };
  var DEFAULTS = {wavelength: 1, separation: 3, slits: 2, length: 1.5, gravity: 9.81, damping: 0.05, angle: 45, speed: 20,
                  freq_x: 3, freq_y: 2, phase: 90, harmonics: 5, mass: 1, stiffness: 10, amplitude: 1, frequency: 1};

  function setup(body, spec, ctx, sliders) {
    var p = {};
    Object.keys(DEFAULTS).forEach(function (k) { p[k] = (spec.params && typeof spec.params[k] === "number") ? spec.params[k] : DEFAULTS[k]; });
    var bar = AV.controls(body), sim = {p: p, playing: !AV.quiet(), sel: null, t: 0, changed: true};
    var play = AV.playButton(bar, function (on) { sim.playing = on; });
    if (!sim.playing) { play.playing = false; play.textContent = "Play"; }
    sliders.forEach(function (s) {
      AV.slider(bar, {label: s[1], min: s[2], max: s[3], step: s[4], value: p[s[0]], fmt: s[5],
                      onInput: function (v) { p[s[0]] = v; sim.changed = true; if (s[6]) s[6](v); }});
    });
    sim.bar = bar;
    sim.canvas = AV.canvas(body);
    sim.g = sim.canvas.getContext("2d");
    sim.items = (PARTS[spec.sim] || []).map(function (x) { return {id: x[0], label: x[1], detail: x[2]}; });
    return sim;
  }
  function finish(sim, draw, hint, extra) {
    var loop = AV.loop(function (dt) {
      if (sim.playing) sim.t += dt;
      sim.canvas.fit();
      var g = sim.g;
      g.setTransform(sim.canvas.dpr, 0, 0, sim.canvas.dpr, 0, 0);
      draw(g, sim.canvas.cssW, sim.canvas.cssH, sim.playing ? dt : 0);
      sim.changed = false;
    });
    var inst = {items: sim.items, hint: hint, ready: Promise.resolve(),
                focus: function (id) { sim.sel = id; }, reset: function () { sim.sel = null; sim.t = 0; if (extra && extra.reset) extra.reset(); },
                snapshot: function () { return {values: sim.p, playing: sim.playing}; },
                dispose: function () { loop.stop(); }};
    return inst;
  }
  function text(g, s, x, y, color, align, size) {
    g.font = (size || 12) + "px Segoe UI, sans-serif"; g.textAlign = align || "left";
    g.fillStyle = color || "#a9bccc"; g.fillText(s, x, y);
  }
  function f2(v) { return AV.fmt(v, 2); }

  // -- double slit -------------------------------------------------------------------------------
  function doubleSlit(body, spec, ctx) {
    var mode = "waves", hits = [], img = null, field = null;
    var sim = setup(body, spec, ctx, [["wavelength", "Wavelength", 0.3, 3, 0.05, f2, function () { hits = []; }],
                                      ["separation", "Slit separation", 0.5, 6, 0.1, f2, function () { hits = []; }]]);
    AV.segmented(sim.bar, [[1, "One slit"], [2, "Two slits"]], sim.p.slits >= 1.5 ? 2 : 1, function (v) { sim.p.slits = v; hits = []; sim.changed = true; });
    AV.segmented(sim.bar, [["waves", "Waves"], ["particles", "Particles"]], mode, function (v) { mode = v; hits = []; });
    function geometry(W, H) {
      var unit = H / 14, bx = W * 0.2, sx = W * 0.86, k = 2 * Math.PI / (sim.p.wavelength * unit);
      var two = sim.p.slits >= 1.5, d = sim.p.separation * unit;
      var src = two ? [H / 2 - d / 2, H / 2 + d / 2] : [H / 2];
      return {unit: unit, bx: bx, sx: sx, k: k, src: src};
    }
    function intensity(G, y) {
      var re = 0, im = 0;
      G.src.forEach(function (sy) {
        var r = Math.hypot(G.sx - G.bx, y - sy);
        re += Math.cos(G.k * r) / Math.sqrt(r); im += Math.sin(G.k * r) / Math.sqrt(r);
      });
      return re * re + im * im;
    }
    return finish(sim, function (g, W, H) {
      var G = geometry(W, H), gw = 180, gh = Math.max(60, Math.round(gw * H / W)), omega = 5;
      if (!img || img.width !== gw || img.height !== gh) { img = g.createImageData(gw, gh); field = document.createElement("canvas"); field.width = gw; field.height = gh; }
      g.clearRect(0, 0, W, H);
      if (mode === "waves") {
        var data = img.data, t = sim.t;
        for (var j = 0; j < gh; j++) {
          var y = (j + 0.5) / gh * H;
          for (var i = 0; i < gw; i++) {
            var x = (i + 0.5) / gw * W, a = 0;
            if (x < G.bx) a = Math.cos(G.k * x - omega * t) * 0.9;
            else if (x < G.sx) {
              for (var s = 0; s < G.src.length; s++) {
                var r = Math.hypot(x - G.bx, y - G.src[s]) + G.bx;
                a += Math.cos(G.k * r - omega * t) * Math.sqrt(G.unit * 3 / (r - G.bx + G.unit * 3));
              }
              a /= G.src.length > 1 ? 1.25 : 0.9;
            }
            var v = Math.max(-1, Math.min(1, a)), o = (j * gw + i) * 4;
            data[o] = 40 + 90 * Math.max(0, v); data[o + 1] = 90 + 120 * Math.max(0, v); data[o + 2] = 150 + 105 * (v + 1) / 2;
            data[o + 3] = x < G.sx ? 40 + 160 * Math.abs(v) : 0;
          }
        }
        field.getContext("2d").putImageData(img, 0, 0);
        g.imageSmoothingEnabled = true;
        g.drawImage(field, 0, 0, W, H);
      } else if (sim.playing) {
        var maxI = 0, samples = [];
        for (var yy = 0; yy < H; yy += 2) { var I = intensity(G, yy); samples.push(I); maxI = Math.max(maxI, I); }
        for (var n = 0; n < 6 && hits.length < 4000; n++) {
          for (var tries = 0; tries < 40; tries++) {
            var cand = Math.random() * H;
            if (Math.random() * maxI < intensity(G, cand)) { hits.push([G.sx + Math.random() * (W - G.sx) * 0.55, cand]); break; }
          }
        }
      }
      g.fillStyle = "#3a4654";
      g.fillRect(G.bx - 3, 0, 6, H);
      g.fillStyle = "#0b0f13";
      G.src.forEach(function (sy) { g.fillRect(G.bx - 4, sy - G.unit * 0.25, 8, G.unit * 0.5); });
      if (sim.sel === "slits") { g.strokeStyle = AV.ACCENT; g.strokeRect(G.bx - 8, G.src[0] - G.unit, 16, G.src[G.src.length - 1] - G.src[0] + 2 * G.unit); }
      g.fillStyle = "#11171d"; g.fillRect(G.sx, 0, W - G.sx, H);
      var maxV = 0, vals = [];
      for (var py = 0; py <= H; py += 2) { var iv = intensity(G, py); vals.push(iv); maxV = Math.max(maxV, iv); }
      vals.forEach(function (iv, idx) {
        var b = iv / maxV;
        g.fillStyle = "rgba(143,214,255," + (0.08 + 0.85 * b) + ")";
        g.fillRect(G.sx, idx * 2, (W - G.sx) * 0.45, 2);
      });
      g.strokeStyle = sim.sel === "pattern" ? "#ffffff" : "#ffd27a"; g.lineWidth = 1.6; g.beginPath();
      vals.forEach(function (iv, idx) { var X = G.sx + (W - G.sx) * (0.5 + 0.45 * iv / maxV); if (idx) g.lineTo(X, idx * 2); else g.moveTo(X, 0); });
      g.stroke();
      if (mode === "particles") {
        g.fillStyle = "#9fe0ff";
        hits.forEach(function (h) { g.fillRect(h[0], h[1], 1.6, 1.6); });
        text(g, hits.length + " particles", W - 8, 16, "#a9bccc", "right");
      }
      if (sim.sel === "source") { g.strokeStyle = AV.ACCENT; g.strokeRect(2, 2, G.bx - 6, H - 4); }
      text(g, "λ " + f2(sim.p.wavelength) + (G.src.length > 1 ? " · d " + f2(sim.p.separation) : ""), 8, 16);
    }, "Change wavelength and slit separation; switch to particles to see the pattern build up one hit at a time.",
       {reset: function () { hits = []; }});
  }

  // -- pendulum ----------------------------------------------------------------------------------
  function pendulum(body, spec, ctx) {
    var st = {th: 0.6, w: 0}, trail = [], drag = false;
    var sim = setup(body, spec, ctx, [["length", "Length (m)", 0.2, 5, 0.05, f2], ["gravity", "Gravity (m/s²)", 0.5, 30, 0.01, f2],
                                      ["damping", "Damping", 0, 1, 0.01, f2]]);
    function acc(th, w) { return -(sim.p.gravity / sim.p.length) * Math.sin(th) - sim.p.damping * w; }
    function step(h) {
      var k1t = st.w, k1w = acc(st.th, st.w), k2t = st.w + k1w * h / 2, k2w = acc(st.th + k1t * h / 2, k2t);
      var k3t = st.w + k2w * h / 2, k3w = acc(st.th + k2t * h / 2, k3t), k4t = st.w + k3w * h, k4w = acc(st.th + k3t * h, k4t);
      st.th += h / 6 * (k1t + 2 * k2t + 2 * k3t + k4t); st.w += h / 6 * (k1w + 2 * k2w + 2 * k3w + k4w);
    }
    var geom = {};
    sim.canvas.addEventListener("pointerdown", function (e) { drag = true; sim.canvas.setPointerCapture(e.pointerId); });
    sim.canvas.addEventListener("pointermove", function (e) {
      if (!drag) return;
      var r = sim.canvas.getBoundingClientRect();
      st.th = Math.atan2(e.clientX - r.left - geom.px, e.clientY - r.top - geom.py); st.w = 0; trail = [];
    });
    sim.canvas.addEventListener("pointerup", function () { drag = false; });
    return finish(sim, function (g, W, H, dt) {
      if (!drag) for (var i = 0; i < 8; i++) step(dt / 8);
      var px = W / 2, py = H * 0.1, scale = (H * 0.8) / Math.max(2, sim.p.length * 1.05), L = sim.p.length * scale;
      geom = {px: px, py: py};
      var bx = px + Math.sin(st.th) * L, by = py + Math.cos(st.th) * L;
      trail.push([bx, by]); if (trail.length > 160) trail.shift();
      g.clearRect(0, 0, W, H);
      g.strokeStyle = "#2a333d"; g.beginPath(); g.moveTo(px - 60, py); g.lineTo(px + 60, py); g.stroke();
      trail.forEach(function (p, i) { g.fillStyle = "rgba(124,196,255," + (i / trail.length) * 0.5 + ")"; g.fillRect(p[0] - 1, p[1] - 1, 2, 2); });
      g.strokeStyle = "#9fb3c8"; g.lineWidth = 2; g.beginPath(); g.moveTo(px, py); g.lineTo(bx, by); g.stroke();
      var grd = g.createRadialGradient(bx - 4, by - 4, 2, bx, by, 16);
      grd.addColorStop(0, "#ffffff"); grd.addColorStop(1, sim.sel === "bob" ? "#8fd6ff" : "#ffc46b");
      g.fillStyle = grd; g.beginPath(); g.arc(bx, by, 14, 0, 7); g.fill();
      var T = 2 * Math.PI * Math.sqrt(sim.p.length / sim.p.gravity);
      text(g, "Period (small swings) " + f2(T) + " s", 10, 18, sim.sel === "period" ? "#ffffff" : "#a9bccc");
      text(g, "Angle " + AV.fmt(st.th * 180 / Math.PI, 0) + "°", 10, 36);
      text(g, "Drag the bob to release it from another angle", W - 10, 18, "#6f7d8b", "right");
    }, "Drag the bob, then change length, gravity and damping.", {reset: function () { st = {th: 0.6, w: 0}; trail = []; }});
  }

  // -- projectile --------------------------------------------------------------------------------
  function projectile(body, spec, ctx) {
    var sim = setup(body, spec, ctx, [["speed", "Speed (m/s)", 1, 60, 0.5, f2], ["angle", "Angle (°)", 5, 85, 1, function (v) { return AV.fmt(v, 0); }],
                                      ["gravity", "Gravity (m/s²)", 0.5, 30, 0.01, f2]]);
    var fly = 0;
    return finish(sim, function (g, W, H, dt) {
      var v = sim.p.speed, a = sim.p.angle * Math.PI / 180, gr = sim.p.gravity;
      var T = 2 * v * Math.sin(a) / gr, R = v * v * Math.sin(2 * a) / gr, Hm = Math.pow(v * Math.sin(a), 2) / (2 * gr);
      if (sim.changed) fly = 0;
      fly += dt * Math.max(1, T / 3);
      if (fly > T + 0.8 * Math.max(1, T / 3)) fly = 0;
      var m = 40, span = Math.max(R, Hm * 1.6, 1), k = Math.min((W - 2 * m) / span, (H - 2 * m - 10) / Math.max(Hm, span * 0.25));
      var ox = m, oy = H - m;
      g.clearRect(0, 0, W, H);
      g.strokeStyle = "#2a333d"; g.beginPath(); g.moveTo(ox, oy); g.lineTo(W - m / 2, oy); g.stroke();
      var tick = Math.pow(10, Math.floor(Math.log10(span))) / (span / Math.pow(10, Math.floor(Math.log10(span))) < 3 ? 2 : 1);
      for (var x = 0; x <= span * 1.001; x += tick) { g.fillStyle = "#6f7d8b"; text(g, AV.short(x) + " m", ox + x * k, oy + 16, "#6f7d8b", "center", 10.5); }
      g.setLineDash([5, 5]); g.strokeStyle = sim.sel === "path" ? "#ffffff" : "#7cc4ff88"; g.lineWidth = 1.6; g.beginPath();
      for (var s = 0; s <= 60; s++) {
        var tt = T * s / 60, X = ox + v * Math.cos(a) * tt * k, Y = oy - (v * Math.sin(a) * tt - gr * tt * tt / 2) * k;
        if (s) g.lineTo(X, Y); else g.moveTo(X, Y);
      }
      g.stroke(); g.setLineDash([]);
      var tf = Math.min(fly, T), px = ox + v * Math.cos(a) * tf * k, py = oy - (v * Math.sin(a) * tf - gr * tf * tf / 2) * k;
      g.fillStyle = "#ffc46b"; g.beginPath(); g.arc(px, py, 6, 0, 7); g.fill();
      g.strokeStyle = sim.sel === "range" ? "#ffffff" : "#5ee0c4"; g.beginPath(); g.moveTo(ox, oy + 4); g.lineTo(ox + R * k, oy + 4); g.stroke();
      text(g, "Range " + AV.fmt(R) + " m · max height " + AV.fmt(Hm) + " m · flight " + f2(T) + " s", 10, 18);
    }, "Change speed, angle and gravity; the dashed line is the predicted path.");
  }

  // -- vectorscope / Lissajous ---------------------------------------------------------------------
  function vectorscope(body, spec, ctx) {
    var sim = setup(body, spec, ctx, [["freq_x", "Frequency x", 1, 10, 1, function (v) { return AV.fmt(v, 0); }],
                                      ["freq_y", "Frequency y", 1, 10, 1, function (v) { return AV.fmt(v, 0); }],
                                      ["phase", "Phase (°)", 0, 360, 1, function (v) { return AV.fmt(v, 0); }]]);
    var drift = 0;
    return finish(sim, function (g, W, H, dt) {
      drift += dt * 0.25;
      var s = Math.min(W, H) * 0.42, cx = W / 2, cy = H / 2;
      g.fillStyle = "rgba(5,10,8,0.22)"; g.fillRect(0, 0, W, H);
      g.strokeStyle = "#1b3b2a"; g.lineWidth = 1;
      for (var i = -4; i <= 4; i++) {
        g.beginPath(); g.moveTo(cx + i * s / 4, cy - s); g.lineTo(cx + i * s / 4, cy + s); g.stroke();
        g.beginPath(); g.moveTo(cx - s, cy + i * s / 4); g.lineTo(cx + s, cy + i * s / 4); g.stroke();
      }
      var ph = sim.p.phase * Math.PI / 180 + drift;
      g.save(); g.shadowColor = "#7dffb0"; g.shadowBlur = 12;
      g.strokeStyle = sim.sel === "trace" ? "#e8fff2" : "#7dffb0"; g.lineWidth = 1.8; g.beginPath();
      for (var k = 0; k <= 900; k++) {
        var t = k / 900 * Math.PI * 2, X = cx + Math.sin(sim.p.freq_x * t + ph) * s, Y = cy - Math.sin(sim.p.freq_y * t) * s;
        if (k) g.lineTo(X, Y); else g.moveTo(X, Y);
      }
      g.stroke(); g.restore();
      text(g, "x:y = " + AV.fmt(sim.p.freq_x, 0) + ":" + AV.fmt(sim.p.freq_y, 0), 10, 18, sim.sel === "ratio" ? "#ffffff" : "#7dffb0");
    }, "Change the two frequencies and the phase; whole-number ratios draw closed figures.");
  }

  // -- harmonics (Fourier series with epicycles) ------------------------------------------------
  function harmonics(body, spec, ctx) {
    var waveform = spec.waveform || "square", wave = [];
    var sim = setup(body, spec, ctx, [["harmonics", "Harmonics", 1, 40, 1, function (v) { return AV.fmt(v, 0); }]]);
    AV.segmented(sim.bar, [["square", "Square"], ["sawtooth", "Sawtooth"], ["triangle", "Triangle"]], waveform,
                 function (v) { waveform = v; wave = []; });
    function terms(N) {
      var out = [];
      for (var n = 1; out.length < N && n < 200; n++) {
        if (waveform === "square" && n % 2) out.push([n, 4 / (Math.PI * n)]);
        else if (waveform === "sawtooth") out.push([n, 2 * (n % 2 ? 1 : -1) / (Math.PI * n)]);
        else if (waveform === "triangle" && n % 2) out.push([n, 8 * Math.pow(-1, (n - 1) / 2) / (Math.PI * Math.PI * n * n)]);
      }
      return out;
    }
    return finish(sim, function (g, W, H) {
      var N = Math.round(sim.p.harmonics), list = terms(N), R = Math.min(H * 0.32, W * 0.16), cx = W * 0.22, cy = H / 2;
      var t = sim.t * 1.4, x = cx, y = cy;
      g.clearRect(0, 0, W, H);
      list.forEach(function (term, i) {
        var r = R * term[1], nx = x + r * Math.cos(term[0] * t), ny = y - r * Math.sin(term[0] * t);
        g.strokeStyle = sim.sel === "circles" ? "#8fd6ff88" : "#8fd6ff33"; g.beginPath(); g.arc(x, y, Math.abs(r), 0, 7); g.stroke();
        g.strokeStyle = "#c8dbec"; g.beginPath(); g.moveTo(x, y); g.lineTo(nx, ny); g.stroke();
        x = nx; y = ny;
      });
      wave = [];
      for (var wi = 0; wi < 600; wi++) {
        var tt = t - wi * 0.012, yy = cy;
        list.forEach(function (term) { yy -= R * term[1] * Math.sin(term[0] * tt); });
        wave.push(yy);
      }
      var x0 = W * 0.44;
      g.strokeStyle = "#ffffff30"; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(x, y); g.lineTo(x0, wave[0]); g.stroke(); g.setLineDash([]);
      g.save(); g.shadowColor = "#ffc46b"; g.shadowBlur = sim.sel === "wave" ? 14 : 6;
      g.strokeStyle = "#ffc46b"; g.lineWidth = 2; g.beginPath();
      wave.forEach(function (wy, i) { var X = x0 + i * (W - x0 - 10) / 600; if (i) g.lineTo(X, wy); else g.moveTo(X, wy); });
      g.stroke(); g.restore();
      text(g, list.length + " harmonic" + (list.length === 1 ? "" : "s") + " of a " + waveform + " wave", 10, 18);
    }, "Add harmonics to see the sum approach a square, sawtooth or triangle wave.", {reset: function () { wave = []; }});
  }

  // -- spring (damped harmonic oscillator) -------------------------------------------------------
  function spring(body, spec, ctx) {
    var st = {x: 1, v: 0}, trace = [];
    var sim = setup(body, spec, ctx, [["mass", "Mass (kg)", 0.1, 10, 0.1, f2], ["stiffness", "Stiffness (N/m)", 0.5, 50, 0.5, f2],
                                      ["damping", "Damping", 0, 1, 0.01, f2]]);
    return finish(sim, function (g, W, H, dt) {
      for (var i = 0; i < 10; i++) {
        var h = dt / 10, a = -(sim.p.stiffness / sim.p.mass) * st.x - sim.p.damping * 2 * st.v;
        st.v += a * h; st.x += st.v * h;
      }
      if (dt) { trace.unshift(st.x); if (trace.length > 400) trace.pop(); }
      if (Math.abs(st.x) < 0.002 && Math.abs(st.v) < 0.002) { st = {x: 1, v: 0}; }
      g.clearRect(0, 0, W, H);
      var midY = H * 0.3, wall = 30, rest = W * 0.32, amp = W * 0.12, bx = rest + st.x * amp;
      g.fillStyle = "#2a333d"; g.fillRect(wall - 8, midY - 40, 8, 80);
      g.strokeStyle = "#9fb3c8"; g.lineWidth = 1.8; g.beginPath(); g.moveTo(wall, midY);
      var coils = 14;
      for (var c = 1; c < coils; c++) g.lineTo(wall + (bx - 28 - wall) * c / coils, midY + (c % 2 ? -12 : 12));
      g.lineTo(bx - 28, midY); g.stroke();
      g.fillStyle = sim.sel === "mass" ? "#8fd6ff" : "#ffc46b"; g.fillRect(bx - 28, midY - 22, 56, 44);
      var top = H * 0.58, hh = H * 0.34;
      g.strokeStyle = "#2a333d"; g.beginPath(); g.moveTo(10, top + hh / 2); g.lineTo(W - 10, top + hh / 2); g.stroke();
      g.strokeStyle = sim.sel === "trace" ? "#ffffff" : "#7cc4ff"; g.lineWidth = 2; g.beginPath();
      trace.forEach(function (x, i) { var X = 10 + i * (W - 20) / 400, Y = top + hh / 2 - x * hh / 2; if (i) g.lineTo(X, Y); else g.moveTo(X, Y); });
      g.stroke();
      text(g, "Period " + f2(2 * Math.PI * Math.sqrt(sim.p.mass / sim.p.stiffness)) + " s", 10, 18);
    }, "Change mass, stiffness and damping; the lower trace is position over time.", {reset: function () { st = {x: 1, v: 0}; trace = []; }});
  }

  // -- standing wave ---------------------------------------------------------------------------
  function wave(body, spec, ctx) {
    var sim = setup(body, spec, ctx, [["amplitude", "Amplitude", 0.1, 2, 0.05, f2], ["frequency", "Frequency", 0.1, 5, 0.05, f2],
                                      ["wavelength", "Wavelength", 0.3, 3, 0.05, f2]]);
    return finish(sim, function (g, W, H) {
      var A = sim.p.amplitude * H * 0.14, k = 2 * Math.PI / (sim.p.wavelength * W / 4), w = 2 * Math.PI * sim.p.frequency, t = sim.t, cy = H / 2;
      g.clearRect(0, 0, W, H);
      g.strokeStyle = "#2a333d"; g.beginPath(); g.moveTo(0, cy); g.lineTo(W, cy); g.stroke();
      [[1, "#7cc4ff66"], [-1, "#b39dff66"], [0, "#ffc46b"]].forEach(function (cfg) {
        g.strokeStyle = cfg[1]; g.lineWidth = cfg[0] === 0 ? 2.6 : 1.4; g.beginPath();
        for (var x = 0; x <= W; x += 3) {
          var y = cfg[0] === 0 ? 2 * A * Math.sin(k * x) * Math.cos(w * t) : A * Math.sin(k * x - cfg[0] * w * t);
          if (x) g.lineTo(x, cy - y); else g.moveTo(x, cy - y);
        }
        if ((cfg[0] !== 0 && sim.sel === "waves") || (cfg[0] === 0 && sim.sel === "standing")) { g.lineWidth += 1.2; }
        g.stroke();
      });
      g.fillStyle = "#ffffff";
      for (var n = 0; n * Math.PI / k <= W; n++) { g.beginPath(); g.arc(n * Math.PI / k, cy, 3, 0, 7); g.fill(); }
      text(g, "Nodes (white) stay still; blue and violet waves travel in opposite directions", 10, 18);
    }, "Two equal waves travelling in opposite directions add up to a standing wave.");
  }

  AV.renderers.sim = function (body, spec, ctx) {
    var make = {double_slit: doubleSlit, pendulum: pendulum, projectile: projectile, vectorscope: vectorscope,
                harmonics: harmonics, spring: spring, wave: wave}[spec.sim];
    return make(body, spec, ctx);
  };
  AV.SIM_PARTS = PARTS;
})();
