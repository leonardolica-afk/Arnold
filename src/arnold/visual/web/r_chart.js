/* Charts: the v1 "chart" (line/bar of the user's values) and every "plot" type, drawn with
 * Apache ECharts (SVG renderer). Options are built here from validated data only; nothing in a
 * spec is ever passed to ECharts as an option, formatter or callback. */
(function () {
  "use strict";
  var AV = window.AV;
  var FONT = '"Segoe UI", Inter, system-ui, sans-serif';
  var AXIS = {
    axisLine: {lineStyle: {color: "#3a4450"}}, axisTick: {show: false},
    axisLabel: {color: "#9fadbb", fontSize: 11.5, hideOverlap: true},
    splitLine: {lineStyle: {color: "#1d242c", type: "dashed"}},
    nameTextStyle: {color: "#8f9dab", fontSize: 11.5}
  };

  function axis(extra) { return Object.assign({}, JSON.parse(JSON.stringify(AXIS)), extra || {}); }
  function grad(color, vertical) {
    return new echarts.graphic.LinearGradient(0, 0, vertical ? 0 : 1, vertical ? 1 : 0,
      [{offset: 0, color: color}, {offset: 1, color: color + "55"}]);
  }
  function areaGrad(color) {
    return new echarts.graphic.LinearGradient(0, 0, 0, 1, [{offset: 0, color: color + "66"}, {offset: 1, color: color + "00"}]);
  }
  function unitOf(spec) { return spec.unit ? " " + spec.unit : ""; }
  function vf(spec) { return function (v) { return typeof v === "number" ? AV.fmt(v) + unitOf(spec) : v; }; }

  /* Padded bounds of a value axis ({min, max} of the data) rounded to a "nice" step, so the axis ends on
     readable ticks a little past the data; give ECharts the same step as the interval. */
  function niceStep(v) { var s = ((v.max - v.min) || Math.abs(v.max) || 1) / 5, m = Math.pow(10, Math.floor(Math.log10(s))), f = s / m;
                         return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * m; }
  function niceLo(v) { var st = niceStep(v), x = Math.floor((v.min - st * 0.4) / st) * st; return v.min >= 0 ? Math.max(0, x) : x; }
  function niceHi(v) { var st = niceStep(v); return Math.ceil((v.max + st * 0.4) / st) * st; }

  function base(spec, compact, legend) {
    return {
      backgroundColor: "transparent", color: AV.PALETTE,
      textStyle: {fontFamily: FONT, color: "#c8d3de"},
      animationDuration: AV.quiet() ? 0 : 1100, animationEasing: "cubicOut",
      animationDurationUpdate: AV.quiet() ? 0 : 500,
      tooltip: {trigger: "item", confine: true, backgroundColor: "#11171ef2", borderColor: "#2f3a46",
                textStyle: {color: "#e9eef4", fontSize: 12.5}, valueFormatter: vf(spec)},
      legend: legend ? {top: 0, type: "scroll", textStyle: {color: "#b7c3cf", fontSize: 11.5}, icon: "roundRect",
                        itemWidth: 12, itemHeight: 8, pageTextStyle: {color: "#9fadbb"}} : {show: false},
      grid: {left: 8, right: compact ? 12 : 20, top: legend ? 38 : 20, bottom: 8,
             outerBoundsMode: "same", outerBoundsContain: "all"}
    };
  }

  /* -- data views shared by several types ---------------------------------------------- */
  function categorical(spec) {
    if (spec.kind === "chart") {
      return {cats: spec.points.map(function (p) { return p.label; }),
              series: [{name: spec.title, values: spec.points.map(function (p) { return p.value; })}]};
    }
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

  function longLabels(cats, width) {
    var widest = 0;
    cats.forEach(function (c) { widest = Math.max(widest, AV.textWidth(String(c), 11.5)); });
    var slot = (width - 72) / Math.max(1, cats.length);
    return widest > 2 * slot - 12;
  }

  /* -- option builders --------------------------------------------------------------------- */
  function cartesian(spec, compact, kind, width) {
    var d = categorical(spec), multi = d.series.length > 1;
    if ((kind === "bar" || kind === "bar_grouped") && d.cats.length <= 16 && longLabels(d.cats, width || 600)) {
      kind = "bar_horizontal";
    }
    var horizontal = kind === "bar_horizontal";
    var o = base(spec, compact, multi);
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: kind.indexOf("bar") === 0 ? "shadow" : "line", lineStyle: {color: "#4b5866"}};
    var catAxis = axis({type: "category", data: d.cats, boundaryGap: kind.indexOf("line") < 0 && kind.indexOf("area") < 0,
                        name: spec.x_label || "", nameLocation: "middle", nameGap: 28});
    var valAxis = axis({type: "value", name: spec.y_label || (spec.unit || ""), axisLabel: {color: "#9fadbb", fontSize: 11.5,
                        formatter: function (v) { return AV.short(v); }}});
    Object.assign(catAxis.axisLabel, catLabels(d.cats, width || 600, horizontal));
    if (horizontal) { catAxis.inverse = true; catAxis.nameGap = 8; o.xAxis = valAxis; o.yAxis = catAxis; }
    else { o.xAxis = catAxis; o.yAxis = valAxis; }
    var few = d.cats.length <= 12 && !compact;
    if (few && !multi && kind.indexOf("bar") === 0) valAxis.boundaryGap = [0, "14%"];
    o.series = d.series.map(function (s, i) {
      var color = AV.color(i);
      var isLine = kind === "line" || kind === "area" || kind === "area_stacked" || (kind === "combo" && i > 0);
      var data = s.values;
      if (!isLine) {
        data = s.values.map(function (v) {
          return typeof v === "number" && v < 0 ? {value: v, label: {position: horizontal ? "left" : "bottom"}} : v;
        });
      }
      var ser = {name: s.name, data: data, type: isLine ? "line" : "bar", emphasis: {focus: "series"}};
      if (isLine) {
        Object.assign(ser, {smooth: 0.25, symbol: "circle", symbolSize: d.cats.length > 40 ? 0 : 7,
                            showSymbol: d.cats.length <= 40, lineStyle: {width: 2.6, color: color},
                            itemStyle: {color: color, borderColor: "#0b0f13", borderWidth: 1.5}});
        if (kind === "area" || kind === "area_stacked" || (!multi && kind === "line")) {
          ser.areaStyle = {color: areaGrad(color), opacity: kind === "line" ? 0.6 : 1};
        }
        if (kind === "area_stacked") ser.stack = "total";
        // a combo's line is named by the legend and its own axis: an end label would sit on the last bar
        if (multi && !compact && kind !== "combo") ser.endLabel = {show: true, formatter: s.name, color: color, fontSize: 11};
        if (kind === "combo" && needsSecondAxis(d)) ser.yAxisIndex = 1;
      } else {
        // A histogram's bins touch (a thin gap, no width cap): its shape is the message, not each bar.
        var hist = kind === "histogram";
        Object.assign(ser, {barCategoryGap: hist ? "2%" : "28%",
                            itemStyle: {borderRadius: hist ? [3, 3, 0, 0] : horizontal ? [0, 6, 6, 0] : [6, 6, 0, 0],
                                        color: grad(color, !horizontal)},
                            label: {show: few && !multi, position: horizontal ? "right" : "top", color: "#c9d6e2",
                                    fontSize: 11, formatter: function (p) { return AV.short(p.value); }}});
        if (!hist) ser.barMaxWidth = 46;
        if (kind === "bar_stacked") { ser.stack = "total"; ser.itemStyle.borderRadius = 0; }
      }
      return ser;
    });
    if (multi && !compact && o.series.some(function (x) { return x.endLabel; })) {
      var longest = 0;
      d.series.forEach(function (x) { longest = Math.max(longest, AV.textWidth(String(x.name), 11)); });
      o.grid.right = Math.min(160, Math.max(o.grid.right, longest + 14));
    }
    if (kind === "combo" && needsSecondAxis(d)) {
      o.yAxis = [valAxis, axis({type: "value", splitLine: {show: false}, name: d.series[1] ? d.series[1].name : "",
                                axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}})];
    }
    if (d.cats.length > 24 && !horizontal) o.dataZoom = [{type: "inside", throttle: 30}];
    return o;
  }
  function needsSecondAxis(d) {
    if (d.series.length < 2) return false;
    function span(s) { return Math.max.apply(null, s.values.map(Math.abs)) || 1; }
    var r = span(d.series[0]) / span(d.series[1]);
    return r > 5 || r < 0.2;
  }

  function waterfall(spec, compact) {
    var d = categorical(spec), deltas = d.series[0].values, run = 0, baseV = [], up = [], down = [];
    deltas.forEach(function (v) {
      if (v >= 0) { baseV.push(run); up.push(v); down.push("-"); } else { baseV.push(run + v); up.push("-"); down.push(-v); }
      run += v;
    });
    var o = base(spec, compact, false);
    o.tooltip.trigger = "axis";
    o.tooltip.formatter = function (ps) {
      var i = ps[0].dataIndex;
      return d.cats[i] + "<br>" + (deltas[i] >= 0 ? "+" : "") + AV.fmt(deltas[i]) + unitOf(spec);
    };
    o.xAxis = axis({type: "category", data: d.cats});
    o.yAxis = axis({type: "value", axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}});
    var lab = {show: !compact && d.cats.length <= 14, position: "top", color: "#c9d6e2", fontSize: 11};
    o.series = [
      {type: "bar", stack: "w", data: baseV, itemStyle: {color: "transparent"}, emphasis: {disabled: true}, silent: true},
      {type: "bar", stack: "w", name: "Increase", data: up, barMaxWidth: 46, itemStyle: {color: "#5ee0a0", borderRadius: [4, 4, 0, 0]},
       label: Object.assign({formatter: function (p) { return "+" + AV.short(p.value); }}, lab)},
      {type: "bar", stack: "w", name: "Decrease", data: down, barMaxWidth: 46, itemStyle: {color: "#ff8f8f", borderRadius: [4, 4, 0, 0]},
       label: Object.assign({formatter: function (p) { return "−" + AV.short(p.value); }}, lab)}
    ];
    return o;
  }

  function pareto(spec, compact) {
    var d = categorical(spec), pairs = d.cats.map(function (c, i) { return [c, d.series[0].values[i]]; });
    pairs.sort(function (a, b) { return b[1] - a[1]; });
    var total = pairs.reduce(function (a, p) { return a + Math.max(0, p[1]); }, 0) || 1, acc = 0;
    var cum = pairs.map(function (p) { acc += Math.max(0, p[1]); return +(100 * acc / total).toFixed(1); });
    var o = base(spec, compact, true);
    o.tooltip.trigger = "axis";
    o.xAxis = axis({type: "category", data: pairs.map(function (p) { return p[0]; })});
    o.yAxis = [axis({type: "value", axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}}),
               axis({type: "value", min: 0, max: 100, splitLine: {show: false}, axisLabel: {color: "#9fadbb", formatter: "{value}%"}})];
    o.series = [
      {type: "bar", name: d.series[0].name, data: pairs.map(function (p) { return p[1]; }), barMaxWidth: 46,
       itemStyle: {color: grad(AV.color(0), true), borderRadius: [6, 6, 0, 0]}},
      {type: "line", name: "Cumulative %", yAxisIndex: 1, data: cum, smooth: 0.2, symbolSize: 6,
       lineStyle: {color: AV.color(3), width: 2.4}, itemStyle: {color: AV.color(3)},
       tooltip: {valueFormatter: function (v) { return v + "%"; }},
       markLine: {silent: true, symbol: "none", lineStyle: {color: "#ffffff40", type: "dashed"},
                  data: [{yAxis: 80}], label: {formatter: "80%", color: "#9fadbb", position: "insideStartTop"}}}
    ];
    return {option: o, order: pairs.map(function (p) { return d.cats.indexOf(p[0]); })};
  }

  function dumbbell(spec, compact) {
    var d = categorical(spec), a = d.series[0], b = d.series[1] || d.series[0];
    var o = base(spec, compact, true);
    o.tooltip.trigger = "axis";
    o.tooltip.axisPointer = {type: "shadow"};
    o.yAxis = axis({type: "category", data: d.cats, inverse: true});
    var every = a.values.concat(b.values), span = {min: Math.min.apply(null, every), max: Math.max.apply(null, every)};
    // padded ends on whole steps: a dot on the first or last value sat on the axis line, against its label
    o.xAxis = axis({type: "value", scale: true, min: niceLo(span), max: niceHi(span), interval: niceStep(span),
                    axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}});
    var lo = d.cats.map(function (_, i) { return Math.min(a.values[i], b.values[i]); });
    var gap = d.cats.map(function (_, i) { return Math.abs(a.values[i] - b.values[i]); });
    var minAll = Math.min.apply(null, lo);
    o.series = [
      {type: "bar", stack: "d", data: lo.map(function (v) { return v - Math.min(0, minAll); }), silent: true,
       itemStyle: {color: "transparent"}, tooltip: {show: false}, barWidth: 4},
      {type: "bar", stack: "d", data: gap, silent: true, itemStyle: {color: "#4a5866", borderRadius: 2}, tooltip: {show: false}, barWidth: 4},
      {type: "scatter", name: a.name, data: a.values, symbolSize: 13, itemStyle: {color: AV.color(0)}, z: 3},
      {type: "scatter", name: b.name, data: b.values, symbolSize: 13, itemStyle: {color: AV.color(1)}, z: 3}
    ];
    if (minAll < 0) o.series = o.series.slice(2);       // offset bars cannot cross zero: points only
    return o;
  }

  function radar(spec, compact, width) {
    var d = categorical(spec), max = 0;
    d.series.forEach(function (s) { s.values.forEach(function (v) { max = Math.max(max, v); }); });
    var o = base(spec, compact, d.series.length > 1);
    var small = (width || 600) < 640, tiny = (width || 600) < 380;
    var every = Math.ceil(d.cats.length / (tiny ? 10 : 16)), shown = {};          // many spokes: name every k-th
    d.cats.forEach(function (c, i) { if (i % every === 0) shown[c] = true; });
    var namePx = tiny ? 56 : small ? 72 : 110;
    o.radar = {indicator: d.cats.map(function (c) { return {name: c, max: max * 1.12 || 1}; }),
               radius: tiny ? "44%" : small ? "54%" : "66%",
               center: ["50%", d.series.length > 1 ? "56%" : "52%"],
               axisName: {color: "#b7c3cf", fontSize: tiny ? 10.5 : 11.5,
                          formatter: function (n) { return shown[n] ? fitText(n, namePx, tiny ? 10.5 : 11.5) : ""; }},
               splitArea: {areaStyle: {color: ["#ffffff04", "#ffffff08"]}},
               splitLine: {lineStyle: {color: "#2a333d"}}, axisLine: {lineStyle: {color: "#2a333d"}}};
    o.series = [{type: "radar", emphasis: {focus: "series"}, data: d.series.map(function (s, i) {
      return {name: s.name, value: s.values, symbolSize: 5, lineStyle: {width: 2, color: AV.color(i)},
              itemStyle: {color: AV.color(i)}, areaStyle: {color: AV.color(i) + "33"}};
    })}];
    return o;
  }

  function polar(spec, compact) {
    var d = categorical(spec);
    var o = base(spec, compact, d.series.length > 1);
    o.polar = {radius: [24, "78%"], center: ["50%", "54%"]};
    o.polar = {radius: [24, compact ? "66%" : "72%"], center: ["50%", "54%"]};
    o.angleAxis = {type: "category", data: d.cats, axisLabel: {color: "#9fadbb", fontSize: 11, width: 90, overflow: "truncate",
                   hideOverlap: true}, axisLine: {lineStyle: {color: "#2a333d"}}};
    o.radiusAxis = {axisLabel: {color: "#7f8c99", fontSize: 10, hideOverlap: true, formatter: function (v) { return AV.short(v); }},
                    splitLine: {lineStyle: {color: "#1d242c"}}, axisLine: {show: false}};
    o.series = d.series.map(function (s, i) {
      return {type: "bar", name: s.name, data: s.values, coordinateSystem: "polar", roundCap: true,
              itemStyle: {color: AV.color(i)}, stack: d.series.length > 1 ? "p" : undefined};
    });
    return o;
  }

  function pieLike(spec, compact, kind, width) {
    var items = spec.items.slice(), total = items.reduce(function (a, x) { return a + Math.max(0, x.value); }, 0);
    var o = base(spec, compact, false);
    o.tooltip.formatter = function (p) {
      return p.name + "<br><b>" + AV.fmt(p.value) + unitOf(spec) + "</b>" + (p.percent != null ? " · " + p.percent + "%" : "");
    };
    var data = items.map(function (x, i) { return {name: x.label, value: Math.max(0, x.value), itemStyle: {color: AV.color(i)}}; });
    var outside = items.length > 6 || compact;
    if (kind === "funnel") {
      o.series = [{type: "funnel", data: data.slice().sort(function (a, b) { return b.value - a.value; }), left: "8%", width: "84%",
                   top: 10, bottom: 10, gap: 3, sort: "descending", label: {position: "inside", color: "#f2f6fa", fontWeight: 600,
                   textBorderColor: "#0b0f13", textBorderWidth: 2.5, fontSize: 12, width: Math.max(60, (width || 600) * 0.5), overflow: "truncate",
                   formatter: function (p) { return p.name + "  " + AV.short(p.value); }},
                   itemStyle: {borderColor: "#0b0f13", borderWidth: 1}}];
      return o;
    }
    var ser = {type: "pie", data: data, center: ["50%", "52%"], avoidLabelOverlap: true,
               itemStyle: {borderRadius: 6, borderColor: "#0b0f13", borderWidth: 2},
               label: {color: "#c9d6e2", fontSize: 11.5, position: "outside", alignTo: "labelLine", bleedMargin: 6,
                       width: compact ? 70 : 110, overflow: "break",
                       formatter: function (p) { return p.name + "\n" + p.percent + "%"; }},
               labelLine: {lineStyle: {color: "#4a5866"}}, emphasis: {scale: true, scaleSize: 6}};
    if (kind === "donut") ser.radius = ["46%", "72%"];
    else if (kind === "rose") { ser.radius = ["14%", "74%"]; ser.roseType = "area"; }
    else ser.radius = compact ? "58%" : "66%";
    if ((width || 600) < 640 && !compact) {            // small panel: room for the outside labels
      ser.radius = kind === "donut" ? ["36%", "56%"] : kind === "rose" ? ["12%", "58%"] : "52%";
      ser.label.width = 80;
    }
    if (compact) { ser.label.show = items.length <= 5; ser.radius = kind === "donut" ? ["36%", "56%"] : kind === "rose" ? ["12%", "56%"] : "50%"; }
    o.series = [ser];
    if (kind === "donut") {
      o.graphic = [{type: "text", left: "center", top: "middle", style: {text: AV.short(total) + (spec.unit ? "\n" + spec.unit : ""),
                    fill: "#eaf3fb", font: "500 20px " + FONT, align: "center"}}];
    }
    return o;
  }

  function tree(spec, compact, kind) {
    var data = spec.items.map(function (x, i) {
      var node = {name: x.label, value: Math.max(0, x.value), itemStyle: {color: AV.color(i)}};
      if (x.children) node.children = x.children.map(function (c) { return {name: c.label, value: Math.max(0, c.value)}; });
      return node;
    });
    var o = base(spec, compact, false);
    o.tooltip.formatter = function (p) { return p.name + "<br><b>" + AV.fmt(p.value) + unitOf(spec) + "</b>"; };
    if (kind === "treemap") {
      o.series = [{type: "treemap", data: data, roam: false, nodeClick: false, breadcrumb: {show: false}, top: 4, left: 4, right: 4, bottom: 4,
                   label: {color: "#0b0f13", fontWeight: 600, fontSize: 12}, upperLabel: {show: true, height: 22, color: "#0b0f13", fontWeight: 600},
                   itemStyle: {borderColor: "#0b0f13", borderWidth: 2, gapWidth: 2, borderRadius: 4},
                   levels: [{itemStyle: {borderWidth: 3, gapWidth: 3}}, {colorSaturation: [0.35, 0.6], itemStyle: {gapWidth: 1}}]}];
    } else {
      o.series = [{type: "sunburst", data: data, radius: [0, "88%"], center: ["50%", "52%"], nodeClick: false,
                   itemStyle: {borderColor: "#0b0f13", borderWidth: 2},
                   label: {color: "#0b0f13", fontSize: 11, minAngle: 8}, emphasis: {focus: "ancestor"},
                   levels: [{}, {r0: "18%", r: "58%", label: {rotate: "tangential"}}, {r0: "58%", r: "88%", label: {position: "outside", color: "#c9d6e2"}}]}];
    }
    return o;
  }

  function scatter(spec, compact, kind) {
    var maxSize = 0;
    spec.groups.forEach(function (g) { g.points.forEach(function (p) { if (p.size != null) maxSize = Math.max(maxSize, Math.abs(p.size)); }); });
    var o = base(spec, compact, spec.groups.length > 1);
    o.tooltip.formatter = function (p) {
      var pt = spec.groups[p.seriesIndex].points[p.dataIndex];
      return (pt.label ? "<b>" + pt.label + "</b><br>" : "") + (spec.x_label || "x") + ": " + AV.fmt(pt.x) + "<br>" +
             (spec.y_label || "y") + ": " + AV.fmt(pt.y) + (pt.size != null ? "<br>size: " + AV.fmt(pt.size) : "");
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
    o.xAxis = axis({type: lx ? "log" : "value", logBase: 10, scale: true, name: lx ? lx.name : spec.x_label || "",
                    nameLocation: "middle", nameGap: 26, min: lx ? undefined : lo(ex), max: lx ? undefined : hi(ex),
                    interval: lx ? undefined : step(ex),
                    axisLabel: {color: "#9fadbb", hideOverlap: true, formatter: function (v) { return AV.short(v); }}});
    o.yAxis = axis({type: ly ? "log" : "value", logBase: 10, scale: true, name: ly ? ly.name : spec.y_label || "",
                    min: ly ? undefined : lo(ey), max: ly ? undefined : hi(ey), interval: ly ? undefined : step(ey),
                    axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}});
    o.grid.bottom = spec.x_label ? 22 : 6;
    o.series = spec.groups.map(function (g, gi) {
      var color = AV.color(gi), line = kind === "xy";
      return {type: line ? "line" : "scatter", name: g.name, emphasis: {focus: "series"},
              data: g.points.map(function (p) { return [p.x, p.y]; }),
              smooth: line ? 0.2 : undefined, showSymbol: line ? g.points.length <= 30 : undefined,
              lineStyle: line ? {width: 2.6, color: color} : undefined,
              symbolSize: function (val, params) {
                if (line) return 6;
                var p = g.points[params.dataIndex];
                if (kind === "bubble" && maxSize > 0 && p.size != null) return 8 + 46 * Math.sqrt(Math.abs(p.size) / maxSize);
                return 11;
              },
              itemStyle: {color: line ? color : color + "cc", borderColor: color, borderWidth: 1},
              label: {show: !compact && !line && g.points.length <= 16, formatter: function (pp) {
                return g.points[pp.dataIndex].label || ""; }, position: "top", color: "#b9c6d2", fontSize: 10.5},
              labelLayout: {hideOverlap: true}};
    });
    if (kind === "xy") {
      o.tooltip.trigger = "axis";
      o.tooltip.formatter = undefined;
      o.xAxis.scale = false;
      delete o.xAxis.min; delete o.xAxis.max; delete o.xAxis.interval;
    }
    return o;
  }

  function boxplot(spec, compact) {
    var o = base(spec, compact, false);
    o.tooltip.formatter = function (p) {
      var b = spec.boxes[p.dataIndex];
      return "<b>" + b.label + "</b><br>max " + AV.fmt(b.max) + "<br>Q3 " + AV.fmt(b.q3) + "<br>median " + AV.fmt(b.median) +
             "<br>Q1 " + AV.fmt(b.q1) + "<br>min " + AV.fmt(b.min) + unitOf(spec);
    };
    o.xAxis = axis({type: "category", data: spec.boxes.map(function (b) { return b.label; })});
    o.yAxis = axis({type: "value", scale: true, name: spec.y_label || spec.unit || ""});
    o.series = [{type: "boxplot", data: spec.boxes.map(function (b) { return [b.min, b.q1, b.median, b.q3, b.max]; }),
                 itemStyle: {color: AV.color(0) + "33", borderColor: AV.color(0), borderWidth: 1.6}, boxWidth: [12, 44]}];
    return o;
  }

  function heatmap(spec, compact) {
    var m = spec.matrix, data = [], lo = Infinity, hi = -Infinity;
    m.values.forEach(function (row, yi) {
      row.forEach(function (v, xi) { data.push([xi, yi, v]); lo = Math.min(lo, v); hi = Math.max(hi, v); });
    });
    var o = base(spec, compact, false);
    o.tooltip.formatter = function (p) { return m.y[p.value[1]] + " · " + m.x[p.value[0]] + "<br><b>" + AV.fmt(p.value[2]) + unitOf(spec) + "</b>"; };
    o.grid = {left: 6, right: 10, top: 10, bottom: 46, containLabel: true};
    o.xAxis = axis({type: "category", data: m.x, splitArea: {show: false}});
    o.yAxis = axis({type: "category", data: m.y, inverse: true});
    o.visualMap = {min: lo, max: hi === lo ? lo + 1 : hi, calculable: false, orient: "horizontal", left: "center", bottom: 0,
                   itemWidth: 10, itemHeight: compact ? 90 : 160, textStyle: {color: "#9fadbb", fontSize: 11},
                   inRange: {color: ["#0f2233", "#1f5f8f", "#7cc4ff", "#ffd27a", "#ff8f6b"]}};
    o.series = [{type: "heatmap", data: data, itemStyle: {borderColor: "#0b0f13", borderWidth: 2, borderRadius: 3},
                 label: {show: !compact && data.length <= 64, color: "#0b0f13", fontSize: 10.5, formatter: function (p) { return AV.short(p.value[2]); }},
                 emphasis: {itemStyle: {borderColor: "#fff"}}}];
    return o;
  }

  function gauge(spec, compact, extraWidth) {
    var lo = spec.min != null ? spec.min : 0, hi = spec.max != null ? spec.max : Math.max(100, spec.value);
    var o = base(spec, compact, false);
    o.series = [{type: "gauge", min: lo, max: hi, startAngle: 215, endAngle: -35, radius: (extraWidth || 600) < 480 ? "76%" : "88%", center: ["50%", "58%"],
                 progress: {show: true, width: 16, roundCap: true, itemStyle: {color: new echarts.graphic.LinearGradient(0, 0, 1, 0,
                   [{offset: 0, color: "#5ee0c4"}, {offset: 1, color: "#7cc4ff"}])}},
                 axisLine: {roundCap: true, lineStyle: {width: 16, color: [[1, "#1b232c"]]}},
                 axisTick: {show: false}, splitLine: {length: 6, distance: -26, lineStyle: {color: "#3a4450", width: 2}},
                 axisLabel: {distance: -10, color: "#7f8c99", fontSize: 10.5, formatter: function (v) { return AV.short(v); }},
                 pointer: {show: false}, anchor: {show: false}, title: {offsetCenter: [0, "34%"], color: "#a9b6c3", fontSize: 13},
                 detail: {valueAnimation: true, offsetCenter: [0, "2%"], fontSize: compact ? 26 : 34, fontWeight: 500, color: "#f0f7ff",
                          formatter: function (v) { return AV.fmt(v) + unitOf(spec); }},
                 data: [{value: spec.value, name: spec.y_label || ""}]}];
    return o;
  }

  function sankey(spec, compact, width) {
    var names = [];
    spec.links.forEach(function (l) {
      if (names.indexOf(l.source) < 0) names.push(l.source);
      if (names.indexOf(l.target) < 0) names.push(l.target);
    });
    var o = base(spec, compact, false);
    o.tooltip.formatter = function (p) {
      return p.dataType === "edge" ? p.data.source + " → " + p.data.target + "<br><b>" + AV.fmt(p.data.value) + unitOf(spec) + "</b>"
                                   : p.name;
    };
    var sinks = names.filter(function (n) { return !spec.links.some(function (l) { return l.source === n; }); });
    var room = 0;
    sinks.forEach(function (n) { room = Math.max(room, AV.textWidth(String(n), 11.5)); });
    room = Math.min(room + 14, Math.max(70, (width || 600) * 0.32));
    o.series = [{type: "sankey", left: 6, right: room, top: 8, bottom: 8, nodeGap: 12, nodeWidth: 14, draggable: false,
                 emphasis: {focus: "adjacency"}, layoutIterations: 48,
                 data: names.map(function (n, i) { return {name: n, itemStyle: {color: AV.color(i), borderWidth: 0}}; }),
                 links: spec.links.map(function (l) { return {source: l.source, target: l.target, value: l.value}; }),
                 lineStyle: {color: "gradient", opacity: 0.32, curveness: 0.5},
                 label: {color: "#c9d6e2", fontSize: 11.5, width: room - 10, overflow: "truncate"}}];
    return {option: o, names: names};
  }

  /* -- items (selection) per type ----------------------------------------------------------- */
  function itemsFor(spec, extra) {
    var k = spec.kind === "chart" ? "chart" : spec.chart;
    if (spec.kind === "chart") {
      return spec.points.map(function (p, i) { return {id: "point-" + i, label: p.label, detail: AV.fmt(p.value) + unitOf(spec)}; });
    }
    if (["pie", "donut", "rose", "funnel", "treemap", "sunburst"].indexOf(k) >= 0) {
      var total = spec.items.reduce(function (a, x) { return a + Math.max(0, x.value); }, 0) || 1;
      return spec.items.map(function (x, i) {
        return {id: "item-" + i, label: x.label, detail: AV.fmt(x.value) + unitOf(spec) + " · " + AV.fmt(100 * Math.max(0, x.value) / total, 1) + "%"};
      });
    }
    if (k === "sankey") {
      return extra.names.map(function (n, i) {
        var out = 0, inn = 0;
        spec.links.forEach(function (l) { if (l.source === n) out += l.value; if (l.target === n) inn += l.value; });
        return {id: "node-" + i, label: n, detail: (inn ? "in " + AV.fmt(inn) + unitOf(spec) : "") + (inn && out ? " · " : "") +
                (out ? "out " + AV.fmt(out) + unitOf(spec) : "")};
      });
    }
    if (k === "scatter" || k === "bubble" || k === "xy") {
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
    if (k === "heatmap") {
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

  /* -- the renderer ------------------------------------------------------------------------ */
  function build(spec, compact, extra) {
    var k = spec.kind === "chart" ? spec.style : spec.chart;
    switch (k) {
      case "waterfall": return waterfall(spec, compact);
      case "pareto": var p = pareto(spec, compact); extra.order = p.order; return p.option;
      case "dumbbell": return dumbbell(spec, compact);
      case "radar": return radar(spec, compact, extra.width);
      case "polar_bar": return polar(spec, compact);
      case "pie": case "donut": case "rose": case "funnel": return pieLike(spec, compact, k, extra.width);
      case "treemap": case "sunburst": return tree(spec, compact, k);
      case "scatter": case "bubble": case "xy": return scatter(spec, compact, k);
      case "boxplot": return boxplot(spec, compact);
      case "heatmap": return heatmap(spec, compact);
      case "gauge": return gauge(spec, compact, extra.width);
      case "sankey": var s = sankey(spec, compact, extra.width); extra.names = s.names; return s.option;
      default: return cartesian(spec, compact, k === "histogram" ? "histogram" : k, extra.width);
    }
  }

  function race(chart, spec, body, compact) {
    var frame = 0, playing = !AV.quiet(), timer = null;
    var bar = AV.controls(body);
    var o = base(spec, compact, false);
    o.grid = {left: 6, right: 70, top: 8, bottom: 6, containLabel: true};
    o.xAxis = axis({type: "value", max: "dataMax", axisLabel: {color: "#9fadbb", formatter: function (v) { return AV.short(v); }}});
    o.yAxis = axis({type: "category", data: spec.categories, inverse: true, animationDuration: 300, animationDurationUpdate: 300,
                    max: Math.min(spec.categories.length, 12) - 1});
    o.animationDuration = 0;
    o.animationDurationUpdate = AV.quiet() ? 0 : 1000;
    o.animationEasing = "linear"; o.animationEasingUpdate = "linear";
    o.graphic = [{type: "text", right: 14, bottom: 10, style: {text: spec.frames[0].label, fill: "#ffffff30", font: "600 " + (compact ? 28 : 44) + "px " + FONT}}];
    o.series = [{type: "bar", realtimeSort: true, data: spec.frames[0].values.map(function (v, i) { return {value: v, itemStyle: {color: AV.color(i)}}; }),
                 barMaxWidth: 34, itemStyle: {borderRadius: [0, 6, 6, 0]},
                 label: {show: true, position: "right", valueAnimation: true, color: "#c9d6e2", fontSize: 11.5,
                         formatter: function (p) { return AV.short(p.value); }}}];
    chart.setOption(o);
    var slider = AV.slider(bar, {label: "Frame", min: 0, max: spec.frames.length - 1, step: 1, value: 0,
      fmt: function (v) { return spec.frames[Math.round(v)].label; }, onInput: function (v) { show(Math.round(v)); }});
    var play = AV.playButton(bar, function (on) { playing = on; if (on) tick(); });
    if (!playing) { play.playing = false; play.textContent = "Play"; }
    function show(i) {
      frame = i;
      chart.setOption({graphic: [{type: "text", style: {text: spec.frames[i].label}}],
                       series: [{data: spec.frames[i].values.map(function (v, j) { return {value: v, itemStyle: {color: AV.color(j)}}; })}]});
      slider.value = i; slider.refresh();
    }
    function tick() {
      clearTimeout(timer);
      if (!playing) return;
      timer = setTimeout(function () {
        if (!playing) return;
        if (frame >= spec.frames.length - 1) { playing = false; play.playing = false; play.textContent = "Play"; return; }
        show(frame + 1);
        tick();
      }, 1100);
    }
    tick();
    return {stop: function () { playing = false; clearTimeout(timer); }, restart: function () { show(0); }};
  }

  function render(body, spec) {
    var holder = AV.el("div", "av-fill");
    body.appendChild(holder);
    var chart = echarts.init(holder, null, {renderer: "svg"});
    var extra = {}, compact = body.clientWidth < 440, isRace = spec.kind === "plot" && spec.chart === "bar_race", raceCtl = null;
    extra.width = body.clientWidth || 600;
    if (isRace) raceCtl = race(chart, spec, body, compact);
    else chart.setOption(build(spec, compact, extra));
    var items = itemsFor(spec, extra);
    var k = spec.kind === "chart" ? spec.style : spec.chart;
    function locate(id) {
      var idx = -1;
      items.forEach(function (x, i) { if (x.id === id) idx = i; });
      if (idx < 0) return null;
      if (k === "pareto" && extra.order) return {seriesIndex: 0, dataIndex: extra.order.indexOf(idx)};
      if (k === "waterfall") return {seriesIndex: spec.series[0].values[idx] >= 0 ? 1 : 2, dataIndex: idx};
      if (k === "scatter" || k === "bubble" || k === "xy") {
        var m = /^pt-(\d+)-(\d+)$/.exec(id);
        return {seriesIndex: +m[1], dataIndex: +m[2]};
      }
      if (k === "sankey") return {seriesIndex: 0, name: extra.names[idx]};
      if (k === "heatmap") return {seriesIndex: 0, dataIndex: idx * spec.matrix.x.length};
      if (k === "dumbbell") return {seriesIndex: chart.getOption().series.length - 2, dataIndex: idx};
      return {seriesIndex: 0, dataIndex: idx};
    }
    return {
      items: items,
      hint: "Select a mark for its value. " + (spec.kind === "chart" || /bar|line|area|combo|histogram|pareto|waterfall/.test(k) ? "Hover to compare." : ""),
      ready: new Promise(function (res) { requestAnimationFrame(function () { res(); }); }),
      chart: chart,
      init: function (ctx) {
        chart.on("click", function (p) {
          var id = null;
          if (spec.kind === "chart") id = "point-" + p.dataIndex;
          else if (k === "sankey" && p.dataType === "node") id = "node-" + extra.names.indexOf(p.name);
          else if (k === "scatter" || k === "bubble" || k === "xy") id = "pt-" + p.seriesIndex + "-" + p.dataIndex;
          else if (["pie", "donut", "rose", "funnel", "treemap", "sunburst"].indexOf(k) >= 0) {
            spec.items.forEach(function (x, i) { if (x.label === p.name) id = "item-" + i; });
          } else if (k === "boxplot") id = "box-" + p.dataIndex;
          else if (k === "heatmap") id = "row-" + p.value[1];
          else if (k === "gauge") id = "value";
          else if (k === "pareto" && extra.order) id = "cat-" + extra.order[p.dataIndex];
          else if (typeof p.dataIndex === "number") id = "cat-" + p.dataIndex;
          if (id) ctx.select(id);
        });
      },
      focus: function (id) {
        var at = locate(id);
        if (!at) return;
        chart.dispatchAction({type: "downplay"});
        chart.dispatchAction(Object.assign({type: "highlight"}, at));
        chart.dispatchAction(Object.assign({type: "showTip"}, at));
      },
      reset: function () {
        chart.dispatchAction({type: "downplay"});
        chart.dispatchAction({type: "hideTip"});
        if (raceCtl) raceCtl.restart();
      },
      resize: function () {
        var now = body.clientWidth < 440, w = body.clientWidth || extra.width;
        if (!isRace && (now !== compact || Math.abs(w - extra.width) > extra.width * 0.12)) {
          compact = now; extra.width = w;                  // labels are laid out for the width: redo them
          chart.setOption(build(spec, compact, extra), true);
        }
        chart.resize({animation: {duration: 0}});
      },
      dispose: function () { if (raceCtl) raceCtl.stop(); chart.dispose(); }
    };
  }

  function make(body, spec, ctx) {
    var inst = render(body, spec);
    inst.init(ctx);
    return inst;
  }
  AV.renderers.chart = make;
  AV.renderers.plot = make;
})();
