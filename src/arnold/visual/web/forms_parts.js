/* Hand-drawn chart types about parts and wholes: shares, sides, sets, cells, and links between things. See forms.js. */
(function () {
  "use strict";
  var AV = window.AV, K = AV.chartKit, D = AV.draw, line = D.line, dot = D.dot, box = D.box, shape = AV.shape, plane = AV.plane;
  var INK = "#c9d6e2", LAB = "#9fadbb", SURFACE = "#080b0f", REST = "#1c252e";
  function names(P) { return P.series.map(function (s) { return s.name; }); }
  function hues(P) { return P.series.map(function (_, i) { return P.hue(i); }); }
  function share(v, total) { return AV.fmt(100 * v / (total || 1), 1) + "%"; }

  /* Whole squares out of a hundred for every part: the largest remainders get the squares that are left. */
  AV.hundred = function (values, total) {
    var raw = values.map(function (v) { return 100 * v / total; }), out = raw.map(Math.floor), left = Math.round(d3.sum(raw)) - d3.sum(out);
    raw.map(function (v, i) { return [v - Math.floor(v), i]; }).sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; }).slice(0, left).forEach(function (p) { out[p[1]]++; });
    return out;
  };
  function hundred(P, people) {
    var it = P.spec.items, sum = d3.sum(it, function (x) { return x.value; }), n = AV.hundred(it.map(function (x) { return x.value; }), people ? 100 : sum || 1), H = P.bottom - P.top, side = Math.min(H, P.w * (P.w > 520 ? 0.56 : 0.94)), beside = P.w > 520;
    if (!beside) side = Math.min(side, H - 22 * it.length - 10);
    var x0 = beside ? Math.max(0, (P.w - side - 240) / 2) : (P.w - side) / 2, y0 = beside ? P.top + (H - side) / 2 : P.top, cell = side / 10, k = 0;
    function one(g, i, color) {
      var x = x0 + (i % 10) * cell, y = y0 + Math.floor(i / 10) * cell;
      if (people) g.append("path").attr("d", AV.pictos.person).attr("transform", "translate(" + (x + cell * 0.08) + "," + (y + cell * 0.04) + ") scale(" + cell * 0.84 / 24 + "," + cell * 0.92 / 24 + ")").attr("fill", color);
      else box(g, x + 1.5, y + 1.5, cell - 3, cell - 3, color, 4);
    }
    it.forEach(function (x, i) {
      var g = P.g.append("g"), ly = beside ? y0 + side / 2 + (i - (it.length - 1) / 2) * 44 : y0 + side + 16 + i * 22, lx = beside ? x0 + side + 34 : 8;
      for (var j = 0; j < n[i] && k < 100; j++) one(g, k++, P.hue(i));
      box(g, lx, ly - 6, 12, 12, P.hue(i), 3);
      var part = people ? AV.fmt(x.value, 1) + "%" : share(x.value, sum);
      if (beside) { P.text(lx + 22, ly - 8, part, {g: g, bold: 1, size: 17, fill: "#f1f4f7"}); P.text(lx + 22, ly + 11, x.label, {g: g, size: 12.5, max: P.w - lx - 26}); }
      else P.text(lx + 20, ly, part + "  " + x.label, {g: g, size: 12.5, max: P.w - lx - 24});
      P.on(g, i, x.label, part + (people || P.unit === " %" ? "" : " · " + P.val(x.value)));
    });
    var rest = P.g.append("g"); for (; k < 100; k++) one(rest, k, REST);
  }
  shape("waffle", function (P) { hundred(P, false); });
  shape("icon_array", function (P) { hundred(P, true); });

  shape("semi_donut", function (P) {
    var it = P.spec.items, sum = d3.sum(it, function (x) { return x.value; }) || 1, H = P.bottom - P.top, R = Math.min((P.w - (P.compact ? 20 : 240)) / 2, H - 54), cx = P.w / 2, cy = P.top + (H + R) / 2 + 12, a = -Math.PI / 2, g0 = P.g.append("g").attr("transform", "translate(" + cx + "," + cy + ")");
    it.forEach(function (x, i) {
      var b = a + Math.PI * x.value / sum, g = g0.append("g"), mid = (a + b) / 2, lx = Math.sin(mid) * (R + 14), ly = -Math.cos(mid) * (R + 14 + 10 * Math.cos(mid)), side = Math.abs(Math.sin(mid)) < 0.25 ? "middle" : lx < 0 ? "end" : "start";
      g.append("path").attr("d", AV.ringPath(R * 0.62, R, a, b, 4)).attr("fill", P.hue(i)).attr("stroke", SURFACE).attr("stroke-width", 2);
      if (b - a > 0.09 && !P.compact) { P.text(lx, ly - 7, x.label, {g: g, a: side, max: 128}); P.text(lx, ly + 9, share(x.value, sum), {g: g, a: side, bold: 1, fill: "#f1f4f7"}); }
      P.on(g, i, x.label, [P.val(x.value), share(x.value, sum)]); a = b;
    });
    P.text(cx, cy - R * 0.2, AV.short(sum), {a: "middle", bold: 1, size: Math.max(20, R * 0.17), fill: "#f1f4f7"}); if (P.unit) P.text(cx, cy - 4, P.unit.trim(), {a: "middle", size: 12.5, fill: LAB});
    if (P.compact) P.legend(it.map(function (x) { return x.label; }), it.map(function (_, i) { return P.hue(i); }));
  });

  shape("pyramid", function (P) {
    var it = P.spec.items, n = it.length, H = P.bottom - P.top - 4, flat = it.every(function (x) { return x.value === it[0].value; }), wide = Math.min(P.w * (P.compact ? 0.96 : 0.62), H * 1.35), cx = P.compact ? P.w / 2 : wide / 2 + 8, row = H / n;
    it.forEach(function (x, i) {
      var g = P.g.append("g"), y0 = P.top + row * i, y1 = y0 + row - 3, a = wide * i / n / 2, b = wide * (i + (row - 3) / row) / n / 2, color = K.along(["#97cfe8", "#009ac7", "#03546e"], n > 1 ? i / (n - 1) : 0.5), room = a + b - 22, label = x.label;
      g.append("path").attr("d", "M" + (cx - a) + "," + y0 + "L" + (cx + a) + "," + y0 + "L" + (cx + b) + "," + y1 + "L" + (cx - b) + "," + y1 + "Z").attr("fill", color).attr("stroke", color).attr("stroke-width", 3).attr("stroke-linejoin", "round");
      var y = (y0 + y1) / 2 + (i ? 0 : row * 0.12), said = flat ? label : label + "  " + AV.short(x.value) + P.unit;
      if (AV.textWidth(said, 13) <= room) P.text(cx, y, said, {g: g, a: "middle", size: 13, bold: 1, fill: K.inkOn(color)});
      else if (!P.compact) { line(g, cx + (a + b) / 2 + 6, y, cx + wide / 2 + 14, y, "#3a4753"); P.text(cx + wide / 2 + 22, y, said, {g: g, size: 13, max: P.w - cx - wide / 2 - 26}); }
      else P.text(cx, y, said, {g: g, a: "middle", size: 11.5, fill: K.inkOn(color), max: Math.max(30, room)});
      P.on(g, i, label, flat ? null : P.val(x.value));
    });
  });

  // -- stacks --------------------------------------------------------------------------------------------------------
  shape("bar_diverging", function (P) {
    var n = P.series.length, signed = P.series.some(function (s) { return s.values.some(function (v) { return v < 0; }); }), odd = n % 2 === 1;
    var colors = signed ? hues(P) : P.series.map(function (_, i) { var t = n === 1 ? 1 : i / (n - 1); return odd && i === (n - 1) / 2 ? "#5b6874" : t < 0.5 ? K.along(["#d57958", "#9f5940"], t * 2) : K.along(["#187596", "#29aad8"], t * 2 - 1); });
    P.legend(names(P), colors);
    var rows = P.cats.map(function (_, i) {
      var v = P.series.map(function (s) { return s.values[i]; }), left = 0, right = 0, out = [];
      if (signed) v.forEach(function (x, j) { if (x < 0) { out[j] = [left + x, left]; left += x; } else { out[j] = [right, right + x]; right += x; } });
      else { var half = Math.floor(n / 2), at = -d3.sum(v.slice(0, half)) - (odd ? v[half] / 2 : 0); v.forEach(function (x, j) { out[j] = [at, at + x]; at += x; }); }
      return out;
    });
    var all = d3.merge(d3.merge(rows)), far = d3.max(all, Math.abs), step = d3.tickStep(0, far, 5); far = Math.ceil(far / step - 1e-9) * step;
    var q = plane(P, {y: {cats: P.cats, gap: 0.28}, x: {exact: !signed, lo: signed ? d3.min(all) : -far, hi: signed ? d3.max(all) : far, fmt: function (v) { return AV.short(Math.abs(v)); }}, xname: P.spec.unit, right: 18});
    rows.forEach(function (r, i) { r.forEach(function (e, j) {
      var g = P.g.append("g"), w = q.x(e[1]) - q.x(e[0]), v = P.series[j].values[i]; if (!v) return;
      box(g, q.x(e[0]) + 0.75, q.y(i), w - 1.5, q.y.bandwidth(), colors[j], 2); if (w > 30 && q.y.bandwidth() > 13) P.text(q.x(e[0]) + w / 2, q.y(i) + q.y.bandwidth() / 2, AV.short(v), {g: g, a: "middle", size: 11.5, fill: K.inkOn(colors[j])});
      P.on(g, i, P.cats[i], P.series[j].name + ": " + P.val(v));
    }); });
    line(P.g, q.x(0), q.t - 4, q.x(0), q.b, "#8f9dab");
  });

  shape("population_pyramid", function (P) {
    var a = P.series[0].values, b = P.series[1].values, n = P.cats.length, top = d3.max(a.concat(b)) || 1, mid = d3.max(P.cats, function (c) { return AV.textWidth(c, 11.5); }) + 22, t = P.top + 24, low = P.bottom - 20, cx = P.w / 2;
    var y = d3.scaleBand().domain(d3.range(n).reverse()).range([t, low]).padding(0.14), s = d3.scaleLinear().domain([0, top]).nice(4).range([0, (P.w - mid) / 2 - 22]), tk = s.ticks(P.compact ? 2 : 4), f = K.ticks(tk), skip = Math.ceil(12 / y.step());
    [-1, 1].forEach(function (side, k) {
      tk.forEach(function (v) { var x = cx + side * (mid / 2 + s(v)); line(P.g, x, t, x, low, v ? "#1b222a" : "#3a4450"); P.text(x, low + 12, f(v), {a: "middle", size: 11, fill: LAB}); });
      P.text(cx + side * (mid / 2 + 4), P.top + 10, P.series[k].name, {a: k ? "start" : "end", bold: 1, size: 13, fill: "#e3edf6"});
    });
    P.cats.forEach(function (c, i) {
      var g = P.g.append("g"), h = y.bandwidth(); box(g, cx - mid / 2 - s(a[i]), y(i), s(a[i]), h, P.hue(0), 3); box(g, cx + mid / 2, y(i), s(b[i]), h, P.hue(1), 3);
      if (i % skip === 0) P.text(cx, y(i) + h / 2, c, {g: g, a: "middle", size: 11.5}); P.on(g, i, c, D.toldCat(P, i));
    });
  });

  shape("marimekko", function (P) {
    P.legend(names(P), hues(P));
    var tot = P.cats.map(function (_, i) { return d3.sum(P.series, function (s) { return s.values[i]; }); }), all = d3.sum(tot) || 1, l = 44, r = P.w - 6, t = P.top + 8, b = P.bottom - 38, x = l, y = d3.scaleLinear().domain([0, 100]).range([b, t]);
    [0, 25, 50, 75, 100].forEach(function (v) { P.text(l - 8, y(v), v + "%", {a: "end", size: 11.5, fill: LAB}); });
    P.cats.forEach(function (c, i) {
      var w = (r - l) * tot[i] / all, at = 0;
      P.series.forEach(function (s, j) {
        var v = s.values[i], h = tot[i] ? 100 * v / tot[i] : 0, g = P.g.append("g"), px = y(at) - y(at + h); if (!v) return;
        box(g, x + 1, y(at + h) + 1, w - 2, px - 2, P.hue(j), 3); if (w > 38 && px > 17) P.text(x + w / 2, y(at + h / 2), AV.fmt(h, 0) + "%", {g: g, a: "middle", size: 12, fill: K.inkOn(P.hue(j))});
        P.on(g, i, c, [s.name + ": " + P.val(v), AV.fmt(h, 1) + "% " + P.tr("of~de") + " " + c, share(tot[i], all) + " " + P.tr("of everything is ~do total é ") + c]); at += h;
      });
      if (w > 24) { P.text(x + w / 2, b + 13, c, {a: "middle", size: 12, max: w - 4}); P.text(x + w / 2, b + 28, share(tot[i], all), {a: "middle", size: 11.5, fill: LAB, max: w - 2}); }
      x += w;
    });
  });

  // -- parts within parts --------------------------------------------------------------------------------------------
  shape("circle_pack", function (P) {
    var it = P.spec.items, H = P.bottom - P.top, root = d3.hierarchy({children: it.map(function (x, i) { return {name: x.label, value: x.children ? 0 : x.value, own: x.value, i: i, children: x.children && x.children.map(function (c) { return {name: c.label, value: c.value, own: c.value, i: i, of: x.label}; })}; })}).sum(function (d) { return d.value || 0; }).sort(function (a, b) { return b.value - a.value; });
    d3.pack().size([P.w, H]).padding(function (d) { return d.depth ? 3 : 8; })(root);
    root.descendants().slice(1).forEach(function (d) {
      var g = P.g.append("g"), c = P.hue(d.data.i), y = P.top + d.y, leaf = !d.children;
      g.append("circle").attr("cx", d.x).attr("cy", y).attr("r", d.r).attr("fill", leaf ? c : AV.rgba(c, 0.14)).attr("fill-opacity", leaf ? 0.88 : 1).attr("stroke", leaf ? "none" : AV.rgba(c, 0.6));
      if (leaf && d.r > 17) { P.text(d.x, y - (d.r > 26 ? 7 : 0), d.data.name, {g: g, a: "middle", max: d.r * 1.75, size: 12, bold: 1, fill: K.inkOn(c)}); if (d.r > 26) P.text(d.x, y + 9, AV.short(d.data.own), {g: g, a: "middle", size: 11.5, fill: K.inkOn(c)}); }
      P.on(g, d.data.i, (d.data.of ? d.data.of + " · " : "") + d.data.name, P.val(d.data.own));
    });
    root.children.filter(function (d) { return d.children && d.r > 30; }).forEach(function (d) {      // the names of the groups, over everything
      var s = P.cut(d.data.name, d.r * 1.7, 12), w = AV.textWidth(s, 12) + 16, y = P.top + Math.max(10, d.y - d.r + 4); box(P.g, d.x - w / 2, y - 9, w, 18, "#10171e", 9).attr("stroke", P.hue(d.data.i)).style("pointer-events", "none"); P.text(d.x, y, s, {a: "middle", bold: 1});
    });
  });

  shape("dendrogram", function (P) {
    var it = P.spec.items, title = P.cut(P.spec.title, 130, 12.5), root = d3.hierarchy({name: title, children: it.map(function (x, i) { return {name: x.label, v: x.value, i: i, children: x.children && x.children.map(function (c) { return {name: c.label, v: c.value, i: i}; })}; })});
    var leaves = root.leaves(), right = Math.min(P.w * 0.36, d3.max(leaves, function (d) { return AV.textWidth(d.data.name + "  " + AV.short(d.data.v), 12); }) + 18), top = d3.max(it, function (x) { return x.value; }) || 1, left = Math.min(P.w * 0.2, AV.textWidth(title, 12.5) / 2 + 12);
    d3.cluster().size([P.bottom - P.top - 8, P.w - right - left - 10])(root);
    function X(d) { return left + d.y; } function Y(d) { return P.top + 4 + d.x; }
    root.links().forEach(function (l) {
      var c = P.hue(l.target.data.i), g = P.g.append("g"), a = l.source, b = l.target, m = (X(a) + X(b)) / 2;
      g.append("path").attr("d", "M" + X(a) + "," + Y(a) + "C" + m + "," + Y(a) + " " + m + "," + Y(b) + " " + X(b) + "," + Y(b)).attr("fill", "none").attr("stroke", c).attr("stroke-opacity", 0.55).attr("stroke-linecap", "round").attr("stroke-width", Math.max(1.25, 13 * b.data.v / top));
      P.on(g, l.target.data.i, b.data.name, P.val(b.data.v));
    });
    root.descendants().forEach(function (d) {
      if (!d.depth) { dot(P.g, X(d), Y(d), 6, "#e3edf6"); P.text(X(d), Y(d) - 16, title, {a: "middle", bold: 1, size: 12.5}); return; }
      var g = P.g.append("g"), c = P.hue(d.data.i); dot(g, X(d), Y(d), d.children ? 6 : 4.5, c);
      if (d.children) P.text(X(d), Y(d) - 15, d.data.name + "  " + AV.short(d.data.v), {g: g, a: "middle", bold: 1, max: 160}).attr("paint-order", "stroke").attr("stroke", SURFACE).attr("stroke-width", 4); else P.text(X(d) + 11, Y(d), d.data.name + "  " + AV.short(d.data.v), {g: g, max: right - 14});
      P.on(g, d.data.i, d.data.name, P.val(d.data.v));
    });
  });

  /* A round field divided into cells whose areas follow the values: a power diagram moved, step by step, until every
     cell has its share (after Nocaj and Brandes). Straight borders, so each cell is cut out of the field by half-planes. */
  AV.cells = function (values, R, steps) {
    var n = values.length, sum = d3.sum(values), field = d3.range(72).map(function (i) { var a = i / 72 * 2 * Math.PI; return [R * Math.cos(a), R * Math.sin(a)]; }), area = Math.abs(d3.polygonArea(field));
    var pts = values.map(function (_, i) { var r = R * 0.72 * Math.sqrt((i + 0.5) / n), a = i * 2.39996; return {x: r * Math.cos(a), y: r * Math.sin(a), w: 1}; }), polys = [];
    function cut(poly, a, b) {                                     // the side of a, weighed against b
      var nx = b.x - a.x, ny = b.y - a.y, c = (b.x * b.x + b.y * b.y - b.w - a.x * a.x - a.y * a.y + a.w) / 2, out = [];
      for (var i = 0; i < poly.length; i++) { var p = poly[i], q = poly[(i + 1) % poly.length], u = p[0] * nx + p[1] * ny - c, v = q[0] * nx + q[1] * ny - c; if (u <= 0) out.push(p); if (u < 0 !== v < 0 && u !== v) { var t = u / (u - v); out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]); } }
      return out;
    }
    function divide() { polys = pts.map(function (p, i) { var poly = field; for (var j = 0; j < n && poly.length > 2; j++) if (j !== i) poly = cut(poly, p, pts[j]); return poly; }); }
    for (var s = 0; s < (steps || 120); s++) {
      divide(); var off = 0;
      pts.forEach(function (p, i) {
        var want = area * values[i] / sum, has = polys[i].length > 2 ? Math.abs(d3.polygonArea(polys[i])) : 0; off += Math.abs(want - has);
        if (has > 1e-6) { var c = d3.polygonCentroid(polys[i]); p.x = c[0]; p.y = c[1]; }
        p.w += AV.clamp(want - has, -want, want) / Math.PI * 0.7;
      });
      pts.forEach(function (p, i) { var near = Infinity; pts.forEach(function (o, j) { if (j !== i) near = Math.min(near, Math.pow(p.x - o.x, 2) + Math.pow(p.y - o.y, 2)); }); p.w = Math.max(p.w, 1e-3); if (n > 1 && p.w > near * 0.98 && s < steps * 0.6) p.w = near * 0.98; });
      if (off / area < 0.012) break;
    }
    divide(); return polys;
  };
  shape("voronoi", function (P) {
    var it = P.spec.items.filter(function (x) { return x.value > 0; }), sum = d3.sum(it, function (x) { return x.value; }), H = P.bottom - P.top, R = Math.min(H, P.w) / 2 - 4, g0 = P.g.append("g").attr("transform", "translate(" + P.w / 2 + "," + (P.top + H / 2) + ")"), many = it.length > 8, top = d3.max(it, function (x) { return x.value; });
    AV.cells(it.map(function (x) { return x.value; }), R, 140).forEach(function (poly, k) {
      if (poly.length < 3) return;
      var i = P.spec.items.indexOf(it[k]), c = many ? K.along(["#054f67", "#009ac7", "#77c2e3"], it[k].value / top) : P.hue(i), g = g0.append("g"), m = d3.polygonCentroid(poly), hit = poly.map(function (p, j) { return [p, poly[(j + 1) % poly.length]]; }).filter(function (e) { return e[0][1] < m[1] !== e[1][1] < m[1]; }).map(function (e) { return e[0][0] + (m[1] - e[0][1]) / (e[1][1] - e[0][1]) * (e[1][0] - e[0][0]); }), room = 2 * Math.min(m[0] - d3.min(hit), d3.max(hit) - m[0]) - 12;
      g.append("path").attr("d", "M" + poly.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join("L") + "Z").attr("fill", c).attr("stroke", SURFACE).attr("stroke-width", 3).attr("stroke-linejoin", "round");
      if (room > 34) { P.text(m[0], m[1] - 7, it[k].label, {g: g, a: "middle", bold: 1, max: room, size: 12.5, fill: K.inkOn(c)}); P.text(m[0], m[1] + 10, share(it[k].value, sum), {g: g, a: "middle", size: 12, fill: K.inkOn(c)}); }
      P.on(g, i, it[k].label, [P.val(it[k].value), share(it[k].value, sum)]);
    });
  });

  // -- sets ----------------------------------------------------------------------------------------------------------
  /* How far apart two circles stand so that their lens has this area. */
  AV.lensGap = function (r, s, want) {
    function lens(d) { if (d >= r + s) return 0; if (d <= Math.abs(r - s)) return Math.PI * Math.min(r, s) * Math.min(r, s); var a = Math.acos(AV.clamp((d * d + r * r - s * s) / (2 * d * r), -1, 1)), b = Math.acos(AV.clamp((d * d + s * s - r * r) / (2 * d * s), -1, 1)); return r * r * (a - Math.sin(2 * a) / 2) + s * s * (b - Math.sin(2 * b) / 2); }
    var lo = Math.abs(r - s), hi = r + s; for (var i = 0; i < 50; i++) { var m = (lo + hi) / 2; if (lens(m) > want) lo = m; else hi = m; } return (lo + hi) / 2;
  };
  function sets(P, real) {
    var S = P.spec.sets, O = P.spec.overlaps || [], n = S.length, sized = real && S.every(function (s) { return s.size > 0; }), top = d3.max(S, function (s) { return s.size || 1; });
    var c = S.map(function (s) { return {r: sized ? Math.sqrt(s.size / top) : 1, x: 0, y: 0}; });
    function both(i, j) { return O.filter(function (o) { return o.of.indexOf(i) >= 0 && o.of.indexOf(j) >= 0; }).sort(function (a, b) { return a.of.length - b.of.length; })[0]; }
    function gap(i, j) {
      var o = both(i, j), r = c[i].r, s = c[j].r;
      if (!real) return 1.12;
      if (!o || o.size === 0) return r + s + 0.12;
      if (!sized || o.size == null) return (r + s) * 0.62;
      return o.size >= Math.min(S[i].size, S[j].size) ? Math.max(0, Math.abs(r - s) - 0.06) : AV.lensGap(r, s, Math.PI * o.size / top);
    }
    c[1].x = gap(0, 1);
    if (n === 3) { var ab = gap(0, 1) || 1e-6, ac = gap(0, 2), bc = gap(1, 2), x = AV.clamp((ac * ac + ab * ab - bc * bc) / (2 * ab), -ac, ac); c[2].x = x; c[2].y = Math.sqrt(Math.max(0, ac * ac - x * x)); }
    var x0 = d3.min(c, function (q) { return q.x - q.r; }), x1 = d3.max(c, function (q) { return q.x + q.r; }), y0 = d3.min(c, function (q) { return q.y - q.r; }), y1 = d3.max(c, function (q) { return q.y + q.r; }), H = P.bottom - P.top - (n === 3 ? 52 : 30), k = Math.min(H / (y1 - y0), (P.w - (P.compact ? 8 : 60)) / (x1 - x0)), dx = P.w / 2 - k * (x0 + x1) / 2, dy = P.top + 28 + (H - k * (y1 - y0)) / 2 - k * y0;
    c.forEach(function (q) { q.x = q.x * k + dx; q.y = q.y * k + dy; q.r *= k; });
    c.forEach(function (q, i) { var g = P.g.append("g"); g.append("circle").attr("cx", q.x).attr("cy", q.y).attr("r", q.r).attr("fill", AV.rgba(P.hue(i), 0.2)).attr("stroke", P.hue(i)).attr("stroke-width", 2); P.on(g, i, S[i].name, [S[i].size != null ? P.val(S[i].size) : null].concat(S[i].items || []).filter(Boolean)); });
    /* The roomiest point of a region: inside these circles and outside the others, as far as possible from any edge. */
    function middle(of) {
      var best = null, i, j; for (i = 0; i <= 60; i++) for (j = 0; j <= 60; j++) {
        var x = P.w * i / 60, y = P.top + (P.h - P.top) * j / 60, d = Infinity;
        c.forEach(function (q, m) { var e = q.r - Math.hypot(x - q.x, y - q.y); d = Math.min(d, of.indexOf(m) >= 0 ? e : -e); }); if (d > 0 && (!best || d > best.d)) best = {x: x, y: y, d: d};
      } return best;
    }
    function wrap(t, room) { var out = [""]; t.split(" ").forEach(function (word) { var last = out[out.length - 1]; if (last && AV.textWidth(last + " " + word, 12.5) > room) out.push(word); else out[out.length - 1] = last ? last + " " + word : word; }); return out; }
    function inside(of, x, y) { return c.every(function (q, m) { return (Math.hypot(x - q.x, y - q.y) < q.r) === (of.indexOf(m) >= 0); }); }
    function write(of, id, name, thing) {
      var m = middle(of); if (!m || m.d < 7) return;
      var room = m.d * 1.75, lines = (thing.size != null && of.length > 1 ? [[AV.short(thing.size) + P.unit, 1]] : []); (thing.items || []).forEach(function (t) { wrap(t, room).forEach(function (part) { lines.push([part, 0]); }); });
      var fit = Math.max(1, Math.floor((m.d * 2.1) / 17)), g = P.g.append("g");
      if (lines.length > fit) { lines = lines.slice(0, fit); if (fit > 1) lines[fit - 1] = ["…", 0]; }
      lines.forEach(function (l, i) { var y = m.y + (i - (lines.length - 1) / 2) * 17, a = 0; while (a < P.w && inside(of, m.x + a, y) && inside(of, m.x - a, y)) a += 3; P.text(m.x, y, l[0], {g: g, a: "middle", bold: l[1], size: l[1] ? 15 : 12.5, fill: l[1] ? "#f1f4f7" : "#dbe5ee", max: Math.max(24, 2 * a - 12)}); });
      if (id >= n) { g.append("circle").attr("cx", m.x).attr("cy", m.y).attr("r", Math.min(m.d, 60)).attr("fill", "transparent"); P.on(g, id, name, [thing.size != null ? P.val(thing.size) : null].concat(thing.items || []).filter(Boolean)); }
    }
    S.forEach(function (s, i) { write([i], i, s.name, s); });
    O.forEach(function (o, j) { write(o.of, n + j, o.of.map(function (i) { return S[i].name; }).join(" + "), o); });
    c.forEach(function (q, i) { var under = n === 3 && i === 2; P.text(AV.clamp(q.x + (n === 2 || i < 2 ? (i ? 1 : -1) * q.r * 0.35 : 0), 50, P.w - 50), under ? Math.min(P.bottom - 6, q.y + q.r + 14) : Math.max(P.top + 8, q.y - q.r - 13), S[i].name + (S[i].size != null ? "  ·  " + AV.short(S[i].size) + P.unit : ""), {a: "middle", bold: 1, size: 13.5, fill: "#e3edf6", max: P.w / 2.2}); });
  }
  shape("venn", function (P) { sets(P, false); });
  shape("euler", function (P) { sets(P, true); });

  // -- links ---------------------------------------------------------------------------------------------------------
  function ends(P) { var out = []; P.spec.links.forEach(function (l) { [l.source, l.target].forEach(function (x) { if (out.indexOf(x) < 0) out.push(x); }); }); return out; }
  shape("chord", function (P) {
    var N = ends(P), m = N.map(function () { return N.map(function () { return 0; }); }), H = P.bottom - P.top, R = Math.min(H / 2 - 24, P.w / 2 - (P.compact ? 40 : 120)), g0 = P.g.append("g").attr("transform", "translate(" + P.w / 2 + "," + (P.top + H / 2) + ")");
    P.spec.links.forEach(function (l) { m[N.indexOf(l.source)][N.indexOf(l.target)] += l.value; });
    var c = d3.chordDirected().padAngle(0.05).sortSubgroups(d3.descending)(m), rib = d3.ribbonArrow().radius(R - 3).padAngle(0.012);
    c.forEach(function (q) { var g = g0.append("g"); g.append("path").attr("d", rib(q)).attr("fill", P.hue(q.source.index)).attr("fill-opacity", 0.5); P.on(g, q.source.index, N[q.source.index] + " → " + N[q.target.index], P.val(q.source.value)); });
    c.groups.forEach(function (q) {
      var g = g0.append("g"), a = (q.startAngle + q.endAngle) / 2, x = Math.sin(a) * (R + 22), y = -Math.cos(a) * (R + 22); g.append("path").attr("d", AV.ringPath(R, R + 11, q.startAngle, q.endAngle, 3)).attr("fill", P.hue(q.index));
      P.text(x, y, N[q.index], {g: g, a: Math.abs(x) < 14 ? "middle" : x > 0 ? "start" : "end", max: P.compact ? 60 : P.w / 2 - R - 26});
      P.on(g, q.index, N[q.index], [P.tr("sends ~envia ") + P.val(d3.sum(m[q.index])), P.tr("receives ~recebe ") + P.val(d3.sum(m, function (r) { return r[q.index]; }))]);
    });
  });
  shape("arc", function (P) {
    var N = ends(P), x = d3.scalePoint().domain(d3.range(N.length)).range([50, P.w - 50]), step = N.length > 1 ? x.step() : P.w, turn = d3.max(N, function (s) { return AV.textWidth(s, 12); }) > step - 8, y = P.bottom - (turn ? 86 : 32), top = d3.max(P.spec.links, function (l) { return l.value; }) || 1, tall = d3.max(P.spec.links, function (l) { return Math.abs(x(N.indexOf(l.source)) - x(N.indexOf(l.target))) / 2; }), k = Math.min(1, (y - P.top - 10) / tall), deg = N.map(function (s) { return d3.sum(P.spec.links, function (l) { return l.source === s || l.target === s ? l.value : 0; }); }), most = d3.max(deg);
    P.spec.links.slice().sort(function (a, b) { return b.value - a.value; }).forEach(function (l) {
      var i = N.indexOf(l.source), j = N.indexOf(l.target), a = x(i), b = x(j), r = Math.abs(a - b) / 2, g = P.g.append("g");
      g.append("path").attr("d", "M" + a + "," + y + "A" + r + "," + r * k + " 0 0 " + (a < b ? 1 : 0) + " " + b + "," + y).attr("fill", "none").attr("stroke", P.hue(0)).attr("stroke-opacity", 0.3 + 0.45 * l.value / top).attr("stroke-width", 1.5 + 9 * l.value / top); P.on(g, i, l.source + " – " + l.target, P.val(l.value));
    });
    N.forEach(function (s, i) { var g = P.g.append("g"); dot(g, x(i), y, 5 + 7 * Math.sqrt(deg[i] / most), "#e3edf6"); if (turn) P.text(0, 0, s, {g: g, a: "end", max: 100}).attr("transform", "translate(" + (x(i) + 4) + "," + (y + 20) + ") rotate(-40)"); else P.text(x(i), y + 24, s, {g: g, a: "middle"}); P.on(g, i, s, P.val(deg[i])); });
  });

  shape("tile_map", function (P) {
    var it = P.spec.tiles, v = it.map(function (t) { return t.value; }), lo = d3.min(v), hi = d3.max(v), both = lo < 0 && hi > 0, far = Math.max(-lo, hi), c0 = d3.min(it, function (t) { return t.col; }), r0 = d3.min(it, function (t) { return t.row; }), cols = d3.max(it, function (t) { return t.col; }) - c0 + 1, rows = d3.max(it, function (t) { return t.row; }) - r0 + 1, ramp = both ? K.DIV : ["#0b3342", "#056584", "#269bc5", "#88c8e4", "#d9ecfc"];
    P.ramp(ramp, AV.short(both ? -far : lo), AV.short(both ? far : hi) + P.unit);
    var H = P.bottom - P.top, s = Math.min(P.w / cols, H / rows, 92), x0 = (P.w - s * cols) / 2, y0 = P.top + (H - s * rows) / 2;
    it.forEach(function (t, i) {
      var g = P.g.append("g"), x = x0 + (t.col - c0) * s, y = y0 + (t.row - r0) * s, c = K.along(ramp, both ? (t.value + far) / (2 * far) : hi > lo ? (t.value - lo) / (hi - lo) : 0.5), ink = K.inkOn(c); box(g, x + 1.5, y + 1.5, s - 3, s - 3, c, 5);
      P.text(x + s / 2, y + s / 2 - (s > 40 ? 8 : 0), t.label, {g: g, a: "middle", bold: 1, size: Math.min(14, s * 0.36), fill: ink}); if (s > 40) P.text(x + s / 2, y + s / 2 + 9, AV.short(t.value), {g: g, a: "middle", size: 11.5, fill: ink, max: s - 6}); P.on(g, i, t.name, P.val(t.value));
    });
  });
})();
