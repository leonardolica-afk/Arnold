/* Geography: a 3D globe (orthographic, drag to turn, scroll to zoom) and a 2D world map
 * (Natural Earth projection, drag to pan, scroll to zoom), with highlighted countries, values
 * (choropleth), markers and great-circle arcs. Country shapes: Natural Earth via world-atlas,
 * bundled in the page (no network). Drawn with d3-geo on a 2D canvas, so no WebGL is needed. */
(function () {
  "use strict";
  var AV = window.AV;
  var GEO = null;

  function geo() {
    if (GEO) return GEO;
    var src = window.ARNOLD_GEO;
    function decode(topo) {
      var fc = topojson.feature(topo, topo.objects.countries), byId = {}, land = null;
      fc.features.forEach(function (f) { if (f.id != null) byId[String(f.id)] = f; });
      return {fc: fc, byId: byId, borders: topojson.mesh(topo, topo.objects.countries, function (a, b) { return a !== b; }),
              coast: topojson.mesh(topo, topo.objects.countries, function (a, b) { return a === b; }),
              /* the land as one shape (made on first use): filling it projects each coast once instead of
                 every country's outline, 12 ms instead of 45 a moving frame (real window, measured) */
              land: function () { return land || (land = topojson.merge(topo, topo.objects.countries.geometries)); }};
    }
    GEO = {hi: decode(src.c50), lo: decode(src.c110)};
    return GEO;
  }

  function common(spec) {
    var g = geo(), values = (spec.countries || []).filter(function (c) { return typeof c.value === "number"; });
    var lo = Infinity, hi = -Infinity;
    values.forEach(function (c) { lo = Math.min(lo, c.value); hi = Math.max(hi, c.value); });
    // A value per country is a magnitude: the shared one-hue ramp (from its second step, which stands
    // out from the unlit land), never a multi-hue scale that reads as two kinds of thing.
    var scale = values.length ? d3.scaleSequential(d3.interpolateRgbBasis(AV.RAMP.slice(1)))
      .domain([lo, hi === lo ? lo + 1 : hi]) : null;
    var items = [];
    (spec.countries || []).forEach(function (c) {
      items.push({id: "country-" + c.id, label: c.label, geoId: c.id,
                  detail: (typeof c.value === "number" ? AV.fmt(c.value) + (spec.unit ? " " + spec.unit : "") + (c.detail ? " · " : "") : "") + (c.detail || "")});
    });
    (spec.markers || []).forEach(function (m, i) {
      items.push({id: "marker-" + i, label: m.label, lonlat: [m.lon, m.lat],
                  detail: (m.detail || "") + (m.detail ? " · " : "") + AV.fmt(Math.abs(m.lat), 1) + "°" + (m.lat >= 0 ? "N" : "S") +
                          " " + AV.fmt(Math.abs(m.lon), 1) + "°" + (m.lon >= 0 ? "E" : "W")});
    });
    function feature(id, hiRes) { return (hiRes ? g.hi : g.lo).byId[id] || g.hi.byId[id]; }
    function focusTarget() {
      var feats = (spec.countries || []).map(function (c) { return feature(c.id, true); }).filter(Boolean);
      var pts = (spec.markers || []).map(function (m) { return [m.lon, m.lat]; });
      (spec.arcs || []).forEach(function (a) { pts.push([a.from_lon, a.from_lat], [a.to_lon, a.to_lat]); });
      var fc = {type: "FeatureCollection", features: feats.concat(pts.map(function (p) {
        return {type: "Feature", geometry: {type: "Point", coordinates: p}}; }))};
      return fc.features.length ? fc : null;
    }
    var middles = Object.create(null);                    // the middle of each country: asked for in every frame
    function middle(id) { if (!(id in middles)) { var f = feature(id, false); middles[id] = f ? d3.geoCentroid(f) : null; } return middles[id]; }
    return {g: g, scale: scale, items: items, feature: feature, middle: middle, focusTarget: focusTarget, lo: lo, hi: hi};
  }

  /* The Earth itself on the graphics card, on a canvas under the 2D one that carries places, arcs and names; null without one. */
  function under(body, spec, c) {
    if (!AV.webgl()) return null;
    var canvas = AV.canvas(body), E = AV.earth(canvas, c.g), key = "", blend = 0, was = 0;
    if (!E) { body.removeChild(canvas); return null; }
    (spec.countries || []).forEach(function (cc) { E.need(cc.id, c.feature(cc.id, true)); });
    if (E.detailed) blend = 1;
    return {
      /* Detailed outlines come in the pauses, a little per frame; ``still``: nothing is moving. True while they fade in. */
      tick: function (still, now) {
        if (still && !E.detailed) E.work(4);
        if (!E.detailed || blend >= 1) { was = now; return false; }
        blend = AV.quiet() ? 1 : Math.min(1, blend + Math.min(0.05, (now - was) / 1000) / 0.6); was = now;
        return true;
      },
      draw: function (o, sel) {
        canvas.fit();
        var k = [o.r, o.mid, o.rot, canvas.width, canvas.height, sel, blend, o.show].join();
        if (k === key) return;
        key = k;
        var chosen = null, fills = [];
        (spec.countries || []).forEach(function (cc) {
          var isSel = sel === "country-" + cc.id, color = c.scale && typeof cc.value === "number" ? c.scale(cc.value) : (isSel ? "#9fe0ff" : "#58b4ec");
          if (isSel) chosen = {id: cc.id, color: color, feature: c.feature(cc.id, true)}; else fills.push({id: cc.id, color: color});
        });
        E.draw(Object.assign(o, {w: canvas.cssW, h: canvas.cssH, dpr: canvas.dpr, fills: fills, selected: chosen, glow: !c.scale, blend: AV.ease.inOut(blend)}));
      },
      dispose: E.dispose
    };
  }

  function drawLegend(ctx, c, spec, x, y, w) {
    if (!c.scale) return;
    var grd = ctx.createLinearGradient(x, 0, x + w, 0);
    for (var i = 0; i <= 10; i++) grd.addColorStop(i / 10, c.scale(c.lo + (c.hi - c.lo) * i / 10));
    ctx.fillStyle = grd;
    ctx.fillRect(x, y, w, 7);
    ctx.fillStyle = "#9fadbb";
    ctx.font = "11px " + AV.FONT;
    ctx.textAlign = "left"; ctx.fillText(AV.short(c.lo), x, y + 20);
    ctx.textAlign = "right"; ctx.fillText(AV.short(c.hi) + (spec.unit ? " " + spec.unit : ""), x + w, y + 20);
  }

  function label(ctx, text, x, y, strong) {
    ctx.font = (strong ? "600 " : "") + "12px " + AV.FONT;
    ctx.textAlign = "center";
    ctx.lineWidth = 3.5; ctx.strokeStyle = "#05090dcc"; ctx.lineJoin = "round";
    ctx.strokeText(text, x, y);
    ctx.fillStyle = strong ? "#ffffff" : "#dce8f3";
    ctx.fillText(text, x, y);
  }

  /* Labels in priority order (places first, then countries). One that would overlap an earlier label or
     a marker dot tries a few spots below or above its point and is left out if none is free; the
     selected one always shows. dots: [[x, y], ...] of the markers drawn. memo ({}), kept by the renderer
     from frame to frame, makes the choice stick while the view moves: a label already shown goes before
     the others (the longest shown first) and keeps its spot while that is free, and a hidden one needs a
     little more room and appears only once its spot has stayed free for 0.3 s (memo.pending asks the
     renderer for frames until then). Without it labels blinked off and on as the globe turned past their
     neighbours (26 of Asia's labels in one 1.3 s turn, measured). hold: the view is turning to a place by
     itself, so no label appears until it stops (a spot free for 0.3 s mid-turn was often taken a frame or two
     after its label appeared: a blink, seen in 2 of 6 test runs on a busy machine, 0.39). */
  function placeLabels(ctx, list, dots, memo, hold) {
    var placed = (dots || []).map(function (p) { return [p[0] - 6, p[1] - 6, 12, 12]; });
    var was = (memo && memo.shown) || {}, free = (memo && memo.free) || {}, now = {}, waiting = {}, t = performance.now();
    function clash(b, pad) {
      return placed.some(function (q) {
        return b[0] - pad < q[0] + q[2] && q[0] < b[0] + b[2] + pad && b[1] - pad < q[1] + q[3] && q[1] < b[1] + b[3] + pad;
      });
    }
    var order = list.map(function (l, i) { return {l: l, i: i, age: was[l.text] ? was[l.text].age : 0}; });
    order.sort(function (a, b) { return ((b.l.strong ? 1 : 0) - (a.l.strong ? 1 : 0)) || (b.age - a.age) || (a.i - b.i); });
    order.forEach(function (o) {
      var l = o.l, prev = was[l.text];
      ctx.font = (l.strong ? "600 " : "") + "12px " + AV.FONT;
      var w = ctx.measureText(l.text).width + 6, offsets = [0].concat(l.alts || []), tries = offsets.map(function (_, i) { return i; });
      if (prev && prev.off < offsets.length) tries = [prev.off].concat(tries.filter(function (i) { return i !== prev.off; }));
      for (var k = 0; k < tries.length; k++) {
        var y = l.y + offsets[tries[k]], box = [l.x - w / 2, y - 12, w, 16];
        if (!clash(box, prev ? 0 : 3) || (l.strong && k === tries.length - 1)) {
          placed.push(box);                           // a label waiting to appear keeps its spot meanwhile
          if (memo && !prev && !l.strong) {
            var since = hold ? t : free[l.text] != null ? free[l.text] : t;
            if (t - since < 300) { waiting[l.text] = since; return; }
          }
          label(ctx, l.text, l.x, y, l.strong);
          now[l.text] = {age: o.age + 1, off: tries[k]};
          return;
        }
      }
    });
    if (memo) { memo.shown = now; memo.free = waiting; memo.pending = Object.keys(waiting).length > 0; }
  }

  function interaction(canvas, onDrag, onZoom, onClick) {
    var down = null, moved = false;
    canvas.pointerDown = function () { return !!down; };     // a held pointer is a drag in progress, however slow
    canvas.addEventListener("pointerdown", function (e) { down = [e.clientX, e.clientY]; moved = false; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener("pointermove", function (e) {
      if (!down) return;
      var dx = e.clientX - down[0], dy = e.clientY - down[1];
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      if (moved) { onDrag(dx, dy); down = [e.clientX, e.clientY]; }
    });
    canvas.addEventListener("pointerup", function (e) {
      if (down && !moved) { var r = canvas.getBoundingClientRect(); onClick(e.clientX - r.left, e.clientY - r.top); }
      down = null;
    });
    canvas.addEventListener("wheel", function (e) { e.preventDefault(); onZoom(e.deltaY < 0 ? 1.12 : 1 / 1.12); }, {passive: false});
    canvas.style.cursor = "grab";
  }

  function globe(body, spec, ctx) {
    var c = common(spec), earth = under(body, spec, c), canvas = AV.canvas(body), g2 = canvas.getContext("2d");
    var proj = d3.geoOrthographic().clipAngle(90).precision(0.6), path = d3.geoPath(proj, g2);
    var rot = [10, -20], target = null, zoom = 1, sel = null, t0 = performance.now(), lastUser = -1e9, memo = {};
    var tgt = c.focusTarget();
    if (tgt) {
      var ctr = d3.geoCentroid(tgt), b = d3.geoBounds(tgt), spread = Math.max(0.12,
        d3.geoDistance(ctr, b[0]), d3.geoDistance(ctr, b[1]), d3.geoDistance(ctr, [b[0][0], b[1][1]]), d3.geoDistance(ctr, [b[1][0], b[0][1]]));
      target = [-ctr[0], -Math.max(-60, Math.min(60, ctr[1]))];
      zoom = Math.max(1, Math.min(2.6, 0.55 / spread));
    }
    var homeZoom = zoom;
    /* A turn to a place and the wait before the detailed drawing run on the clock, not on the loop's dt: that is
       capped at 50 ms a frame, so on a busy machine a turn of 1.3 s took twice as long to arrive. */
    var TURN_MS = 1300, SETTLE_MS = 250, turnBegan = 0, movedAt = 0, settled = false;
    var from = rot.slice(), anim = target ? 0 : 1;
    function turnTo(lonlat) {
      from = rot.slice(); target = [-lonlat[0], -Math.max(-60, Math.min(60, lonlat[1]))]; anim = 0; turnBegan = 0;
    }
    /* The globe itself (sea, land, borders, highlighted countries) is drawn into an offscreen layer and reused
       while only the pulse of a marker or the dash of an arc moves: redrawing the detailed outlines (and their
       glow) every frame brought a drag down to a few frames a second. While the view moves (drag, zoom,
       resize, turning) the light outlines are drawn; the detailed ones once it settles. The glow is in both. */
    var base = document.createElement("canvas"), b2 = base.getContext("2d"), bpath = d3.geoPath(proj, b2), baseKey = "";
    function drawBase(W, H, dpr, r, cx, cy, hiRes) {
      var key = [rot[0].toFixed(3), rot[1].toFixed(3), zoom.toFixed(4), W, H, dpr, sel, hiRes].join("|");
      if (key === baseKey) return;
      baseKey = key;
      if (base.width !== canvas.width || base.height !== canvas.height) { base.width = canvas.width; base.height = canvas.height; }
      b2.setTransform(dpr, 0, 0, dpr, 0, 0);
      b2.clearRect(0, 0, W, H);
      var glow = b2.createRadialGradient(cx, cy, r * 0.96, cx, cy, r * 1.22);
      glow.addColorStop(0, "#6fc3ff38"); glow.addColorStop(1, "#6fc3ff00");
      b2.fillStyle = glow; b2.beginPath(); b2.arc(cx, cy, r * 1.22, 0, 2 * Math.PI); b2.fill();
      var sea = b2.createRadialGradient(cx - r * 0.35, cy - r * 0.4, r * 0.1, cx, cy, r);
      sea.addColorStop(0, "#123553"); sea.addColorStop(1, "#06111b");
      b2.fillStyle = sea; b2.beginPath(); bpath({type: "Sphere"}); b2.fill();
      b2.strokeStyle = "#ffffff12"; b2.lineWidth = 0.6; b2.beginPath(); bpath(d3.geoGraticule10()); b2.stroke();
      /* Land is always filled from the light outlines: clipping the detailed land polygons to the visible
         hemisphere took ~1.5 s a redraw (measured, software canvas) and stalled the page after every drag.
         The detailed coastline and borders are lines, which clip cheaply, drawn over it when settled. */
      var set = hiRes ? c.g.hi : c.g.lo;
      b2.fillStyle = "#1c2c3a"; b2.beginPath(); bpath(c.g.lo.land()); b2.fill();
      if (hiRes) { b2.strokeStyle = "#1c2c3a"; b2.lineWidth = 1.2; b2.beginPath(); bpath(set.coast); b2.stroke(); }
      b2.strokeStyle = "#344a5d"; b2.lineWidth = 0.5; b2.beginPath(); bpath(set.borders); b2.stroke();
      /* Highlighted countries glow in every drawing, moving or still: when only the detailed drawing had the
         glow, it went off and on with each drag and turn, and a globe turning by itself never had it. One
         fill per country, glow included, is the cheap way (real window: Asia's 48 countries 37 ms detailed,
         20 ms light; all of them as one shape took 150-170 ms with or without the glow). Valued countries
         (a choropleth) have no glow, as before; the selected one always does, drawn last, over its neighbours. */
      var selected = null;
      (spec.countries || []).forEach(function (cc) {
        var f = c.feature(cc.id, hiRes);
        if (!f) return;
        var isSel = sel === "country-" + cc.id, fill = c.scale && typeof cc.value === "number" ? c.scale(cc.value) : (isSel ? "#9fe0ff" : "#58b4ec");
        if (isSel) { selected = {f: f, fill: fill}; return; }
        b2.save();
        b2.fillStyle = fill;
        if (!c.scale) { b2.shadowColor = AV.ACCENT; b2.shadowBlur = 12; }
        b2.beginPath(); bpath(f); b2.fill();
        b2.restore();
      });
      if (selected) {
        b2.save();
        b2.fillStyle = selected.fill; b2.shadowColor = AV.ACCENT; b2.shadowBlur = 22;
        b2.beginPath(); bpath(selected.f); b2.fill();
        b2.restore();
        b2.strokeStyle = "#ffffff"; b2.lineWidth = 1.4; b2.stroke();
      }
    }
    var drawnHi = false, turning = false;
    function draw(hiRes) {
      drawnHi = !!hiRes;
      canvas.fit();
      var dpr = canvas.dpr, W = canvas.cssW, H = canvas.cssH, r = Math.min(W, H) * 0.42 * zoom;
      proj.translate([W / 2, H / 2]).scale(r).rotate(rot);
      var cx = W / 2, cy = H / 2;
      if (earth) earth.draw({r: r, mid: [cx, cy], rot: [rot[0] * Math.PI / 180, rot[1] * Math.PI / 180]}, sel);
      else drawBase(W, H, dpr, r, cx, cy, !!hiRes);
      g2.setTransform(1, 0, 0, 1, 0, 0);
      g2.clearRect(0, 0, canvas.width, canvas.height);
      if (!earth) g2.drawImage(base, 0, 0);
      g2.setTransform(dpr, 0, 0, dpr, 0, 0);
      var t = (performance.now() - t0) / 1000;
      (spec.arcs || []).forEach(function (a, i) {
        var line = {type: "LineString", coordinates: [[a.from_lon, a.from_lat], [a.to_lon, a.to_lat]]};
        g2.save();
        g2.strokeStyle = AV.color(i + 3); g2.lineWidth = 2; g2.setLineDash([7, 6]); g2.lineDashOffset = AV.quiet() ? 0 : -t * 22;
        g2.shadowColor = AV.color(i + 3); g2.shadowBlur = 8;
        g2.beginPath(); path(line); g2.stroke(); g2.restore();
      });
      var center = proj.invert([cx, cy]), tags = [], dots = [];
      (spec.markers || []).forEach(function (m, i) {
        var ll = [m.lon, m.lat];
        if (d3.geoDistance(ll, center) > Math.PI / 2 - 0.02) return;
        var p = proj(ll), isSel = sel === "marker-" + i, pulse = AV.quiet() ? 0 : (t * 0.8 + i * 0.3) % 1;
        g2.strokeStyle = "rgba(255,210,122," + (1 - pulse) * 0.8 + ")"; g2.lineWidth = 1.5;
        g2.beginPath(); g2.arc(p[0], p[1], 4 + pulse * 14, 0, 2 * Math.PI); g2.stroke();
        g2.fillStyle = isSel ? "#ffffff" : "#ffd27a"; g2.beginPath(); g2.arc(p[0], p[1], isSel ? 5.5 : 4.2, 0, 2 * Math.PI); g2.fill();
        dots.push(p);
        tags.push({text: m.label, x: p[0], y: p[1] - 11, strong: isSel, alts: [31]});
      });
      (spec.countries || []).forEach(function (cc) {
        var ctr2 = c.middle(cc.id);
        if (!ctr2) return;
        // near the rim: a label already shown stays a little longer than a new one may appear (no flash)
        if (d3.geoDistance(ctr2, center) > Math.PI / 2 - (memo.shown && memo.shown[cc.label] ? 0.15 : 0.3)) return;
        var p = proj(ctr2);
        tags.push({text: cc.label, x: p[0], y: p[1] + 4, strong: sel === "country-" + cc.id, alts: [20, -18, 36, -34]});
      });
      placeLabels(g2, tags, dots, memo, turning);
      var shade = g2.createRadialGradient(cx - r * 0.45, cy - r * 0.5, r * 0.2, cx, cy, r * 1.02);
      shade.addColorStop(0, "#ffffff10"); shade.addColorStop(0.7, "#00000000"); shade.addColorStop(1, "#00000070");
      g2.fillStyle = shade; g2.beginPath(); path({type: "Sphere"}); g2.fill();
      drawLegend(g2, c, spec, 14, H - 30, Math.min(180, W * 0.35));
    }
    var dirty = true, lastResize = -1e9;
    var loop = AV.loop(function (dt) {
      var now = performance.now();
      var moving = (canvas.pointerDown && canvas.pointerDown()) || now - lastUser < 250 || now - lastResize < 300;   // drag, zoom, resize
      if (target && anim < 1) {
        if (!turnBegan) turnBegan = now;
        anim = AV.quiet() ? 1 : Math.min(1, (now - turnBegan) / TURN_MS);
        var e = d3.easeCubicInOut(anim);
        rot = [from[0] + (target[0] - from[0]) * e, from[1] + (target[1] - from[1]) * e];
        moving = true;
      } else if (!AV.quiet() && !tgt && now - lastUser > 8000 && !sel) {
        /* Only a globe with nothing to show turns by itself: one showing places stays on them (turning it
           drew it light for as long as it was on screen, and turned what was asked for out of view). */
        rot = [rot[0] + dt * 4, rot[1]];
        moving = true;
      }
      turning = !!(target && anim < 1);
      var animated = moving || (spec.markers || []).length || (spec.arcs || []).length;
      var settling = false;
      if (moving) { movedAt = now; settled = false; }
      else if (!settled && now - movedAt > SETTLE_MS) settled = settling = true;
      var finer = earth && earth.tick(!turning && !(canvas.pointerDown && canvas.pointerDown()), now);
      if (dirty || animated || settling || finer) {
        draw(!moving);
        dirty = false;
      } else if (memo.pending) {
        draw(drawnHi);                                // only a label waiting to appear: the globe is cached
      }
    });
    interaction(canvas, function (dx, dy) {
      lastUser = performance.now(); anim = 1; target = null;
      var k = 0.32 / zoom;
      rot = [rot[0] + dx * k, Math.max(-85, Math.min(85, rot[1] - dy * k))];
      dirty = true;
    }, function (f) { zoom = Math.max(0.7, Math.min(6, zoom * f)); lastUser = performance.now(); dirty = true; },
    function (x, y) {
      var hit = null;
      (spec.markers || []).forEach(function (m, i) {
        var p = proj([m.lon, m.lat]);
        if (p && Math.hypot(p[0] - x, p[1] - y) < 12) hit = "marker-" + i;
      });
      if (!hit) {
        var ll = proj.invert([x, y]);
        if (ll && d3.geoDistance(ll, proj.invert([canvas.cssW / 2, canvas.cssH / 2])) < Math.PI / 2) {
          (spec.countries || []).forEach(function (cc) { var f = c.feature(cc.id, true); if (f && d3.geoContains(f, ll)) hit = "country-" + cc.id; });
        }
      }
      if (hit) ctx.select(hit);
    });
    draw(true);
    return {
      items: c.items,
      hint: "Select a highlighted place. Drag to turn the globe, scroll to zoom.",
      ready: Promise.resolve(),
      focus: function (id) {
        sel = id; dirty = true;
        c.items.forEach(function (it) {
          if (it.id !== id) return;
          if (it.lonlat) turnTo(it.lonlat);
          else { var f = c.feature(it.geoId, true); if (f) turnTo(d3.geoCentroid(f)); }
        });
      },
      reset: function () { sel = null; zoom = homeZoom; lastUser = -1e9; if (tgt) { var k = d3.geoCentroid(tgt); turnTo(k); } dirty = true; },
      resize: function () { lastResize = performance.now(); dirty = true; },   // drawn by the loop, light while resizing
      dispose: function () { loop.stop(); if (earth) earth.dispose(); }
    };
  }

  /* Countries as equal blocks near where they lie: a small one is as easy to read as a large one. Each takes the free
     cell nearest to its place, the most crowded first, and empty rows and columns close up. */
  function blocks(spec, c) {
    var list = spec.countries.filter(function (k) { return typeof k.value === "number" && c.middle(k.id); }), p = list.map(function (k) { return d3.geoEqualEarth().scale(100)(c.middle(k.id)); });
    var x = d3.extent(p, function (q) { return q[0]; }), y = d3.extent(p, function (q) { return q[1]; }), w = Math.max(1, x[1] - x[0]), h = Math.max(1, y[1] - y[0]), cell = Math.sqrt(w * h / (list.length * 1.7)) || 1, taken = {};
    cell = Math.max(cell, Math.max(w, h) / 16);
    var want = p.map(function (q) { return [(q[0] - x[0]) / cell, (q[1] - y[0]) / cell]; }), near = want.map(function (a) { return d3.sum(want, function (b) { return 1 / (0.3 + Math.hypot(a[0] - b[0], a[1] - b[1])); }); });
    var at = []; d3.range(list.length).sort(function (a, b) { return near[b] - near[a]; }).forEach(function (i) {
      var best = null; for (var r = -list.length; r <= list.length; r++) for (var k = -list.length; k <= list.length; k++) {
        var cx = Math.round(want[i][0]) + k, cy = Math.round(want[i][1]) + r, d = Math.hypot(cx - want[i][0], cy - want[i][1]);
        if (!taken[cx + "," + cy] && (!best || d < best[2])) best = [cx, cy, d];
      }
      taken[best[0] + "," + best[1]] = 1; at[i] = best;
    });
    [0, 1].forEach(function (axis) { var used = Array.from(new Set(at.map(function (q) { return q[axis]; }))).sort(d3.ascending), to = {}, next = 0; used.forEach(function (v, i) { next += i ? Math.min(2, v - used[i - 1]) : 0; to[v] = next; }); at.forEach(function (q) { q[axis] = to[q[axis]]; }); });
    return list.map(function (k, i) { return {label: (window.ARNOLD_ISO || {})[k.id] || k.label.slice(0, 3).toUpperCase(), name: k.label, col: at[i][0], row: at[i][1], value: k.value, id: "country-" + k.id}; });
  }
  function langOf(spec) { return /[ãõçáéíóúâêô]/i.test(spec.title + " " + spec.summary) ? "pt" : "en"; }
  function blockMap(body, spec, ctx) {
    var c = common(spec), tiles = blocks(spec, c), drawing = null, sel = null;
    function draw() {
      if (drawing) drawing.remove();
      drawing = AV.drawShape(body, "tile_map", {tiles: tiles, unit: spec.unit, title: spec.title}, {w: body.clientWidth || 600, h: body.clientHeight || 400, compact: body.clientWidth < 440, lang: langOf(spec)}, function (i) { ctx.select(tiles[i].id); });
      mark();
    }
    function mark() { var at = -1; tiles.forEach(function (t, i) { if (t.id === sel) at = i; }); drawing.mark(at); }
    draw();
    return {items: c.items, hint: "Select a country for its value.", ready: Promise.resolve(), focus: function (id) { sel = id; mark(); }, reset: function () { sel = null; mark(); }, resize: draw, dispose: function () { drawing.remove(); }};
  }

  function flatMap(body, spec, ctx) {
    if (spec.style === "tiles") return blockMap(body, spec, ctx);
    var heat = spec.style === "heat" ? [] : null, warm = ["#7a3413", "#b9511d", "#e8803c", "#f7b27a", "#fde3c8"];
    var c = common(spec), earth = under(body, spec, c), canvas = AV.canvas(body), g2 = canvas.getContext("2d");
    var proj = d3.geoNaturalEarth1(), path = d3.geoPath(proj, g2), sel = null, view = {k: 1, x: 0, y: 0}, memo = {};
    var tgt = c.focusTarget(), born = performance.now();
    function fitProjection(W, H) {
      proj.fitExtent([[12, 12], [W - 12, H - 30]], {type: "Sphere"});
      if (tgt) {                                     // the countries shown, valued or not (far apart: the world)
        var b = d3.geoPath(proj).bounds(tgt), bw = b[1][0] - b[0][0], bh = b[1][1] - b[0][1];
        var k = Math.max(1, Math.min(8, 0.6 / Math.max(bw / W, bh / H)));
        var mx = (b[0][0] + b[1][0]) / 2, my = (b[0][1] + b[1][1]) / 2;
        view = {k: k, x: W / 2 - mx * k, y: H / 2 - my * k};
      } else {
        view = {k: 1, x: 0, y: 0};
      }
      if (heat) {                                    // how close together the places lie, as nested outlines
        var most = d3.max(spec.markers, function (m) { return Math.abs(m.value) || 0; }) || 0;
        heat = d3.contourDensity().x(function (m) { return proj([m.lon, m.lat])[0]; }).y(function (m) { return proj([m.lon, m.lat])[1]; }).weight(function (m) { return most ? Math.max(0.05, Math.abs(m.value || 0) / most) : 1; })
          .size([W, H]).cellSize(2).bandwidth(Math.max(4, Math.min(W, H) / 26 / Math.sqrt(view.k))).thresholds(9)(spec.markers);
      }
    }
    canvas.fit();
    fitProjection(canvas.cssW, canvas.cssH);
    var home = Object.assign({}, view);
    function draw() {
      canvas.fit();
      var dpr = canvas.dpr, W = canvas.cssW, H = canvas.cssH;
      var fade = AV.quiet() ? 1 : Math.min(1, (performance.now() - born) / 700);
      g2.setTransform(dpr, 0, 0, dpr, 0, 0);
      g2.clearRect(0, 0, W, H);
      var at = proj.translate();
      if (earth) earth.draw({flat: true, r: proj.scale() * view.k, mid: [at[0] * view.k + view.x, at[1] * view.k + view.y], rot: [0, 0], show: fade}, sel);
      g2.save();
      g2.translate(view.x, view.y); g2.scale(view.k, view.k);
      if (!earth) {
      g2.fillStyle = "#08131d"; g2.beginPath(); path({type: "Sphere"}); g2.fill();
      g2.strokeStyle = "#ffffff0e"; g2.lineWidth = 0.6 / view.k; g2.beginPath(); path(d3.geoGraticule10()); g2.stroke();
      var set = view.k > 2 ? c.g.hi : c.g.lo;
      g2.fillStyle = "#1c2c3a"; g2.beginPath(); path(set.land()); g2.fill();
      g2.strokeStyle = "#344a5d"; g2.lineWidth = 0.5 / view.k; g2.beginPath(); path(set.borders); g2.stroke();
      g2.globalAlpha = fade;
      (spec.countries || []).forEach(function (cc) {
        var f = c.feature(cc.id, true);
        if (!f) return;
        var isSel = sel === "country-" + cc.id;
        g2.fillStyle = c.scale && typeof cc.value === "number" ? c.scale(cc.value) : (isSel ? "#9fe0ff" : "#58b4ec");
        g2.beginPath(); path(f); g2.fill();
        if (isSel) { g2.strokeStyle = "#ffffff"; g2.lineWidth = 1.4 / view.k; g2.stroke(); }
      });
      }
      g2.globalAlpha = fade;
      (spec.arcs || []).forEach(function (a, i) {
        g2.strokeStyle = AV.color(i + 3); g2.lineWidth = 2 / view.k; g2.setLineDash([6 / view.k, 5 / view.k]);
        g2.beginPath(); path({type: "LineString", coordinates: [[a.from_lon, a.from_lat], [a.to_lon, a.to_lat]]}); g2.stroke();
      });
      g2.setLineDash([]);
      if (heat) heat.forEach(function (h, i) { g2.globalAlpha = fade * (0.34 + 0.4 * i / heat.length); g2.fillStyle = AV.chartKit.along(warm, heat.length > 1 ? i / (heat.length - 1) : 1); g2.beginPath(); d3.geoPath(null, g2)(h); g2.fill(); });
      g2.restore();
      g2.globalAlpha = fade;
      function toScreen(ll) { var p = proj(ll); return [p[0] * view.k + view.x, p[1] * view.k + view.y]; }
      var tags = [], dots = [];
      (spec.markers || []).forEach(function (m, i) {
        var p = toScreen([m.lon, m.lat]), isSel = sel === "marker-" + i;
        g2.fillStyle = isSel ? "#ffffff" : heat ? "#fff6ec" : "#ffd27a"; g2.beginPath(); g2.arc(p[0], p[1], isSel ? 5.5 : heat ? 2 : 4.2, 0, 2 * Math.PI); g2.fill();
        if (!heat || isSel) { g2.strokeStyle = "#05090d"; g2.lineWidth = 1.2; g2.stroke(); }
        if (heat && !isSel && spec.markers.length > 12) return;             // (a crowd of names would hide the heat)
        dots.push(p);
        tags.push({text: m.label, x: p[0], y: p[1] - 10, strong: isSel, alts: [30]});
      });
      (spec.countries || []).forEach(function (cc) {
        var ctr = c.middle(cc.id);
        if (!ctr) return;
        var p = toScreen(ctr);
        if (p[0] > 0 && p[0] < W && p[1] > 0 && p[1] < H) {
          tags.push({text: cc.label, x: p[0], y: p[1] + 4, strong: sel === "country-" + cc.id, alts: [20, -18, 36, -34]});
        }
      });
      placeLabels(g2, tags, dots, memo);
      g2.globalAlpha = 1;
      if (heat) {
        for (var s = 0; s < 40; s++) { g2.fillStyle = AV.chartKit.along(warm, s / 39); g2.fillRect(14 + s * 3.5, H - 26, 4, 7); }
        g2.font = "11px " + AV.FONT; g2.fillStyle = "#9fadbb"; g2.textAlign = "left"; g2.fillText(AV.tr("few~poucos", langOf(spec)), 14, H - 6); g2.textAlign = "right"; g2.fillText(AV.tr("many~muitos", langOf(spec)), 154, H - 6);
      } else drawLegend(g2, c, spec, 14, H - 26, Math.min(180, W * 0.35));
    }
    var animating = true, dirty = false;
    var loop = AV.loop(function () {                  // one draw per frame, however many pointer events came
      var finer = earth && earth.tick(!animating && !(canvas.pointerDown && canvas.pointerDown()), performance.now());
      if (animating || dirty || memo.pending || finer) { draw(); dirty = false; if (performance.now() - born > 800) animating = false; }
    });
    interaction(canvas, function (dx, dy) { view.x += dx; view.y += dy; dirty = true; }, function (f) {
      var W = canvas.cssW, H = canvas.cssH, k = Math.max(0.8, Math.min(12, view.k * f)), r = k / view.k;
      view.x = W / 2 - (W / 2 - view.x) * r; view.y = H / 2 - (H / 2 - view.y) * r; view.k = k; dirty = true;
    }, function (x, y) {
      var hit = null;
      (spec.markers || []).forEach(function (m, i) {
        var p = proj([m.lon, m.lat]);
        if (Math.hypot(p[0] * view.k + view.x - x, p[1] * view.k + view.y - y) < 12) hit = "marker-" + i;
      });
      if (!hit) {
        var ll = proj.invert([(x - view.x) / view.k, (y - view.y) / view.k]);
        if (ll) (spec.countries || []).forEach(function (cc) { var f = c.feature(cc.id, true); if (f && d3.geoContains(f, ll)) hit = "country-" + cc.id; });
      }
      if (hit) ctx.select(hit);
    });
    draw();
    return {
      items: c.items,
      hint: "Select a highlighted place. Drag to pan, scroll to zoom.",
      ready: Promise.resolve(),
      focus: function (id) { sel = id; draw(); },
      reset: function () { sel = null; view = Object.assign({}, home); draw(); },
      resize: function () { canvas.fit(); fitProjection(canvas.cssW, canvas.cssH); home = Object.assign({}, view); draw(); },
      dispose: function () { loop.stop(); if (earth) earth.dispose(); }
    };
  }

  AV.renderers.globe = globe;
  AV.renderers.map = flatMap;
})();
