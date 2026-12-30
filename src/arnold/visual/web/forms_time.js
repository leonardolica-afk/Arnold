/* Hand-drawn chart types about time, spread and relation: streams, ranks, prices, plans, swarms, curves, clouds. See forms.js. */
(function () {
  "use strict";
  var AV = window.AV, K = AV.chartKit, D = AV.draw, line = D.line, dot = D.dot, box = D.box, shape = AV.shape, plane = AV.plane, span = AV.spanOf;
  var INK = "#c9d6e2", LAB = "#9fadbb", SURFACE = "#080b0f";
  function names(P) { return P.series.map(function (s) { return s.name; }); }
  function hues(P) { return P.series.map(function (_, i) { return P.hue(i); }); }
  function told(P, s) { var m = P.cats.length, pick = m <= 8 ? d3.range(m) : [0, Math.floor(m / 2), m - 1]; return pick.map(function (i) { return P.cats[i] + ": " + P.val(s.values[i]); }); }
  /* Moments along the bottom, joined marks between them (points, not bands). */
  function moments(P, l, r) {
    var n = P.cats.length, x = d3.scalePoint().domain(d3.range(n)).range([l, r]), wide = d3.max(P.cats, function (c) { return AV.textWidth(c, 11.5); }) + 12, every = Math.max(1, Math.ceil(wide / (n > 1 ? x.step() : 999)));
    P.cats.forEach(function (c, i) { if (i % every === 0 && (i === n - 1 || x(n - 1) - x(i) > wide || n === 1)) P.text(x(i), P.bottom - 9, c, {a: "middle", size: 11.5, fill: LAB, keep: 1}); else if (i === n - 1) P.text(x(i), P.bottom - 9, c, {a: "middle", size: 11.5, fill: LAB, keep: 1}); });
    return x;
  }
  function apart(ys, lo, hi, gap) { var o = ys.map(function (y, i) { return {i: i, y: y}; }).sort(function (a, b) { return a.y - b.y; }), k; o[0].y = Math.max(lo, o[0].y); for (k = 1; k < o.length; k++) o[k].y = Math.max(o[k].y, o[k - 1].y + gap); var over = o[o.length - 1].y - hi; if (over > 0) for (k = o.length - 1; k >= 0; k--) o[k].y = Math.min(o[k].y, hi - gap * (o.length - 1 - k)); var out = []; o.forEach(function (q) { out[q.i] = q.y; }); return out; }

  shape("stream", function (P) {
    P.legend(names(P), hues(P));
    var x = moments(P, 16, P.w - 16), rows = P.cats.map(function (_, i) { var o = {}; P.series.forEach(function (s, j) { o[j] = s.values[i]; }); return o; }), st = d3.stack().keys(d3.range(P.series.length)).offset(d3.stackOffsetWiggle).order(d3.stackOrderInsideOut)(rows), e = [d3.min(st, function (s) { return d3.min(s, function (q) { return q[0]; }); }), d3.max(st, function (s) { return d3.max(s, function (q) { return q[1]; }); })], y = d3.scaleLinear().domain(e).range([P.bottom - 26, P.top + 4]);
    var area = d3.area().x(function (_, i) { return x(i); }).y0(function (q) { return y(q[0]); }).y1(function (q) { return y(q[1]); }).curve(d3.curveCatmullRom.alpha(0.5));
    P.cats.forEach(function (_, i) { line(P.g, x(i), P.top, x(i), P.bottom - 20, "#141b22"); });
    st.forEach(function (s) {
      var j = s.key, g = P.g.append("g"), at = d3.maxIndex(s, function (q, i) { return i > 0 && i < s.length - 1 ? q[1] - q[0] : -1; }), q = s[at], h = y(q[0]) - y(q[1]);
      g.append("path").attr("d", area(s)).attr("fill", P.hue(j)).attr("fill-opacity", 0.88).attr("stroke", SURFACE).attr("stroke-width", 1.5);
      if (h > 22) P.text(x(at), (y(q[0]) + y(q[1])) / 2, P.series[j].name, {g: g, a: "middle", bold: 1, size: 12.5, fill: K.inkOn(P.hue(j)), max: 120}); P.on(g, j, P.series[j].name, told(P, P.series[j]));
    });
  });

  /* The place of every series at every moment: the figures are ranks already, or the largest is first. */
  AV.ranksOf = function (series) {
    var n = series.length, m = series[0].values.length, are = d3.range(m).every(function (i) { return series.map(function (s) { return s.values[i]; }).sort(d3.ascending).every(function (v, k) { return v === k + 1; }); });
    return {given: are, of: series.map(function (s, j) { return s.values.map(function (v, i) { return are ? v : 1 + series.filter(function (o, k) { return o.values[i] > v || o.values[i] === v && k < j; }).length; }); }), n: n};
  };
  shape("bump", function (P) {
    var R = AV.ranksOf(P.series), side = Math.min(P.w * 0.24, d3.max(P.series, function (s) { return AV.textWidth(s.name, 12.5); }) + 24), x = moments(P, side, P.w - side), y = d3.scalePoint().domain(d3.range(1, R.n + 1)).range([P.top + 18, P.bottom - 36]), r = Math.min(13, (R.n > 1 ? y.step() : 40) * 0.38, (P.cats.length > 1 ? x.step() : 40) * 0.34), m = P.cats.length;
    P.series.forEach(function (s, j) {
      var g = P.g.append("g"), k = R.of[j]; g.append("path").attr("d", d3.line().x(function (_, i) { return x(i); }).y(function (v) { return y(v); }).curve(d3.curveBumpX)(k)).attr("fill", "none").attr("stroke", P.hue(j)).attr("stroke-width", Math.max(2.5, r * 0.4)).attr("stroke-linecap", "round");
      k.forEach(function (v, i) { dot(g, x(i), y(v), r, P.hue(j)); if (r > 8) P.text(x(i), y(v), String(v), {g: g, a: "middle", bold: 1, size: 11.5, fill: K.inkOn(P.hue(j))}); });
      P.text(side - r - 8, y(k[0]), s.name, {g: g, a: "end", size: 12.5, max: side - r - 10}); P.text(P.w - side + r + 8, y(k[m - 1]), s.name, {g: g, size: 12.5, bold: 1, max: side - r - 10});
      P.on(g, j, s.name, P.cats.map(function (c, i) { return c + ": " + P.tr("place ~lugar ") + k[i] + (R.given ? "" : " · " + P.val(s.values[i])); }).slice(0, 10));
    });
  });
  shape("bump_area", function (P) {
    var side = Math.min(P.w * 0.24, d3.max(P.series, function (s) { return AV.textWidth(s.name, 12.5); }) + 18), x = moments(P, 12, P.w - side), n = P.series.length, gap = 5, H = P.bottom - 28 - P.top, m = P.cats.length, tot = d3.max(P.cats, function (_, i) { return d3.sum(P.series, function (s) { return s.values[i]; }); }), k = (H - gap * (n - 1)) / tot, band = P.series.map(function () { return []; });
    P.cats.forEach(function (_, i) { var order = d3.range(n).sort(function (a, b) { return P.series[b].values[i] - P.series[a].values[i] || a - b; }), h = d3.sum(P.series, function (s) { return s.values[i]; }) * k + gap * (n - 1), at = P.top + (H - h) / 2; order.forEach(function (j) { var z = P.series[j].values[i] * k; band[j].push([x(i), at, at + z]); at += z + gap; }); });
    var area = d3.area().x(function (q) { return q[0]; }).y0(function (q) { return q[1]; }).y1(function (q) { return q[2]; }).curve(d3.curveBumpX), lab = apart(band.map(function (b) { return (b[m - 1][1] + b[m - 1][2]) / 2; }), P.top + 6, P.bottom - 24, 15);
    band.forEach(function (b, j) { var g = P.g.append("g"); g.append("path").attr("d", area(b)).attr("fill", P.hue(j)).attr("fill-opacity", 0.85); P.text(P.w - side + 9, lab[j], P.series[j].name, {g: g, size: 12.5, max: side - 12}); P.on(g, j, P.series[j].name, told(P, P.series[j])); });
  });

  function prices(P, candles) {
    var o = P.series[0].values, hi = P.series[1].values, lo = P.series[2].values, c = P.series[3].values;
    P.legend([P.tr("Closed higher~Fechou em alta"), P.tr("Closed lower~Fechou em baixa")], [P.hue(0), P.hue(1)]);
    var q = plane(P, {x: {cats: P.cats, gap: 0.35}, y: span([lo, hi]), yname: P.spec.unit || P.spec.y_label});
    P.cats.forEach(function (d, i) {
      var g = P.g.append("g"), b = Math.min(q.x.bandwidth(), 22), x = q.x(i) + q.x.bandwidth() / 2, up = c[i] >= o[i], col = P.hue(up ? 0 : 1); line(g, x, q.y(hi[i]), x, q.y(lo[i]), col, candles ? 1.5 : 2);
      if (candles) box(g, x - b / 2, q.y(Math.max(o[i], c[i])), b, Math.max(1.5, Math.abs(q.y(o[i]) - q.y(c[i]))), up ? SURFACE : col, 2).attr("stroke", col).attr("stroke-width", 1.75);
      else { line(g, x - b / 2, q.y(o[i]), x, q.y(o[i]), col, 2); line(g, x, q.y(c[i]), x + b / 2, q.y(c[i]), col, 2); }
      box(g, q.x(i), q.t, q.x.bandwidth(), q.b - q.t, "transparent"); P.on(g, i, d, D.toldCat(P, i));
    });
  }
  shape("candlestick", function (P) { prices(P, true); });
  shape("ohlc", function (P) { prices(P, false); });

  /* When a task starts or ends, on one line: dates in milliseconds, hours, or plain numbers (as charts.moment). */
  AV.moment = function (text, scale, end) {
    if (scale === "clock") { var t = text.split(":"); return +t[0] + t[1] / 60; }
    if (scale === "number") return +text;
    var p = text.split("-").map(Number); if (!end) return Date.UTC(p[0], (p[1] || 1) - 1, p[2] || 1);
    return p.length > 2 ? Date.UTC(p[0], p[1] - 1, p[2] + 1) : p.length > 1 ? Date.UTC(p[0], p[1], 1) : Date.UTC(p[0] + 1, 0, 1);
  };
  shape("gantt", function (P) {
    var it = P.spec.tasks, every = d3.merge(it.map(function (t) { return [t.start, t.end]; })), scale = every.every(function (s) { return /^\d{1,2}:\d{2}$/.test(s.trim()); }) ? "clock" : every.every(function (s) { return /^[12]\d{3}(-\d{1,2}(-\d{1,2})?)?$/.test(s.trim()); }) ? "date" : "number";
    var groups = []; it.forEach(function (t) { if (t.group && groups.indexOf(t.group) < 0) groups.push(t.group); });
    if (groups.length > 1) P.legend(groups, groups.map(function (_, i) { return P.hue(i); }));
    var a = it.map(function (t) { return AV.moment(t.start.trim(), scale); }), b = it.map(function (t) { return AV.moment(t.end.trim(), scale, true); }), left = Math.min(P.w * 0.34, d3.max(it, function (t) { return AV.textWidth(t.label, 12.5); }) + 18), t0 = P.top + 22, row = Math.min(46, (P.bottom - t0 - 4) / it.length), low = t0 + row * it.length;
    var x = (scale === "date" ? d3.scaleUtc() : d3.scaleLinear()).domain([d3.min(a), d3.max(b)]).range([left, P.w - 14]), tk = x.ticks(Math.max(2, Math.floor((P.w - left) / 90)));
    var pt = P.lang === "pt" ? "jan fev mar abr mai jun jul ago set out nov dez".split(" ") : "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" "), long = d3.max(b) - d3.min(a) > 3 * 366 * 864e5, days = d3.max(b) - d3.min(a) < 100 * 864e5;
    function said(v) { if (scale === "clock") return Math.floor(v) + ":" + ("0" + Math.round(v % 1 * 60)).slice(-2); if (scale === "number") return AV.fmt(v); var d = new Date(+v); return long ? String(d.getUTCFullYear()) : days ? d.getUTCDate() + " " + pt[d.getUTCMonth()] : pt[d.getUTCMonth()] + (d.getUTCMonth() ? "" : " " + d.getUTCFullYear()); }
    tk.forEach(function (v) { line(P.g, x(v), t0 - 4, x(v), low, "#1b222a"); P.text(x(v), t0 - 14, said(v), {a: x(v) < left + 20 ? "start" : x(v) > P.w - 34 ? "end" : "middle", size: 11.5, fill: LAB}); });
    it.forEach(function (t, i) {
      var g = P.g.append("g"), y = t0 + row * i, h = Math.min(row * 0.62, 24), c = P.hue(groups.length > 1 ? Math.max(0, groups.indexOf(t.group)) : 0), w = Math.max(4, x(b[i]) - x(a[i])); line(g, left, y + row, P.w - 14, y + row, "#11171d");
      box(g, x(a[i]), y + (row - h) / 2, w, h, c, 5).attr("fill-opacity", t.done == null ? 0.92 : 0.38); if (t.done) box(g, x(a[i]), y + (row - h) / 2, w * t.done / 100, h, c, 5);
      P.text(left - 10, y + row / 2, t.label, {g: g, a: "end", size: 12.5, max: left - 14}); P.on(g, i, t.label, [t.start + (t.end !== t.start ? " – " + t.end : "")].concat(t.group ? [t.group] : [], t.done != null ? [AV.fmt(t.done) + "% " + P.tr("done~feito")] : []));
    });
  });

  // -- spread --------------------------------------------------------------------------------------------------------
  function sampled(P) { return P.spec.samples; }
  function middle(s) { var v = s.values; return [P0(v, 0.25), P0(v, 0.5), P0(v, 0.75)]; } function P0(v, p) { return d3.quantile(v, p); }
  function saidOf(P, s) { return [s.values.length + " " + P.tr("values~valores"), P.tr("median ~mediana ") + P.val(P0(s.values, 0.5)), P.val(d3.min(s.values)) + " – " + P.val(d3.max(s.values))]; }
  function year(v) { return String(Math.round(v)); }
  function rowsOf(P, o) { var S = sampled(P), all = span(S.map(function (s) { return s.values; })), years = !P.spec.unit && all.lo > 999 && all.hi < 2200 && S.every(function (s) { return s.values.every(function (v) { return v % 1 === 0; }); }); return plane(P, Object.assign({y: {cats: S.map(function (s) { return s.name; }), gap: 0.25, bare: S.length < 2}, x: {lo: all.lo, hi: all.hi, fmt: years ? year : null}, xname: P.spec.x_label || P.spec.unit, right: 20}, o || {})); }
  function clouds(P, place) {
    var S = sampled(P), q = rowsOf(P), most = d3.max(S, function (s) { return s.values.length; }), r = AV.clamp(q.y.bandwidth() * 0.09 + 3 - most / 90, 2, 7);
    S.forEach(function (s, i) {
      var g = P.g.append("g"), y = q.y(i) + q.y.bandwidth() / 2, m = q.x(P0(s.values, 0.5)), c = P.hue(S.length > 8 ? 0 : i), h = Math.min(q.y.bandwidth(), 120);
      box(g, q.l, q.y(i), q.r - q.l, q.y.bandwidth(), "transparent"); place(s.values, function (v) { return q.x(v); }, h, r).forEach(function (p) { g.append("circle").attr("cx", p[0]).attr("cy", y + p[1]).attr("r", p[2] || r).attr("fill", c).attr("fill-opacity", 0.72).attr("stroke", SURFACE).attr("stroke-width", 0.75); });
      line(g, m, y - h * 0.42, m, y + h * 0.42, "#f1f4f7", 2); P.on(g, i, s.name, saidOf(P, s));
    });
    P.text(P.w - 8, P.top + 2, P.tr("white line: median~linha branca: mediana"), {a: "end", size: 11.5, fill: "#8f9dab"});
  }
  shape("strip", function (P) { clouds(P, function (v, x) { return v.map(function (t) { return [x(t), 0]; }); }); });
  shape("jitter", function (P) { clouds(P, function (v, x, h) { var rnd = AV.random(7); return v.map(function (t) { return [x(t), (rnd() - 0.5) * h * 0.72]; }); }); });
  /* Each point as near the middle line as its neighbours allow; a crowd too thick for its row gets smaller points. */
  AV.swarm = function (xs, h, r) {
    for (; ; r *= 0.86) {
      var put = [], far = 0;
      xs.map(function (x, i) { return [x, i]; }).sort(function (a, b) { return a[0] - b[0]; }).forEach(function (p) {
        var near = put.filter(function (q) { return p[0] - q[0] < 2 * r; }), tries = [0]; near.forEach(function (q) { var d = Math.sqrt(Math.max(0, 4 * r * r - Math.pow(p[0] - q[0], 2))) + 0.05; tries.push(q[1] + d, q[1] - d); });
        tries.sort(function (a, b) { return Math.abs(a) - Math.abs(b); }); var y = tries.filter(function (t) { return near.every(function (q) { return Math.pow(p[0] - q[0], 2) + Math.pow(t - q[1], 2) >= 4 * r * r - 1e-6; }); })[0] || 0; put.push([p[0], y, r]); far = Math.max(far, Math.abs(y));
      });
      if (far + r <= h / 2 || r < 1.1) return put;
    }
  };
  shape("beeswarm", function (P) { clouds(P, function (v, x, h, r) { return AV.swarm(v.map(x), h, r); }); });
  shape("barcode", function (P) {
    var S = sampled(P), q = rowsOf(P, {noGrid: true}); S.forEach(function (s, i) { var g = P.g.append("g"), h = q.y.bandwidth(); box(g, q.l, q.y(i), q.r - q.l, h, "#0e141a", 4); s.values.forEach(function (v) { line(g, q.x(v), q.y(i) + 3, q.x(v), q.y(i) + h - 3, P.hue(S.length > 8 ? 0 : i), 1.75).attr("stroke-opacity", 0.75); }); P.on(g, i, s.name, saidOf(P, s)); });
  });

  /* A smooth curve of how densely the values lie (Gaussian kernel, Silverman's width). */
  AV.density = function (v, lo, hi, n) {
    var sd = d3.deviation(v) || 1, iqr = (d3.quantile(v, 0.75) - d3.quantile(v, 0.25)) / 1.34 || sd, w = 0.9 * Math.min(sd, iqr) * Math.pow(v.length, -0.2) || 1;
    return d3.range(n + 1).map(function (i) { var x = lo + (hi - lo) * i / n; return [x, d3.sum(v, function (t) { return Math.exp(-0.5 * Math.pow((x - t) / w, 2)); }) / (v.length * w * 2.50663)]; });
  };
  function reach(S) { var a = span(S.map(function (s) { return s.values; })), p = (a.hi - a.lo) * 0.12; return {lo: a.lo >= 0 ? Math.max(0, a.lo - p) : a.lo - p, hi: a.hi + p}; }
  shape("density", function (P) {
    var S = sampled(P); if (S.length > 1) P.legend(S.map(function (s) { return s.name; }), S.map(function (_, i) { return P.hue(i); }));
    var e = reach(S), C = S.map(function (s) { return AV.density(s.values, e.lo, e.hi, 160); }), top = d3.max(C, function (c) { return d3.max(c, function (p) { return p[1]; }); }), q = plane(P, {x: {lo: e.lo, hi: e.hi, exact: 1}, y: {lo: 0, hi: top * 1.05, exact: 1, bare: 1}, xname: P.spec.x_label || P.spec.unit});
    line(P.g, q.l, q.b, q.r, q.b, "#3a4450");
    C.forEach(function (c, i) {
      var g = P.g.append("g"), m = P0(S[i].values, 0.5), d = d3.area().x(function (p) { return q.x(p[0]); }).y0(q.b).y1(function (p) { return q.y(p[1]); }); g.append("path").attr("d", d(c)).attr("fill", P.hue(i)).attr("fill-opacity", 0.2); g.append("path").attr("d", d.lineY1()(c)).attr("fill", "none").attr("stroke", P.hue(i)).attr("stroke-width", 2.25);
      line(g, q.x(m), q.b, q.x(m), q.y(c[d3.minIndex(c, function (p) { return Math.abs(p[0] - m); })][1]), P.hue(i), 1.5).attr("stroke-dasharray", "4 4"); P.on(g, i, S[i].name, saidOf(P, S[i]));
    });
    P.text(q.r, P.top + 4, P.tr("height: how many values lie near · dashed: median~altura: quantos valores há por perto · tracejado: mediana"), {a: "end", size: 11.5, fill: "#8f9dab", max: P.w * 0.8});
  });
  shape("ridgeline", function (P) {
    var S = sampled(P), e = reach(S), q = plane(P, {x: {lo: e.lo, hi: e.hi, exact: 1}, y: {cats: S.map(function (s) { return s.name; }), gap: 0}, xname: P.spec.x_label || P.spec.unit}), step = q.y.step();
    var C = S.map(function (s) { return AV.density(s.values, e.lo, e.hi, 140); }), top = d3.max(C, function (c) { return d3.max(c, function (p) { return p[1]; }); }), tall = Math.min(step * 1.9, step + q.y(0) - P.top + step * 0.2);
    C.forEach(function (c, i) { var g = P.g.append("g"), b = q.y(i) + step * 0.94, col = K.along(["#7dbdf5", "#338ced", "#1f5f98"], S.length > 1 ? i / (S.length - 1) : 0.5), d = d3.area().x(function (p) { return q.x(p[0]); }).y0(b).y1(function (p) { return b - tall * p[1] / top; }); g.append("path").attr("d", d(c)).attr("fill", AV.mix(col, SURFACE, 0.35)).attr("fill-opacity", 0.9); g.append("path").attr("d", d.lineY1()(c)).attr("fill", "none").attr("stroke", "#d9ecfc").attr("stroke-width", 1.5); P.on(g, i, S[i].name, saidOf(P, S[i])); });
  });
  shape("violin", function (P) {
    var S = sampled(P), e = reach(S), q = plane(P, {x: {cats: S.map(function (s) { return s.name; }), gap: 0.12}, y: e, yname: P.spec.y_label || P.spec.unit}), C = S.map(function (s) { var a = d3.extent(s.values), p = (a[1] - a[0]) * 0.1; return AV.density(s.values, Math.max(e.lo, a[0] - p), a[1] + p, 90); }), top = d3.max(C, function (c) { return d3.max(c, function (p) { return p[1]; }); }), half = Math.min(q.x.bandwidth() / 2, 90);
    S.forEach(function (s, i) {
      var g = P.g.append("g"), x = q.x(i) + q.x.bandwidth() / 2, c = P.hue(S.length > 8 ? 0 : i), m = middle(s), d = d3.area().y(function (p) { return q.y(p[0]); }).x0(function (p) { return x - half * p[1] / top; }).x1(function (p) { return x + half * p[1] / top; });
      g.append("path").attr("d", d(C[i])).attr("fill", c).attr("fill-opacity", 0.32).attr("stroke", c).attr("stroke-width", 1.75); box(g, x - 4, q.y(m[2]), 8, q.y(m[0]) - q.y(m[2]), "#e3edf6", 4).attr("fill-opacity", 0.8); dot(g, x, q.y(m[1]), 5.5, "#ffffff").attr("stroke", "#080b0f").attr("stroke-width", 2.5);
      P.on(g, i, s.name, saidOf(P, s).concat(P.tr("half of them between ~metade entre ") + AV.fmt(m[0]) + P.tr(" and ~ e ") + AV.fmt(m[2])));
    });
  });

  shape("horizon", function (P) {
    var bands = 3, all = d3.merge(D.vals(P)), top = d3.max(all, Math.abs) || 1, lo = d3.min(all), base = lo > 0 && lo > top * 0.35 ? d3.mean(all) : 0; if (base) top = d3.max(all, function (v) { return Math.abs(v - base); }) || 1;
    var x = moments(P, 6, P.w - 6), n = P.series.length, H = (P.bottom - 24 - P.top - 20) / n, pos = ["#1d4f7e", "#338ced", "#a9d3fb"], neg = ["#6b3517", "#d96a28", "#fbc7a4"], defs = P.svg.append("defs"), key = Math.random().toString(36).slice(2);
    P.text(6, P.top + 6, P.tr(base ? "Blue: above the mean, orange: below. Lighter: further away.~Azul: acima da média, laranja: abaixo. Mais claro: mais longe." : "Blue: above zero, orange: below. Lighter: further away.~Azul: acima de zero, laranja: abaixo. Mais claro: mais longe."), {size: 11.5, fill: "#8f9dab", max: P.w - (P.menu ? 160 : 12)});
    P.series.forEach(function (s, j) {
      var y = P.top + 20 + H * j, h = Math.min(H - 3, 90), g = P.g.append("g"); defs.append("clipPath").attr("id", "hz" + key + j).append("rect").attr("x", 6).attr("y", y).attr("width", P.w - 12).attr("height", h); box(g, 6, y, P.w - 12, h, "#0c1218", 2); var c = g.append("g").attr("clip-path", "url(#hz" + key + j + ")");
      [1, -1].forEach(function (sign) { for (var b = 0; b < bands; b++) c.append("path").attr("d", d3.area().x(function (_, i) { return x(i); }).y0(y + h).y1(function (v) { return y + h - h * AV.clamp((sign * (v - base) / top) * bands - b, 0, 1); }).curve(d3.curveMonotoneX)(s.values)).attr("fill", (sign > 0 ? pos : neg)[b]); });
      P.text(12, y + Math.min(h / 2, 12), s.name, {g: g, bold: 1, fill: "#f1f4f7", max: P.w * 0.4}).attr("paint-order", "stroke").attr("stroke", "#080b0fcc").attr("stroke-width", 3); P.on(g, j, s.name, told(P, s));
    });
  });
  shape("stripes", function (P) {
    var v = P.series[0].values, n = v.length, mean = d3.mean(v), zero = d3.min(v) < 0 && d3.max(v) > 0 ? 0 : mean, far = d3.max(v, function (t) { return Math.abs(t - zero); }) || 1, ramp = ["#0b3f7a", "#3f86c9", "#a9cdea", "#e9eceb", "#f2b48c", "#d85a2c", "#8c1d12"];
    P.ramp(ramp, AV.fmt(+(zero - far).toPrecision(4)), AV.fmt(+(zero + far).toPrecision(4)) + P.unit); var x = d3.scaleLinear().domain([0, n]).range([4, P.w - 4]), b = P.bottom - 22, wide = d3.max(P.cats, function (c) { return AV.textWidth(c, 11.5); }) + 18, every = Math.ceil(wide / (x(1) - x(0)));
    v.forEach(function (t, i) { var g = P.g.append("g"); g.append("rect").attr("x", x(i)).attr("y", P.top + 2).attr("width", x(1) - x(0) + 0.6).attr("height", b - P.top - 8).attr("fill", K.along(ramp, 0.5 + (t - zero) / far / 2)); P.on(g, i, P.cats[i], [P.val(t), (t >= zero ? "+" : "−") + AV.fmt(+Math.abs(t - zero).toPrecision(3)) + " " + (zero ? P.tr("from the mean~em relação à média") : P.tr("from zero~em relação a zero"))]); if (i % every === 0) P.text((x(i) + x(i + 1)) / 2, b + 6, P.cats[i], {a: "middle", size: 11.5, fill: LAB, keep: 1}); });
  });
  shape("radial_histogram", function (P) {
    var v = P.series[0].values, n = v.length, top = d3.max(v) || 1, H = P.bottom - P.top, R = Math.min(H / 2 - 22, P.w / 2 - 60), hole = R * 0.22, r = d3.scaleRadial().domain([0, top]).range([hole, R]), g0 = P.g.append("g").attr("transform", "translate(" + P.w / 2 + "," + (P.top + H / 2) + ")"), slot = 2 * Math.PI / n;
    r.ticks(3).slice(1).forEach(function (t) { g0.append("circle").attr("r", r(t)).attr("fill", "none").attr("stroke", "#1f2831"); });
    v.forEach(function (t, i) { var g = g0.append("g"), a = i * slot, every = Math.max(1, Math.ceil(n / 24)); g.append("path").attr("d", AV.ringPath(hole, R, a, a + slot)).attr("fill", "transparent"); g.append("path").attr("d", AV.ringPath(hole, Math.max(hole + 0.5, r(t)), a + slot * 0.05, a + slot * 0.95, 3)).attr("fill", P.hue(0)); if (i % every === 0) { var m = a + slot / 2, x = Math.sin(m) * (R + 13); P.text(x, -Math.cos(m) * (R + 13), P.cats[i], {g: g, a: Math.abs(x) < 12 ? "middle" : x > 0 ? "start" : "end", size: 11.5, fill: LAB, max: 76}); } P.on(g, i, P.cats[i], P.val(t)); });
    r.ticks(3).slice(1).forEach(function (t) { P.text(0, -r(t), AV.short(t), {g: g0, a: "middle", size: 10.5, fill: "#e3edf6"}).attr("paint-order", "stroke").attr("stroke", "#080b0fcc").attr("stroke-width", 3); });
  });

  // -- clouds of points ----------------------------------------------------------------------------------------------
  function cloud(P) { var G = P.spec.groups, all = d3.merge(G.map(function (g) { return g.points; })), n = 0; return {G: G, all: all, first: G.map(function (g) { var at = n; n += g.points.length; return at; }), x: {lo: d3.min(all, function (p) { return p.x; }), hi: d3.max(all, function (p) { return p.x; })}, y: {lo: d3.min(all, function (p) { return p.y; }), hi: d3.max(all, function (p) { return p.y; })}}; }
  function axes(P, c, o) { if (c.G.length > 1) P.legend(c.G.map(function (g) { return g.name; }), c.G.map(function (_, i) { return P.hue(i); })); return plane(P, Object.assign({x: c.x, y: c.y, xname: P.spec.x_label, yname: P.spec.y_label}, o || {})); }
  function at(P, p) { return [(P.spec.x_label || "x") + ": " + AV.fmt(p.x), (P.spec.y_label || "y") + ": " + AV.fmt(p.y)]; }
  function id(c, i, j) { var k = c.first[i] + j; return k < 400 ? k : -1; }
  /* Names beside points, each where it covers no other name and no point; one that finds no place is left to the pointer. */
  function label(P, pts, r) {
    var taken = pts.map(function (p) { return [p.x - r, p.y - r, 2 * r, 2 * r]; });
    pts.forEach(function (p) {
      if (!p.t) return; var w = AV.textWidth(p.t, 12) + 4; [[r + 5, 0, "start"], [-r - 5, 0, "end"], [0, -r - 9, "middle"], [0, r + 10, "middle"]].some(function (o) { var x = p.x + o[0], b = [o[2] === "start" ? x : o[2] === "end" ? x - w : x - w / 2, p.y + o[1] - 7, w, 14]; if (b[0] < 0 || b[0] + w > P.w || taken.some(function (q) { return b[0] < q[0] + q[2] && q[0] < b[0] + b[2] && b[1] < q[1] + q[3] && q[1] < b[1] + b[3]; })) return false; taken.push(b); P.text(x, p.y + o[1], p.t, {g: p.g, a: o[2]}); return true; });
    });
  }
  shape("quadrant", function (P) {
    var c = cloud(P), sx = P.spec.x_split, sy = P.spec.y_split; [["x", sx], ["y", sy]].forEach(function (q) { if (q[1] != null) { c[q[0]].lo = Math.min(c[q[0]].lo, q[1]); c[q[0]].hi = Math.max(c[q[0]].hi, q[1]); } });
    var q = axes(P, c, {noGrid: true}); if (sx == null) sx = d3.mean(q.x.domain()); if (sy == null) sy = d3.mean(q.y.domain()); var X = q.x(sx), Y = q.y(sy);
    [[q.l, q.t, X, Y, "#0e1a26"], [X, q.t, q.r, Y, "#11161c"], [q.l, Y, X, q.b, "#11161c"], [X, Y, q.r, q.b, "#0c1014"]].forEach(function (f, k) { box(P.g, f[0] + 1.5, f[1] + 1.5, f[2] - f[0] - 3, f[3] - f[1] - 3, f[4], 6); var name = (P.spec.quadrants || [])[k]; if (name) P.text(f[0] + 13, f[1] + 17, name, {bold: 1, size: 13, fill: "#8fa3b5", max: f[2] - f[0] - 22}); });
    var pts = []; c.G.forEach(function (g, i) { g.points.forEach(function (p, j) { var n = P.g.append("g"); dot(n, q.x(p.x), q.y(p.y), 6.5, P.hue(i)); P.on(n, id(c, i, j), p.label || g.name, at(P, p)); pts.push({x: q.x(p.x), y: q.y(p.y), t: p.label, g: n}); }); }); label(P, pts, 7);
  });
  shape("connected_scatter", function (P) {
    var c = cloud(P), q = axes(P, c), pts = [];
    c.G.forEach(function (g, i) {
      var xy = g.points.map(function (p) { return [q.x(p.x), q.y(p.y)]; }), n = xy.length; P.g.append("path").attr("d", d3.line().curve(d3.curveCatmullRom.alpha(0.5))(xy)).attr("fill", "none").attr("stroke", P.hue(i)).attr("stroke-opacity", 0.6).attr("stroke-width", 2);
      g.points.forEach(function (p, j) { var m = P.g.append("g"), end = j === n - 1; dot(m, xy[j][0], xy[j][1], end ? 7.5 : 5, P.hue(i)); if (!j) m.select("circle").attr("fill", SURFACE).attr("stroke", P.hue(i)).attr("stroke-width", 2.25); P.on(m, id(c, i, j), p.label || g.name, at(P, p)); if (p.label && (n <= 14 || !j || end || j % Math.ceil(n / 9) === 0)) pts.push({x: xy[j][0], y: xy[j][1], t: p.label, g: m}); else pts.push({x: xy[j][0], y: xy[j][1]}); });
    });
    label(P, pts, 6); P.text(P.w - 8, P.top + 2, P.tr("open: first, large: last~vazio: primeiro, grande: último"), {a: "end", size: 11.5, fill: "#8f9dab"});
  });
  shape("hexbin", function (P) {
    var c = cloud(P), low = P.bottom; P.ramp(["#12304a", "#1f5f98", "#3f93dc", "#8cc4f4", "#d9ecfc"], "1", ""); var note = P.g.node().lastChild, q = plane(P, {x: c.x, y: c.y, xname: P.spec.x_label, yname: P.spec.y_label}), r = AV.clamp(Math.sqrt((q.r - q.l) * (q.b - q.t) / Math.max(60, c.all.length * 1.4)), 9, 24), dx = r * Math.sqrt(3), dy = r * 1.5, bins = {}, top = 0;
    c.all.forEach(function (p) { var X = q.x(p.x), Y = q.y(p.y), j = Math.round(Y / dy), i = Math.round(X / dx - (j & 1) / 2), best = null; for (var b = j - 1; b <= j + 1; b++) for (var a = i - 1; a <= i + 1; a++) { var cx = (a + (b & 1) / 2) * dx, cy = b * dy, d = Math.hypot(X - cx, Y - cy); if (!best || d < best.d) best = {d: d, k: a + "," + b, x: cx, y: cy}; } var h = bins[best.k] = bins[best.k] || {x: best.x, y: best.y, n: 0}; h.n++; top = Math.max(top, h.n); });
    var hex = "M" + d3.range(6).map(function (i) { var a = Math.PI / 3 * i; return (Math.sin(a) * (r - 0.8)).toFixed(2) + "," + (-Math.cos(a) * (r - 0.8)).toFixed(2); }).join("L") + "Z"; note.textContent = top + " " + P.tr("points~pontos");
    Object.keys(bins).forEach(function (k) { var h = bins[k]; P.on(P.g.append("path").attr("d", hex).attr("transform", "translate(" + h.x + "," + h.y + ")").attr("fill", K.along(["#12304a", "#1f5f98", "#3f93dc", "#8cc4f4", "#d9ecfc"], top > 1 ? (h.n - 1) / (top - 1) : 0.5)), -1, h.n + " " + P.tr(h.n === 1 ? "point~ponto" : "points~pontos"), [(P.spec.x_label || "x") + " ≈ " + AV.fmt(+q.x.invert(h.x).toPrecision(3)), (P.spec.y_label || "y") + " ≈ " + AV.fmt(+q.y.invert(h.y).toPrecision(3))]); });
  });
  shape("contour", function (P) {
    var c = cloud(P), q = plane(P, {x: c.x, y: c.y, xname: P.spec.x_label, yname: P.spec.y_label}), W = q.r - q.l, H = q.b - q.t, key = "ct" + Math.random().toString(36).slice(2); P.svg.append("clipPath").attr("id", key).append("rect").attr("width", W).attr("height", H);
    var rings = d3.contourDensity().x(function (p) { return q.x(p.x) - q.l; }).y(function (p) { return q.y(p.y) - q.t; }).size([Math.ceil(W), Math.ceil(H)]).bandwidth(Math.max(14, Math.min(W, H) / 12)).thresholds(9)(c.all), g = P.g.append("g").attr("transform", "translate(" + q.l + "," + q.t + ")").attr("clip-path", "url(#" + key + ")"), top = rings.length;
    rings.forEach(function (d, i) { P.on(g.append("path").attr("d", d3.geoPath()(d)).attr("fill", K.along(["#0f2a42", "#1f5f98", "#3f93dc", "#a9d3fb"], top > 1 ? i / (top - 1) : 0.5)).attr("fill-opacity", 0.75).attr("stroke", "#d9ecfc").attr("stroke-opacity", 0.35), -1, P.tr("Level ~Nível ") + (i + 1) + P.tr(" of ~ de ") + top, P.tr("the lighter, the more points lie here~quanto mais claro, mais pontos aqui")); });
    if (c.all.length <= 400) c.G.forEach(function (s, i) { s.points.forEach(function (p, j) { var m = P.g.append("circle").attr("cx", q.x(p.x)).attr("cy", q.y(p.y)).attr("r", 2.2).attr("fill", "#f1f4f7").attr("fill-opacity", 0.7); P.on(m, id(c, i, j), p.label || s.name, at(P, p)); }); });
  });
})();
