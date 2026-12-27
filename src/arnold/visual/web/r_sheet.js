/* A data sheet (Arnold's own): the rows as they are, columns computed by formula, sorting, a filter, the
 * usual statistics of any column, and a chart of the columns the user picks. Formulas are read by AV.expr;
 * an empty or non-numeric cell stays empty (nothing is filled in). */
(function () {
  "use strict";
  var AV = window.AV;
  function letters(n) { return Array.from({length: n}, function (_, i) { return String.fromCharCode(65 + i); }); }
  AV.semantics.sheet = function (spec) {
    var n = spec.columns.length;
    spec.rows.forEach(function (r) { if (r.length !== n) AV.fail("sheet", "has a row with the wrong number of cells"); });
    spec.columns.forEach(function (c, i) {
      if (!("formula" in c)) return;
      var f = AV.expr.compile(c.formula.replace(/^=/, ""), letters(n).concat("row"));
      if (AV.expr.uses(f.tree, String.fromCharCode(65 + i))) AV.fail("sheet", "has a column computed from itself");
    });
  };
  function stats(v) {
    var n = v.length, s = v.slice().sort(function (a, b) { return a - b; }), sum = v.reduce(function (a, b) { return a + b; }, 0), m = sum / n;
    function q(p) { var k = (n - 1) * p, i = Math.floor(k); return s[i] + ((s[i + 1] == null ? s[i] : s[i + 1]) - s[i]) * (k - i); }
    return {n: n, sum: sum, mean: m, median: q(0.5), q1: q(0.25), q3: q(0.75), min: s[0], max: s[n - 1], sd: n > 1 ? Math.sqrt(v.reduce(function (a, b) { return a + (b - m) * (b - m); }, 0) / (n - 1)) : 0};
  }
  AV.statsOf = stats;
  /* The least squares line, with r². */
  function line(P) {
    var n = P.length, mx = 0, my = 0, xy = 0, xx = 0, yy = 0; P.forEach(function (p) { mx += p[0] / n; my += p[1] / n; });
    P.forEach(function (p) { xy += (p[0] - mx) * (p[1] - my); xx += Math.pow(p[0] - mx, 2); yy += Math.pow(p[1] - my, 2); });
    return xx && yy ? {b: xy / xx, a: my - mx * xy / xx, r2: xy * xy / xx / yy} : null;
  }

  AV.renderers.sheet = function (body, spec, ctx) {
    var lang = spec.lang || "en", T = function (s) { return AV.tr(s, lang); }, cols = spec.columns.map(function (c) { return Object.assign({}, c); });
    var data = spec.rows.map(function (r) { return r.slice(); }), order = data.map(function (_, i) { return i; }), sort = null, find = "", sel = null, bars = true, gone = false, chart = null;
    var wrap = AV.el("div", "av-sheet"), top = AV.el("div", "av-sheet-top"), hold = AV.el("div", "av-table av-sheet-hold"), table = AV.el("table"), foot = AV.el("div", "av-sheet-stats"), pic = AV.el("div", "av-sheet-chart"), plot = AV.el("div", "p"), note = AV.el("div", "note");
    [top, hold, foot, pic].forEach(function (x) { wrap.appendChild(x); }); hold.appendChild(table); pic.appendChild(plot); pic.appendChild(note); body.appendChild(wrap);

    /* Computed columns, in an order that lets one use another (a circle stays empty). */
    function compute() {
      var names = letters(cols.length), todo = cols.map(function (c, i) { return i; }).filter(function (i) { return cols[i].formula; });
      var fns = {}; todo.forEach(function (i) { fns[i] = AV.expr.compile(cols[i].formula.replace(/^=/, ""), names.concat("row")); });
      var ready = {}, pass = 0; todo.slice().forEach(function (i) { data.forEach(function (r) { r[i] = null; }); });
      while (todo.length && pass++ < 20) {
        var now = todo.filter(function (i) { return !todo.some(function (j) { return AV.expr.uses(fns[i].tree, names[j]); }); });
        if (!now.length) break;
        now.forEach(function (i) {
          var used = names.map(function (n, k) { return AV.expr.uses(fns[i].tree, n) ? k : -1; }).filter(function (k) { return k >= 0; });
          data.forEach(function (r, k) { if (used.some(function (u) { return typeof r[u] !== "number"; })) return; var v = fns[i].of(r.map(function (x) { return typeof x === "number" ? x : NaN; }).concat(k + 1)); r[i] = isFinite(v) ? v : null; });
          ready[i] = 1;
        });
        todo = todo.filter(function (i) { return !ready[i]; });
      }
    }
    function values(i) { return order.map(function (r) { return data[r][i]; }).filter(function (v) { return typeof v === "number"; }); }
    function numeric(i) { var v = data.map(function (r) { return r[i]; }).filter(function (x) { return x != null; }); return v.length && v.filter(function (x) { return typeof x === "number"; }).length >= v.length * 0.6; }
    function digits(i) { var v = data.map(function (r) { return r[i]; }).filter(function (x) { return typeof x === "number"; }), d = 0; v.slice(0, 80).forEach(function (x) { d = Math.max(d, Math.min(4, (String(+x.toPrecision(10)).split(".")[1] || "").length)); }); return cols[i].formula ? Math.min(d, 2) : d; }
    function show(v, d) { return typeof v === "number" ? (Math.abs(v) >= 1e15 ? v.toExponential(3) : v.toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d}).replace(/,/g, "\u202f").replace(/^-/, "\u2212")) : v == null ? "" : String(v); }
    function arrange() {
      var q = find.trim().toLowerCase();
      order = data.map(function (_, i) { return i; }).filter(function (i) { return !q || data[i].some(function (v) { return v != null && String(v).toLowerCase().indexOf(q) >= 0; }); });
      if (sort) order.sort(function (a, b) { var x = data[a][sort.i], y = data[b][sort.i]; if (x == null || y == null) return x == null ? (y == null ? a - b : 1) : -1; var c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, {numeric: true}); return (c || a - b) * sort.dir; });
    }

    var nodes = {};
    function draw(still) {
      table.textContent = ""; nodes = {};
      var h1 = AV.el("tr"), head = AV.el("thead"), tb = AV.el("tbody"); h1.appendChild(AV.el("th", "no", ""));
      cols.forEach(function (c, i) {
        var th = AV.el("th", numeric(i) ? "num" : ""), b = AV.el("button"), l = AV.el("span", "l", String.fromCharCode(65 + i)), name = AV.el("span", "t", c.name + (c.unit ? " (" + c.unit + ")" : ""));
        b.type = "button"; b.title = c.formula ? "= " + c.formula.replace(/^=/, "") : c.name; b.appendChild(l); b.appendChild(name); if (c.formula) b.appendChild(AV.el("span", "f", "ƒ")); if (sort && sort.i === i) b.appendChild(AV.icon(sort.dir > 0 ? "up" : "down", 13));
        b.addEventListener("click", function () { sort = sort && sort.i === i ? (sort.dir > 0 ? {i: i, dir: -1} : null) : {i: i, dir: 1}; pick(i, true); arrange(); draw(true); chartNow(); });
        th.appendChild(b); h1.appendChild(th); nodes["col-" + i] = th;
      });
      head.appendChild(h1); table.appendChild(head); table.appendChild(tb);
      var span = cols.map(function (_, i) { var v = numeric(i) ? values(i) : []; return v.length ? [Math.min(0, Math.min.apply(null, v)), Math.max(0, Math.max.apply(null, v)), digits(i)] : null; });
      order.forEach(function (r, k) {
        var tr = AV.el("tr"); tr.appendChild(AV.el("td", "no", r + 1));
        data[r].forEach(function (v, i) {
          var td = AV.el("td", span[i] ? "num" : ""); td.textContent = show(v, span[i] ? span[i][2] : 0);
          if (bars && span[i] && typeof v === "number" && span[i][1] > span[i][0]) { var z = -span[i][0] / (span[i][1] - span[i][0]), w = Math.abs(v) / (span[i][1] - span[i][0]); td.style.setProperty("--a", (100 * (v < 0 ? z - w : z)).toFixed(1) + "%"); td.style.setProperty("--b", (100 * (v < 0 ? z : z + w)).toFixed(1) + "%"); td.classList.add("bar"); if (v < 0) td.classList.add("neg"); }
          tr.appendChild(td);
        });
        if (still || k > 40) tr.style.animation = "none", tr.style.opacity = 1; else tr.style.animationDelay = Math.min(400, k * 16) + "ms";
        tr.addEventListener("click", function () { ctx.select("row-" + r); }); tb.appendChild(tr); nodes["row-" + r] = tr;
      });
      if (!order.length) { var e = AV.el("tr"), td = AV.el("td", "none", T("Nothing matches.~Nada encontrado.")); td.colSpan = cols.length + 1; e.style.animation = "none"; e.style.opacity = 1; e.appendChild(td); tb.appendChild(e); }
      mark(); figures();
    }
    var column = -1;
    function pick(i, quiet) { column = i; if (!quiet) { mark(); figures(); } }
    function mark() { Object.keys(nodes).forEach(function (k) { nodes[k].classList.toggle("sel", k === sel || k === "col-" + column); }); }
    function figures() {
      foot.textContent = "";
      var i = column >= 0 && numeric(column) ? column : cols.map(function (_, k) { return k; }).filter(numeric)[0];
      foot.appendChild(AV.el("b", null, order.length + " " + T("rows~linhas")));
      if (i == null) return;
      var v = values(i); if (!v.length) return;
      var s = stats(v), d = Math.max(digits(i), 0), n = AV.el("b", "c", cols[i].name); foot.appendChild(n);
      [["Sum~Soma", s.sum], ["Mean~Média", s.mean], ["Median~Mediana", s.median], ["Min~Mín", s.min], ["Max~Máx", s.max], ["Spread~Desvio", s.sd]].forEach(function (q, k) { var e = AV.el("span"); e.appendChild(document.createTextNode(T(q[0]) + " ")); e.appendChild(AV.el("i", null, show(q[1], k === 1 || k === 5 ? (Math.abs(q[1]) >= 100 ? Math.min(1, d) : Math.min(4, d + 2)) : Math.min(4, d)))); foot.appendChild(e); });
    }

    // -- the chart: any columns, any of three forms --
    compute();
    var numbers = cols.map(function (_, i) { return i; }).filter(numeric), words = cols.map(function (_, i) { return i; }).filter(function (i) { return !numeric(i); });
    var form = spec.chart || (numbers.length ? "bar" : "none"), xs = words.length ? words[0] : numbers.length > 1 ? numbers[0] : -1, ys = numbers.filter(function (i) { return i !== xs; }).sort(function (a, b) { return !!cols[b].formula - !!cols[a].formula || a - b; })[0];     // the first result, or the first figure
    if (form === "scatter" && numbers.length > 1) { xs = numbers[0]; ys = numbers[1]; }
    if (ys == null) form = "none";
    function chartNow() {
      wrap.classList.toggle("plain", form === "none");
      if (form === "none") return;
      if (!chart) { chart = echarts.init(plot, null, {renderer: "canvas"}); chart.on("click", function (p) { if (p.data && p.data.row != null) ctx.select("row-" + p.data.row); }); }
      var o = {backgroundColor: "transparent", textStyle: {fontFamily: AV.FONT, color: "#c8d3de"}, animationDuration: AV.quiet() ? 0 : 600, animationDurationUpdate: AV.quiet() ? 0 : 450, grid: {left: 6, right: 14, top: 30, bottom: 26, outerBoundsMode: "same", outerBoundsContain: "all"},
        tooltip: {trigger: form === "scatter" ? "item" : "axis", confine: true, backgroundColor: "#11171ef2", borderColor: "#2f3a46", textStyle: {color: "#e9eef4", fontSize: 12.5}, valueFormatter: function (v) { return AV.fmt(v) + (cols[ys].unit ? " " + cols[ys].unit : ""); }}};
      var line2 = {lineStyle: {color: "#1d242c"}}, lab = {color: "#9fadbb", fontSize: 11.5, hideOverlap: true, formatter: function (v) { return typeof v === "number" ? AV.short(v) : v; }}, rows = order.filter(function (r) { return typeof data[r][ys] === "number"; });
      var name = function (i) { return cols[i].name + (cols[i].unit ? " (" + cols[i].unit + ")" : ""); };
      note.textContent = "";
      if (form === "scatter" && xs >= 0 && numeric(xs)) {
        var P = rows.filter(function (r) { return typeof data[r][xs] === "number"; }).map(function (r) { return {value: [data[r][xs], data[r][ys]], row: r, name: words.length ? String(data[r][words[0]]) : T("Row ~Linha ") + (r + 1)}; }), fit = P.length > 2 ? line(P.map(function (p) { return p.value; })) : null;
        o.xAxis = {type: "value", scale: true, name: name(xs), nameLocation: "middle", nameGap: 26, nameTextStyle: {color: "#8f9dab", fontSize: 11.5}, axisLine: {lineStyle: {color: "#3a4450"}}, axisLabel: lab, splitLine: line2};
        o.yAxis = {type: "value", scale: true, name: name(ys), nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"}, axisLabel: lab, splitLine: line2};
        o.tooltip.formatter = function (p) { return echarts.format.encodeHTML(p.name) + "<br>" + echarts.format.encodeHTML(name(xs)) + ": <b>" + AV.fmt(p.value[0]) + "</b><br>" + echarts.format.encodeHTML(name(ys)) + ": <b>" + AV.fmt(p.value[1]) + "</b>"; };
        o.series = [{type: "scatter", data: P, symbolSize: P.length > 120 ? 7 : 10, itemStyle: {color: AV.color(0), borderColor: "#0b0f13", borderWidth: 1.5}}];
        if (fit) { var x0 = Math.min.apply(null, P.map(function (p) { return p.value[0]; })), x1 = Math.max.apply(null, P.map(function (p) { return p.value[0]; })); o.series.push({type: "line", silent: true, showSymbol: false, data: [[x0, fit.a + fit.b * x0], [x1, fit.a + fit.b * x1]], lineStyle: {color: "#c7d3de", width: 1.5, opacity: 0.7}, tooltip: {show: false}}); note.textContent = T("Best line: slope ~Melhor reta: inclinação ") + AV.fmt(fit.b) + ", R² " + AV.fixed(fit.r2, 3) + T(". A link, not a cause.~. Uma ligação, não uma causa."); }
      } else {
        o.xAxis = {type: "category", data: rows.map(function (r) { return xs >= 0 ? show(data[r][xs], numeric(xs) ? digits(xs) : 0) : String(r + 1); }), axisLine: {lineStyle: {color: "#3a4450"}}, axisTick: {show: false}, axisLabel: {color: "#9fadbb", fontSize: 11.5, hideOverlap: true, width: 90, overflow: "truncate"}};
        o.yAxis = {type: "value", scale: form === "line", name: name(ys), nameTextStyle: {color: "#8f9dab", fontSize: 11.5, align: "left"}, axisLabel: Object.assign({}, lab, {formatter: function (v) { return AV.short(v); }}), splitLine: line2};
        o.series = [{type: form === "line" ? "line" : "bar", name: cols[ys].name, data: rows.map(function (r) { var v = data[r][ys]; return form === "bar" && v < 0 ? {value: v, row: r, itemStyle: {borderRadius: [0, 0, 4, 4]}} : {value: v, row: r}; }), barMaxWidth: 24, barCategoryGap: "26%", symbolSize: rows.length > 60 ? 0 : 7, showSymbol: rows.length <= 60, lineStyle: {width: 2, color: AV.color(0)}, itemStyle: {color: AV.color(0), borderRadius: form === "bar" ? [4, 4, 0, 0] : 0, borderColor: "#0b0f13", borderWidth: form === "line" ? 1.5 : 0}, large: rows.length > 200}];
      }
      if (spec.illustrative) note.textContent = T("Illustrative figures. ~Números ilustrativos. ") + note.textContent;
      chart.setOption(o, {notMerge: true}); chart.resize();
    }

    // -- the row of tools --
    var seek = document.createElement("input"); seek.type = "text"; seek.className = "av-find"; seek.placeholder = T("Find~Buscar"); seek.setAttribute("aria-label", seek.placeholder); seek.addEventListener("input", function () { find = seek.value; arrange(); draw(true); chartNow(); });
    top.appendChild(seek);
    var pickX = null, pickY = null;
    if (numbers.length) {
      var opts = function (list) { return list.map(function (i) { return [i, cols[i].name]; }); };
      AV.segmented(top, [["none", T("Table~Tabela")], ["bar", T("Bars~Barras")], ["line", T("Line~Linha")]].concat(numbers.length > 1 ? [["scatter", T("Points~Pontos")]] : []), form, function (v) { form = v; if (v === "scatter" && !numeric(xs)) { xs = numbers.filter(function (i) { return i !== ys; })[0]; pickX.set(xs); } AV.morph(function () { chartNow(); }, wrap, top); });
      pickX = AV.select(top, {options: opts(cols.map(function (_, i) { return i; })), value: xs, placeholder: T("Across~Horizontal"), onChange: function (v) { xs = v; chartNow(); }}); pickX.title = T("Across~Horizontal");
      pickY = AV.select(top, {options: opts(numbers), value: ys, onChange: function (v) { ys = v; pick(v); chartNow(); }}); pickY.title = T("Up~Vertical");
    }
    if (cols.length < 14) {
      var add = AV.el("div", "av-f av-f-formula av-newcol"), box = document.createElement("input"), bad = AV.el("em"); box.type = "text"; box.placeholder = "= A * B"; box.maxLength = 120; box.spellcheck = false; box.setAttribute("aria-label", T("New column by formula~Nova coluna por fórmula")); box.title = T("New column by formula: letters are columns, press Enter~Nova coluna por fórmula: letras são colunas, aperte Enter");
      box.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return; e.preventDefault(); e.stopPropagation();
        try { var src = box.value.trim().replace(/^=\s*/, ""); AV.expr.compile(src, letters(cols.length).concat("row")); if (cols.length >= 14) return; cols.push({name: src.length > 24 ? src.slice(0, 23) + "…" : src, formula: src}); data.forEach(function (r) { r.push(null); }); compute(); numbers.push(cols.length - 1); ys = cols.length - 1; pick(ys, true); draw(true); if (form === "none") form = "bar"; chartNow(); box.value = ""; add.classList.remove("bad"); bad.textContent = ""; hold.scrollLeft = 1e6; }
        catch (x) { add.classList.add("bad"); bad.textContent = String(x.message || x).slice(0, 40); }
      });
      add.appendChild(box); add.appendChild(bad); top.appendChild(add);
    }
    AV.toggle(top, {label: T("Bars in cells~Barras nas células"), value: true, onChange: function (v) { bars = v; draw(true); }});
    arrange(); if (ys != null) column = ys; shape(); draw(AV.quiet()); chartNow();
    function shape() { var W = body.clientWidth, H = body.clientHeight; wrap.classList.toggle("side", W >= 860 && W / H > 1.15); wrap.classList.toggle("tight", W < 620 || H < 340); }
    return {
      items: spec.columns.map(function (c, i) { return {id: "col-" + i, label: c.name, detail: c.formula ? "= " + c.formula : c.unit || c.name}; }).concat(spec.rows.map(function (r, i) { return {id: "row-" + i, label: r[0] != null ? String(r[0]) : T("Row ~Linha ") + (i + 1), detail: cols.slice(0, spec.columns.length).map(function (c, k) { return data[i][k] == null ? null : c.name + " " + (typeof data[i][k] === "number" ? AV.fmt(data[i][k]) : data[i][k]); }).filter(Boolean).join(" · ")}; })),
      hint: T("Click a heading to sort, a row for details; type = A * B to add a column.~Clique em um título para ordenar, em uma linha para detalhes; digite = A * B para criar uma coluna."), ready: Promise.resolve(), about: {lang: lang},
      focus: function (id) { sel = id; if (/^col-/.test(id)) pick(+id.slice(4), true); mark(); figures(); if (nodes[id]) nodes[id].scrollIntoView({block: "nearest", inline: "nearest"}); },
      reset: function () { sort = null; find = seek.value = ""; sel = null; arrange(); draw(true); chartNow(); hold.scrollTop = 0; },
      resize: function () { shape(); if (chart && form !== "none") chart.resize(); },
      snapshot: function () { return {sort: sort ? cols[sort.i].name : null, rows: order.length}; },
      dispose: function () { gone = true; if (chart) chart.dispose(); }
    };
  };
})();
