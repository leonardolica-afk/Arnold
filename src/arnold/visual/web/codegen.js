/* The code underneath a visual (Arnold's own): the same picture in the tools people already use. From a visual's
 * checked data this writes Python (matplotlib, pandas, networkx, SciPy, Manim), Mermaid, LaTeX, three.js, CSV, XYZ
 * or an ICS calendar, as text to read and copy. Nothing written here is ever run by Arnold. */
(function () {
  "use strict";
  var AV = window.AV, GEN = Object.create(null);
  var Q = JSON.stringify;                                       // a JSON string is also a Python and JavaScript string
  function num(v) { return v == null ? "None" : String(+(+v).toPrecision(12)); }
  function list(a, f) { return "[" + a.map(f || function (v) { return typeof v === "string" ? Q(v) : num(v); }).join(", ") + "]"; }
  /* A long list over several lines, so it can be read. */
  function rows(name, a, f) {
    var one = name + " = " + list(a, f); if (one.length <= 88) return [one];
    var out = [name + " = ["], line = "   ";
    a.map(f || function (v) { return typeof v === "string" ? Q(v) : num(v); }).forEach(function (t) { if ((line + " " + t + ",").length > 86) { out.push(line); line = "   "; } line += " " + t + ","; });
    return out.concat(line, "]");
  }
  function cell(v) { var s = v == null ? "" : String(v); return /[",\n;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }
  function csv(head, body) { return {name: "CSV", lang: "csv", lines: [head].concat(body).map(function (r) { return r.map(cell).join(","); })}; }
  function py(lines, note) { return {name: "Python", lang: "python", lines: lines, note: note}; }
  var PLT = ["import matplotlib.pyplot as plt", ""], END = ["plt.tight_layout()", "plt.show()"];
  function axes(spec, y) { return ["ax.set_title(" + Q(spec.title) + ")"].concat(spec.x_label ? ["ax.set_xlabel(" + Q(spec.x_label) + ")"] : [], y || spec.y_label || spec.unit ? ["ax.set_ylabel(" + Q(y || spec.y_label || spec.unit) + ")"] : []); }
  function pyName(s, used) { var n = String(s).normalize("NFD").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "").toLowerCase() || "x"; if (/^\d/.test(n)) n = "n" + n; while (used && used[n]) n += "_"; if (used) used[n] = 1; return n; }

  // -- charts --
  GEN.chart = function (s) {
    var L = s.points.map(function (p) { return p.label; }), V = s.points.map(function (p) { return p.value; });
    return [py(PLT.concat(rows("labels", L), rows("values", V), ["", "fig, ax = plt.subplots(figsize=(9, 5))", s.style === "line" ? "ax.plot(labels, values, marker=\"o\", linewidth=2)" : "ax.bar(labels, values, width=0.6)"], axes(s, s.unit), END)), csv(["label", s.unit || "value"], s.points.map(function (p) { return [p.label, p.value]; }))];
  };
  function plotData(s) {
    if (s.series && s.categories) return csv([s.x_label || "category"].concat(s.series.map(function (x) { return x.name; })), s.categories.map(function (c, i) { return [c].concat(s.series.map(function (x) { return x.values[i]; })); }));
    if (s.items) { var out = []; s.items.forEach(function (it) { out.push([it.label, "", it.value]); (it.children || []).forEach(function (c) { out.push([c.label, it.label, c.value]); }); }); return out.some(function (r) { return r[1]; }) ? csv(["label", "parent", s.unit || "value"], out) : csv(["label", s.unit || "value"], out.map(function (r) { return [r[0], r[2]]; })); }
    if (s.groups) { var P = []; s.groups.forEach(function (g) { g.points.forEach(function (p) { P.push([g.name, p.x, p.y, p.size, p.label]); }); }); return csv(["group", s.x_label || "x", s.y_label || "y", "size", "label"], P); }
    if (s.boxes) return csv(["label", "min", "q1", "median", "q3", "max"], s.boxes.map(function (b) { return [b.label, b.min, b.q1, b.median, b.q3, b.max]; }));
    if (s.matrix) return csv([""].concat(s.matrix.x), s.matrix.y.map(function (y, i) { return [y].concat(s.matrix.values[i]); }));
    if (s.links) return csv(["source", "target", s.unit || "value"], s.links.map(function (l) { return [l.source, l.target, l.value]; }));
    if (s.frames) return csv(["frame"].concat(s.categories), s.frames.map(function (f) { return [f.label].concat(f.values); }));
    if (s.samples) { var M = []; s.samples.forEach(function (g) { g.values.forEach(function (v) { M.push([g.name, v]); }); }); return csv(["group", s.unit || "value"], M); }
    if (s.measures) return csv(["label", "value", "target", "bands"], s.measures.map(function (m) { return [m.label, m.value, m.target, (m.ranges || []).join(" ")]; }));
    if (s.sets) return csv(["set", "size", "items"], s.sets.concat(s.overlaps || []).map(function (x) { return [x.name || x.of.map(function (i) { return s.sets[i].name; }).join(" + "), x.size, (x.items || []).join("; ")]; }));
    if (s.tasks) return csv(["task", "start", "end", "group", "done"], s.tasks.map(function (t) { return [t.label, t.start, t.end, t.group, t.done]; }));
    if (s.tiles) return csv(["code", "name", "column", "row", s.unit || "value"], s.tiles.map(function (t) { return [t.label, t.name, t.col, t.row, t.value]; }));
    return csv(["value", "min", "max"], [[s.value, s.min, s.max]]);
  }
  GEN.plot = function (s) {
    var c = s.chart, out = PLT.slice(), F = "fig, ax = plt.subplots(figsize=(9, 5))";
    if (s.series && s.categories && c !== "radar" && c !== "polar_bar") {
      out = ["import matplotlib.pyplot as plt", "import pandas as pd", ""].concat(rows("index", s.categories), ["df = pd.DataFrame({"], s.series.map(function (x) { return "    " + Q(x.name) + ": " + list(x.values) + ","; }), ["}, index=index)", ""]);
      var one = Q(s.series[0].name);
      if (c === "histogram") out.push("ax = df.plot.bar(width=1.0, edgecolor=\"white\", figsize=(9, 5), legend=False)");
      else if (c === "waterfall") out.push(F, "change = df[" + one + "]", "start = change.cumsum() - change", "colors = [\"tab:green\" if v >= 0 else \"tab:red\" for v in change]", "ax.bar(df.index, change, bottom=start, color=colors)");
      else if (c === "pareto") out.push("df = df.sort_values(" + one + ", ascending=False)", "share = 100 * df[" + one + "].cumsum() / df[" + one + "].sum()", "fig, (ax, below) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)", "ax.bar(df.index, df[" + one + "])", "below.plot(df.index, share, marker=\"o\")", "below.set_ylabel(\"cumulative %\")");
      else if (c === "dumbbell") out.push(F, "a, b = df.columns[:2]", "ax.hlines(df.index, df[a], df[b], color=\"lightgray\", linewidth=3)", "ax.plot(df[a], df.index, \"o\", label=a)", "ax.plot(df[b], df.index, \"o\", label=b)", "ax.legend()");
      else if (c === "lollipop") out.push(F, "ax.hlines(df.index, 0, df[" + one + "], color=\"lightgray\")", "ax.plot(df[" + one + "], df.index, \"o\")", "ax.invert_yaxis()");
      else if (c === "range") out.push(F, "low, high = df.columns[:2]", "ax.bar(df.index, df[high] - df[low], bottom=df[low], width=0.4)");
      else if (c === "slope" || c === "bump" || c === "parallel") out.push(c === "slope" ? "lines = df.T  # one line for each thing, the two moments along the bottom" : c === "bump" ? "lines = df.rank(axis=1, ascending=False)" : "lines = (df.sub(df.min(axis=1), axis=0)).div(df.max(axis=1) - df.min(axis=1), axis=0)  # each measure on its own scale", "ax = lines.plot(marker=\"o\", figsize=(9, 5))", c === "bump" ? "ax.invert_yaxis()" : "ax.grid(axis=\"x\")");
      else if (c === "small_multiples" || c === "horizon") out.push("axes = df.plot(subplots=True, sharey=True, figsize=(9, 8))", "ax = axes[0]");
      else if (c === "bar_percent" || c === "marimekko") out.push("share = 100 * df.div(df.sum(axis=1), axis=0)", c === "marimekko" ? "width = df.sum(axis=1) / df.values.sum()" : "width = 0.6", c === "marimekko" ? "at, bottom = width.cumsum() - width, 0" : "at, bottom = df.index, 0", F, "for name in share:", "    ax.bar(at, share[name], bottom=bottom, width=width, label=name, edgecolor=\"white\"" + (c === "marimekko" ? ", align=\"edge\"" : "") + ")", "    bottom = bottom + share[name]", "ax.legend()");
      else if (c === "population_pyramid") out.push(F, "left, right = df.columns", "ax.barh(df.index, -df[left], label=left)", "ax.barh(df.index, df[right], label=right)", "ax.legend()");
      else if (c === "bar_diverging") out.push("start = -(df.iloc[:, :len(df.columns) // 2].sum(axis=1))", F, "for name in df:", "    ax.barh(df.index, df[name], left=start, label=name)", "    start = start + df[name]", "ax.axvline(0, color=\"black\", linewidth=1)", "ax.legend()");
      else if (c === "stream" || c === "bump_area") out.push(F, "ax.stackplot(df.index, df.T.values, labels=df.columns, baseline=\"wiggle\")", "ax.legend()");
      else if (c === "step") out.push("ax = df.plot(drawstyle=\"steps-post\", figsize=(9, 5))");
      else if (c === "candlestick" || c === "ohlc") out.push("o, h, l, c = (df.iloc[:, k] for k in range(4))", "colors = [\"tab:blue\" if b >= a else \"tab:orange\" for a, b in zip(o, c)]", F, "ax.vlines(df.index, l, h, color=colors)", "ax.bar(df.index, c - o, bottom=o, width=0.6, color=colors)");
      else if (c === "stripes") out.push("fig, ax = plt.subplots(figsize=(10, 3))", "ax.imshow([df[" + one + "]], cmap=\"RdBu_r\", aspect=\"auto\")", "ax.set_yticks([])");
      else if (c === "table_chart") return [{name: "Python", lang: "python", lines: out.concat(["df.style.background_gradient(cmap=\"Blues\")  # in a notebook"])}, plotData(s)];
      else if (c === "radial_bar" || c === "radial_histogram") out.push("import numpy as np", "angle = np.linspace(0, 2 * np.pi, len(df), endpoint=False)", "fig, ax = plt.subplots(subplot_kw={\"projection\": \"polar\"})", "ax.bar(angle, df[" + one + "], width=2 * np.pi / len(df))", "ax.set_theta_zero_location(\"N\")", "ax.set_theta_direction(-1)", "ax.set_xticks(angle, df.index)");
      else if (c === "dot_plot") out.push("ax = df.plot(marker=\"o\", linestyle=\"none\", figsize=(9, 5))");
      else if (c === "combo") out.push("# two measures, two charts: a second scale on one chart misleads", "axes = df.plot(subplots=True, marker=\"o\", figsize=(9, 6))", "ax = axes[0]");
      else out.push("ax = df.plot(kind=" + Q(/^bar_horizontal/.test(c) ? "barh" : /^bar/.test(c) ? "bar" : /^area/.test(c) ? "area" : "line") + (/stacked/.test(c) ? ", stacked=True" : /^area/.test(c) ? ", stacked=False, alpha=0.4" : c === "line" ? ", marker=\"o\"" : "") + ", figsize=(9, 5))");
      return [py(out.concat(axes(s), END)), plotData(s)];
    }
    if (c === "radar" || c === "polar_bar") {
      out = ["import matplotlib.pyplot as plt", "import numpy as np", ""].concat(rows("labels", s.categories), ["angle = np.linspace(0, 2 * np.pi, len(labels), endpoint=False)", "fig, ax = plt.subplots(subplot_kw={\"projection\": \"polar\"})"]);
      s.series.forEach(function (x) { if (c === "radar") out.push("v = " + list(x.values), "ax.plot(np.append(angle, angle[0]), v + v[:1], label=" + Q(x.name) + ")", "ax.fill(angle, v, alpha=0.15)"); else out.push("ax.bar(angle, " + list(x.values) + ", width=0.8 * 2 * np.pi / len(labels), alpha=0.8, label=" + Q(x.name) + ")"); });
      out.push("ax.set_xticks(angle, labels)", "ax.legend()");
    } else if (s.items) {
      var flat = !s.items.some(function (i) { return i.children; }), L = s.items.map(function (i) { return i.label; }), V = s.items.map(function (i) { return i.value; });
      if (/^(proportional|pictogram|pyramid|word_cloud)$/.test(c)) return [py(out.concat(rows("labels", L), rows("values", V), ["", F, "ax.barh(labels, values)", "ax.invert_yaxis()", "ax.set_title(" + Q(s.title) + ")"], END)), plotData(s)];
      if (c === "circle_pack" || c === "dendrogram") c = "treemap";
      if (c === "treemap" || c === "sunburst" || c === "funnel") {
        var names = L.slice(), parent = L.map(function () { return ""; }), values = V.slice(); s.items.forEach(function (i) { (i.children || []).forEach(function (k) { names.push(k.label); parent.push(i.label); values.push(k.value); }); });
        out = ["import plotly.express as px", ""].concat(rows("names", names), flat ? [] : rows("parents", parent), rows("values", values), [""], c === "funnel" ? ["fig = px.funnel(y=names, x=values, title=" + Q(s.title) + ")"] : ["fig = px." + c + "(names=names, " + (flat ? "parents=[\"\"] * len(names)" : "parents=parents") + ", values=values,", "                 branchvalues=\"total\", title=" + Q(s.title) + ")"], ["fig.show()"]);
        return [py(out), plotData(s)];
      }
      out = out.concat(rows("labels", L), rows("values", V), [""]);
      if (c === "rose") out = ["import numpy as np"].concat(out, ["angle = np.linspace(0, 2 * np.pi, len(values), endpoint=False)", "fig, ax = plt.subplots(subplot_kw={\"projection\": \"polar\"})", "ax.bar(angle, values, width=2 * np.pi / len(values), edgecolor=\"white\")", "ax.set_xticks(angle, labels)"]);
      else out.push("fig, ax = plt.subplots()", "ax.pie(values, labels=labels, autopct=\"%.0f%%\", startangle=90, counterclock=False" + (c === "donut" ? "," : ")")), c === "donut" && out.push("       wedgeprops={\"width\": 0.38})");
      out.push("ax.set_title(" + Q(s.title) + ")");
    } else if (s.groups) {
      out.push(F); s.groups.forEach(function (g) {
        out = out.concat(rows("x", g.points.map(function (p) { return p.x; })), rows("y", g.points.map(function (p) { return p.y; }))); var sizes = g.points.some(function (p) { return p.size != null; });
        if (sizes) out = out.concat(rows("size", g.points.map(function (p) { return p.size == null ? 1 : p.size; })));
        out.push(c === "xy" ? "ax.plot(x, y, linewidth=2, label=" + Q(g.name) + ")" : "ax.scatter(x, y, " + (sizes ? "s=[600 * v / max(size) for v in size], alpha=0.6, " : "") + "label=" + Q(g.name) + ")");
      }); out.push("ax.legend()"); out = out.concat(axes(s));
    } else if (s.samples) {
      out.push("groups = {"); s.samples.forEach(function (g) { rows("x", g.values).forEach(function (l, k, a) { out.push(k ? "    " + l + (k === a.length - 1 ? "," : "") : "    " + Q(g.name) + ": " + l.replace("x = ", "") + (a.length === 1 ? "," : "")); }); }); out.push("}", F);
      if (/density|ridgeline|violin/.test(c)) out.push("ax.violinplot(list(groups.values()), showmedians=True)", "ax.set_xticks(range(1, len(groups) + 1), groups)");
      else out.push("for i, (name, values) in enumerate(groups.items()):", c === "barcode" ? "    ax.eventplot(values, lineoffsets=i, linelengths=0.8)" : "    ax.plot(values, [i] * len(values), \"o\", alpha=0.5)", "ax.set_yticks(range(len(groups)), groups)");
      out = out.concat(axes(s, " "));
    } else if (s.measures) out = out.concat(rows("names", s.measures.map(function (m) { return m.label; })), rows("values", s.measures.map(function (m) { return m.value; })), rows("targets", s.measures.map(function (m) { return m.target == null ? null : m.target; })), ["", F, "ax.barh(names, values, height=0.35)", "for i, t in enumerate(targets):", "    if t is not None:", "        ax.plot([t, t], [i - 0.3, i + 0.3], color=\"black\", linewidth=3)", "ax.invert_yaxis()", "ax.set_title(" + Q(s.title) + ")"]);
    else if (s.sets) {
      var V3 = s.sets.length === 3, size = function (of) { var o = of.length === 1 ? s.sets[of[0]] : (s.overlaps || []).filter(function (x) { return x.of.length === of.length && of.every(function (v) { return x.of.indexOf(v) >= 0; }); })[0]; return o && o.size != null ? o.size : of.length === 1 ? 3 : 1; };
      out = ["import matplotlib.pyplot as plt", "from matplotlib_venn import venn" + (V3 ? 3 : 2) + "  # pip install matplotlib-venn", ""].concat(rows("names", s.sets.map(function (x) { return x.name; })), s.sets.concat(s.overlaps || []).filter(function (x) { return x.items; }).map(function (x) { return "# " + (x.name || x.of.map(function (i) { return s.sets[i].name; }).join(" + ")) + ": " + x.items.join("; "); }));
      if (V3) { var abc = size([0, 1, 2]), ab = size([0, 1]) - abc, ac = size([0, 2]) - abc, bc = size([1, 2]) - abc; out.push("# only the first, only the second, both, only the third, and so on", "venn3(subsets=" + list([size([0]) - ab - ac - abc, size([1]) - ab - bc - abc, ab, size([2]) - ac - bc - abc, ac, bc, abc].map(function (v) { return Math.max(0, v); })) + ", set_labels=names)"); }
      else out.push("# only the first, only the second, both", "venn2(subsets=" + list([size([0]) - size([0, 1]), size([1]) - size([0, 1]), size([0, 1])].map(function (v) { return Math.max(0, v); })) + ", set_labels=names)");
      out.push("plt.title(" + Q(s.title) + ")");
    } else if (s.tasks) {
      var dated = /^\d{4}-\d\d/.test(s.tasks[0].start), clock = /:/.test(s.tasks[0].start), when = function (t) { return dated ? Q(/^\d{4}-\d\d$/.test(t) ? t + "-01" : t) : clock ? num(+t.split(":")[0] + t.split(":")[1] / 60) : num(parseFloat(t)); };
      out = (dated ? ["import matplotlib.pyplot as plt", "import pandas as pd", ""] : out).concat(["tasks = ["], s.tasks.map(function (t) { return "    (" + Q(t.label) + ", " + when(t.start) + ", " + when(t.end) + "),"; }), ["]", F, "for name, start, end in tasks:"], dated ? ["    start, end = pd.Timestamp(start), pd.Timestamp(end) + pd.Timedelta(days=1)"] : [], ["    ax.barh(name, end - start, left=start)", "ax.invert_yaxis()", "ax.set_title(" + Q(s.title) + ")"]);
    } else if (s.tiles) out = out.concat(["tiles = ["], s.tiles.map(function (t) { return "    (" + Q(t.label) + ", " + num(t.col) + ", " + num(t.row) + ", " + num(t.value) + "),"; }), ["]", "code, x, y, value = zip(*tiles)", "fig, ax = plt.subplots(figsize=(9, 6))", "dots = ax.scatter(x, y, c=value, marker=\"s\", s=1500, cmap=\"Blues\")", "for c, a, b in zip(code, x, y):", "    ax.text(a, b, c, ha=\"center\", va=\"center\")", "ax.invert_yaxis()", "ax.axis(\"off\")", "fig.colorbar(dots)", "ax.set_title(" + Q(s.title) + ")"]);
    else if (s.boxes) { out.push("boxes = ["); s.boxes.forEach(function (b) { out.push("    dict(label=" + Q(b.label) + ", whislo=" + num(b.min) + ", q1=" + num(b.q1) + ", med=" + num(b.median) + ", q3=" + num(b.q3) + ", whishi=" + num(b.max) + ", fliers=[]),"); }); out = out.concat(["]", F, "ax.bxp(boxes)"], axes(s)); }
    else if (s.matrix) out = out.concat(["values = ["], s.matrix.values.map(function (r) { return "    " + list(r) + ","; }), ["]", F, "image = ax.imshow(values, cmap=\"Blues\", aspect=\"auto\")", "ax.set_xticks(range(" + s.matrix.x.length + "), " + list(s.matrix.x) + ")", "ax.set_yticks(range(" + s.matrix.y.length + "), " + list(s.matrix.y) + ")", "fig.colorbar(image" + (s.unit ? ", label=" + Q(s.unit) : "") + ")"], axes(s));
    else if (s.links) {
      var N = []; s.links.forEach(function (l) { [l.source, l.target].forEach(function (x) { if (N.indexOf(x) < 0) N.push(x); }); });
      out = ["import plotly.graph_objects as go", ""].concat(rows("names", N), ["fig = go.Figure(go.Sankey(", "    node={\"label\": names, \"pad\": 18},", "    link={", "        \"source\": " + list(s.links.map(function (l) { return N.indexOf(l.source); })) + ",", "        \"target\": " + list(s.links.map(function (l) { return N.indexOf(l.target); })) + ",", "        \"value\": " + list(s.links.map(function (l) { return l.value; })) + ",", "    }))", "fig.update_layout(title=" + Q(s.title) + ")", "fig.show()"]); return [py(out), plotData(s)];
    } else if (s.frames) out = ["import matplotlib.pyplot as plt", "from matplotlib.animation import FuncAnimation", ""].concat(rows("names", s.categories), ["frames = ["], s.frames.map(function (f) { return "    (" + Q(f.label) + ", " + list(f.values) + "),"; }), ["]", F, "", "def show(k):", "    label, values = frames[k]", "    order = sorted(range(len(names)), key=lambda i: values[i])", "    ax.clear()", "    ax.barh([names[i] for i in order], [values[i] for i in order])", "    ax.set_title(label)", "", "run = FuncAnimation(fig, show, frames=len(frames), interval=900)"]);
    else out.push("value, low, high = " + num(s.value) + ", " + num(s.min == null ? 0 : s.min) + ", " + num(s.max == null ? 100 : s.max), "fig, ax = plt.subplots(figsize=(7, 1.6))", "ax.barh([0], [high - low], left=low, color=\"lightgray\")", "ax.barh([0], [value - low], left=low)", "ax.set_yticks([])", "ax.set_title(" + Q(s.title) + " + f\": {value:g}\")");
    return [py(out.concat(END)), plotData(s)];
  };

  // -- structure --
  function mer(s) { return '"' + String(s).replace(/"/g, "#quot;") + '"'; }
  GEN.graph = function (s) {
    var id = Object.create(null), SH = {decision: ["{", "}"], start: ["([", "])"], end: ["([", "])"], data: ["[/", "/]"], note: [">", "]"]}, down = s.layout === "flow_down" || s.layout === "tree";
    s.nodes.forEach(function (n, i) { id[n.id] = "n" + (i + 1); });
    var M = ["flowchart " + (down ? "TD" : "LR")].concat(s.nodes.map(function (n) { var b = SH[n.shape] || ["[", "]"]; return "    " + id[n.id] + b[0] + mer(n.label) + b[1]; }), s.edges.map(function (e) { return "    " + id[e.source] + " -->" + (e.label ? "|" + mer(e.label) + "| " : " ") + id[e.target]; }));
    var P = ["import matplotlib.pyplot as plt", "import networkx as nx", "", "G = nx.DiGraph()"].concat(s.nodes.map(function (n) { return "G.add_node(" + Q(n.id) + ", label=" + Q(n.label) + ")"; }), s.edges.map(function (e) { return "G.add_edge(" + Q(e.source) + ", " + Q(e.target) + (e.label ? ", label=" + Q(e.label) : "") + ")"; }),
      ["", "pos = nx.spring_layout(G, seed=7)", "nx.draw(G, pos, labels=nx.get_node_attributes(G, \"label\"),", "        node_color=\"#dbeafe\", node_size=2600, font_size=9)", "nx.draw_networkx_edge_labels(G, pos, nx.get_edge_attributes(G, \"label\"))", "plt.show()"]);
    return [{name: "Mermaid", lang: "mermaid", lines: M}, py(P)];
  };
  GEN.timeline = function (s) {
    var M = ["timeline", "    title " + s.title.replace(/[:#;]/g, " ")], last;
    s.events.forEach(function (e) { if (e.group && e.group !== last) { last = e.group; M.push("    section " + e.group.replace(/[:#;]/g, " ")); } M.push("    " + (e.date + (e.end ? " to " + e.end : "")).replace(/:/g, "h") + " : " + e.label.replace(/[:#;]/g, " ")); });
    return [{name: "Mermaid", lang: "mermaid", lines: M}, csv(["date", "end", "label", "detail", "group"], s.events.map(function (e) { return [e.date, e.end, e.label, e.detail, e.group]; }))];
  };
  GEN.calendar = function (s) {
    function esc(t) { return String(t).replace(/([\\,;])/g, "\\$1"); } function stamp(d, t) { return d.replace(/-/g, "") + (t ? "T" + t.replace(":", "") + "00" : ""); }
    function after(d) { return new Date(Date.parse(d + "T00:00:00Z") + 864e5).toISOString().slice(0, 10); }
    var L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Arnold//Calendar//EN"];
    s.events.forEach(function (e, i) {
      L.push("BEGIN:VEVENT", "UID:" + s.month + "-" + (i + 1) + "@arnold", "DTSTAMP:" + stamp(s.month + "-01", "00:00") + "Z", "SUMMARY:" + esc(e.label));
      if (e.time) { L.push("DTSTART:" + stamp(e.date, e.time)); if (e.until) L.push("DTEND:" + stamp(e.end || e.date, e.until)); } else L.push("DTSTART;VALUE=DATE:" + stamp(e.date), "DTEND;VALUE=DATE:" + stamp(after(e.end || e.date)));
      if (e.detail) L.push("DESCRIPTION:" + esc(e.detail)); if (e.group) L.push("CATEGORIES:" + esc(e.group)); L.push("END:VEVENT");
    });
    return [{name: "ICS", lang: "ics", lines: L.concat("END:VCALENDAR"), note: "Save as events.ics: any calendar application opens it."}, csv(["date", "end", "time", "until", "label", "detail", "group"], s.events.map(function (e) { return [e.date, e.end, e.time, e.until, e.label, e.detail, e.group]; }))];
  };
  GEN.compare = function (s) {
    function bar(t) { return String(t == null ? "" : t).replace(/\|/g, "\\|"); }
    return [{name: "Markdown", lang: "markdown", lines: ["| | " + s.columns.map(bar).join(" | ") + " |", "|" + new Array(s.columns.length + 2).join("---|")].concat(s.rows.map(function (r) { return "| " + bar(r.label) + " | " + s.columns.map(function (_, i) { return bar(r.values[i]); }).join(" | ") + " |"; }))}, csv([""].concat(s.columns), s.rows.map(function (r) { return [r.label].concat(r.values); }))];
  };
  GEN.stats = function (s) { return [csv(["label", "value", "unit", "change"], s.items.map(function (i) { return [i.label, i.value, i.unit, i.delta]; }))]; };
  GEN.proportion = function (s) { return [csv(["label", "percent"], s.items.map(function (i) { return [i.label, i.value]; }))]; };
  GEN.sheet = function (s) {
    var L = s.columns.map(function (_, i) { return String.fromCharCode(65 + i); }), P = ["import numpy as np", "import pandas as pd", "", "df = pd.DataFrame({"], used = {};
    s.columns.forEach(function (c, i) { if (!c.formula) P = P.concat(rows("    " + Q(c.name), s.rows.map(function (r) { return r[i]; })).map(function (l, k, a) { return (k ? "    " : "") + l.replace(" = [", ": [") + (k === a.length - 1 ? "," : ""); })); });
    P.push("})"); s.columns.forEach(function (c, i) { if (!c.formula) return; var t = AV.expr.python(c.formula.replace(/^=/, ""), L.concat("row")); L.forEach(function (l, k) { if (AV.expr.uses(AV.expr.parse(c.formula.replace(/^=/, ""), L.concat("row")), l) && !used[l]) { used[l] = 1; P.push(l + " = df[" + Q(s.columns[k].name) + "]"); } }); if (/\brow\b/.test(t) && !used.row) { used.row = 1; P.push("row = np.arange(1, len(df) + 1)"); } P.push("df[" + Q(c.name) + "] = " + t); });
    var n = s.columns.length, V = s.rows.map(function (r) { return r.slice(0, n); });
    s.columns.forEach(function (c, i) { if (!c.formula) return; var f; try { f = AV.expr.compile(c.formula.replace(/^=/, ""), L.concat("row")); } catch (e) { return; } V.forEach(function (r, k) { var x = f.of(r.map(function (v) { return typeof v === "number" ? v : NaN; }).concat(k + 1)); r[i] = isFinite(x) ? +x.toPrecision(12) : null; }); });
    return [py(P.concat(["print(df.describe())"]), "Letters are the columns, as in the sheet."), csv(s.columns.map(function (c) { return c.name + (c.unit ? " (" + c.unit + ")" : ""); }), V)];
  };

  // -- mathematics --
  GEN.math = function (s) {
    var lines = s.steps.map(function (x, i) { return "  & " + x.tex.replace(/^\s+|\s+$/g, "") + (i < s.steps.length - 1 ? " \\\\" : ""); });
    var P = ["from manim import *", "", "class Derivation(Scene):", "    def construct(self):", "        steps = VGroup("].concat(s.steps.map(function (x) { return "            MathTex(r" + pyRaw(x.tex) + "),"; }), ["        ).arrange(DOWN, buff=0.45)", "        steps.scale_to_fit_height(min(steps.height, 6.5))", "        self.play(Write(steps[0]))", "        for a, b in zip(steps, steps[1:]):", "            self.play(TransformMatchingShapes(a.copy(), b))", "            self.wait(0.6)"]);
    return [{name: "LaTeX", lang: "latex", lines: ["\\begin{align*}"].concat(lines, "\\end{align*}")}, {name: "Manim", lang: "python", lines: P, note: "The same derivation for Manim Community."}].concat(s.plot ? [py(["import numpy as np", "import matplotlib.pyplot as plt", "", "x = np.linspace(" + num(s.plot.from) + ", " + num(s.plot.to) + ", 800)", "plt.plot(x, " + AV.expr.python(s.plot.formula, ["x"]) + ")", "plt.grid(alpha=0.3)", "plt.show()"])] : []);
  };
  function pyRaw(t) { return t.indexOf('"') < 0 ? '"' + t + '"' : "'" + t.replace(/'/g, "\\'") + "'"; }
  var MC = {white: "WHITE", grey: "GRAY", blue: "BLUE_B", amber: "YELLOW_C", teal: "TEAL_B", rose: "PINK", violet: "PURPLE_B", orange: "ORANGE", green: "GREEN_B"};
  GEN.motion = function (s) {
    var P = ["from manim import *", "import numpy as np", "", "class Explained(Scene):", "    def construct(self):"], I = "        ", name = Object.create(null), used = Object.create(null), by = Object.create(null), born = Object.create(null);
    s.objects.forEach(function (o) { by[o.id] = o; name[o.id] = pyName(o.id, used); });
    s.steps.forEach(function (st) { st.actions.forEach(function (a) { if (a.do === "draw" || a.do === "fade_in") born[a.id] = 1; if (a.do === "morph") born[a.to] = 1; }); });
    function at(x, y) { return "[" + num(x || 0) + ", " + num(y || 0) + ", 0]"; }
    s.objects.forEach(function (o) {
      var c = ", color=" + (MC[o.color] || (o.type === "axes" ? "GRAY" : o.type === "text" || o.type === "tex" ? "WHITE" : "BLUE_B")), n = name[o.id], e, on = o.on && by[o.on], put = ".move_to(" + at(o.x, o.y) + ")", fill = o.fill ? ", fill_opacity=0.28" : "";
      if (o.type === "text") e = "Text(" + Q(o.text) + ", font_size=" + num(36 * (o.size || 1)) + c + ")" + put;
      else if (o.type === "tex") e = "MathTex(r" + pyRaw(o.tex) + ", font_size=" + num(48 * (o.size || 1)) + c + ")" + put;
      else if (o.type === "dot") e = !on ? "Dot(" + at(o.x, o.y) + c + ")" : on.type === "axes" ? "Dot(" + name[o.on] + ".c2p(" + num(o.at || 0) + ", 0)" + c + ")" : "Dot(" + name[on.on] + ".i2gp(" + num(o.at || 0) + ", " + name[o.on] + ")" + c + ")";
      else if (o.type === "circle") e = "Circle(radius=" + num(o.r) + c + fill + ")" + put;
      else if (o.type === "rect") e = "Rectangle(width=" + num(o.w) + ", height=" + num(o.h) + c + fill + ")" + put;
      else if (o.type === "line" || o.type === "arrow") e = (o.type === "arrow" ? "Arrow(" : o.dashed ? "DashedLine(" : "Line(") + at(o.x, o.y) + ", " + at(o.x2, o.y2) + (o.type === "arrow" ? ", buff=0" : "") + c + ")";
      else if (o.type === "polygon") { var q = []; for (var i = 0; i < o.points.length; i += 2) q.push(at(o.points[i], o.points[i + 1])); e = "Polygon(" + q.join(", ") + c + fill + ")"; }
      else if (o.type === "axes") e = "Axes(x_range=[" + num(o.from) + ", " + num(o.to) + "], y_range=[" + num(o.low) + ", " + num(o.high) + "], x_length=" + num(o.w) + ", y_length=" + num(o.h) + ")" + put;
      else if (o.type === "curve") e = name[o.on] + ".plot(lambda x: " + AV.expr.python(o.formula, ["x"]) + (o.from != null && o.to != null ? ", x_range=[" + num(o.from) + ", " + num(o.to) + "]" : "") + c + ")";
      else e = name[on.on] + ".get_area(" + name[o.on] + ", x_range=[" + num(o.from) + ", " + num(o.to) + "]" + c + ", opacity=0.28)";
      P.push(I + n + " = " + e);
    });
    var first = s.objects.filter(function (o) { return !o.hidden && !born[o.id]; }).map(function (o) { return name[o.id]; }); if (first.length) P.push(I + "self.add(" + first.join(", ") + ")");
    s.steps.forEach(function (st) {
      P.push("", I + "# " + AV.plainText(st.note)); var batch = [], long = 1;
      function flush() { if (batch.length) P.push(I + "self.play(" + batch.join(", ") + ", run_time=" + num(long) + ")"); batch = []; long = 1; }
      st.actions.forEach(function (a) {
        if (a.after) flush(); var n = name[a.id], d = a.seconds || 1, o = by[a.id];
        if (a.do === "wait") { flush(); P.push(I + "self.wait(" + num(d) + ")"); return; }
        if (a.do === "travel") { flush(); var k = by[o.on], ax = k.type === "axes" ? name[o.on] : name[k.on]; P.push(I + "x = ValueTracker(" + num(o.at || 0) + ")", I + n + ".add_updater(lambda m: m.move_to(" + ax + (k.type === "axes" ? ".c2p(x.get_value(), 0)" : ".i2gp(x.get_value(), " + name[o.on] + ")") + "))", I + "self.play(x.animate.set_value(" + num(a.at) + "), run_time=" + num(d) + ")", I + n + ".clear_updaters()"); return; }
        long = Math.max(batch.length ? long : 0, d);
        batch.push(a.do === "draw" ? (o.type === "text" || o.type === "tex" ? "Write(" : "Create(") + n + ")" : a.do === "fade_in" ? "FadeIn(" + n + ")" : a.do === "fade_out" ? "FadeOut(" + n + ")" : a.do === "move" ? n + ".animate.move_to(" + at(a.x, a.y) + ")" : a.do === "morph" ? (o.type === "tex" && by[a.to].type === "tex" ? "TransformMatchingShapes(" : "ReplacementTransform(") + n + ", " + name[a.to] + ")" : a.do === "turn" ? "Rotate(" + n + ", " + num(a.by) + " * DEGREES)" : a.do === "grow" ? n + ".animate.scale(" + num(a.by) + ")" : a.do === "paint" ? n + ".animate.set_color(" + (MC[a.color] || "WHITE") + ")" : "Indicate(" + n + ")");
      });
      flush(); P.push(I + "self.wait(1)");
    });
    return [{name: "Manim", lang: "python", lines: P, note: "The same scene for Manim Community: save it as scene.py and run manim -pql scene.py Explained."}];
  };
  GEN.logic = function (s) {
    var names = s.inputs.map(function (i) { return i.id; });
    function wrap(t) { return t[0] === "var" || t[0] === "const" ? text(t) : "(" + text(t) + ")"; }
    function text(t) {
      if (t[0] === "var") return t[1];
      if (t[0] === "const") return t[1] ? "True" : "False";
      if (t[0] === "not") return "not " + wrap(t[1]);
      var a = wrap(t[1]), b = wrap(t[2]);
      return {and: a + " and " + b, or: a + " or " + b, xor: a + " != " + b, xnor: a + " == " + b, "<->": a + " == " + b, "->": "not " + a + " or " + b, nand: "not (" + a + " and " + b + ")", nor: "not (" + a + " or " + b + ")"}[t[0]];
    }
    var outs = s.outputs.map(function (_, i) { return "out" + (i + 1); });
    return [py(["from itertools import product", "", "print(" + names.concat(s.outputs.map(function (o) { return o.label; })).map(function (x) { return Q(x); }).join(", ") + ", sep=\"\\t\")", "for " + names.join(", ") + (names.length === 1 ? "," : "") + " in product([False, True], repeat=" + names.length + "):"].concat(
      s.outputs.map(function (o, i) { return "    " + outs[i] + " = " + text(AV.logic.parse(o.formula, names)); }), ["    print(*map(int, (" + names.concat(outs).join(", ") + ")), sep=\"\\t\")"]))];
  };

  // -- places, models, small simulations --
  function places(s) {
    var out = []; if (s.countries) out.push(csv(["country_code", "name", s.unit || "value", "detail"], s.countries.map(function (c) { return [c.id, c.label, c.value, c.detail]; }))); if (s.markers) { var m = csv(["lat", "lon", "name", "detail"], s.markers.map(function (c) { return [c.lat, c.lon, c.label, c.detail]; })); if (out.length) m.name = "Places"; out.push(m); }
    var P = ["import plotly.graph_objects as go", "", "fig = go.Figure()"];
    if (s.markers) P = P.concat(["fig.add_scattergeo(lat=" + list(s.markers.map(function (m) { return m.lat; })) + ",", "                  lon=" + list(s.markers.map(function (m) { return m.lon; })) + ",", "                  text=" + list(s.markers.map(function (m) { return m.label; })) + ", mode=\"markers+text\")"]);
    (s.arcs || []).forEach(function (a) { P.push("fig.add_scattergeo(lat=[" + num(a.from_lat) + ", " + num(a.to_lat) + "], lon=[" + num(a.from_lon) + ", " + num(a.to_lon) + "], mode=\"lines\")"); });
    P.push("fig.update_geos(projection_type=" + Q(s.kind === "globe" ? "orthographic" : "natural earth") + ", showcountries=True)", "fig.update_layout(title=" + Q(s.title) + ")", "fig.show()");
    return (s.markers || s.arcs ? [py(P)] : []).concat(out);
  }
  GEN.globe = GEN.map = places;
  var GEO = {box: "BoxGeometry(1, 1, 1)", cube: "BoxGeometry(1, 1, 1)", cuboid: "BoxGeometry(1.6, 1, 0.8)", sphere: "SphereGeometry(0.5, 48, 32)", cylinder: "CylinderGeometry(0.5, 0.5, 1, 48)", cone: "ConeGeometry(0.5, 1, 48)", torus: "TorusGeometry(0.4, 0.14, 24, 64)", capsule: "CapsuleGeometry(0.3, 0.5, 12, 32)", pyramid: "ConeGeometry(0.6, 1, 4)",
             prism: "CylinderGeometry(0.5, 0.5, 1, 3)", hemisphere: "SphereGeometry(0.5, 48, 24, 0, 2 * Math.PI, 0, Math.PI / 2)", torus_knot: "TorusKnotGeometry(0.35, 0.11, 128, 16)", tetrahedron: "TetrahedronGeometry(0.6)", octahedron: "OctahedronGeometry(0.6)", dodecahedron: "DodecahedronGeometry(0.6)", icosahedron: "IcosahedronGeometry(0.6)"};
  GEN.scene = function (s) {
    if (s.scene === "molecule") return [{name: "XYZ", lang: "xyz", lines: [String(s.molecule.atoms.length), s.molecule.name + " " + s.molecule.formula].concat(s.molecule.atoms.map(function (a) { return a.el + "  " + [a.x, a.y, a.z].map(function (v) { return v.toFixed(4); }).join("  "); })), note: "Coordinates in the XYZ format that chemistry programs read."}];
    if (s.scene === "surface") {
      var f = s.surface, t; try { t = AV.expr.python(f.expression, ["x", "y"]); } catch (e) { return []; }
      return [py(["import numpy as np", "import matplotlib.pyplot as plt", "", "x, y = np.meshgrid(np.linspace(" + num(f.x_min) + ", " + num(f.x_max) + ", 120), np.linspace(" + num(f.y_min) + ", " + num(f.y_max) + ", 120))", "z = " + t + " + 0 * x", "ax = plt.figure().add_subplot(projection=\"3d\")", "ax.plot_surface(x, y, z, cmap=\"Blues\")", "plt.show()"])];
    }
    var parts = s.scene === "model" ? s.parts : s.scene === "shapes" ? s.shapes : null; if (!parts) return [];
    var L = ["import * as THREE from \"three\";", "", "const group = new THREE.Group();", "function part(geometry, color, position, size, turn = [0, 0, 0]) {", "  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color }));", "  mesh.position.set(...position);", "  mesh.scale.set(...size);", "  mesh.rotation.set(...turn.map((d) => (d * Math.PI) / 180));", "  group.add(mesh);", "}"];
    parts.forEach(function (p, i) { L.push("part(new THREE." + GEO[p.shape] + ", " + Q(p.color || AV.color(i)) + ", " + list(p.position || [(i - (parts.length - 1) / 2) * 1.6, 0, 0]) + ", " + list(p.size || [1, 1, 1]) + (p.rotation ? ", " + list(p.rotation) : "") + ");  // " + p.label); });
    return [{name: "three.js", lang: "javascript", lines: L, note: "The same parts as a three.js group."}];
  };
  GEN.sim = function (s) {
    function p(k, d) { return num(s.params[k] == null ? d : s.params[k]); }
    var H = ["import numpy as np", "import matplotlib.pyplot as plt", ""], L = {
      pendulum: ["from scipy.integrate import solve_ivp", "g, length, damping = " + p("gravity", 9.81) + ", " + p("length", 1) + ", " + p("damping", 0.05), "start = np.radians(" + p("angle", 40) + ")", "f = lambda t, y: [y[1], -g / length * np.sin(y[0]) - damping * y[1]]", "s = solve_ivp(f, (0, 20), [start, 0], max_step=0.02)", "plt.plot(s.t, np.degrees(s.y[0]))", "plt.xlabel(\"s\"); plt.ylabel(\"degrees\")"],
      projectile: ["g, speed, angle = " + p("gravity", 9.81) + ", " + p("speed", 20) + ", np.radians(" + p("angle", 45) + ")", "flight = 2 * speed * np.sin(angle) / g", "t = np.linspace(0, flight, 200)", "plt.plot(speed * np.cos(angle) * t, speed * np.sin(angle) * t - g * t**2 / 2)", "plt.xlabel(\"m\"); plt.ylabel(\"m\")"],
      spring: ["from scipy.integrate import solve_ivp", "m, k, c = " + p("mass", 1) + ", " + p("stiffness", 10) + ", " + p("damping", 0.2), "f = lambda t, y: [y[1], -(k * y[0] + c * y[1]) / m]", "s = solve_ivp(f, (0, 20), [" + p("amplitude", 1) + ", 0], max_step=0.02)", "plt.plot(s.t, s.y[0])", "plt.xlabel(\"s\")"],
      double_slit: ["wavelength, separation, slits = " + p("wavelength", 1) + ", " + p("separation", 3) + ", " + p("slits", 2), "angle = np.linspace(-np.pi / 2.2, np.pi / 2.2, 2000)", "phase = np.pi * separation * np.sin(angle) / wavelength", "light = np.cos(phase)**2 if slits == 2 else np.ones_like(angle)", "plt.plot(np.degrees(angle), light)", "plt.xlabel(\"degrees\"); plt.ylabel(\"intensity\")"],
      vectorscope: ["a, b, phase = " + p("freq_x", 3) + ", " + p("freq_y", 2) + ", np.radians(" + p("phase", 90) + ")", "t = np.linspace(0, 2 * np.pi, 4000)", "plt.plot(np.sin(a * t + phase), np.sin(b * t))", "plt.axis(\"equal\")"],
      harmonics: ["n = " + p("harmonics", 9) + "  # how many sine waves", "x = np.linspace(0, 4 * np.pi, 2000)"].concat(s.waveform === "sawtooth" ? ["y = sum(2 / np.pi * (-1)**(k + 1) * np.sin(k * x) / k for k in range(1, n + 1))"] : s.waveform === "triangle" ? ["y = sum(8 / np.pi**2 * (-1)**k * np.sin((2 * k + 1) * x) / (2 * k + 1)**2 for k in range(n))"] : ["y = sum(4 / np.pi * np.sin((2 * k + 1) * x) / (2 * k + 1) for k in range(n))"], ["plt.plot(x, y)"]),
      wave: ["amplitude, frequency, wavelength = " + p("amplitude", 1) + ", " + p("frequency", 1) + ", " + p("wavelength", 1), "x = np.linspace(0, 6, 1000)", "for t in (0, 0.1, 0.2):", "    plt.plot(x, amplitude * np.sin(2 * np.pi * (x / wavelength - frequency * t)), label=f\"t = {t} s\")", "plt.legend()"]}[s.sim];
    return L ? [py(H.concat(L, ["plt.show()"]), "A short Python version of the same physics, with the values the visual opened with.")] : [];
  };
  GEN.code = function (s) { return [{name: s.language || "Code", lang: s.language, lines: s.lines}]; };

  AV.codegen = function (spec) {
    var f = GEN[spec.kind]; if (!f) return [];
    try { return f(spec); } catch (e) { return []; }                      // the engine's own code is still listed
  };
})();
