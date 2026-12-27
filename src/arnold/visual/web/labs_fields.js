/* Labs: waves, light and fields. Water waves, rays through glass, a path-traced room, charges, ink, patterns
 * that grow and a quantum packet; most of it is worked out by the graphics card, with a simpler version for a
 * computer without one. Texts, limits and presets: arnold/visual/lab_catalog.py. Runtime: r_lab.js. */
(function () {
  "use strict";
  var AV = window.AV, TAU = Math.PI * 2;
  var BLUE = AV.GLOW[0], AMBER = AV.GLOW[1], TEAL = AV.GLOW[2], ROSE = AV.GLOW[3], VIOLET = AV.GLOW[4];

  // -- ripple tank: the wave equation on a grid ---------------------------------------------------------------
  AV.lab("ripple", function (L) {
    var X = L.gl(), g = L.canvas(), pen = L.pen, W = 0, H = 0, field = null, medium = null, stepP = null, showP = null, t = 0, left = 0, S = [], poke = null, mask = document.createElement("canvas"), mc = mask.getContext("2d", {willReadFrequently: true});
    // The tank is larger than the view: its last cells swallow the waves, so nothing comes back from the edge
    // (checked against a tank without edges: 2 to 4 % off, where a simple fade was off by 100 %).
    var M = X ? 36 : 0, SOAK = 42, s = 1;
    var place = {two: [[0.5, 0.5]], free: [[0.5, 0.5]], moving: [[0.5, 0.5]], slit1: [], slit2: [], lens: [], mirror: [[0.62, 0.5]]};
    function lambda() { return L.h * 0.17 / L.p.frequency; }                      // wavelength in CSS pixels
    function gap() { return L.p.spacing * L.h * 0.1; }
    if (X) {
      stepP = X.pass("uniform sampler2D u,m;uniform vec2 d;uniform vec4 s[4];uniform float line,c2,poke;uniform vec3 at;void main(){vec4 a=texture(u,uv);vec2 k=texture(m,uv).rg;" +
        "float l=texture(u,uv+vec2(d.x,0.)).r+texture(u,uv-vec2(d.x,0.)).r+texture(u,uv+vec2(0.,d.y)).r+texture(u,uv-vec2(0.,d.y)).r-4.*a.r;" +
        "float q=texture(u,uv+d).r+texture(u,uv-d).r+texture(u,uv+vec2(d.x,-d.y)).r+texture(u,uv+vec2(-d.x,d.y)).r-4.*a.r;l=l*.6667+q*.1667;" +      // nine points: rounder waves
        "float w=k.g*k.g*.06,n=(2.*a.r-(1.-w)*a.g+c2*k.r*l)/(1.+w);n=mix(a.r,n,.9995);vec2 px=uv/d,E=1./d-1.;float c=sqrt(c2);" +
        "if(px.x<1.)n=mix(a.r,texture(u,uv+vec2(d.x,0.)).r,c);if(px.x>E.x)n=mix(a.r,texture(u,uv-vec2(d.x,0.)).r,c);" +          // the edges let waves out
        "if(px.y<1.)n=mix(a.r,texture(u,uv+vec2(0.,d.y)).r,c);if(px.y>E.y)n=mix(a.r,texture(u,uv-vec2(0.,d.y)).r,c);" +
        "for(int i=0;i<4;i++){if(s[i].w==0.)continue;float r=length(px-s[i].xy);n+=s[i].z*exp(-r*r/5.);}" +
        "if(line!=0.&&abs(px.x-46.)<1.)n+=line;if(poke>0.){float r=length(px-at.xy);n-=poke*exp(-r*r/18.);}if(k.r<.02)n=0.;o=vec4(n,a.r,0.,1.);}");
      showP = X.pass("uniform sampler2D u,m;uniform vec2 d,rim;uniform float gain,look;void main(){vec2 p=mix(rim,1.-rim,uv);float h=texture(u,p).r*gain;vec2 k=texture(m,p).rg;" +
        "vec2 e=d*1.2;vec2 n=vec2(texture(u,p+vec2(e.x,0.)).r-texture(u,p-vec2(e.x,0.)).r,texture(u,p+vec2(0.,e.y)).r-texture(u,p-vec2(0.,e.y)).r)*gain;" +
        "vec3 lo=vec3(.016,.05,.10),mi=vec3(.055,.19,.36),hi=vec3(.62,.88,1.);float v=clamp(h*.5,-1.,1.);vec3 c=v<0.?mix(mi,lo,-v):mix(mi,hi,v*v*.35+v*.65);" +
        "vec3 N=normalize(vec3(-n*2.4,1.));float s=pow(max(0.,dot(N,normalize(vec3(-.45,.62,.64)))),42.);c+=look*s*vec3(.75,.9,1.)*.75;c*=1.+look*(N.y*.35);" +
        "if(k.r>.02&&k.r<.9)c=mix(c,vec3(.55,.75,.95),.16);if(k.r<.02)c=vec3(.23,.28,.33);o=vec4(c,1.);}");
    }
    function setup() {
      var vw = X ? 520 : 170, vh = Math.max(60, Math.round(vw * L.h / Math.max(1, L.w)));      // cells in view
      s = vw / Math.max(1, L.w); W = vw + 2 * M; H = vh + 2 * M; mask.width = W; mask.height = H;
      var im = mc.createImageData(W, H), d = im.data, sc = L.p.scene, bx = Math.round(M + vw * 0.3), half = Math.max(5, lambda() * s * 0.42), sep = gap() * s, cy = H / 2, i, j;
      for (j = 0; j < H; j++) for (i = 0; i < W; i++) {
        var o = (j * W + i) * 4, c = 255, edge = Math.min(i, j, W - 1 - i, H - 1 - j), y = Math.abs(j - cy);
        if (sc === "slit1" && Math.abs(i - bx) < 3 && y > half) c = 0;
        if (sc === "slit2" && Math.abs(i - bx) < 3 && Math.abs(y - sep / 2) > Math.min(half * 0.7, sep * 0.36)) c = 0;
        if (sc === "lens") { var R = vh * 0.62, q = R * 0.72, lx = M + vw * 0.36; if (Math.hypot(i - lx - q, j - cy) < R && Math.hypot(i - lx + q, j - cy) < R) c = 112; }
        if (sc === "mirror") { var f = vw * 0.1, ax = M + vw * 0.62 + f, px = ax - (j - cy) * (j - cy) / (4 * f); if (i > px && i < px + 5 && y < vh * 0.42) c = 0; }
        d[o] = c; d[o + 1] = X && edge < SOAK ? (1 - edge / SOAK) * 255 : 0; d[o + 3] = 255;
      }
      mc.putImageData(im, 0, 0);
      if (!X) return;
      var gl = X.gl;
      if (field) { field.free(); gl.deleteTexture(medium.tex); }
      field = X.pair(W, H, {type: "f32", channels: 4, smooth: true});
      medium = {tex: gl.createTexture()}; gl.bindTexture(gl.TEXTURE_2D, medium.tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, mask); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      ["MIN_FILTER", "MAG_FILTER"].forEach(function (k) { gl.texParameteri(gl.TEXTURE_2D, gl["TEXTURE_" + k], gl.LINEAR); }); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    }
    function start() { t = 0; setup(); place.two = [[0.5, 0.5]]; grips(); }
    function sources() {                                    // in CSS pixels, with a phase of their own
      var sc = L.p.scene, c = (place[sc] || [])[0];
      if (sc === "two") return [[c[0] * L.w, c[1] * L.h - gap() / 2, 0], [c[0] * L.w, c[1] * L.h + gap() / 2, L.p.phase * Math.PI / 180]];
      if (sc === "moving") return [[L.w * (0.5 + 0.34 * Math.sin(t * 0.62)), L.h / 2, 0]];
      return c && sc !== "free" ? [[c[0] * L.w, c[1] * L.h, 0]] : [];
    }
    function grips() { L.grips = (place[L.p.scene] || []).length && L.p.scene !== "free" && L.p.scene !== "moving" ? [{id: "sources", r: 34, at: function () { var c = place[L.p.scene][0]; return [c[0] * L.w, c[1] * L.h]; }, to: function (x, y) { place[L.p.scene][0] = [AV.clamp(x / L.w, 0.05, 0.95), AV.clamp(y / L.h, 0.08, 0.92)]; }}] : []; }
    setup(); grips();
    var wet = [];
    return {
      resize: function () { if (Math.abs((H - 2 * M) / (W - 2 * M) - L.h / L.w) > 0.03) setup(); s = (W - 2 * M) / L.w; },
      change: function (id) { if (id === "scene" || id === "preset") { start(); } else if (id === "spacing" || id === "frequency") { if (/slit|lens/.test(L.p.scene)) setup(); } }, reset: start,
      press: function () { setup(); }, down: function (x, y) { poke = [x, y]; wet.push([x, y, t]); return true; }, move: function (x, y) { if (poke) { if (Math.hypot(x - poke[0], y - poke[1]) > 14) wet.push([x, y, t]); poke = [x, y]; } }, up: function () { poke = null; }, cursor: function () { return "crosshair"; },
      step: function (dt) {
        t += dt;
        if (!X) return;
        left += dt * 60 * 7; var n = Math.min(18, Math.floor(left)), c = 0.5, w = TAU * c / (lambda() * s), gl = X.gl; left -= Math.floor(left);
        for (var i = 0; i < n; i++) {
          this.k = (this.k || 0) + 1; var ph = w * this.k, src = sources(), line = /slit|lens/.test(L.p.scene) ? Math.sin(ph) * 0.052 * L.p.amplitude : 0, list = new Float32Array(16);
          src.forEach(function (q, j) { list.set([M + q[0] * s, H - M - q[1] * s, Math.sin(ph + q[2]) * 0.11 * L.p.amplitude, 1], j * 4); });
          X.draw(stepP, field.write, {u: field.read, m: medium, d: [1 / W, 1 / H], s: {list: list, size: 4}, line: line, c2: c * c, poke: poke ? 0.07 : 0, at: poke ? [M + poke[0] * s, H - M - poke[1] * s, 0] : [0, 0, 0]}); field.swap();
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      },
      draw: function () {
        L.clear();
        var src = sources(), lam = lambda(), d = gap(), i, sc = L.p.scene;
        if (X) X.draw(showP, null, {u: field.read, m: medium, d: [1 / W, 1 / H], rim: [M / W, M / H], gain: 1.15, look: L.p.water});
        else {                                              // sums of circular waves instead of a simulated surface
          var im = mc.createImageData(W, H), k = TAU / lam, om = 5.2, list = sc === "slit2" ? [[L.w * 0.3, L.h / 2 - d / 2, 0], [L.w * 0.3, L.h / 2 + d / 2, 0]] : sc === "slit1" ? [[L.w * 0.3, L.h / 2, 0]] : src;
          wet = wet.filter(function (q) { return t - q[2] < 6; });
          for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) { var px = x / W * L.w, py = y / H * L.h, v = 0; if (/slit|lens/.test(sc) && px < L.w * 0.3) v = Math.sin(k * px - om * t); else { for (i = 0; i < list.length; i++) { var r = Math.hypot(px - list[i][0], py - list[i][1]); v += Math.sin(k * r - om * t - list[i][2]) * 1.2 / Math.sqrt(1 + r / lam); } wet.forEach(function (q) { var r = Math.hypot(px - q[0], py - q[1]), u = r - (t - q[2]) * om / k; if (Math.abs(u) < lam * 2) v += Math.cos(k * u) * Math.exp(-u * u / lam / lam) * 0.8; }); } var c = AV.ramp(0.36 + AV.clamp(v * L.p.amplitude, -1.6, 1.6) * 0.24), o = (y * W + x) * 4; im.data[o] = c[0] * 0.8; im.data[o + 1] = c[1] * 0.8; im.data[o + 2] = c[2] * 0.8; im.data[o + 3] = 255; }
          mc.putImageData(im, 0, 0); g.imageSmoothingEnabled = true; g.drawImage(mask, 0, 0, L.w, L.h); if (/slit/.test(sc)) { g.fillStyle = "#3b4754"; g.fillRect(L.w * 0.3 - 3, 0, 6, L.h); }
        }
        var ratio = d / lam, lines = 0;
        if (sc === "two") {
          var cx = src[0][0], cy = (src[0][1] + src[1][1]) / 2, off = L.p.phase / 360;
          for (var n = -Math.ceil(ratio) - 2; n <= ratio + 2; n++) {       // where the two waves arrive half a wavelength apart
            var diff = (n + 0.5 + off) * lam; if (Math.abs(diff) >= d) continue; lines++;
            if (!L.p.nodal) continue;
            var a = Math.abs(diff) / 2, b = Math.sqrt(Math.max(0, d * d / 4 - a * a)), side = diff > 0 ? -1 : 1, P = [];
            for (var u = -4.6; u <= 4.6; u += 0.08) P.push(cx + b * Math.sinh(u), cy + side * a * Math.cosh(u));
            pen.line(P, "#ffd9a0", 1.3, {dash: [6, 6], alpha: 0.85});
          }
        }
        src.forEach(function (q, i) { pen.dot(q[0], q[1], 5, "#ffffff", {glow: 3}); if (sc === "two") pen.text("S" + (i ? "₂" : "₁"), q[0] + 11, q[1] + (i ? 16 : -8), {color: "#ffffff", weight: 600, size: 12.5}); });
        L.stat("ratio", /two|slit2/.test(sc) ? AV.fixed(ratio, 2) : "–"); L.stat("lines", sc === "two" ? String(lines) : "–"); L.stat("phase", sc === "two" ? AV.fixed(L.p.phase, 0) + "°" : "–"); L.stat("length", AV.fixed(lam / L.h * 10, 2) + " cm");
      },
      dispose: function () { if (field) field.free(); }
    };
  });

  // -- light through glass: many coloured rays, added up ----------------------------------------------------------
  /* Colour of one wavelength (nm) in linear RGB, from the CIE 1931 observer (Wyman's Gaussian fit). */
  AV.wavelength = function (l) {
    function G(x, m, a, b) { var t = (x - m) * (x < m ? a : b); return Math.exp(-0.5 * t * t); }
    var x = 0.362 * G(l, 442, 0.0624, 0.0374) + 1.056 * G(l, 599.8, 0.0264, 0.0323) - 0.065 * G(l, 501.1, 0.049, 0.0382);
    var y = 0.821 * G(l, 568.8, 0.0213, 0.0247) + 0.286 * G(l, 530.9, 0.0613, 0.0322), z = 1.217 * G(l, 437, 0.0845, 0.0278) + 0.681 * G(l, 459, 0.0385, 0.0725);
    return [3.2406 * x - 1.5372 * y - 0.4986 * z, -0.9689 * x + 1.8758 * y + 0.0415 * z, 0.0557 * x - 0.204 * y + 1.057 * z].map(function (v) { return Math.max(0, v); });
  };
  AV.lab("optics", function (L) {
    var X = L.gl(), g = L.canvas(), pen = L.pen, prims = [], shapes = [], src = {x: -6, y: 0, a: 0}, k = 1, cx = 0, cy = 0, acc = null, count = 0, dirty = true, MAX = 26000, data = new Float32Array(MAX * 12), lines = null, tone = null, TABLE = [], last = {out: null, n: 0};
    var sum = [0, 0, 0], i;
    for (i = 0; i < 64; i++) { var c = AV.wavelength(395 + 310 * (i + 0.5) / 64); TABLE.push(c); for (var j = 0; j < 3; j++) sum[j] += c[j] / 64; }
    TABLE.forEach(function (c) { for (var j = 0; j < 3; j++) c[j] /= sum[j]; });                       // all together: white
    if (X) {
      var gl = X.gl;
      lines = X.program("layout(location=0) in vec2 q;layout(location=1) in vec4 c;out vec4 v;void main(){v=c;gl_Position=vec4(q,0.,1.);}", "in vec4 v;out vec4 o;void main(){o=v;}");
      tone = X.pass("uniform sampler2D a;uniform float gain;void main(){vec3 c=texture(a,uv).rgb*gain;c=1.-exp(-c);c=pow(c,vec3(1./2.2));float m=max(c.r,max(c.g,c.b));o=vec4(c,m);}");
      var vb = gl.createBuffer(), va = gl.createVertexArray(); gl.bindVertexArray(va); gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferData(gl.ARRAY_BUFFER, data.byteLength, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 24, 0); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 24, 8); gl.bindVertexArray(null);
    }
    // -- things in the way: straight pieces and arcs, each with an outward normal --
    function seg(a, b, kind, na, nb) { prims.push({s: 1, ax: a[0], ay: a[1], bx: b[0], by: b[1], kind: kind, na: na, nb: nb}); }
    function poly(P, kind) { for (var i = 0; i < P.length; i++) seg(P[i], P[(i + 1) % P.length], kind); shapes.push({p: P, kind: kind}); }
    function disc(x, y, r, inside, sign, kind) { prims.push({s: 0, x: x, y: y, r: r, inside: inside, sign: sign || 1, kind: kind}); }
    function turn(P, x, y, a) { var c = Math.cos(a), s = Math.sin(a); return P.map(function (p) { return [x + p[0] * c - p[1] * s, y + p[0] * s + p[1] * c]; }); }
    function lens(x, h, R) { var q = Math.sqrt(R * R - h * h), a = x + q, b = x - q; disc(a, 0, R, function (X, Y) { return Math.hypot(X - b, Y) < R; }, 1, "glass"); disc(b, 0, R, function (X, Y) { return Math.hypot(X - a, Y) < R; }, 1, "glass"); var P = [], i, t = Math.asin(h / R); for (i = -20; i <= 20; i++) P.push([b + R * Math.cos(t * i / 20), R * Math.sin(t * i / 20)]); for (i = -20; i <= 20; i++) P.push([a - R * Math.cos(t * i / 20), -R * Math.sin(t * i / 20)]); shapes.push({p: P, kind: "glass"}); }
    function hollow(x, h, R, e) { var d = e + R; [-1, 1].forEach(function (s) { disc(x + s * d, 0, R, function (X, Y) { return Math.abs(Y) < h && (X - x) * s > 0 && Math.abs(X - x) < d; }, -1, "glass"); }); var w = d - Math.sqrt(R * R - h * h), P = [], i, t = Math.asin(h / R); seg([x + w, h], [x - w, h], "glass"); seg([x - w, -h], [x + w, -h], "glass"); for (i = -20; i <= 20; i++) P.push([x + d - R * Math.cos(t * i / 20), R * Math.sin(t * i / 20)]); for (i = 20; i >= -20; i--) P.push([x - d + R * Math.cos(t * i / 20), R * Math.sin(t * i / 20)]); shapes.push({p: P, kind: "glass"}); }
    function mirror(f, n, a, b) { var P = []; for (var i = 0; i <= n; i++) P.push(f(AV.lerp(a, b, i / n))); for (i = 0; i < n; i++) seg(P[i], P[i + 1], "mirror"); shapes.push({p: P, kind: "mirror", open: true}); }
    var ROOM = {
      prism: function () { var s = 2.35; src = {x: -6.4, y: -1.55, a: 0.27}; poly(turn([[0, s], [-s * 0.866, -s / 2], [s * 0.866, -s / 2]], -0.6, 0.1, 0), "glass"); },
      lens: function () { src = {x: -7, y: 0, a: 0}; lens(-1.4, 2.5, 4.6); }, spread: function () { src = {x: -7, y: 0, a: 0}; hollow(-1.2, 2.5, 4.4, 0.16); },
      telescope: function () { src = {x: -7.2, y: 0, a: 0}; lens(-3.6, 2.4, 6.6); lens(4.6, 1.5, 2.4); }, drop: function () { src = {x: -7, y: 1.72, a: 0}; disc(0.6, 0, 2.3, null, 1, "glass"); var P = []; for (var i = 0; i < 72; i++) P.push([0.6 + 2.3 * Math.cos(i / 72 * TAU), 2.3 * Math.sin(i / 72 * TAU)]); shapes.push({p: P, kind: "glass"}); },
      dish: function () { src = {x: -7, y: 0, a: 0}; mirror(function (y) { return [5.2 - y * y / 12.8, y]; }, 48, -3.6, 3.6); },
      fibre: function () { src = {x: -7.2, y: -1.94, a: 0.22}; var A = [], B = [], n = 60, w = 0.42; for (var i = 0; i <= n; i++) { var x = AV.lerp(-5.8, 5.8, i / n), y = -1.9 + 3.6 / (1 + Math.exp(-x * 1.05)), m = 3.6 * 1.05 * Math.exp(-x * 1.05) / Math.pow(1 + Math.exp(-x * 1.05), 2), l = Math.hypot(1, m); A.push([x - m / l * w, y + w / l]); B.push([x + m / l * w, y - w / l]); } poly(A.reverse().concat(B), "glass"); },
      caustic: function () { src = {x: -7, y: 0, a: 0}; poly(turn([[-1.6, -1.6], [1.6, -1.6], [1.6, 1.6], [-1.6, 1.6]], 2.2, -1.2, 0.5), "glass"); disc(-1.9, 1.1, 1.35, null, 1, "glass"); var P = []; for (var i = 0; i < 64; i++) P.push([-1.9 + 1.35 * Math.cos(i / 64 * TAU), 1.1 + 1.35 * Math.sin(i / 64 * TAU)]); shapes.push({p: P, kind: "glass"}); }
    };
    function room() { prims = []; shapes = []; ROOM[L.p.scene](); dirty = true; L.show("wavelength", L.p.light === "one"); }
    function index(nm) { var u = nm / 1000; return L.p.index + L.p.dispersion * 0.012 * (1 / (u * u) - 2.89); }      // Cauchy: blue bends more than red
    function hit(x, y, dx, dy) {
      var best = null, T = 1e9;
      for (var i = 0; i < prims.length; i++) {
        var p = prims[i];
        if (p.s) { var ex = p.bx - p.ax, ey = p.by - p.ay, den = dx * ey - dy * ex; if (Math.abs(den) < 1e-12) continue; var fx = p.ax - x, fy = p.ay - y, t = (fx * ey - fy * ex) / den, u = (fx * dy - fy * dx) / den; if (t > 1e-6 && t < T && u >= 0 && u <= 1) { T = t; best = p; } }
        else { var ox = x - p.x, oy = y - p.y, b = ox * dx + oy * dy, q = b * b - ox * ox - oy * oy + p.r * p.r; if (q <= 0) continue; q = Math.sqrt(q); for (var s = -1; s <= 1; s += 2) { var v = -b + s * q; if (v > 1e-6 && v < T && (!p.inside || p.inside(x + dx * v, y + dy * v))) { T = v; best = p; } } }
      }
      return best ? {t: T, p: best} : null;
    }
    /* One ray to its end; emit(x0, y0, x1, y1) for each straight piece. Glass splits light by Fresnel's law: here the
       ray takes one of the two ways by chance, so many rays together share it out correctly. */
    function trace(x, y, a, nm, emit, sure) {
      var dx = Math.cos(a), dy = Math.sin(a), n = index(nm);
      for (var b = 0; b < 26; b++) {
        var h = hit(x, y, dx, dy);
        if (!h) { emit(x, y, x + dx * 40, y + dy * 40); return Math.atan2(dy, dx); }
        var X = x + dx * h.t, Y = y + dy * h.t, p = h.p, nx, ny;
        emit(x, y, X, Y);
        if (p.s) { nx = p.by - p.ay; ny = p.ax - p.bx; var l = Math.hypot(nx, ny); nx /= l; ny /= l; } else { nx = (X - p.x) / p.r * p.sign; ny = (Y - p.y) / p.r * p.sign; }
        var c = dx * nx + dy * ny;
        if (p.kind === "mirror") { dx -= 2 * c * nx; dy -= 2 * c * ny; }
        else {
          var enter = c < 0, r = enter ? 1 / n : n; if (!enter) { nx = -nx; ny = -ny; } c = Math.abs(c); var s2 = r * r * (1 - c * c), R = 1, ct = 0;
          if (s2 < 1) { ct = Math.sqrt(1 - s2); var rs = (r * c - ct) / (r * c + ct), rp = (c - r * ct) / (c + r * ct); R = (rs * rs + rp * rp) / 2; }
          if (sure ? R > 0.99 : L.rnd() < R) { dx += 2 * c * nx; dy += 2 * c * ny; } else { dx = r * dx + (r * c - ct) * nx; dy = r * dy + (r * c - ct) * ny; }
          var m = Math.hypot(dx, dy); dx /= m; dy /= m;
        }
        x = X; y = Y;
      }
      return null;
    }
    function ray(u) { if (L.p.source === "point") return [src.x, src.y, src.a + (u - 0.5) * L.p.width * 0.7]; var w = (u - 0.5) * L.p.width; return [src.x - Math.sin(src.a) * w, src.y + Math.cos(src.a) * w, src.a]; }
    function shoot(ms) {
      var end = performance.now() + ms, m = 0, sx = 2 * k / L.w, sy = 2 * k / L.h, ox = 2 * cx / L.w - 1, oy = 1 - 2 * cy / L.h, one = L.p.light === "one" ? L.p.wavelength : 0;
      while (m < MAX - 30) {
        for (var r = 0; r < 40 && m < MAX - 30; r++) {
          var q = one ? AV.clamp(Math.floor((one - 395) / 310 * 64), 0, 63) : (L.rnd() * 64) | 0, nm = one || 395 + 310 * (q + L.rnd()) / 64, col = TABLE[q], a = ray(L.rnd()), top = one ? 1.7 / Math.max(col[0], col[1], col[2]) : 1;
          trace(a[0], a[1], a[2], nm, function (x0, y0, x1, y1) {
            var X0 = ox + x0 * sx, Y0 = oy + y0 * sy, X1 = ox + x1 * sx, Y1 = oy + y1 * sy, dx = Math.abs(X1 - X0) * L.w, dy = Math.abs(Y1 - Y0) * L.h, f = top * Math.hypot(dx, dy) / Math.max(dx, dy, 1e-6), o = m * 12; if (m >= MAX) return;
            data[o] = X0; data[o + 1] = Y0; data[o + 6] = X1; data[o + 7] = Y1; data[o + 2] = data[o + 8] = col[0] * f; data[o + 3] = data[o + 9] = col[1] * f; data[o + 4] = data[o + 10] = col[2] * f; data[o + 5] = data[o + 11] = 1; m++;
          });
          count++;
        }
        if (performance.now() > end) break;
      }
      return m;
    }
    room();
    L.grips = [{id: "source", r: 30, at: function () { return [cx + src.x * k, cy - src.y * k]; }, to: function (x, y) { src.x = AV.clamp((x - cx) / k, -8, 8); src.y = AV.clamp((cy - y) / k, -4.4, 4.4); dirty = true; }},
               {id: "aim", r: 26, at: function () { return [cx + (src.x + Math.cos(src.a) * 1.15) * k, cy - (src.y + Math.sin(src.a) * 1.15) * k]; }, to: function (x, y) { src.a = Math.atan2((cy - y) / k - src.y, (x - cx) / k - src.x); dirty = true; }}];
    return {
      change: function (id) { if (id === "scene" || id === "preset") room(); L.show("wavelength", L.p.light === "one"); dirty = true; }, reset: room, resize: function () { dirty = true; },
      busy: function () { return count < 90000; },
      draw: function () {
        L.clear();
        k = Math.min(L.w / 15.4, L.h / 9.2); cx = L.w / 2; cy = L.h / 2;
        if (X && L.p.show === "light") {
          var gl = X.gl, w = L.glc.width, h = L.glc.height;
          if (!acc || acc.w !== w || acc.h !== h) { if (acc) acc.free(); acc = X.target(w, h, {type: "f16", smooth: false}); dirty = true; }
          if (dirty) { gl.bindFramebuffer(gl.FRAMEBUFFER, acc.fb); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); count = 0; dirty = false; }
          if (count < 900000) {
            var m = shoot(5.5);
            X.use(lines, acc, {}); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.bindVertexArray(va); gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, data.subarray(0, m * 12)); gl.drawArrays(gl.LINES, 0, m * 2); gl.bindVertexArray(null); gl.disable(gl.BLEND);
          }
          X.draw(tone, null, {a: acc, gain: L.p.brightness * 0.42 * (L.p.width + 0.25) * k * (w / L.w) / Math.max(1, count)});
        } else {                                            // a few separate rays, one for each colour
          if (X) X.draw(tone, null, {a: acc || {tex: null}, gain: 0}); count = 1e6;
          var n = L.p.source === "point" ? 25 : 9, cols = L.p.light === "one" ? [L.p.wavelength] : [640, 580, 530, 480, 430]; g.globalCompositeOperation = "lighter";
          for (var i = 0; i < n; i++) cols.forEach(function (nm) { var c = AV.wavelength(nm), t = Math.max(c[0], c[1], c[2]), a = ray(n === 1 ? 0.5 : i / (n - 1)); g.strokeStyle = "rgba(" + c.map(function (v) { return Math.round(255 * Math.pow(v / t, 0.6)); }) + "," + (cols.length > 1 ? 0.4 : 0.85) + ")"; g.lineWidth = 1.3; g.beginPath(); trace(a[0], a[1], a[2], nm, function (x0, y0, x1, y1) { g.moveTo(cx + x0 * k, cy - y0 * k); g.lineTo(cx + x1 * k, cy - y1 * k); }, true); g.stroke(); });
          g.globalCompositeOperation = "source-over";
        }
        shapes.forEach(function (s) { var P = []; s.p.forEach(function (q) { P.push(cx + q[0] * k, cy - q[1] * k); }); pen.line(P, s.kind === "mirror" ? "#e6eef5" : "#a9d4ef", s.kind === "mirror" ? 3 : 1.4, {close: !s.open, fill: s.open ? null : "rgba(150,205,240,.07)", alpha: s.kind === "mirror" ? 0.95 : 0.75}); });
        L.grips.forEach(function (q, i) { var p = q.at(); if (i) { var o = L.grips[0].at(); pen.seg(o[0], o[1], p[0], p[1], "#dfe9f2", 1.2, {alpha: 0.6}); } pen.grip(p[0], p[1], i ? AMBER : "#ffffff", L.held === q || L.near === q); });
        var red = trace(src.x, src.y, src.a, 650, function () {}, true), blue = trace(src.x, src.y, src.a, 450, function () {}, true), wrap = function (a) { return Math.atan2(Math.sin(a), Math.cos(a)); };
        L.stat("rays", L.p.show === "light" && X ? AV.short(count) : "–"); L.stat("index", AV.fixed(index(588), 3)); L.stat("bend", red == null ? "–" : AV.fixed(Math.abs(wrap(red - src.a)) * 180 / Math.PI, 1) + "°"); L.stat("fan", red == null || blue == null ? "–" : AV.fixed(Math.abs(wrap(red - blue)) * 180 / Math.PI, 2) + "°");
      },
      dispose: function () { if (acc) acc.free(); }
    };
  });

  // -- a room lit by simulated light (path tracing) ----------------------------------------------------------------
  AV.lab("light_room", function (L) {
    var X = L.gl(), trace = null, show = null, acc = null, n = 0, cam = {a: 0, b: 0.02, r: 3.9}, from = null, key = "", spp = 1, slow = 0;
    var SCENE = {glass: 0, boxes: 1, three: 2, mirror: 3}, g = X ? null : L.canvas(), pic = null, buf = null, cw = 0, ch = 0;
    if (X) {
      trace = X.pass("uniform sampler2D prev;uniform vec2 size;uniform float n,seed,lamp,power,rough,ior,warm,turnL,turnR;uniform vec3 eye;uniform int depth,spp,room;" +
        "uint st;float R(){st=st*747796405u+2891336453u;uint w=((st>>((st>>28u)+4u))^st)*277803737u;return float((w>>22u)^w)/4294967295.;}" +
        "vec3 hemi(vec3 N){float a=6.2831853*R(),z=1.-2.*R(),r=sqrt(max(0.,1.-z*z));return normalize(N+vec3(r*cos(a),r*sin(a),z)*.9999);}" +
        "void ball(vec3 o,vec3 d,vec3 c,float r,int m,vec3 k,inout float t,inout vec3 N,inout vec3 K,inout int M){vec3 q=o-c;float b=dot(q,d),h=b*b-dot(q,q)+r*r;if(h<0.)return;h=sqrt(h);float s=-b-h;if(s<1e-3)s=-b+h;if(s>1e-3&&s<t){t=s;N=(o+d*s-c)/r;K=k;M=m;}}" +
        "void crate(vec3 o,vec3 d,vec3 c,vec3 e,float a,vec3 k,inout float t,inout vec3 N,inout vec3 K,inout int M){float C=cos(a),S=sin(a);mat3 q=mat3(C,0.,-S,0.,1.,0.,S,0.,C);vec3 O=q*(o-c),D=q*d,i=1./D,u=i*O,w=abs(i)*e,A=-u-w,B=-u+w;float x=max(max(A.x,A.y),A.z),y=min(min(B.x,B.y),B.z);if(x>y||y<1e-3)return;float s=x;vec3 m=-sign(D)*step(A.yzx,A.xyz)*step(A.zxy,A.xyz);if(s<1e-3)return;if(s<t){t=s;N=transpose(q)*m;K=k;M=0;}}" +
        "bool hit(vec3 o,vec3 d,out float t,out vec3 N,out vec3 K,out int M){t=1e9;N=vec3(0.);K=vec3(.78);M=0;float W=1.45,s;" +
        "if(d.y<0.){s=(-1.-o.y)/d.y;if(s>1e-3&&s<t){t=s;N=vec3(0,1,0);}}else{s=(1.-o.y)/d.y;if(s>1e-3&&s<t){t=s;N=vec3(0,-1,0);vec3 p=o+d*s;if(abs(p.x)<lamp&&abs(p.z)<lamp)M=3;}}" +
        "s=(-1.2-o.z)/d.z;if(d.z<0.&&s>1e-3&&s<t){t=s;N=vec3(0,0,1);K=vec3(.78);M=0;}s=(-W-o.x)/d.x;if(d.x<0.&&s>1e-3&&s<t){t=s;N=vec3(1,0,0);K=mix(vec3(.72,.12,.09),vec3(.08,.34,.7),turnL);M=0;}" +
        "s=(W-o.x)/d.x;if(d.x>0.&&s>1e-3&&s<t){t=s;N=vec3(-1,0,0);K=mix(vec3(.14,.5,.16),vec3(.86,.5,.12),turnR);M=0;}s=(4.4-o.z)/d.z;if(d.z>0.&&s>1e-3&&s<t){t=s;N=vec3(0,0,-1);K=vec3(.03);M=0;}" +
        "if(room==0){ball(o,d,vec3(-.58,-.56,-.35),.44,1,vec3(.96,.93,.88),t,N,K,M);ball(o,d,vec3(.52,-.6,.3),.4,2,vec3(1.),t,N,K,M);}" +
        "else if(room==1){crate(o,d,vec3(-.5,-.36,-.45),vec3(.32,.64,.32),.32,vec3(.78),t,N,K,M);crate(o,d,vec3(.5,-.68,.2),vec3(.32,.32,.32),-.3,vec3(.78),t,N,K,M);}" +
        "else if(room==2){ball(o,d,vec3(-.86,-.62,-.1),.38,0,vec3(.2,.5,.85),t,N,K,M);ball(o,d,vec3(0.,-.62,.1),.38,2,vec3(1.),t,N,K,M);ball(o,d,vec3(.86,-.62,-.1),.38,1,vec3(1.,.78,.42),t,N,K,M);}" +
        "else{ball(o,d,vec3(0.,-.4,-.2),.6,1,vec3(.97),t,N,K,M);ball(o,d,vec3(-.95,-.76,.45),.24,0,vec3(.9,.42,.18),t,N,K,M);ball(o,d,vec3(.92,-.76,.4),.24,2,vec3(1.),t,N,K,M);}return t<1e8;}" +
        "vec3 path(vec3 o,vec3 d){vec3 c=vec3(0.),w=vec3(1.),E=mix(vec3(.75,.88,1.),vec3(1.,.72,.42),warm)*power;bool spec=true;for(int i=0;i<depth;i++){float t;vec3 N,K;int M;if(!hit(o,d,t,N,K,M))break;vec3 p=o+d*t;" +
        "if(M==3){if(spec)c+=w*E;break;}if(M==1){vec3 r=reflect(d,N);d=normalize(r+rough*(hemi(N)-N*.5)*.9);if(dot(d,N)<=0.)break;w*=K;o=p+N*1e-3;spec=true;continue;}" +
        "if(M==2){bool in_=dot(d,N)<0.;vec3 q=in_?N:-N;float e=in_?1./ior:ior,C=-dot(d,q),k=1.-e*e*(1.-C*C),f0=pow((1.-ior)/(1.+ior),2.),F=1.;if(k>0.){float x=in_?C:sqrt(k);F=f0+(1.-f0)*pow(1.-x,5.);}if(R()<F){d=reflect(d,q);o=p+q*1e-3;}else{d=normalize(e*d+(e*C-sqrt(k))*q);o=p-q*1e-3;}spec=true;continue;}" +
        "w*=K;vec3 l=vec3((R()*2.-1.)*lamp,.999,(R()*2.-1.)*lamp)-p;float r2=dot(l,l);l/=sqrt(r2);float a=dot(N,l)*l.y;if(a>0.&&i<depth-1){float T;vec3 n2,k2;int m2;if(hit(p+N*1e-3,l,T,n2,k2,m2)&&m2==3)c+=w*E*a*4.*lamp*lamp/(r2*3.14159);}" +
        "d=hemi(N);o=p+N*1e-3;spec=false;if(i>3){float q=max(w.r,max(w.g,w.b));if(R()>q)break;w/=q;}}return c;}" +
        "void main(){st=uint(gl_FragCoord.x)*1973u+uint(gl_FragCoord.y)*9277u+uint(seed)*26699u;st=st*747796405u+1u;vec3 f=normalize(vec3(0.,-.06,-.1)-eye),r=normalize(cross(f,vec3(0,1,0))),u=cross(r,f),s=vec3(0.);" +
        "for(int i=0;i<spp;i++){vec2 q=(gl_FragCoord.xy+vec2(R(),R())-size*.5)/size.y*.64;s+=min(vec3(24.),path(eye,normalize(f+q.x*r+q.y*u)));}s/=float(spp);vec3 p=texture(prev,uv).rgb;o=vec4(mix(p,s,1./(n+1.)),1.);}".replace("vec4 o;", "vec4 o;"));
      show = X.pass("uniform sampler2D a;void main(){vec3 x=texture(a,uv).rgb*.9;x=(x*(2.51*x+.03))/(x*(2.43*x+.59)+.14);o=vec4(pow(clamp(x,0.,1.),vec3(1./2.2)),1.);}");
    }
    function again() { n = 0; buf = null; L.dirty = true; }
    function eye() { return [cam.r * Math.sin(cam.a) * Math.cos(cam.b), cam.r * Math.sin(cam.b) - 0.05, cam.r * Math.cos(cam.a) * Math.cos(cam.b)]; }
    /* Without a graphics card: the same idea on the processor, in a small picture that sharpens slowly. */
    function cpu() {
      if (!buf) { cw = 132; ch = Math.round(cw * L.h / L.w); buf = new Float32Array(cw * ch * 3); pic = document.createElement("canvas"); pic.width = cw; pic.height = ch; n = 0; }
      var E = eye(), B = L.p.scene === "boxes" ? [[-0.5, -0.55, -0.4, 0.45, 0], [0.5, -0.68, 0.2, 0.32, 0]] : [[-0.58, -0.56, -0.35, 0.44, 1], [0.52, -0.6, 0.3, 0.4, 0]], ctx = pic.getContext("2d"), im = ctx.createImageData(cw, ch), r = Math.random, s = L.p.lamp;
      function hit(o, d) { var t = 1e9, N, K = [0.78, 0.78, 0.78], M = 0; [[1, -1, [0, 1, 0]], [1, 1, [0, -1, 0]], [2, -1.2, [0, 0, 1]], [0, -1.45, [1, 0, 0]], [0, 1.45, [-1, 0, 0]], [2, 4.4, [0, 0, -1]]].forEach(function (w, i) { var v = (w[1] - o[w[0]]) / d[w[0]]; if (v > 1e-3 && v < t && d[w[0]] * w[2][w[0]] < 0) { t = v; N = w[2]; K = i === 3 ? [0.72, 0.12, 0.09] : i === 4 ? [0.14, 0.5, 0.16] : i === 5 ? [0, 0, 0] : [0.78, 0.78, 0.78]; M = i === 1 && Math.abs(o[0] + d[0] * v) < s && Math.abs(o[2] + d[2] * v) < s ? 3 : 0; } }); B.forEach(function (b) { var q = [o[0] - b[0], o[1] - b[1], o[2] - b[2]], h = q[0] * d[0] + q[1] * d[1] + q[2] * d[2], e = h * h - q[0] * q[0] - q[1] * q[1] - q[2] * q[2] + b[3] * b[3]; if (e < 0) return; var v = -h - Math.sqrt(e); if (v > 1e-3 && v < t) { t = v; N = [0, 1, 2].map(function (i) { return (q[i] + d[i] * v) / b[3]; }); K = [0.9, 0.9, 0.9]; M = b[4]; } }); return {t: t, N: N, K: K, M: M}; }
      for (var y = 0; y < ch; y++) for (var x = 0; x < cw; x++) {
        var d = [(x + r() - cw / 2) / ch * 0.64, -(y + r() - ch / 2) / ch * 0.64, -1], l = Math.hypot(d[0], d[1], d[2]), o = E.slice(), w = [1, 1, 1], c = [0, 0, 0]; d = d.map(function (v) { return v / l; });
        for (var b = 0; b < Math.min(5, L.p.bounces); b++) { var h = hit(o, d); if (h.t > 1e8) break; if (h.M === 3) { for (var i = 0; i < 3; i++) c[i] += w[i] * L.p.power * 1.1; break; } for (i = 0; i < 3; i++) { o[i] += d[i] * h.t + h.N[i] * 1e-3; w[i] *= h.K[i]; } if (h.M === 1) { var q = 2 * (d[0] * h.N[0] + d[1] * h.N[1] + d[2] * h.N[2]); d = d.map(function (v, i) { return v - q * h.N[i]; }); } else { var a = TAU * r(), z = 1 - 2 * r(), e = Math.sqrt(1 - z * z); d = [h.N[0] + e * Math.cos(a), h.N[1] + e * Math.sin(a), h.N[2] + z]; l = Math.hypot(d[0], d[1], d[2]) || 1; d = d.map(function (v) { return v / l; }); } }
        var k = (y * cw + x) * 3; for (i = 0; i < 3; i++) { buf[k + i] += (c[i] - buf[k + i]) / (n + 1); im.data[k / 3 * 4 + i] = 255 * Math.pow(1 - Math.exp(-buf[k + i]), 1 / 2.2); } im.data[k / 3 * 4 + 3] = 255;
      }
      ctx.putImageData(im, 0, 0); n++;
    }
    return {
      change: again, reset: function () { cam = {a: 0, b: 0.02, r: 3.9}; again(); }, resize: again,
      down: function (x, y) { from = [x, y]; return true; }, move: function (x, y) { cam.a = AV.clamp(cam.a - (x - from[0]) * 0.0022, -0.36, 0.36); cam.b = AV.clamp(cam.b + (y - from[1]) * 0.002, -0.16, 0.24); from = [x, y]; again(); },
      cursor: function () { return "grab"; }, wheel: function (d) { cam.r = AV.clamp(cam.r * Math.exp(d * 0.0008), 2.6, 4.2); again(); return true; }, busy: function () { return n < 1600; },
      draw: function (dt) {
        if (!X) { cpu(); L.clear(); g.imageSmoothingEnabled = true; g.drawImage(pic, 0, 0, L.w, L.h); }
        else {
          var s = Math.min(1, 1100 / L.glc.height), w = Math.round(L.glc.width * s), h = Math.round(L.glc.height * s);
          if (!acc || acc.w !== w || acc.h !== h) { if (acc) acc.free(); acc = X.pair(w, h, {type: "f32", smooth: true}); n = 0; }
          slow += ((dt || 0.016) - slow) * 0.08; if (n % 20 === 19) spp = AV.clamp(slow < 0.0125 ? spp + 1 : slow > 0.019 ? spp - 1 : spp, 1, 8);
          if (n < 1600) { X.draw(trace, acc.write, {prev: acc.read, size: [w, h], n: n, seed: n + 1, lamp: L.p.lamp, power: L.p.power * 0.32 / Math.max(0.02, L.p.lamp * L.p.lamp) + 0.6, rough: L.p.rough, ior: L.p.ior, warm: L.p.warm, turnL: L.p.walls === "cool" ? 1 : 0, turnR: L.p.walls === "cool" ? 1 : 0, eye: eye(), depth: {int: Math.round(L.p.bounces) + 1}, spp: {int: spp}, room: {int: SCENE[L.p.scene]}}); acc.swap(); n++; }
          X.draw(show, null, {a: acc.read});
        }
        L.stat("samples", AV.fmt(n * (X ? spp : 1))); L.stat("bounces", String(Math.round(L.p.bounces))); L.stat("size", X && acc ? acc.w + " × " + acc.h : cw + " × " + ch);
      },
      dispose: function () { if (acc) acc.free(); }
    };
  });

  // -- electric charges ---------------------------------------------------------------------------------------------------
  AV.lab("charges", function (L) {
    var X = L.gl(), g = L.canvas(), pen = L.pen, Q = [], img = document.createElement("canvas"), ic = img.getContext("2d"), probe = null, flow = 0, heat = null;
    if (X) heat = X.pass("uniform vec4 q[24];uniform float n,on;uniform vec2 size;void main(){vec2 p=vec2(uv.x,1.-uv.y)*size;float v=0.;for(int i=0;i<24;i++){if(float(i)>=n)break;vec2 e=p-q[i].xy;v+=q[i].z/sqrt(dot(e,e)+30.);}v*=120.;" +
      "float a=tanh(abs(v)*.85),u=log2(abs(v)+.03)*2.,w=fwidth(u),f=abs(fract(u-.5)-.5)/max(w,1e-5);float line=(1.-smoothstep(.3,1.3,f))*(1.-smoothstep(.25,.7,w));" +
      "vec3 c=v>0.?vec3(.85,.54,.32):vec3(.25,.53,.84);float k=on*(a*.47+line*.22*a);o=vec4(c*k,k);}");
    var SET = {dipole: [[-0.16, 0, 1], [0.16, 0, -1]], same: [[-0.16, 0, 1], [0.16, 0, 1]], quad: [[-0.14, -0.14, 1], [0.14, -0.14, -1], [0.14, 0.14, 1], [-0.14, 0.14, -1]], uneven: [[-0.18, 0, 2], [0.16, 0, -1]],
               plates: [0, 1, 2, 3, 4, 5, 6].map(function (i) { return [-0.17, (i - 3) * 0.09, 0.6]; }).concat([0, 1, 2, 3, 4, 5, 6].map(function (i) { return [0.17, (i - 3) * 0.09, -0.6]; }))};
    function start() { Q = SET[L.p.setup].map(function (q) { return {x: q[0], y: q[1], q: q[2]}; }); grips(); }
    function P(q) { var k = Math.min(L.w, L.h * 1.5); return [L.w / 2 + q.x * k, L.h / 2 + q.y * k]; }
    function grips() { L.grips = Q.map(function (q) { return {id: "charges", r: 24, at: function () { return P(q); }, to: function (x, y) { var k = Math.min(L.w, L.h * 1.5); q.x = (x - L.w / 2) / k; q.y = (y - L.h / 2) / k; }}; }); }
    function field(x, y, C) { var ex = 0, ey = 0, v = 0; for (var i = 0; i < C.length; i++) { var dx = x - C[i][0], dy = y - C[i][1], r2 = dx * dx + dy * dy + 30, r = Math.sqrt(r2), k = C[i][2] / (r2 * r); ex += dx * k; ey += dy * k; v += C[i][2] / r; } return [ex, ey, v]; }
    start();
    return {
      change: function (id) { if (id === "setup" || id === "preset") start(); }, reset: start, press: function (id) { if (id === "plus" || id === "minus") { Q.push({x: (L.rnd() - 0.5) * 0.5, y: (L.rnd() - 0.5) * 0.36, q: id === "plus" ? 1 : -1}); if (Q.length > 24) Q.shift(); grips(); } },
      hover: function (x, y) { probe = x == null ? null : [x, y]; L.dirty = true; }, step: function (dt) { flow = (flow + dt * 0.5) % 1; },
      draw: function () {
        L.clear();
        var C = Q.map(function (q) { var p = P(q); return [p[0], p[1], q.q]; }), i, j, W = Math.round(L.w / 5), H = Math.round(L.h / 5);
        if (X) { var F = new Float32Array(96); C.slice(0, 24).forEach(function (c, i) { F.set([c[0], c[1], c[2], 0], i * 4); }); X.draw(heat, null, {q: {list: F, size: 4}, n: C.length, on: L.p.potential, size: [L.w, L.h]}); }
        else if (L.p.potential && W > 2 && H > 2) {
          img.width = W; img.height = H; var im = ic.createImageData(W, H), warm = AV.rgb("#d98a52"), cool = AV.rgb("#3f86d6");
          for (j = 0; j < H; j++) for (i = 0; i < W; i++) { var v = field((i + 0.5) * 5, (j + 0.5) * 5, C)[2] * 120, a = Math.tanh(Math.abs(v) * 0.85), c = v > 0 ? warm : cool, o = (j * W + i) * 4; im.data[o] = c[0]; im.data[o + 1] = c[1]; im.data[o + 2] = c[2]; im.data[o + 3] = 120 * a; }
          ic.putImageData(im, 0, 0); g.imageSmoothingEnabled = true; g.drawImage(img, 0, 0, L.w, L.h);
        }
        if (L.p.lines) {
          var n = Math.round(L.p.density), diag = Math.hypot(L.w, L.h), plus = C.some(function (c) { return c[2] > 0; });
          C.forEach(function (c) {
            if (plus ? c[2] <= 0 : c[2] >= 0) return; var sgn = c[2] > 0 ? 1 : -1, m = Math.max(3, Math.round(n * Math.abs(c[2])));
            for (var k = 0; k < m; k++) {
              var a = TAU * (k + 0.5) / m, x = c[0] + 12 * Math.cos(a), y = c[1] + 12 * Math.sin(a), T = [x, y], len = 0, marks = [];
              for (var s = 0; s < 700; s++) { var e = field(x, y, C), l = Math.hypot(e[0], e[1]) || 1, h = 5, mx = x + e[0] / l * h / 2 * sgn, my = y + e[1] / l * h / 2 * sgn, f = field(mx, my, C), q = Math.hypot(f[0], f[1]) || 1; x += f[0] / q * h * sgn; y += f[1] / q * h * sgn; T.push(x, y); len += h; if (Math.floor((len - flow * 90) / 90) !== Math.floor((len - h - flow * 90) / 90)) marks.push([x, y, f[0] / q, f[1] / q]); if (x < -60 || y < -60 || x > L.w + 60 || y > L.h + 60 || len > diag * 1.6) break; if (C.some(function (d) { return d[2] * sgn < 0 && Math.hypot(d[0] - x, d[1] - y) < 11; })) break; }
              pen.line(T, "#d6e6f3", 1.1, {alpha: L.sel === "lines" ? 0.95 : 0.5}); marks.forEach(function (q) { pen.arrow(q[0] - q[2] * 5, q[1] - q[3] * 5, q[0] + q[2] * 5, q[1] + q[3] * 5, "#eef6fc", 1.1, {head: 6, alpha: 0.9}); });
            }
          });
        }
        C.forEach(function (c) { var col = c[2] > 0 ? AMBER : BLUE; pen.dot(c[0], c[1], 11 + 3 * Math.abs(c[2]), col, {glow: 2.4}); pen.text(c[2] > 0 ? "+" : "\u2212", c[0], c[1] + 0.5, {align: "center", base: "middle", size: 17, weight: 600, color: "#0a0f14", halo: false}); });
        var at = probe || [L.w * 0.5, L.h * 0.24], e = field(at[0], at[1], C), l = Math.hypot(e[0], e[1]);
        if (l > 0) { var len = AV.clamp(26 + 16 * Math.log10(l * 2e4 + 1), 12, 80); pen.arrow(at[0], at[1], at[0] + e[0] / l * len, at[1] + e[1] / l * len, TEAL, 2.4); pen.dot(at[0], at[1], 4, "#ffffff", {ring: true}); }
        L.stat("charges", String(Q.length)); L.stat("total", AV.fixed(Q.reduce(function (s, q) { return s + q.q; }, 0), 1)); L.stat("field", AV.fixed(l * 1e5, 1)); L.stat("potential", AV.fixed(e[2] * 100, 2));
      }
    };
  });

  // -- ink in water: a fluid on the graphics card -----------------------------------------------------------------------------
  AV.lab("fluid", function (L) {
    var X = L.gl(), P = {}, vel, dye, pre, div, curl, N = 0, M = 0, w = 0, h = 0, hand = null, t = 0, hue = 0, rock = [0.28, 0.5], g = L.canvas(), pen = L.pen, INK = ["#4aa8ff", "#ff9d5c", "#48e0b8", "#ff7fae", "#a890ff", "#ffd36b"];
    if (X) {
      var S = "uniform vec3 rock;uniform float ratio;float solid(vec2 p){return rock.z>0.?smoothstep(rock.z,rock.z*.86,length((p-rock.xy)*vec2(ratio,1.))):0.;}";
      P.move = X.pass("uniform sampler2D u,q;uniform vec2 d;uniform float dt,keep;" + S + "void main(){vec2 p=uv-dt*texture(u,uv).xy*d;o=texture(q,p)/(1.+keep*dt);}");
      P.splat = X.pass("uniform sampler2D q;uniform vec2 at;uniform vec3 c;uniform float r,asp;void main(){vec2 p=uv-at;p.x*=asp;o=texture(q,uv)+vec4(c*exp(-dot(p,p)/r),0.);}");
      P.curl = X.pass("uniform sampler2D u;uniform vec2 d;void main(){o=vec4(texture(u,uv+vec2(d.x,0.)).y-texture(u,uv-vec2(d.x,0.)).y-texture(u,uv+vec2(0.,d.y)).x+texture(u,uv-vec2(0.,d.y)).x);}");
      P.spin = X.pass("uniform sampler2D u,k;uniform vec2 d;uniform float e,dt,wind;" + S + "void main(){float l=texture(k,uv-vec2(d.x,0.)).x,r=texture(k,uv+vec2(d.x,0.)).x,b=texture(k,uv-vec2(0.,d.y)).x,t=texture(k,uv+vec2(0.,d.y)).x,c=texture(k,uv).x;vec2 f=.5*vec2(abs(t)-abs(b),abs(r)-abs(l));f=f/(length(f)+1e-4)*e*c;f.y*=-1.;vec2 v=texture(u,uv).xy+f*dt;" +
        "if(wind>0.){float in_=smoothstep(.06,0.,uv.x);v=mix(v,vec2(wind,0.),in_);v.x=mix(v.x,wind,.0025);}v*=1.-solid(uv);o=vec4(clamp(v,-1200.,1200.),0.,1.);}");
      P.div = X.pass("uniform sampler2D u;uniform vec2 d;uniform float open;void main(){vec2 c=texture(u,uv).xy;float l=texture(u,uv-vec2(d.x,0.)).x,r=texture(u,uv+vec2(d.x,0.)).x,b=texture(u,uv-vec2(0.,d.y)).y,t=texture(u,uv+vec2(0.,d.y)).y;if(open<.5){if(uv.x<d.x)l=-c.x;if(uv.x>1.-d.x)r=-c.x;}if(uv.y<d.y)b=-c.y;if(uv.y>1.-d.y)t=-c.y;o=vec4(.5*(r-l+t-b));}");
      P.press = X.pass("uniform sampler2D p,v;uniform vec2 d;void main(){o=vec4((texture(p,uv-vec2(d.x,0.)).x+texture(p,uv+vec2(d.x,0.)).x+texture(p,uv-vec2(0.,d.y)).x+texture(p,uv+vec2(0.,d.y)).x-texture(v,uv).x)*.25);}");
      P.grad = X.pass("uniform sampler2D p,u;uniform vec2 d;" + S + "void main(){vec2 v=texture(u,uv).xy-.5*vec2(texture(p,uv+vec2(d.x,0.)).x-texture(p,uv-vec2(d.x,0.)).x,texture(p,uv+vec2(0.,d.y)).x-texture(p,uv-vec2(0.,d.y)).x);o=vec4(v*(1.-solid(uv)),0.,1.);}");
      P.smoke = X.pass("uniform sampler2D q;uniform float t,dt;" + S + "void main(){vec3 c=texture(q,uv).rgb;float b=step(.5,fract(uv.y*14.))*smoothstep(.02,.0,uv.x);c=mix(c,mix(vec3(.25,.65,1.),vec3(1.,.62,.3),step(.5,uv.y))*.9,b);o=vec4(c*(1.-solid(uv)*.2),1.);}");
      P.show = X.pass("uniform sampler2D q,k;uniform vec2 d;uniform float view;" + S + "void main(){vec3 c;if(view>.5){float z=texture(k,uv).x*.012;c=z>0.?mix(vec3(.02,.03,.05),vec3(1.,.62,.3),min(1.,z)):mix(vec3(.02,.03,.05),vec3(.3,.7,1.),min(1.,-z));}else{c=texture(q,uv).rgb;vec3 l=texture(q,uv-vec2(d.x,0.)).rgb,r=texture(q,uv+vec2(d.x,0.)).rgb,t=texture(q,uv+vec2(0.,d.y)).rgb,b=texture(q,uv-vec2(0.,d.y)).rgb;vec3 n=normalize(vec3(length(r)-length(l),length(t)-length(b),length(d)*2.4));c*=clamp(dot(n,vec3(0.,0.,1.))+.72,.72,1.);}c=mix(c,vec3(.2,.25,.31),solid(uv));o=vec4(1.-exp(-c*1.25),1.);}");
    }
    function setup() {
      if (!X) return; var a = L.w / Math.max(1, L.h); [vel, dye, pre, div, curl].forEach(function (x) { if (x) x.free(); });
      M = 224; N = Math.round(M * a); h = Math.min(900, Math.round(L.h * 1.4)); w = Math.round(h * a);
      vel = X.pair(N, M, {channels: 2}); dye = X.pair(w, h, {}); pre = X.pair(N, M, {channels: 1}); div = X.target(N, M, {channels: 1}); curl = X.target(N, M, {channels: 1});
    }
    function splat(x, y, vx, vy, c, r) { var a = L.w / L.h; X.draw(P.splat, vel.write, {q: vel.read, at: [x, y], c: [vx, vy, 0], r: r || 0.0011, asp: a}); vel.swap(); X.draw(P.splat, dye.write, {q: dye.read, at: [x, y], c: c, r: (r || 0.0011) * 1.1, asp: a}); dye.swap(); }
    function ink(k) { var c = AV.rgb(INK[(k | 0) % INK.length]); return c.map(function (v) { return Math.pow(v / 255, 2.2) * 1.5 * L.p.ink; }); }
    function burst(n) { for (var i = 0; i < n; i++) { var a = L.rnd() * TAU, s = 320 + 500 * L.rnd(); splat(0.12 + 0.76 * L.rnd(), 0.15 + 0.7 * L.rnd(), s * Math.cos(a), s * Math.sin(a), ink(hue++), 0.0034); } }
    // without a graphics card: whirlpools that carry each other and the dots around them
    var eddies = [], dots = [];
    function plain() { eddies = [[0.35, 0.4, 1], [0.62, 0.55, -1], [0.45, 0.68, 1], [0.7, 0.3, 1]].map(function (e) { return {x: e[0], y: e[1], s: e[2]}; }); dots = []; for (var i = 0; i < 700; i++) dots.push([L.rnd(), L.rnd(), i % INK.length]); }
    function swirl(x, y, skip) { var u = 0, v = 0; eddies.forEach(function (e, i) { if (i === skip) return; var dx = (x - e.x) * L.w / L.h, dy = y - e.y, r2 = dx * dx + dy * dy + 0.004; u -= e.s * dy / r2 * 0.012; v += e.s * dx / r2 * 0.012; }); return [u, v]; }
    function start() { t = 0; setup(); if (X) { if (L.p.scene === "ink") burst(16); } else plain(); grips(); }
    function grips() { L.grips = L.p.scene === "wind" ? [{id: "rock", r: 60, at: function () { return [rock[0] * L.w, rock[1] * L.h]; }, to: function (x, y) { rock = [AV.clamp(x / L.w, 0.1, 0.9), AV.clamp(y / L.h, 0.15, 0.85)]; }}] : []; }
    start();
    return {
      resize: function () { if (X && Math.abs(w / h - L.w / L.h) > 0.03) start(); }, change: function (id) { if (id === "scene" || id === "preset") start(); }, reset: start, press: function () { if (X) burst(7); else plain(); },
      down: function (x, y) { hand = [x, y, x, y]; hue++; L.play(true); return true; }, move: function (x, y) { if (hand) { hand[0] = x; hand[1] = y; } }, up: function () { hand = null; }, cursor: function () { return "crosshair"; },
      step: function (dt) {
        t += dt; dt = Math.min(dt, 0.02);
        if (!X) { eddies.forEach(function (e, i) { var v = swirl(e.x, e.y, i); e.x += v[0] * dt * 9; e.y += v[1] * dt * 9; }); dots.forEach(function (p) { var v = swirl(p[0], p[1], -1); p[0] = (p[0] + v[0] * dt * 9 + 1) % 1; p[1] = (p[1] + v[1] * dt * 9 + 1) % 1; }); return; }
        var d = [1 / N, 1 / M], wind = L.p.scene === "wind", R = {rock: wind ? [rock[0], 1 - rock[1], L.p.size * 0.1] : [0, 0, 0], ratio: L.w / L.h}, k = function (o) { return Object.assign({}, R, o); };
        if (hand) { var vx = (hand[0] - hand[2]) * 11, vy = -(hand[1] - hand[3]) * 11; if (vx || vy) splat(hand[0] / L.w, 1 - hand[1] / L.h, vx, vy, ink(hue)); hand[2] = hand[0]; hand[3] = hand[1]; }
        else if (!wind && L.p.auto && Math.floor(t / 0.9) !== Math.floor((t - dt) / 0.9)) burst(1);
        X.draw(P.curl, curl, {u: vel.read, d: d}); X.draw(P.spin, vel.write, k({u: vel.read, k: curl, d: d, e: L.p.swirl, dt: dt, wind: wind ? L.p.wind : 0})); vel.swap();
        X.draw(P.div, div, {u: vel.read, d: d, open: wind ? 1 : 0}); for (var i = 0; i < 26; i++) { X.draw(P.press, pre.write, {p: pre.read, v: div, d: d}); pre.swap(); }
        X.draw(P.grad, vel.write, k({p: pre.read, u: vel.read, d: d})); vel.swap(); X.draw(P.move, vel.write, k({u: vel.read, q: vel.read, d: d, dt: dt, keep: wind ? 0 : 0.16})); vel.swap();
        X.draw(P.move, dye.write, k({u: vel.read, q: dye.read, d: d, dt: dt, keep: wind ? 0.05 : 0.13})); dye.swap(); if (wind) { X.draw(P.smoke, dye.write, k({q: dye.read, t: t, dt: dt})); dye.swap(); }
      },
      draw: function () {
        L.clear(); var wind = L.p.scene === "wind";
        if (X) X.draw(P.show, null, {q: dye.read, k: curl, d: [1 / w, 1 / h], view: L.p.view === "spin" ? 1 : 0, rock: wind ? [rock[0], 1 - rock[1], L.p.size * 0.1] : [0, 0, 0], ratio: L.w / L.h});
        else dots.forEach(function (p) { pen.dot(p[0] * L.w, p[1] * L.h, 2.2, INK[p[2]]); });
        if (wind) pen.ring(rock[0] * L.w, rock[1] * L.h, L.p.size * 0.1 * L.h, L.held || L.near ? "#ffffff" : "#8fa2b4", 1.4);
        L.stat("cells", X ? AV.fmt(N * M) : "–"); L.stat("ink", X ? AV.fmt(w * h) : String(dots.length)); L.stat("reynolds", wind ? "≈ " + AV.fmt(Math.round(L.p.wind * L.p.size * 0.42 / 10) * 10) : "–");
      },
      dispose: function () { [vel, dye, pre, div, curl].forEach(function (x) { if (x) x.free(); }); }
    };
  });

  // -- patterns that grow: two substances that feed on each other ---------------------------------------------------------------
  AV.lab("patterns", function (L) {
    var X = L.gl(), g = L.canvas(), run = null, show = null, F = null, W = 0, H = 0, hand = null, t = 0, A, B, A2, B2, small = document.createElement("canvas");
    if (X) {
      run = X.pass("uniform sampler2D q;uniform vec2 d;uniform float f,k;uniform vec4 at;void main(){vec2 c=texture(q,uv).xy,l=vec2(0.);l+=.2*(texture(q,uv+vec2(d.x,0.)).xy+texture(q,uv-vec2(d.x,0.)).xy+texture(q,uv+vec2(0.,d.y)).xy+texture(q,uv-vec2(0.,d.y)).xy);l+=.05*(texture(q,uv+d).xy+texture(q,uv-d).xy+texture(q,uv+vec2(d.x,-d.y)).xy+texture(q,uv+vec2(-d.x,d.y)).xy);l-=c;float r=c.x*c.y*c.y;c+=vec2(.21*l.x*1.-r+f*(1.-c.x),.105*l.y+r-(f+k)*c.y);if(at.z>0.&&length((uv-at.xy)/d)<at.z)c.y=.9;o=vec4(clamp(c,0.,1.),0.,1.);}");
      show = X.pass("uniform sampler2D q;uniform vec2 d;void main(){float v=texture(q,uv).y;vec2 n=vec2(texture(q,uv+vec2(d.x,0.)).y-texture(q,uv-vec2(d.x,0.)).y,texture(q,uv+vec2(0.,d.y)).y-texture(q,uv-vec2(0.,d.y)).y);float s=smoothstep(.08,.36,v);vec3 c=mix(vec3(.025,.045,.07),vec3(.09,.36,.55),smoothstep(0.,.45,s));c=mix(c,vec3(.72,.93,1.),smoothstep(.45,1.,s));vec3 N=normalize(vec3(-n*7.,1.));c*=.72+.42*N.y+.2*N.x;c+=pow(max(0.,dot(N,normalize(vec3(-.4,.6,.7)))),30.)*.3*s;o=vec4(c,1.);}");
    }
    function seed() {
      var a = L.w / Math.max(1, L.h), i, j, s; H = X ? 340 : 96; W = Math.round(H * a);
      var spots = []; for (i = 0; i < (X ? 26 : 8); i++) spots.push([L.rnd() * W, L.rnd() * H, 3 + L.rnd() * 5]);
      function wet(x, y) { return spots.some(function (q) { return Math.hypot(x - q[0], y - q[1]) < q[2]; }); }
      if (X) { var d = new Float32Array(W * H * 4); for (j = 0; j < H; j++) for (i = 0; i < W; i++) { s = wet(i, j); d[(j * W + i) * 4] = s ? 0.5 : 1; d[(j * W + i) * 4 + 1] = s ? 0.35 + 0.2 * L.rnd() : 0; d[(j * W + i) * 4 + 3] = 1; } if (F) F.free(); F = X.pair(W, H, {type: "f32", repeat: true, smooth: true, data: d}); }
      else { A = new Float32Array(W * H).fill(1); B = new Float32Array(W * H); A2 = A.slice(); B2 = B.slice(); for (j = 0; j < H; j++) for (i = 0; i < W; i++) if (wet(i, j)) { A[j * W + i] = 0.5; B[j * W + i] = 0.4; } }
    }
    function cpu(n) { while (n--) { for (var j = 0; j < H; j++) for (var i = 0; i < W; i++) { var c = j * W + i, l = j * W + (i + W - 1) % W, r = j * W + (i + 1) % W, u = ((j + H - 1) % H) * W + i, d = ((j + 1) % H) * W + i, q = A[c] * B[c] * B[c]; A2[c] = A[c] + 0.2 * (A[l] + A[r] + A[u] + A[d] - 4 * A[c]) - q + L.p.feed * (1 - A[c]); B2[c] = B[c] + 0.1 * (B[l] + B[r] + B[u] + B[d] - 4 * B[c]) + q - (L.p.feed + L.p.kill) * B[c]; } var t = A; A = A2; A2 = t; t = B; B = B2; B2 = t; } }
    seed();
    return {
      resize: function () { if (Math.abs(W / H - L.w / L.h) > 0.03) seed(); }, change: function (id) { if (id === "preset") seed(); }, reset: seed, press: seed,
      down: function (x, y) { hand = [x, y]; L.play(true); return true; }, move: function (x, y) { hand = [x, y]; }, up: function () { hand = null; }, cursor: function () { return "crosshair"; },
      step: function (dt) {
        var n = AV.clamp(Math.round(dt * 60 * L.p.speed * 9), 1, 40), i; t += n;
        if (X) for (i = 0; i < n; i++) { X.draw(run, F.write, {q: F.read, d: [1 / W, 1 / H], f: L.p.feed, k: L.p.kill, at: hand ? [hand[0] / L.w, 1 - hand[1] / L.h, 6, 0] : [0, 0, 0, 0]}); F.swap(); }
        else { if (hand) for (i = -2; i <= 2; i++) for (var j = -2; j <= 2; j++) B[(((hand[1] / L.h * H) | 0) + j + H) % H * W + (((hand[0] / L.w * W) | 0) + i + W) % W] = 0.9; cpu(Math.min(10, n)); }
      },
      draw: function () {
        L.clear();
        if (X) X.draw(show, null, {q: F.read, d: [1 / W, 1 / H]});
        else { small.width = W; small.height = H; var c = small.getContext("2d"), im = c.createImageData(W, H); for (var i = 0; i < W * H; i++) { var s = AV.clamp((B[i] - 0.08) / 0.28, 0, 1), a = Math.min(1, s / 0.45), b = Math.max(0, (s - 0.45) / 0.55); im.data[i * 4] = AV.lerp(AV.lerp(7, 23, a), 184, b); im.data[i * 4 + 1] = AV.lerp(AV.lerp(12, 92, a), 237, b); im.data[i * 4 + 2] = AV.lerp(AV.lerp(18, 140, a), 255, b); im.data[i * 4 + 3] = 255; } c.putImageData(im, 0, 0); g.imageSmoothingEnabled = true; g.drawImage(small, 0, 0, L.w, L.h); }
        L.stat("steps", AV.short(t)); L.stat("feed", AV.fixed(L.p.feed, 4)); L.stat("kill", AV.fixed(L.p.kill, 4));
      },
      dispose: function () { if (F) F.free(); }
    };
  });

  // -- a quantum packet meets a wall ------------------------------------------------------------------------------------------------
  AV.lab("wave_packet", function (L) {
    var g = L.canvas(), pen = L.pen, N = 1200, re = new Float64Array(N), im = new Float64Array(N), V = new Float64Array(N), damp = new Float64Array(N), dx = 1 / 6, h = 0.0125, t = 0, k0 = 0, top = 1, done = 0;
    function wall() {
      var c = N * 0.56, w = L.p.width / dx, hgt = L.p.height, kind = L.p.barrier;
      for (var i = 0; i < N; i++) { var x = i - c; V[i] = kind === "wall" ? (x >= 0 && x < w ? hgt : 0) : kind === "step" ? (x >= 0 ? hgt : 0) : kind === "well" ? (x >= 0 && x < w * 3 ? -hgt : 0) : kind === "two" ? ((x >= 0 && x < w) || (x >= w + 22 && x < 2 * w + 22) ? hgt : 0) : 0.0009 * x * x * dx * dx * 1.2; }
    }
    function start() {
      wall(); t = 0; done = 0; k0 = Math.sqrt(2 * L.p.energy); var c = N * (L.p.barrier === "bowl" ? 0.36 : 0.24), s = 9 / dx, n = 0, i;
      for (i = 0; i < N; i++) { var x = i - c, a = Math.exp(-x * x / (2 * s * s)); re[i] = a * Math.cos(k0 * x * dx); im[i] = a * Math.sin(k0 * x * dx - 0.5 * L.p.energy * h); n += a * a; damp[i] = Math.min(i, N - 1 - i) < 70 && L.p.barrier !== "bowl" ? Math.pow(1 - Math.min(i, N - 1 - i) / 70, 3) * 0.03 : 0; }
      n = Math.sqrt(n * dx); top = 0; for (i = 0; i < N; i++) { re[i] /= n; im[i] /= n; top = Math.max(top, re[i] * re[i] + im[i] * im[i]); }
    }
    function advance(n) {                                   // real and imaginary parts take turns (Visscher's scheme)
      var q = 0.5 / (dx * dx), i;
      while (n--) {
        for (i = 1; i < N - 1; i++) re[i] += h * (-q * (im[i + 1] - 2 * im[i] + im[i - 1]) + V[i] * im[i]);
        for (i = 1; i < N - 1; i++) im[i] -= h * (-q * (re[i + 1] - 2 * re[i] + re[i - 1]) + V[i] * re[i]);
        for (i = 0; i < 70; i++) { re[i] *= 1 - damp[i]; im[i] *= 1 - damp[i]; re[N - 1 - i] *= 1 - damp[N - 1 - i]; im[N - 1 - i] *= 1 - damp[N - 1 - i]; }
      }
    }
    start();
    var past = 0;
    return {
      change: function (id) { if (id !== "speed" && id !== "phase") start(); }, reset: start, press: start,
      step: function (dt) { var n = Math.round(dt * 60 * 26 * L.p.speed); advance(n); t += n * h; if (t > 230 && L.p.barrier !== "bowl") start(); },
      draw: function () {
        L.clear();
        var x0 = 10, w = L.w - 20, base = L.h * 0.7, amp = L.h * 0.5, i, P = [], R = [], Q = [], before = 0, inside = 0, after = 0, c = Math.floor(N * 0.56), ww = L.p.barrier === "two" ? 2 * L.p.width / dx + 22 : L.p.barrier === "well" ? 3 * L.p.width / dx : L.p.width / dx, unit = L.h * 0.2 / 2.2;
        pen.seg(0, base + 0.5, L.w, base + 0.5, AV.INK.axis, 1);
        g.beginPath(); g.moveTo(x0, base); for (i = 0; i < N; i++) { var X = x0 + w * i / (N - 1); g.lineTo(X, base - AV.clamp(V[i], -1.4, 3.4) * unit); } g.lineTo(x0 + w, base); g.closePath(); g.fillStyle = AV.rgba(AMBER, 0.16); g.fill(); g.strokeStyle = AV.rgba(AMBER, 0.85); g.lineWidth = 1.5; g.stroke();
        for (i = 0; i < N; i += 1) { var d = re[i] * re[i] + im[i] * im[i], x = x0 + w * i / (N - 1); P.push(x, base - amp * Math.min(1.7, d / top)); R.push(x, base - amp * 0.42 * re[i] / Math.sqrt(top)); if (i < c) before += d * dx; else if (i < c + ww) inside += d * dx; else after += d * dx; }
        if (L.p.phase) pen.line(R, VIOLET, 1.2, {alpha: 0.8});
        g.beginPath(); g.moveTo(x0, base); for (i = 0; i < P.length; i += 2) g.lineTo(P[i], P[i + 1]); g.lineTo(x0 + w, base); g.closePath(); g.fillStyle = AV.rgba(BLUE, 0.22); g.fill(); pen.line(P, BLUE, 2.2, {glow: true});
        var y = base - L.p.energy * unit; if (L.p.barrier !== "bowl") { pen.seg(0, y, L.w, y, TEAL, 1.2, {dash: [6, 5], alpha: 0.8}); pen.text(L.t("energy~energia"), L.w - 8, y - 7, {align: "right", size: 11.5, color: AV.INK.soft}); }
        L.stat("reflected", AV.fixed(before * 100, 1) + " %"); L.stat("inside", AV.fixed(inside * 100, 1) + " %"); L.stat("through", AV.fixed(after * 100, 1) + " %"); L.stat("ratio", L.p.barrier === "bowl" ? "–" : AV.fixed(L.p.energy / L.p.height, 2));
      }
    };
  });
})();
