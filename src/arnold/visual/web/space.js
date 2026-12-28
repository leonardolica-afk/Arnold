/* Space (Arnold's own): scenes made of moving points, curves, surfaces, rods, arrows and currents, in 3D or flat.
 * One engine for two uses: the ``space`` visual, whose shapes are formulas in the visual's data (r_space.js), and the
 * simulations of labs_space.js, whose shapes are functions written there.
 *
 *   var S = AV.space(L, {objects: [...], flat, floor, box, spin, state, extent, center, half});
 *
 * An object is {id, type, color, color2, moves, ...}:
 *   curve    at(s, out), from(), to(), thick, trace         a line in space, drawn as a tube; ``trace`` runs a pen along it
 *   surface  at(u, v, out), range() -> [u0, u1, v0, v1], nu, nv, shade(u, v, x, y, z) -> 0..1, wire(), opacity
 *   ball     at(i, out), count(), size(i), shade(i), trail  one ball or many; ``trail`` points of path behind each;
 *            shape "cube" draws boxes (size is half their side)
 *   rod      ends(i, out6), count(), size(i), shade(i)      a bar from one point to another
 *   arrow    the same, with a head; ``dart``: only the head
 *   flow     push(x, y, z, out), count(), reach, trail      particles carried by a current, inside a box
 *   field    push(x, y, z, out), reach, grid                arrows on a grid that show a current
 * Points are in the maths convention: x to the right, y away from the viewer, z up. ``state`` is a system that changes
 * in time: {y: () => [start], rate(t, y, dy), pace()}; it is advanced with steps that adapt to it.
 * ``when(i)`` of a rod or a ball (0..1) says how late it grows while the scene opens.
 * The scene is measured and scaled to fill the view, unless ``half`` says how far it reaches from ``center``. */
(function () {
  "use strict";
  var AV = window.AV, SIZE = 5;                          // a scene reaches 5 units from its middle, whatever its own numbers are

  /* A floor of fine lines that fades out: no edge, no flicker far away. */
  function floor3(radius) {
    var m = new THREE.ShaderMaterial({transparent: true, depthWrite: false, side: THREE.DoubleSide,
      uniforms: {r: {value: radius}, gain: {value: 1}},
      vertexShader: "varying vec2 p;void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
      fragmentShader: "varying vec2 p;uniform float r,gain;float net(vec2 q,float w){vec2 d=fwidth(q);vec2 a=abs(fract(q-.5)-.5)/max(d,vec2(1e-5));" +
        "return (1.-min(min(a.x,a.y)/w,1.))*(1.-smoothstep(.25,.9,max(d.x,d.y)));}" +
        "void main(){float f=1.-smoothstep(r*.25,r,length(p));float a=(net(p,1.)*.16+net(p/5.,1.3)*.26)*f*gain;gl_FragColor=vec4(vec3(.5,.68,.84)*a,a);}",
      premultipliedAlpha: true});
    var q = new THREE.Mesh(new THREE.PlaneGeometry(radius * 2, radius * 2), m);
    q.rotation.x = -Math.PI / 2; q.renderOrder = -2;
    return q;
  }
  AV.floor3 = floor3;
  /* The light every solid scene shares: a soft studio to reflect, a key light and a cool one from behind. */
  AV.light3 = function (st, o) {
    o = o || {};
    AV.scene3.studio(st);
    st.scene.add(new THREE.HemisphereLight(0xcfe6ff, 0x141a22, o.sky == null ? 0.9 : o.sky));
    var key = new THREE.DirectionalLight(0xffffff, o.key == null ? 2.1 : o.key), rim = new THREE.DirectionalLight(0x7fc4ff, o.rim == null ? 1.1 : o.rim);
    key.position.set(5, 9, 7); rim.position.set(-7, 3, -8);
    st.scene.add(key, rim);
    if (o.shadow) {
      st.renderer.shadowMap.enabled = true; st.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -0.0006; key.shadow.normalBias = 0.03;
      var c = key.shadow.camera, r = o.shadow; c.left = -r; c.right = r; c.top = r; c.bottom = -r; c.near = 1; c.far = 40;
    }
    return {key: key, rim: rim};
  };
  AV.box3 = function (x, y, z, color, alpha) {
    var b = new THREE.BoxGeometry(x, y, z), e = new THREE.LineSegments(new THREE.EdgesGeometry(b), new THREE.LineBasicMaterial({color: color || 0x6f8ba4, transparent: true, opacity: alpha == null ? 0.42 : alpha}));
    b.dispose();
    return e;
  };
  function skin(o) { return new THREE.MeshPhysicalMaterial(Object.assign({roughness: 0.34, metalness: 0.02, clearcoat: 0.55, clearcoatRoughness: 0.28}, o)); }
  AV.skin3 = skin;

  /* One adaptive step of Bogacki and Shampine's pair (third order, its error from the second). */
  function stepper(rate, n) {
    var a = new Float64Array(n), b = new Float64Array(n), c = new Float64Array(n), d = new Float64Array(n), w = new Float64Array(n), z = new Float64Array(n), h = 0.01;
    return {
      reset: function () { h = 0.01; },
      /* Go on by ``span``; ``each(y)`` after every step. Returns the time really done (less when it is very stiff). */
      run: function (t, y, span, each, scale) {
        var done = 0, tries = 0, i, longest = span / 2;
        while (done < span - 1e-12 && tries++ < 500) {
          var s = Math.min(h, span - done, longest);
          rate(t + done, y, a);
          for (i = 0; i < n; i++) w[i] = y[i] + s * a[i] / 2;
          rate(t + done + s / 2, w, b);
          for (i = 0; i < n; i++) w[i] = y[i] + s * 0.75 * b[i];
          rate(t + done + 0.75 * s, w, c);
          for (i = 0; i < n; i++) z[i] = y[i] + s * (2 * a[i] / 9 + b[i] / 3 + 4 * c[i] / 9);
          rate(t + done + s, z, d);
          var err = 0;
          for (i = 0; i < n; i++) { var e = s * (-5 * a[i] / 72 + b[i] / 12 + c[i] / 9 - d[i] / 8); err = Math.max(err, Math.abs(e) / (1e-5 * Math.max(scale || 1, Math.abs(z[i])) )); }
          if (!(err <= 1) && s > 1e-7) { h = s * (err === err ? Math.max(0.2, 0.9 * Math.pow(err, -1 / 3)) : 0.2); continue; }
          for (i = 0; i < n; i++) y[i] = z[i];
          done += s;
          if (each) each(y);
          h = s * Math.min(3, 0.9 * Math.pow(Math.max(err, 1e-6), -1 / 3));
        }
        return done;
      }
    };
  }

  AV.space = function (L, o) {
    var flat = !!o.flat, solid = !flat && AV.webgl(), st = null, g = null, world = null, clock = 0, born = null, stale = true, sampled = 0;
    var k = o.half ? SIZE / o.half : 1, mid = (o.center || [0, 0, 0]).slice(), box = null, seen = null, changedAt = 0, view = {theta: o.theta == null ? 0.7 : o.theta, phi: o.phi || 1.12}, last = 0, spinning = 0;
    var Y = null, run = null, tmp = [0, 0, 0], six = [0, 0, 0, 0, 0, 0], v0, v1, up, q0, m4, dummy;
    var things = [], S = {st: null, get t() { return clock; }, get y() { return Y; }, objects: o.objects, world: null};
    if (o.made) o.made(S);                               // the scene's own functions may ask for the time while it is being built

    // -- measuring --------------------------------------------------------------------------------------
    function fresh() { return [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity, Infinity, Infinity, -Infinity, -Infinity]; }
    /* A box, and the same along the two diagonals of the floor: that tells a disc from a square. */
    function see(b, x, y, z) { var p = x + y, q = x - y; if (p < b[6]) b[6] = p; if (q < b[7]) b[7] = q; if (p > b[8]) b[8] = p; if (q > b[9]) b[9] = q; if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (z < b[2]) b[2] = z; if (x > b[3]) b[3] = x; if (y > b[4]) b[4] = y; if (z > b[5]) b[5] = z; }
    /* The box to show: the middle and how far the scene reaches from it. */
    function aim() {
      if (!seen || !(seen[3] >= seen[0])) return null;
      var c = [(seen[0] + seen[3]) / 2, (seen[1] + seen[4]) / 2, (seen[2] + seen[5]) / 2], r = Math.max(seen[3] - seen[0], seen[4] - seen[1], (seen[5] - seen[2]) * (flat ? 0 : 1)) / 2 || 1;
      return {c: c, r: r};
    }
    /* The drum round the scene, for the camera: turned any way, nothing leaves the picture. */
    var drum = [SIZE * (o.wide || 1) * (o.half ? 1.2 : 1), SIZE * (o.tall || 0.7)], asked = 0;
    function stand() {
      if (!solid || o.half || !seen || !(seen[3] >= seen[0])) return;
      var z = SIZE / box.r, rho = Math.max(seen[3] - seen[0], seen[4] - seen[1], (seen[8] - seen[6]) / Math.SQRT2, (seen[9] - seen[7]) / Math.SQRT2) / 2 * z, h = (seen[5] - seen[2]) / 2 * z;
      if (Math.abs(rho - drum[0]) + Math.abs(h - drum[1]) < 0.15 || (asked && last - asked < 0.4)) return;
      drum = [Math.max(rho, SIZE * 0.4), h]; asked = last || 0.001; st.refit(); if (born == null || last - born < 0.1) st.cam.radius = st.cam.wantRadius;
    }
    function X3(x) { return (x - mid[0]) * k; }
    function Y3(z) { return (z - mid[2]) * k; }
    function Z3(y) { return -(y - mid[1]) * k; }

    // -- the shapes, solid ------------------------------------------------------------------------------
    function colours(ob) { return [new THREE.Color(ob.color || "#8fd0ff"), new THREE.Color(ob.color2 || ob.color || "#8fd0ff")]; }
    var home = null;                                     // the group of the shape being made: all of it is hidden together
    var MAKE = {
      curve: function (ob) {
        var N = 0, sides = ob.thick > 0.13 ? 16 : 10, geo = new THREE.BufferGeometry(), mat = skin({vertexColors: true, transparent: true, emissive: 0x0a1420}), mesh = new THREE.Mesh(geo, mat), P = null, pos, nor, col, c = colours(ob), pen = null, tail = null, cs = [], sn = [];
        for (var i = 0; i <= sides; i++) { cs.push(Math.cos(i / sides * 2 * Math.PI)); sn.push(Math.sin(i / sides * 2 * Math.PI)); }
        mesh.frustumCulled = false; home.add(mesh);
        if (ob.trace) { pen = AV.scene3.glow("#ffffff", 0.75); tail = AV.ribbon(150, ob.pen || "#ffffff", {width: 3, gain: 0.85, depthTest: false}); home.add(pen, tail); }
        function allot(n) {
          N = n; pos = new Float32Array((n + 1) * (sides + 1) * 3); nor = new Float32Array(pos.length); col = new Float32Array(pos.length); P = new Float32Array((n + 1) * 3);
          var ix = new Uint32Array(n * sides * 6), m = 0, a;
          for (var r = 0; r < n; r++) for (var q = 0; q < sides; q++) { a = r * (sides + 1) + q; ix[m++] = a; ix[m++] = a + 1; ix[m++] = a + sides + 1; ix[m++] = a + 1; ix[m++] = a + sides + 2; ix[m++] = a + sides + 1; }
          geo.setIndex(new THREE.BufferAttribute(ix, 1));
          geo.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage)); geo.setAttribute("normal", new THREE.BufferAttribute(nor, 3).setUsage(THREE.DynamicDrawUsage)); geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
          for (r = 0; r <= n; r++) for (q = 0; q <= sides; q++) { a = (r * (sides + 1) + q) * 3; var f = ob.color2 ? r / n : 0; f = ob.loop ? 1 - Math.abs(2 * f - 1) : f; col[a] = c[0].r + (c[1].r - c[0].r) * f; col[a + 1] = c[0].g + (c[1].g - c[0].g) * f; col[a + 2] = c[0].b + (c[1].b - c[0].b) * f; }
        }
        function sample() {
          var a = ob.from(), b = ob.to(), e = fresh(), n = 0;
          for (var r = 0; r <= N; r++) {
            ob.at(a + (b - a) * r / N, tmp);
            var good = isFinite(tmp[0]) && isFinite(tmp[1]) && isFinite(tmp[2]);
            if (good) { see(e, tmp[0], tmp[1], tmp[2]); n++; }
            P[r * 3] = good ? X3(tmp[0]) : NaN; P[r * 3 + 1] = good ? Y3(tmp[2]) : NaN; P[r * 3 + 2] = good ? Z3(tmp[1]) : NaN;
          }
          return n > 1 ? e : null;
        }
        function sharp() {                               // the largest turn between two pieces
          var most = 0;
          for (var r = 1; r < N; r++) {
            var ax = P[r * 3] - P[r * 3 - 3], ay = P[r * 3 + 1] - P[r * 3 - 2], az = P[r * 3 + 2] - P[r * 3 - 1], bx = P[r * 3 + 3] - P[r * 3], by = P[r * 3 + 4] - P[r * 3 + 1], bz = P[r * 3 + 5] - P[r * 3 + 2], l = Math.hypot(ax, ay, az) * Math.hypot(bx, by, bz);
            if (l > 1e-9) most = Math.max(most, 1 - (ax * bx + ay * by + az * bz) / l);
          }
          return most;
        }
        return {ob: ob, mesh: mesh, mats: [mat],
          update: function (full) {
            if (!N) allot(240);
            var e = sample();
            if (full) { while (N < (ob.moves ? 480 : 960) && sharp() > 0.03) { allot(N * 2); e = sample(); } }
            var rad = ob.thick || 0.05, px = 0, py = 1, pz = 0, first = true, w = sides + 1, joined = Math.hypot(P[0] - P[N * 3], P[1] - P[N * 3 + 1], P[2] - P[N * 3 + 2]) < 0.02;
            for (var r = 0; r <= N; r++) {
              var i0 = Math.max(0, r - 1) * 3, i1 = Math.min(N, r + 1) * 3, x = P[r * 3], y = P[r * 3 + 1], z = P[r * 3 + 2];
              if (joined && r === 0) i0 = (N - 1) * 3; if (joined && r === N) i1 = 3;
              var tx = P[i1] - P[i0], ty = P[i1 + 1] - P[i0 + 1], tz = P[i1 + 2] - P[i0 + 2], l = Math.hypot(tx, ty, tz), bad = !(x === x) || !(l === l), R = bad ? 0 : rad;
              if (bad) { x = x === x ? x : 0; y = y === y ? y : 0; z = z === z ? z : 0; tx = 0; ty = 0; tz = 1; l = 1; } else if (l < 1e-9) { tx = 0; ty = 0; tz = 1; l = 1; }
              tx /= l; ty /= l; tz /= l;
              if (first) { if (Math.abs(ty) > 0.9) { px = 1; py = 0; } first = false; }
              var d = px * tx + py * ty + pz * tz; px -= d * tx; py -= d * ty; pz -= d * tz;
              var s = Math.hypot(px, py, pz); if (s < 1e-6) { px = -ty; py = tx; pz = 0; s = Math.hypot(px, py, pz) || 1; if (s === 1 && !px && !py) px = 1; }
              px /= s; py /= s; pz /= s;
              var qx = ty * pz - tz * py, qy = tz * px - tx * pz, qz = tx * py - ty * px;
              if (!joined) { if (r === 0 || r === N) R *= 0.02; else if (r === 1 || r === N - 1) R *= 0.8; }
              for (var q = 0; q < w; q++) {
                var a = (r * w + q) * 3, nx = px * cs[q] + qx * sn[q], ny = py * cs[q] + qy * sn[q], nz = pz * cs[q] + qz * sn[q];
                nor[a] = nx; nor[a + 1] = ny; nor[a + 2] = nz; pos[a] = x + nx * R; pos[a + 1] = y + ny * R; pos[a + 2] = z + nz * R;
              }
            }
            geo.attributes.position.needsUpdate = geo.attributes.normal.needsUpdate = true;
            return e;
          },
          frame: function (grown) {
            geo.setDrawRange(0, Math.ceil(N * grown) * sides * 6);
            if (!pen) return;
            var f = S.lap(ob.lap), n = 150, W = new Float32Array((n + 1) * 3), m = 0, at = f * N;
            for (var j = n; j >= 0; j--) {
              var u = at - j * N * 0.13 / n; if (u < 0) { if (!ob.loop) continue; u += N; }
              var i = Math.min(N - 1, Math.floor(u)), h = u - i, a = i * 3;
              if (!(P[a] === P[a] && P[a + 3] === P[a + 3])) { m = 0; continue; }
              W[m * 3] = P[a] + (P[a + 3] - P[a]) * h; W[m * 3 + 1] = P[a + 1] + (P[a + 4] - P[a + 1]) * h; W[m * 3 + 2] = P[a + 2] + (P[a + 5] - P[a + 2]) * h; m++;
            }
            pen.visible = m > 0;
            if (m) pen.position.set(W[m * 3 - 3], W[m * 3 - 2], W[m * 3 - 1]);
            tail.ribbon.set(W, m); tail.ribbon.update(); tail.ribbon.material.uniforms.size.value.set(st.canvas.width, st.canvas.height);
          }};
      },
      surface: function (ob) {
        var nu = ob.nu || 96, nv = ob.nv || 64, w = nv + 1, count = (nu + 1) * w, pos = new Float32Array(count * 3), raw = new Float32Array(count * 3), nor = new Float32Array(count * 3), col = new Float32Array(count * 3), uv = new Float32Array(count * 2), c = colours(ob);
        var geo = new THREE.BufferGeometry(), ix = new Uint32Array(nu * nv * 6), m = 0, a, i, j, lines = [], gap = Math.max(1, Math.round(nu / 24)), gapV = Math.max(1, Math.round(nv / 16));
        for (i = 0; i < nu; i++) for (j = 0; j < nv; j++) { a = i * w + j; ix[m++] = a; ix[m++] = a + 1; ix[m++] = a + w; ix[m++] = a + 1; ix[m++] = a + w + 1; ix[m++] = a + w; }
        for (i = 0; i <= nu; i += gap) for (j = 0; j < nv; j++) lines.push(i * w + j, i * w + j + 1);
        for (j = 0; j <= nv; j += gapV) for (i = 0; i < nu; i++) lines.push(i * w + j, i * w + j + w);
        geo.setIndex(new THREE.BufferAttribute(ix, 1));
        var pa = new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage);
        geo.setAttribute("position", pa); geo.setAttribute("normal", new THREE.BufferAttribute(nor, 3).setUsage(THREE.DynamicDrawUsage)); geo.setAttribute("color", new THREE.BufferAttribute(col, 3).setUsage(THREE.DynamicDrawUsage));
        var clear = ob.opacity != null && ob.opacity < 1, mat = skin(Object.assign({vertexColors: true, side: THREE.DoubleSide, transparent: true, opacity: ob.opacity == null ? 1 : ob.opacity, depthWrite: !clear, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, roughness: 0.42}, ob.skin || {}));
        var mesh = new THREE.Mesh(geo, mat), lg = new THREE.BufferGeometry(), lm = new THREE.LineBasicMaterial({color: ob.wireColor || 0xffffff, transparent: true, opacity: ob.wireAlpha || (clear ? 0.16 : 0.2), depthWrite: false}), net = new THREE.LineSegments(lg, lm);
        lg.setIndex(lines); lg.setAttribute("position", pa);
        mesh.frustumCulled = net.frustumCulled = false; if (clear) mesh.renderOrder = 2;
        home.add(mesh, net);
        var low = -Infinity, high = Infinity;
        return {ob: ob, mesh: mesh, mats: [mat, lm],
          update: function (full) {
            var r = ob.range(), e = fresh(), n = 0, i, j, q, x, y, z;
            for (i = 0; i <= nu; i++) for (j = 0; j <= nv; j++) {
              var u = r[0] + (r[1] - r[0]) * i / nu, v = r[2] + (r[3] - r[2]) * j / nv; q = i * w + j;
              ob.at(u, v, tmp); uv[q * 2] = u; uv[q * 2 + 1] = v;
              raw[q * 3] = tmp[0]; raw[q * 3 + 1] = tmp[1]; raw[q * 3 + 2] = tmp[2];
            }
            if (full && ob.clip !== false) {                // a pole must not flatten the rest: heights far outside the usual ones are cut
              var hs = []; for (q = 0; q < count; q += 7) if (isFinite(raw[q * 3 + 2])) hs.push(raw[q * 3 + 2]);
              hs.sort(function (p, s) { return p - s; });
              var p0 = hs[Math.floor(hs.length * 0.03)], p1 = hs[Math.floor(hs.length * 0.97)], wide = p1 - p0; low = hs.length > 20 ? p0 - wide * 0.9 - 1e-9 : -Infinity; high = hs.length > 20 ? p1 + wide * 0.9 + 1e-9 : Infinity;
              if (hs.length && hs[0] >= low - wide * 1.2 && hs[hs.length - 1] <= high + wide * 1.2) { low = -Infinity; high = Infinity; }
            }
            for (q = 0; q < count; q++) {
              x = raw[q * 3]; y = raw[q * 3 + 1]; z = raw[q * 3 + 2]; if (z < low) z = low; if (z > high) z = high;
              if (isFinite(x) && isFinite(y) && isFinite(z)) { see(e, x, y, z); n++; raw[q * 3 + 2] = z; pos[q * 3] = X3(x); pos[q * 3 + 1] = Y3(z); pos[q * 3 + 2] = Z3(y); } else { raw[q * 3] = NaN; var p = q ? q - 1 : 0; pos[q * 3] = pos[p * 3] || 0; pos[q * 3 + 1] = pos[p * 3 + 1] || 0; pos[q * 3 + 2] = pos[p * 3 + 2] || 0; }
            }
            var tall = e[5] - e[2] || 1;
            for (i = 0; i <= nu; i++) for (j = 0; j <= nv; j++) {
              q = i * w + j;
              var A = (i < nu ? q + w : q) * 3, B = (i ? q - w : q) * 3, C = (j < nv ? q + 1 : q) * 3, D = (j ? q - 1 : q) * 3;
              var ax = pos[A] - pos[B], ay = pos[A + 1] - pos[B + 1], az = pos[A + 2] - pos[B + 2], bx = pos[C] - pos[D], by = pos[C + 1] - pos[D + 1], bz = pos[C + 2] - pos[D + 2];
              var nx = by * az - bz * ay, ny = bz * ax - bx * az, nz = bx * ay - by * ax, l = Math.hypot(nx, ny, nz);
              if (l > 1e-12) { nor[q * 3] = nx / l; nor[q * 3 + 1] = ny / l; nor[q * 3 + 2] = nz / l; } else if (j) { nor[q * 3] = nor[q * 3 - 3]; nor[q * 3 + 1] = nor[q * 3 - 2]; nor[q * 3 + 2] = nor[q * 3 - 1]; } else { nor[q * 3] = 0; nor[q * 3 + 1] = 1; nor[q * 3 + 2] = 0; }
              var f = ob.shade ? ob.shade(uv[q * 2], uv[q * 2 + 1], raw[q * 3], raw[q * 3 + 1], raw[q * 3 + 2]) : (raw[q * 3 + 2] - e[2]) / tall;
              f = f > 1 ? 1 : f > 0 ? f : 0;
              if (ob.paint) { ob.paint(f, tmp, raw[q * 3 + 2]); col[q * 3] = tmp[0]; col[q * 3 + 1] = tmp[1]; col[q * 3 + 2] = tmp[2]; } else { col[q * 3] = c[0].r + (c[1].r - c[0].r) * f; col[q * 3 + 1] = c[0].g + (c[1].g - c[0].g) * f; col[q * 3 + 2] = c[0].b + (c[1].b - c[0].b) * f; }
            }
            pa.needsUpdate = geo.attributes.normal.needsUpdate = geo.attributes.color.needsUpdate = true;
            net.visible = ob.wire ? !!ob.wire() : false;
            return n ? e : null;
          },
          frame: function (grown) { geo.setDrawRange(0, Math.ceil(nu * grown) * nv * 6); lg.setDrawRange(0, grown < 1 ? 0 : Infinity); }};
      },
      ball: function (ob) {
        var most = ob.max || 600, many = most > 40, mat = skin({transparent: true, emissive: 0x0a1420}), mesh = new THREE.InstancedMesh(ob.shape === "cube" ? new THREE.BoxGeometry(2, 2, 2) : new THREE.SphereGeometry(1, most > 1000 ? 8 : many ? 18 : 36, most > 1000 ? 6 : many ? 12 : 24), mat, most), c = colours(ob), mix = new THREE.Color(), at = new Float32Array(most * 3), n = 0, trails = [], sizes = new Float32Array(most), halo = null;
        mesh.frustumCulled = false; mesh.setColorAt(0, c[0]); home.add(mesh);
        if (ob.trail) for (var i = 0; i < Math.min(12, most); i++) { var rb = AV.ribbon(ob.trail, ob.tints ? ob.tints[i % ob.tints.length] : ob.color2 || ob.color || "#8fd0ff", {width: (ob.trailWidth || 2.6) * Math.min(1.5, window.devicePixelRatio || 1), gain: 0.95, gap: SIZE * 0.7}); trails.push(rb); home.add(rb); }
        if (ob.glow) { halo = AV.scene3.glow(ob.color, 1); home.add(halo); }
        return {ob: ob, mesh: mesh, mats: [mat], trails: trails,
          clear: function () { trails.forEach(function (x) { x.ribbon.clear(); }); },
          push: function () { var m = Math.min(trails.length, ob.count ? ob.count() : 1); for (var i = 0; i < m; i++) { ob.at(i, tmp); if (isFinite(tmp[0] + tmp[1] + tmp[2])) trails[i].ribbon.push(X3(tmp[0]), Y3(tmp[2]), Z3(tmp[1])); } },
          update: function () {
            var e = fresh(), good = 0, i;
            n = Math.max(0, Math.min(most, Math.round(ob.count ? ob.count() : 1)));
            for (i = 0; i < n; i++) {
              ob.at(i, tmp); var ok = isFinite(tmp[0] + tmp[1] + tmp[2]); if (ok) { see(e, tmp[0], tmp[1], tmp[2]); good++; }
              at[i * 3] = ok ? X3(tmp[0]) : 1e6; at[i * 3 + 1] = ok ? Y3(tmp[2]) : 0; at[i * 3 + 2] = ok ? Z3(tmp[1]) : 0;
              sizes[i] = ob.size ? Math.max(0, ob.size(i)) * (ob.sized ? k : 1) : many ? 0.09 : 0.16;
              if (ob.tints) mix.set(ob.tints[i % ob.tints.length]); else { var f = ob.shade ? ob.shade(i, tmp) : n > 1 && ob.color2 ? i / (n - 1) : 0; mix.copy(c[0]).lerp(c[1], f > 0 ? Math.min(1, f) : 0); }
              mesh.setColorAt(i, mix);
            }
            mesh.instanceColor.needsUpdate = true;
            return good ? e : null;
          },
          frame: function (grown) {
            for (var i = 0; i < n; i++) { var f = grown >= 1 ? 1 : ob.when ? AV.clamp((grown - ob.when(i) * 0.8) / 0.2, 0, 1) : AV.clamp(grown * 1.8 - 0.8 * i / Math.max(1, n), 0, 1); dummy.position.set(at[i * 3], at[i * 3 + 1], at[i * 3 + 2]); dummy.quaternion.identity(); dummy.scale.setScalar(Math.max(1e-5, sizes[i] * f)); dummy.updateMatrix(); mesh.setMatrixAt(i, dummy.matrix); }
            mesh.count = n; mesh.instanceMatrix.needsUpdate = true;
            if (halo) { halo.position.set(at[0], at[1], at[2]); halo.scale.setScalar(sizes[0] * 7); halo.visible = n > 0; }
            trails.forEach(function (x, j) { x.visible = j < n; x.ribbon.material.uniforms.size.value.set(st.canvas.width, st.canvas.height); x.ribbon.update(); });
          },
          spot: function (i, v) { v.set(at[i * 3], at[i * 3 + 1] + sizes[i], at[i * 3 + 2]); world.localToWorld(v); }};
      },
      rod: function (ob) {
        var most = ob.max || 600, head = ob.type === "arrow" || ob.type === "field", mat = skin({transparent: true, emissive: 0x0a1420}), bar = new THREE.CylinderGeometry(ob.taper || 1, 1, 1, most > 1000 ? 7 : most > 12 ? 12 : 32, 1), mesh = new THREE.InstancedMesh(bar, mat, most), tips = null, c = colours(ob), mix = new THREE.Color(), n = 0, E = new Float32Array(most * 6), W = new Float32Array(most);
        bar.translate(0, 0.5, 0); mesh.frustumCulled = false; mesh.setColorAt(0, c[0]); home.add(mesh);
        if (head) { var cone = new THREE.ConeGeometry(1, 1, most > 200 ? 8 : 16); cone.translate(0, -0.5, 0); tips = new THREE.InstancedMesh(cone, mat, most); tips.frustumCulled = false; tips.setColorAt(0, c[0]); home.add(tips); }
        return {ob: ob, mesh: mesh, mats: [mat],
          update: function () {
            var e = fresh(), good = 0;
            n = Math.max(0, Math.min(most, Math.round(ob.count ? ob.count() : 1)));
            for (var i = 0; i < n; i++) {
              ob.ends(i, six); var ok = isFinite(six[0] + six[1] + six[2] + six[3] + six[4] + six[5]);
              if (ok) { good++; if (!ob.outside) { see(e, six[0], six[1], six[2]); see(e, six[3], six[4], six[5]); } }
              E[i * 6] = ok ? X3(six[0]) : 0; E[i * 6 + 1] = ok ? Y3(six[2]) : 0; E[i * 6 + 2] = ok ? Z3(six[1]) : 0; E[i * 6 + 3] = ok ? X3(six[3]) : 0; E[i * 6 + 4] = ok ? Y3(six[5]) : 0; E[i * 6 + 5] = ok ? Z3(six[4]) : 0;
              W[i] = ob.size ? Math.max(0, ob.size(i)) : 0.045;
              var f = ob.shade ? ob.shade(i, six) : n > 1 && ob.color2 ? i / (n - 1) : 0; mix.copy(c[0]).lerp(c[1], f > 0 ? Math.min(1, f) : 0); mesh.setColorAt(i, mix); if (tips) tips.setColorAt(i, mix);
            }
            mesh.instanceColor.needsUpdate = true; if (tips) tips.instanceColor.needsUpdate = true;
            return good && !ob.outside ? e : null;
          },
          frame: function (grown) {
            for (var i = 0; i < n; i++) {
              v0.set(E[i * 6], E[i * 6 + 1], E[i * 6 + 2]); v1.set(E[i * 6 + 3], E[i * 6 + 4], E[i * 6 + 5]).sub(v0);
              var l = v1.length(), h = tips ? ob.dart ? l : Math.min(W[i] * 5.5, l * 0.5) : 0, r = tips ? ob.dart ? 1e-5 : Math.min(W[i], h * 0.24) : W[i];
              if (l > 1e-6) q0.setFromUnitVectors(up, v1.multiplyScalar(1 / l)); else q0.identity();
              var up2 = grown >= 1 || !ob.when ? grown : AV.clamp((grown - ob.when(i) * 0.85) / 0.15, 0, 1), len = Math.max(1e-5, l * up2);
              if (up2 <= 0) r = 1e-5;
              dummy.position.copy(v0); dummy.quaternion.copy(q0); dummy.scale.set(l > 1e-6 ? r : 1e-5, Math.max(1e-5, len - h * 0.98), l > 1e-6 ? r : 1e-5); dummy.updateMatrix(); mesh.setMatrixAt(i, dummy.matrix);
              if (tips) { dummy.position.copy(v0).addScaledVector(v1, l > 1e-6 ? len : 0); dummy.scale.set(Math.max(1e-5, h * 0.42), Math.max(1e-5, h), Math.max(1e-5, h * 0.42)); dummy.updateMatrix(); tips.setMatrixAt(i, dummy.matrix); }
            }
            mesh.count = n; mesh.instanceMatrix.needsUpdate = true; if (tips) { tips.count = n; tips.instanceMatrix.needsUpdate = true; }
          }};
      },
      flow: function (ob) {
        var cur = current(ob), T = cur.T, most = cur.most, pos = new Float32Array(most * (T - 1) * 6), col = new Float32Array(most * (T - 1) * 6), geo = new THREE.BufferGeometry(), mat = new THREE.LineBasicMaterial({vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false}), mesh = new THREE.LineSegments(geo, mat), c = colours(ob);
        var hp = new Float32Array(most * 3), hc = new Float32Array(most * 3), hg = new THREE.BufferGeometry(), dot = AV.scene3.texture(64, 64, function (q) { var d = q.createRadialGradient(32, 32, 0, 32, 32, 32); d.addColorStop(0, "#fff"); d.addColorStop(0.35, "rgba(255,255,255,.75)"); d.addColorStop(1, "rgba(255,255,255,0)"); q.fillStyle = d; q.fillRect(0, 0, 64, 64); });
        var hm = new THREE.PointsMaterial({size: ob.dot || 0.17, map: dot, vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false}), heads = new THREE.Points(hg, hm);
        geo.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage)); geo.setAttribute("color", new THREE.BufferAttribute(col, 3).setUsage(THREE.DynamicDrawUsage));
        hg.setAttribute("position", new THREE.BufferAttribute(hp, 3).setUsage(THREE.DynamicDrawUsage)); hg.setAttribute("color", new THREE.BufferAttribute(hc, 3).setUsage(THREE.DynamicDrawUsage));
        mesh.frustumCulled = heads.frustumCulled = false; home.add(mesh, heads);
        return {ob: ob, mesh: mesh, mats: [mat, hm], clear: cur.clear, step: cur.step,
          update: function () { c = colours(ob); return cur.box(); },
          frame: function (grown) {
            var m = 0, n = cur.n(), H = cur.hist, R = ob.reach || 2;
            for (var i = 0; i < n; i++) {
              var f = cur.quick[i], r = c[0].r + (c[1].r - c[0].r) * f, gg = c[0].g + (c[1].g - c[0].g) * f, b = c[0].b + (c[1].b - c[0].b) * f, len = cur.age[i], edge = cur.fade(i) * grown;
              for (var j = 0; j < T - 1; j++) {
                var a = (i * T + (cur.head + T - j) % T) * 3, d = (i * T + (cur.head + T - j - 1) % T) * 3, on = j + 1 < len ? 1 : 0, g0 = on * edge * Math.pow(1 - j / (T - 1), 1.6) * 0.85, g1 = on * edge * Math.pow(1 - (j + 1) / (T - 1), 1.6) * 0.85;
                if (!on) d = a;
                pos[m] = X3(H[a]); pos[m + 1] = Y3(H[a + 2]); pos[m + 2] = Z3(H[a + 1]); pos[m + 3] = X3(H[d]); pos[m + 4] = Y3(H[d + 2]); pos[m + 5] = Z3(H[d + 1]);
                col[m] = r * g0; col[m + 1] = gg * g0; col[m + 2] = b * g0; col[m + 3] = r * g1; col[m + 4] = gg * g1; col[m + 5] = b * g1; m += 6;
              }
              var q = (i * T + cur.head) * 3; hp[i * 3] = X3(H[q]); hp[i * 3 + 1] = Y3(H[q + 2]); hp[i * 3 + 2] = Z3(H[q + 1]); hc[i * 3] = r * edge; hc[i * 3 + 1] = gg * edge; hc[i * 3 + 2] = b * edge;
            }
            geo.setDrawRange(0, m / 3); hg.setDrawRange(0, n);
            geo.attributes.position.needsUpdate = geo.attributes.color.needsUpdate = hg.attributes.position.needsUpdate = hg.attributes.color.needsUpdate = true;
          }};
      }
    };
    MAKE.arrow = MAKE.rod;
    MAKE.field = function (ob) { return MAKE.rod(lattice(ob)); };

    /* Arrows on a grid: where the current is strong they are long and take the second colour. */
    function lattice(ob) {
      var G = [], n = ob.grid || (flat ? 13 : 5), R = ob.reach || 2, z, y, x, top = 1, cell = 2 * R / n, m = flat ? 1 : n;
      for (z = 0; z < m; z++) for (y = 0; y < n; y++) for (x = 0; x < n; x++) G.push([(x + 0.5) * cell - R, (y + 0.5) * cell - R, flat ? 0 : (z + 0.5) * cell - R]);
      var push = [0, 0, 0], L2 = new Float32Array(G.length);
      function all() { top = 1e-12; G.forEach(function (p, i) { ob.push(p[0], p[1], p[2], push); var l = Math.hypot(push[0], push[1], push[2]); L2[i] = isFinite(l) ? l : 0; top = Math.max(top, L2[i]); }); }
      return Object.assign({}, ob, {type: "field", max: G.length, before: all, count: function () { return G.length; }, size: function () { return Math.min(0.045, cell * SIZE / (o.half || R) * 0.045); },
        ends: function (i, out) {
          var p = G[i]; ob.push(p[0], p[1], p[2], push); var l = Math.hypot(push[0], push[1], push[2]), s = l > 1e-12 ? cell * 0.82 * Math.pow(l / top, 0.5) / l : 0;
          for (var j = 0; j < 3; j++) { out[j] = p[j] - push[j] * s / 2; out[j + 3] = p[j] + push[j] * s / 2; }
        }, shade: function (i) { return Math.sqrt(L2[i] / top); }});
    }
    /* Particles that drift with a current; each lives a few seconds and is born again somewhere else. */
    function current(ob) {
      var most = ob.max || 900, T = Math.max(3, Math.min(40, ob.trail || 14)), H = new Float32Array(most * T * 3), age = new Float32Array(most), life = new Float32Array(most), born2 = new Float32Array(most), quick = new Float32Array(most), rnd = AV.random(11), R = ob.reach || 2, p = [0, 0, 0], q = [0, 0, 0], top = 0;
      var C = {T: T, most: most, hist: H, age: age, quick: quick, head: 0, n: function () { return Math.min(most, Math.round(ob.count ? ob.count() : 500)); }, box: function () { return [-R, -R, flat ? 0 : -R, R, R, flat ? 0 : R, -2 * R, -2 * R, 2 * R, 2 * R]; },
        fade: function (i) { return Math.min(1, born2[i] * 2, Math.max(0, (life[i] - born2[i]) * 2)); }, clear: function () { for (var i = 0; i < most; i++) spawn(i, true); },
        step: function (dt) {
          var n = C.n(), h = (C.head + 1) % T, i, best = 0; dt *= ob.rate ? ob.rate() : 1;
          for (i = 0; i < n; i++) {
            var a = (i * T + C.head) * 3, b = (i * T + h) * 3, x = H[a], y = H[a + 1], z = H[a + 2];
            ob.push(x, y, z, p); ob.push(x + p[0] * dt / 2, y + p[1] * dt / 2, z + p[2] * dt / 2, q);
            var l = Math.hypot(q[0], q[1], q[2]), s = l > 0 && isFinite(l) ? Math.min(1, R * 0.12 / (l * dt)) : 0;
            H[b] = x + (s ? q[0] * dt * s : 0); H[b + 1] = y + (s ? q[1] * dt * s : 0); H[b + 2] = z + (s ? q[2] * dt * s : 0);
            if (l > best && isFinite(l)) best = l; quick[i] = top > 0 ? Math.min(1, Math.sqrt(l / top)) : 0; age[i]++; born2[i] += 1 / 60;
          }
          C.head = h; top = top ? top + (best - top) * 0.05 : best;
          for (i = 0; i < n; i++) { b = (i * T + h) * 3; if (born2[i] > life[i] || Math.abs(H[b]) > R * 1.05 || Math.abs(H[b + 1]) > R * 1.05 || Math.abs(H[b + 2]) > R * 1.05 || !isFinite(H[b])) spawn(i); }
        }};
      function spawn(i, first) { var x = (rnd() * 2 - 1) * R, y = (rnd() * 2 - 1) * R, z = flat ? 0 : (rnd() * 2 - 1) * R; for (var j = 0; j < T; j++) { var a = (i * T + j) * 3; H[a] = x; H[a + 1] = y; H[a + 2] = z; } age[i] = 1; life[i] = 2 + rnd() * 5; born2[i] = first ? rnd() * life[i] : 0; }
      C.clear();
      return C;
    }

    // -- the same shapes with a pen: flat scenes, and every scene where there is no graphics card ---------------
    var DRAW = {
      curve: function (ob) {
        var P = null, W = null, N = 700;
        return {ob: ob, update: function () { var a = ob.from(), b = ob.to(), e = fresh(), n = 0; P = P || new Float64Array((N + 1) * 3); for (var i = 0; i <= N; i++) { ob.at(a + (b - a) * i / N, tmp); P[i * 3] = tmp[0]; P[i * 3 + 1] = tmp[1]; P[i * 3 + 2] = tmp[2]; if (isFinite(tmp[0] + tmp[1] + tmp[2])) { see(e, tmp[0], tmp[1], tmp[2]); n++; } } return n > 1 ? e : null; },
          frame: function (grown, px, fade) {
            var n = Math.floor(N * grown); W = W || new Float32Array((N + 1) * 2);
            for (var i = 0; i <= n; i++) { px(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], six); W[i * 2] = six[0]; W[i * 2 + 1] = six[1]; }
            L.pen.line(W, ob.color || "#8fd0ff", Math.max(1.4, (ob.thick || 0.05) * 42), {n: (n + 1) * 2, glow: !ob.quiet, alpha: (ob.alpha || 1) * fade * (ob.trace && grown >= 1 ? 0.75 : 1)});
            if (!ob.trace) return;
            var f = S.lap(ob.lap), at = f * N, from = at - N * 0.13;
            for (var s = 0; s < 6; s++) { var lo = Math.max(0, Math.floor(from + (at - from) * s / 6)), hi = Math.min(n, Math.ceil(from + (at - from) * (s + 1) / 6)); if (hi > lo) L.pen.line(W, "#ffffff", 2.4, {from: lo * 2, n: (hi + 1) * 2, alpha: fade * 0.75 * (s + 1) / 6}); }
            var j = Math.min(n, Math.floor(at)); L.pen.dot(W[j * 2], W[j * 2 + 1], 5, "#ffffff", {glow: 4});
          }};
      },
      surface: function (ob) {
        var nu = 28, nv = 18, P = new Float64Array((nu + 1) * (nv + 1) * 3), K = new Float32Array((nu + 1) * (nv + 1));
        return {ob: ob, update: function () { var r = ob.range(), e = fresh(), n = 0, q = 0, i; for (i = 0; i <= nu; i++) for (var j = 0; j <= nv; j++, q++) { var u = r[0] + (r[1] - r[0]) * i / nu, v = r[2] + (r[3] - r[2]) * j / nv; ob.at(u, v, tmp); P[q * 3] = tmp[0]; P[q * 3 + 1] = tmp[1]; P[q * 3 + 2] = tmp[2]; K[q] = ob.shade ? ob.shade(u, v, tmp[0], tmp[1], tmp[2]) : NaN; if (isFinite(tmp[0] + tmp[1] + tmp[2])) { see(e, tmp[0], tmp[1], tmp[2]); n++; } } for (i = 0; i < K.length; i++) if (K[i] !== K[i]) K[i] = (P[i * 3 + 2] - e[2]) / (e[5] - e[2] || 1); return n ? e : null; },
          frame: function (grown, px, fade) {
            var w = nv + 1, a = ob.color || "#8fd0ff", b = ob.color2 || a, i, j, q, alpha = (ob.opacity == null ? 1 : Math.max(0.35, ob.opacity)) * 0.75 * fade;
            function piece(m, n) { px(P[m * 3], P[m * 3 + 1], P[m * 3 + 2], six); var x = six[0], y = six[1]; px(P[n * 3], P[n * 3 + 1], P[n * 3 + 2], six); if (isFinite(x + y + six[0] + six[1])) L.pen.seg(x, y, six[0], six[1], AV.mix(a, b, AV.clamp((K[m] + K[n]) / 2, 0, 1)), 1.1, {alpha: alpha}); }
            for (i = 0; i <= nu * grown; i++) for (j = 0; j <= nv; j++) { q = i * w + j; if (j < nv) piece(q, q + 1); if (i < Math.floor(nu * grown)) piece(q, q + w); }
          }};
      },
      ball: function (ob) {
        var at = [], n = 0, trails = [], sz = [], cl = [], e;
        return {ob: ob, clear: function () { trails = []; },
          push: function () { var m = Math.min(12, ob.count ? ob.count() : 1); if (!ob.trail) return; for (var i = 0; i < m; i++) { ob.at(i, tmp); (trails[i] = trails[i] || []).push(tmp[0], tmp[1], tmp[2]); if (trails[i].length > ob.trail * 3) trails[i].splice(0, trails[i].length - ob.trail * 3); } },
          update: function () { e = fresh(); n = Math.min(ob.max || 600, Math.round(ob.count ? ob.count() : 1)); var good = 0; for (var i = 0; i < n; i++) { ob.at(i, tmp); at[i * 3] = tmp[0]; at[i * 3 + 1] = tmp[1]; at[i * 3 + 2] = tmp[2]; if (isFinite(tmp[0] + tmp[1] + tmp[2])) { see(e, tmp[0], tmp[1], tmp[2]); good++; } sz[i] = ob.size ? ob.size(i) * (ob.sized ? k : 1) : n > 40 ? 0.09 : 0.16; cl[i] = ob.tints ? ob.tints[i % ob.tints.length] : AV.mix(ob.color || "#8fd0ff", ob.color2 || ob.color || "#8fd0ff", AV.clamp(ob.shade ? ob.shade(i, tmp) : n > 1 ? i / (n - 1) : 0, 0, 1)); } return good ? e : null; },
          frame: function (grown, px, fade, unit) {
            trails.forEach(function (T, i) { if (i >= n) return; var m = T.length / 3, W = new Float32Array(m * 2), parts = 10, far = (box ? box.r : o.half || 1) * 0.7; for (var j = 0; j < m; j++) { px(T[j * 3], T[j * 3 + 1], T[j * 3 + 2], six); var cut = j && Math.hypot(T[j * 3] - T[j * 3 - 3], T[j * 3 + 1] - T[j * 3 - 2], T[j * 3 + 2] - T[j * 3 - 1]) > far; W[j * 2] = cut ? NaN : six[0]; W[j * 2 + 1] = cut ? NaN : six[1]; } for (var s = 0; s < parts; s++) { var lo = Math.floor(m * s / parts), hi = Math.min(m - 1, Math.floor(m * (s + 1) / parts)); if (hi > lo) L.pen.line(W, ob.tints ? cl[i] : ob.color2 || cl[i], 1.6, {from: lo * 2, n: (hi + 1) * 2, glow: s > 6, alpha: fade * Math.pow((s + 1) / parts, 1.5)}); } });
            for (var i = 0; i < n; i++) { px(at[i * 3], at[i * 3 + 1], at[i * 3 + 2], six); if (isFinite(six[0] + six[1])) { L.g.globalAlpha = fade; L.pen.dot(six[0], six[1], Math.max(1.5, sz[i] * unit * grown), cl[i], n < 60 ? {glow: 2.4} : {}); L.g.globalAlpha = 1; } }
          },
          spot2: function (i, px, out, unit) { px(at[i * 3], at[i * 3 + 1], at[i * 3 + 2], out); out[1] -= sz[i] * unit + 9; }};
      },
      rod: function (ob) {
        var n = 0, E = [], cl = [], head = ob.type !== "rod";
        return {ob: ob, update: function () { var e = fresh(), good = 0; n = Math.min(ob.max || 600, Math.round(ob.count ? ob.count() : 1)); for (var i = 0; i < n; i++) { ob.ends(i, six); for (var j = 0; j < 6; j++) E[i * 6 + j] = six[j]; if (isFinite(six[0] + six[1] + six[2] + six[3] + six[4] + six[5]) && !ob.outside) { see(e, six[0], six[1], six[2]); see(e, six[3], six[4], six[5]); good++; } cl[i] = AV.mix(ob.color || "#8fd0ff", ob.color2 || ob.color || "#8fd0ff", AV.clamp(ob.shade ? ob.shade(i, six) : n > 1 ? i / (n - 1) : 0, 0, 1)); } return good ? e : null; },
          frame: function (grown, px, fade, unit) { for (var i = 0; i < n; i++) { px(E[i * 6], E[i * 6 + 1], E[i * 6 + 2], six); var x = six[0], y = six[1]; px(E[i * 6 + 3], E[i * 6 + 4], E[i * 6 + 5], six); if (!isFinite(x + y + six[0] + six[1])) continue; var X = x + (six[0] - x) * grown, Yq = y + (six[1] - y) * grown, wd = Math.max(1.3, (ob.size ? ob.size(i) : 0.045) * unit * 1.6); if (head) L.pen.arrow(x, y, X, Yq, cl[i], Math.min(3, wd), {alpha: fade}); else L.pen.seg(x, y, X, Yq, cl[i], wd, {alpha: fade}); } }};
      },
      flow: function (ob) {
        var cur = current(Object.assign({}, ob, {max: Math.min(ob.max || 900, 700)})), a = ob.color || "#8fd0ff", b = ob.color2 || a, tones = [0, 1, 2, 3, 4].map(function (i) { return AV.mix(a, b, i / 4); });
        return {ob: ob, clear: cur.clear, step: cur.step, update: function () { a = ob.color || "#8fd0ff"; b = ob.color2 || a; tones = [0, 1, 2, 3, 4].map(function (i) { return AV.mix(a, b, i / 4); }); return cur.box(); }, frame: function (grown, px, fade) {
          var n = cur.n(), T = cur.T, H = cur.hist, G = L.g;
          for (var s = 0; s < 5; s++) for (var part = 0; part < 3; part++) {
            G.beginPath();
            for (var i = 0; i < n; i++) { if (Math.min(4, Math.floor(cur.quick[i] * 5)) !== s) continue; var len = Math.min(cur.age[i], T) - 1, lo = Math.floor(len * part / 3), hi = Math.floor(len * (part + 1) / 3), up2 = true; for (var j = lo; j <= hi; j++) { var q = (i * T + (cur.head + T - j) % T) * 3; px(H[q], H[q + 1], H[q + 2], six); if (up2) { G.moveTo(six[0], six[1]); up2 = false; } else G.lineTo(six[0], six[1]); } }
            L.pen.ink(tones[s], 1.5, {alpha: fade * grown * [0.9, 0.5, 0.2][part]});
          }
        }};
      }
    };
    DRAW.arrow = DRAW.rod;
    DRAW.field = function (ob) { return DRAW.rod(lattice(ob)); };

    // -- building ----------------------------------------------------------------------------------------
    var base = null, deck = null, axes = null, labels = [];
    if (solid) {
      v0 = new THREE.Vector3(); v1 = new THREE.Vector3(); up = new THREE.Vector3(0, 1, 0); q0 = new THREE.Quaternion(); dummy = new THREE.Object3D();
      st = S.st = L.three({radius: 15, theta: view.theta, phi: view.phi, minR: o.near || 3.2, maxR: o.far || 48, auto: 0, fov: 40, fit: function (aspect, tanHalf) { return AV.scene3.fitDrum(drum[0], drum[1], view.phi, o.margin || 0.97)(aspect, tanHalf); }});
      S.light = AV.light3(st, o.light);
      world = S.world = new THREE.Group(); st.scene.add(world);
      if (o.floor !== false) { deck = floor3(16); st.scene.add(deck); deck.position.y = -SIZE * 0.9; }
      if (o.box) { base = AV.box3(1, 1, 1); world.add(base); }
      st.click(function (x, y) { var hit = st.hit(x, y, things.filter(function (q) { return q.mesh && q.ob.label && q.mesh.isMesh; }).map(function (q) { return q.mesh; })); var q = hit && things.filter(function (z) { return z.mesh === hit.object; })[0]; if (S.click && S.click(x, y, hit)) return; if (q && L.choose) L.choose(q.ob.id); });
      st.frame(function () { st.cam.auto = spinning; });
      if (o.reach) st.cam.maxR = o.reach;
    } else {
      g = L.canvas();
      if (flat) L.plane({x: [-1.4, 1.4], y: [-1.1, 1.1], pad: [14, 14, 14, 14]});
    }
    things = o.objects.map(function (ob) {
      if (!solid) return DRAW[ob.type](ob);
      home = new THREE.Group(); world.add(home);
      var q = MAKE[ob.type](ob); q.home = home;
      return q;
    });
    things.forEach(function (q) { q.dim = 1; q.base = (q.mats || []).map(function (m) { return m.opacity; }); });
    if (solid) things.forEach(function (q) { if (q.spot && q.ob.name) st.label(q.ob.name, function (v) { q.spot(0, v); }, "av-3dname"); });
    if (o.state) { Y = Float64Array.from(o.state.y()); run = stepper(o.state.rate, Y.length); }

    function restart() {
      clock = 0; changedAt = last; seen = null;
      if (o.state) { Y.set(o.state.y()); run.reset(); }
      things.forEach(function (q) { if (q.clear) q.clear(); });
      stale = true;
      if (o.lead && o.state) ahead(o.lead);
    }
    function trailing() { things.forEach(function (q) { if (q.push && q.ob.trail) q.push(); }); }
    /* Run the state for a while without drawing: a path is already there when the scene opens. The first time this
       also tells how large the scene is, so it runs twice: once to measure, once to leave the path. */
    function ahead(s) {
      var spots = things.filter(function (q) { return q.ob.type === "ball"; }), e = fresh(), i;
      function look() { spots.forEach(function (q) { var m = Math.min(12, q.ob.count ? q.ob.count() : 1); for (var j = 0; j < m; j++) { q.ob.at(j, tmp); if (isFinite(tmp[0] + tmp[1] + tmp[2])) see(e, tmp[0], tmp[1], tmp[2]); } }); }
      if (!box && !o.half && spots.length) {
        for (i = 0; i < 80; i++) clock += advance(Math.max(s, 6) / 80, look);
        if (e[3] >= e[0]) { seen = e; measure(); var a = aim(); mid = a.c.slice(); k = SIZE / a.r; box = {c: mid.slice(), r: a.r}; stale = true; }
        clock = 0; Y.set(o.state.y()); run.reset(); things.forEach(function (q) { if (q.clear) q.clear(); });
      }
      for (i = 0; i < 60; i++) clock += advance(s / 60);
    }
    function advance(span, each) {
      var pace = o.state.pace ? o.state.pace() : 1, did = run.run(clock, Y, span * pace, each || trailing, 1) / pace, wild = false;
      for (var i = 0; i < Y.length; i++) if (!isFinite(Y[i]) || Math.abs(Y[i]) > 1e7) wild = true;
      if (wild) { Y.set(o.state.y()); run.reset(); things.forEach(function (q) { if (q.clear) q.clear(); }); }
      return did;
    }
    /* Where the scene is and how large: taken at once when it opens, then followed gently. */
    var place = {k: 1, x: 0, y: 0, z: 0, low: -SIZE * 0.9}, frame2 = null;
    function settle(dt) {
      var a = !o.half && aim();
      if (o.half || !a) { if (deck && o.ground != null) deck.position.y = Y3(o.ground); if (base) base.scale.set(2 * SIZE, 2 * SIZE * (o.high || 1), 2 * SIZE); return false; }
      if (!box) { mid = a.c.slice(); k = SIZE / a.r; box = {c: mid.slice(), r: a.r}; stale = true; measure(); return true; }
      var grew = a.r > box.r * 1.06, shrank = a.r < box.r * 0.6 && last - changedAt > 0.6, want = place;
      if (grew || shrank || Math.hypot(a.c[0] - box.c[0], a.c[1] - box.c[1], a.c[2] - box.c[2]) > box.r * 0.35) box = {c: a.c.slice(), r: a.r};
      want = {k: SIZE / box.r / k, x: -(box.c[0] - mid[0]) * k, y: -(box.c[2] - mid[2]) * k, z: (box.c[1] - mid[1]) * k};
      want.x *= want.k; want.y *= want.k; want.z *= want.k;
      var f = dt ? 1 - Math.exp(-dt * 5) : 1, off = Math.abs(want.k - place.k) / want.k + (Math.abs(want.x - place.x) + Math.abs(want.y - place.y) + Math.abs(want.z - place.z)) / SIZE, low = (seen[2] - box.c[2]) * SIZE / box.r - 0.02;
      off += Math.abs(low - place.low) / SIZE;
      ["k", "x", "y", "z"].forEach(function (p) { place[p] += (want[p] - place[p]) * f; });
      place.low += (Math.max(low, -SIZE * 1.05) - place.low) * f;
      if (solid) { world.scale.setScalar(place.k); world.position.set(place.x, place.y, place.z); if (deck) deck.position.y = place.low; if (base) { base.scale.set((seen[3] - seen[0]) * k || 0.01, (seen[5] - seen[2]) * k || 0.01, (seen[4] - seen[1]) * k || 0.01); base.position.set(X3((seen[0] + seen[3]) / 2), Y3((seen[2] + seen[5]) / 2), Z3((seen[1] + seen[4]) / 2)); } }
      else if (flat && L.v && !L.v.moved) {
        var hx = Math.max((seen[3] - seen[0]) / 2, box.r * 0.2) * 1.12, hy = Math.max((seen[4] - seen[1]) / 2, box.r * 0.2) * 1.12, to = [(seen[0] + seen[3]) / 2, (seen[1] + seen[4]) / 2, hx, hy];
        if (!frame2) frame2 = to.slice();
        off = 0;
        for (var i = 0; i < 4; i++) { off += Math.abs(to[i] - frame2[i]) / box.r; frame2[i] += (to[i] - frame2[i]) * f; }
        L.v.x = [frame2[0] - frame2[2], frame2[0] + frame2[2]]; L.v.y = [frame2[1] - frame2[3], frame2[1] + frame2[3]]; L.v.fit();
      }
      return off > 0.004;
    }
    /* Every shape that may have changed is computed again; what is seen widens the scene. */
    function measure() {
      var full = stale || last - changedAt < 0.5;
      things.forEach(function (q) {
        if (!stale && !q.ob.moves) return;
        if (q.ob.hidden && q.ob.hidden()) return;
        if (q.ob.before) q.ob.before();
        var e = q.update(stale);
        if (e && !q.ob.outside) { seen = seen || fresh(); for (var i = 0; i < 3; i++) { if (e[i] < seen[i]) seen[i] = e[i]; if (e[i + 3] > seen[i + 3]) seen[i + 3] = e[i + 3]; } for (i = 6; i < 8; i++) { if (e[i] < seen[i]) seen[i] = e[i]; if (e[i + 2] > seen[i + 2]) seen[i + 2] = e[i + 2]; } }
      });
      stale = false;
    }
    /* From maths to pixels, for the pen. */
    var cam2 = {};
    function lens() {
      if (flat) return {px: function (x, y, z, out) { out[0] = L.v.X(x); out[1] = L.v.Y(y); }, unit: L.v.kx * (box ? box.r : o.half || 1) / SIZE};
      var c = Math.cos(view.theta), s = Math.sin(view.theta), cp = Math.cos(view.phi), sp = Math.sin(view.phi), zoom = Math.min(L.w / 12.4, L.h / 10.4), kk = box ? SIZE / box.r : k, m = box ? box.c : mid;
      return {unit: zoom, px: function (x, y, z, out) { var X = (x - m[0]) * kk, Yy = (z - m[2]) * kk, Z = -(y - m[1]) * kk, a = X * c - Z * s, b = X * s + Z * c, d = 15 / (15 - (b * sp + Yy * cp)); out[0] = L.w / 2 + a * zoom * d; out[1] = L.h / 2 - (Yy * sp - b * cp) * zoom * d; }};
    }
    function grown() { return born == null ? 0 : AV.quiet() ? 1 : AV.ease.inOut(AV.clamp((last - born) / (o.open || 1.1), 0, 1)); }

    var opened = null;
    Object.assign(S, {
      things: things,
      /* How far a pen is on its way round (0..1): with the opening first, then once every ``lap`` seconds. */
      lap: function (s) { var f = grown(); if (f < 1) { opened = null; return f; } if (opened == null) opened = clock; return ((clock - opened) / (s || 9)) % 1; },
      regrow: function () { born = null; L.dirty = true; },
      flat: flat, solid: solid,
      stale: function () { stale = true; seen = null; changedAt = last; L.dirty = true; },
      restart: restart,
      spin: function (v) { spinning = v; L.dirty = true; },
      to: function (x, y, z, v) { v.set(X3(x), Y3(z), Z3(y)); return v; },
      step: function (dt) {
        var speed = o.speed ? o.speed() : 1;
        dt = Math.min(dt, 0.05) * speed;
        if (S.before) S.before(dt);
        if (o.state) clock += advance(dt); else { clock += dt; if (things.some(function (q) { return q.ob.trail && q.ob.moves; })) trailing(); }
        things.forEach(function (q) { if (q.step) q.step(dt); });
        if (!solid && !flat && spinning) view.theta += dt * spinning;
      },
      draw: function (dt, t) {
        last = t;
        if (born == null) born = t;
        measure();
        var moving = settle(dt), f = grown();
        if (box) stand();
        S.settling = moving || f < 1;
        var sel = L.sel, some = sel && things.some(function (q) { return q.ob.id === sel; });
        things.forEach(function (q) { var goal = some && q.ob.id !== sel ? 0.22 : 1; if (Math.abs(q.dim - goal) > 0.01) { q.dim += (goal - q.dim) * Math.min(1, (dt || 0.016) * 9); S.settling = true; } else q.dim = goal; });
        if (solid) {
          things.forEach(function (q) { var hide = !!(q.ob.hidden && q.ob.hidden()); q.mats.forEach(function (m, i) { m.opacity = q.base[i] * q.dim; }); if (q.home.visible === hide) q.home.visible = !hide; if (!hide) q.frame(f); });
        } else {
          var G = L.clear(), see2 = lens();
          if (flat && o.axes !== false) L.v.grid(G); else if (!flat) ground2(G, see2.px);
          things.forEach(function (q) { if (q.ob.hidden && q.ob.hidden()) return; q.frame(f, see2.px, q.dim, see2.unit); });
          things.forEach(function (q) { if (q.spot2 && q.ob.name && f > 0.7) { q.spot2(0, see2.px, six, see2.unit); L.pen.text(q.ob.name, six[0], six[1], {size: 12.5, align: "center", color: AV.INK.text}); } });
        }
        if (S.after) S.after(dt, t);
      },
      busy: function () { return stale || S.settling !== false; },
      reset: function () { restart(); born = null; },
      resize: function () { stale = true; },
      down: solid || flat ? null : function (x, y) { cam2.x = x; cam2.y = y; return true; },
      move: function (x, y) { view.theta -= (x - cam2.x) * 0.008; view.phi = AV.clamp(view.phi - (y - cam2.y) * 0.008, 0.15, 3); cam2.x = x; cam2.y = y; }
    });
    if (!S.down) { delete S.down; delete S.move; }
    function ground2(G, px) {
      if (o.floor === false) return;
      var b = box || {c: mid, r: o.half || 1}, z = seen ? seen[2] : b.c[2] - b.r * 0.9;
      for (var i = -5; i <= 5; i++) { [[i, -5, i, 5], [-5, i, 5, i]].forEach(function (q) { px(b.c[0] + q[0] * b.r / 4, b.c[1] + q[1] * b.r / 4, z, six); var x = six[0], y = six[1]; px(b.c[0] + q[2] * b.r / 4, b.c[1] + q[3] * b.r / 4, z, six); L.pen.seg(x, y, six[0], six[1], "#7fa9c8", 1, {alpha: 0.13}); }); }
    }
    if (o.lead || o.state) restart();
    return S;
  };
  /* Tell three-dimensional simulations of the same family apart from the general engine: the catalogue's controls that
     every one of them has. */
  AV.space.common = function (L, S, id) { if (id === "spin") S.spin(L.p.spin ? 0.16 : 0); };
})();
