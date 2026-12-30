/* The Earth on the graphics card (Arnold's own): land, borders, highlighted countries and their glow, on a globe or on a
 * flat map. The outlines are cut into triangles and short lines once and stay on the card in degrees; a frame only sends
 * the point of view, so turning costs the same with 1,000 or 100,000 points and the detailed coast is there while it moves.
 * Without a graphics card ``AV.earth`` gives null and r_geo.js draws on its 2D canvas as before. */
(function () {
  "use strict";
  var AV = window.AV, STEP = 3, WIDE = 6;                    // degrees: the longest piece of a line, the longest side of a triangle

  // -- outlines -> triangles and lines ---------------------------------------------------------------------------------------
  /* The closed rings of a country in degrees, cut at the date line and closed round a pole by d3. */
  function rings(feature) {
    var out = [], cur = null, path = d3.geoPath(d3.geoEquirectangular().scale(180 / Math.PI).translate([0, 0]).precision(0), {
      moveTo: function (x, y) { out.push(cur = [[x, -y]]); }, lineTo: function (x, y) { cur.push([x, -y]); }, closePath: function () {}, arc: function () {}, beginPath: function () {}});
    path(feature);
    return out.map(function (r) { return r.filter(function (p, i) { var q = r[(i + 1) % r.length]; return p[0] !== q[0] || p[1] !== q[1]; }); }).filter(function (r) { return r.length > 2; });
  }
  function area(r) { for (var s = 0, i = 0, n = r.length; i < n; i++) { var a = r[i], b = r[(i + 1) % n]; s += a[0] * b[1] - b[0] * a[1]; } return s / 2; }
  function inside(p, r) { for (var c = false, i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > p[1]) !== (r[j][1] > p[1]) && p[0] < (r[j][0] - r[i][0]) * (p[1] - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) c = !c; return c; }
  function finer(r) {
    var out = [];
    r.forEach(function (a, i) { var b = r[(i + 1) % r.length], n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / STEP)); for (var k = 0; k < n; k++) out.push(new THREE.Vector2(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)); });
    return out;
  }
  /* Triangles small enough to bend with the sphere. An edge is halved by its own length alone, so two neighbours always
     agree about it and no crack opens between them. */
  function bend(out, ax, ay, bx, by, cx, cy) {
    var ab = Math.hypot(bx - ax, by - ay) > WIDE, bc = Math.hypot(cx - bx, cy - by) > WIDE, ca = Math.hypot(ax - cx, ay - cy) > WIDE;
    if (!ab && !bc && !ca) { out.push(ax, ay, bx, by, cx, cy); return; }
    var px = (ax + bx) / 2, py = (ay + by) / 2, qx = (bx + cx) / 2, qy = (by + cy) / 2, rx = (cx + ax) / 2, ry = (cy + ay) / 2;
    if (ab && bc && ca) { bend(out, ax, ay, px, py, rx, ry); bend(out, px, py, bx, by, qx, qy); bend(out, rx, ry, qx, qy, cx, cy); bend(out, px, py, qx, qy, rx, ry); }
    else if (ab && bc) { bend(out, px, py, bx, by, qx, qy); bend(out, ax, ay, px, py, qx, qy); bend(out, ax, ay, qx, qy, cx, cy); }
    else if (bc && ca) { bend(out, rx, ry, qx, qy, cx, cy); bend(out, ax, ay, bx, by, qx, qy); bend(out, ax, ay, qx, qy, rx, ry); }
    else if (ca && ab) { bend(out, ax, ay, px, py, rx, ry); bend(out, px, py, bx, by, cx, cy); bend(out, px, py, cx, cy, rx, ry); }
    else if (ab) { bend(out, ax, ay, px, py, cx, cy); bend(out, px, py, bx, by, cx, cy); }
    else if (bc) { bend(out, ax, ay, bx, by, qx, qy); bend(out, ax, ay, qx, qy, cx, cy); }
    else { bend(out, ax, ay, bx, by, rx, ry); bend(out, bx, by, cx, cy, rx, ry); }
  }
  function triangles(feature, out) {
    var all = rings(feature).map(function (r) { return {r: r, a: area(r), holes: []}; });
    if (!all.length) return;
    var sign = Math.sign(all.reduce(function (m, q) { return Math.abs(q.a) > Math.abs(m.a) ? q : m; }).a), outer = all.filter(function (q) { return Math.sign(q.a) === sign; });
    all.forEach(function (q) { if (Math.sign(q.a) !== sign) outer.some(function (o) { return inside(q.r[0], o.r) && o.holes.push(finer(q.r)); }); });
    outer.forEach(function (o) {
      var shape = finer(o.r), points = o.holes.reduce(function (s, h) { return s.concat(h); }, shape);
      THREE.ShapeUtils.triangulateShape(shape, o.holes).forEach(function (f) { var a = points[f[0]], b = points[f[1]], c = points[f[2]]; bend(out, a.x, a.y, b.x, b.y, c.x, c.y); });
    });
  }
  /* A line as pieces: x0, y0, x1, y1 in degrees. A piece over the date line keeps going past 180. */
  function pieces(line, out) {
    for (var i = 1; i < line.length; i++) {
      var a = line[i - 1], b = line[i], dx = b[0] - a[0], dy = b[1] - a[1];
      if (dx > 180) dx -= 360; else if (dx < -180) dx += 360;
      for (var k = 0, n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / STEP)); k < n; k++) out.push(a[0] + dx * k / n, a[1] + dy * k / n, a[0] + dx * (k + 1) / n, a[1] + dy * (k + 1) / n);
    }
  }
  function mesh(lines) { var out = []; lines.coordinates.forEach(function (l) { pieces(l, out); }); return new Float32Array(out); }

  var GRID = null, MADE = Object.create(null);
  function grid() {
    if (GRID) return GRID;
    var sea = [], net = [], x, y;
    for (x = -180; x < 180; x += 6) for (y = -90; y < 90; y += 6) sea.push(x, y, x + 6, y, x + 6, y + 6, x, y, x + 6, y + 6, x, y + 6);
    d3.geoGraticule10().coordinates.forEach(function (l) { pieces(l, net); });
    return (GRID = {sea: new Float32Array(sea), net: new Float32Array(net)});
  }
  /* One set of outlines, made a little at a time: ``work(ms)`` goes on for that long and says whether it is finished. */
  function maker(name, set) {
    if (MADE[name]) return MADE[name];
    var todo = set.fc.features.slice(), parts = [], M = MADE[name] = {name: name, done: false, at: Object.create(null), count: 0};
    M.work = function (ms) {
      var end = performance.now() + ms;
      while (!M.done && performance.now() < end) {
        if (todo.length) { var f = todo.pop(), out = []; triangles(f, out); if (out.length) { if (f.id != null) M.at[String(f.id)] = [M.count, out.length / 2]; M.count += out.length / 2; parts.push(out); } }
        else if (!M.coast) M.coast = mesh(set.coast);
        else if (!M.borders) M.borders = mesh(set.borders);
        else { M.land = new Float32Array(M.count * 2); var n = 0; parts.forEach(function (p) { M.land.set(p, n); n += p.length; }); parts = null; M.done = true; }
      }
      return M.done;
    };
    return M;
  }
  AV.earthMesh = maker;

  // -- drawing --------------------------------------------------------------------------------------------------------------------
  /* Degrees to the screen: x and y in pixels, z is how much the place faces the viewer (0 at the rim). ``rot`` is d3's. */
  var PLACE = "uniform vec2 rot,size,mid;uniform float r,flat_;vec3 place(vec2 d){vec2 q=radians(d);if(flat_>.5){float p=q.y,a=p*p,b=a*a;" +
    "return vec3(mid.x+r*q.x*(.8707-.131979*a+b*(-.013791+b*(.003971*a-.001529*b))),mid.y-r*p*(1.007226+a*(.015085+b*(-.044475+.028874*a-.005916*b))),1.);}" +
    "float l=q.x+rot.x,c=cos(q.y),s=sin(q.y),u=c*cos(l);return vec3(mid.x+r*c*sin(l),mid.y-r*(s*cos(rot.y)+u*sin(rot.y)),u*cos(rot.y)-s*sin(rot.y));}" +
    "vec4 onto(vec2 p){return vec4(p.x/size.x*2.-1.,1.-p.y/size.y*2.,0.,1.);}";
  function rgb(c) { var q = d3.rgb(c); return [q.r / 255, q.g / 255, q.b / 255]; }

  /* A layer over ``canvas``, or null. ``draw(o)``: o.flat, o.w, o.h, o.dpr, o.mid, o.r (pixels per radian), o.rot (radians), o.fills
     [{id, color}], o.glow, o.selected {id, color}, o.blend (0: light outlines, 1: detailed), o.show (0..1, the highlights). */
  AV.earth = function (canvas, sets) {
    if (!AV.webgl() || !THREE.ShapeUtils) return null;
    var X = AV.gl(canvas, {antialias: true});
    if (!X) return null;
    var gl = X.gl, lo = maker("lo", sets.lo), hi = maker("hi", sets.hi), G = grid(), glows = null, edge = null, own = Object.create(null);
    lo.work(1e9);
    var fill = X.program("in vec2 p;" + PLACE + "out float z;void main(){vec3 q=place(p);z=q.z;gl_Position=onto(q.xy);}",
      "in float z;uniform vec4 color;out vec4 o;void main(){float a=color.a*smoothstep(0.,.035,z);if(a<=0.)discard;o=vec4(color.rgb*a,a);}");
    var line = X.program("in vec2 p;in vec4 ab;uniform float width,dpr;" + PLACE + "out float z,side;flat out float half_;void main(){vec3 a=place(ab.xy),b=place(ab.zw);vec2 d=b.xy-a.xy;float l=length(d);d=l>1e-5?d/l:vec2(1.,0.);" +
      "half_=max(width,1./dpr)*.5;float g=half_+.75/dpr;vec2 q=mix(a.xy,b.xy,p.x)+vec2(-d.y,d.x)*p.y*g;side=p.y*g;z=mix(a.z,b.z,p.x);gl_Position=onto(q);if(flat_>.5&&abs(ab.x-ab.z)>0.&&max(abs(ab.x),abs(ab.z))>180.001)gl_Position=vec4(2.,2.,2.,1.);}",
      "in float z,side;flat in float half_;uniform vec4 color;uniform float width,dpr;out vec4 o;void main(){float a=color.a*clamp((half_-abs(side))*dpr+.5,0.,1.)*min(1.,width*dpr)*smoothstep(0.,.05,z);if(a<=0.)discard;o=vec4(color.rgb*a,a);}");
    var ball = X.pass("uniform vec2 size,mid;uniform float r;void main(){vec2 q=(vec2(uv.x,1.-uv.y)*size-mid)/r;float d=length(q),px=1./r;" +
      "float s=clamp((length(q-vec2(-.35,-.4))-.1)/.9,0.,1.);vec3 sea=mix(vec3(.071,.208,.325),vec3(.024,.067,.106),s);float in_=clamp((1.-d)/px+.5,0.,1.);" +
      "float rim=pow(clamp(d,0.,1.),9.)*.16;float air=d<1.?0.:.26*exp(-(d-1.)*13.)*smoothstep(1.24,1.02,d);vec3 blue=vec3(.435,.765,1.);" +
      "o=vec4((sea+blue*rim)*in_+blue*air*(1.-in_),in_+air*(1.-in_));}");
    var soft = X.pass("uniform sampler2D tex;uniform vec2 way;void main(){vec4 s=texture(tex,uv)*.1633;float w[4]=float[4](.1531,.1225,.0837,.0590);for(int i=0;i<4;i++){vec2 d=way*(float(i)*1.6+1.3);s+=(texture(tex,uv+d)+texture(tex,uv-d))*w[i];}o=s;}");
    var over = X.pass("uniform sampler2D tex;uniform float gain;void main(){o=min(texture(tex,uv)*gain,vec4(1.));}");

    var quad = gl.createBuffer(), kept = Object.create(null);
    gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    /* The buffer of one array, sent to the card once. */
    function shape(key, data, lines) {
      if (kept[key]) return kept[key];
      var vao = gl.createVertexArray(), buf = gl.createBuffer();
      gl.bindVertexArray(vao);
      if (lines) { gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); }
      gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      var at = lines ? gl.getAttribLocation(line.id, "ab") : 0;
      gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, lines ? 4 : 2, gl.FLOAT, false, 0, 0);
      if (lines) gl.vertexAttribDivisor(at, 1);
      gl.bindVertexArray(null);
      return (kept[key] = {vao: vao, buf: buf, n: lines ? data.length / 4 : data.length / 2});
    }
    function view(o, color, alpha, more) { return Object.assign({rot: o.rot, size: [o.w, o.h], mid: o.mid, r: o.r, flat_: o.flat ? 1 : 0, dpr: o.dpr, color: rgb(color).concat(alpha)}, more || {}); }
    function paint(s, o, color, alpha, target, first, count) {
      if (alpha <= 0) return;
      X.use(fill, target || null, view(o, color, alpha)); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.bindVertexArray(s.vao); gl.drawArrays(gl.TRIANGLES, first || 0, count == null ? s.n : count); gl.bindVertexArray(null);
    }
    function trace(s, o, color, alpha, width) {
      if (alpha <= 0 || !s.n) return;
      X.use(line, null, view(o, color, alpha, {width: width})); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.bindVertexArray(s.vao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, s.n); gl.bindVertexArray(null);
    }
    function country(o, id, color, alpha, target) {
      if (own[id]) paint(shape("own" + id, own[id]), o, color, alpha * o.near, target);
      [[lo, o.near], [hi, o.far]].forEach(function (q) { var at = q[1] > 0 && q[0].at[id]; if (at) paint(shape(q[0].name + "land", q[0].land), o, color, alpha * q[1], target, at[0], at[1]); });
    }
    function covered(prog, values) {                          // a full pass laid over what is there
      gl.useProgram(prog.id); X.use(prog, null, values); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.bindVertexArray(shape("all", new Float32Array([-1, -1, 3, -1, -1, 3])).vao); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.bindVertexArray(null);
    }
    return {
      /* The detailed outlines, a few thousandths of a second at a time; true when they are there. */
      work: function (ms) { return hi.done || hi.work(ms); },
      get detailed() { return hi.done; },
      /* A small country the light outlines leave out, and that has to be seen from the first frame. */
      need: function (id, feature) { if (lo.at[id] || own[id] || !feature) return; var out = []; triangles(feature, out); own[id] = new Float32Array(out); },
      draw: function (o) {
        var t = hi.done ? o.blend : 0, show = o.show == null ? 1 : o.show;
        o.far = Math.min(1, t * 2); o.near = Math.min(1, 2 - t * 2);            // the new coast comes in, then the old one goes
        gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
        if (o.flat) paint(shape("sea", G.sea), o, "#08131d", 1); else covered(ball, {size: [o.w, o.h], mid: o.mid, r: o.r});
        trace(shape("net", G.net, true), o, "#ffffff", o.flat ? 0.055 : 0.07, 0.6);
        paint(shape("loland", lo.land), o, "#1c2c3a", o.near);
        if (hi.done) paint(shape("hiland", hi.land), o, "#1c2c3a", o.far);
        // the glow of what is highlighted: its shape on a small surface, blurred both ways
        var lit = o.glow ? o.fills.concat(o.selected ? [o.selected] : []) : o.selected ? [o.selected] : [];
        if (lit.length && show > 0) {
          var k = 4 / o.dpr, w = Math.max(2, Math.round(o.w / k)), h = Math.max(2, Math.round(o.h / k)), reach = 1.5 / o.dpr;
          if (!glows || glows.w !== w || glows.h !== h) { if (glows) glows.free(); glows = X.pair(w, h, {type: "u8"}); }
          gl.bindFramebuffer(gl.FRAMEBUFFER, glows.write.fb); gl.viewport(0, 0, w, h); gl.clear(gl.COLOR_BUFFER_BIT);
          lit.forEach(function (q) { country(o, q.id, AV.ACCENT, 1, glows.write); }); glows.swap();
          [[1, 0], [0, 1]].forEach(function (d) { X.draw(soft, glows.write, {tex: glows.read, way: [d[0] * o.dpr * reach / 1.5 / w, d[1] * o.dpr * reach / 1.5 / h]}); glows.swap(); });
          covered(over, {tex: glows.read, gain: 0.85 * show});
        }
        o.fills.forEach(function (q) { if (!o.selected || q.id !== o.selected.id) country(o, q.id, q.color, show); });
        if (o.selected) country(o, o.selected.id, o.selected.color, show);
        [[lo, o.near], [hi, o.far]].forEach(function (q) {
          if (!q[0].done || q[1] <= 0) return;
          trace(shape(q[0].name + "coast", q[0].coast, true), o, "#50718b", 0.55 * q[1], 0.7);
          trace(shape(q[0].name + "borders", q[0].borders, true), o, "#3b5267", q[1], 0.6);
        });
        if (o.selected && o.selected.feature) {
          if (!edge || edge.id !== o.selected.id) {
            if (edge) { gl.deleteBuffer(kept.edge.buf); gl.deleteVertexArray(kept.edge.vao); delete kept.edge; }
            var side = []; rings(o.selected.feature).forEach(function (r) { r.forEach(function (a, i) { var b = r[(i + 1) % r.length]; if (!(Math.abs(a[0]) > 179.999 && Math.abs(b[0]) > 179.999) && !(a[1] < -89.9 && b[1] < -89.9)) pieces([a, b], side); }); });
            edge = {id: o.selected.id, data: new Float32Array(side)};
          }
          trace(shape("edge", edge.data, true), o, "#f1f4f7", show, 1.4);
        }
        gl.disable(gl.BLEND);
      },
      dispose: function () { X.dispose(); }
    };
  };
})();
