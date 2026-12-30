/* Small WebGL 2 helpers (Arnold's own) for the visuals the graphics card draws itself: fields, light,
 * fluids and glowing trails. Programs come from this page's own source; no shader text ever comes from
 * a visual's data. */
(function () {
  "use strict";
  var AV = window.AV;
  var QUAD = "#version 300 es\nin vec2 p;out vec2 uv;void main(){uv=p*.5+.5;gl_Position=vec4(p,0.,1.);}";
  function shader(gl, type, src) {
    var s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error("shader: " + String(gl.getShaderInfoLog(s)).slice(0, 200));
    return s;
  }
  function program(gl, vs, fs) {
    var p = gl.createProgram();
    gl.attachShader(p, shader(gl, gl.VERTEX_SHADER, vs));
    gl.attachShader(p, shader(gl, gl.FRAGMENT_SHADER, "#version 300 es\nprecision highp float;precision highp sampler2D;\n" + fs));
    gl.bindAttribLocation(p, 0, "p");
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error("program: " + String(gl.getProgramInfoLog(p)).slice(0, 200));
    var u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (var i = 0; i < n; i++) { var a = gl.getActiveUniform(p, i), name = a.name.replace(/\[0\]$/, ""); u[name] = gl.getUniformLocation(p, a.name); }
    return {id: p, u: u};
  }
  /* A WebGL 2 surface over a visual's body: full-screen passes, float targets, uniforms by name. */
  AV.gl = function (canvas, opts) {
    var gl = canvas.getContext("webgl2", Object.assign({alpha: true, antialias: false, depth: false, stencil: false, premultipliedAlpha: true,
                                                        powerPreference: "high-performance", preserveDrawingBuffer: false}, opts || {}));
    if (!gl) return null;
    var float = gl.getExtension("EXT_color_buffer_float"), blend = gl.getExtension("EXT_float_blend");
    var linear = gl.getExtension("OES_texture_float_linear");
    var buf = gl.createBuffer(), vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    var X = {
      gl: gl, float: !!float, blend: !!blend, linear: !!linear,
      pass: function (fs) { return program(gl, QUAD, "in vec2 uv;out vec4 o;\n" + fs); },
      program: function (vs, fs) { return program(gl, "#version 300 es\nprecision highp float;\n" + vs, fs); },
      /* One texture to draw into. type: "f16" | "f32" | "u8"; channels 1, 2 or 4. */
      target: function (w, h, o) {
        o = o || {};
        var type = !float ? "u8" : (o.type || "f16"), n = o.channels || 4;
        var F = {f16: {1: [gl.R16F, gl.RED], 2: [gl.RG16F, gl.RG], 4: [gl.RGBA16F, gl.RGBA]},
                 f32: {1: [gl.R32F, gl.RED], 2: [gl.RG32F, gl.RG], 4: [gl.RGBA32F, gl.RGBA]},
                 u8: {1: [gl.RGBA8, gl.RGBA], 2: [gl.RGBA8, gl.RGBA], 4: [gl.RGBA8, gl.RGBA]}}[type][n];
        var T = {f16: gl.HALF_FLOAT, f32: gl.FLOAT, u8: gl.UNSIGNED_BYTE}[type];
        var tex = gl.createTexture(), fb = gl.createFramebuffer(), smooth = o.smooth !== false && (type !== "f32" || linear);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, smooth ? gl.LINEAR : gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, smooth ? gl.LINEAR : gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, o.repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, o.repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
        gl.texImage2D(gl.TEXTURE_2D, 0, F[0], w, h, 0, F[1], T, o.data || null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
        gl.clearColor(0, 0, 0, 0);
        if (!o.data) gl.clear(gl.COLOR_BUFFER_BIT);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return {tex: tex, fb: fb, w: w, h: h, free: function () { gl.deleteTexture(tex); gl.deleteFramebuffer(fb); }};
      },
      /* Two targets that swap: read the last state, write the next one. */
      pair: function (w, h, o) {
        var a = X.target(w, h, o), b = X.target(w, h, o);
        return {w: w, h: h, get read() { return a; }, get write() { return b; }, swap: function () { var t = a; a = b; b = t; },
                free: function () { a.free(); b.free(); }};
      },
      use: function (prog, target, values) {
        gl.useProgram(prog.id);
        gl.bindFramebuffer(gl.FRAMEBUFFER, target ? target.fb : null);
        gl.viewport(0, 0, target ? target.w : canvas.width, target ? target.h : canvas.height);
        var unit = 0;
        Object.keys(values || {}).forEach(function (k) {
          var at = prog.u[k], v = values[k];
          if (at === undefined) return;
          if (typeof v === "number") gl.uniform1f(at, v);
          else if (typeof v === "boolean") gl.uniform1f(at, v ? 1 : 0);
          else if (v && v.tex) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, v.tex); gl.uniform1i(at, unit++); }
          else if (v && v.int !== undefined) gl.uniform1i(at, v.int);
          else if (v && v.list) { if (v.size === 1) gl.uniform1fv(at, v.list); else if (v.size === 2) gl.uniform2fv(at, v.list); else if (v.size === 3) gl.uniform3fv(at, v.list); else gl.uniform4fv(at, v.list); }
          else if (v.length === 2) gl.uniform2f(at, v[0], v[1]);
          else if (v.length === 3) gl.uniform3f(at, v[0], v[1], v[2]);
          else if (v.length === 4) gl.uniform4f(at, v[0], v[1], v[2], v[3]);
        });
      },
      draw: function (prog, target, values) {
        X.use(prog, target, values);
        gl.disable(gl.BLEND);
        gl.bindVertexArray(vao);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.bindVertexArray(null);
      },
      dispose: function () { var x = gl.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); }
    };
    return X;
  };

  /* Thousands of short lines in the plane, drawn by the graphics card: a 2D canvas strokes long paths on the processor,
     and 1,600 trails took 60 ms a frame that way. Every line is six numbers: from x, y to x, y, half its width and how
     strong it is, in CSS pixels; a line without length is a dot. */
  AV.threads = function (X) {
    var gl = X.gl, vao = gl.createVertexArray(), quad = gl.createBuffer(), buf = gl.createBuffer(), room = 0;
    var P = X.program("in vec2 p;in vec4 ab;in vec2 s;uniform vec2 size;out vec2 at;flat out vec4 e;flat out vec2 v;void main(){vec2 d=ab.zw-ab.xy;float l=length(d);d=l>1e-4?d/l:vec2(1.,0.);" +
      "float r=s.x+1.;vec2 q=mix(ab.xy,ab.zw,p.x)+d*(p.x*2.-1.)*r+vec2(-d.y,d.x)*p.y*r;at=q;e=ab;v=s;gl_Position=vec4(q.x/size.x*2.-1.,1.-q.y/size.y*2.,0.,1.);}",
      "in vec2 at;flat in vec4 e;flat in vec2 v;uniform vec3 color;uniform float dpr;out vec4 o;void main(){vec2 d=e.zw-e.xy,q=at-e.xy;float h=clamp(dot(q,d)/max(dot(d,d),1e-6),0.,1.);" +
      "float a=clamp((v.x-length(q-d*h))*dpr+.5,0.,1.)*v.y;o=vec4(color*a,a);}");
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    [["ab", 4, 0], ["s", 2, 16]].forEach(function (q) { var at = gl.getAttribLocation(P.id, q[0]); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, q[1], gl.FLOAT, false, 24, q[2]); gl.vertexAttribDivisor(at, 1); });
    gl.bindVertexArray(null);
    return {
      clear: function () { gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); },
      draw: function (data, n, color, w, h, dpr) {
        if (!n) return;
        var c = parseInt(color.slice(1), 16);
        X.use(P, null, {size: [w, h], dpr: dpr, color: [(c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255]});
        gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
        if (data.byteLength > room) { room = data.byteLength; gl.bufferData(gl.ARRAY_BUFFER, room, gl.DYNAMIC_DRAW); }
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, data, 0, n * 6);
        gl.enable(gl.BLEND); gl.blendEquation(gl.MAX); gl.blendFunc(gl.ONE, gl.ONE);        // the stronger one wins: no beads where two pieces of a trail meet
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n);
        gl.blendEquation(gl.FUNC_ADD); gl.disable(gl.BLEND); gl.bindVertexArray(null);
      }
    };
  };

  /* Glowing ribbons in 3D for three.js scenes: a polyline of up to ``max`` points drawn as a band that
     always faces the viewer, with round falloff and a tail that fades. A step longer than ``gap`` is a jump: no line. */
  AV.ribbon = function (max, color, opts) {
    opts = opts || {};
    var geo = new THREE.InstancedBufferGeometry(), data = new Float32Array((max + 1) * 3);
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, -1, 0, 1, 1, 0, 0, 1, 0]), 3));
    var shared = new THREE.InstancedInterleavedBuffer(data, 3, 1);
    shared.setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute("a", new THREE.InterleavedBufferAttribute(shared, 3, 0));
    var other = new THREE.InstancedInterleavedBuffer(data.subarray(3), 3, 1);
    other.setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute("b", new THREE.InterleavedBufferAttribute(other, 3, 0));
    geo.instanceCount = 0;
    var mat = new THREE.ShaderMaterial({
      transparent: true, premultipliedAlpha: true, depthWrite: false, depthTest: opts.depthTest !== false,
      // the brighter one wins where two pieces meet: added up, every joint of a finely stepped line became a bead
      blending: THREE.CustomBlending, blendEquation: THREE.MaxEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
      uniforms: {color: {value: new THREE.Color(color).convertLinearToSRGB()}, width: {value: opts.width || 2.2}, size: {value: new THREE.Vector2(800, 600)},
                 count: {value: 1}, gap: {value: opts.gap || 1e9}, fade: {value: opts.fade == null ? 1 : opts.fade}, gain: {value: opts.gain || 1}},
      vertexShader: "attribute vec3 a;attribute vec3 b;uniform float width,count,fade,gap;uniform vec2 size;varying float side;varying float glow;" +
        "void main(){vec4 A=projectionMatrix*modelViewMatrix*vec4(a,1.),B=projectionMatrix*modelViewMatrix*vec4(b,1.);" +
        "vec2 sa=A.xy/A.w*size,sb=B.xy/B.w*size,d=sb-sa;float l=length(d);d=l>1e-4?d/l:vec2(1.,0.);vec2 n=vec2(-d.y,d.x);" +
        "vec4 C=mix(A,B,position.x);float grow=width*3.;C.xy+=(n*position.y*grow+d*(position.x*2.-1.)*width*.4)/size*C.w;gl_Position=C;" +
        "side=position.y;float age=(float(gl_InstanceID)+position.x)/max(1.,count);glow=mix(1.,age*age,fade);if(A.w<.05||B.w<.05||distance(a,b)>gap)gl_Position=vec4(2.,2.,2.,1.);}",
      fragmentShader: "uniform vec3 color;uniform float gain;varying float side;varying float glow;void main(){float r=abs(side)*3.;" +
        "float core=smoothstep(1.2,.6,r),halo=exp(-r*r*.9)*.35;float v=(core+halo)*glow*gain;gl_FragColor=vec4(min(color+core*.35,vec3(1.))*v,v);}"  // never brighter than its own alpha: it would wrap round to another hue
    });
    var mesh = new THREE.Mesh(geo, mat), n = 0;
    mesh.frustumCulled = false;
    mesh.ribbon = {
      material: mat, max: max,
      clear: function () { n = 0; geo.instanceCount = 0; },
      get length() { return n; },
      /* The whole line at once: a flat array of x, y, z. */
      set: function (xyz, points) {
        n = Math.min(max + 1, points);
        data.set(xyz.subarray ? xyz.subarray(0, n * 3) : xyz.slice(0, n * 3));
        done();
      },
      /* One more point at the head; the oldest leaves when the line is full. */
      push: function (x, y, z) {
        if (n > max) { data.copyWithin(0, 3); n = max; }
        data[n * 3] = x; data[n * 3 + 1] = y; data[n * 3 + 2] = z; n++;
      },
      update: done
    };
    function done() {
      geo.instanceCount = Math.max(0, n - 1);
      mat.uniforms.count.value = Math.max(1, n - 1);
      shared.needsUpdate = true; other.needsUpdate = true;
    }
    return mesh;
  };
})();
