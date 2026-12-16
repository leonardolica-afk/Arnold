/* Infographics in plain HTML/CSS: stat tiles (count-up), a timeline (horizontal when wide,
 * vertical when narrow), a comparison table and proportion waffles. All text is set with
 * textContent; nothing from a spec is parsed as markup. */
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

  AV.renderers.timeline = function (body, spec, ctx) {
    var holder = AV.el("div", "av-fill"), nodes = [], sel = null;
    body.appendChild(holder);
    var items = spec.events.map(function (e, i) { return {id: "event-" + i, label: e.date + " · " + e.label, detail: e.detail}; });
    function draw() {
      holder.textContent = "";
      nodes = [];
      var W = body.clientWidth, H = body.clientHeight, n = spec.events.length;
      var horizontal = W / Math.max(1, n) >= 92 && H >= 200;
      var line = AV.el("div");
      holder.style.overflow = horizontal ? "hidden" : "auto";
      line.style.cssText = horizontal ? "position:absolute;left:6%;right:6%;top:50%;height:2px;background:linear-gradient(90deg,#7cc4ff,#b39dff)"
                                      : "position:absolute;top:8px;bottom:8px;left:22px;width:2px;background:linear-gradient(#7cc4ff,#b39dff)";
      line.style.transformOrigin = horizontal ? "left" : "top";
      if (!AV.quiet()) line.animate([{transform: horizontal ? "scaleX(0)" : "scaleY(0)"}, {transform: "none"}], {duration: 700, easing: "ease-out"});
      holder.appendChild(line);
      spec.events.forEach(function (e, i) {
        var box = AV.el("div"), dot = AV.el("div"), date = AV.el("div", null, e.date), lab = AV.el("div", null, e.label);
        dot.style.cssText = "position:absolute;width:12px;height:12px;border-radius:50%;background:#0b0f13;border:2px solid " + AV.color(i % 2 ? 1 : 0);
        date.style.cssText = "font-size:12px;color:#8fd6ff;font-weight:600;white-space:nowrap";
        lab.style.cssText = "font-size:13px;color:#dce8f3;line-height:1.3";
        if (horizontal) {
          var x = 6 + 88 * (n === 1 ? 0.5 : i / (n - 1)), up = i % 2 === 0, edge = i === 0 ? "translateX(-12%)" : i === n - 1 ? "translateX(-88%)" : "translateX(-50%)";
          dot.style.left = "calc(" + x + "% - 6px)"; dot.style.top = "calc(50% - 6px)";
          box.style.cssText = "position:absolute;width:" + Math.min(170, W / n * 1.7) + "px;transform:" + edge + ";text-align:" + (i === 0 ? "left" : i === n - 1 ? "right" : "center") + ";cursor:pointer;" +
                              "left:" + x + "%;" + (up ? "bottom:calc(50% + 14px)" : "top:calc(50% + 14px)");
        } else {
          dot.style.left = "17px"; dot.style.top = (14 + i * 58) + "px";
          box.style.cssText = "position:absolute;left:44px;right:6px;cursor:pointer;top:" + (8 + i * 58) + "px";
        }
        box.appendChild(date); box.appendChild(lab);
        holder.appendChild(dot); holder.appendChild(box);
        if (!AV.quiet()) {
          [dot, box].forEach(function (el) { el.animate([{opacity: 0}, {opacity: 1}], {duration: 400, delay: 120 + i * 90, fill: "backwards"}); });
        }
        clickable(box, ctx, "event-" + i);
        nodes.push({id: "event-" + i, el: box, dot: dot});
      });
      focus(sel);
    }
    function focus(id) {
      sel = id;
      nodes.forEach(function (nd) {
        var on = nd.id === id;
        nd.dot.style.background = on ? "#8fd6ff" : "#0b0f13";
        nd.el.style.filter = id && !on ? "opacity(.55)" : "none";
      });
    }
    draw();
    var lastW = body.clientWidth;
    return {items: items, hint: "Select an event for details.", ready: Promise.resolve(), focus: focus,
            reset: function () { focus(null); },
            resize: function () { if (Math.abs(body.clientWidth - lastW) > 40) { lastW = body.clientWidth; draw(); } }};
  };

  AV.renderers.compare = function (body, spec, ctx) {
    var holder = AV.el("div", "av-table"), table = AV.el("table"), thead = AV.el("thead"), tbody = AV.el("tbody"), hr = AV.el("tr"), nodes = [];
    hr.appendChild(AV.el("th", null, ""));
    spec.columns.forEach(function (c, i) { var th = AV.el("th", null, c); th.style.color = AV.color(i); hr.appendChild(th); });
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
    return {items: items, hint: "Select a row to compare.", ready: Promise.resolve(),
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
})();
