/* The hand-drawn chart types (charts.py): a small kit over d3 that they share, and the types that compare things.
 * AV.shape(id, draw) registers one; AV.drawShape(...) puts it on the stage. A drawing gets P: the room it has, the checked
 * data, and helpers for axes, legends, words and marks. Every word is set as text; nothing in a spec is markup or code.
 * A mark says which item it belongs to (P.on), and with that it can be pointed at, picked and dimmed like any other. */
(function () {
  "use strict";
  var AV = window.AV, K = AV.chartKit, INK = "#c9d6e2", LAB = "#9fadbb", HAIR = "#1b222a", SURFACE = "#080b0f", QUIET = "#25303a";
  AV.shapes = Object.create(null);
  AV.shape = function (id, draw) { AV.shapes[id] = draw; };
  var T = K.fitText;

  AV.drawShape = function (host, form, spec, box, pick) {
    var el = AV.el("div", "av-form"), tip = AV.el("div", "av-form-tip");
    host.appendChild(el); host.appendChild(tip); tip.hidden = true;
    var w = box.w, h = box.h, svg = d3.select(el).append("svg").attr("width", w).attr("height", h), n = 0;
    var P = {el: el, svg: svg, g: svg.append("g"), w: w, h: h, compact: box.compact, lang: box.lang, spec: spec, cats: spec.categories || [], series: spec.series || [],
             pick: pick, top: box.menu ? 42 : 10, unit: spec.unit ? " " + spec.unit : "", hue: K.hue, ink: INK, soft: LAB, menu: box.menu};
    P.tr = function (s) { return AV.tr(s, box.lang); };
    P.val = function (v) { return AV.fmt(v) + P.unit; };
    P.cut = T;
    /* This mark belongs to item i; pointing at it says these lines, a click picks it. */
    P.on = function (sel, i, title, lines, always) {
      if (i >= 0) sel.attr("data-i", i).style("cursor", "pointer").on("click", function () { pick(i); });
      if (!always) sel.classed("in", true).style("animation-delay", Math.min(620, n++ * 14) + "ms");
      sel.on("mousemove", function (e) {
        tip.textContent = ""; tip.appendChild(AV.el("b", null, title));
        [].concat(lines == null ? [] : lines).forEach(function (l) { tip.appendChild(AV.el("div", null, l)); });
        tip.hidden = false;
        var r = el.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
        tip.style.left = Math.max(4, x + 16 + tip.offsetWidth > w ? x - tip.offsetWidth - 14 : x + 16) + "px";
        tip.style.top = AV.clamp(y - tip.offsetHeight / 2, 4, Math.max(4, h - tip.offsetHeight - 4)) + "px";
      }).on("mouseleave", function () { tip.hidden = true; });
      return sel;
    };
    P.text = function (x, y, s, o) {
      o = o || {};
      if (o.keep) { var half = AV.textWidth(s, o.size || 12) / 2 + 2; x = AV.clamp(x, half, Math.max(half, w - half)); }       // a label under an axis stays on the figure
      var t = (o.g || P.g).append("text").attr("x", x).attr("y", y).attr("text-anchor", o.a || "start").attr("fill", o.fill || INK).attr("font-size", o.size || 12)
        .attr("font-weight", o.bold ? 600 : null).attr("dominant-baseline", o.mid === false ? null : "central").style("pointer-events", "none").text(o.max ? T(s, o.max, o.size || 12) : s);
      return t;
    };
    P.legend = function (names, colors) {
      var x = 4, y = 16, room = w - (box.menu ? 150 : 8), rows = 1;
      names.forEach(function (name, i) {
        var s = T(name, Math.min(180, room - 24), 12), size = AV.textWidth(s, 12) + 34;
        if (x + size > room && x > 4) { if (rows >= 2) return; rows++; x = 4; y += 18; }
        P.g.append("rect").attr("x", x).attr("y", y - 5.5).attr("width", 11).attr("height", 11).attr("rx", 3).attr("fill", colors[i]);
        P.text(x + 17, y, s, {fill: "#b7c3cf"}); x += size;
      });
      P.top = Math.max(P.top, y + 20);
    };
    /* The key of a colour scale, under the drawing. */
    P.ramp = function (colors, lo, hi) {
      var W = Math.min(190, w * 0.4), id = "ramp" + Math.random().toString(36).slice(2), x = (w - W) / 2, y = h - 14;
      var gr = svg.append("defs").append("linearGradient").attr("id", id);
      colors.forEach(function (c, i) { gr.append("stop").attr("offset", i / (colors.length - 1)).attr("stop-color", c); });
      P.g.append("rect").attr("x", x).attr("y", y - 4).attr("width", W).attr("height", 8).attr("rx", 4).attr("fill", "url(#" + id + ")");
      P.text(x - 8, y, lo, {a: "end", size: 11.5, fill: LAB}); P.text(x + W + 8, y, hi, {size: 11.5, fill: LAB});
      P.h = P.bottom = h - 30;
    };
    P.bottom = h - 6;
    AV.shapes[form](P);
    return {el: el, mark: function (i) {
      svg.classed("has-sel", i >= 0); el.classList.toggle("has-sel", i >= 0);
      el.querySelectorAll("[data-i]").forEach(function (m) { m.classList.toggle("sel", +m.getAttribute("data-i") === i); });
    }, remove: function () { el.remove(); tip.remove(); }};
  };

  /* The room between two axes. x and y: {cats: [...]} for names, or {lo, hi} for figures ({zero: 1}: from zero; {exact: 1}:
     ends stay where they are). Draws hairlines and labels, gives the two scales and the four sides. */
  AV.plane = function (P, o) {
    var g = P.g, q = {t: P.top + (o.yname ? 26 : 6), r: P.w - (o.right || 14)};
    function linear(s) {
      var lo = s.zero ? Math.min(0, s.lo) : s.lo, hi = s.zero ? Math.max(0, s.hi) : s.hi;
      if (lo === hi) { hi = lo + (Math.abs(lo) || 1); if (!s.zero) lo -= (Math.abs(lo) || 1); }
      var z = d3.scaleLinear().domain([lo, hi]);
      return s.exact ? z : (s.zero ? z.nice(5) : z.domain([K.niceLo({min: lo, max: hi}), K.niceHi({min: lo, max: hi})]));
    }
    var ys = o.y.cats ? null : linear(o.y), xs = o.x.cats ? null : linear(o.x), yt, left = 10;
    if (ys) { yt = ys.ticks(P.h < 220 ? 3 : 5); var yf = o.y.fmt || K.ticks(yt); yt.forEach(function (v) { left = Math.max(left, AV.textWidth(yf(v), 11.5) + 12); }); }
    else o.y.cats.forEach(function (c) { left = Math.max(left, Math.min(AV.textWidth(c, 12) + 14, P.w * 0.32)); });
    if (o.y.bare) left = 8;
    q.l = left + (o.left || 0);
    var low = 22 + (o.xname ? 18 : 0), every = 1, turn = false, slot = 0;
    if (o.x.cats) {
      slot = (q.r - q.l) / o.x.cats.length;
      var widest = d3.max(o.x.cats, function (c) { return AV.textWidth(c, 11.5); }) || 0;
      if (widest > slot - 6) {
        if (o.x.cats.length > 14 || K.inOrder(o.x.cats)) every = Math.ceil((widest + 12) / slot);
        else { turn = true; low = Math.min(84, widest * 0.6 + 20) + (o.xname ? 18 : 0); }
      }
    }
    q.b = P.bottom - low;
    q.y = ys ? ys.range([q.b, q.t]) : d3.scaleBand().domain(d3.range(o.y.cats.length)).range([q.t, q.b]).paddingInner(o.y.gap == null ? 0.3 : o.y.gap).paddingOuter(0.12);
    q.x = xs ? xs.range([q.l, q.r]) : d3.scaleBand().domain(d3.range(o.x.cats.length)).range([q.l, q.r]).paddingInner(o.x.gap == null ? 0.3 : o.x.gap).paddingOuter(0.12);
    if (ys && !o.y.bare) yt.forEach(function (v) {
      if (!o.noGrid) g.append("line").attr("x1", q.l).attr("x2", q.r).attr("y1", q.y(v)).attr("y2", q.y(v)).attr("stroke", v === 0 ? "#3a4450" : HAIR);
      P.text(q.l - 8, q.y(v), yf(v), {a: "end", size: 11.5, fill: LAB});
    });
    if (!ys && !o.y.bare) { var step = q.y.step(), skip = Math.ceil(12 / step); o.y.cats.forEach(function (c, i) { if (i % skip === 0) P.text(q.l - 8, q.y(i) + q.y.bandwidth() / 2, c, {a: "end", max: left - 12, fill: "#b7c3cf"}); }); }
    if (xs) {
      var xt = xs.ticks(AV.clamp(Math.floor((q.r - q.l) / 80), 2, 8)), xf = o.x.fmt || K.ticks(xt);
      xt.forEach(function (v) {
        if (!o.noGrid) g.append("line").attr("x1", q.x(v)).attr("x2", q.x(v)).attr("y1", q.t).attr("y2", q.b).attr("stroke", v === 0 ? "#3a4450" : HAIR);
        P.text(q.x(v), q.b + 13, xf(v), {a: "middle", size: 11.5, fill: LAB});
      });
    } else o.x.cats.forEach(function (c, i) {
      if (i % every) return;
      var x = q.x(i) + q.x.bandwidth() / 2;
      if (turn) P.text(0, 0, c, {a: "end", size: 11.5, fill: LAB, max: 92}).attr("transform", "translate(" + (x + 4) + "," + (q.b + 11) + ") rotate(-35)");
      else P.text(x, q.b + 13, c, {a: "middle", size: 11.5, fill: LAB, keep: 1});
    });
    if (o.yname) P.text(4, P.top + 6, o.yname, {size: 11.5, fill: "#8f9dab"});
    if (o.xname) P.text((q.l + q.r) / 2, P.bottom - 7, o.xname, {a: "middle", size: 11.5, fill: "#8f9dab"});
    return q;
  };
  AV.spanOf = function (lists) { var all = d3.merge(lists); return {lo: d3.min(all), hi: d3.max(all)}; };
  AV.ringPath = function (r0, r1, a0, a1, corner) { return d3.arc().innerRadius(r0).outerRadius(r1).startAngle(a0).endAngle(a1).cornerRadius(corner || 0)(); };
  var plane = AV.plane, span = AV.spanOf, shape = AV.shape;
  function vals(P) { return P.series.map(function (s) { return s.values; }); }
  function line(g, x1, y1, x2, y2, c, w) { return g.append("line").attr("x1", x1).attr("y1", y1).attr("x2", x2).attr("y2", y2).attr("stroke", c).attr("stroke-width", w || 1); }
  function dot(g, x, y, r, c) { return g.append("circle").attr("cx", x).attr("cy", y).attr("r", r).attr("fill", c).attr("stroke", SURFACE).attr("stroke-width", 1.5); }
  function box(g, x, y, w, h, c, r) { return g.append("rect").attr("x", x).attr("y", y).attr("width", Math.max(0, w)).attr("height", Math.max(0, h)).attr("rx", Math.min(r == null ? 3 : r, Math.abs(w) / 2, Math.abs(h) / 2)).attr("fill", c); }
  AV.draw = {line: line, dot: dot, box: box, vals: vals};
  function toldCat(P, i) { return P.series.map(function (s) { return (P.series.length > 1 ? s.name + ": " : "") + P.val(s.values[i]); }); }
  AV.draw.toldCat = toldCat;

  // -- one value each ------------------------------------------------------------------------------------------------
  shape("lollipop", function (P) {
    var v = P.series[0].values, s = span([v]), flat = (P.bottom - P.top - 30) / v.length >= 13;
    var q = flat ? plane(P, {y: {cats: P.cats}, x: {lo: s.lo, hi: s.hi, zero: 1}, right: 58, xname: P.spec.unit}) : plane(P, {x: {cats: P.cats}, y: {lo: s.lo, hi: s.hi, zero: 1}, yname: P.spec.y_label || P.spec.unit});
    v.forEach(function (x, i) {
      var g = P.g.append("g"), band = flat ? q.y.bandwidth() : q.x.bandwidth(), r = AV.clamp(band * 0.42, 3, 7), at = (flat ? q.y(i) : q.x(i)) + band / 2, c = P.hue(0);
      if (flat) { line(g, q.x(0), at, q.x(x), at, "#36748d", 2); dot(g, q.x(x), at, r, c); if (band > 8) P.text(q.x(x) + (x < 0 ? -r - 6 : r + 6), at, AV.short(x), {g: g, a: x < 0 ? "end" : "start", size: 11.5}); }
      else { line(g, at, q.y(0), at, q.y(x), "#36748d", 2); dot(g, at, q.y(x), r, c); }
      box(g, flat ? q.l : at - band / 2, flat ? at - band / 2 : q.t, flat ? q.r - q.l : band, flat ? band : q.b - q.t, "transparent");
      P.on(g, i, P.cats[i], P.val(x));
    });
  });

  shape("radial_bar", function (P) {
    var v = P.series[0].values, n = v.length, top = d3.max(v) || 1, R = Math.min((P.bottom - P.top) / 2 - 4, P.w / 2 - 20), hole = R * 0.24, step = (R - hole) / n, cy = (P.top + P.bottom) / 2, cx = P.w / 2;
    var g = P.g.append("g").attr("transform", "translate(" + cx + "," + cy + ")");
    v.forEach(function (x, i) {
      var r1 = R - i * step, r0 = r1 - Math.min(step * 0.72, 26), one = g.append("g"), a = 1.5 * Math.PI * x / top;
      one.append("path").attr("d", AV.ringPath(r0, r1, 0, 1.5 * Math.PI, 4)).attr("fill", "#121a22");
      one.append("path").attr("d", AV.ringPath(r0, r1, 0, Math.max(a, 0.02), 4)).attr("fill", P.hue(0)).attr("fill-opacity", 1 - 0.55 * i / Math.max(1, n));
      if (step > 9) { P.text(-8, -(r0 + r1) / 2, T(P.cats[i], cx - 70, 12) + "  ", {g: one, a: "end", size: 12}).append("tspan").attr("font-weight", 600).attr("fill", "#f1f4f7").text(AV.short(x)); }
      P.on(one, i, P.cats[i], P.val(x));
    });
  });

  /* Icons on a 24 x 24 field, drawn here. */
  var ICONS = {
    person: "M12 2.2a3.6 3.6 0 1 1 0 7.2a3.6 3.6 0 0 1 0-7.2ZM7.6 10.8h8.8a2.2 2.2 0 0 1 2.2 2.2v4.4h-2.4V22H7.8v-4.6H5.4V13a2.2 2.2 0 0 1 2.2-2.2Z",
    house: "M12 2.6L22 11h-2.6v10.4h-5.2v-6H9.8v6H4.6V11H2Z", car: "M6.2 6h11.6l2.4 5.4a2 2 0 0 1 1.4 1.9V18h-2.4a2.4 2.4 0 0 1-4.7 0H9.5a2.4 2.4 0 0 1-4.7 0H2.4v-4.7a2 2 0 0 1 1.4-1.9ZM7.5 8L6.2 11.2h11.6L16.5 8Z",
    tree: "M12 2l5 6.4h-2.4l4 5.2h-3l4 5H13.4V22h-2.8v-3.4H4.4l4-5h-3l4-5.2H7Z", coin: "M12 2.5a9.5 9.5 0 1 1 0 19a9.5 9.5 0 0 1 0-19Zm0 3a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13Zm-1.2 3h2.4v7h-2.4Z",
    drop: "M12 2.2c4 5 6.6 8.4 6.6 12a6.6 6.6 0 0 1-13.2 0c0-3.6 2.6-7 6.6-12Z", heart: "M12 21C5 15.6 2.4 12.2 2.4 8.6A5 5 0 0 1 12 6.4a5 5 0 0 1 9.6 2.2C21.600 12.2 19 15.600 12 21Z",
    star: "M12 2.200l2.900 6.300l6.900.8l-5.100 4.700l1.400 6.800L12 17.400l-6.100 3.400l1.400-6.800L2.200 9.300l6.900-.8Z", book: "M4 3.500h6.200a2 2 0 0 1 1.800 1.200a2 2 0 0 1 1.800-1.200H20v15h-6.200a2 2 0 0 0-1.800 1.500a2 2 0 0 0-1.800-1.500H4Z",
    phone: "M8 2h8a1.800 1.800 0 0 1 1.800 1.800v16.400A1.800 1.800 0 0 1 16 22H8a1.800 1.800 0 0 1-1.800-1.800V3.800A1.800 1.800 0 0 1 8 2Zm.4 3v12h7.200V5Z", bolt: "M13.500 2L4.500 13.500h6L9.500 22l9.500-12.200h-6.300Z",
    cup: "M4 5h13v2h2.500A2.500 2.500 0 0 1 22 9.500v2A3.500 3.500 0 0 1 18.500 15H17a5 5 0 0 1-5 4H9a5 5 0 0 1-5-5Zm13 4v4h1.500a1.500 1.500 0 0 0 1.500-1.500V9Z", leaf: "M20.500 3.500c.8 9.500-3 15-9.500 15c-1.600 0-3-.4-4.200-1.200L4.500 21L3 19.800l2.500-3.600C2 9.500 8.500 3.500 20.500 3.500Z",
    box: "M3 7.500L12 3l9 4.500v9L12 21l-9-4.500Z", dot: "M12 4a8 8 0 1 1 0 16a8 8 0 0 1 0-16Z"};
  AV.pictos = ICONS;

  shape("pictogram", function (P) {
    var it = P.spec.items, top = d3.max(it, function (x) { return x.value; }) || 1, left = Math.min(P.w * 0.3, d3.max(it, function (x) { return AV.textWidth(x.label, 12.5); }) + 16);
    var room = P.w - left - 70, H = P.bottom - P.top - 26, row = Math.min(64, H / it.length), most = Math.max(5, Math.min(20, Math.floor(room / Math.min(row, 44)))), per = top / most;
    var ten = Math.pow(10, Math.floor(Math.log10(per))), lead = per / ten;      // one icon stands for 1, 2 or 5 times a power of ten
    per = ten * (lead <= 1 ? 1 : lead <= 2 ? 2 : lead <= 5 ? 5 : 10);
    if (per < 1 && it.every(function (x) { return x.value % 1 === 0; })) per = 1;
    var cell = Math.min(room / Math.max(1, Math.ceil(top / per)), row * 0.86, 46), y0 = P.top + Math.max(0, (H - row * it.length) / 2), path = ICONS[P.spec.icon] || ICONS.dot;
    it.forEach(function (x, i) {
      var g = P.g.append("g"), y = y0 + row * i, count = x.value / per;
      P.text(left - 10, y + row / 2, x.label, {g: g, a: "end", size: 12.5, max: left - 12});
      for (var k = 0; k < Math.ceil(count - 0.02); k++) {
        var part = Math.min(1, count - k), at = "translate(" + (left + k * cell + 1) + "," + (y + (row - cell) / 2 + 1) + ") scale(" + (cell - 3) / 24 + ")";
        if (part < 0.98) { var id = "cut" + i + Math.random().toString(36).slice(2); P.svg.append("clipPath").attr("id", id).append("rect").attr("width", 24 * part).attr("height", 24);
          g.append("path").attr("d", path).attr("transform", at).attr("fill", QUIET).attr("fill-rule", "evenodd"); g.append("g").attr("transform", at).append("path").attr("d", path).attr("fill", P.hue(0)).attr("fill-rule", "evenodd").attr("clip-path", "url(#" + id + ")"); }
        else g.append("path").attr("d", path).attr("transform", at).attr("fill", P.hue(0)).attr("fill-rule", "evenodd");
      }
      P.text(left + Math.ceil(count - 0.02) * cell + 8, y + row / 2, AV.short(x.value), {g: g, bold: 1, fill: "#f1f4f7", size: 13});
      P.on(g, i, x.label, P.val(x.value));
    });
    P.text(left, P.bottom - 8, P.tr("One icon stands for ~Cada ícone representa ") + P.val(per), {size: 12, fill: LAB});
  });

  shape("proportional", function (P) {
    var it = P.spec.items.map(function (x, i) { return {x: x, i: i}; }).sort(function (a, b) { return b.x.value - a.x.value; }), top = it[0].x.value || 1, H = P.bottom - P.top, best = null;
    [1, 2, 3].forEach(function (rows) {
      if (rows > it.length) return;
      var lo = 4, hi = Math.min(P.w, H) / 2, plan = null;
      for (var k = 0; k < 24; k++) {
        var R = (lo + hi) / 2, lines = [], cur = [], x = 0;
        it.forEach(function (d) { var r = Math.max(1.5, R * Math.sqrt(d.x.value / top)), slot = Math.max(2 * r, 74) + 10; if (x + slot > P.w && cur.length) { lines.push(cur); cur = []; x = 0; } cur.push({d: d, r: r, slot: slot}); x += slot; });
        lines.push(cur);
        var need = d3.sum(lines, function (l) { return 2 * l[0].r + 44; });
        if (lines.length <= rows && need <= H && lines.every(function (l) { return d3.sum(l, function (c) { return c.slot; }) <= P.w + 1; })) { lo = R; plan = {R: R, lines: lines, need: need}; } else hi = R;
      }
      if (plan && (!best || plan.R > best.R)) best = plan;
    });
    if (!best) return;
    var y = P.top + (H - best.need) / 2;
    best.lines.forEach(function (l) {
      var x = (P.w - d3.sum(l, function (c) { return c.slot; })) / 2, base = y + 2 * l[0].r;
      l.forEach(function (c) {
        var g = P.g.append("g"), cx = x + c.slot / 2;
        g.append("circle").attr("cx", cx).attr("cy", base - c.r).attr("r", c.r).attr("fill", P.hue(0)).attr("fill-opacity", 0.85);
        P.text(cx, base + 13, c.d.x.label, {g: g, a: "middle", max: c.slot - 4, size: 12.5}); P.text(cx, base + 29, AV.short(c.d.x.value) + P.unit, {g: g, a: "middle", bold: 1, fill: "#f1f4f7", max: c.slot});
        P.on(g, c.d.i, c.d.x.label, P.val(c.d.x.value)); x += c.slot;
      });
      y = base + 44;
    });
  });

  // -- several values each -------------------------------------------------------------------------------------------
  shape("dot_plot", function (P) {
    if (P.series.length > 1) P.legend(P.series.map(function (s) { return s.name; }), P.series.map(function (_, i) { return P.hue(i); }));
    var s = span(vals(P)), q = plane(P, {y: {cats: P.cats, gap: 0.2}, x: s, xname: P.spec.unit, right: 20});
    P.cats.forEach(function (c, i) {
      var g = P.g.append("g"), y = q.y(i) + q.y.bandwidth() / 2, mine = P.series.map(function (x) { return x.values[i]; }), r = AV.clamp(q.y.bandwidth() * 0.36, 3.5, 7);
      line(g, q.l, y, q.r, y, "#1d262f"); line(g, q.x(d3.min(mine)), y, q.x(d3.max(mine)), y, "#3d4a57", 2);
      mine.forEach(function (v, j) { dot(g, q.x(v), y, r, P.hue(j)); });
      box(g, q.l, q.y(i), q.r - q.l, q.y.bandwidth(), "transparent"); P.on(g, i, c, toldCat(P, i));
    });
  });

  shape("range", function (P) {
    var lo = P.series[0].values, hi = P.series[1].values, mid = P.series[2] && P.series[2].values, s = span(vals(P)), up = K.inOrder(P.cats) && P.w > 420;
    P.legend([P.series[0].name + " – " + P.series[1].name].concat(mid ? [P.series[2].name] : []), [P.hue(0), "#f1f4f7"]);
    var q = up ? plane(P, {x: {cats: P.cats, gap: 0.45}, y: s, yname: P.spec.unit}) : plane(P, {y: {cats: P.cats, gap: 0.4}, x: s, xname: P.spec.unit, right: 40, left: 20});
    P.cats.forEach(function (c, i) {
      var g = P.g.append("g"), b = up ? q.x.bandwidth() : q.y.bandwidth(), t = Math.min(b, 18), at = (up ? q.x(i) : q.y(i)) + b / 2;
      if (up) { box(g, at - t / 2, q.y(hi[i]), t, Math.max(3, q.y(lo[i]) - q.y(hi[i])), P.hue(0), 9); if (b > 26) { P.text(at, q.y(hi[i]) - 9, AV.short(hi[i]), {g: g, a: "middle", size: 11}); P.text(at, q.y(lo[i]) + 10, AV.short(lo[i]), {g: g, a: "middle", size: 11, fill: LAB}); } if (mid) line(g, at - t / 2 - 3, q.y(mid[i]), at + t / 2 + 3, q.y(mid[i]), "#f1f4f7", 2.5); }
      else { box(g, q.x(lo[i]), at - t / 2, Math.max(3, q.x(hi[i]) - q.x(lo[i])), t, P.hue(0), 9); if (b > 11) { P.text(q.x(lo[i]) - 6, at, AV.short(lo[i]), {g: g, a: "end", size: 11, fill: LAB}); P.text(q.x(hi[i]) + 6, at, AV.short(hi[i]), {g: g, size: 11}); } if (mid) line(g, q.x(mid[i]), at - t / 2 - 3, q.x(mid[i]), at + t / 2 + 3, "#f1f4f7", 2.5); }
      P.on(g, i, c, toldCat(P, i));
    });
  });

  shape("bullet", function (P) {
    var m = P.spec.measures, tops = m.map(function (x) { return Math.max(x.value, x.target || 0, d3.max(x.ranges || [0])); }), own = d3.max(tops) / (d3.min(tops) || 1) >= 8, left = Math.min(P.w * 0.32, d3.max(m, function (x) { return AV.textWidth(x.label, 12.5); }) + 18);
    P.legend([P.tr("Actual~Realizado"), P.tr("Target~Meta")], [P.hue(0), "#f1f4f7"]);
    var H = P.bottom - P.top - (own ? 0 : 22), row = Math.min(92, H / m.length), y0 = P.top + (H - row * m.length) / 2, right = P.w - 78, greys = ["#33424f", "#25313c", "#19222b", "#121920"];
    m.forEach(function (x, i) {
      var g = P.g.append("g"), s = d3.scaleLinear().domain([0, (own ? tops[i] : d3.max(tops)) * 1.02]).range([left, right]), h = Math.min(row * 0.56, 40), y = y0 + row * i + (row - h) / 2 - (own ? 6 : 0), r = (x.ranges || [s.domain()[1]]).slice();
      r.slice().reverse().forEach(function (v, k) { box(g, left, y, s(v) - left, h, greys[Math.min(3, r.length - 1 - k)], 3); });
      box(g, left, y + h * 0.33, s(x.value) - left, h * 0.34, P.hue(0), 3);
      if (x.target != null) box(g, s(x.target) - 1.75, y + h * 0.14, 3.5, h * 0.72, "#f1f4f7", 1);
      P.text(left - 10, y + h / 2, x.label, {g: g, a: "end", size: 12.5, max: left - 14}); P.text(right + 8, y + h / 2, AV.short(x.value), {g: g, bold: 1, size: 13, fill: "#f1f4f7"});
      if (own && row > 40) s.ticks(4).forEach(function (v) { P.text(s(v), y + h + 9, AV.short(v), {g: g, a: "middle", size: 10.5, fill: "#7f8c99"}); });
      P.on(g, i, x.label, [P.tr("Actual~Realizado") + ": " + P.val(x.value)].concat(x.target != null ? [P.tr("Target~Meta") + ": " + P.val(x.target)].concat(x.target ? [AV.fmt(100 * x.value / x.target, 0) + "% " + P.tr("of the target~da meta")] : []) : []));
    });
    if (!own) { var all = d3.scaleLinear().domain([0, d3.max(tops) * 1.02]).range([left, right]), tk = all.ticks(6), f = K.ticks(tk); tk.forEach(function (v) { P.text(all(v), y0 + row * m.length + 8, f(v), {a: "middle", size: 11.5, fill: LAB}); }); }
  });

  shape("slope", function (P) {
    var a = P.series[0].values, b = P.series[1].values, s = span([a, b]), y = d3.scaleLinear().domain(s.lo === s.hi ? [s.lo - 1, s.hi + 1] : [s.lo, s.hi]).range([P.bottom - 14, P.top + 44]);
    var side = Math.min(P.w * 0.3, d3.max(P.cats, function (c) { return AV.textWidth(c, 12); }) + 70), x0 = side, x1 = P.w - side;
    P.legend([P.tr("Rose~Subiu"), P.tr("Fell~Caiu")], [P.hue(0), P.hue(1)]);
    [x0, x1].forEach(function (x, k) { line(P.g, x, P.top + 34, x, P.bottom - 6, "#2a333d"); P.text(x, P.top + 20, P.series[k].name, {a: "middle", bold: 1, size: 13, fill: "#e3edf6"}); });
    function spread(v) {                                     // labels pushed apart, in order
      var at = v.map(function (t, i) { return {i: i, y: y(t)}; }).sort(function (p, q) { return p.y - q.y; }), out = [], k;
      for (k = 1; k < at.length; k++) at[k].y = Math.max(at[k].y, at[k - 1].y + 14);
      var over = at.length ? at[at.length - 1].y - (P.bottom - 8) : 0;
      if (over > 0) { at[at.length - 1].y -= over; for (k = at.length - 2; k >= 0; k--) at[k].y = Math.min(at[k].y, at[k + 1].y - 14); }
      at.forEach(function (p) { out[p.i] = p.y; }); return out;
    }
    var la = spread(a), lb = spread(b), names = P.cats.length <= (P.bottom - P.top - 40) / 14;
    P.cats.forEach(function (c, i) {
      var g = P.g.append("g"), color = b[i] > a[i] ? P.hue(0) : b[i] < a[i] ? P.hue(1) : "#8694a2";
      line(g, x0, y(a[i]), x1, y(b[i]), color, 2.25).attr("stroke-linecap", "round"); line(g, x0, y(a[i]), x1, y(b[i]), "transparent", 14); dot(g, x0, y(a[i]), 5, color); dot(g, x1, y(b[i]), 5, color);
      if (names) { P.text(x0 - 12, la[i], T(c, side - 62, 12) + "  " + AV.short(a[i]), {g: g, a: "end"}); P.text(x1 + 12, lb[i], AV.short(b[i]) + "  " + T(c, side - 62, 12), {g: g}); }
      P.on(g, i, c, [P.series[0].name + ": " + P.val(a[i]), P.series[1].name + ": " + P.val(b[i]), (b[i] >= a[i] ? "+" : "") + P.val(b[i] - a[i])]);
    });
  });

  shape("parallel", function (P) {
    P.legend(P.series.map(function (s) { return s.name; }), P.series.map(function (_, i) { return P.hue(i); }));
    var n = P.cats.length, t = P.top + 38, b = P.bottom - 22, x = d3.scalePoint().domain(d3.range(n)).range([P.w * 0.08 + 8, P.w * 0.92 - 8]), slot = x.step();
    var ys = P.cats.map(function (_, i) { var v = P.series.map(function (s) { return s.values[i]; }), lo = d3.min(v), hi = d3.max(v); if (lo === hi) { lo -= 1; hi += 1; } return d3.scaleLinear().domain([lo, hi]).range([b, t]); });
    P.cats.forEach(function (c, i) {
      line(P.g, x(i), t, x(i), b, "#3a4450"); P.text(x(i), t - 30, c, {a: "middle", max: slot - 8, size: 12, bold: 1}); var v = P.series.map(function (s) { return s.values[i]; });
      P.text(x(i), t - 14, AV.short(d3.max(v)), {a: "middle", size: 11, fill: LAB}); P.text(x(i), b + 14, AV.short(d3.min(v)), {a: "middle", size: 11, fill: LAB});
    });
    P.series.forEach(function (s, j) {
      var g = P.g.append("g"), d = d3.line()(s.values.map(function (v, i) { return [x(i), ys[i](v)]; }));
      g.append("path").attr("d", d).attr("fill", "none").attr("stroke", "transparent").attr("stroke-width", 14); g.append("path").attr("d", d).attr("fill", "none").attr("stroke", P.hue(j)).attr("stroke-width", 2.25);
      s.values.forEach(function (v, i) { dot(g, x(i), ys[i](v), 4.5, P.hue(j)); }); P.on(g, j, s.name, P.cats.map(function (c, i) { return c + ": " + AV.fmt(s.values[i]); }));
    });
  });

  shape("small_multiples", function (P) {
    var n = P.series.length, H = P.bottom - P.top, best = {s: 0}, k;
    for (k = 1; k <= n; k++) { var rows = Math.ceil(n / k), cw = P.w / k, ch = H / rows, score = Math.min(cw / 1.7, ch); if (score > best.s) best = {s: score, k: k, w: cw, h: ch}; }
    var s = span(vals(P)), run = K.inOrder(P.cats), zero = !run || s.lo >= 0 && s.lo < s.hi * 0.4, m = P.cats.length;
    P.series.forEach(function (ser, j) {
      var g = P.g.append("g").attr("transform", "translate(" + (j % best.k) * best.w + "," + (P.top + Math.floor(j / best.k) * best.h) + ")"), l = 40, r = best.w - 14, t = 28, b = best.h - 22, y = d3.scaleLinear().domain([zero ? Math.min(0, s.lo) : s.lo, s.hi]).nice(4).range([b, t]);
      var x = run ? d3.scaleLinear().domain([0, m - 1]).range([l, r]) : d3.scaleBand().domain(d3.range(m)).range([l, r]).padding(0.25), d = y.domain(), f = K.ticks(d);
      [d[0], d[1]].forEach(function (v) { line(g, l, y(v), r, y(v), HAIR); P.text(l - 6, y(v), f(v), {g: g, a: "end", size: 10.5, fill: "#7f8c99"}); });
      if (run) {
        var path = d3.line().x(function (_, i) { return x(i); }).y(function (v) { return y(v); });
        P.series.forEach(function (o, i) { if (i !== j) g.append("path").attr("d", path(o.values)).attr("fill", "none").attr("stroke", "#24303b").attr("stroke-width", 1); });
        g.append("path").attr("d", path(ser.values)).attr("fill", "none").attr("stroke", P.hue(0)).attr("stroke-width", 2.25).attr("stroke-linejoin", "round"); dot(g, x(m - 1), y(ser.values[m - 1]), 4, P.hue(0));
      } else ser.values.forEach(function (v, i) { box(g, x(i), y(Math.max(0, v)), x.bandwidth(), Math.abs(y(v) - y(0)), P.hue(0), 2); });
      if (run || m <= 2) { P.text(l, best.h - 9, P.cats[0], {g: g, size: 10.5, fill: "#7f8c99", max: (r - l) / 2 - 4}); P.text(r, best.h - 9, P.cats[m - 1], {g: g, a: "end", size: 10.5, fill: "#7f8c99", max: (r - l) / 2 - 4}); }
      else P.cats.forEach(function (c, i) { P.text(x(i) + x.bandwidth() / 2, best.h - 9, c, {g: g, a: "middle", size: 10.5, fill: "#7f8c99", max: x.step() - 3}); });
      P.text(l, 14, ser.name, {g: g, bold: 1, size: 12.5, max: r - l - 50}); if (run) P.text(r, 14, AV.short(ser.values[m - 1]), {g: g, a: "end", size: 12, fill: LAB});
      box(g, 0, 0, best.w, best.h, "transparent"); P.on(g, j, ser.name, m <= 8 ? P.cats.map(function (c, i) { return c + ": " + P.val(ser.values[i]); }) : [P.cats[0] + ": " + P.val(ser.values[0]), P.cats[m - 1] + ": " + P.val(ser.values[m - 1])]);
    });
  });

  // -- grids ---------------------------------------------------------------------------------------------------------
  function grid(P) { var m = P.spec.matrix; return plane(P, {x: {cats: m.x, gap: 0.06}, y: {cats: m.y, gap: 0.06}}); }
  shape("matrix_dots", function (P) {
    P.legend([P.tr("Yes~Sim"), P.tr("No~Não")], [P.hue(0), "#2b3641"]);
    var m = P.spec.matrix, q = grid(P), r = Math.min(q.x.bandwidth(), q.y.bandwidth(), 46) * 0.32;
    m.y.forEach(function (y, i) {
      var g = P.g.append("g"), cy = q.y(i) + q.y.bandwidth() / 2; box(g, q.l, q.y(i), q.r - q.l, q.y.bandwidth(), i % 2 ? "transparent" : "#0e141a", 6);
      m.x.forEach(function (x, j) { var c = g.append("circle").attr("cx", q.x(j) + q.x.bandwidth() / 2).attr("cy", cy).attr("r", r); if (m.values[i][j]) c.attr("fill", P.hue(0)); else c.attr("fill", "none").attr("stroke", "#33404c").attr("stroke-width", 1.75).attr("r", r - 1); });
      P.on(g, i, y, m.x.filter(function (_, j) { return m.values[i][j]; }).join(", ") || P.tr("none~nenhum"));
    });
  });
  shape("category_bubble", function (P) {
    var m = P.spec.matrix, q = grid(P), top = d3.max(d3.merge(m.values)) || 1, R = Math.min(q.x.step(), q.y.step()) / 2 - 2;
    m.y.forEach(function (y, i) { line(P.g, q.l, q.y(i) + q.y.bandwidth() / 2, q.r, q.y(i) + q.y.bandwidth() / 2, "#141b22"); m.x.forEach(function (x, j) {
      var v = m.values[i][j], r = R * Math.sqrt(v / top), cx = q.x(j) + q.x.bandwidth() / 2, cy = q.y(i) + q.y.bandwidth() / 2, g = P.g.append("g"); if (!v) return;
      g.append("circle").attr("cx", cx).attr("cy", cy).attr("r", Math.max(1.5, r)).attr("fill", P.hue(0)).attr("fill-opacity", 0.8);
      if (r > 13) P.text(cx, cy, AV.short(v), {g: g, a: "middle", size: 11.5, fill: "#071018", bold: 1}); else if (R > 20) P.text(cx, cy + r + 8, AV.short(v), {g: g, a: "middle", size: 10.5, fill: LAB});
      P.on(g, i, y + " · " + x, P.val(v));
    }); });
  });
  shape("table_chart", function (P) {
    P.svg.remove();
    var hold = AV.el("div", "av-table av-numbers"), t = AV.el("table"), h = AV.el("tr"), head = AV.el("thead"), body = AV.el("tbody"); hold.style.top = P.top + "px";
    h.appendChild(AV.el("th", "", P.spec.x_label || "")); P.series.forEach(function (s) { h.appendChild(AV.el("th", "num", s.name)); });
    var ends = P.series.map(function (s) { return d3.extent(s.values); });
    P.cats.forEach(function (c, i) {
      var tr = AV.el("tr"); tr.setAttribute("data-i", i); tr.appendChild(AV.el("td", "", c)); tr.style.animationDelay = Math.min(400, i * 18) + "ms";
      P.series.forEach(function (s, j) { var td = AV.el("td", "num", AV.fmt(s.values[i])), e = ends[j], both = e[0] < 0 && e[1] > 0, far = Math.max(-e[0], e[1]), k = both ? (s.values[i] + far) / (2 * far) : e[1] > e[0] ? (s.values[i] - e[0]) / (e[1] - e[0]) : 0.5, color = K.along(both ? K.DIV : ["#0e151c", "#0c3747", "#056584", "#0d8db6"], k); td.style.background = color; td.style.color = K.inkOn(color); tr.appendChild(td); });
      tr.addEventListener("click", function () { P.pick(i); }); body.appendChild(tr);
    });
    head.appendChild(h); t.appendChild(head); t.appendChild(body); hold.appendChild(t); P.el.appendChild(hold);
  });

  /* A dial with named bands and a needle, for one reading that is good, fair or poor. */
  shape("gauge_bands", function (P) {
    var s = P.spec, lo = s.min == null ? 0 : s.min, hi = s.max == null ? 100 : s.max, H = P.bottom - P.top, R = Math.min(P.w / 2 - 60, (H - 62) / 1.08), cx = P.w / 2, cy = P.top + (H + R * 0.94) / 2 - 8, a = function (v) { return -Math.PI / 2 + Math.PI * (AV.clamp(v, lo, hi) - lo) / ((hi - lo) || 1); }, g0 = P.g.append("g").attr("transform", "translate(" + cx + "," + cy + ")"), from = lo, B = s.bands.slice(), ramp = ["#054f67", "#0d88b0", "#88c8e4"], here = B.filter(function (b) { return s.value <= b.to; })[0];
    if (B[B.length - 1].to < hi) B.push({to: hi});
    B.forEach(function (b, i) {
      var g = g0.append("g"), m = (a(from) + a(b.to)) / 2, c = K.along(ramp, B.length > 1 ? i / (B.length - 1) : 0.5), side = Math.abs(Math.sin(m)) < 0.2 ? "middle" : m < 0 ? "end" : "start";
      g.append("path").attr("d", AV.ringPath(R * 0.76, R, a(from) + 0.008, a(b.to) - 0.008, 4)).attr("fill", c).attr("fill-opacity", b === here ? 1 : 0.55);
      if (b.label) P.text(Math.sin(m) * (R + 12), -Math.cos(m) * (R + 12), b.label, {g: g, a: side, max: 110, bold: b === here});
      P.on(g, -1, b.label || "", AV.fmt(from) + " – " + AV.fmt(b.to) + P.unit); from = b.to;
    });
    [lo].concat(B.map(function (b) { return b.to; })).forEach(function (v) { P.text(Math.sin(a(v)) * R * 0.67, -Math.cos(a(v)) * R * 0.67, AV.short(v), {g: g0, a: "middle", size: 11, fill: LAB}); });
    var t = a(s.value), n = g0.append("g"); n.append("path").attr("d", "M" + -5 + ",0L0," + -R * 0.72 + "L5,0Z").attr("fill", "#f1f4f7").attr("transform", "rotate(" + t * 180 / Math.PI + ")"); n.append("circle").attr("r", 9).attr("fill", "#f1f4f7"); P.on(n, 0, s.y_label || s.title, P.val(s.value));
    P.text(cx, cy + 34, P.val(s.value) + (here && here.label ? "  ·  " + here.label : ""), {a: "middle", bold: 1, size: P.compact ? 18 : 24, fill: "#f1f4f7", max: P.w - 10}); if (s.y_label) P.text(cx, cy + 56, s.y_label, {a: "middle", size: 12.5, fill: LAB});
  });

  // -- words ---------------------------------------------------------------------------------------------------------
  shape("word_cloud", function (P) {
    var it = P.spec.items.map(function (x, i) { return {t: x.label, v: x.value, i: i}; }).sort(function (a, b) { return b.v - a.v; }), top = it[0].v || 1, lo = it[it.length - 1].v, W = P.w, H = P.bottom - P.top, big, placed;
    for (big = Math.min(76, H / 4, W / 7); big > 13; big *= 0.9) {
      placed = [];
      var ok = it.every(function (d) {
        var size = 12 + (big - 12) * Math.sqrt(top === lo ? 0.5 : (d.v - lo * 0.9) / (top - lo * 0.9)), w = AV.textWidth(d.t, size) * 1.06 + 8, h = size * 1.08;
        for (var a = 0; a < 420; a += 0.22) {
          var r = 1.55 * a, x = r * Math.cos(a) * Math.min(1.7, W / H), y = r * Math.sin(a), q = {x: x - w / 2, y: y - h / 2, w: w, h: h, cx: x, cy: y, d: d, size: size};
          if (Math.abs(x) + w / 2 > W / 2 || Math.abs(y) + h / 2 > H / 2) continue;
          if (!placed.some(function (p) { return q.x < p.x + p.w && p.x < q.x + q.w && q.y < p.y + p.h && p.y < q.y + q.h; })) { placed.push(q); return true; }
        }
        return false;
      });
      if (ok) break;
    }
    placed.forEach(function (p) {
      var k = top === lo ? 0.6 : (p.d.v - lo) / (top - lo), g = P.g.append("g");
      g.append("text").attr("x", W / 2 + p.cx).attr("y", P.top + H / 2 + p.cy).attr("text-anchor", "middle").attr("dominant-baseline", "central").attr("font-size", p.size).attr("font-weight", 600).attr("fill", K.along(["#6d8d9c", "#78bedd", "#e4f1fd"], k)).text(p.d.t);
      P.on(g, p.d.i, p.d.t, P.val(p.d.v));
    });
  });
})();
