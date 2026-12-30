/* 3D scenes with three.js: the solar system, basic 3D shapes, an atom (Bohr model), a molecule
 * (ball and stick), a 3D model built from typed solids, a z = f(x, y) surface and the v1 orbit
 * simulation. Every scene has a 2D canvas fallback (marked data-fallback="canvas") for when WebGL
 * is unavailable, so a visual is always drawn. Scene contents come from fixed templates in this
 * file plus validated data (which planets, shapes or element; atoms with coordinates computed in
 * Python; solids with sizes and colours; a grid of computed heights). Nothing here runs model code. */
(function () {
  "use strict";
  var AV = window.AV;

  // -- a small three.js stage with orbit-style camera controls and HTML labels -----------------
  function stage3(body, opts) {
    var canvas = AV.el("canvas", "av-canvas");
    body.appendChild(canvas);
    var renderer = new THREE.WebGLRenderer({canvas: canvas, antialias: true, alpha: true, powerPreference: "high-performance"});
    // 1.5 at most: the page is composited into Arnold's window, and full 2x WebGL made orbiting stutter
    renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
    renderer.setClearColor(0x000000, 0);
    var scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(opts.fov || 45, 1, 0.1, 4000);
    var labels = AV.el("div", "av-labels");
    body.appendChild(labels);
    var cam = {theta: opts.theta || 0.6, phi: opts.phi || 1.05, radius: opts.radius || 20, target: new THREE.Vector3(),
               wantRadius: opts.radius || 20, auto: opts.auto || 0, minR: opts.minR || 2, maxR: opts.maxR || 400};
    var labelList = [], seen = "", lastUser = -1e9, onFrame = null, onClick = null, onHover = null, onAfter = null;
    var hoverAt = null;          // the last pointer position to test, picked once per frame (not per event)
    function size() {
      var w = Math.max(1, canvas.clientWidth), h = Math.max(1, canvas.clientHeight);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      refit();
    }
    /* How far the camera stands to see everything, unless the user chose a distance. */
    function refit() {
      if (!opts.fit) return;
      cam.home = opts.fit(camera.aspect, Math.tan((opts.fov || 45) * Math.PI / 360));
      if (!cam.userZoom && !cam.locked) cam.wantRadius = cam.home;
    }
    function place() {
      var t = cam.target, s = Math.sin(cam.phi);
      camera.position.set(t.x + cam.radius * s * Math.sin(cam.theta), t.y + cam.radius * Math.cos(cam.phi),
                          t.z + cam.radius * s * Math.cos(cam.theta));
      camera.lookAt(t);
      // The labels are projected before render(), which is where three.js would refresh the camera's
      // matrices: without this they used the previous frame's camera and trailed the orbit.
      camera.updateMatrixWorld();
    }
    var v = new THREE.Vector3();
    function updateLabels() {
      var w = canvas.clientWidth, h = canvas.clientHeight;
      labelList.forEach(function (l) {
        l.get(v);
        v.project(camera);
        var visible = v.z < 1 && v.x > -1.1 && v.x < 1.1 && v.y > -1.1 && v.y < 1.1;
        if (visible !== l.shown) { l.div.style.opacity = visible ? "1" : "0"; l.shown = visible; }
        if (!visible) return;
        // a transform moves the label without a page layout each frame (left/top did one per label);
        // it is only written when the label really moved (a still scene restyles nothing)
        var tf = "translate3d(" + ((v.x + 1) / 2 * w).toFixed(1) + "px," + ((1 - v.y) / 2 * h).toFixed(1) +
                 "px,0) translate(-50%," + (l.center ? "-50%" : "-140%") + ")";
        if (tf !== l.tf) { l.div.style.transform = tf; l.tf = tf; }
      });
    }
    var down = null, moved = false;
    canvas.addEventListener("pointerdown", function (e) { down = [e.clientX, e.clientY]; moved = false; canvas.setPointerCapture(e.pointerId); });
    function norm(e) {
      var r = canvas.getBoundingClientRect();
      return [((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1];
    }
    canvas.addEventListener("pointerleave", function () { hoverAt = null; if (onHover && !down) onHover(null); });
    canvas.addEventListener("pointermove", function (e) {
      if (!down) { if (onHover) hoverAt = norm(e); return; }
      var dx = e.clientX - down[0], dy = e.clientY - down[1];
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      if (!moved) return;
      down = [e.clientX, e.clientY];
      cam.theta -= dx * 0.006;
      cam.phi = Math.max(0.12, Math.min(Math.PI - 0.12, cam.phi - dy * 0.006));
      lastUser = performance.now();
    });
    canvas.addEventListener("pointerup", function (e) {
      if (down && !moved && onClick) {
        var r = canvas.getBoundingClientRect();
        onClick(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      }
      down = null;
    });
    canvas.addEventListener("wheel", function (e) {
      e.preventDefault();
      cam.wantRadius = Math.max(cam.minR, Math.min(cam.maxR, cam.wantRadius * (e.deltaY < 0 ? 0.9 : 1.1)));
      cam.userZoom = true;
      lastUser = performance.now();
    }, {passive: false});
    canvas.style.cursor = "grab";
    size();
    cam.radius = cam.wantRadius;
    var ray = new THREE.Raycaster();
    var api = {
      renderer: renderer, scene: scene, camera: camera, cam: cam, canvas: canvas,
      /* An HTML label that follows get(v) on screen: above that point, or centred on it. */
      label: function (text, get, cls, center) {
        var div = AV.el("div", cls || null, text);
        labels.appendChild(div);
        var l = {div: div, get: get, shown: null, center: !!center};
        labelList.push(l);
        return div;
      },
      pick: function (x, y, objects) {
        var hit = api.hit(x, y, objects);
        return hit ? hit.object : null;
      },
      hit: function (x, y, objects) {
        ray.setFromCamera(new THREE.Vector2(x, y), camera);
        var hits = ray.intersectObjects(objects, false);
        return hits.length ? hits[0] : null;
      },
      hover: function (fn) { onHover = fn; },
      frame: function (fn) { onFrame = fn; },
      after: function (fn) { onAfter = fn; },
      click: function (fn) { onClick = fn; },
      idle: function () { return performance.now() - lastUser > 6000; },
      resize: size,
      refit: refit,
      /* One frame: the camera, the scene's own work, the labels, the picture. */
      tick: function (dt, t) {
        if (cam.auto && !AV.quiet() && api.idle()) cam.theta += dt * cam.auto;
        cam.radius += (cam.wantRadius - cam.radius) * Math.min(1, dt * 6);
        if (onFrame) onFrame(dt, t);
        place();
        if (hoverAt && onHover) { var q = hoverAt; hoverAt = null; onHover(q[0], q[1]); }
        updateLabels();
        if (onAfter) onAfter(dt, t);
        renderer.render(scene, camera);
        seen = [cam.theta, cam.phi, cam.radius, canvas.width, canvas.height].join();
      },
      /* True while the camera still has somewhere to go (a paused lab paints only then). */
      moving: function () {
        return (cam.auto && !AV.quiet() && api.idle()) || Math.abs(cam.wantRadius - cam.radius) > cam.radius * 0.001 ||
               seen !== [cam.theta, cam.phi, cam.radius, canvas.width, canvas.height].join();
      },
      start: function () { api.loop = AV.loop(api.tick); },
      dispose: function () {
        if (api.loop) api.loop.stop();
        if (scene.userData.envTarget) scene.userData.envTarget.dispose();
        scene.traverse(function (o) {
          if (o.geometry) o.geometry.dispose();
          if (o.material) {
            (Array.isArray(o.material) ? o.material : [o.material]).forEach(function (m) { if (m.map) m.map.dispose(); m.dispose(); });
          }
        });
        renderer.dispose();
        try { renderer.forceContextLoss(); } catch (e) { /* gone */ }
      }
    };
    return api;
  }

  AV.stage3 = stage3;
  function fitBox(hx, hy, margin) {
    return function (aspect, tanHalf) {
      return (margin || 1.12) * Math.max(hx / (tanHalf * aspect), hy / tanHalf);
    };
  }

  /* The distance from which a drum of radius ``rho`` and half height ``h``, turned any way, is all in view when the
     camera looks down at the angle ``phi``. */
  function fitDrum(rho, h, phi, margin) {
    var s = Math.sin(phi), c = Math.cos(phi);
    return function (aspect, tanHalf) {
      var most = 0;
      for (var i = 0; i < 24; i++) for (var j = -1; j < 2; j += 2) {
        var x = rho * Math.cos(i * Math.PI / 12), z = rho * Math.sin(i * Math.PI / 12), y = h * j, near = z * s + y * c, high = y * s - z * c;
        most = Math.max(most, near + Math.abs(x) / (tanHalf * aspect), near + Math.abs(high) / tanHalf);
      }
      return most * (margin || 1.04);
    };
  }

  function canvasTexture(w, h, paint) {
    var c = document.createElement("canvas");
    c.width = w; c.height = h;
    paint(c.getContext("2d"), w, h);
    var tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }
  function glowSprite(color, size) {
    var tex = canvasTexture(128, 128, function (g, w, h) {
      var grd = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
      grd.addColorStop(0, color); grd.addColorStop(0.25, color + "aa"); grd.addColorStop(1, color + "00");
      g.fillStyle = grd; g.fillRect(0, 0, w, h);
    });
    var s = new THREE.Sprite(new THREE.SpriteMaterial({map: tex, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true}));
    s.scale.set(size, size, 1);
    return s;
  }
  function stars(scene, n, radius) {
    var pos = new Float32Array(n * 3);
    var rnd = mulberry(7);
    for (var i = 0; i < n; i++) {
      var u = rnd() * 2 - 1, a = rnd() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      pos[i * 3] = radius * s * Math.cos(a); pos[i * 3 + 1] = radius * u; pos[i * 3 + 2] = radius * s * Math.sin(a);
    }
    var geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    scene.add(new THREE.Points(geo, new THREE.PointsMaterial({color: 0xbfd6ff, size: 1.2, sizeAttenuation: false, transparent: true, opacity: 0.65})));
  }
  function mulberry(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function fallbackMark(body) { body.setAttribute("data-fallback", "canvas"); }
  AV.scene3 = {fitBox: fitBox, fitDrum: fitDrum, texture: canvasTexture, glow: glowSprite, stars: stars, studio: function (st) { return studio(st); }};

  // -- solar system --------------------------------------------------------------------------
  var PLANETS = {
    mercury: {a: 0.387, p: 87.97, r: 0.383, color: "#b5aba0"}, venus: {a: 0.723, p: 224.7, r: 0.949, color: "#e8c98a"},
    earth: {a: 1, p: 365.25, r: 1, color: "#4a90d9"}, mars: {a: 1.524, p: 687, r: 0.532, color: "#d4693c"},
    jupiter: {a: 5.203, p: 4333, r: 11.21, color: "#d8b48a", bands: ["#e7d3b4", "#b98d63", "#f1e3c8", "#a87a54"]},
    saturn: {a: 9.537, p: 10759, r: 9.45, color: "#e3cf9a", bands: ["#efe0b5", "#cdb47f", "#f5ead0"], ring: true},
    uranus: {a: 19.19, p: 30687, r: 4.01, color: "#9ad8e0"}, neptune: {a: 30.07, p: 60190, r: 3.88, color: "#4f6fd8"}
  };
  function orbitRadius(a) { return 6 + 11 * Math.log2(1 + a * 1.4); }
  function planetSize(r) { return 0.7 + 0.95 * Math.log(1 + r); }
  function planetTexture(info) {
    return canvasTexture(256, 128, function (g, w, h) {
      var rnd = mulberry(info.p | 0);
      if (info.bands) {
        for (var y = 0; y < h; y += 4) { g.fillStyle = info.bands[Math.floor(rnd() * info.bands.length)]; g.fillRect(0, y, w, 4 + rnd() * 6); }
      } else {
        g.fillStyle = info.color; g.fillRect(0, 0, w, h);
        for (var i = 0; i < 260; i++) {
          g.fillStyle = (rnd() > 0.5 ? "#ffffff" : "#000000") + "14";
          g.beginPath(); g.arc(rnd() * w, rnd() * h, 2 + rnd() * 10, 0, 7); g.fill();
        }
        if (info === PLANETS.earth) {
          g.fillStyle = "#3f8f5a";
          for (var k = 0; k < 18; k++) { g.beginPath(); g.ellipse(rnd() * w, 20 + rnd() * (h - 40), 8 + rnd() * 26, 5 + rnd() * 14, rnd() * 3, 0, 7); g.fill(); }
          g.fillStyle = "#ffffffcc"; g.fillRect(0, 0, w, 7); g.fillRect(0, h - 7, w, 7);
        }
      }
    });
  }

  function solar(body, spec, ctx) {
    var bodies = spec.bodies || [];
    var ids = bodies.map(function (b) { return b.id; }).filter(function (id) { return PLANETS[id]; });
    var items = bodies.map(function (b) { return {id: b.id, label: b.label, detail: b.detail}; });
    var daysPerSecond = 40, playing = !AV.quiet(), sel = spec.highlight || null, days = 0;
    var bar = AV.controls(body);
    AV.slider(bar, {label: "Days per second", min: 1, max: 400, step: 1, value: daysPerSecond, fmt: function (v) { return AV.fmt(v, 0); },
                    onInput: function (v) { daysPerSecond = v; }});
    var dayLabel = AV.el("span", null, "");
    var play = AV.playButton(bar, function (on) { playing = on; });
    if (!playing) { play.set(false); }
    bar.appendChild(dayLabel);
    function angle(id, i) { return 2 * Math.PI * (days / PLANETS[id].p) + i * 1.7; }
    function readout() { dayLabel.textContent = "Day " + AV.fmt(days, 0) + " · Earth year " + AV.fmt(days / 365.25, 1); }
    if (!AV.webgl()) return solarFallback(body, spec, ctx, ids, items, function () { return {playing: playing, dps: daysPerSecond}; },
                                          function (d) { days = d; readout(); }, function () { return sel; }, function (s) { sel = s; });
    var outer = orbitRadius(Math.max.apply(null, ids.map(function (id) { return PLANETS[id].a; }).concat([1]))) + 3;
    var st = stage3(body, {radius: 95, phi: 1.12, theta: 0.3, auto: 0.03, minR: 6, maxR: 260, fit: fitBox(outer, outer * 0.62)});
    var scene = st.scene;
    scene.add(new THREE.AmbientLight(0xffffff, 0.16));
    var sunLight = new THREE.PointLight(0xfff2d6, 3.2, 0, 0);
    scene.add(sunLight);
    stars(scene, 1800, 900);
    var sun = new THREE.Mesh(new THREE.SphereGeometry(3.2, 48, 32), new THREE.MeshBasicMaterial({color: 0xffc95a}));
    sun.userData.id = "sun";
    scene.add(sun);
    scene.add(glowSprite("#ffb347", 22));
    var meshes = {}, pickable = [sun];
    ids.forEach(function (id, i) {
      var info = PLANETS[id], R = orbitRadius(info.a), size = planetSize(info.r);
      var ring = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(new THREE.Path().absarc(0, 0, R, 0, Math.PI * 2).getSpacedPoints(160)),
                                    new THREE.LineBasicMaterial({color: 0x9fc6e8, transparent: true, opacity: 0.18}));
      ring.rotation.x = Math.PI / 2;
      scene.add(ring);
      var mesh = new THREE.Mesh(new THREE.SphereGeometry(size, 40, 28),
                                new THREE.MeshStandardMaterial({map: planetTexture(info), roughness: 0.85, metalness: 0}));
      mesh.userData.id = id;
      if (info.ring) {
        var tex = canvasTexture(256, 8, function (g, w) {
          for (var x = 0; x < w; x++) { g.fillStyle = "rgba(230,210,160," + (0.25 + 0.5 * Math.abs(Math.sin(x * 0.11))) + ")"; g.fillRect(x, 0, 1, 8); }
        });
        var rg = new THREE.RingGeometry(size * 1.35, size * 2.3, 96);
        var uv = rg.attributes.uv, p = rg.attributes.position;
        for (var k = 0; k < uv.count; k++) {
          var d = Math.hypot(p.getX(k), p.getY(k));
          uv.setXY(k, (d - size * 1.35) / (size * 0.95), 0.5);
        }
        var rmesh = new THREE.Mesh(rg, new THREE.MeshBasicMaterial({map: tex, side: THREE.DoubleSide, transparent: true, depthWrite: false}));
        rmesh.rotation.x = Math.PI / 2 - 0.47;
        mesh.add(rmesh);
      }
      scene.add(mesh);
      meshes[id] = {mesh: mesh, R: R, i: i, size: size};
      pickable.push(mesh);
      var lab = st.label("", function (v) { v.copy(mesh.position); v.y += size + 0.6; });
      items.forEach(function (it) { if (it.id === id) lab.textContent = it.label; });
      meshes[id].label = lab;
    });
    var halo = glowSprite("#8fd6ff", 1);
    halo.visible = false;
    scene.add(halo);
    st.click(function (x, y) {
      var hit = st.pick(x, y, pickable);
      if (hit && items.some(function (it) { return it.id === hit.userData.id; })) ctx.select(hit.userData.id);
    });
    var follow = new THREE.Vector3();
    st.frame(function (dt) {
      if (playing) days += dt * daysPerSecond;
      readout();
      ids.forEach(function (id) {
        var m = meshes[id], a = angle(id, m.i);
        m.mesh.position.set(Math.cos(a) * m.R, 0, -Math.sin(a) * m.R);
        m.mesh.rotation.y += dt * 0.8;
        m.label.classList.toggle("hl", sel === id);
      });
      if (sel && meshes[sel]) {
        var m = meshes[sel];
        halo.visible = true;
        halo.position.copy(m.mesh.position);
        halo.scale.setScalar(m.size * 5);
        follow.copy(m.mesh.position);
        if (!meshes[sel]) sel = null;
        st.cam.target.lerp(follow, Math.min(1, dt * 3));
      } else {
        halo.visible = false;
        st.cam.target.lerp(follow.set(0, 0, 0), Math.min(1, dt * 3));
      }
    });
    st.start();
    return {
      items: items,
      hint: "Select a planet. Drag to turn, scroll to zoom; distances and sizes are compressed to fit.",
      ready: Promise.resolve(),
      focus: function (id) { sel = id === "sun" ? null : id; st.cam.locked = !!sel; st.cam.wantRadius = sel ? 18 + meshes[sel].size * 4 : st.cam.home; },
      reset: function () { sel = null; st.cam.locked = false; st.cam.userZoom = false; st.cam.wantRadius = st.cam.home; st.cam.theta = 0.3; st.cam.phi = 1.12; },
      resize: st.resize,
      dispose: st.dispose
    };
  }

  function solarFallback(body, spec, ctx, ids, items, getState, setDays, getSel, setSel) {
    fallbackMark(body);
    var canvas = AV.canvas(body), g = canvas.getContext("2d"), days = 0, pos = {};
    var loop = AV.loop(function (dt) {
      var s = getState();
      if (s.playing) days += dt * s.dps;
      setDays(days);
      canvas.fit();
      var W = canvas.cssW, H = canvas.cssH, k = Math.min(W, H) / 2 / (orbitRadius(30.07) + 4);
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      var grd = g.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, 40);
      grd.addColorStop(0, "#ffd27a"); grd.addColorStop(1, "#ffb34700");
      g.fillStyle = grd; g.beginPath(); g.arc(W / 2, H / 2, 40, 0, 7); g.fill();
      ids.forEach(function (id, i) {
        var info = PLANETS[id], R = orbitRadius(info.a) * k, a = 2 * Math.PI * days / info.p + i * 1.7;
        g.strokeStyle = "#9fc6e82e"; g.beginPath(); g.arc(W / 2, H / 2, R, 0, 7); g.stroke();
        var x = W / 2 + Math.cos(a) * R, y = H / 2 - Math.sin(a) * R, r = Math.max(2.5, planetSize(info.r) * k * 1.5);
        pos[id] = [x, y];
        g.fillStyle = info.color; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
        if (getSel() === id) { g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, r + 4, 0, 7); g.stroke(); }
        g.fillStyle = "#dce8f3"; g.font = "11px " + AV.FONT; g.textAlign = "center";
        items.forEach(function (it) { if (it.id === id) g.fillText(it.label, x, y - r - 5); });
      });
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      Object.keys(pos).forEach(function (id) { if (Math.hypot(pos[id][0] - x, pos[id][1] - y) < 12) ctx.select(id); });
    });
    return {items: items, hint: "Select a planet. Distances and sizes are compressed to fit.", ready: Promise.resolve(),
            focus: function (id) { setSel(id); }, reset: function () { setSel(null); }, dispose: function () { loop.stop(); }};
  }

  // -- basic 3D shapes --------------------------------------------------------------------------
  function shapeGeometry(kind) {
    switch (kind) {
      case "cube": return new THREE.BoxGeometry(1.6, 1.6, 1.6);
      case "cuboid": return new THREE.BoxGeometry(2.3, 1.2, 1.4);
      case "sphere": return new THREE.SphereGeometry(1.05, 48, 32);
      case "cylinder": return new THREE.CylinderGeometry(0.85, 0.85, 1.9, 48);
      case "cone": return new THREE.ConeGeometry(1, 1.9, 48);
      case "torus": return new THREE.TorusGeometry(0.85, 0.32, 32, 96);
      case "pyramid": return new THREE.ConeGeometry(1.15, 1.7, 4);
      case "prism": return new THREE.CylinderGeometry(1.05, 1.05, 1.7, 3);
      case "tetrahedron": return new THREE.TetrahedronGeometry(1.25);
      case "octahedron": return new THREE.OctahedronGeometry(1.2);
      case "dodecahedron": return new THREE.DodecahedronGeometry(1.1);
      default: return new THREE.IcosahedronGeometry(1.15);
    }
  }
  function shapes(body, spec, ctx) {
    var list = spec.shapes, n = list.length, cols = Math.ceil(Math.sqrt(n * 1.6)), rows = Math.ceil(n / cols), sel = null;
    var items = list.map(function (s, i) { return {id: "shape-" + i, label: s.label, detail: s.detail}; });
    if (!AV.webgl()) return shapesFallback(body, spec, ctx, items, cols, rows);
    var st = stage3(body, {radius: 20, phi: 1.3, theta: 0, fov: 40, minR: 3, maxR: 60, fit: fitBox(cols * 1.8 + 0.4, rows * 1.8 + 0.6, 1.08)});
    var scene = st.scene;
    scene.add(new THREE.HemisphereLight(0xcfe6ff, 0x1a2230, 1.2));
    var key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(5, 8, 6);
    scene.add(key);
    var meshes = [];
    list.forEach(function (s, i) {
      var col = i % cols, row = Math.floor(i / cols), inRow = Math.min(cols, n - row * cols);
      var x = (col - (inRow - 1) / 2) * 3.6, y = ((rows - 1) / 2 - row) * 3.6;
      var color = new THREE.Color(AV.color(i));
      var flat = ["sphere", "torus", "cylinder", "cone"].indexOf(s.shape) < 0;
      var mesh = new THREE.Mesh(shapeGeometry(s.shape), new THREE.MeshStandardMaterial({color: color, roughness: 0.32, metalness: 0.12,
                                transparent: true, opacity: 0.9, flatShading: flat, emissive: color, emissiveIntensity: 0.06}));
      mesh.position.set(x, y, 0);
      mesh.userData.id = "shape-" + i;
      if (flat) {
        mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 20),
                                        new THREE.LineBasicMaterial({color: 0xffffff, transparent: true, opacity: 0.55})));
      }
      scene.add(mesh);
      meshes.push(mesh);
      st.label(s.label, function (v) { v.set(x, y - 1.75, 0); });
    });
    st.click(function (x, y) { var hit = st.pick(x, y, meshes); if (hit) ctx.select(hit.userData.id); });
    st.frame(function (dt) {
      meshes.forEach(function (m, i) {
        if (!AV.quiet()) { m.rotation.y += dt * 0.45; m.rotation.x = 0.35 + Math.sin(performance.now() / 2400 + i) * 0.15; }
        var on = sel === m.userData.id;
        m.material.emissiveIntensity += ((on ? 0.45 : 0.06) - m.material.emissiveIntensity) * Math.min(1, dt * 8);
        var sc = on ? 1.12 : 1;
        m.scale.setScalar(m.scale.x + (sc - m.scale.x) * Math.min(1, dt * 8));
      });
    });
    st.start();
    return {items: items, hint: "Select a shape. Drag to turn, scroll to zoom.", ready: Promise.resolve(),
            focus: function (id) { sel = id; }, reset: function () { sel = null; }, resize: st.resize, dispose: st.dispose};
  }
  function shapesFallback(body, spec, ctx, items, cols, rows) {
    fallbackMark(body);
    var canvas = AV.canvas(body), g = canvas.getContext("2d"), sel = null, centers = [];
    var edges = spec.shapes.map(function (s) {
      var smooth = {sphere: new THREE.SphereGeometry(1.05, 14, 9), torus: new THREE.TorusGeometry(0.85, 0.32, 8, 18),
                    cylinder: new THREE.CylinderGeometry(0.85, 0.85, 1.9, 16, 1), cone: new THREE.ConeGeometry(1, 1.9, 16, 1)}[s.shape];
      var geo = smooth ? new THREE.WireframeGeometry(smooth) : new THREE.EdgesGeometry(shapeGeometry(s.shape), 20);
      var p = geo.attributes.position, out = [];
      for (var i = 0; i < p.count; i++) out.push([p.getX(i), p.getY(i), p.getZ(i)]);
      return out;
    });
    var t = 0;
    var loop = AV.loop(function (dt) {
      if (!AV.quiet()) t += dt;
      canvas.fit();
      var W = canvas.cssW, H = canvas.cssH, cw = W / cols, ch = H / rows, k = Math.min(cw, ch) * 0.26;
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      centers = [];
      edges.forEach(function (pts, i) {
        var col = i % cols, row = Math.floor(i / cols), cx = cw * (col + 0.5), cy = ch * (row + 0.45);
        centers.push([cx, cy]);
        var a = t * 0.6 + i, b = 0.45, ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
        g.strokeStyle = sel === "shape-" + i ? "#ffffff" : AV.color(i);
        g.lineWidth = 1.3;
        g.beginPath();
        for (var j = 0; j < pts.length; j += 2) {
          [pts[j], pts[j + 1]].forEach(function (q, m) {
            var x = q[0] * ca + q[2] * sa, z = -q[0] * sa + q[2] * ca, y = q[1] * cb - z * sb, z2 = q[1] * sb + z * cb;
            var s = 4 / (4 + z2 * 0.6), X = cx + x * k * s, Y = cy - y * k * s;
            if (m === 0) g.moveTo(X, Y); else g.lineTo(X, Y);
          });
        }
        g.stroke();
        g.fillStyle = "#dce8f3"; g.font = "12px " + AV.FONT; g.textAlign = "center";
        g.fillText(items[i].label, cx, cy + k * 1.9);
      });
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      centers.forEach(function (c, i) { if (Math.hypot(c[0] - x, c[1] - y) < 60) ctx.select("shape-" + i); });
    });
    return {items: items, hint: "Select a shape.", ready: Promise.resolve(), focus: function (id) { sel = id; },
            reset: function () { sel = null; }, dispose: function () { loop.stop(); }};
  }

  // -- atom (Bohr model) ------------------------------------------------------------------------
  function atomItems(a) {
    var items = [{id: "nucleus", label: "Nucleus", detail: a.protons + " protons and " + a.neutrons + " neutrons"}];
    a.shells.forEach(function (n, i) {
      items.push({id: "shell-" + i, label: "Shell " + (i + 1), detail: n + " electron" + (n === 1 ? "" : "s") + " in shell " + "KLMNOPQ"[i]});
    });
    return items;
  }
  function atom(body, spec, ctx) {
    var a = spec.atom, items = atomItems(a), sel = null;
    if (!AV.webgl()) return atomFallback(body, spec, ctx, items);
    var outerR = Math.cbrt(Math.min(80, a.protons + a.neutrons)) * 0.36 + 1.6 + (a.shells.length - 1) * 1.25 + 0.4;
    var st = stage3(body, {radius: 7 + a.shells.length * 3.4, phi: 1.1, auto: 0.12, minR: 4, maxR: 80, fit: fitBox(outerR, outerR, 1.15)});
    var scene = st.scene;
    scene.add(new THREE.AmbientLight(0xffffff, 0.5));
    var light = new THREE.DirectionalLight(0xffffff, 2.4);
    light.position.set(4, 6, 8);
    scene.add(light);
    var nucleus = new THREE.Group(), total = Math.min(80, a.protons + a.neutrons), pr = Math.round(total * a.protons / (a.protons + a.neutrons));
    var ballR = 0.32, packR = Math.cbrt(total) * 0.36;
    var pGeo = new THREE.SphereGeometry(ballR, 20, 14);
    var pMat = new THREE.MeshStandardMaterial({color: 0xff7a6b, roughness: 0.4}), nMat = new THREE.MeshStandardMaterial({color: 0x9fb3c8, roughness: 0.4});
    for (var i = 0; i < total; i++) {
      var y = 1 - 2 * (i + 0.5) / total, r = Math.sqrt(1 - y * y), th = i * 2.399963;
      var isP = Math.floor((i + 1) * pr / total) > Math.floor(i * pr / total);
      var m = new THREE.Mesh(pGeo, isP ? pMat : nMat);
      var rr = packR * Math.cbrt((i + 1) / total);
      m.position.set(Math.cos(th) * r * rr, y * rr, Math.sin(th) * r * rr);
      m.userData.id = "nucleus";
      nucleus.add(m);
    }
    scene.add(nucleus);
    scene.add(glowSprite("#ff9a7a", packR * 7));
    var electrons = [], rings = [], eGeo = new THREE.SphereGeometry(0.16, 14, 10);
    a.shells.forEach(function (count, si) {
      var R = packR + 1.6 + si * 1.25, tilt = new THREE.Euler(0.4 + si * 0.55, si * 0.9, 0);
      var ring = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(new THREE.Path().absarc(0, 0, R, 0, Math.PI * 2).getSpacedPoints(140)),
                                    new THREE.LineBasicMaterial({color: 0x8fd6ff, transparent: true, opacity: 0.28}));
      var holder = new THREE.Group();
      holder.rotation.copy(tilt);
      holder.add(ring);
      ring.userData.id = "shell-" + si;
      scene.add(holder);
      rings.push(ring);
      for (var e = 0; e < count; e++) {
        var em = new THREE.Mesh(eGeo, new THREE.MeshBasicMaterial({color: 0x9fe0ff}));
        em.userData = {id: "shell-" + si, R: R, phase: 2 * Math.PI * e / count, speed: 1.3 / (1 + si * 0.55)};
        holder.add(em);
        electrons.push(em);
      }
    });
    st.label(a.symbol + " · " + a.name, function (v) { v.set(0, -packR - 0.6, 0); }, "hl");
    var t = 0;
    st.frame(function (dt) {
      if (!AV.quiet()) t += dt;
      electrons.forEach(function (em) {
        var ang = em.userData.phase + t * em.userData.speed;
        em.position.set(Math.cos(ang) * em.userData.R, Math.sin(ang) * em.userData.R, 0);
        em.scale.setScalar(sel === em.userData.id ? 1.6 : 1);
      });
      rings.forEach(function (r) { r.material.opacity = sel === r.userData.id ? 0.85 : 0.28; });
      nucleus.scale.setScalar(sel === "nucleus" ? 1.15 : 1);
    });
    st.click(function (x, y) { var hit = st.pick(x, y, nucleus.children.concat(electrons)); if (hit) ctx.select(hit.userData.id); });
    st.start();
    return {items: items, hint: "Select the nucleus or a shell. Drag to turn; the Bohr model is a simplified picture.", ready: Promise.resolve(),
            focus: function (id) { sel = id; }, reset: function () { sel = null; }, resize: st.resize, dispose: st.dispose};
  }
  function atomFallback(body, spec, ctx, items) {
    fallbackMark(body);
    var a = spec.atom, canvas = AV.canvas(body), g = canvas.getContext("2d"), sel = null, t = 0;
    var loop = AV.loop(function (dt) {
      if (!AV.quiet()) t += dt;
      canvas.fit();
      var W = canvas.cssW, H = canvas.cssH, cx = W / 2, cy = H / 2, step = Math.min(W, H) / 2 / (a.shells.length + 1.6);
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      g.fillStyle = sel === "nucleus" ? "#ffb3a6" : "#ff7a6b"; g.beginPath(); g.arc(cx, cy, step * 0.55, 0, 7); g.fill();
      g.fillStyle = "#0b0f13"; g.font = "600 13px " + AV.FONT; g.textAlign = "center"; g.fillText(a.symbol, cx, cy + 4);
      a.shells.forEach(function (n, si) {
        var R = step * (si + 1.3);
        g.strokeStyle = sel === "shell-" + si ? "#8fd6ffdd" : "#8fd6ff44"; g.lineWidth = 1.2; g.beginPath(); g.arc(cx, cy, R, 0, 7); g.stroke();
        for (var e = 0; e < n; e++) {
          var ang = 2 * Math.PI * e / n + t * 1.2 / (1 + si * 0.5);
          g.fillStyle = "#9fe0ff"; g.beginPath(); g.arc(cx + Math.cos(ang) * R, cy + Math.sin(ang) * R, 3.4, 0, 7); g.fill();
        }
      });
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 2;
      var step = Math.min(r.width, r.height) / 2 / (a.shells.length + 1.6), d = Math.hypot(x, y);
      if (d < step * 0.6) { ctx.select("nucleus"); return; }
      var si = Math.round(d / step - 1.3);
      if (si >= 0 && si < a.shells.length) ctx.select("shell-" + si);
    });
    return {items: items, hint: "Select the nucleus or a shell.", ready: Promise.resolve(),
            focus: function (id) { sel = id; }, reset: function () { sel = null; }, dispose: function () { loop.stop(); }};
  }

  // -- studio light shared by the molecule and the 3D model -------------------------------------
  /* A small photo studio (a dark room with a few soft light panels) baked into an environment map,
     so glossy, metal and glass finishes have something to reflect. Built in the page, nothing loaded. */
  function studio(st) {
    try {
      var env = new THREE.Scene();
      env.add(new THREE.Mesh(new THREE.BoxGeometry(12, 8, 12), new THREE.MeshBasicMaterial({color: 0x1b2128, side: THREE.BackSide})));
      [[5, 2.4, 0, 3.9, 0, 5.5], [3, 3, -5.9, 0.8, 1.5, 2.4], [2.4, 3, 5.9, 1.2, -1, 1.8], [5, 1.2, 0, 0.6, -5.9, 1.4],
       [4, 1, 0, -1.2, 5.9, 0.7]].forEach(function (p) {
        var m = new THREE.MeshBasicMaterial({color: 0xffffff, side: THREE.DoubleSide});
        m.color.setScalar(p[5]);
        var panel = new THREE.Mesh(new THREE.PlaneGeometry(p[0], p[1]), m);
        panel.position.set(p[2], p[3], p[4]);
        panel.lookAt(0, 0, 0);
        env.add(panel);
      });
      var pm = new THREE.PMREMGenerator(st.renderer);
      var target = pm.fromScene(env, 0.04);
      pm.dispose();
      env.traverse(function (o) { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
      st.scene.environment = target.texture;
      st.scene.userData.envTarget = target;
    } catch (e) { /* the scene lights still work without reflections */ }
    st.renderer.toneMapping = THREE.NeutralToneMapping;
  }
  /* The light that follows the view, so the side facing the user is always lit. */
  function headlight(st, intensity) {
    var l = new THREE.DirectionalLight(0xffffff, intensity);
    l.position.set(3, 4, 6);
    st.camera.add(l);
    st.scene.add(st.camera);
    return l;
  }

  // -- molecule: ball and stick, or space filling ----------------------------------------------
  /* CPK colours (the Jmol palette, carbon lifted a little for the dark stage) and van der Waals radii. */
  var CPK = {H: "#e8eef4", C: "#8f9aa6", N: "#3f6cf5", O: "#ff3b30", F: "#90e050", Cl: "#1ff01f", Br: "#b3412f",
             I: "#9b3fc4", S: "#ffd83a", P: "#ff8000", B: "#ffb5b5", Si: "#f0c8a0", Se: "#ffa100", Na: "#ab5cf2",
             K: "#8f40d4", Li: "#cc80ff", Mg: "#8aff00", Ca: "#3dff00", Al: "#bfa6a6", Fe: "#e06633", Cu: "#c88033",
             Zn: "#7d80b0", He: "#d9ffff", Ne: "#b3e3f5", Ar: "#80d1e3", Kr: "#5cb8d1", Xe: "#429eb0", As: "#bd80e3"};
  var VDW = {H: 1.2, C: 1.7, N: 1.55, O: 1.52, F: 1.47, Cl: 1.75, Br: 1.85, I: 1.98, S: 1.8, P: 1.8, B: 1.92, Si: 2.1,
             Se: 1.9, Na: 2.27, K: 2.75, Li: 1.82, Mg: 1.73, Ca: 2.31, Al: 1.84, Fe: 2.0, Cu: 1.4, Zn: 1.39, He: 1.4,
             Ne: 1.54, Ar: 1.88, Kr: 2.02, Xe: 2.16, As: 1.85};
  var BOND_SIGN = {1: "\u2013", 1.5: "\u22ef", 2: "=", 3: "\u2261"};
  function cpk(el) { return CPK[el] || "#ff6fb5"; }
  function vdw(el) { return VDW[el] || 1.8; }
  function ballR(el) { return el === "H" ? 0.24 : 0.2 + 0.11 * vdw(el); }
  function atomText(a) {
    var c = a.charge || 0, sup = {2: "\u00b2", 3: "\u00b3", 4: "\u2074"};
    return a.el + (c ? (sup[Math.abs(c)] || "") + (c > 0 ? "\u207a" : "\u207b") : "");
  }

  function molecule(body, spec, ctx) {
    var mol = spec.molecule, atoms = mol.atoms, bonds = mol.bonds, sel = null, mode = "ball", hovered = null;
    var items = mol.legend.map(function (x) { return {id: x.id, label: x.label, detail: x.detail}; });
    var names = {};
    items.forEach(function (it) { if (it.id.indexOf("el-") === 0) names[it.id.slice(3)] = it.label; });
    var c = [0, 0, 0];
    atoms.forEach(function (a) { c[0] += a.x; c[1] += a.y; c[2] += a.z; });
    var P = atoms.map(function (a) {
      return new THREE.Vector3(a.x - c[0] / atoms.length, a.y - c[1] / atoms.length, a.z - c[2] / atoms.length);
    });
    var nb = atoms.map(function () { return []; });
    bonds.forEach(function (b, k) { nb[b.a].push([b.b, b.order, k]); nb[b.b].push([b.a, b.order, k]); });
    var Rb = 1, Rf = 1, Yb = 0.5, Yf = 0.5;
    P.forEach(function (p, i) {
      var el = atoms[i].el;
      Rb = Math.max(Rb, p.length() + ballR(el)); Rf = Math.max(Rf, p.length() + vdw(el));
      Yb = Math.max(Yb, Math.abs(p.y) + ballR(el)); Yf = Math.max(Yf, Math.abs(p.y) + vdw(el));
    });
    function bondText(b) { return atoms[b.a].el + BOND_SIGN[b.order] + atoms[b.b].el; }
    function atomInfo(i) {
      var count = {}, order = [];
      nb[i].forEach(function (x) {
        var t = atoms[i].el + BOND_SIGN[x[1]] + atoms[x[0]].el;
        if (!count[t]) order.push(t);
        count[t] = (count[t] || 0) + 1;
      });
      var head = (names[atoms[i].el] || atoms[i].el) + (atoms[i].charge ? " " + atomText(atoms[i]).slice(atoms[i].el.length) : "");
      return [head, order.map(function (t) { return t + (count[t] > 1 ? " \u00d7" + count[t] : ""); }).join(", ")];
    }
    var bar = AV.controls(body);
    AV.segmented(bar, [["ball", "Ball and stick"], ["fill", "Space filling"]], mode, function (m) {
      mode = m;
      if (inst.restyle) inst.restyle();
    });
    var inst = {items: items, ready: Promise.resolve(),
                hint: "Select an element or the bonds. Drag to turn, scroll to zoom; point at an atom or a bond to read it."};
    if (!AV.webgl()) return moleculeFallback(body, inst, ctx, P, atoms, bonds, Rf, function () { return mode; });
    var st = stage3(body, {radius: Rb * 3, phi: 1.32, theta: 0.35, auto: 0.22, minR: 1.5, maxR: Rf * 12, fov: 40,
                           fit: function (aspect, tanHalf) {
                             // turning about the vertical axis sweeps the full radius sideways, the height stays
                             var R = mode === "fill" ? Rf : Rb, Y = mode === "fill" ? Yf : Yb;
                             return fitBox(R, Math.min(R, Y + 0.25 * R), 1.06)(aspect, tanHalf);
                           }});
    var readout = AV.el("div", "av-readout");
    body.appendChild(readout);
    var scene = st.scene;
    studio(st);
    scene.add(new THREE.HemisphereLight(0xdfeeff, 0x202833, 1.0));
    headlight(st, 2.1);
    var rim = new THREE.DirectionalLight(0x9fd0ff, 0.7);
    rim.position.set(-6, 3, -7);
    scene.add(rim);
    var mats = {};
    function matsFor(el) {
      if (!mats[el]) {
        var base = new THREE.Color(cpk(el));
        mats[el] = {base: base, k: 1, e: 0, bk: 1, be: 0, tk: 1, te: 0, tbk: 1, tbe: 0,
                    atom: new THREE.MeshPhysicalMaterial({color: base.clone(), roughness: 0.34, metalness: 0, clearcoat: 0.6,
                                                          clearcoatRoughness: 0.25, emissive: base.clone(), emissiveIntensity: 0}),
                    bond: new THREE.MeshStandardMaterial({color: base.clone(), roughness: 0.42, metalness: 0.05,
                                                          emissive: base.clone(), emissiveIntensity: 0})};
      }
      return mats[el];
    }
    var ball = new THREE.SphereGeometry(1, 36, 24), stick = new THREE.CylinderGeometry(1, 1, 1, 16, 1);
    var balls = atoms.map(function (a, i) {
      var m = new THREE.Mesh(ball, matsFor(a.el).atom);
      m.position.copy(P[i]);
      m.userData = {kind: "atom", i: i, r: ballR(a.el), fill: vdw(a.el)};
      m.scale.setScalar(m.userData.r);
      scene.add(m);
      return m;
    });
    var sticks = [], UP = new THREE.Vector3(0, 1, 0);
    function rod(p, q, r, mat, k) {
      var d = new THREE.Vector3().subVectors(q, p), len = d.length();
      if (len < 1e-6) return;
      var m = new THREE.Mesh(stick, mat);
      m.position.copy(p).addScaledVector(d, 0.5);
      m.quaternion.setFromUnitVectors(UP, d.multiplyScalar(1 / len));
      m.scale.set(r, len, r);
      m.userData = {kind: "bond", k: k};
      scene.add(m);
      sticks.push(m);
    }
    /* Which way the extra lines of a double, triple or aromatic bond go: in the plane of a neighbouring
       atom (into the ring for an aromatic bond), so a C=O lies flat in a flat molecule. */
    function side(i, j, aromatic) {
      var axis = new THREE.Vector3().subVectors(P[j], P[i]).normalize(), out = new THREE.Vector3(), cands = [];
      [[i, j], [j, i]].forEach(function (e) {
        nb[e[0]].forEach(function (x) { if (x[0] !== e[1] && (!aromatic || x[1] === 1.5)) cands.push([x[0], e[0]]); });
      });
      for (var k = 0; k < cands.length; k++) {
        out.subVectors(P[cands[k][0]], P[cands[k][1]]);
        out.addScaledVector(axis, -out.dot(axis));
        if (out.length() > 0.15) return out.normalize();
      }
      out.set(0, 0, 1).cross(axis);
      if (out.length() < 0.2) out.set(1, 0, 0).cross(axis);
      return out.normalize();
    }
    bonds.forEach(function (b, k) {
      var pa = P[b.a], pb = P[b.b], ma = matsFor(atoms[b.a].el).bond, mb = matsFor(atoms[b.b].el).bond;
      function line(off, r, from, to) {      // one line of the bond, coloured half by each atom
        var p = pa.clone().lerp(pb, from).add(off), q = pa.clone().lerp(pb, to).add(off);
        var mid = pa.clone().lerp(pb, 0.5).add(off);
        rod(p, mid, r, ma, k);
        rod(mid, q, r, mb, k);
      }
      var zero = new THREE.Vector3(), s;
      if (b.order === 1) {
        line(zero, 0.085, 0, 1);
      } else if (b.order === 1.5) {
        line(zero, 0.08, 0, 1);
        line(side(b.a, b.b, true).multiplyScalar(0.17), 0.045, 0.22, 0.78);
      } else if (b.order === 2) {
        s = side(b.a, b.b, false).multiplyScalar(0.09);
        line(s, 0.058, 0, 1);
        line(s.clone().negate(), 0.058, 0, 1);
      } else {
        s = side(b.a, b.b, false).multiplyScalar(0.14);
        line(zero, 0.05, 0, 1);
        line(s, 0.045, 0, 1);
        line(s.clone().negate(), 0.045, 0, 1);
      }
    });
    // element symbols on the atoms: every atom of a small molecule, otherwise the ones that are not C or H
    var many = atoms.length > 14, cam = new THREE.Vector3(), seg = new THREE.Vector3(), oc = new THREE.Vector3();
    function front(i, v) {
      var b = balls[i];
      return v.copy(st.camera.position).sub(b.position).normalize().multiplyScalar(b.scale.x * 1.02).add(b.position);
    }
    var labels = atoms.map(function (a, i) {
      var div = st.label(atomText(a), function (v) { front(i, v); }, "av-atom", true);
      return {div: div, i: i, hidden: null};
    });
    function wanted(i) {
      var el = atoms[i].el;
      if (sel && sel.indexOf("el-") === 0) return sel === "el-" + el;
      return !many || (el !== "C" && el !== "H") || hovered === i;
    }
    /* A label shows only if no other ball sits between it and the camera. */
    function occluded(i) {
      cam.copy(st.camera.position);
      front(i, seg).sub(cam);
      var len = seg.length();
      if (len < 1e-6) return false;
      seg.multiplyScalar(1 / len);
      for (var k = 0; k < balls.length; k++) {
        if (k === i) continue;
        var r = balls[k].scale.x;
        oc.subVectors(balls[k].position, cam);
        var t = oc.dot(seg);
        if (t < 0 || t > len) continue;
        if (oc.lengthSq() - t * t < r * r * 0.8) return true;
      }
      return false;
    }
    function targets() {
      Object.keys(mats).forEach(function (el) {
        var m = mats[el], on = sel === "el-" + el, all = sel === "bonds";
        m.tk = !sel || on ? 1 : 0.36;
        m.te = on ? 0.34 : 0;
        m.tbk = !sel || on || all ? 1 : 0.36;
        m.tbe = on || all ? 0.3 : 0;
      });
    }
    function setReadout(lines) {
      readout.textContent = "";
      (lines || []).forEach(function (t) { if (t) readout.appendChild(AV.el("div", null, t)); });
    }
    function pickable() { return mode === "ball" ? balls.concat(sticks) : balls; }
    st.hover(function (x, y) {
      var hit = x === null ? null : st.pick(x, y, pickable());
      hovered = hit && hit.userData.kind === "atom" ? hit.userData.i : null;
      st.canvas.style.cursor = hit ? "pointer" : "grab";
      if (!hit) { setReadout(null); return; }
      if (hit.userData.kind === "atom") { setReadout(atomInfo(hit.userData.i)); return; }
      var b = bonds[hit.userData.k];
      setReadout([bondText(b) + " \u00b7 " + AV.fmt(P[b.a].distanceTo(P[b.b]), 2) + " \u00c5"]);
    });
    st.click(function (x, y) {
      var hit = st.pick(x, y, pickable());
      if (!hit) return;
      ctx.select(hit.userData.kind === "atom" ? "el-" + atoms[hit.userData.i].el : "bonds");
    });
    var frameNo = 0;
    st.frame(function (dt) {
      var a = Math.min(1, dt * 8);
      Object.keys(mats).forEach(function (el) {
        var m = mats[el];
        m.k += (m.tk - m.k) * a; m.e += (m.te - m.e) * a; m.bk += (m.tbk - m.bk) * a; m.be += (m.tbe - m.be) * a;
        m.atom.color.copy(m.base).multiplyScalar(m.k);
        m.atom.emissiveIntensity = m.e;
        m.bond.color.copy(m.base).multiplyScalar(m.bk);
        m.bond.emissiveIntensity = m.be;
      });
      balls.forEach(function (b) {
        var want = (mode === "fill" ? b.userData.fill : b.userData.r) * (sel === "el-" + atoms[b.userData.i].el ? 1.12 : 1);
        b.scale.setScalar(b.scale.x + (want - b.scale.x) * a);
      });
      sticks.forEach(function (s) { s.visible = mode === "ball"; });
      if (frameNo++ % 3 === 0) {
        labels.forEach(function (l) {
          var hide = !wanted(l.i) || occluded(l.i);
          if (hide !== l.hidden) { l.div.style.visibility = hide ? "hidden" : "visible"; l.hidden = hide; }
        });
      }
    });
    st.start();
    inst.restyle = function () { st.resize(); };
    inst.focus = function (id) { sel = id; targets(); };
    inst.reset = function () {
      sel = null; targets();
      st.cam.userZoom = false; st.cam.wantRadius = st.cam.home; st.cam.theta = 0.35; st.cam.phi = 1.32;
    };
    inst.snapshot = function () { return {style: mode}; };
    inst.resize = st.resize;
    inst.dispose = st.dispose;
    return inst;
  }
  function moleculeFallback(body, inst, ctx, P, atoms, bonds, R, getMode) {
    fallbackMark(body);
    var canvas = AV.canvas(body), g = canvas.getContext("2d"), sel = null, t = 0, proj = [];
    var loop = AV.loop(function (dt) {
      if (!AV.quiet()) t += dt * 0.35;
      canvas.fit();
      var W = canvas.cssW, H = canvas.cssH, k = Math.min(W, H) / 2 / (R * 1.08), ca = Math.cos(t), sa = Math.sin(t);
      var fill = getMode() === "fill";
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      proj = P.map(function (p, i) {
        return {i: i, x: W / 2 + (p.x * ca + p.z * sa) * k, y: H / 2 - p.y * k, z: -p.x * sa + p.z * ca,
                r: (fill ? vdw(atoms[i].el) : ballR(atoms[i].el)) * k};
      });
      function dim(el) { return sel && sel !== "el-" + el ? 0.35 : 1; }
      if (!fill) {
        g.lineCap = "round";
        g.lineWidth = Math.max(1.5, k * 0.16);
        bonds.forEach(function (b) {
          var A = proj[b.a], B = proj[b.b], mx = (A.x + B.x) / 2, my = (A.y + B.y) / 2;
          [[A, atoms[b.a].el], [B, atoms[b.b].el]].forEach(function (e) {
            g.globalAlpha = sel === "bonds" ? 1 : dim(e[1]);
            g.strokeStyle = cpk(e[1]);
            g.beginPath(); g.moveTo(e[0].x, e[0].y); g.lineTo(mx, my); g.stroke();
          });
        });
      }
      proj.slice().sort(function (a, b) { return a.z - b.z; }).forEach(function (q) {
        var el = atoms[q.i].el, grd = g.createRadialGradient(q.x - q.r * 0.35, q.y - q.r * 0.35, q.r * 0.1, q.x, q.y, q.r);
        grd.addColorStop(0, "#ffffff"); grd.addColorStop(0.3, cpk(el)); grd.addColorStop(1, "#1a1f26");
        g.globalAlpha = sel === "bonds" ? 0.35 : dim(el);
        g.fillStyle = grd; g.beginPath(); g.arc(q.x, q.y, q.r, 0, 7); g.fill();
        if ((el !== "C" && el !== "H") || atoms.length <= 14) {
          g.fillStyle = "#0b0f13"; g.font = "600 11px " + AV.FONT; g.textAlign = "center"; g.fillText(atomText(atoms[q.i]), q.x, q.y + 4);
        }
      });
      g.globalAlpha = 1;
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, best = null;
      proj.forEach(function (q) { if (Math.hypot(q.x - x, q.y - y) <= q.r && (!best || q.z > best.z)) best = q; });
      if (best) ctx.select("el-" + atoms[best.i].el);
    });
    inst.hint = "Select an element or the bonds.";
    inst.focus = function (id) { sel = id; };
    inst.reset = function () { sel = null; };
    inst.dispose = function () { loop.stop(); };
    return inst;
  }

  // -- a 3D model built from typed solids ---------------------------------------------------------
  var D2R = Math.PI / 180;
  /* The axis of a round solid: the size that differs from the other two (a 4 x 1 x 1 cylinder lies
     along x, a 2 x 0.5 x 2 one stands as a disc); y when nothing stands out. */
  function axisOf(s) {
    var best = 1, score = 0.15;
    for (var k = 0; k < 3; k++) {
      var a = s[(k + 1) % 3], b = s[(k + 2) % 3];
      if (Math.abs(a - b) > 0.25 * Math.max(a, b)) continue;
      var v = Math.abs(Math.log(s[k] / ((a + b) / 2)));
      if (v > score) { best = k; score = v; }
    }
    return best;
  }
  /* Centre a geometry on the origin and scale it to a 1 x 1 x 1 box, so a part's size is its box. */
  function unitize(g) {
    g.computeBoundingBox();
    var b = g.boundingBox, c = new THREE.Vector3(), s = new THREE.Vector3();
    b.getCenter(c);
    b.getSize(s);
    g.translate(-c.x, -c.y, -c.z);
    g.scale(1 / Math.max(s.x, 1e-6), 1 / Math.max(s.y, 1e-6), 1 / Math.max(s.z, 1e-6));
    return g;
  }
  function rainbow(g, hue) {
    var p = g.attributes.position, col = new Float32Array(p.count * 3), c = new THREE.Color();
    g.computeBoundingBox();
    var lo = g.boundingBox.min.y, span = Math.max(1e-6, g.boundingBox.max.y - lo);
    for (var i = 0; i < p.count; i++) {
      var h = hue ? hue(p.getX(i), p.getY(i), p.getZ(i)) : 0.78 * (p.getY(i) - lo) / span;
      c.setHSL(h, 0.85, 0.56, THREE.SRGBColorSpace);
      col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
    }
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  }
  function partGeometry(shape, size, colored) {
    var ax = axisOf(size), g, flat = false, hue = null;
    var cross = ax === 0 ? (size[1] + size[2]) / 2 : ax === 1 ? (size[0] + size[2]) / 2 : (size[0] + size[1]) / 2;
    function around(x, y, z) { return (Math.atan2(z, x) / (2 * Math.PI) + 1) % 1; }
    switch (shape) {
      case "box": g = new THREE.BoxGeometry(1, 1, 1); flat = true; ax = 1; break;
      case "sphere": g = new THREE.SphereGeometry(0.5, 48, 32); ax = 1; break;
      case "cylinder": g = new THREE.CylinderGeometry(0.5, 0.5, 1, 48); break;
      case "cone": g = new THREE.ConeGeometry(0.5, 1, 48); break;
      case "capsule": g = new THREE.CapsuleGeometry(0.5, Math.max(0, size[ax] / Math.max(cross, 1e-6) - 1), 12, 32); break;
      case "pyramid": g = new THREE.ConeGeometry(Math.SQRT1_2, 1, 4); g.rotateY(Math.PI / 4); flat = true; break;
      case "prism":                                 // a roof: base at the bottom, ridge on top, through the depth
        g = new THREE.ExtrudeGeometry(new THREE.Shape([new THREE.Vector2(-0.5, -0.5), new THREE.Vector2(0.5, -0.5),
                                                       new THREE.Vector2(0, 0.5)]), {depth: 1, bevelEnabled: false});
        flat = true; ax = 1;
        break;
      case "hemisphere": g = new THREE.SphereGeometry(0.5, 48, 20, 0, Math.PI * 2, 0, Math.PI / 2); break;
      case "torus": g = new THREE.TorusGeometry(0.36, 0.14, 32, 96); g.rotateX(Math.PI / 2); hue = around; break;
      case "torus_knot":
        g = new THREE.TorusKnotGeometry(0.34, 0.1, 220, 24); ax = 1;
        hue = function (x, y) { return (Math.atan2(y, x) / (2 * Math.PI) + 1) % 1; };
        break;
      case "tetrahedron": g = new THREE.TetrahedronGeometry(0.5); flat = true; ax = 1; break;
      case "octahedron": g = new THREE.OctahedronGeometry(0.5); flat = true; ax = 1; break;
      case "dodecahedron": g = new THREE.DodecahedronGeometry(0.5); flat = true; ax = 1; break;
      default: g = new THREE.IcosahedronGeometry(0.5); flat = true; ax = 1;
    }
    if (colored) rainbow(g, hue);
    if (ax === 0) g.rotateZ(-Math.PI / 2);
    else if (ax === 2) g.rotateX(Math.PI / 2);
    return {geo: unitize(g), flat: flat};
  }
  function finishMaterial(finish, color, flat) {
    var multi = color === "rainbow", c = new THREE.Color(multi ? "#ffffff" : color);
    var o = {color: c, vertexColors: multi, flatShading: flat};
    if (finish === "glow") return new THREE.MeshBasicMaterial({color: c, vertexColors: multi});
    if (finish === "metal") { o.metalness = 1; o.roughness = 0.26; return new THREE.MeshPhysicalMaterial(o); }
    if (finish === "glass") {
      o.roughness = 0.05; o.transmission = 1; o.thickness = 0.6; o.ior = 1.45; o.attenuationColor = c.clone();
      o.attenuationDistance = 2.5; o.envMapIntensity = 1.2;
      return new THREE.MeshPhysicalMaterial(o);
    }
    if (finish === "glossy") { o.roughness = 0.22; o.clearcoat = 1; o.clearcoatRoughness = 0.08; return new THREE.MeshPhysicalMaterial(o); }
    o.roughness = 0.78; o.metalness = 0;
    return new THREE.MeshStandardMaterial(o);
  }

  function model(body, spec, ctx) {
    var parts = spec.parts, motion = spec.motion || "none", sel = null, hoverId = null, first = {}, items = [];
    parts.forEach(function (p, i) {
      if (first[p.label] == null) { first[p.label] = i; items.push({id: "part-" + i, label: p.label, detail: p.detail || p.label}); }
    });
    var inst = {items: items, ready: Promise.resolve(), hint: "Select a part. Drag to turn, scroll to zoom."};
    if (!AV.webgl()) return modelFallback(body, inst, ctx, parts, first);
    var pivot = new THREE.Group(), inner = new THREE.Group(), meshes = [], halos = [];
    pivot.add(inner);
    parts.forEach(function (p, i) {
      var made = partGeometry(p.shape, p.size, p.color === "rainbow");
      var m = new THREE.Mesh(made.geo, finishMaterial(p.finish || "matte", p.color, made.flat));
      m.position.set(p.position[0], p.position[1], p.position[2]);
      m.scale.set(p.size[0], p.size[1], p.size[2]);
      if (p.rotation) m.rotation.set(p.rotation[0] * D2R, p.rotation[1] * D2R, p.rotation[2] * D2R);
      if (p.shape === "hemisphere") m.material.side = THREE.DoubleSide;
      m.castShadow = p.finish !== "glass" && p.finish !== "glow";
      m.receiveShadow = true;
      m.userData = {id: "part-" + first[p.label], e: 0, base: m.scale.clone(),
                    tint: new THREE.Color(p.color === "rainbow" ? "#ffffff" : p.color)};
      inner.add(m);
      meshes.push(m);
      if (p.finish === "glow") {
        var halo = glowSprite(p.color === "rainbow" ? "#ffffff" : p.color, 1);
        halo.position.copy(m.position);
        halo.scale.setScalar(Math.max(p.size[0], p.size[1], p.size[2]) * 2.2);
        halo.userData.base = halo.scale.x;
        halo.userData.id = m.userData.id;
        inner.add(halo);
        halos.push(halo);
      }
    });
    pivot.updateMatrixWorld(true);
    var box = new THREE.Box3();
    meshes.forEach(function (m) { box.expandByObject(m); });
    var size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    inner.position.set(-centre.x, -centre.y, -centre.z);
    var hx = Math.max(0.5, Math.hypot(size.x, size.z) / 2), hy = Math.max(0.5, size.y / 2), R = Math.hypot(hx, hy);
    // On screen the model is as tall as its height seen at the camera's elevation plus its depth seen from above.
    var PHI = 1.2, tall = hy * Math.sin(PHI) + hx * Math.cos(PHI);
    var st = stage3(body, {radius: R * 3, phi: PHI, theta: 0.6, auto: motion === "none" ? 0.12 : 0, minR: R * 0.5,
                           maxR: R * 10, fov: 40, fit: fitBox(hx * 1.45, tall + 0.25, 1.12)});
    var readout = AV.el("div", "av-readout");
    body.appendChild(readout);
    var scene = st.scene;
    studio(st);
    st.renderer.shadowMap.enabled = true;
    st.renderer.shadowMap.type = THREE.PCFShadowMap;
    scene.add(pivot);
    scene.add(new THREE.HemisphereLight(0xdfeeff, 0x1a2027, 0.9));
    headlight(st, 0.8);
    var key = new THREE.DirectionalLight(0xffffff, 2.3);
    key.position.set(R * 1.1, R * 3, R * 1.6);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    var sc = key.shadow.camera;
    sc.left = -R * 1.6; sc.right = R * 1.6; sc.top = R * 1.6; sc.bottom = -R * 1.6; sc.near = 0.1; sc.far = R * 8;
    key.shadow.bias = -0.0005;
    key.shadow.normalBias = 0.02;
    key.shadow.radius = 3;
    scene.add(key);
    var floorY = -size.y / 2 - 0.02;
    var ground = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({opacity: 0.3}));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = floorY;
    ground.scale.setScalar(R * 8);
    ground.receiveShadow = true;
    scene.add(ground);
    var blob = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({transparent: true, depthWrite: false,
      map: canvasTexture(128, 128, function (g, w, h) {
        var grd = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
        grd.addColorStop(0, "rgba(0,0,0,0.5)"); grd.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = grd; g.fillRect(0, 0, w, h);
      })}));
    blob.rotation.x = -Math.PI / 2;
    blob.position.y = floorY + 0.005;
    blob.scale.set(hx * 2.6, hx * 2.6, 1);
    scene.add(blob);
    /* Callouts: each part's name beside the model, joined to the part by a thin line, stacked so no two
       overlap; a part on the far side gets a fainter line. */
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "av-callouts");
    body.appendChild(svg);
    var tags = items.map(function (it) {
      var div = AV.el("div", "av-callout", it.label), line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      body.appendChild(div);
      svg.appendChild(line);
      return {id: it.id, div: div, line: line, mesh: meshes[+it.id.slice(5)], side: 0, y: null,
              w: AV.textWidth(it.label, 12, 500) + 2};
    });
    var pv = new THREE.Vector3(), edge = new THREE.Vector3(), mid = new THREE.Vector3(), tick = 0;
    /* A line ends where the part is seen: its centre, or else the first of a few points inside it that
       the camera sees on the part itself (a roof in front of the walls' centre); a part hidden at every
       point is on the far side and its callout is faint. */
    var PROBES = [[0, 0, 0], [0, 0.3, 0], [0.3, 0, 0], [-0.3, 0, 0], [0, 0, 0.3], [0, 0, -0.3], [0, -0.3, 0]];
    function probe(t, k) {
      pv.set(PROBES[k][0], PROBES[k][1], PROBES[k][2]);
      return t.mesh.localToWorld(pv).project(st.camera);
    }
    function anchor(t) {
      for (var k = 0; k < PROBES.length; k++) {
        probe(t, k);
        var hit = st.hit(pv.x, pv.y, meshes);
        if (hit && hit.object === t.mesh) { t.k = k; t.back = false; return; }
      }
      t.k = 0;
      t.back = true;
    }
    function callouts(dt) {
      var Wc = st.canvas.clientWidth, Hc = st.canvas.clientHeight, all = tags.length <= 12;
      pivot.updateMatrixWorld(true);                 // this frame's spin, not the last one's
      var look = tick++ % 4 === 0;
      mid.set(0, pivot.position.y, 0);
      pv.copy(mid).project(st.camera);
      var cx = (pv.x + 1) / 2 * Wc;
      edge.set(1, 0, 0).applyQuaternion(st.camera.quaternion).multiplyScalar(hx).add(mid).project(st.camera);
      var rs = Math.abs((edge.x + 1) / 2 * Wc - cx), sides = [[], []];
      tags.forEach(function (t) {
        t.show = all || sel === t.id || hoverId === t.id;
        if (t.show && (look || t.k == null)) anchor(t);
        probe(t, t.k || 0);
        t.ax = (pv.x + 1) / 2 * Wc;
        t.ay = (1 - pv.y) / 2 * Hc;
        if (t.ax < cx - 12) t.side = 0; else if (t.ax > cx + 12) t.side = 1;      // keep the side near the middle
        if (t.show) sides[t.side].push(t);
      });
      sides.forEach(function (list, s) {
        list.sort(function (a, b) { return a.ay - b.ay; });
        var prev = -1e9;
        list.forEach(function (t) { t.ty = Math.max(t.ay, prev + 19); prev = t.ty; });
        var over = prev - (Hc - 10);
        if (over > 0) list.forEach(function (t) { t.ty -= over; });
        list.forEach(function (t) { t.tx = s === 0 ? Math.max(4 + t.w, cx - rs - 26) : Math.min(Wc - 4 - t.w, cx + rs + 26); });
      });
      tags.forEach(function (t) {
        t.div.style.visibility = t.line.style.visibility = t.show ? "visible" : "hidden";
        if (!t.show) return;
        t.y = t.y == null ? t.ty : t.y + (t.ty - t.y) * Math.min(1, dt * 10);
        var left = t.side === 0, x = left ? t.tx - t.w : t.tx;
        t.div.style.transform = "translate3d(" + x.toFixed(1) + "px," + (t.y - 9).toFixed(1) + "px,0)";
        t.line.setAttribute("x1", t.ax.toFixed(1)); t.line.setAttribute("y1", t.ay.toFixed(1));
        t.line.setAttribute("x2", (left ? t.tx + 4 : t.tx - 4).toFixed(1)); t.line.setAttribute("y2", t.y.toFixed(1));
        var on = sel === t.id || hoverId === t.id;
        t.div.classList.toggle("hl", on);
        t.line.classList.toggle("hl", on);
        t.div.style.opacity = t.back && !on ? "0.6" : "1";
        t.line.style.opacity = t.back && !on ? "0.25" : "";
      });
    }
    st.hover(function (x, y) {
      var hit = x === null ? null : st.pick(x, y, meshes);
      hoverId = hit ? hit.userData.id : null;
      st.canvas.style.cursor = hit ? "pointer" : "grab";
      readout.textContent = "";
      if (!hit) return;
      items.forEach(function (it) {
        if (it.id !== hoverId) return;
        readout.appendChild(AV.el("div", null, it.label));
        if (it.detail && it.detail !== it.label) readout.appendChild(AV.el("div", null, it.detail));
      });
    });
    st.click(function (x, y) { var hit = st.pick(x, y, meshes); if (hit) ctx.select(hit.userData.id); });
    var t = 0;
    st.frame(function (dt) {
      var a = Math.min(1, dt * 8);
      if (!AV.quiet()) {
        t += dt;
        if (motion === "spin") pivot.rotation.y += dt * 0.45;
        else if (motion === "float") { pivot.rotation.y += dt * 0.18; pivot.position.y = Math.sin(t * 1.3) * size.y * 0.035; }
      }
      meshes.forEach(function (m) {
        var u = m.userData, on = sel === u.id, want = on ? 0.42 : hoverId === u.id ? 0.16 : 0;
        u.e += (want - u.e) * a;
        if (m.material.emissive) m.material.emissive.copy(u.tint).multiplyScalar(u.e);
        var k = 1 + (on ? 0.05 : 0);
        m.scale.set(m.scale.x + (u.base.x * k - m.scale.x) * a, m.scale.y + (u.base.y * k - m.scale.y) * a,
                    m.scale.z + (u.base.z * k - m.scale.z) * a);
      });
      halos.forEach(function (h) {
        var want = h.userData.base * (sel === h.userData.id ? 1.45 : 1);
        h.scale.setScalar(h.scale.x + (want - h.scale.x) * a);
      });
    });
    st.after(callouts);
    st.start();
    inst.focus = function (id) { sel = id; };
    inst.reset = function () {
      sel = null;
      st.cam.userZoom = false; st.cam.wantRadius = st.cam.home; st.cam.theta = 0.6; st.cam.phi = 1.2;
    };
    inst.resize = st.resize;
    inst.dispose = st.dispose;
    return inst;
  }
  function modelFallback(body, inst, ctx, parts, first) {
    fallbackMark(body);
    var canvas = AV.canvas(body), g = canvas.getContext("2d"), sel = null, t = 0, centers = [];
    var EDGES = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
    var boxes = parts.map(function (p) {
      var rot = p.rotation || [0, 0, 0];
      var mtx = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rot[0] * D2R, rot[1] * D2R, rot[2] * D2R));
      var out = [];
      for (var k = 0; k < 8; k++) {
        out.push(new THREE.Vector3((k & 1 ? 0.5 : -0.5) * p.size[0], (k & 2 ? 0.5 : -0.5) * p.size[1],
                                   (k & 4 ? 0.5 : -0.5) * p.size[2]).applyMatrix4(mtx)
                   .add(new THREE.Vector3(p.position[0], p.position[1], p.position[2])));
      }
      return out;
    });
    var loop = AV.loop(function (dt) {
      if (!AV.quiet()) t += dt * 0.4;
      canvas.fit();
      var W = canvas.cssW, H = canvas.cssH, k = Math.min(W, H) / 2 / 4.6, ca = Math.cos(t), sa = Math.sin(t);
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      centers = [];
      boxes.forEach(function (corners, i) {
        var p = parts[i], id = "part-" + first[p.label];
        var q = corners.map(function (v) { return [W / 2 + (v.x * ca + v.z * sa) * k, H / 2 - (v.y * 0.94 - (-v.x * sa + v.z * ca) * 0.2) * k]; });
        var cx = 0, cy = 0;
        q.forEach(function (v) { cx += v[0] / 8; cy += v[1] / 8; });
        centers.push([cx, cy, id]);
        g.strokeStyle = sel === id ? "#ffffff" : p.color === "rainbow" ? "hsl(" + (i * 47 % 360) + ",80%,62%)" : p.color;
        g.lineWidth = sel === id ? 2.2 : 1.3;
        g.beginPath();
        EDGES.forEach(function (e) { g.moveTo(q[e[0]][0], q[e[0]][1]); g.lineTo(q[e[1]][0], q[e[1]][1]); });
        g.stroke();
      });
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, best = null, bd = 40;
      centers.forEach(function (c) { var d = Math.hypot(c[0] - x, c[1] - y); if (d < bd) { bd = d; best = c[2]; } });
      if (best) ctx.select(best);
    });
    inst.hint = "Select a part.";
    inst.focus = function (id) { sel = id; };
    inst.reset = function () { sel = null; };
    inst.dispose = function () { loop.stop(); };
    return inst;
  }

  // -- surface z = f(x, y) ----------------------------------------------------------------------
  /* Height is coloured with AV.ramp (core.js): one hue, dark to light for low to high, so height reads
     the same in colour and in shape. */
  function surface(body, spec, ctx) {
    var s = spec.surface, n = s.n, zs = s.z, sel = null, view = "3d", hole = new Uint8Array(n * n);
    (s.holes || []).forEach(function (k) { if (k >= 0 && k < n * n) hole[k] = 1; });
    var items = [{id: "surface", label: ("z = " + s.expression).slice(0, 40), detail: s.detail}].concat(
      s.points.map(function (p) { return {id: p.id, label: p.label, detail: p.detail}; }));
    var span = s.z_max - s.z_min, W = 10, H = span > 0 ? 5 : 0, xs = s.x_max - s.x_min, ys = s.y_max - s.y_min;
    function level(z) { return span > 0 ? (z - s.z_min) / span : 0.5; }
    function gx(x) { return xs > 0 ? -W / 2 + W * (x - s.x_min) / xs : 0; }
    function gz(y) { return ys > 0 ? W / 2 - W * (y - s.y_min) / ys : 0; }
    function gy(z) { return span > 0 ? -H / 2 + H * level(z) : 0; }
    var inst = {items: items, ready: Promise.resolve(),
                hint: "Point at the surface to read x, y and z. Drag to turn, scroll to zoom."};
    var readout = AV.el("div", "av-readout");
    if (!AV.webgl()) return surfaceFallback(body, inst, ctx, s, hole, readout);
    var bar = AV.controls(body);
    AV.segmented(bar, [["3d", "3D"], ["top", "Top view"]], view, function (v) { view = v; inst.setView(); });
    var st = stage3(body, {radius: 22, phi: 1.0, theta: 0.65, auto: 0.06, minR: 6, maxR: 80, fov: 40, fit: fitBox(8.2, 7.4, 1.04)});
    st.cam.target.set(0, -0.7, 0);
    body.appendChild(readout);
    var scene = st.scene;
    scene.add(new THREE.HemisphereLight(0xffffff, 0x3a4652, 1.5));
    var sun = new THREE.DirectionalLight(0xffffff, 1.3);
    sun.position.set(4, 10, 6);
    scene.add(sun);
    var pos = new Float32Array(n * n * 3), col = new Float32Array(n * n * 3), c = new THREE.Color(), i, j, k;
    for (j = 0; j < n; j++) {
      for (i = 0; i < n; i++) {
        k = j * n + i;
        pos[k * 3] = gx(s.x_min + xs * i / (n - 1));
        pos[k * 3 + 1] = gy(zs[k]);
        pos[k * 3 + 2] = gz(s.y_min + ys * j / (n - 1));
        var rgb = AV.ramp(level(zs[k]));
        c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
        col[k * 3] = c.r; col[k * 3 + 1] = c.g; col[k * 3 + 2] = c.b;
      }
    }
    var index = [], lines = [];
    for (j = 0; j < n - 1; j++) {
      for (i = 0; i < n - 1; i++) {
        var a = j * n + i, b = a + 1, d = a + n, e = d + 1;
        if (!hole[a] && !hole[b] && !hole[d]) index.push(a, b, d);
        if (!hole[b] && !hole[e] && !hole[d]) index.push(b, e, d);
      }
    }
    var every = Math.max(1, Math.round((n - 1) / 10));
    function seg(p, q) {
      if (hole[p] || hole[q]) return;
      lines.push(pos[p * 3], pos[p * 3 + 1], pos[p * 3 + 2], pos[q * 3], pos[q * 3 + 1], pos[q * 3 + 2]);
    }
    for (j = 0; j < n; j++) {
      for (i = 0; i < n; i++) {
        k = j * n + i;
        if (j % every === 0 && i < n - 1) seg(k, k + 1);
        if (i % every === 0 && j < n - 1) seg(k, k + n);
      }
    }
    var geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    geo.setIndex(index);
    geo.computeVertexNormals();
    var mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({vertexColors: true, side: THREE.DoubleSide, roughness: 0.6,
                              metalness: 0, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1}));
    scene.add(mesh);
    var lineGeo = new THREE.BufferGeometry();
    lineGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(lines), 3));
    var grid = new THREE.LineSegments(lineGeo, new THREE.LineBasicMaterial({color: 0xffffff, transparent: true, opacity: 0.2}));
    scene.add(grid);
    // the box the values live in: a floor grid, the vertical axis, and the ranges as labels
    var floorY = -H / 2 - 0.6, top = H / 2;
    var floor = new THREE.GridHelper(W, 10, 0x4a5866, 0x2a333d);
    floor.position.y = floorY;
    floor.material.transparent = true;
    floor.material.opacity = 0.7;
    scene.add(floor);
    // the vertical axis stands on whichever floor corner is left-most on screen, beside the surface
    var axis = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, floorY, 0), new THREE.Vector3(0, top, 0), new THREE.Vector3(-0.15, -H / 2, 0),
      new THREE.Vector3(0.15, -H / 2, 0), new THREE.Vector3(-0.15, top, 0), new THREE.Vector3(0.15, top, 0)]),
      new THREE.LineBasicMaterial({color: 0x6b7a89}));
    axis.position.set(-W / 2, 0, -W / 2);
    scene.add(axis);
    var corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]], pv = new THREE.Vector3();
    function leftCorner() {
      var best = null;
      corners.forEach(function (c) {
        pv.set(c[0] * W / 2, floorY, c[1] * W / 2).project(st.camera);
        if (!best || pv.x < best.x) best = {x: pv.x, c: c};
      });
      axis.position.set(best.c[0] * W / 2, 0, best.c[1] * W / 2);
    }
    function tag(text, x, y, z) { st.label(text, function (v) { v.set(x, y, z); }, "av-axis", true); }
    function ztag(text, y) {
      st.label(text, function (v) { v.set(axis.position.x * 1.12, y, axis.position.z * 1.12); }, "av-axis", true);
    }
    var off = W / 2 + 0.8;
    // each end names its axis: two axes meet at the front corner
    tag("x = " + AV.fmt(s.x_min), -W / 2, floorY, off); tag("x = " + AV.fmt(s.x_max), W / 2, floorY, off);
    tag("y = " + AV.fmt(s.y_min), off, floorY, W / 2); tag("y = " + AV.fmt(s.y_max), off, floorY, -W / 2);
    ztag("z", (floorY + top) / 2);
    ztag(AV.fmt(s.z_min), -H / 2);
    if (span > 0) ztag(AV.fmt(s.z_max), top);
    var dots = s.points.map(function (p) {
      var m = new THREE.Mesh(new THREE.SphereGeometry(0.17, 20, 14), new THREE.MeshBasicMaterial({color: 0xf2f8ff}));
      m.position.set(gx(p.x), gy(p.z), gz(p.y));
      m.userData.id = p.id;
      scene.add(m);
      var lab = st.label(p.label, function (v) { v.copy(m.position); v.y += 0.3; });
      return {m: m, lab: lab, id: p.id};
    });
    var marker = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 12), new THREE.MeshBasicMaterial({color: 0x8fd6ff}));
    marker.visible = false;
    scene.add(marker);
    var drop = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
                              new THREE.LineBasicMaterial({color: 0x8fd6ff, transparent: true, opacity: 0.55}));
    drop.visible = false;
    drop.frustumCulled = false;
    scene.add(drop);
    function read(p) {
      var x = s.x_min + (p.x + W / 2) / W * xs, y = s.y_min + (W / 2 - p.z) / W * ys;
      var z = span > 0 ? s.z_min + (p.y + H / 2) / H * span : s.z_min;
      return "x = " + AV.fmt(x) + "   y = " + AV.fmt(y) + "   z = " + AV.fmt(z);
    }
    st.hover(function (x, y) {
      var hit = x === null ? null : st.hit(x, y, [mesh]);
      marker.visible = drop.visible = !!hit;
      readout.textContent = hit ? read(hit.point) : "";
      st.canvas.style.cursor = hit ? "crosshair" : "grab";
      if (!hit) return;
      marker.position.copy(hit.point);
      var arr = drop.geometry.attributes.position;
      arr.setXYZ(0, hit.point.x, hit.point.y, hit.point.z);
      arr.setXYZ(1, hit.point.x, floorY, hit.point.z);
      arr.needsUpdate = true;
    });
    st.click(function (x, y) {
      var hit = st.pick(x, y, dots.map(function (d) { return d.m; }).concat([mesh]));
      if (hit) ctx.select(hit === mesh ? "surface" : hit.userData.id);
    });
    st.after(leftCorner);
    var turn = 0, want = null;
    inst.setView = function () {
      want = view === "top" ? {phi: 0.12, theta: 0} : {phi: 1.0, theta: 0.65};
      turn = 1.2;
      st.cam.auto = view === "top" ? 0 : 0.06;
    };
    st.frame(function (dt) {
      if (turn > 0 && want) {
        turn -= dt;
        st.cam.phi += (want.phi - st.cam.phi) * Math.min(1, dt * 5);
        st.cam.theta += (want.theta - st.cam.theta) * Math.min(1, dt * 5);
      }
      var a = Math.min(1, dt * 8);
      grid.material.opacity += ((sel === "surface" ? 0.5 : 0.2) - grid.material.opacity) * a;
      dots.forEach(function (d) {
        var on = sel === d.id;
        d.m.scale.setScalar(d.m.scale.x + ((on ? 1.8 : 1) - d.m.scale.x) * a);
        d.lab.classList.toggle("hl", on);
      });
    });
    st.start();
    inst.focus = function (id) { sel = id; };
    inst.reset = function () {
      sel = null;
      st.cam.userZoom = false; st.cam.wantRadius = st.cam.home;
      st.cam.phi = view === "top" ? 0.12 : 1.0; st.cam.theta = view === "top" ? 0 : 0.65;
    };
    inst.snapshot = function () { return {view: view}; };
    inst.resize = st.resize;
    inst.dispose = st.dispose;
    return inst;
  }
  /* Without WebGL: the same values as a heat map seen from above, with the same colours. */
  function surfaceFallback(body, inst, ctx, s, hole, readout) {
    fallbackMark(body);
    var n = s.n, canvas = AV.canvas(body), g = canvas.getContext("2d"), sel = null, box = [0, 0, 1];
    body.appendChild(readout);
    var img = document.createElement("canvas");
    img.width = n; img.height = n;
    var ig = img.getContext("2d"), data = ig.createImageData(n, n), span = s.z_max - s.z_min;
    for (var j = 0; j < n; j++) {
      for (var i = 0; i < n; i++) {
        var k = j * n + i, o = ((n - 1 - j) * n + i) * 4, rgb = AV.ramp(span > 0 ? (s.z[k] - s.z_min) / span : 0.5);
        data.data[o] = rgb[0]; data.data[o + 1] = rgb[1]; data.data[o + 2] = rgb[2]; data.data[o + 3] = hole[k] ? 0 : 255;
      }
    }
    ig.putImageData(data, 0, 0);
    function at(p) {
      return [box[0] + (p.x - s.x_min) / ((s.x_max - s.x_min) || 1) * box[2],
              box[1] + (1 - (p.y - s.y_min) / ((s.y_max - s.y_min) || 1)) * box[2]];
    }
    var loop = AV.loop(function () {
      canvas.fit();
      // room under the map for the x values and the axis name below them (the name sat 24 px down in 20)
      var W = canvas.cssW, H = canvas.cssH, side = Math.max(40, Math.min(W - 70, H - 64));
      box = [(W - side) / 2, Math.max(4, (H - side) / 2 - 8), side];
      g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      g.imageSmoothingEnabled = true;
      g.drawImage(img, box[0], box[1], side, side);
      g.strokeStyle = sel === "surface" ? "#cfe8ff" : "#4a5866";
      g.strokeRect(box[0], box[1], side, side);
      g.fillStyle = "#8f9cab"; g.font = "11.5px " + AV.FONT; g.textAlign = "center";
      g.fillText(AV.fmt(s.x_min), box[0], box[1] + side + 15); g.fillText("x", box[0] + side / 2, box[1] + side + 24);
      g.fillText(AV.fmt(s.x_max), box[0] + side, box[1] + side + 15);
      g.textAlign = "right";
      g.fillText(AV.fmt(s.y_max), box[0] - 6, box[1] + 10); g.fillText("y", box[0] - 14, box[1] + side / 2 + 4);
      g.fillText(AV.fmt(s.y_min), box[0] - 6, box[1] + side);
      s.points.forEach(function (p) {
        var q = at(p);
        g.strokeStyle = "#f2f8ff"; g.lineWidth = sel === p.id ? 2.4 : 1.4;
        g.beginPath(); g.arc(q[0], q[1], sel === p.id ? 8 : 5, 0, 7); g.stroke();
      });
    });
    canvas.addEventListener("mousemove", function (e) {
      var r = canvas.getBoundingClientRect(), u = (e.clientX - r.left - box[0]) / box[2], v = (e.clientY - r.top - box[1]) / box[2];
      if (u < 0 || u > 1 || v < 0 || v > 1) { readout.textContent = ""; return; }
      var i = Math.round(u * (n - 1)), j = Math.round((1 - v) * (n - 1)), k = j * n + i;
      readout.textContent = "x = " + AV.fmt(s.x_min + u * (s.x_max - s.x_min)) + "   y = " + AV.fmt(s.y_min + (1 - v) * (s.y_max - s.y_min)) +
                            "   z = " + (hole[k] ? "undefined" : AV.fmt(s.z[k]));
    });
    canvas.addEventListener("click", function (e) {
      var r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, hit = null;
      s.points.forEach(function (p) { var q = at(p); if (Math.hypot(q[0] - x, q[1] - y) < 12) hit = p.id; });
      if (!hit && x >= box[0] && x <= box[0] + box[2] && y >= box[1] && y <= box[1] + box[2]) hit = "surface";
      if (hit) ctx.select(hit);
    });
    inst.hint = "Point at the map to read x, y and z.";
    inst.focus = function (id) { sel = id; };
    inst.reset = function () { sel = null; };
    inst.dispose = function () { loop.stop(); };
    return inst;
  }

  AV.renderers.scene = function (body, spec, ctx) {
    if (spec.scene === "solar_system") return solar(body, spec, ctx);
    if (spec.scene === "shapes") return shapes(body, spec, ctx);
    if (spec.scene === "molecule") return molecule(body, spec, ctx);
    if (spec.scene === "model") return model(body, spec, ctx);
    if (spec.scene === "surface") return surface(body, spec, ctx);
    return atom(body, spec, ctx);
  };

  // -- orbit (v1): a satellite around a central body, speed and gravity sliders ----------------
  AV.ORBIT_PARTS = {planet: ["Central body", "Gravity controls the central attraction."],
                    satellite: ["Satellite", "Launch speed is tangential at one unit of distance."],
                    path: ["Orbit path", "A circular path needs speed squared = gravity; speed squared of at least 2 x gravity escapes."]};
  AV.renderers.orbit = function (body, spec, ctx) {
    var speed = spec.speed, gravity = spec.gravity, playing = !AV.quiet(), sel = null;
    var items = ["planet", "satellite", "path"].map(function (id) { return {id: id, label: AV.ORBIT_PARTS[id][0], detail: AV.ORBIT_PARTS[id][1]}; });
    var sim = {x: 1, y: 0, vx: 0, vy: speed, trail: []};
    function restart() { sim = {x: 1, y: 0, vx: 0, vy: speed, trail: []}; }
    function stepPhysics(dt) {
      var sub = 8, h = dt * 1.6 / sub;
      for (var i = 0; i < sub; i++) {
        var r2 = sim.x * sim.x + sim.y * sim.y, r = Math.sqrt(r2), a = -gravity / (r2 * r);
        sim.vx += a * sim.x * h; sim.vy += a * sim.y * h;
        sim.x += sim.vx * h; sim.y += sim.vy * h;
      }
      sim.trail.push([sim.x, sim.y]);
      if (sim.trail.length > 700) sim.trail.shift();
      if (Math.hypot(sim.x, sim.y) > 7 || Math.hypot(sim.x, sim.y) < 0.18) restart();
    }
    var bar = AV.controls(body);
    var play = AV.playButton(bar, function (on) { playing = on; });
    if (!playing) { play.set(false); }
    function report() { ctx.change({speed: +speed.toFixed(3), gravity: +gravity.toFixed(3)}); }
    var sSpeed = AV.slider(bar, {label: "Launch speed", min: 0.65, max: 1.35, step: 0.01, value: speed, cls: "av-orbit-range",
                                 onInput: function (v) { speed = v; restart(); }, onChange: report});
    var sGrav = AV.slider(bar, {label: "Gravity", min: 0.65, max: 1.5, step: 0.01, value: gravity, cls: "av-orbit-range",
                                onInput: function (v) { gravity = v; restart(); }, onChange: report});
    var state = AV.el("span", null, "");
    bar.appendChild(state);
    function describe() {
      var e = speed * speed / gravity;
      state.textContent = e >= 2 ? "Escapes" : Math.abs(e - 1) < 0.04 ? "Circular" : e < 1 ? "Falls inward (ellipse)" : "Ellipse";
    }
    var inst = {items: items, hint: "Change launch speed or gravity. Drag to rotate the view.", ready: Promise.resolve(),
                focus: function (id) { sel = id; }, reset: function () { sel = null; restart(); },
                snapshot: function () { return {speed: +speed.toFixed(3), gravity: +gravity.toFixed(3), playing: playing}; }};
    if (!AV.webgl()) {
      fallbackMark(body);
      var canvas = AV.canvas(body), g = canvas.getContext("2d");
      var loop = AV.loop(function (dt) {
        if (playing) stepPhysics(dt);
        describe();
        canvas.fit();
        var W = canvas.cssW, H = canvas.cssH, cx = W / 2, cy = H / 2, k = Math.min(W, H) / 5.2;
        g.setTransform(canvas.dpr, 0, 0, canvas.dpr, 0, 0);
        g.clearRect(0, 0, W, H);
        var grd = g.createRadialGradient(cx, cy, 0, cx, cy, k * 0.5);
        grd.addColorStop(0, sel === "planet" ? "#bfe6ff" : "#7cc4ff"); grd.addColorStop(1, "#1f5f8f");
        g.fillStyle = grd; g.beginPath(); g.arc(cx, cy, k * 0.32, 0, 7); g.fill();
        g.strokeStyle = sel === "path" ? "#ffd27a" : "#ffd27a88"; g.lineWidth = 1.6; g.beginPath();
        sim.trail.forEach(function (p, i) { var X = cx + p[0] * k, Y = cy - p[1] * k; if (i) g.lineTo(X, Y); else g.moveTo(X, Y); });
        g.stroke();
        g.fillStyle = sel === "satellite" ? "#ffffff" : "#ffd27a"; g.beginPath(); g.arc(cx + sim.x * k, cy - sim.y * k, 5, 0, 7); g.fill();
      });
      inst.dispose = function () { loop.stop(); };
      return inst;
    }
    var st = stage3(body, {radius: 9, phi: 0.75, auto: 0, minR: 3, maxR: 40});
    var scene = st.scene;
    scene.add(new THREE.AmbientLight(0xffffff, 0.35));
    var sunL = new THREE.DirectionalLight(0xffffff, 2.6);
    sunL.position.set(5, 6, 4);
    scene.add(sunL);
    stars(scene, 1200, 300);
    var planet = new THREE.Mesh(new THREE.SphereGeometry(0.55, 48, 32), new THREE.MeshStandardMaterial({map: planetTexture(PLANETS.earth), roughness: 0.8}));
    planet.userData.id = "planet";
    scene.add(planet);
    scene.add(glowSprite("#6fc3ff", 2.4));
    var sat = new THREE.Mesh(new THREE.SphereGeometry(0.11, 18, 12), new THREE.MeshStandardMaterial({color: 0xffd27a, emissive: 0xffaa33, emissiveIntensity: 0.5}));
    sat.userData.id = "satellite";
    scene.add(sat);
    var trailGeo = new THREE.BufferGeometry(), trailPos = new Float32Array(700 * 3);
    trailGeo.setAttribute("position", new THREE.BufferAttribute(trailPos, 3));
    var trail = new THREE.Line(trailGeo, new THREE.LineBasicMaterial({color: 0xffd27a, transparent: true, opacity: 0.6}));
    trail.userData.id = "path";
    scene.add(trail);
    var S = 2.4;
    st.frame(function (dt) {
      if (playing) stepPhysics(dt);
      describe();
      sat.position.set(sim.x * S, 0, -sim.y * S);
      sim.trail.forEach(function (p, i) { trailPos[i * 3] = p[0] * S; trailPos[i * 3 + 1] = 0; trailPos[i * 3 + 2] = -p[1] * S; });
      trailGeo.setDrawRange(0, sim.trail.length);
      trailGeo.attributes.position.needsUpdate = true;
      trail.material.opacity = sel === "path" ? 1 : 0.6;
      sat.scale.setScalar(sel === "satellite" ? 1.8 : 1);
      planet.rotation.y += dt * 0.3;
    });
    st.click(function (x, y) { var hit = st.pick(x, y, [planet, sat]); if (hit) ctx.select(hit.userData.id); });
    st.start();
    inst.resize = st.resize;
    inst.dispose = st.dispose;
    return inst;
  };
})();
