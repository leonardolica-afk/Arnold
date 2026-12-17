/* 3D scenes with three.js: the solar system, basic 3D shapes, an atom (Bohr model) and the
 * v1 orbit simulation. Every scene has a 2D canvas fallback (marked data-fallback="canvas")
 * for when WebGL is unavailable, so a visual is always drawn. Scene contents come from fixed
 * templates in this file plus validated data (which planets, which shapes, which element). */
(function () {
  "use strict";
  var AV = window.AV;

  // -- a small three.js stage with orbit-style camera controls and HTML labels -----------------
  function stage3(body, opts) {
    var canvas = AV.el("canvas", "av-canvas");
    body.appendChild(canvas);
    var renderer = new THREE.WebGLRenderer({canvas: canvas, antialias: true, alpha: true, powerPreference: "high-performance"});
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.setClearColor(0x000000, 0);
    var scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(opts.fov || 45, 1, 0.1, 4000);
    var labels = AV.el("div", "av-labels");
    body.appendChild(labels);
    var cam = {theta: opts.theta || 0.6, phi: opts.phi || 1.05, radius: opts.radius || 20, target: new THREE.Vector3(),
               wantRadius: opts.radius || 20, auto: opts.auto || 0, minR: opts.minR || 2, maxR: opts.maxR || 400};
    var labelList = [], lastUser = -1e9, onFrame = null, onClick = null;
    function size() {
      var w = Math.max(1, canvas.clientWidth), h = Math.max(1, canvas.clientHeight);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      if (opts.fit) {
        cam.home = opts.fit(camera.aspect, Math.tan((opts.fov || 45) * Math.PI / 360));
        if (!cam.userZoom && !cam.locked) cam.wantRadius = cam.home;
      }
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
        // a transform moves the label without a page layout each frame (left/top did one per label)
        l.div.style.transform = "translate3d(" + ((v.x + 1) / 2 * w).toFixed(1) + "px," +
                                ((1 - v.y) / 2 * h).toFixed(1) + "px,0) translate(-50%,-140%)";
      });
    }
    var down = null, moved = false;
    canvas.addEventListener("pointerdown", function (e) { down = [e.clientX, e.clientY]; moved = false; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener("pointermove", function (e) {
      if (!down) return;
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
      label: function (text, get, cls) {
        var div = AV.el("div", cls || null, text);
        labels.appendChild(div);
        var l = {div: div, get: get, shown: null};
        labelList.push(l);
        return div;
      },
      pick: function (x, y, objects) {
        ray.setFromCamera(new THREE.Vector2(x, y), camera);
        var hits = ray.intersectObjects(objects, false);
        return hits.length ? hits[0].object : null;
      },
      frame: function (fn) { onFrame = fn; },
      click: function (fn) { onClick = fn; },
      idle: function () { return performance.now() - lastUser > 6000; },
      resize: size,
      start: function () {
        api.loop = AV.loop(function (dt, t) {
          if (cam.auto && !AV.quiet() && api.idle()) cam.theta += dt * cam.auto;
          cam.radius += (cam.wantRadius - cam.radius) * Math.min(1, dt * 6);
          if (onFrame) onFrame(dt, t);
          place();
          updateLabels();
          renderer.render(scene, camera);
        });
      },
      dispose: function () {
        if (api.loop) api.loop.stop();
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

  function fitBox(hx, hy, margin) {
    return function (aspect, tanHalf) {
      return (margin || 1.12) * Math.max(hx / (tanHalf * aspect), hy / tanHalf);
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
    if (!playing) { play.playing = false; play.textContent = "Play"; }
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
        g.fillStyle = "#dce8f3"; g.font = "11px Segoe UI"; g.textAlign = "center";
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
        g.fillStyle = "#dce8f3"; g.font = "12px Segoe UI"; g.textAlign = "center";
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
      g.fillStyle = "#0b0f13"; g.font = "600 13px Segoe UI"; g.textAlign = "center"; g.fillText(a.symbol, cx, cy + 4);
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

  AV.renderers.scene = function (body, spec, ctx) {
    if (spec.scene === "solar_system") return solar(body, spec, ctx);
    if (spec.scene === "shapes") return shapes(body, spec, ctx);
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
    if (!playing) { play.playing = false; play.textContent = "Play"; }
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
