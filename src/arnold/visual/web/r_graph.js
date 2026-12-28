/* Node graphs: flowcharts, process diagrams, trees, mind maps, cycles and networks, drawn with
 * Cytoscape.js on positions computed here (layered for flows, wrapped when a chain is long,
 * radial for mind maps). The layout adapts to the panel's shape and is recomputed when the
 * panel changes shape enough to matter. A node may carry a picture (one of the pixels the host sent,
 * AV.images): it becomes a small card with the picture over its name. */
(function () {
  "use strict";
  var AV = window.AV;
  var NODE_H = 42, INK_PX = 13, PIC_W = 164, PIC_H = 96;

  function pictureOf(n) { return (n.image && (AV.images || {})[n.image.ref]) || ""; }
  /* The narrowest width that holds a label on two lines, broken at a space. */
  function twoLines(label) {
    var words = label.split(" "), best = AV.textWidth(label, INK_PX, 500);
    for (var i = 1; i < words.length; i++) best = Math.min(best, Math.max(AV.textWidth(words.slice(0, i).join(" "), INK_PX, 500), AV.textWidth(words.slice(i).join(" "), INK_PX, 500)));
    return best;
  }
  function nodeSize(n) {
    var one = AV.textWidth(n.label, INK_PX, 500);
    if (pictureOf(n)) { var foot = one > PIC_W - 22 ? 50 : 36; return {w: PIC_W, h: PIC_H + foot, tw: PIC_W - 18, foot: foot}; }
    var lines = one > 132 && / /.test(n.label) ? 2 : 1, tw = Math.min(196, Math.ceil(lines === 2 ? twoLines(n.label) : one) + 4);
    var w = Math.max(88, tw + 30), h = lines === 2 ? 58 : NODE_H;
    if (n.shape === "decision") { w = Math.max(120, w * 1.35); h = Math.max(70, h * 1.5); }
    if (n.shape === "start" || n.shape === "end") w += 14;
    if (n.shape === "data") w += 22;                                    // the slanted ends take room from the words
    return {w: w, h: h, tw: tw};
  }
  /* A picture cut to the card's own proportions (twice the size, for sharp screens), as a data: URI. */
  function cropped(uri) {
    return new Promise(function (res) {
      var im = new Image();
      im.onerror = function () { res(""); };
      im.onload = function () {
        var c = document.createElement("canvas"), k = Math.max(PIC_W * 2 / im.width, PIC_H * 2 / im.height), w = im.width * k, h = im.height * k;
        c.width = PIC_W * 2; c.height = PIC_H * 2;
        c.getContext("2d").drawImage(im, (c.width - w) / 2, (c.height - h) * 0.32, w, h);       // faces and roofs stand high in a picture
        res(c.toDataURL("image/jpeg", 0.88));
      };
      im.src = uri;
    });
  }

  /* Directed structure helpers -------------------------------------------------------------- */
  function adjacency(spec) {
    var out = {}, inn = {};
    spec.nodes.forEach(function (n) { out[n.id] = []; inn[n.id] = []; });
    spec.edges.forEach(function (e) { out[e.source].push(e.target); inn[e.target].push(e.source); });
    return {out: out, inn: inn};
  }
  function acyclicEdges(spec, adj) {
    // DFS from sources (then any unvisited); edges that close a cycle are reversed for layering.
    var state = {}, keep = [];
    var order = spec.nodes.map(function (n) { return n.id; });
    order.sort(function (a, b) { return adj.inn[a].length - adj.inn[b].length; });
    var back = {};
    function visit(v) {
      state[v] = 1;
      adj.out[v].forEach(function (w) {
        if (state[w] === 1) back[v + "\u0000" + w] = 1;
        else if (!state[w]) visit(w);
      });
      state[v] = 2;
    }
    order.forEach(function (v) { if (!state[v]) visit(v); });
    spec.edges.forEach(function (e) {
      keep.push(back[e.source + "\u0000" + e.target] ? [e.target, e.source] : [e.source, e.target]);
    });
    return {edges: keep, cyclic: Object.keys(back).length > 0};
  }
  function layers(spec, dag) {
    var layer = {}, indeg = {}, out = {};
    spec.nodes.forEach(function (n) { indeg[n.id] = 0; out[n.id] = []; layer[n.id] = 0; });
    dag.forEach(function (e) { indeg[e[1]]++; out[e[0]].push(e[1]); });
    var queue = spec.nodes.filter(function (n) { return indeg[n.id] === 0; }).map(function (n) { return n.id; });
    while (queue.length) {
      var v = queue.shift();
      out[v].forEach(function (w) {
        layer[w] = Math.max(layer[w], layer[v] + 1);
        if (--indeg[w] === 0) queue.push(w);
      });
    }
    var rows = [];
    spec.nodes.forEach(function (n) { (rows[layer[n.id]] = rows[layer[n.id]] || []).push(n.id); });
    return order(rows.filter(Boolean), dag);
  }
  /* Barycenter ordering, a few sweeps: each node moves to the mean place of its neighbours in the layer
     before (then after), which uncrosses most links. Sorts the rows in place. */
  function order(rows, dag) {
    var pos = {}, preds = {}, succs = {};
    rows.forEach(function (r) { r.forEach(function (id, i) { pos[id] = i; preds[id] = []; succs[id] = []; }); });
    dag.forEach(function (e) { succs[e[0]].push(e[1]); preds[e[1]].push(e[0]); });
    function sweep(list, nb) {
      list.forEach(function (r) {
        var bc = {};
        r.forEach(function (id) {
          var ns = nb[id];
          bc[id] = ns.length ? ns.reduce(function (a, x) { return a + pos[x]; }, 0) / ns.length : pos[id];
        });
        r.sort(function (a, b) { return bc[a] - bc[b]; });
        r.forEach(function (id, i) { pos[id] = i; });
      });
    }
    for (var k = 0; k < 4; k++) { sweep(rows.slice(1), preds); sweep(rows.slice(0, -1).reverse(), succs); }
    return rows;
  }

  /* Least squares under order: the nondecreasing sequence closest to ys (pool adjacent violators). */
  function nondecreasing(ys) {
    var blocks = [];
    ys.forEach(function (v) {
      blocks.push({s: v, n: 1});
      while (blocks.length > 1) {
        var a = blocks[blocks.length - 2], b = blocks[blocks.length - 1];
        if (a.s / a.n <= b.s / b.n) break;
        a.s += b.s; a.n += b.n; blocks.pop();
      }
    });
    var out = [];
    blocks.forEach(function (b) { for (var i = 0; i < b.n; i++) out.push(b.s / b.n); });
    return out;
  }
  /* Across the flow each node is pulled to the middle of its neighbours in the layer before (then in
     the layer after), as far as its layer's order and spacing allow; a few sweeps settle it. A chain of
     single links becomes one straight line, whatever the sizes of the nodes beside it; the last sweep
     goes up, so a parent ends over the middle of its children, as in a tidy tree. */
  function alignAcross(rows, across, extent, gap, dag) {
    var preds = {}, succs = {};
    rows.forEach(function (r) { r.forEach(function (id) { preds[id] = []; succs[id] = []; }); });
    dag.forEach(function (e) { succs[e[0]].push(e[1]); preds[e[1]].push(e[0]); });
    for (var sweep = 0; sweep < 8; sweep++) {
      var down = sweep % 2 === 0;
      for (var k = 0; k < rows.length; k++) {
        var r = rows[down ? k : rows.length - 1 - k], off = [], ys = [], acc = 0;
        r.forEach(function (id, i) {
          if (i) acc += extent[r[i - 1]] / 2 + gap + extent[id] / 2;
          var ns = (down ? preds : succs)[id];
          var want = ns.length ? ns.reduce(function (a, x) { return a + across[x]; }, 0) / ns.length : across[id];
          off.push(acc);
          ys.push(want - acc);
        });
        nondecreasing(ys).forEach(function (z, i) { across[r[i]] = z + off[i]; });
      }
    }
  }
  /* A link that skips layers gets a placeholder (a lane) in each layer it crosses, so the nodes there leave
     it room: Plan -> Ship beside Plan -> Build -> Test -> Ship ran straight through Build and Test. chains[i]
     lists the lanes of dag[i], in order. */
  var LANE = 8;
  function withLanes(rows, dag) {
    var layer = {}, count = 0, links = [], chains = [], grown = rows.map(function (r) { return r.slice(); });
    rows.forEach(function (r, i) { r.forEach(function (id) { layer[id] = i; }); });
    dag.forEach(function (e) {
      var prev = e[0], chain = [];
      for (var l = layer[e[0]] + 1; l < layer[e[1]]; l++) {
        var lane = "\u0001" + (count++);
        grown[l].push(lane);
        chain.push(lane);
        links.push([prev, lane]);
        prev = lane;
      }
      links.push([prev, e[1]]);
      chains.push(chain);
    });
    return count ? {rows: order(grown, links), dag: links, chains: chains} : {rows: rows, dag: dag, chains: chains};
  }
  /* Positions of the nodes, and for each link that skips layers the points it is drawn through (via[i], for
     spec.edges[i], from its source to its target): left to right its lane points; top to bottom right-angle
     bends that go down its lanes and turn in the gaps between layers, as the other links do. */
  function layeredPositions(spec, sizes, rows, dir, dag, near) {
    var laned = withLanes(rows, dag);
    rows = laned.rows;
    var pos = {}, gapMain = near || 70, gapCross = 26, main = 0, across = {}, extent = {}, at = {}, starts = [], layerOf = {};
    var dims = rows.map(function (r) {
      var cross = 0, thick = 0;
      r.forEach(function (id) {
        var s = sizes[id];
        extent[id] = !s ? LANE : dir === "LR" ? s.h : s.w;
        cross += extent[id] + gapCross;
        if (s) thick = Math.max(thick, dir === "LR" ? s.w : s.h);
      });
      return {cross: cross - gapCross, thick: thick};
    });
    var maxCross = Math.max.apply(null, dims.map(function (d) { return d.cross; }));
    rows.forEach(function (r, li) {
      var c = (maxCross - dims[li].cross) / 2;
      r.forEach(function (id) { across[id] = c + extent[id] / 2; c += extent[id] + gapCross; });
    });
    alignAcross(rows, across, extent, gapCross, laned.dag);
    rows.forEach(function (r, li) {
      var along = main + dims[li].thick / 2;
      starts.push(main);
      r.forEach(function (id) {
        at[id] = dir === "LR" ? {x: along, y: across[id]} : {x: across[id], y: along};
        layerOf[id] = li;
        if (sizes[id]) pos[id] = at[id];
      });
      main += dims[li].thick + gapMain;
    });
    function gap(li) { return starts[li] + dims[li].thick + gapMain / 2; }      // the middle of the gap below
    var via = laned.chains.map(function (chain, i) {
      if (!chain.length) return [];
      var pts = [];
      if (dir === "LR") pts = chain.map(function (lane) { return at[lane]; });
      else {
        var li = layerOf[dag[i][0]], x = at[dag[i][0]].x;
        chain.concat([dag[i][1]]).forEach(function (next) {
          var y = gap(li++);
          pts.push({x: x, y: y}, {x: at[next].x, y: y});
          x = at[next].x;
        });
      }
      pts = pts.filter(function (q, k) { return !k || Math.abs(q.x - pts[k - 1].x) + Math.abs(q.y - pts[k - 1].y) > 0.5; });
      return dag[i][0] === spec.edges[i].source ? pts : pts.reverse();   // a link turned round to break a cycle
    });
    return {pos: pos, via: via};
  }
  /* Long, thin flows read better wrapped into rows that snake (left to right, then right to
     left), so every step stays next to the one before it. */
  function wrappedPositions(rows, sizes, perRow) {
    var pos = {}, colW = 0, rowH = 0;
    rows.forEach(function (r) {
      r.forEach(function (id) { colW = Math.max(colW, sizes[id].w); });
      rowH = Math.max(rowH, r.reduce(function (a, id) { return a + sizes[id].h + 18; }, 0));
    });
    colW += 58; rowH += 64;
    rows.forEach(function (r, li) {
      var row = Math.floor(li / perRow), col = row % 2 ? perRow - 1 - li % perRow : li % perRow, y0 = row * rowH;
      var total = r.reduce(function (a, id) { return a + sizes[id].h + 18; }, -18), y = y0 + (rowH - 64 - total) / 2;
      r.forEach(function (id) { pos[id] = {x: col * colW, y: y + sizes[id].h / 2}; y += sizes[id].h + 18; });
    });
    return pos;
  }
  /* True when a link, drawn straight, would run through a node it has nothing to do with. */
  function crossed(pos, sizes, edges) {
    var ids = Object.keys(pos);
    return edges.some(function (e) {
      var a = pos[e.source], b = pos[e.target];
      return ids.some(function (id) {
        if (id === e.source || id === e.target) return false;
        var c = pos[id], w = sizes[id].w / 2 + 3, h = sizes[id].h / 2 + 3;
        for (var i = 1; i < 24; i++) if (Math.abs(a.x + (b.x - a.x) * i / 24 - c.x) < w && Math.abs(a.y + (b.y - a.y) * i / 24 - c.y) < h) return true;
        return false;
      });
    });
  }
  /* The node a mind map is built around: the best connected of those nothing leads to. */
  function centreOf(spec, adj) {
    var degree = {}, root = spec.nodes[0].id;
    spec.nodes.forEach(function (n) { degree[n.id] = adj.out[n.id].length + adj.inn[n.id].length; });
    spec.nodes.forEach(function (n) { if (adj.inn[n.id].length === 0 && degree[n.id] > degree[root]) root = n.id; });
    if (adj.inn[root].length) spec.nodes.forEach(function (n) { if (degree[n.id] > degree[root]) root = n.id; });
    return root;
  }
  function radialPositions(spec, adj, root, kx, ky) {
    var parent = {}, children = {}, seen = {}, queue = [root];
    seen[root] = 1;
    spec.nodes.forEach(function (n) { children[n.id] = []; });
    while (queue.length) {
      var v = queue.shift();
      adj.out[v].concat(adj.inn[v]).forEach(function (w) {
        if (!seen[w]) { seen[w] = 1; parent[w] = v; children[v].push(w); queue.push(w); }
      });
    }
    spec.nodes.forEach(function (n) { if (!seen[n.id]) { children[root].push(n.id); seen[n.id] = 1; } });
    var leaves = {};
    function count(v) { leaves[v] = children[v].length ? children[v].reduce(function (a, c) { return a + count(c); }, 0) : 1; return leaves[v]; }
    count(root);
    var pos = {}, ring = 190;
    function place(v, depth, a0, a1) {
      var a = (a0 + a1) / 2;
      pos[v] = depth === 0 ? {x: 0, y: 0} : {x: Math.cos(a) * ring * depth * kx, y: Math.sin(a) * ring * depth * ky};
      var start = a0;
      children[v].forEach(function (c) {
        var span = (a1 - a0) * leaves[c] / leaves[v];
        place(c, depth + 1, start, start + span);
        start += span;
      });
    }
    place(root, 0, -Math.PI, Math.PI);
    return pos;
  }
  function cyclePositions(spec, kx, ky) {
    var n = spec.nodes.length, pos = {}, r = Math.max(150, n * 34);
    spec.nodes.forEach(function (node, i) {
      var a = -Math.PI / 2 + 2 * Math.PI * i / n;
      pos[node.id] = {x: Math.cos(a) * r * 1.19 * kx, y: Math.sin(a) * r * 1.09 * ky};
    });
    return pos;
  }
  /* The longest loop of a small graph (a training loop, a feedback cycle) as node ids in order; [] if none.
     Each loop is walked once, from its first node in the spec; the search is capped for safety. */
  function longestCycle(spec, adj) {
    var ids = spec.nodes.map(function (n) { return n.id; }), index = {}, best = [], path = [], on = {}, steps = 0;
    if (ids.length > 16) return [];
    ids.forEach(function (id, i) { index[id] = i; });
    function walk(start, v) {
      adj.out[v].forEach(function (w) {
        if (++steps > 40000) return;
        if (w === start) { if (path.length >= 3 && path.length > best.length) best = path.slice(); }
        else if (!on[w] && index[w] > index[start]) { on[w] = 1; path.push(w); walk(start, w); path.pop(); on[w] = 0; }
      });
    }
    ids.forEach(function (s) { on[s] = 1; path = [s]; walk(s, s); on[s] = 0; });
    return best;
  }
  /* A loop on an ellipse and everything else outside it, next to what it feeds or comes from (the data
     and the ground truth beside the training loop), one ring further out per step away from the loop. */
  function loopPositions(spec, adj, loop, kx, ky) {
    var m = loop.length, r = Math.max(150, m * 34), pos = {}, angle = {}, ring = {}, taken = {}, queue = [];
    loop.forEach(function (id, i) {
      angle[id] = -Math.PI / 2 + 2 * Math.PI * i / m; ring[id] = 0; queue.push(id);
    });
    while (queue.length) {
      var v = queue.shift();
      adj.out[v].concat(adj.inn[v]).forEach(function (w) {
        if (ring[w] != null) return;
        ring[w] = ring[v] + 1;
        var key = v + "/" + ring[w], k = taken[key] || 0;
        taken[key] = k + 1;
        angle[w] = angle[v] + (k ? (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 0.42 : 0);
        queue.push(w);
      });
    }
    var loose = spec.nodes.filter(function (n) { return ring[n.id] == null; });
    loose.forEach(function (n, i) { ring[n.id] = 1; angle[n.id] = Math.PI / 2 + (i + 1) * 2 * Math.PI / (loose.length + 1); });
    // Each outer node turns toward all its neighbours (not only the one it was found from), then the nodes
    // of a ring keep a minimum spacing: short edges, no two boxes on the same spot.
    var outer = spec.nodes.filter(function (n) { return ring[n.id] > 0; }).map(function (n) { return n.id; });
    for (var pass = 0; pass < 3; pass++) {
      outer.forEach(function (v) {
        var sx = 0, sy = 0;
        adj.out[v].concat(adj.inn[v]).forEach(function (w) { sx += Math.cos(angle[w]); sy += Math.sin(angle[w]); });
        if (Math.hypot(sx, sy) > 0.35) angle[v] = Math.atan2(sy, sx);
      });
    }
    var rings = {};
    outer.forEach(function (v) { (rings[ring[v]] = rings[ring[v]] || []).push(v); });
    Object.keys(rings).forEach(function (k) {
      var list = rings[k], gap = 0.42 * (r + 175) / (r + k * 175);
      list.sort(function (a, b) { return angle[a] - angle[b]; });
      for (var i = 1; i < list.length; i++) angle[list[i]] = Math.max(angle[list[i]], angle[list[i - 1]] + gap);
    });
    spec.nodes.forEach(function (n) {
      var rr = r + ring[n.id] * 175;
      pos[n.id] = {x: Math.cos(angle[n.id]) * rr * 1.19 * kx, y: Math.sin(angle[n.id]) * rr * 1.09 * ky};
    });
    return pos;
  }
  function overlaps(pos, sizes) {
    var ids = Object.keys(pos);
    for (var i = 0; i < ids.length; i++) {
      for (var j = i + 1; j < ids.length; j++) {
        var a = pos[ids[i]], b = pos[ids[j]], sa = sizes[ids[i]], sb = sizes[ids[j]];
        if (Math.abs(a.x - b.x) < (sa.w + sb.w) / 2 + 12 && Math.abs(a.y - b.y) < (sa.h + sb.h) / 2 + 8) return true;
      }
    }
    return false;
  }
  /* Pushes boxes that overlap (a mind map of eleven branches) apart, along the shorter way out of each other, until
     every one stands clear; the node in the middle stays. The same graph always ends the same way. */
  function apart(pos, sizes, middle) {
    var ids = Object.keys(pos), padX = 24, padY = 20;
    for (var pass = 0; pass < 120; pass++) {
      var moved = false;
      for (var i = 0; i < ids.length; i++) {
        for (var j = i + 1; j < ids.length; j++) {
          var a = pos[ids[i]], b = pos[ids[j]], sa = sizes[ids[i]], sb = sizes[ids[j]], dx = b.x - a.x, dy = b.y - a.y;
          var ox = (sa.w + sb.w) / 2 + padX - Math.abs(dx), oy = (sa.h + sb.h) / 2 + padY - Math.abs(dy);
          if (ox <= 0.5 || oy <= 0.5) continue;
          var axis = ox < oy ? "x" : "y", push = (axis === "x" ? ox : oy) * ((axis === "x" ? dx : dy) < 0 ? -1 : 1);
          var share = ids[i] === middle ? 0 : ids[j] === middle ? 1 : 0.5;
          a[axis] -= push * share; b[axis] += push * (1 - share);
          moved = true;
        }
      }
      if (!moved) break;
    }
  }
  /* Radial and circular layouts come in a few proportions: the one drawn largest in this panel wins
     (a wide board cell gets a wide, flat ellipse) as long as no two nodes overlap; ties keep the usual. */
  function bestShape(make, sizes, W, H, middle) {
    var best = null;
    [[1.05, 0.78], [1.2, 0.62], [1.35, 0.5], [1.5, 0.42], [0.92, 0.95]].forEach(function (k, i) {
      var pos = make(k[0], k[1]);
      if (overlaps(pos, sizes)) apart(pos, sizes, middle);
      if (i > 0 && overlaps(pos, sizes)) return;
      var score = Math.min(1, fitScale(bbox(pos, sizes), W, H)) - i * 0.002;
      if (!best || score > best.score) best = {pos: pos, score: score};
    });
    return best.pos;
  }
  function bbox(pos, sizes) {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    Object.keys(pos).forEach(function (id) {
      var p = pos[id], s = sizes[id];
      x0 = Math.min(x0, p.x - s.w / 2); x1 = Math.max(x1, p.x + s.w / 2);
      y0 = Math.min(y0, p.y - s.h / 2); y1 = Math.max(y1, p.y + s.h / 2);
    });
    return {w: x1 - x0 + 40, h: y1 - y0 + 40};
  }
  function fitScale(b, W, H) { return Math.min(W / b.w, H / b.h); }

  function inferLayout(spec, adj, cyclic) {
    if (spec.layout) return spec.layout;
    var n = spec.nodes.length;
    if (cyclic) {
      var simpleCycle = spec.edges.length === n && spec.nodes.every(function (x) { return adj.out[x.id].length === 1 && adj.inn[x.id].length === 1; });
      return simpleCycle ? "cycle" : "network";
    }
    var treeLike = spec.nodes.every(function (x) { return adj.inn[x.id].length <= 1; });
    var roots = spec.nodes.filter(function (x) { return adj.inn[x.id].length === 0; });
    if (treeLike && roots.length === 1 && adj.out[roots[0].id].length >= 4 && n >= 7) return "radial";
    if (treeLike && roots.length === 1 && adj.out[roots[0].id].length >= 3) return "tree";
    return "flow";
  }

  function computePositions(spec, sizes, W, H) {
    var adj = adjacency(spec), acyc = acyclicEdges(spec, adj), kind = inferLayout(spec, adj, acyc.cyclic);
    if (kind === "radial") {
      var root = centreOf(spec, adj);
      return {pos: bestShape(function (kx, ky) { return radialPositions(spec, adj, root, kx, ky); }, sizes, W, H, root), kind: kind, curve: "bezier"};
    }
    if (kind === "cycle") {
      return {pos: bestShape(function (kx, ky) { return cyclePositions(spec, kx, ky); }, sizes, W, H), kind: kind, curve: "bezier"};
    }
    // A network built on a loop (a training loop, a feedback cycle) is drawn as that loop; any other network
    // (a food web, a supply chain, two-way links) in layers like a flow, its cycle-closing edges curved back.
    // Deterministic either way: the same graph is always drawn the same way.
    if (kind === "network" && acyc.cyclic) {
      var loop = longestCycle(spec, adj);
      if (loop.length >= 3 && loop.length * 2 >= spec.nodes.length) {
        return {pos: bestShape(function (kx, ky) { return loopPositions(spec, adj, loop, kx, ky); }, sizes, W, H),
                kind: kind, curve: "bezier"};
      }
    }
    var rows = layers(spec, acyc.edges);
    var options = [];
    var lrPlan = layeredPositions(spec, sizes, rows, "LR", acyc.edges), tbPlan = layeredPositions(spec, sizes, rows, "TB", acyc.edges);
    var lr = lrPlan.pos, tb = tbPlan.pos;
    var preferTB = kind === "flow_down" || kind === "tree";
    // Readability: a scale of 1 is full size; above that nothing is gained (the view caps zoom).
    function readable(pos) { return Math.min(1, fitScale(bbox(pos, sizes), W, H)); }
    options.push({pos: lr, via: lrPlan.via, score: readable(lr) * (preferTB ? 0.85 : 1.1), dir: "LR"});
    options.push({pos: tb, via: tbPlan.via, score: readable(tb) * (preferTB ? 1.1 : 0.9), dir: "TB"});
    // a flow that would be drawn small: its steps closer together (as close as the names on its links allow), or in rows
    var widest = Math.max.apply(null, rows.map(function (r) { return r.length; })), depth = {}, name = 0;
    rows.forEach(function (r, i) { r.forEach(function (id) { depth[id] = i; }); });
    spec.edges.forEach(function (e) { if (e.label && Math.abs(depth[e.source] - depth[e.target]) < 2) name = Math.max(name, AV.textWidth(e.label, 11, 400)); });
    ["LR", "TB"].forEach(function (dir) {
      var down = dir === "TB", near = down ? (name ? 52 : 40) : Math.max(40, name + 38);
      if (near >= 70) return;
      var close = layeredPositions(spec, sizes, rows, dir, acyc.edges, near);
      options.push({pos: close.pos, via: close.via, score: readable(close.pos) * (down === preferTB ? 1.04 : 0.86), dir: dir});
    });
    if (rows.length >= 5 && widest <= 3) {
      for (var per = 3; per < rows.length; per++) {
        var wp = wrappedPositions(rows, sizes, per);
        if (!crossed(wp, sizes, spec.edges)) options.push({pos: wp, score: readable(wp) * 0.9, dir: "WRAP"});
      }
    }
    options.sort(function (a, b) { return b.score - a.score; });
    var best = options[0];
    // a wide, flat flow in a tall panel spreads its branches over the height there is
    if (best.dir === "LR") {
      var b = bbox(best.pos, sizes), k = AV.clamp(H * 0.62 / Math.min(1.35, fitScale(b, W, H)) / b.h, 1, 1.8), moved = {};
      Object.keys(best.pos).forEach(function (id) { moved[id] = {x: best.pos[id].x, y: best.pos[id].y * k}; });
      best = {pos: moved, dir: "LR", via: best.via && best.via.map(function (pts) { return pts.map(function (q) { return {x: q.x, y: q.y * k}; }); })};
    }
    return {pos: best.pos, via: best.via || null, kind: kind, dir: best.dir, curve: best.dir === "TB" ? "taxi" : "bezier"};
  }

  function groupsOf(spec) {
    var groups = [];
    spec.nodes.forEach(function (n) { if (n.group && groups.indexOf(n.group) < 0) groups.push(n.group); });
    return groups;
  }
  function hue(i) { return i < AV.PALETTE.length ? AV.color(i) : "#66727e"; }
  function style(spec) {
    var groups = groupsOf(spec);
    var s = [
      {selector: "node", style: {"shape": "round-rectangle", "background-color": "#10161d", "background-opacity": 0.96,
        "border-width": 1.2, "border-color": "#33404c", "label": "data(label)", "color": "#eef4f9", "font-size": INK_PX, "font-weight": 500,
        "corner-radius": 10, "line-height": 1.18, "font-family": AV.FONT, "text-wrap": "wrap", "text-max-width": "data(tw)",
        "text-valign": "center", "text-halign": "center", "width": "data(w)", "height": "data(h)",
        "transition-property": "border-color, border-width, background-color, opacity", "transition-duration": 180}},
      {selector: "node[shape = 'decision']", style: {"shape": "diamond", "background-color": "#141c26"}},
      {selector: "node[shape = 'start'], node[shape = 'end']", style: {"shape": "round-rectangle", "background-color": "#12202a",
        "border-color": "#4b7a96", "corner-radius": 21}},
      {selector: "node[shape = 'data']", style: {"shape": "polygon", "shape-polygon-points": "-0.8 -1 1 -1 0.8 1 -1 1"}},
      {selector: "node[shape = 'note']", style: {"shape": "cut-rectangle", "border-style": "dashed", "color": "#c7d2dc"}},
      {selector: "edge", style: {"width": 1.5, "line-color": "#4a5866", "target-arrow-color": "#7a8a9a", "target-arrow-shape": "triangle",
        "arrow-scale": 0.85, "curve-style": "bezier", "line-cap": "round",
        "label": "data(label)", "font-size": 11, "color": "#a9b8c6", "text-background-color": "#080b0f",
        "text-background-opacity": 0.9, "text-background-padding": 3, "text-background-shape": "round-rectangle", "text-rotation": "autorotate",
        "transition-property": "line-color, width, opacity", "transition-duration": 180}},
      {selector: "edge[curve = 'taxi']", style: {"curve-style": "round-taxi", "taxi-direction": "downward", "taxi-turn": "50%", "taxi-radius": 12}},
      {selector: "node.sel", style: {"border-color": AV.ACCENT, "border-width": 2.6, "background-color": "#132230",
        "underlay-color": AV.ACCENT, "underlay-opacity": 0.14, "underlay-padding": 7}},
      {selector: "edge.near", style: {"line-color": AV.ACCENT, "target-arrow-color": AV.ACCENT, "width": 2.4}},
      {selector: "node.dim", style: {"opacity": 0.45}},
      {selector: "node:active", style: {"overlay-opacity": 0}}
    ];
    groups.forEach(function (g, i) {
      s.splice(5 + i, 0, {selector: "node[group = " + JSON.stringify(g) + "]", style: {"border-color": AV.mix(hue(i), "#10161d", 0.25), "background-color": AV.mix(hue(i), "#10161d", 0.86)}});
    });
    // the picture fills the upper part of its card, the name stands under it
    s.splice(5 + groups.length, 0, {selector: "node[pic]", style: {"shape": "round-rectangle", "corner-radius": 12, "background-image": "data(pic)", "background-fit": "none",
      "background-width": PIC_W, "background-height": PIC_H, "background-position-x": "50%", "background-position-y": 0, "background-clip": "node", "background-image-crossorigin": "null",
      "text-valign": "center", "text-margin-y": PIC_H / 2}});
    return s;
  }

  function render(body, spec, ctx) {
    var holder = AV.el("div", "av-fill"), groups = groupsOf(spec), key = null;
    body.appendChild(holder);
    if (groups.length > 1) { key = AV.legend(body, groups.map(function (g, i) { return [hue(i), g]; })); holder.style.top = key.offsetHeight + 10 + "px"; }
    var sizes = {};
    spec.nodes.forEach(function (n) { sizes[n.id] = nodeSize(n); });
    function room() { return [Math.max(200, holder.clientWidth), Math.max(160, holder.clientHeight)]; }
    var W = room()[0], H = room()[1];
    var plan = computePositions(spec, sizes, W, H);
    var elements = spec.nodes.map(function (n) {
      var s = sizes[n.id];
      return {group: "nodes", data: {id: n.id, label: n.label, w: s.w, h: s.h, tw: s.tw, shape: n.shape || "process", group: n.group || ""},
              position: plan.pos[n.id]};
    }).concat(spec.edges.map(function (e, i) {
      return {group: "edges", data: {id: "e" + i, source: e.source, target: e.target, label: e.label || "", curve: plan.curve}};
    }));
    var cy = cytoscape({container: holder, elements: elements, style: style(spec), minZoom: 0.25, maxZoom: 2.2,
                        boxSelectionEnabled: false, autoungrabify: false, layout: {name: "preset"}});
    function fit() { cy.resize(); cy.fit(undefined, 28); if (cy.zoom() > 1.35) { cy.zoom(1.35); cy.center(); } }
    /* A link that skips layers keeps to its lanes: drawn as straight segments through its points (plan.via). */
    function route() {
      cy.batch(function () {
        cy.edges().forEach(function (e) {
          var pts = plan.via && plan.via[+e.id().slice(1)];
          e.removeStyle("curve-style edge-distances segment-weights segment-distances");
          if (!pts || !pts.length) return;
          var s = plan.pos[e.source().id()], t = plan.pos[e.target().id()], vx = t.x - s.x, vy = t.y - s.y;
          var l2 = vx * vx + vy * vy || 1, ws = [], ds = [];
          pts.forEach(function (p) {
            var px = p.x - s.x, py = p.y - s.y;
            ws.push(((px * vx + py * vy) / l2).toFixed(4));
            ds.push(((vx * py - vy * px) / Math.sqrt(l2)).toFixed(2));
          });
          e.style({"curve-style": "round-segments", "segment-radii": 14, "edge-distances": "node-position", "segment-weights": ws.join(" "),
                   "segment-distances": ds.join(" ")});
        });
      });
    }
    route();
    fit();
    /* The diagram is told in its own order: a node appears once the nodes that lead to it are there, and a link
       as soon as both its ends are. */
    if (!AV.quiet()) {
      var when = {}, waits = {}, adj = adjacency(spec), dag = acyclicEdges(spec, adj).edges, line = layers(spec, dag);
      dag.forEach(function (e) { (waits[e[1]] = waits[e[1]] || []).push(e[0]); });
      var beat = Math.min(150, 1300 / spec.nodes.length), tick = 0;
      line.forEach(function (r) { r.forEach(function (id) { when[id] = Math.max(tick, 0); tick += beat * 0.55; }); tick += beat * 0.45; });
      cy.elements().style("opacity", 0);
      cy.nodes().forEach(function (n) { n.delay(when[n.id()] || 0).animate({style: {opacity: 1}}, {duration: 300, easing: "ease-out"}); });
      cy.edges().forEach(function (e) { e.delay(Math.max(when[e.source().id()] || 0, when[e.target().id()] || 0) + 120).animate({style: {opacity: 1}}, {duration: 340, easing: "ease-out"}); });
    }
    var drawn = spec.nodes.filter(pictureOf).map(function (n) {
      return cropped(pictureOf(n)).then(function (uri) { if (uri && !cy.destroyed()) cy.getElementById(n.id).data("pic", uri); });
    });
    var credits = spec.nodes.filter(function (n) { return n.image && n.image.credit && pictureOf(n); });
    var items = spec.nodes.map(function (n) { return {id: n.id, label: n.label, detail: n.detail + (n.image && n.image.credit && pictureOf(n) ? " (picture: " + n.image.credit + ")" : "")}; });
    cy.on("tap", "node", function (e) { ctx.select(e.target.id()); });
    var lastShape = W / H;
    return {
      items: items,
      hint: "Select a step for details. Drag nodes to rearrange. Scroll to zoom.",
      ready: Promise.all(drawn).then(function () { return new Promise(function (res) { requestAnimationFrame(function () { res(); }); }); }),
      about: {credits: credits.map(function (n) { return n.label + ": " + n.image.credit; })},
      focus: function (id) {
        cy.elements().removeClass("sel near dim");
        var node = cy.getElementById(id);
        if (!node.length) return;
        node.addClass("sel");
        node.connectedEdges().addClass("near");
        cy.nodes().difference(node.closedNeighborhood().nodes()).addClass("dim");
        var b = node.renderedBoundingBox();                  // move the view only when the node is not all in it
        if (b.x1 > 4 && b.y1 > 4 && b.x2 < holder.clientWidth - 4 && b.y2 < holder.clientHeight - 4) return;
        if (!AV.quiet()) cy.animate({center: {eles: node}}, {duration: 300}); else cy.center(node);
      },
      reset: function () {
        cy.elements().removeClass("sel near dim");
        if (plan.pos) cy.nodes().forEach(function (n) { n.position(plan.pos[n.id()]); });
        fit();
      },
      resize: function () {
        if (key) holder.style.top = key.offsetHeight + 10 + "px";
        var w = room()[0], h = room()[1];
        if (Math.abs(Math.log((w / h) / lastShape)) > 0.35 && plan.pos) {    // the panel changed shape: lay out again
          lastShape = w / h;
          plan = computePositions(spec, sizes, w, h);
          cy.batch(function () {
            cy.nodes().forEach(function (n) { n.position(plan.pos[n.id()]); });
            cy.edges().forEach(function (e) { e.data("curve", plan.curve); });
          });
          route();
        }
        fit();
      },
      dispose: function () { cy.destroy(); }
    };
  }
  AV.renderers.graph = render;
  /* Where the nodes of a graph go in a panel of W by H, and how large they are drawn there. */
  AV.graphPlan = function (spec, W, H) {
    var sizes = {};
    spec.nodes.forEach(function (n) { sizes[n.id] = nodeSize(n); });
    var plan = computePositions(spec, sizes, W, H);
    return {kind: plan.kind, dir: plan.dir || "", scale: fitScale(bbox(plan.pos, sizes), W, H), pos: plan.pos, sizes: sizes, via: plan.via || []};
  };
})();
