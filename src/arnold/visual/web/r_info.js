/* Infographics in plain HTML/CSS: stat tiles (count-up), pictures, a comparison table, proportion waffles
 * and code listings (the timeline is in r_time.js). All text is set with textContent; nothing from a spec is
 * parsed as markup. */
(function () {
  "use strict";
  var AV = window.AV;
  function clickable(el, ctx, id) {
    el.tabIndex = 0;
    el.addEventListener("click", function () { ctx.select(id); });
    el.addEventListener("keydown", function (e) { if (e.key === "Enter") ctx.select(id); });
  }
  function markSel(nodes, id) { nodes.forEach(function (n) { n.el.classList.toggle("sel", n.id === id); }); }

  AV.renderers.stats = function (body, spec, ctx) {
    var wrap = AV.el("div", "av-stats"), nodes = [];
    body.appendChild(wrap);
    var items = spec.items.map(function (s, i) {
      var tile = AV.el("div", "av-stat"), v = AV.el("div", "v"), unit = AV.el("span", "u", s.unit || "");
      tile.style.animationDelay = (i * 70) + "ms";
      var num = AV.el("span", null, AV.fmt(s.value));
      v.appendChild(num); v.appendChild(unit); tile.appendChild(v); tile.appendChild(AV.el("div", "l", s.label));
      if (typeof s.delta === "number") {
        tile.appendChild(AV.el("div", "d " + (s.delta >= 0 ? "up" : "down"), (s.delta >= 0 ? "▲ +" : "▼ ") + AV.fmt(s.delta)));
      }
      wrap.appendChild(tile);
      var id = "stat-" + i;
      clickable(tile, ctx, id);
      nodes.push({id: id, el: tile});
      if (!AV.quiet()) {
        var start = performance.now() + i * 70, dur = 900;
        (function tick() {
          var p = Math.min(1, Math.max(0, (performance.now() - start) / dur)), e = 1 - Math.pow(1 - p, 3);
          num.textContent = AV.fmt(s.value * e, Number.isInteger(s.value) && Math.abs(s.value) < 1e6 ? 0 : undefined);
          if (p < 1) requestAnimationFrame(tick); else num.textContent = AV.fmt(s.value);
        })();
      }
      return {id: id, label: s.label, detail: AV.fmt(s.value) + (s.unit ? " " + s.unit : "") +
              (typeof s.delta === "number" ? " (" + (s.delta >= 0 ? "+" : "") + AV.fmt(s.delta) + ")" : "") + (s.detail ? " · " + s.detail : "")};
    });
    return {items: items, hint: "Select a figure for details.", ready: Promise.resolve(),
            focus: function (id) { markSel(nodes, id); }, reset: function () { markSel(nodes, null); }};
  };

  /* Pictures (Wikimedia Commons or generated on this computer). The pixels come from the host as data:
   * URIs keyed by digest (ArnoldViz.setImages); the spec only names digests, captions and credits. */
  AV.renderers.image = function (body, spec, ctx) {
    var wrap = AV.el("div", "av-images n" + spec.images.length), nodes = [], loads = [];
    body.appendChild(wrap);
    var items = spec.images.map(function (im, i) {
      var fig = AV.el("figure", "av-image"), id = "image-" + i, uri = (AV.images || {})[im.ref];
      fig.style.animationDelay = (i * 90) + "ms";
      if (uri) {
        var img = new Image();
        img.alt = im.caption;
        img.decoding = "async";
        loads.push(new Promise(function (res) { img.onload = res; img.onerror = res; }));
        img.src = uri;
        fig.appendChild(img);
      } else {
        fig.appendChild(AV.el("div", "av-image-missing", "This picture is no longer stored on this computer."));
      }
      var cap = AV.el("figcaption");
      cap.appendChild(AV.el("span", "c", im.caption));
      if (im.credit) cap.appendChild(AV.el("span", "cr", im.credit));
      fig.appendChild(cap);
      wrap.appendChild(fig);
      clickable(fig, ctx, id);
      nodes.push({id: id, el: fig});
      return {id: id, label: im.caption.slice(0, 40), detail: im.caption + (im.credit ? " (" + im.credit + ")" : "")};
    });
    return {items: items, hint: "Select a picture for its caption and credit.", ready: Promise.all(loads),
            focus: function (id) { markSel(nodes, id); }, reset: function () { markSel(nodes, null); }};
  };

  AV.renderers.compare = function (body, spec, ctx) {
    var holder = AV.el("div", "av-table"), table = AV.el("table"), thead = AV.el("thead"), tbody = AV.el("tbody"), hr = AV.el("tr"), nodes = [];
    hr.appendChild(AV.el("th", null, ""));
    spec.columns.forEach(function (c) { hr.appendChild(AV.el("th", null, c)); });
    thead.appendChild(hr); table.appendChild(thead); table.appendChild(tbody); holder.appendChild(table); body.appendChild(holder);
    var items = spec.rows.map(function (r, i) {
      var tr = AV.el("tr");
      tr.style.animationDelay = (i * 50) + "ms";
      tr.appendChild(AV.el("td", null, r.label));
      spec.columns.forEach(function (_, j) { tr.appendChild(AV.el("td", null, r.values[j] != null ? r.values[j] : "–")); });
      tbody.appendChild(tr);
      clickable(tr, ctx, "row-" + i);
      nodes.push({id: "row-" + i, el: tr});
      return {id: "row-" + i, label: r.label, detail: spec.columns.map(function (c, j) { return c + ": " + (r.values[j] || "–"); }).join(" · ")};
    });
    /* A few rows are set larger and further apart, so a short comparison fills its stage as a long one does. */
    function fit() {
      var room = holder.clientHeight * 0.96, k;
      if (room < 60) return;
      for (k = 1; k >= 0; k = Math.round((k - 0.1) * 10) / 10) {
        holder.style.setProperty("--fs", (13.5 + 4 * k * Math.min(1, holder.clientWidth / 820)).toFixed(2) + "px");
        holder.style.setProperty("--py", (8 + 17 * k).toFixed(1) + "px");
        if (table.offsetHeight <= room) break;
      }
      holder.style.paddingTop = Math.max(0, (holder.clientHeight - table.offsetHeight) * 0.3 - 6) + "px";
    }
    fit();
    return {items: items, hint: "Select a row to compare.", ready: Promise.resolve(), resize: fit,
            focus: function (id) { markSel(nodes, id); }, reset: function () { markSel(nodes, null); }};
  };

  AV.renderers.proportion = function (body, spec, ctx) {
    var wrap = AV.el("div", "av-waffles"), nodes = [];
    body.appendChild(wrap);
    var items = spec.items.map(function (it, i) {
      var box = AV.el("div", "av-waffle"), grid = AV.el("div", "g"), t = AV.el("div", "t"), filled = Math.round(it.value);
      for (var k = 0; k < 100; k++) {
        var cell = AV.el("i");
        grid.appendChild(cell);
        if (k < filled) {
          if (AV.quiet()) cell.style.background = AV.color(i);
          else (function (c, d) { setTimeout(function () { c.style.background = AV.color(i); }, d); })(cell, 200 + k * 9 + i * 120);
        }
      }
      t.appendChild(AV.el("b", null, AV.fmt(it.value, 1) + "%"));
      t.appendChild(document.createTextNode(it.label));
      box.appendChild(grid); box.appendChild(t); wrap.appendChild(box);
      clickable(box, ctx, "item-" + i);
      nodes.push({id: "item-" + i, el: box});
      return {id: "item-" + i, label: it.label, detail: AV.fmt(it.value, 1) + "%" + (it.detail ? " · " + it.detail : "")};
    });
    return {items: items, hint: "Each square is one percent. Select one for details.", ready: Promise.resolve(),
            focus: function (id) { markSel(nodes, id); }, reset: function () { markSel(nodes, null); }};
  };

  /* A code listing: the lines as written, numbered and lightly coloured (AV.listing). Shown as text only;
     nothing in it is run, parsed as markup or opened as a link. */
  AV.renderers.code = function (body, spec) {
    body.appendChild(AV.listing(spec.lines, spec.language, spec.language));
    return {items: [], hint: spec.lines.length + " lines" + (spec.language ? " of " + spec.language : "") +
            ". Shown as text: select to copy.", ready: Promise.resolve()};
  };
})();
