/* The lab runtime (Arnold's own): everything an interactive simulation shares. A lab is two things:
 *
 *   its entry in the catalogue (arnold/visual/lab_catalog.py, embedded here as ARNOLD_LABS): names in both
 *   languages, controls with their limits, presets, live figures, parts, notes, the model in TeX and the
 *   same model in Python; and
 *   its engine, AV.lab(id, function (L) { ... return {step(dt), draw(), ...}; }), written in this page.
 *
 * A visual only names a lab and sets its controls, inside the catalogue's limits. ``L`` gives an engine its
 * canvas, its parameters (L.p), pointer handling, a plane with axes, a pen, figures and labels:
 *   step(dt)      advance the model (not called while paused)      draw()        paint one frame
 *   change(id, v) a control moved                                  reset()       back to the start
 *   resize()      the size changed                                 focus(id, u)  a part was chosen (u: by hand, not by the voice)
 *   dispose()     free what it holds                               busy()        true: keep painting while paused
 * Nothing is painted while nothing changes. */
(function () {
  "use strict";
  var AV = window.AV, CAT = Object.create(null);
  (window.ARNOLD_LABS || []).forEach(function (d) { CAT[d.id] = d; });
  AV.labs = Object.create(null);
  AV.lab = function (id, make) { AV.labs[id] = make; };
  AV.labDef = function (id) { return CAT[id] || null; };

  // -- a pen: the drawing vocabulary every 2D lab uses ---------------------------------------------------
  AV.pen = function (g) {
    var P = {
      /* A polyline from a flat list x0, y0, x1, y1, ... ; NaN lifts the pen. */
      line: function (a, color, width, o) {
        o = o || {};
        var n = o.n != null ? o.n : a.length, up = true;
        if (n < 4) return P;
        g.beginPath();
        for (var i = o.from || 0; i < n; i += 2) {
          var x = a[i], y = a[i + 1];
          if (!(x === x && y === y)) { up = true; continue; }
          if (up) { g.moveTo(x, y); up = false; } else g.lineTo(x, y);
        }
        if (o.close) g.closePath();
        if (o.fill) { g.fillStyle = o.fill; g.fill(); }
        if (color) P.ink(color, width, o);
        return P;
      },
      /* Stroke the current path; glow adds two soft passes under it. */
      ink: function (color, width, o) {
        o = o || {};
        g.lineCap = o.cap || "round"; g.lineJoin = "round";
        g.setLineDash(o.dash || []);
        g.strokeStyle = color;
        var a = g.globalAlpha, base = o.alpha == null ? 1 : o.alpha;
        if (o.glow) {
          g.globalAlpha = a * base * 0.07; g.lineWidth = width * 7; g.stroke();
          g.globalAlpha = a * base * 0.16; g.lineWidth = width * 3.4; g.stroke();
        }
        g.globalAlpha = a * base; g.lineWidth = width; g.stroke();
        g.globalAlpha = a;
        if (o.dash) g.setLineDash([]);
        return P;
      },
      seg: function (x0, y0, x1, y1, color, width, o) { g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); return P.ink(color, width, o); },
      ring: function (x, y, r, color, width, o) { if (r > 0) { g.beginPath(); g.arc(x, y, r, 0, 7); P.ink(color, width, o); } return P; },
      dot: function (x, y, r, color, o) {
        o = o || {};
        if (o.glow) {
          var h = r * (o.glow === true ? 4 : o.glow), q = g.createRadialGradient(x, y, 0, x, y, h);
          q.addColorStop(0, AV.rgba(color, 0.42)); q.addColorStop(0.35, AV.rgba(color, 0.12)); q.addColorStop(1, AV.rgba(color, 0));
          g.fillStyle = q; g.beginPath(); g.arc(x, y, h, 0, 7); g.fill();
        }
        if (o.ring) { g.fillStyle = AV.INK.bg; g.beginPath(); g.arc(x, y, r + 2, 0, 7); g.fill(); }
        g.fillStyle = color; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
        return P;
      },
      /* A point the user can drag: a filled dot in a soft ring, larger while held. */
      grip: function (x, y, color, held) {
        g.fillStyle = AV.rgba(color, held ? 0.3 : 0.16); g.beginPath(); g.arc(x, y, held ? 17 : 13, 0, 7); g.fill();
        return P.dot(x, y, 6, color, {ring: true});
      },
      arrow: function (x0, y0, x1, y1, color, width, o) {
        o = o || {};
        var dx = x1 - x0, dy = y1 - y0, l = Math.hypot(dx, dy);
        if (l < 0.5) return P;
        var h = Math.min(o.head || 5 + width * 2.6, l * 0.6), ux = dx / l, uy = dy / l, bx = x1 - ux * h, by = y1 - uy * h, w = h * 0.46;
        P.seg(x0, y0, bx + ux * 1, by + uy * 1, color, width, {cap: "butt", glow: o.glow, alpha: o.alpha});
        var a = g.globalAlpha; if (o.alpha != null) g.globalAlpha = a * o.alpha;
        g.fillStyle = color; g.beginPath(); g.moveTo(x1, y1); g.lineTo(bx - uy * w, by + ux * w); g.lineTo(bx + uy * w, by - ux * w); g.closePath(); g.fill();
        g.globalAlpha = a;
        return P;
      },
      text: function (s, x, y, o) {
        o = o || {};
        g.font = (o.weight || 400) + " " + (o.size || 12) + "px " + (o.mono ? AV.MONO : AV.FONT);
        g.textAlign = o.align || "left"; g.textBaseline = o.base || "alphabetic";
        if (o.halo !== false) { g.lineJoin = "round"; g.lineWidth = 3.5; g.strokeStyle = "rgba(6,8,11,.86)"; g.strokeText(s, x, y); }
        g.fillStyle = o.color || AV.INK.soft;
        g.fillText(s, x, y);
        return P;
      },
      /* Text in a quiet chip, for a value that sits on busy drawing. */
      chip: function (s, x, y, o) {
        o = o || {};
        var size = o.size || 12.5, w = AV.textWidth(s, size, 500) + 18, h = size + 13, ax = o.align === "left" ? 0 : o.align === "right" ? 1 : 0.5;
        var X = x - w * ax, Y = y - h / 2;
        g.beginPath(); g.roundRect(X, Y, w, h, h / 2); g.fillStyle = "rgba(14,19,25,.88)"; g.fill();
        g.strokeStyle = o.edge || "#2b3641"; g.lineWidth = 1; g.stroke();
        return P.text(s, X + w / 2, y + 0.5, {size: size, weight: 500, align: "center", base: "middle", color: o.color || AV.INK.text, halo: false});
      }
    };
    return P;
  };
  AV.nice = function (raw) {
    var m = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / m;
    return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * m;
  };
  function tick(v, step) {
    var d = Math.max(0, Math.min(6, -Math.floor(Math.log10(step) + 1e-9)));
    var s = Math.abs(v) >= 1e5 || (step < 1e-5) ? v.toExponential(1) : v.toFixed(d);
    return s.replace(/^-/, "\u2212");
  }

  /* A plane with maths coordinates over the lab's canvas: it keeps ``x`` and ``y`` ranges in view, turns
     points into pixels and back, and draws its own grid. The user pans it by dragging and zooms with the wheel. */
  function plane(L, o) {
    var home = {x: o.x.slice(), y: o.y.slice()}, pad = o.pad || [0, 0, 0, 0], V = {x: o.x.slice(), y: o.y.slice(), moved: false};
    V.fit = function () {
      var w = Math.max(10, L.w - pad[1] - pad[3]), h = Math.max(10, L.h - pad[0] - pad[2]), dx = V.x[1] - V.x[0], dy = V.y[1] - V.y[0];
      V.kx = w / dx; V.ky = h / dy;
      if (o.equal !== false) { V.kx = V.ky = Math.min(V.kx, V.ky); }
      V.ox = pad[3] + w / 2 - V.kx * (V.x[0] + V.x[1]) / 2;
      V.oy = pad[0] + h / 2 + V.ky * (V.y[0] + V.y[1]) / 2;
      V.box = {l: pad[3], t: pad[0], r: L.w - pad[1], b: L.h - pad[2]};
      V.left = V.ix(V.box.l); V.right = V.ix(V.box.r); V.top = V.iy(V.box.t); V.bottom = V.iy(V.box.b);
      return V;
    };
    V.X = function (x) { return V.ox + x * V.kx; };
    V.Y = function (y) { return V.oy - y * V.ky; };
    V.ix = function (px) { return (px - V.ox) / V.kx; };
    V.iy = function (py) { return (V.oy - py) / V.ky; };
    V.home = function () { V.x = home.x.slice(); V.y = home.y.slice(); V.moved = false; V.fit(); L.dirty = true; };
    V.set = function (x, y) { home = {x: x.slice(), y: y.slice()}; V.home(); };
    V.grid = function (g, q) {
      q = q || {};
      var b = V.box, gap = q.gap || 84, sx = AV.nice(gap / V.kx), sy = o.equal !== false ? sx : AV.nice((q.gapY || 62) / V.ky), i, v, p;
      g.save();
      g.beginPath(); g.rect(b.l, b.t, b.r - b.l, b.b - b.t); g.clip();
      g.lineWidth = 1; g.strokeStyle = q.color || AV.INK.grid; g.setLineDash([]);
      g.beginPath();
      for (i = Math.ceil(V.left / sx); i * sx <= V.right; i++) { p = Math.round(V.X(i * sx)) + 0.5; g.moveTo(p, b.t); g.lineTo(p, b.b); }
      for (i = Math.ceil(V.bottom / sy); i * sy <= V.top; i++) { p = Math.round(V.Y(i * sy)) + 0.5; g.moveTo(b.l, p); g.lineTo(b.r, p); }
      g.stroke();
      var ax = Math.round(V.X(0)) + 0.5, ay = Math.round(V.Y(0)) + 0.5;
      if (q.axes !== false) {
        g.strokeStyle = AV.INK.axis; g.beginPath();
        if (ax > b.l && ax < b.r) { g.moveTo(ax, b.t); g.lineTo(ax, b.b); }
        if (ay > b.t && ay < b.b) { g.moveTo(b.l, ay); g.lineTo(b.r, ay); }
        g.stroke();
      }
      g.restore();
      if (q.numbers === false) return V;
      g.font = "11px " + AV.FONT; g.fillStyle = AV.INK.dim; g.textBaseline = "top"; g.textAlign = "center";
      var ty = AV.clamp(ay + 5, b.t + 2, b.b - 15), tx = AV.clamp(ax - 6, b.l + 26, b.r - 4);
      var fx = q.x || tick, fy = q.y || tick;
      for (i = Math.ceil(V.left / sx); i * sx <= V.right; i++) {
        v = i * sx; p = V.X(v);
        if (i && p > b.l + 12 && p < b.r - 12) g.fillText(fx(v, sx), p, ty);
      }
      g.textAlign = "right"; g.textBaseline = "middle";
      for (i = Math.ceil(V.bottom / sy); i * sy <= V.top; i++) {
        v = i * sy; p = V.Y(v);
        if (i && p > b.t + 8 && p < b.b - 10) g.fillText(fy(v, sy), tx, p);
      }
      return V;
    };
    V.pan = function (dx, dy) {
      var ax = dx / V.kx, ay = dy / V.ky;
      V.x = [V.x[0] - ax, V.x[1] - ax]; V.y = [V.y[0] + ay, V.y[1] + ay]; V.moved = true; V.fit(); L.dirty = true;
    };
    V.zoom = function (f, px, py) {
      var cx = V.ix(px), cy = V.iy(py), span = (V.x[1] - V.x[0]) * f, most = (home.x[1] - home.x[0]) * (o.far || 40), least = (home.x[1] - home.x[0]) / (o.near || 400);
      if (span > most || span < least) return;
      V.x = [cx + (V.x[0] - cx) * f, cx + (V.x[1] - cx) * f]; V.y = [cy + (V.y[0] - cy) * f, cy + (V.y[1] - cy) * f]; V.moved = true; V.fit(); L.dirty = true;
    };
    V.fit();
    return V;
  }

  function settle(def, given) {
    var p = {};
    def.controls.forEach(function (c) { if (c.t !== "button") p[c.id] = c.value; });
    function put(set) {
      Object.keys(set || {}).forEach(function (k) {
        var c = def.controls.filter(function (x) { return x.id === k && x.t !== "button"; })[0], v = set[k];
        if (!c) return;
        if (c.t === "slider" && typeof v === "number") p[k] = AV.clamp(v, c.min, c.max);
        else if (c.t === "toggle" && typeof v === "boolean") p[k] = v;
        else if (c.t === "select" || c.t === "seg") { if (c.options.some(function (o) { return o[0] === v; })) p[k] = v; }
        else if (c.t === "formula" && typeof v === "string") { try { AV.expr.compile(v, c.vars); p[k] = v; } catch (e) { /* the default stays */ } }
      });
    }
    var pre = (def.presets || []).filter(function (x) { return x.id === given.preset; })[0];
    if (pre) put(pre.set);
    put(given.params);
    return p;
  }

  /* Run one lab in ``body``. ``def`` is its catalogue entry (or one made from a visual's own data). */
  AV.runLab = function (body, ctx, def, make, given) {
    given = given || {};
    var lang = given.lang || "en", T = function (s) { return AV.tr(s, lang); };
    var view = AV.el("div", "av-view");
    body.appendChild(view);
    var engine = null, dock = null, inputs = {}, figs = null, waiting = {}, flushed = 0, pens = null, sel = null, stage = null, dead = false;
    var L = {
      def: def, lang: lang, t: T, view: view, body: body, p: settle(def, given), w: 0, h: 0, time: 0, dirty: true, playing: !AV.quiet() && !def.still,
      compact: false, preset: given.preset || null, seed: 7,
      rnd: AV.random(7),
      get sel() { return sel; },
      /* The 2D canvas (made on first use), sized before every frame; drawing is in CSS pixels. */
      canvas: function () {
        if (!L.c) { L.c = AV.canvas(view); L.g = L.c.getContext("2d"); L.pen = AV.pen(L.g); }
        return L.g;
      },
      clear: function () {
        var g = L.canvas();
        g.setTransform(L.c.dpr, 0, 0, L.c.dpr, 0, 0);
        g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
        g.clearRect(0, 0, L.w, L.h);
        return g;
      },
      /* A WebGL 2 surface on a canvas of its own under the 2D one; null where there is no graphics card. */
      gl: function (opts) {
        if (!AV.webgl()) return null;
        var c = AV.canvas(view);
        view.insertBefore(c, view.firstChild);
        L.glc = c;
        var X = AV.gl(c, opts);
        if (!X) { view.removeChild(c); L.glc = null; return null; }
        L.glx = X;
        return X;
      },
      three: function (opts) { stage = L.stage = AV.stage3(view, opts); return stage; },
      plane: function (o) { L.v = plane(L, o); L.v.free = o.pan !== false; return L.v; },
      stat: function (id, text) { waiting[id] = text; },
      legend: function (rows) { AV.legend(body, rows.map(function (r) { return [r[0], T(r[1]), r[2]]; })); },
      /* Move a control from the engine (a dragged point, a preset): the lab sees it like a user's change. */
      set: function (id, v, silent) {
        L.p[id] = v;
        var c = inputs[id];
        if (c) { if (c.kind === "slider") { c.el.value = v; c.el.refresh(); } else c.el.set(v); }
        L.dirty = true;
        if (!silent && engine && engine.change) engine.change(id, v);
      },
      /* A slider whose end depends on another control. */
      limit: function (id, max) { var c = inputs[id]; if (c && c.kind === "slider") c.el.limit(max); if (L.p[id] > max) L.p[id] = max; },
      show: function (id, on) { var c = inputs[id]; if (c && c.el.field) c.el.field.hidden = !on; },
      play: function (on) { if (def.still) return; L.playing = on; if (L.pb) L.pb.set(on); L.dirty = true; },
      tip: function (s) { tip.textContent = s ? T(s) : ""; tip.style.opacity = s ? 1 : 0; },
      choose: function (id) { ctx.select(id); },
      /* Drag points: [{id, at: () => [px, py], to: (px, py) => {}, r}]. */
      grips: [], held: null, near: null
    };
    var tip = AV.el("div", "av-tip");
    body.appendChild(tip);

    function size() {
      L.w = view.clientWidth; L.h = view.clientHeight;
      L.compact = L.w < 520 || L.h < 300;
      if (L.v) L.v.fit();
      L.dirty = true;
    }

    // -- controls ---------------------------------------------------------------------------------
    var shown = def.controls.filter(function (c) { return !c.hidden; });
    if (shown.length || (def.presets || []).length || (def.stats || []).length) {
      dock = AV.dock(body, {label: T("Controls~Controles"), more: T("more~mais"), less: T("Fewer~Menos"),
        wide: def.wide || (shown.length <= 2 && !(def.stats || []).length && !(def.presets || []).length)});      // a slider or two stand under the picture, not in a column that takes a quarter of its width
      if ((def.stats || []).length) { figs = AV.figures(null, def.stats.map(function (s) { return [s[0], T(s[1])]; })); dock.before(figs.el); }
      if ((def.presets || []).length) {
        var ps = AV.select(dock.grid, {label: T(def.preset_label || "Preset~Exemplo"), again: true, placeholder: T("Custom~Personalizado"),
          options: def.presets.map(function (x) { return [x.id, T(x.label)]; }), value: L.preset || (given.params && Object.keys(given.params).length ? null : def.presets[0].id),
          onChange: function (id) { taken(); apply(id); }});
        inputs.preset = {kind: "select", el: ps};
      }
      shown.forEach(function (c) { inputs[c.id] = control(c); });
      if (!shown.length && !(def.presets || []).length) dock.set(false, true);
      dock.fit();
    }
    /* The user set something: it is theirs now, and a tour no longer moves it. */
    function taken() { if (moving) { moving.stop(); moving = null; } if (ctx.mine) ctx.mine(); }
    function changed(id, v) {
      taken();
      L.p[id] = v; L.dirty = true;
      if (engine && engine.change) engine.change(id, v);
    }
    function control(c) {
      var label = T(c.label);
      if (c.t === "slider") {
        return {kind: "slider", el: AV.slider(dock.grid, {label: label, min: c.min, max: c.max, step: c.step, value: L.p[c.id], unit: T(c.unit || ""),
          fmt: function (v) { return AV.fixed(v, c.digits != null ? c.digits : Math.max(0, Math.min(4, Math.ceil(-Math.log10(c.step) - 1e-9)))); },
          onInput: function (v) { changed(c.id, v); }})};
      }
      if (c.t === "select") return {kind: "select", el: AV.select(dock.grid, {label: label, value: L.p[c.id], options: c.options.map(function (o) { return [o[0], T(o[1])]; }), onChange: function (v) { changed(c.id, v); }})};
      if (c.t === "seg") return {kind: "seg", el: AV.segmented(dock.grid, c.options.map(function (o) { return [o[0], T(o[1])]; }), L.p[c.id], function (v) { changed(c.id, v); }, label || undefined)};
      if (c.t === "toggle") return {kind: "toggle", el: AV.toggle(dock.grid, {label: label, value: L.p[c.id], onChange: function (v) { changed(c.id, v); }})};
      if (c.t === "formula") return {kind: "formula", el: AV.formula(dock.grid, {label: label, vars: c.vars, value: L.p[c.id], onChange: function (v) { changed(c.id, v); }})};
      return {kind: "button", el: AV.button(dock.grid, {label: label, icon: c.icon, onClick: function () { L.dirty = true; if (engine && engine.press) engine.press(c.id); }})};
    }
    var moving = null;
    /* What is on screen now, as a still that fades over the next state: a change of scene without a cut. */
    function still() {
      if (dead || AV.quiet() || !ctx.shown() || L.w < 2 || L.h < 2) return;
      var c = AV.el("canvas", "av-still"), dpr = Math.min(1.5, window.devicePixelRatio || 1), q, box = view.getBoundingClientRect(), kx = L.w / (box.width || 1), now = performance.now() / 1000;
      c.width = Math.round(L.w * dpr); c.height = Math.round(L.h * dpr);
      q = c.getContext("2d");
      q.scale(dpr, dpr);
      try {
        // a WebGL surface can only be read in the same task that painted it
        if (stage) stage.tick(0, now); else if (L.glx && engine.draw) engine.draw(0, now);
        Array.prototype.forEach.call(view.querySelectorAll("canvas"), function (x) {
          var r = x.getBoundingClientRect();
          if (!x.classList.contains("av-still") && x.width && r.width) q.drawImage(x, (r.left - box.left) * kx, (r.top - box.top) * kx, r.width * kx, r.height * kx);
        });
      } catch (e) { return; }
      view.appendChild(c);
      var fade = c.animate([{opacity: 1}, {opacity: 0}], {duration: 520, easing: "cubic-bezier(.4,0,.3,1)", fill: "forwards"});
      fade.onfinish = fade.oncancel = function () { if (c.parentNode) c.parentNode.removeChild(c); };
    }
    /* Controls travel to new values as if a hand moved them: numbers glide, choices switch. */
    function travel(goal, ms) {
      if (moving) moving.stop();
      var from = {}, nums = [];
      Object.keys(goal).forEach(function (k) {
        if (goal[k] === L.p[k]) return;
        if (typeof goal[k] === "number") { from[k] = L.p[k]; nums.push(k); } else L.set(k, goal[k]);
      });
      if (!nums.length) { moving = null; return; }
      var ctl = {};
      def.controls.forEach(function (c) { ctl[c.id] = c; });
      moving = AV.tween(ms, function (t) {
        if (dead) return;
        nums.forEach(function (k) {
          var c = ctl[k], v = AV.lerp(from[k], goal[k], t);
          v = t >= 1 ? goal[k] : +(c.min + Math.round((v - c.min) / c.step) * c.step).toFixed(8);
          if (v !== L.p[k]) L.set(k, v);
        });
      }, function () { moving = null; }, AV.ease.inOut);
    }
    /* A preset moves its sliders to their new places, then tells the engine. */
    function apply(id, then) {
      var pre = def.presets.filter(function (x) { return x.id === id; })[0];
      if (!pre) return;
      if (moving) moving.stop();
      L.preset = id;
      var from = Object.assign({}, L.p), goal = settle(def, {preset: id});
      if (!pre.glide) still();
      Object.keys(goal).forEach(function (k) { if (typeof goal[k] !== "number") L.set(k, goal[k], true); });
      if (engine.change && !pre.glide) { Object.keys(goal).forEach(function (k) { L.p[k] = goal[k]; }); engine.change("preset", id); }
      moving = AV.tween(pre.glide ? 700 : 320, function (t) {
        if (dead) return;
        Object.keys(goal).forEach(function (k) {
          if (typeof goal[k] !== "number") return;
          var v = AV.lerp(from[k], goal[k], t), c = inputs[k];
          if (pre.glide) L.p[k] = t >= 1 ? goal[k] : v;
          if (c) { c.el.value = v; c.el.refresh(); }
        });
        L.dirty = true;
        if (pre.glide && engine.change) engine.change("preset", id);
      }, function () { moving = null; if (then && !dead) then(); }, AV.ease.inOut);
    }
    /* The next part of a tour, or a new version of the same visual: go to this preset and these settings from wherever
       the lab is now, without starting over. */
    function tune(to) {
      var pre = to.preset || null, params = to.params || {}, some = Object.keys(params).length > 0;
      if (pre && pre !== L.preset) {
        if (inputs.preset) inputs.preset.el.set(pre);
        apply(pre, some ? function () { travel(only(params), 900); } : null);
      } else travel(some ? only(params) : settle(def, {preset: pre}), 900);
      function only(q) { var all = settle(def, {preset: pre, params: q}), out = {}; Object.keys(q).forEach(function (k) { if (k in all) out[k] = all[k]; }); return out; }
    }

    // -- pointer ------------------------------------------------------------------------------------
    function at(e) { var r = view.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
    function nearest(x, y) {
      var best = null, d = 26;
      L.grips.forEach(function (q) { var a = q.at(); if (!a) return; var r = Math.hypot(a[0] - x, a[1] - y); if (r < Math.max(d, q.r || 0) && (!best || r < best.d)) best = {q: q, d: r}; });
      return best && best.q;
    }
    var drag = null;
    function listen() {
      view.addEventListener("pointerdown", function (e) {
        if (stage && !engine.down) return;
        var q = at(e), hit = nearest(q[0], q[1]);
        tip.style.opacity = 0;
        drag = {x: q[0], y: q[1], pan: false};
        if (hit) { L.held = hit; view.style.cursor = "grabbing"; if (hit.id) ctx.select(hit.id); }
        else if (engine.down && engine.down(q[0], q[1], e)) drag.mine = true;
        else if (L.v && L.v.free) { drag.pan = true; view.style.cursor = "grabbing"; }
        else return;
        try { view.setPointerCapture(e.pointerId); } catch (err) { /* synthetic events have no pointer */ }
        L.dirty = true;
        e.preventDefault();
      });
      view.addEventListener("pointermove", function (e) {
        var q = at(e);
        if (L.held) { L.held.to(q[0], q[1]); L.dirty = true; return; }
        if (drag && drag.pan) { L.v.pan(q[0] - drag.x, q[1] - drag.y); drag.x = q[0]; drag.y = q[1]; return; }
        if (drag && drag.mine) { if (engine.move) engine.move(q[0], q[1], e); L.dirty = true; return; }
        var n = nearest(q[0], q[1]);
        if (n !== L.near) { L.near = n; L.dirty = true; }
        if (!stage) view.style.cursor = n ? "grab" : engine.cursor ? engine.cursor(q[0], q[1]) : "";
        if (engine.hover) { engine.hover(q[0], q[1]); }
      });
      function end(e) {
        var q = at(e);
        if (drag && drag.mine && engine.up) engine.up(q[0], q[1], e);
        if (L.held && L.held.end) L.held.end();
        L.held = null; drag = null; view.style.cursor = "";
        L.dirty = true;
      }
      view.addEventListener("pointerup", end);
      view.addEventListener("pointercancel", end);
      view.addEventListener("pointerleave", function () { if (L.near) { L.near = null; L.dirty = true; } if (engine.hover && !drag) engine.hover(null, null); });
      view.addEventListener("wheel", function (e) {
        var q = at(e);
        if (engine.wheel && engine.wheel(e.deltaY, q[0], q[1], e)) { e.preventDefault(); L.dirty = true; return; }
        if (L.v && L.v.free && !stage) { e.preventDefault(); L.v.zoom(Math.exp(AV.clamp(e.deltaY, -120, 120) * 0.0016), q[0], q[1]); }
      }, {passive: false});
      view.addEventListener("dblclick", function (e) { if (L.v && L.v.free && !nearest.apply(null, at(e))) L.v.home(); });
    }

    // -- life ----------------------------------------------------------------------------------------
    function flush(now) {
      if (!figs || now - flushed < 0.08) return;
      flushed = now;
      Object.keys(waiting).forEach(function (k) { figs.set(k, waiting[k]); });
      waiting = {};
    }
    size();
    if (!def.still) {
      L.pb = AV.playButton(body, function (on) { L.playing = on; L.dirty = true; });
      if (!L.playing) L.pb.set(false);
    }
    engine = make(L) || {};
    if (def.legend) L.legend(def.legend);
    if (def.tip) L.tip(def.tip);
    listen();
    size();
    if (engine.resize) engine.resize();
    var warm = Math.round((def.warm || 0) * 60);
    for (var i = 0; i < warm && engine.step; i++) { L.time += 1 / 60; engine.step(1 / 60); }
    var loop = AV.loop(function (dt, now) {
      if (dead || !ctx.shown()) return;
      var run = L.playing && dt > 0;
      if (!run && !L.dirty && !(engine.busy && engine.busy()) && !(stage && stage.moving())) { flush(now); return; }
      L.dirty = false;
      if (L.c) L.c.fit();
      if (L.glc) L.glc.fit();
      if (run) { L.time += dt; if (engine.step) engine.step(dt); }
      if (engine.draw) engine.draw(dt, now);
      if (stage) stage.tick(dt, now);
      flush(now);
    });
    var parts = (def.parts || []).map(function (q) { return {id: q[0], label: T(q[1]), detail: T(q[2])}; });
    var inst = {
      items: parts, lab: L,
      hint: T(def.hint || "Move the controls and watch what changes.~Mova os controles e veja o que muda."),
      ready: Promise.resolve(engine.ready),
      about: {lang: lang, how: (def.how || []).map(T), look: (def.look || []).map(T), tex: def.tex || []},
      get code() {
        var out = [];
        if (def.code) {
          out.push({name: "Python", lang: "python", lines: def.code.map(function (l) {
            return l.replace(/\{\{(\w+)\}\}/g, function (m, k) { return typeof L.p[k] === "number" ? String(+L.p[k].toFixed(4)) : L.p[k] == null ? m : String(L.p[k]); });
          }), note: T("The same model in Python, with the values you have set.~O mesmo modelo em Python, com os valores que você ajustou.")});
        }
        out.push({name: "JavaScript", lang: "javascript", lines: AV.sourceOf(given.source || make), note: T("The engine that is running now.~O motor que está rodando agora.")});
        return out;
      },
      resize: function () { size(); if (engine.resize) engine.resize(); if (stage) stage.resize(); },
      focus: function (id, user) { sel = id; L.dirty = true; if (engine.focus) engine.focus(id, user); },      // user false: Arnold's voice has just named it
      tune: tune,
      /* Another version of this visual (an edit): true when it is the same lab, which then goes there by itself. */
      update: function (spec, asked) {
        if (spec.lab !== def.id || (spec.lang || "en") !== lang) return false;
        if (asked) return true;
        given = {params: spec.params, preset: spec.preset, lang: lang, source: given.source};
        if (spec.preset && spec.preset !== L.preset) tune(spec);
        else travel(settle(def, given), 700);
        if (inputs.preset && spec.params && Object.keys(spec.params).length) inputs.preset.el.set(null);
        return true;
      },
      reset: function () {
        sel = null; L.time = 0; L.rnd = AV.random(L.seed);
        var fresh = settle(def, given);
        Object.keys(fresh).forEach(function (k) { L.set(k, fresh[k], true); });
        if (inputs.preset && !(given.params && Object.keys(given.params).length)) inputs.preset.el.set(given.preset || def.presets[0].id);
        if (L.v) L.v.home();
        if (engine.reset) engine.reset();
        L.dirty = true;
      },
      figure: function (id) { return waiting[id] != null ? waiting[id] : figs ? figs.get(id) : null; },
      snapshot: function () {
        var values = {};
        Object.keys(L.p).forEach(function (k) { values[k] = L.p[k]; });
        return {lab: def.id, values: values, playing: L.playing, figures: figs ? def.stats.reduce(function (o, s) { o[T(s[1])] = inst.figure(s[0]); return o; }, {}) : {}};
      },
      dispose: function () {
        dead = true;
        loop.stop();
        try { if (engine.dispose) engine.dispose(); } catch (e) { /* going away */ }
        if (stage) stage.dispose();
        if (L.glx) L.glx.dispose();
      }
    };
    return inst;
  };

  AV.semantics.lab = function (spec) {
    var def = AV.labDef(spec.lab);
    if (!def || !AV.labs[spec.lab]) AV.fail("lab", "is not one this page has");
    if (spec.preset && !(def.presets || []).some(function (p) { return p.id === spec.preset; })) AV.fail("lab", "has no such preset");
    Object.keys(spec.params || {}).forEach(function (k) {
      var c = def.controls.filter(function (x) { return x.id === k && x.t !== "button"; })[0], v = spec.params[k];
      if (!c) AV.fail("lab", "has no control " + k);
      if (c.t === "slider" && !(typeof v === "number" && v >= c.min && v <= c.max)) AV.fail(k, "is out of range");
      if (c.t === "toggle" && typeof v !== "boolean") AV.fail(k, "must be true or false");
      if ((c.t === "select" || c.t === "seg") && !c.options.some(function (o) { return o[0] === v; })) AV.fail(k, "is not one of its choices");
      if (c.t === "formula") { if (typeof v !== "string") AV.fail(k, "must be a formula"); AV.expr.compile(v, c.vars); }
    });
  };
  AV.renderers.lab = function (body, spec, ctx) {
    var def = AV.labDef(spec.lab);
    return AV.runLab(body, ctx, def, AV.labs[spec.lab], {params: spec.params, preset: spec.preset, lang: spec.lang});
  };
})();
