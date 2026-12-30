/* Charts: the v1 "chart" (line/bar of the user's values) and every "plot" type, drawn with
 * Apache ECharts (SVG renderer). Options are built here from validated data only; nothing in a
 * spec is ever passed to ECharts as an option, formatter or callback.
 *
 * The same data can be read in more than one form: a small menu over the chart offers the forms that suit it
 * (and always a table). Between forms of one family (bars and stacked bars, lines and areas) the marks glide to
 * their new places; between families the old picture leaves before the new one draws itself. House rules: one value axis per plot (two
 * measures get two plots over the same categories), thin marks, solid hairlines, words in ink and never in a
 * series' colour, eight hues at most, one hue for "how much" and two for "above and below".
 *
 * The types ECharts has no honest form for are drawn by hand in forms.js, forms_parts.js and forms_time.js; they share
 * the menu, the table and the picking with the ones here. */
(function () {
  "use strict";
  var AV = window.AV;
  var FONT = AV.FONT, SURFACE = "#080b0f", LAB = "#9fadbb", INK = "#c9d6e2", HAIR = "#1b222a", MANY = "#66727e";
  var AXIS = {
    axisLine: {lineStyle: {color: "#3a4450"}}, axisTick: {show: false},
    axisLabel: {color: LAB, fontSize: 11.5, hideOverlap: true},
    splitLine: {lineStyle: {color: HAIR, width: 1}},
    nameTextStyle: {color: "#8f9dab", fontSize: 11.5}
  };
  var SEQ = ["#10202f", "#17456b", "#2269a8", "#3f93dc", "#8cc4f4", "#d9ecfc"], DIV = ["#6db3f0", "#256aa5", "#28313a", "#a04c20", "#f08a50"];
  var PARTS = ["pie", "donut", "rose", "funnel", "treemap", "sunburst"], CLOUDS = ["scatter", "trend", "bubble", "xy"];
  var NAMES = {bar: "Columns~Colunas", bar_horizontal: "Bars~Barras", bar_grouped: "Side by side~Lado a lado", bar_stacked: "Stacked~Empilhado",
    line: "Line~Linha", area: "Area~Área", area_stacked: "Stacked area~Área empilhada", combo: "Combined~Combinado", pie: "Pie~Pizza",
    donut: "Ring~Rosca", rose: "Rose~Rosa", funnel: "Funnel~Funil", treemap: "Tiles~Blocos", sunburst: "Rings~Anéis", scatter: "Points~Pontos",
    trend: "Best line~Melhor reta", bubble: "Bubbles~Bolhas", xy: "Curve~Curva", histogram: "Histogram~Histograma", boxplot: "Boxes~Caixas",
    heatmap: "Heat map~Mapa de calor", radar: "Radar~Radar", gauge: "Gauge~Medidor", waterfall: "Steps~Degraus", pareto: "Pareto~Pareto",
    sankey: "Flow~Fluxo", polar_bar: "Round~Circular", dumbbell: "Gaps~Diferenças", bar_race: "Race~Corrida", over_time: "Over time~No tempo",
    table: "Table~Tabela"};
  Object.keys(window.ARNOLD_CHARTS || {}).forEach(function (k) { NAMES[k] = window.ARNOLD_CHARTS[k]; });      // the names charts.py gives the newer ones
  var ROWS = ["parallel", "small_multiples", "bump", "bump_area", "stream", "horizon"];                          // picked series by series, not category by category
  var AMOUNTS = ["pictogram", "proportional", "word_cloud", "pyramid"], WHOLES = ["icon_array", "waffle", "semi_donut", "voronoi", "circle_pack", "dendrogram"];

  function has(list, x) { return list.indexOf(x) >= 0; }
  function axis(extra) { return Object.assign({}, JSON.parse(JSON.stringify(AXIS)), extra || {}); }
  function hue(i) { return i < AV.PALETTE.length ? AV.color(i) : MANY; }     // a ninth category is never a ninth colour
  function wash(color, from) {
    return new echarts.graphic.LinearGradient(0, 0, 0, 1, [{offset: 0, color: AV.rgba(color, from == null ? 0.26 : from)}, {offset: 1, color: AV.rgba(color, 0)}]);
  }
  function light(hex) { var c = AV.rgb(hex).map(function (v) { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
  function inkOn(hex) { return light(hex) > 0.2 ? "#071018" : "#f4f8fb"; }      // near-black or near-white, by the fill
  function along(ramp, t) { t = AV.clamp(t, 0, 1) * (ramp.length - 1); var i = Math.min(ramp.length - 2, Math.floor(t)); return AV.mix(ramp[i], ramp[i + 1], t - i); }
  function unitOf(spec) { return spec.unit ? " " + spec.unit : ""; }
  function vf(spec) { return function (v) { return typeof v === "number" ? AV.fmt(v) + unitOf(spec) : v; }; }
  function safe(s) { return echarts.format.encodeHTML(String(s)); }
  function numbers(list) { return list.filter(function (v) { return typeof v === "number" && isFinite(v); }); }

  /* The writing on a value axis: in full under 10 000, else in thousands, millions...: one style per axis. */
  function ticks(values) {
    var top = numbers(values).reduce(function (m, v) { return Math.max(m, Math.abs(v)); }, 0), unit = [1, ""];
    if (top >= 1e4) [[1e3, "k"], [1e6, "M"], [1e9, "B"], [1e12, "T"]].forEach(function (u) { if (top >= u[0]) unit = u; });
    return function (v) {
      var q = v / unit[0], s = String(+q.toPrecision(10));
      if (/e/.test(s)) return AV.fmt(v);
      return AV.fmt(q, Math.min(8, (s.split(".")[1] || "").length)) + (v ? unit[1] : "");
    };
  }
  function valueAxis(values, extra) { return axis(Object.assign({type: "value", axisLabel: {color: LAB, fontSize: 11.5, hideOverlap: true, formatter: ticks(values)}}, extra || {})); }

  /* Padded bounds of a value axis ({min, max} of the data) rounded to a "nice" step, so the axis ends on
     readable ticks a little past the data; give ECharts the same step as the interval. */
  function niceStep(v) { var s = ((v.max - v.min) || Math.abs(v.max) || 1) / 5, m = Math.pow(10, Math.floor(Math.log10(s))), f = s / m;
                         return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * m; }
  function niceLo(v) { var st = niceStep(v), x = Math.floor((v.min - st * 0.4) / st) * st; return v.min >= 0 ? Math.max(0, x) : x; }
  function niceHi(v) { var st = niceStep(v); return Math.ceil((v.max + st * 0.4) / st) * st; }

  /* What every option starts from. `box` is the room: {w, h, compact, menu} (menu: the form menu stands in the
     top right corner, so the legend and the plot leave it its place). */
  function base(spec, box, legend, named) {
    var top = legend ? (box.compact ? 36 : 46) : box.menu ? 44 : 18;
    if (named) top += legend || box.menu ? 14 : 10;
    return {
      backgroundColor: "transparent", color: AV.PALETTE, animation: true,
      textStyle: {fontFamily: FONT, color: "#c8d3de"},
      animationDuration: AV.quiet() ? 0 : 900, animationEasing: "cubicOut",
      animationDurationUpdate: AV.quiet() ? 0 : 620, animationEasingUpdate: "cubicInOut",
      tooltip: {trigger: "item", confine: true, backgroundColor: "#11171ef5", borderColor: "#2c3742", padding: [8, 12], borderRadius: 10,
                textStyle: {color: "#e9eef4", fontSize: 12.5}, extraCssText: "box-shadow:0 12px 34px #000a", transitionDuration: 0.12, valueFormatter: vf(spec)},
      legend: legend ? {top: box.compact ? 2 : 8, left: 2, right: box.menu ? 150 : 8, type: "scroll", textStyle: {color: "#b7c3cf", fontSize: 12}, icon: "roundRect",
                        itemWidth: 11, itemHeight: 11, itemGap: 18, itemStyle: {borderWidth: 0}, inactiveColor: "#3a4550", inactiveBorderWidth: 0, pageTextStyle: {color: LAB}, pageIconColor: LAB, pageIconInactiveColor: "#3a4550"} : {show: false},
      grid: {left: 8, right: box.compact ? 12 : 20, top: top, bottom: 8, outerBoundsMode: "same", outerBoundsContain: "all"}
    };
  }
  /* Marks keep their identity from one form to the next, so those of one family can glide there. */
  function moving(series) {
    series.forEach(function (s, i) { s.id = s.id || "s" + i; });
    return series;
  }
  var FAMILY = {bar: "bar", bar_horizontal: "bar", bar_grouped: "bar", bar_stacked: "bar", bar_percent: "bar", step: "line", spline: "line", line: "line", area: "line", area_stacked: "line", scatter: "cloud", trend: "cloud"};
  var PLAIN = {step: false, stack: null, areaStyle: null, endLabel: {show: false}, label: {show: false}};      // what a merge must not leave behind
  var SWAP = {replaceMerge: ["series", "xAxis", "yAxis", "grid", "dataZoom", "graphic"]};

  /* -- data views shared by several types ---------------------------------------------- */
  function kindOf(spec) { return spec.kind === "chart" ? spec.style : spec.chart; }
  function categorical(spec) {
    if (spec.kind === "chart") {
      return {cats: spec.points.map(function (p) { return p.label; }),
              series: [{name: spec.title, values: spec.points.map(function (p) { return p.value; })}]};
    }
    if (spec.items && !spec.categories) return {cats: spec.items.map(function (x) { return x.label; }), series: [{name: spec.title, values: spec.items.map(function (x) { return x.value; })}]};
    return {cats: spec.categories || [], series: spec.series || []};
  }
  function catItems(spec, idPrefix) {
    var d = categorical(spec);
    return d.cats.map(function (c, i) {
      var parts = d.series.map(function (s) {
        return (d.series.length > 1 ? s.name + " " : "") + AV.fmt(s.values[i]) + unitOf(spec);
      });
      return {id: idPrefix + i, label: c, detail: parts.join(" · ")};
    });
  }
  /* Categories that follow one another (years, months, weekdays, "Q1", "01"): only those may be joined by a line. */
  var MONTHISH = /^(?:jan|feb|fev|mar|apr|abr|may|mai|jun|jul|aug|ago|sep|set|oct|out|nov|dec|dez|mon|tue|wed|thu|fri|sat|sun|seg|ter|qua|qui|sex|s[aá]b|dom)/i;
  function inOrder(cats) { return cats.length > 2 && cats.filter(function (c) { return /^\D{0,7}\d/.test(c) || MONTHISH.test(c); }).length >= cats.length * 0.8; }

  function flowsOneWay(links) {
    var seen = {}, busy = {};
    function round(n) { if (busy[n]) return true; if (seen[n]) return false; seen[n] = busy[n] = true; var back = links.some(function (l) { return l.source === n && round(l.target); }); busy[n] = false; return back; }
    return !links.some(function (l) { return round(l.source); });
  }
  function drawn(form, spec) { return form === "gauge" && spec.bands ? "gauge_bands" : AV.shapes[form] ? form : ""; }       // the hand-drawn form, if it is one
  /* The forms a set of data can honestly take, the asked one first, always ending with the table. */
  function formsOf(spec) {
    var k = kindOf(spec), d = categorical(spec), out = [k], n = d.cats.length;
    var every = []; d.series.forEach(function (s) { every = every.concat(s.values); });
    var pos = every.length > 0 && every.every(function (v) { return v >= 0; }), sum = every.reduce(function (a, b) { return a + b; }, 0);
    function add() { for (var i = 0; i < arguments.length; i++) if (!has(out, arguments[i])) out.push(arguments[i]); }
    var run = inOrder(d.cats), many = d.series.length;
    if (spec.items) {
      if (spec.items.some(function (x) { return x.children; })) add("treemap", "sunburst", "circle_pack", "dendrogram");
      else if (has(AMOUNTS, k)) { add("bar_horizontal"); if (k !== "proportional" && n <= 10) add("proportional"); }
      else {
        add("bar_horizontal"); if (k === "funnel") add("pyramid");
        else { if (n <= 8 && k !== "pie") add("donut"); if (n <= 5) add("waffle"); if (n <= 8) add("semi_donut"); if (n > 3) add("treemap", "voronoi"); }
      }
    } else if (k === "candlestick" || k === "ohlc") add("candlestick", "ohlc", "line");
    else if (k === "population_pyramid" || k === "range") add("bar_grouped", "dot_plot");
    else if (many === 1 && n) {
      if (k === "histogram") add("area"); else if (k === "radial_histogram") add("bar");
      else if (k === "waterfall") add("bar");
      else {
        add("bar", "bar_horizontal"); if (n >= 8 && !run) add("lollipop"); if (run) { add("line", "area"); if (n >= 4) add("step"); if (n >= 10) add("stripes"); }
        if (pos && sum > 0 && n >= 2 && n <= 8 && !run) add("donut");
        if (pos && sum > 0 && n >= 2 && n <= 10 && !run) add("proportional");
        if (pos && sum > 0 && n >= 4 && n <= 30 && !run) add("pareto");
      }
    } else if (many > 1) {
      if (k !== "combo" || measures(d).length < 2) {                  // (two units never share a scale)
        if (many === 2 && !run) { add("dumbbell"); if (n <= 14) add("slope"); }
        add("bar_grouped"); if (pos) add("bar_stacked", "bar_percent"); if (run) { add("line"); if (pos) add("area_stacked"); if (many >= 3 && n >= 3) { add("bump"); if (pos && n >= 5) add("stream"); } } else add("dot_plot");
        if (many >= 3) add("small_multiples");
        if (pos && n >= 3 && n <= 10 && many <= 4 && !run) add("radar");
        if (!run) add("table_chart");
      }
    } else if (spec.samples) { if (k !== "barcode") { add("strip", "beeswarm"); if (spec.samples.every(function (x) { return x.values.length >= 3 && x.values.some(function (v) { return v !== x.values[0]; }); })) { add("violin", "density"); if (spec.samples.length > 2) add("ridgeline"); } } }
    else if (spec.groups && k !== "xy" && k !== "bubble") { var pts = spec.groups.reduce(function (a, g) { return a + g.points.length; }, 0); add("scatter"); if (pts >= 4) add("trend"); if (pts >= 30) add("contour"); if (pts >= 60) add("hexbin"); }
    else if (spec.matrix) { if (k !== "matrix_dots") { add("heatmap"); if (spec.matrix.values.every(function (r) { return r.every(function (v) { return v >= 0; }); })) add("category_bubble"); } }
    else if (spec.links) { if (k === "sankey" || flowsOneWay(spec.links)) add("sankey"); add("chord", "arc"); }
    else if (spec.sets) add("venn", "euler");
    else if (k === "bar_race") add("over_time");
    add("table");
    return out;
  }
  /* The same data, dressed for another form. */
  function dressed(spec, form) {
    var d = categorical(spec), s = Object.assign({}, spec, {kind: "plot", chart: form});
    if (!spec.categories && !spec.points && !spec.items && !spec.frames) return s;
    if (form === "over_time") { s.categories = spec.frames.map(function (f) { return f.label; }); s.series = spec.categories.map(function (c, i) { return {name: c, values: spec.frames.map(function (f) { return f.values[i]; })}; }); return s; }
    if (!s.items) s.items = d.cats.map(function (c, i) { return {label: c, value: d.series[0] ? d.series[0].values[i] : 0}; });
    if (spec.categories || spec.points || spec.items) { s.categories = d.cats; s.series = d.series; }
    return s;
  }

  /* Category labels from the measured text and the real width: flat when they fit, wrapped
   * onto two lines when they almost fit, else rotated and truncated (full text in the tooltip). */
  function catLabels(cats, width, horizontal) {
    var widest = 0;
    cats.forEach(function (c) { widest = Math.max(widest, AV.textWidth(String(c), 11.5)); });
    if (horizontal) return {width: Math.max(64, Math.min(widest + 4, width * 0.34)), overflow: "truncate"};
    var slot = (width - 72) / Math.max(1, cats.length);
    if (widest <= slot - 8) return {interval: 0};
    if (widest <= 64 && cats.length > 14) return {interval: "auto", hideOverlap: true};
    if (widest <= 2 * slot - 12 && cats.length <= 14) return {interval: 0, width: Math.max(40, slot - 6), overflow: "break", lineHeight: 13};
    return {rotate: 35, margin: 14, interval: cats.length <= 30 ? 0 : "auto", width: Math.min(120, Math.max(60, width * 0.22)),
            overflow: "truncate"};
  }

  /* Shortens text to a pixel width with an ellipsis (for places where ECharts has no overflow option). */
  function fitText(text, px, size) {
    text = String(text);
    if (AV.textWidth(text, size || 11.5) <= px) return text;
    while (text.length > 1 && AV.textWidth(text + "…", size || 11.5) > px) text = text.slice(0, -1);
    return text.replace(/\s+$/, "") + "…";
  }

  /* A name for a styled label: its markup characters taken out, wrapped onto two lines at most. */
  function wrapped(name, px) {
    var words = String(name).replace(/[{}|]/g, " ").split(/\s+/), lines = [""];
    words.forEach(function (w) { var next = (lines[lines.length - 1] + " " + w).trim(); if (AV.textWidth(next, 12) <= px || !lines[lines.length - 1]) lines[lines.length - 1] = next; else lines.push(w); });
    if (lines.length > 2) lines = [lines[0], fitText(lines.slice(1).join(" "), px, 12)];
    return lines.map(function (l) { return fitText(l, px * 1.25, 12); }).join("}\n{n|");
  }

  function longLabels(cats, width) {
    var widest = 0;
    cats.forEach(function (c) { widest = Math.max(widest, AV.textWidth(String(c), 11.5)); });
    var slot = (width - 72) / Math.max(1, cats.length);
    return widest > 2 * slot - 12;
  }

  /* -- option builders --------------------------------------------------------------------- */
  function thick(box) { return Math.round(AV.clamp(box.w / 37, 16, 34)); }      // a bar's widest: thin, in step with the plot
  /* Series of a combined chart by measure: values more than five times apart belong to different measures. */
  function measures(d) {
    var out = [];
    d.series.forEach(function (s, i) {
      var top = numbers(s.values).reduce(function (m, v) { return Math.max(m, Math.abs(v)); }, 0) || 1;
      var near = out.filter(function (q) { return top / q.top <= 5 && q.top / top <= 5; })[0];
      if (near) { near.list.push(i); near.top = Math.max(near.top, top); } else if (out.length < 3) out.push({top: top, list: [i]}); else out[2].list.push(i);
    });
    return out;
  }
  function cartesian(spec, box, kind) {
    var asked = kind, d = categorical(spec), multi = d.series.length > 1, every = [];
    if (kind === "step" || kind === "spline") kind = "line";
    if (kind === "bar_percent") {                             // every column stretched to a hundred
      kind = "bar_stacked"; var sums = d.cats.map(function (_, i) { return d.series.reduce(function (a, s) { return a + Math.max(0, s.values[i]); }, 0) || 1; });
      d = {cats: d.cats, series: d.series.map(function (s) { return {name: s.name, values: s.values.map(function (v, i) { return +(100 * Math.max(0, v) / sums[i]).toFixed(2); })}; })};
      spec = Object.assign({}, spec, {unit: "%", y_label: ""});
    }
    var lying = false;
    d.series.forEach(function (s) { every = every.concat(s.values); });
    if ((kind === "bar" || kind === "bar_grouped" || kind === "bar_stacked") && d.cats.length <= 16 && longLabels(d.cats, box.w)) {
      if (kind === "bar_stacked") lying = true; else kind = "bar_horizontal";
    }
    var horizontal = lying || kind === "bar_horizontal", yName = spec.y_label || spec.unit || "", split = kind === "combo" ? measures(d) : [{list: d.series.map(function (_, i) { return i; })}];
    var o = base(spec, box, multi, !horizontal && (yName || split.length > 1));
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: kind.indexOf("bar") === 0 || kind === "histogram" ? "shadow" : "line", lineStyle: {color: "#4b5866", type: "solid", width: 1}, shadowStyle: {color: "#ffffff08"}};
    var flat = kind.indexOf("line") < 0 && kind.indexOf("area") < 0;
    var catAxis = axis({type: "category", data: d.cats, boundaryGap: flat, name: spec.x_label || "", nameLocation: "middle", nameGap: 28});
    var total = every; if (/stacked/.test(kind)) total = d.cats.map(function (_, i) { return d.series.reduce(function (a, s) { return a + Math.abs(s.values[i] || 0); }, 0); });
    var valAxis = valueAxis(total, {name: yName, nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"}, nameGap: 12});
    if (asked === "bar_percent") { valAxis.max = 100; valAxis.name = ""; valAxis.axisLabel.formatter = "{value}%"; }
    Object.assign(catAxis.axisLabel, catLabels(d.cats, box.w, horizontal));
    if (horizontal) { catAxis.inverse = true; catAxis.nameGap = 8; valAxis.nameLocation = "middle"; valAxis.nameGap = 26; valAxis.nameTextStyle.align = "center"; catAxis.name = ""; o.xAxis = valAxis; o.yAxis = catAxis; }
    else { o.xAxis = catAxis; o.yAxis = valAxis; }
    var few = d.cats.length <= 12 && !box.compact;
    if (few && !multi && (kind.indexOf("bar") === 0)) valAxis.boundaryGap = [0, "12%"];
    // names at the ends of the lines, when the ends stand far enough apart to carry them
    var ends = d.series.map(function (s) { return s.values[s.values.length - 1]; }), lo = Math.min.apply(null, numbers(every).concat(0)), hi = Math.max.apply(null, numbers(every).concat(0));
    var apart = ends.every(function (v, i) { return typeof v === "number" && ends.every(function (w, j) { return i === j || Math.abs(v - w) / ((hi - lo) || 1) * (box.h - 90) > 15; }); });
    var stacks = /stacked/.test(kind);
    o.series = d.series.map(function (s, i) {
      var color = hue(i), isLine = !flat || (kind === "combo" && i > 0), data = s.values, plot = 0;
      split.forEach(function (q, k) { if (has(q.list, i)) plot = k; });
      if (!isLine) {
        data = s.values.map(function (v) {
          return typeof v === "number" && v < 0 && !stacks ? {value: v, label: {position: horizontal ? "left" : "bottom"}, itemStyle: {borderRadius: horizontal ? [4, 0, 0, 4] : [0, 0, 4, 4]}} : v;
        });
      }
      var ser = {name: s.name, data: data, type: isLine ? "line" : "bar", emphasis: {focus: "series"}, xAxisIndex: horizontal ? 0 : plot, yAxisIndex: horizontal ? 0 : plot};
      if (isLine) {
        var dots = d.cats.length <= Math.max(14, box.w / 26);
        Object.assign(ser, {smooth: 0.25, smoothMonotone: "x", symbol: "circle", symbolSize: 8, showSymbol: dots, lineStyle: {width: 2, color: color, cap: "round", join: "round"},
                            itemStyle: {color: color, borderColor: SURFACE, borderWidth: 2}});
        if (asked === "step") { ser.step = "end"; ser.smooth = 0; } else if (asked === "spline") { ser.smooth = 0.5; }
        if (kind === "area_stacked") { ser.stack = "total"; ser.areaStyle = {color: AV.rgba(color, 0.34), opacity: 1}; ser.showSymbol = false; ser.smooth = 0; }
        else if (kind === "area" || (!multi && kind === "line")) ser.areaStyle = {color: wash(color, kind === "area" ? 0.34 : 0.16), opacity: 1};
        if (multi && !box.compact && apart && !stacks && kind !== "combo") ser.endLabel = {show: true, formatter: s.name, color: INK, fontSize: 11.5, distance: 8};
      } else {
        // A histogram's bins touch (a thin gap, no width cap): its shape is the message, not each bar.
        var hist = kind === "histogram";
        Object.assign(ser, {barCategoryGap: hist ? "2%" : "26%", barGap: "12%",
                            itemStyle: {borderRadius: stacks ? 0 : hist ? [3, 3, 0, 0] : horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0], color: color},
                            label: {show: few && !multi, position: horizontal ? "right" : "top", color: INK, fontSize: 11.5, formatter: function (p) { return AV.short(p.value); }}});
        if (!hist) ser.barMaxWidth = asked === "bar_percent" ? Math.max(46, thick(box)) : multi && !stacks ? Math.round(thick(box) * 0.8) : thick(box);
        if (stacks) {
          ser.stack = "total"; ser.itemStyle.borderColor = SURFACE; ser.itemStyle.borderWidth = 1;
          if (asked === "bar_percent" && !box.compact && d.cats.length <= 12) ser.label = {show: true, position: "inside", color: inkOn(color), fontSize: 11.5, formatter: function (p) { return p.value >= 7 ? Math.round(p.value) + "%" : ""; }};
        }
      }
      return ser;
    });
    if (o.series.some(function (x) { return x.endLabel; })) {
      var longest = 0;
      d.series.forEach(function (x) { longest = Math.max(longest, AV.textWidth(String(x.name), 11.5)); });
      o.grid.right = Math.min(180, Math.max(o.grid.right, longest + 18));
    }
    if (split.length > 1) {                                // one plot per measure, one above the other, over the same categories
      var top = o.grid.top, H = Math.max(120, box.h - top - 30), gap = 34, share = split.length === 2 ? [0.62, 0.38] : [0.44, 0.28, 0.28], y = top, room = H - gap * (split.length - 1);
      o.grid = split.map(function (_, k) { var g = {left: 8, right: box.compact ? 12 : 20, top: Math.round(y), height: Math.round(room * share[k]), outerBoundsMode: "same", outerBoundsContain: "axisLabel"}; y += room * share[k] + gap; return g; });
      o.xAxis = split.map(function (_, k) { var a = JSON.parse(JSON.stringify(catAxis)); a.gridIndex = k; a.data = d.cats; a.boundaryGap = true; if (k < split.length - 1) { a.axisLabel.show = false; a.name = ""; } return a; });
      o.yAxis = split.map(function (q, k) { var mine = []; q.list.forEach(function (i) { mine = mine.concat(d.series[i].values); }); return valueAxis(mine, {gridIndex: k, splitNumber: k ? 3 : 4, name: q.list.map(function (i) { return d.series[i].name; }).join(", "), nameGap: 12, nameTextStyle: {color: "#a9b6c3", fontSize: 12, align: "left"}}); });
      o.axisPointer = {link: [{xAxisIndex: "all"}]};
    }
    if (d.cats.length > 24 && !horizontal && split.length < 2) o.dataZoom = [{type: "inside", throttle: 30}];
    moving(o.series);
    return o;
  }

  function waterfall(spec, box) {
    var d = categorical(spec), deltas = d.series[0].values, run = 0, baseV = [], up = [], down = [], cats = d.cats.slice(), all = [];
    deltas.forEach(function (v) {
      if (v >= 0) { baseV.push(run); up.push(v); down.push("-"); } else { baseV.push(run + v); up.push("-"); down.push(-v); }
      run += v; all.push(run);
    });
    var pt = AV.tr("Total~Total", "en"), closed = /total|net|saldo|final|end|fim/i.test(cats[cats.length - 1] || "") || deltas.length < 2, sum = cats.map(function () { return "-"; });
    if (!closed) { cats.push(pt); baseV.push(0); up.push("-"); down.push("-"); sum.push(run); }
    var o = base(spec, box, false, spec.unit);
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: "shadow", shadowStyle: {color: "#ffffff08"}};
    o.tooltip.formatter = function (ps) {
      var i = ps[0].dataIndex;
      return safe(cats[i]) + "<br><b>" + (i >= deltas.length ? AV.fmt(run) : (deltas[i] >= 0 ? "+" : "") + AV.fmt(deltas[i])) + safe(unitOf(spec)) + "</b>";
    };
    o.xAxis = axis({type: "category", data: cats});
    Object.assign(o.xAxis.axisLabel, catLabels(cats, box.w, false));
    o.yAxis = valueAxis(all, {name: spec.unit || "", nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"}, nameGap: 12});
    var lab = {show: !box.compact && cats.length <= 14, position: "top", color: INK, fontSize: 11.5}, wide = Math.round(thick(box) * 1.5);
    o.series = moving([
      {type: "bar", stack: "w", data: baseV, itemStyle: {color: "transparent"}, emphasis: {disabled: true}, silent: true},
      {type: "bar", stack: "w", name: "Increase", data: up, barMaxWidth: wide, itemStyle: {color: AV.color(0), borderRadius: [4, 4, 0, 0]},
       label: Object.assign({formatter: function (p) { return "+" + AV.short(p.value); }}, lab)},
      {type: "bar", stack: "w", name: "Decrease", data: down, barMaxWidth: wide, itemStyle: {color: AV.color(1), borderRadius: [0, 0, 4, 4]},
       label: Object.assign({formatter: function (p) { return "−" + AV.short(p.value); }}, lab)},
      {type: "bar", stack: "w", name: "Total", data: sum, barMaxWidth: wide, itemStyle: {color: "#8694a2", borderRadius: [4, 4, 0, 0]},
       label: Object.assign({formatter: function (p) { return AV.short(p.value); }}, lab)}
    ]);
    return o;
  }

  /* Both the bars and the running sum are shares of the same whole, so they share one axis. */
  function pareto(spec, box) {
    var d = categorical(spec), pairs = d.cats.map(function (c, i) { return [c, d.series[0].values[i], i]; });
    pairs.sort(function (a, b) { return b[1] - a[1]; });
    var total = pairs.reduce(function (a, p) { return a + Math.max(0, p[1]); }, 0) || 1, acc = 0;
    var cum = pairs.map(function (p) { acc += Math.max(0, p[1]); return +(100 * acc / total).toFixed(1); });
    var o = base(spec, box, true, false);
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: "shadow", shadowStyle: {color: "#ffffff08"}};
    o.tooltip.formatter = function (ps) { var i = ps[0].dataIndex; return safe(pairs[i][0]) + "<br><b>" + AV.fmt(pairs[i][1]) + safe(unitOf(spec)) + "</b> · " + AV.fmt(100 * Math.max(0, pairs[i][1]) / total, 1) + "%<br>" + AV.fmt(cum[i], 1) + "% " + AV.tr("so far~até aqui", box.lang); };
    o.xAxis = axis({type: "category", data: pairs.map(function (p) { return p[0]; })});
    Object.assign(o.xAxis.axisLabel, catLabels(d.cats, box.w, false));
    o.yAxis = axis({type: "value", min: 0, max: 100, axisLabel: {color: LAB, fontSize: 11.5, formatter: "{value}%"}});
    o.series = moving([
      {type: "bar", name: AV.tr("Share of the whole~Parte do todo", box.lang), data: pairs.map(function (p) { return +(100 * Math.max(0, p[1]) / total).toFixed(2); }), barMaxWidth: Math.round(thick(box) * 1.4),
       itemStyle: {color: AV.color(0), borderRadius: [4, 4, 0, 0]}},
      {type: "line", name: AV.tr("Running total~Soma acumulada", box.lang), data: cum, smooth: 0.2, symbol: "circle", symbolSize: 8,
       lineStyle: {color: AV.color(1), width: 2}, itemStyle: {color: AV.color(1), borderColor: SURFACE, borderWidth: 2},
       markLine: {silent: true, symbol: "none", lineStyle: {color: "#8f9dab", type: [6, 4], width: 1.5},
                  data: [{yAxis: 80}], label: {formatter: "80%", color: LAB, position: "insideStartTop"}}}
    ]);
    return {option: o, order: pairs.map(function (p) { return p[2]; })};
  }

  function dumbbell(spec, box) {
    var d = categorical(spec), a = d.series[0], b = d.series[1] || d.series[0];
    var o = base(spec, box, true, false);
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: "shadow", shadowStyle: {color: "#ffffff08"}};
    o.yAxis = axis({type: "category", data: d.cats, inverse: true});
    var every = a.values.concat(b.values), span = {min: Math.min.apply(null, every), max: Math.max.apply(null, every)};
    // padded ends on whole steps: a dot on the first or last value sat on the axis line, against its label
    o.xAxis = valueAxis(every, {scale: true, min: niceLo(span), max: niceHi(span), interval: niceStep(span)});
    var lo = d.cats.map(function (_, i) { return Math.min(a.values[i], b.values[i]); });
    var gap = d.cats.map(function (_, i) { return Math.abs(a.values[i] - b.values[i]); });
    var minAll = Math.min.apply(null, lo);
    o.series = moving([
      {type: "bar", stack: "d", data: lo.map(function (v) { return v - Math.min(0, minAll); }), silent: true,
       itemStyle: {color: "transparent"}, tooltip: {show: false}, barWidth: 3},
      {type: "bar", stack: "d", data: gap, silent: true, itemStyle: {color: "#4a5866", borderRadius: 2}, tooltip: {show: false}, barWidth: 3},
      {type: "scatter", name: a.name, data: a.values, symbolSize: 14, itemStyle: {color: AV.color(0), borderColor: SURFACE, borderWidth: 2}, z: 3},
      {type: "scatter", name: b.name, data: b.values, symbolSize: 14, itemStyle: {color: AV.color(1), borderColor: SURFACE, borderWidth: 2}, z: 3}
    ]);
    if (minAll < 0) o.series = o.series.slice(2);       // offset bars cannot cross zero: points only
    return o;
  }

  function radar(spec, box) {
    var d = categorical(spec), max = 0, width = box.w;
    d.series.forEach(function (s) { s.values.forEach(function (v) { max = Math.max(max, v); }); });
    var o = base(spec, box, d.series.length > 1);
    var small = width < 640, tiny = width < 380;
    var every = Math.ceil(d.cats.length / (tiny ? 10 : 16)), shown = {};          // many spokes: name every k-th
    d.cats.forEach(function (c, i) { if (i % every === 0) shown[c] = true; });
    var namePx = tiny ? 56 : small ? 72 : 110;
    o.radar = {indicator: d.cats.map(function (c) { return {name: c, max: max * 1.12 || 1}; }),
               radius: tiny ? "44%" : small ? "54%" : "66%",
               center: ["50%", d.series.length > 1 ? "56%" : "52%"],
               axisName: {color: "#b7c3cf", fontSize: tiny ? 10.5 : 11.5,
                          formatter: function (n) { return shown[n] ? fitText(n, namePx, tiny ? 10.5 : 11.5) : ""; }},
               splitArea: {areaStyle: {color: ["transparent"]}},
               splitLine: {lineStyle: {color: "#232b34"}}, axisLine: {lineStyle: {color: "#232b34"}}};
    o.series = moving([{type: "radar", emphasis: {focus: "series"}, data: d.series.map(function (s, i) {
      return {name: s.name, value: s.values, symbol: "circle", symbolSize: 8, lineStyle: {width: 2, color: hue(i)},
              itemStyle: {color: hue(i), borderColor: SURFACE, borderWidth: 2}, areaStyle: {color: AV.rgba(hue(i), 0.12)}};
    })}]);
    return o;
  }

  function polar(spec, box) {
    var d = categorical(spec), every = [];
    d.series.forEach(function (s) { every = every.concat(s.values); });
    var o = base(spec, box, d.series.length > 1);
    o.polar = {radius: [24, box.compact ? "66%" : "74%"], center: ["50%", "53%"]};
    o.angleAxis = {type: "category", data: d.cats, axisLabel: {color: LAB, fontSize: 11.5, width: 90, overflow: "truncate",
                   hideOverlap: true}, axisLine: {lineStyle: {color: "#2a333d"}}, axisTick: {show: false}};
    o.radiusAxis = {axisLabel: {color: "#7f8c99", fontSize: 10.5, hideOverlap: true, formatter: ticks(every)},
                    splitLine: {lineStyle: {color: HAIR}}, axisLine: {show: false}, axisTick: {show: false}};
    o.series = moving(d.series.map(function (s, i) {
      return {type: "bar", name: s.name, data: s.values, coordinateSystem: "polar", barMaxWidth: 34, barCategoryGap: "18%",
              itemStyle: {color: hue(i), borderRadius: 4, borderColor: SURFACE, borderWidth: 1}, stack: d.series.length > 1 ? "p" : undefined};
    }));
    return o;
  }

  function pieLike(spec, box, kind) {
    var items = spec.items.slice(), total = items.reduce(function (a, x) { return a + Math.max(0, x.value); }, 0), width = box.w, compact = box.compact;
    var o = base(spec, box, false);
    o.tooltip.formatter = function (p) {
      return safe(p.name) + "<br><b>" + AV.fmt(p.value) + safe(unitOf(spec)) + "</b>" + (p.percent != null ? " · " + p.percent + "%" : "");
    };
    var data = items.map(function (x, i) { return {name: x.label, value: Math.max(0, x.value), itemStyle: {color: hue(i)}}; });
    if (kind === "funnel") {
      // steps of one process, not kinds of things: one hue, lighter as fewer remain
      var most = Math.max.apply(null, data.map(function (x) { return x.value; })) || 1;
      data.forEach(function (x) { x.itemStyle = {color: along(["#1b4f7d", "#338ced"], x.value / most)}; x.label = {color: "#f4f8fb"}; });
      o.series = moving([{type: "funnel", data: data.slice().sort(function (a, b) { return b.value - a.value; }), left: "8%", width: "84%",
                   top: box.menu ? 44 : 10, bottom: 10, gap: 3, sort: "descending", label: {position: "inside", color: "#f2f6fa", fontWeight: 600,
                   fontSize: 12.5, width: Math.max(60, width * 0.5), overflow: "truncate",
                   formatter: function (p) { return p.name + "  " + AV.short(p.value); }},
                   itemStyle: {borderColor: SURFACE, borderWidth: 1}}]);
      return o;
    }
    var ser = {type: "pie", data: data, center: ["50%", kind === "donut" ? "50%" : "52%"], avoidLabelOverlap: true,
               itemStyle: {borderRadius: 5, borderColor: SURFACE, borderWidth: 2},
               label: {color: INK, fontSize: 12, position: "outside", alignTo: "labelLine", bleedMargin: 6,
                       formatter: function (p) { return "{n|" + wrapped(p.name, compact ? 70 : 118) + "}\n{v|" + AV.fmt(p.percent, 1) + "%}"; },
                       rich: {n: {color: INK, fontSize: 12, lineHeight: 17}, v: {color: "#f1f4f7", fontWeight: 600, fontSize: 12.5, lineHeight: 17}}},
               labelLine: {lineStyle: {color: "#4a5866"}}, emphasis: {scale: true, scaleSize: 5}};
    if (kind === "donut") ser.radius = ["48%", "72%"];
    else if (kind === "rose") { ser.radius = ["14%", "74%"]; ser.roseType = "area"; }
    else ser.radius = compact ? "58%" : "66%";
    if (width < 640 && !compact) {            // small panel: room for the outside labels
      ser.radius = kind === "donut" ? ["38%", "56%"] : kind === "rose" ? ["12%", "58%"] : "52%";
    }
    if (compact) { ser.label.show = items.length <= 5; ser.radius = kind === "donut" ? ["38%", "56%"] : kind === "rose" ? ["12%", "56%"] : "50%"; }
    o.series = moving([ser]);
    if (kind === "donut") {
      o.graphic = [{id: "sum", type: "text", left: "center", top: "middle", style: {text: total < 1e5 ? AV.fmt(total) : AV.short(total), fill: "#f1f4f7", font: "600 " + (compact ? 20 : 26) + "px " + FONT}}];
      if (spec.unit && !compact) o.graphic.push({id: "sum-unit", type: "text", left: "center", top: Math.round(box.h / 2 + 20), style: {text: spec.unit, fill: LAB, font: "12.5px " + FONT}});
    }
    return o;
  }

  function tree(spec, box, kind) {
    var deep = spec.items.some(function (x) { return x.children; }), top = Math.max.apply(null, spec.items.map(function (x) { return x.value; })) || 1;
    var plain = !deep && spec.items.length > 8;             // many tiles of one kind: size and depth of one hue say "how much"
    var data = spec.items.map(function (x, i) {
      var color = plain ? along(["#1a4a75", "#338ced", "#7dbdf5"], x.value / top) : hue(i), node = {name: x.label, value: Math.max(0, x.value), itemStyle: {color: color, borderColor: color}, label: {color: inkOn(color)}, upperLabel: {color: inkOn(color)}};
      if (x.children) node.children = x.children.map(function (c, j) { var tone = AV.mix(color, "#0b1016", 0.12 + 0.3 * j / Math.max(1, x.children.length)); return {name: c.label, value: Math.max(0, c.value), itemStyle: {color: tone}, label: {color: inkOn(tone)}}; });
      return node;
    });
    var o = base(spec, box, false);
    o.tooltip.formatter = function (p) { return p.name ? safe(p.name) + "<br><b>" + AV.fmt(p.value) + safe(unitOf(spec)) + "</b>" : ""; };
    if (kind === "treemap") {
      o.series = moving([{type: "treemap", data: data, roam: false, nodeClick: false, breadcrumb: {show: false}, top: box.menu ? 42 : 4, left: 4, right: 4, bottom: 4,
                   label: {fontWeight: 600, fontSize: 12.5, position: "insideTopLeft", padding: [5, 5], formatter: function (p) { return p.name + "\n{v|" + AV.short(p.value) + "}"; }, rich: {v: {fontWeight: 400, fontSize: 12, lineHeight: 18, opacity: 0.85}}},
                   upperLabel: {show: deep, height: 28, padding: [0, 9], fontWeight: 600, fontSize: 12.5, formatter: function (p) { return p.name + "  " + AV.short(p.value); }},
                   itemStyle: {borderColor: SURFACE, borderWidth: 0, gapWidth: 2, borderRadius: 5},
                   levels: [{itemStyle: {gapWidth: 5, borderWidth: 0}, upperLabel: {show: false}}, {itemStyle: {gapWidth: 2, borderWidth: 0}}, {itemStyle: {gapWidth: 1, borderWidth: 0}}]}]);
    } else {
      o.series = moving([{type: "sunburst", data: data, radius: [0, "88%"], center: ["50%", "52%"], nodeClick: false,
                   itemStyle: {borderColor: SURFACE, borderWidth: 2, borderRadius: 4},
                   label: {fontSize: 11.5, minAngle: 8}, emphasis: {focus: "ancestor"},
                   levels: [{}, {r0: "18%", r: "56%", label: {rotate: "tangential", fontWeight: 600}}, {r0: "57%", r: "80%", label: {position: "outside", color: INK, silent: false}}]}]);
      o.series[0].data.forEach(function (n) { (n.children || []).forEach(function (c) { c.label = {color: INK}; }); });
    }
    return o;
  }

  /* The least squares line through all points of a cloud, with r². */
  function bestLine(P) {
    var n = P.length, mx = 0, my = 0, xy = 0, xx = 0, yy = 0; P.forEach(function (p) { mx += p.x / n; my += p.y / n; });
    P.forEach(function (p) { xy += (p.x - mx) * (p.y - my); xx += Math.pow(p.x - mx, 2); yy += Math.pow(p.y - my, 2); });
    return xx && yy ? {b: xy / xx, a: my - mx * xy / xx, r2: xy * xy / xx / yy} : null;
  }
  function scatter(spec, box, kind) {
    var maxSize = 0, fitted = kind === "trend", compact = box.compact;
    if (fitted) kind = "scatter";
    spec.groups.forEach(function (g) { g.points.forEach(function (p) { if (p.size != null) maxSize = Math.max(maxSize, Math.abs(p.size)); }); });
    var o = base(spec, box, spec.groups.length > 1, spec.y_label);
    o.tooltip.formatter = function (p) {
      var g = spec.groups[p.seriesIndex], pt = g && g.points[p.dataIndex];
      if (!pt) return "";
      return (pt.label ? "<b>" + safe(pt.label) + "</b><br>" : "") + safe(spec.x_label || "x") + ": " + AV.fmt(pt.x) + "<br>" +
             safe(spec.y_label || "y") + ": " + AV.fmt(pt.y) + (pt.size != null ? "<br>size: " + AV.fmt(pt.size) : "");
    };
    var step = niceStep, lo = niceLo, hi = niceHi;
    var all = [];
    spec.groups.forEach(function (g) { all = all.concat(g.points); });
    /* Positive values spread over two orders of magnitude or more (GDP per person: 400 to 80 000) crowd
       into one corner on a linear axis: a log axis then, also when the label asks for one, and said. */
    function logAxis(key, name) {
      var v = all.map(function (p) { return p[key]; });
      var mn = Math.min.apply(null, v), mx = Math.max.apply(null, v);
      if (kind === "xy" || !(mn > 0)) return null;
      if (!/\blog/i.test(name || "") && !(v.length >= 8 && mx / mn >= 100)) return null;
      return {type: "log", logBase: 10, name: /\blog/i.test(name || "") ? name : (name ? name + " (log scale)" : "log scale")};
    }
    var lx = logAxis("x", spec.x_label), ly = logAxis("y", spec.y_label);
    // The ticks use the same step as the rounded ends, so an axis never ends half a step past its last tick.
    function extent(key) { var v = all.map(function (p) { return p[key]; }); return {min: Math.min.apply(null, v), max: Math.max.apply(null, v)}; }
    var ex = extent("x"), ey = extent("y");
    o.xAxis = valueAxis(lx ? [1] : [ex.min, ex.max], {type: lx ? "log" : "value", logBase: 10, scale: true, name: lx ? lx.name : spec.x_label || "",
                    nameLocation: "middle", nameGap: 30, min: lx ? undefined : lo(ex), max: lx ? undefined : hi(ex),
                    interval: lx ? undefined : step(ex)});
    o.yAxis = valueAxis(ly ? [1] : [ey.min, ey.max], {type: ly ? "log" : "value", logBase: 10, scale: true, name: ly ? ly.name : spec.y_label || "", nameGap: 12,
                    nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"},
                    min: ly ? undefined : lo(ey), max: ly ? undefined : hi(ey), interval: ly ? undefined : step(ey)});
    o.xAxis.axisLabel.margin = 12;
    if (lx) o.xAxis.axisLabel.formatter = function (v) { return AV.short(v); };
    if (ly) o.yAxis.axisLabel.formatter = function (v) { return AV.short(v); };
    o.grid.bottom = spec.x_label ? 26 : 8;
    o.series = spec.groups.map(function (g, gi) {
      var color = hue(gi), line = kind === "xy";
      return {type: line ? "line" : "scatter", name: g.name, symbol: "circle", emphasis: {focus: "series"},
              data: g.points.map(function (p) { return [p.x, p.y]; }),
              smooth: line ? 0.2 : undefined, smoothMonotone: line ? "x" : undefined, showSymbol: line ? g.points.length <= 30 : undefined,
              lineStyle: line ? {width: 2, color: color} : undefined,
              symbolSize: function (val, params) {
                if (line) return 8;
                var p = g.points[params.dataIndex];
                if (kind === "bubble" && maxSize > 0 && p.size != null) return 10 + 46 * Math.sqrt(Math.abs(p.size) / maxSize);
                return 11;
              },
              itemStyle: {color: line ? color : AV.rgba(color, kind === "bubble" ? 0.62 : 0.92), borderColor: SURFACE, borderWidth: 1.5},
              label: {show: !compact && !line && g.points.length <= 16, formatter: function (pp) {
                return g.points[pp.dataIndex].label || ""; }, position: "top", color: "#b9c6d2", fontSize: 11},
              labelLayout: {hideOverlap: true}};
    });
    if (fitted && !lx && !ly) {
      var fit = bestLine(all), x0 = ex.min, x1 = ex.max;
      if (fit) {
        o.series.push({type: "line", name: AV.tr("Best line~Melhor reta", box.lang), silent: true, showSymbol: false, data: [[x0, fit.a + fit.b * x0], [x1, fit.a + fit.b * x1]], lineStyle: {color: "#c7d3de", width: 1.5}, itemStyle: {color: "#c7d3de"}, tooltip: {show: false}});
        o.graphic = [{id: "fit", type: "text", right: 24, bottom: spec.x_label ? 58 : 40, style: {text: AV.tr("slope ~inclinação ", box.lang) + AV.fmt(fit.b) + "   R² " + AV.fixed(fit.r2, 2), fill: LAB, font: "12.5px " + FONT}}];
      }
    }
    if (kind === "xy") {
      o.tooltip.trigger = "axis";
      o.tooltip.formatter = undefined;
      o.xAxis.scale = false;
      delete o.xAxis.min; delete o.xAxis.max; delete o.xAxis.interval;
    }
    moving(o.series);
    return o;
  }

  function boxplot(spec, box) {
    var o = base(spec, box, false, spec.y_label || spec.unit);
    o.tooltip.formatter = function (p) {
      var b = spec.boxes[p.dataIndex];
      return "<b>" + safe(b.label) + "</b><br>max " + AV.fmt(b.max) + "<br>Q3 " + AV.fmt(b.q3) + "<br>median " + AV.fmt(b.median) +
             "<br>Q1 " + AV.fmt(b.q1) + "<br>min " + AV.fmt(b.min) + safe(unitOf(spec));
    };
    var every = []; spec.boxes.forEach(function (b) { every.push(b.min, b.max); });
    o.xAxis = axis({type: "category", data: spec.boxes.map(function (b) { return b.label; })});
    Object.assign(o.xAxis.axisLabel, catLabels(spec.boxes.map(function (b) { return b.label; }), box.w, false));
    o.yAxis = valueAxis(every, {scale: true, name: spec.y_label || spec.unit || "", nameGap: 12, nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"}});
    o.series = moving([{type: "boxplot", data: spec.boxes.map(function (b) { return [b.min, b.q1, b.median, b.q3, b.max]; }),
                 itemStyle: {color: AV.rgba(AV.color(0), 0.22), borderColor: AV.color(0), borderWidth: 2}, boxWidth: [12, 44]}]);
    return o;
  }

  function heatmap(spec, box) {
    var m = spec.matrix, data = [], lo = Infinity, hi = -Infinity;
    m.values.forEach(function (row) { row.forEach(function (v) { lo = Math.min(lo, v); hi = Math.max(hi, v); }); });
    var both = lo < 0 && hi > 0, far = Math.max(-lo, hi), a = both ? -far : lo, b = both ? far : hi === lo ? lo + 1 : hi, ramp = both ? DIV : SEQ, n = m.x.length * m.y.length;
    m.values.forEach(function (row, yi) { row.forEach(function (v, xi) { data.push({value: [xi, yi, v], label: {color: inkOn(along(ramp, (v - a) / (b - a)))}}); }); });
    var o = base(spec, box, false);
    o.tooltip.formatter = function (p) { return safe(m.y[p.value[1]]) + " · " + safe(m.x[p.value[0]]) + "<br><b>" + AV.fmt(p.value[2]) + safe(unitOf(spec)) + "</b>"; };
    o.grid = {left: 6, right: 10, top: box.menu ? 44 : 10, bottom: 46, outerBoundsMode: "same", outerBoundsContain: "all"};
    o.xAxis = axis({type: "category", data: m.x, splitArea: {show: false}, axisLine: {show: false}});
    Object.assign(o.xAxis.axisLabel, catLabels(m.x, box.w, false));
    o.yAxis = axis({type: "category", data: m.y, inverse: true, axisLine: {show: false}});
    o.visualMap = {min: a, max: b, calculable: false, orient: "horizontal", left: "center", bottom: 0, formatter: function (v) { return AV.short(v); },
                   itemWidth: 10, itemHeight: box.compact ? 90 : 180, text: [AV.short(b), AV.short(a)], textStyle: {color: LAB, fontSize: 11.5}, inRange: {color: ramp}};
    o.series = [{type: "heatmap", id: "s0", data: data, itemStyle: {borderColor: SURFACE, borderWidth: 2, borderRadius: 4},
                 label: {show: !box.compact && n <= 80 && box.w / m.x.length > 40, fontSize: 11.5, formatter: function (p) { return AV.short(p.value[2]); }},
                 emphasis: {itemStyle: {borderColor: "#f1f4f7"}}}];
    return o;
  }

  function gauge(spec, box) {
    var lo = spec.min != null ? spec.min : 0, hi = spec.max != null ? spec.max : Math.max(100, spec.value);
    var o = base(spec, box, false);
    o.series = [{type: "gauge", id: "s0", min: lo, max: hi, startAngle: 215, endAngle: -35, radius: box.w < 480 ? "76%" : "88%", center: ["50%", "58%"],
                 progress: {show: true, width: 14, roundCap: true, itemStyle: {color: AV.color(0)}},
                 axisLine: {roundCap: true, lineStyle: {width: 14, color: [[1, "#152736"]]}},
                 axisTick: {show: false}, splitLine: {length: 5, distance: -24, lineStyle: {color: "#3a4450", width: 1.5}},
                 axisLabel: {distance: -12, color: "#7f8c99", fontSize: 11, formatter: ticks([lo, hi])},
                 pointer: {show: false}, anchor: {show: false}, title: {offsetCenter: [0, "34%"], color: "#a9b6c3", fontSize: 13.5},
                 detail: {valueAnimation: true, offsetCenter: [0, "2%"], fontSize: box.compact ? 28 : 42, fontWeight: 600, color: "#f1f4f7",
                          formatter: function (v) { return AV.fmt(v) + unitOf(spec); }},
                 data: [{value: spec.value, name: spec.y_label || ""}]}];
    return o;
  }

  function sankey(spec, box) {
    var names = [];
    spec.links.forEach(function (l) {
      if (names.indexOf(l.source) < 0) names.push(l.source);
      if (names.indexOf(l.target) < 0) names.push(l.target);
    });
    var o = base(spec, box, false);
    o.tooltip.formatter = function (p) {
      return p.dataType === "edge" ? safe(p.data.source) + " → " + safe(p.data.target) + "<br><b>" + AV.fmt(p.data.value) + safe(unitOf(spec)) + "</b>"
                                   : safe(p.name);
    };
    var sinks = names.filter(function (n) { return !spec.links.some(function (l) { return l.source === n; }); });
    var room = 0;
    sinks.forEach(function (n) { room = Math.max(room, AV.textWidth(String(n), 12)); });
    room = Math.min(room + 14, Math.max(70, box.w * 0.32));
    o.series = [{type: "sankey", id: "s0", left: 6, right: room, top: box.menu ? 44 : 8, bottom: 8, nodeGap: 14, nodeWidth: 12, draggable: false,
                 emphasis: {focus: "adjacency"}, layoutIterations: 48, itemStyle: {borderRadius: 3},
                 data: names.map(function (n, i) { return {name: n, itemStyle: {color: hue(i), borderWidth: 0}}; }),
                 links: spec.links.map(function (l) { return {source: l.source, target: l.target, value: l.value}; }),
                 lineStyle: {color: "gradient", opacity: 0.3, curveness: 0.5},
                 label: {color: INK, fontSize: 12, width: room - 10, overflow: "truncate"}}];
    return {option: o, names: names};
  }

  /* -- items (selection) per type ----------------------------------------------------------- */
  function itemsFor(spec, extra) {
    var k = spec.kind === "chart" ? "chart" : spec.chart;
    if (spec.kind === "chart") {
      return spec.points.map(function (p, i) { return {id: "point-" + i, label: p.label, detail: AV.fmt(p.value) + unitOf(spec)}; });
    }
    if (has(ROWS, k)) {
      var m = spec.categories.length, at = m <= 8 ? spec.categories.map(function (_, i) { return i; }) : [0, Math.floor(m / 2), m - 1];
      return spec.series.map(function (s, i) { return {id: "series-" + i, label: s.name, detail: at.map(function (j) { return spec.categories[j] + " " + AV.fmt(s.values[j]); }).join(" · ") + unitOf(spec)}; });
    }
    if (has(AMOUNTS, k)) {
      var level = k === "pyramid" && spec.items.every(function (x) { return x.value === spec.items[0].value; });
      return spec.items.map(function (x, i) { return {id: "item-" + i, label: x.label, detail: level ? "level " + (i + 1) : AV.fmt(x.value) + unitOf(spec)}; });
    }
    if (k === "matrix_dots") return spec.matrix.y.map(function (y, i) { return {id: "row-" + i, label: y, detail: spec.matrix.x.filter(function (_, j) { return spec.matrix.values[i][j]; }).join(", ") || "none"}; });
    if (spec.samples) return spec.samples.map(function (s, i) { return {id: "row-" + i, label: s.name, detail: s.values.length + " values · median " + AV.fmt(d3.median(s.values)) + unitOf(spec) + " · from " + AV.fmt(d3.min(s.values)) + " to " + AV.fmt(d3.max(s.values))}; });
    if (spec.measures) return spec.measures.map(function (x, i) { return {id: "row-" + i, label: x.label, detail: AV.fmt(x.value) + unitOf(spec) + (x.target != null ? " · target " + AV.fmt(x.target) + unitOf(spec) : "")}; });
    if (spec.sets) {
      var told = function (x) { return (x.size != null ? [AV.fmt(x.size) + unitOf(spec)] : []).concat(x.items || []).join(" · ") || "–"; };
      return spec.sets.map(function (s, i) { return {id: "set-" + i, label: s.name, detail: told(s)}; }).concat((spec.overlaps || []).map(function (o, i) { return {id: "both-" + i, label: o.of.slice().sort().map(function (v) { return spec.sets[v].name; }).join(" + "), detail: told(o)}; }));
    }
    if (spec.tasks) return spec.tasks.map(function (t, i) { return {id: "row-" + i, label: t.label, detail: t.start + " – " + t.end + (t.group ? " · " + t.group : "") + (t.done != null ? " · " + AV.fmt(t.done) + "%" : "")}; });
    if (spec.tiles) return spec.tiles.map(function (t, i) { return {id: "item-" + i, label: t.name, detail: AV.fmt(t.value) + unitOf(spec)}; });
    if (has(PARTS, k) || has(WHOLES, k)) {
      var total = spec.items.reduce(function (a, x) { return a + Math.max(0, x.value); }, 0) || 1;
      return spec.items.map(function (x, i) {
        return {id: "item-" + i, label: x.label, detail: AV.fmt(x.value) + unitOf(spec) + " · " + AV.fmt(100 * Math.max(0, x.value) / total, 1) + "%"};
      });
    }
    if (spec.links) {
      var ends = []; spec.links.forEach(function (l) { [l.source, l.target].forEach(function (x) { if (!has(ends, x)) ends.push(x); }); });
      return ends.map(function (n, i) {
        var out = 0, inn = 0;
        spec.links.forEach(function (l) { if (l.source === n) out += l.value; if (l.target === n) inn += l.value; });
        return {id: "node-" + i, label: n, detail: (inn ? "in " + AV.fmt(inn) + unitOf(spec) : "") + (inn && out ? " · " : "") +
                (out ? "out " + AV.fmt(out) + unitOf(spec) : "")};
      });
    }
    if (spec.groups) {
      var list = [];
      spec.groups.forEach(function (g, gi) {
        g.points.forEach(function (p, pi) {
          if (list.length < 400) list.push({id: "pt-" + gi + "-" + pi, label: p.label || (spec.groups.length > 1 ? g.name : "Point " + (pi + 1)),
                         detail: (spec.x_label || "x") + " " + AV.fmt(p.x) + " · " + (spec.y_label || "y") + " " + AV.fmt(p.y) +
                                 (p.size != null ? " · size " + AV.fmt(p.size) : "")});
        });
      });
      return list;
    }
    if (k === "boxplot") {
      return spec.boxes.map(function (b, i) {
        return {id: "box-" + i, label: b.label, detail: "median " + AV.fmt(b.median) + unitOf(spec) + " · quartiles " + AV.fmt(b.q1) +
                "–" + AV.fmt(b.q3) + " · range " + AV.fmt(b.min) + "–" + AV.fmt(b.max)};
      });
    }
    if (spec.matrix) {
      return spec.matrix.y.map(function (y, i) {
        return {id: "row-" + i, label: y, detail: spec.matrix.x.map(function (x, j) {
          return x + " " + AV.fmt(spec.matrix.values[i][j]); }).join(" · ")};
      });
    }
    if (k === "gauge") return [{id: "value", label: spec.y_label || spec.title, detail: AV.fmt(spec.value) + unitOf(spec)}];
    if (k === "bar_race") {
      return spec.categories.map(function (c, i) {
        var last = spec.frames[spec.frames.length - 1];
        return {id: "cat-" + i, label: c, detail: last.label + ": " + AV.fmt(last.values[i]) + unitOf(spec)};
      });
    }
    return catItems(spec, "cat-");
  }

  /* -- the numbers themselves ---------------------------------------------------------------- */
  function cellsOf(spec, lang) {
    var T = function (s) { return AV.tr(s, lang); }, k = kindOf(spec), d = categorical(spec), u = spec.unit ? " (" + spec.unit + ")" : "";
    if (spec.samples) return {head: ["", T("Values~Valores"), "Min", "Q1", T("Median~Mediana"), "Q3", "Max"], rows: spec.samples.map(function (s, i) { var r = [s.name, s.values.length].concat([0, 0.25, 0.5, 0.75, 1].map(function (p) { return d3.quantile(s.values, p); })); r.item = i; return r; })};
    if (spec.measures) return {head: ["", T("Actual~Realizado") + u, T("Target~Meta") + u, "%"], rows: spec.measures.map(function (x, i) { var r = [x.label, x.value, x.target, x.target ? 100 * x.value / x.target : null]; r.item = i; return r; })};
    if (spec.sets) return {head: ["", T("Size~Tamanho") + u, T("What~O quê")], rows: spec.sets.concat(spec.overlaps || []).map(function (s, i) { var r = [s.name || s.of.map(function (v) { return spec.sets[v].name; }).join(" + "), s.size, (s.items || []).join(", ")]; r.item = i; return r; })};
    if (spec.tasks) return {head: ["", T("Start~Início"), T("End~Fim"), T("Group~Grupo"), T("Done~Feito")], rows: spec.tasks.map(function (t, i) { var r = [t.label, t.start, t.end, t.group, t.done != null ? AV.fmt(t.done) + "%" : null]; r.item = i; return r; })};
    if (spec.tiles) return {head: ["", T("Value~Valor") + u], rows: spec.tiles.map(function (t, i) { var r = [t.name, t.value]; r.item = i; return r; })};
    if (spec.items && has(AMOUNTS, k)) return {head: ["", T("Value~Valor") + u], rows: spec.items.map(function (x, i) { var r = [x.label, x.value]; r.item = i; return r; })};
    if (spec.items && (has(PARTS, k) || has(WHOLES, k))) {
      var total = spec.items.reduce(function (a, x) { return a + Math.max(0, x.value); }, 0) || 1, rows = [];
      spec.items.forEach(function (x, i) { rows.push([x.label, x.value, 100 * Math.max(0, x.value) / total]); rows[rows.length - 1].item = i; (x.children || []).forEach(function (c) { rows.push(["    " + c.label, c.value, 100 * Math.max(0, c.value) / total]); }); });
      return {head: ["", T("Value~Valor") + u, "%"], rows: rows};
    }
    if (spec.groups) {
      var sized = spec.groups.some(function (g) { return g.points.some(function (p) { return p.size != null; }); }), out = [], n = 0;
      spec.groups.forEach(function (g) { g.points.forEach(function (p, i) { var r = [p.label || g.name + " " + (i + 1), p.x, p.y]; if (sized) r.push(p.size); r.item = n++; out.push(r); }); });
      return {head: ["", spec.x_label || "x", spec.y_label || "y"].concat(sized ? [T("Size~Tamanho")] : []), rows: out};
    }
    if (k === "boxplot") return {head: ["", "Min", "Q1", T("Median~Mediana"), "Q3", "Max"], rows: spec.boxes.map(function (b, i) { var r = [b.label, b.min, b.q1, b.median, b.q3, b.max]; r.item = i; return r; })};
    if (spec.matrix) return {head: [""].concat(spec.matrix.x), rows: spec.matrix.y.map(function (y, i) { var r = [y].concat(spec.matrix.values[i]); r.item = i; return r; })};
    if (k === "gauge") return {head: ["", T("Value~Valor") + u], rows: [Object.assign([spec.y_label || spec.title, spec.value], {item: 0})]};
    if (spec.links) return {head: [T("From~De"), T("To~Para"), T("Amount~Quantidade") + u], rows: spec.links.map(function (l) { return [l.source, l.target, l.value]; })};
    if (k === "bar_race") return {head: [""].concat(spec.frames.map(function (f) { return f.label; })), rows: spec.categories.map(function (c, i) { var r = [c].concat(spec.frames.map(function (f) { return f.values[i]; })); r.item = i; return r; })};
    return {head: [spec.x_label || ""].concat(d.series.map(function (s) { return (d.series.length > 1 ? s.name : T("Value~Valor")) + u; })),
            rows: d.cats.map(function (c, i) { var r = [c].concat(d.series.map(function (s) { return s.values[i]; })); r.item = i; return r; })};
  }
  function tableOf(spec, lang, pick) {
    var q = cellsOf(spec, lang), hold = AV.el("div", "av-table av-numbers"), t = AV.el("table"), h = AV.el("tr"), head = AV.el("thead"), body = AV.el("tbody"), trs = {};
    q.head.forEach(function (x, j) { h.appendChild(AV.el("th", j && typeof (q.rows[0] || [])[j] !== "string" ? "num" : "", x)); });
    q.rows.forEach(function (r, i) {
      var tr = AV.el("tr"); tr.style.animationDelay = Math.min(400, i * 18) + "ms";
      r.forEach(function (v, j) { tr.appendChild(AV.el("td", typeof v === "number" ? "num" : "", typeof v === "number" ? AV.fmt(v, j && q.head[j] === "%" ? 1 : undefined) : v == null ? "–" : v)); });
      if (r.item != null) { trs[r.item] = tr; tr.addEventListener("click", function () { pick(r.item); }); }
      body.appendChild(tr);
    });
    head.appendChild(h); t.appendChild(head); t.appendChild(body); hold.appendChild(t);
    hold.mark = function (i) { Object.keys(trs).forEach(function (k) { trs[k].classList.toggle("sel", +k === i); }); if (trs[i]) AV.bring(trs[i]); };
    return hold;
  }

  /* -- the renderer ------------------------------------------------------------------------ */
  function build(spec, box, extra) {
    var k = kindOf(spec);
    switch (k) {
      case "waterfall": return waterfall(spec, box);
      case "pareto": var p = pareto(spec, box); extra.order = p.order; return p.option;
      case "dumbbell": return dumbbell(spec, box);
      case "radar": return radar(spec, box);
      case "polar_bar": return polar(spec, box);
      case "pie": case "donut": case "rose": case "funnel": return pieLike(spec, box, k);
      case "treemap": case "sunburst": return tree(spec, box, k);
      case "scatter": case "trend": case "bubble": case "xy": return scatter(spec, box, k);
      case "boxplot": return boxplot(spec, box);
      case "heatmap": return heatmap(spec, box);
      case "gauge": return gauge(spec, box);
      case "sankey": var s = sankey(spec, box); extra.names = s.names; return s.option;
      case "over_time": return cartesian(spec, box, "line");
      default: return cartesian(spec, box, k);
    }
  }

  function race(chart, spec, body, box, ctx) {
    var frame = 0, playing = !AV.quiet(), timer = null, bar = AV.dock(body, {side: false}).grid, every = [];
    spec.frames.forEach(function (f) { every = every.concat(f.values); });
    function first() {
      var o = base(spec, box, false);
      o.grid = {left: 6, right: 70, top: box.menu ? 44 : 8, bottom: 6, outerBoundsMode: "same", outerBoundsContain: "all"};
      o.xAxis = valueAxis(every, {max: "dataMax"}); o.xAxis.axisLabel.showMaxLabel = false;
      o.yAxis = axis({type: "category", data: spec.categories, inverse: true, animationDuration: 300, animationDurationUpdate: 300,
                      max: Math.min(spec.categories.length, 12) - 1});
      o.animationDuration = 0;
      o.animationDurationUpdate = AV.quiet() ? 0 : 1000;
      o.animationEasing = "linear"; o.animationEasingUpdate = "linear";
      o.graphic = [when()];
      o.series = [{type: "bar", id: "race", realtimeSort: true, data: values(frame), barMaxWidth: 30, itemStyle: {borderRadius: [0, 4, 4, 0]},
                   label: {show: true, position: "right", valueAnimation: true, color: INK, fontSize: 12, formatter: function (p) { return AV.short(p.value); }}}];
      chart.setOption(o, true);
    }
    function when() { return {id: "when", type: "text", right: 14, bottom: 34, style: {text: spec.frames[frame].label, fill: "#ffffff38", font: "600 " + (box.compact ? 28 : 52) + "px " + FONT}}; }
    function values(i) { return spec.frames[i].values.map(function (v, j) { return {value: v, itemStyle: {color: hue(j)}}; }); }
    first();
    var slider = AV.slider(bar, {label: "Frame", min: 0, max: spec.frames.length - 1, step: 1, value: 0,
      fmt: function (v) { return spec.frames[Math.round(v)].label; }, onInput: function (v) { show(Math.round(v)); }});
    slider.parentNode.style.gridColumn = "1/-1";
    var play = AV.playButton(bar, function (on) { playing = on; if (on) { if (frame >= spec.frames.length - 1) show(0); tick(); } });
    if (!playing) { play.set(false); }
    function show(i) {
      frame = i;
      chart.setOption({graphic: [when()], series: [{id: "race", data: values(i)}]});
      slider.value = i; slider.refresh();
    }
    function tick() {
      clearTimeout(timer);
      if (!playing) return;
      timer = setTimeout(function () {
        if (!playing) return;
        if (document.hidden || !ctx.shown()) { tick(); return; }
        if (frame >= spec.frames.length - 1) { playing = false; play.set(false); return; }
        show(frame + 1);
        tick();
      }, 1100);
    }
    tick();
    return {stop: function () { playing = false; play.set(false); clearTimeout(timer); }, restart: function () { show(0); }, back: first, bar: bar, button: play};
  }

  function make(body, spec, ctx) {
    var lang = /[ãõçáéíóúâêô]/i.test(spec.title + " " + spec.summary) ? "pt" : "en", T = function (s) { return AV.tr(s, lang); };
    var holder = AV.el("div", "av-fill"), first = kindOf(spec), form = first, forms = formsOf(spec), sheet = null, shape = null, raceCtl = null, extra = {}, picked = -1;
    body.appendChild(holder);
    var chart = echarts.init(holder, null, {renderer: "svg"});
    function room() { return {w: body.clientWidth || 600, h: body.clientHeight || 400, compact: body.clientWidth < 440, menu: body.clientWidth >= 440 && forms.length > 1, lang: lang}; }
    var box = room(), menu = null;
    if (box.menu) {
      menu = AV.select(AV.tools(body), {options: forms.map(function (f) { return [f, T(NAMES[f])]; }), value: form, onChange: turn});
      menu.title = (spec.why ? T("Drawn this way for: ~Desenhado assim por: ") + spec.why + ". " : "") + T("Another form for the same data~Outra forma para os mesmos dados"); menu.parentNode.classList.add("av-form-pick");
    }
    var items = itemsFor(spec, extra), rowwise = has(ROWS, first);
    if (first === "bar_race") raceCtl = race(chart, spec, body, box, ctx);
    else if (drawn(first, spec)) sketch();
    else chart.setOption(build(spec, box, extra));
    /* The form on screen, drawn by hand. A form told by series cannot pick what is listed by category. */
    function sketch() {
      if (shape) shape.remove();
      shape = AV.drawShape(body, drawn(form, spec), form === first ? spec : dressed(spec, form), box, function (i) { if (has(ROWS, form) === rowwise && items[i]) ctx.select(items[i].id); });
      holder.style.visibility = "hidden";
    }

    /* Another form of the same data: the marks go there themselves, the table fades in over them. */
    function turn(f) {
      if (f === form) return;
      var was = form; form = f;
      if (raceCtl) { var dock = body.querySelector(":scope > .av-dock"); if (dock) dock.hidden = f !== "bar_race"; if (f !== "bar_race") raceCtl.stop(); }
      if (f === "table" || was === "table") {
        AV.morph(function () {
          if (f === "table") { sheet = sheet || tableOf(spec, lang, function (i) { if (items[i]) ctx.select(items[i].id); }); body.appendChild(sheet); holder.style.visibility = "hidden"; if (sheet.mark) sheet.mark(picked); }
          else { if (sheet.parentNode) body.removeChild(sheet); holder.style.visibility = ""; paint(); }
          if (f === "table" && shape) { shape.remove(); shape = null; }
        }, body, AV.tools(body));
      } else if (FAMILY[f] && FAMILY[f] === FAMILY[was]) glide();
      else AV.morph(function () { if (shape) { shape.remove(); shape = null; holder.style.visibility = ""; } chart.clear(); paint(); }, body, AV.tools(body));
    }
    function paint() {
      if (form === "table") return;
      if (drawn(form, spec)) { sketch(); mark(); return; }
      chart.dispatchAction({type: "hideTip"});
      if (form === "bar_race") raceCtl.back(); else chart.setOption(option(), true);
      mark();
    }
    function option() { return build(form === first ? spec : dressed(spec, form), box, extra); }
    function glide() {
      var o = option(); chart.dispatchAction({type: "hideTip"});
      o.series.forEach(function (s) { Object.keys(PLAIN).forEach(function (k) { if (s[k] === undefined) s[k] = PLAIN[k]; }); });
      ["graphic", "dataZoom"].forEach(function (k) { if (!o[k]) o[k] = []; });
      chart.setOption(o, SWAP); mark();
    }
    /* Where item i of the visual stands in the form on screen. */
    function locate(i) {
      if (i < 0) return null;
      if (rowwise) return {seriesIndex: i, dataIndex: spec.categories.length - 1};
      if (first === "matrix_dots" || spec.samples || spec.sets) return null;
      if (form === "pareto" && extra.order) return {seriesIndex: 0, dataIndex: extra.order.indexOf(i)};
      if (form === "waterfall") return {seriesIndex: spec.series[0].values[i] >= 0 ? 1 : 2, dataIndex: i};
      if (has(CLOUDS, form)) { var m = /^pt-(\d+)-(\d+)$/.exec(items[i].id); return {seriesIndex: +m[1], dataIndex: +m[2]}; }
      if (form === "sankey") return {seriesIndex: 0, name: extra.names[i]};
      if (form === "heatmap") return {seriesIndex: 0, dataIndex: i * spec.matrix.x.length};
      if (form === "dumbbell") return {seriesIndex: chart.getOption().series.length - 2, dataIndex: i};
      if (form === "over_time") return {seriesIndex: i, dataIndex: spec.frames.length - 1};
      if (form === "radar") return first === "radar" || spec.series.length > 1 ? {seriesIndex: 0, dataIndex: 0} : {seriesIndex: 0, dataIndex: 0};
      if (has(PARTS, form)) return {seriesIndex: 0, name: items[i].label};
      return {seriesIndex: 0, dataIndex: i};
    }
    function mark() {
      if (form === "table") { if (sheet) sheet.mark(picked); return; }
      if (shape) { shape.mark(has(ROWS, form) === rowwise ? picked : -1); return; }
      var at = locate(picked);
      chart.dispatchAction({type: "downplay"});
      if (!at) return;
      chart.dispatchAction(Object.assign({type: "highlight"}, at));
      chart.dispatchAction(Object.assign({type: "showTip"}, at));
    }
    chart.on("click", function (p) {
      var i = -1;
      if (rowwise) i = p.seriesIndex;
      else if (form === "sankey") { if (p.dataType === "node") i = extra.names.indexOf(p.name); }
      else if (has(CLOUDS, form)) items.forEach(function (x, k) { if (x.id === "pt-" + p.seriesIndex + "-" + p.dataIndex) i = k; });
      else if (has(PARTS, form)) items.forEach(function (x, k) { if (x.label === p.name) i = k; });
      else if (form === "heatmap") i = p.value[1];
      else if (form === "gauge") i = 0;
      else if (form === "pareto" && extra.order) i = extra.order[p.dataIndex];
      else if (form === "over_time") i = p.seriesIndex;
      else if (typeof p.dataIndex === "number") i = p.dataIndex;
      if (items[i]) ctx.select(items[i].id);
    });
    return {
      items: items,
      hint: "Select a mark for its value. " + (spec.kind === "chart" || /bar|line|area|combo|histogram|pareto|waterfall|step/.test(first) ? "Hover to compare." : ""),
      ready: new Promise(function (res) { requestAnimationFrame(function () { res(); }); }),
      chart: chart, about: {lang: lang}, forms: forms, turn: turn,
      focus: function (id) { picked = -1; items.forEach(function (x, i) { if (x.id === id) picked = i; }); mark(); },
      reset: function () {
        picked = -1;
        if (shape) shape.mark(-1);
        else if (form !== "table") { chart.dispatchAction({type: "downplay"}); chart.dispatchAction({type: "hideTip"}); }
        if (form !== first) { if (menu) menu.set(first); turn(first); }
        if (sheet) sheet.mark(-1);
        if (raceCtl) raceCtl.restart();
      },
      resize: function () {
        var now = room();
        if (form !== "bar_race" && form !== "table" && (now.compact !== box.compact || now.menu !== box.menu || Math.abs(now.w - box.w) > box.w * 0.04 || Math.abs(now.h - box.h) > 14)) {
          box = now;
          if (shape) { sketch(); mark(); if (menu) menu.parentNode.hidden = !now.menu; return; }
          // labels and plots are laid out for the room: redo them, in place
          var o = option(); o.animation = false;
          chart.setOption(o, true);
        }
        if (menu) menu.parentNode.hidden = !now.menu;
        chart.resize({animation: {duration: 0}});
      },
      snapshot: function () { return form === first ? {} : {form: form}; },
      dispose: function () { if (raceCtl) raceCtl.stop(); chart.dispose(); }
    };
  }
  AV.chartForms = formsOf;
  AV.shapes = AV.shapes || {};
  AV.chartKit = {hue: hue, along: along, inkOn: inkOn, SEQ: SEQ, DIV: DIV, ticks: ticks, fitText: fitText, niceLo: niceLo, niceHi: niceHi, inOrder: inOrder};
  AV.renderers.chart = make;
  AV.renderers.plot = make;
})();
