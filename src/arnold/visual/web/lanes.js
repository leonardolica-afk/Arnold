/* The way of a link between cards when the direct curve would run behind somebody else's card: along the free lanes beside the
 * cards, with few turns, round corners, and away from the lanes other links took before. Pure numbers in, points out; nothing is
 * drawn here. Coordinates are (a, b): a = the way things pass, b = across, so the same code serves a diagram that runs down. */
(function () {
  "use strict";
  var AV = window.AV, SIDES = [[1, 0], [-1, 0], [0, 1], [0, -1]];                       // onward, backward, after (below), before (above)

  function tidy(list, near) { list.sort(function (x, y) { return x - y; }); return list.filter(function (v, i) { return !i || v - list[i - 1] > near; }); }
  function at(list, v) { var k = 0; for (var i = 1; i < list.length; i++) if (Math.abs(list[i] - v) < Math.abs(list[k] - v)) k = i; return k; }

  /* cards: [{a, b}] centres; o: {ha, hb} half sizes, {ma, mb} distance of the first lane from a card, room: [a0, b0, a1, b1],
     titles: [[a0, b0, a1, b1]] (crossed only if there is no better way). way(from, to, back, places) -> [[a, b], ...] corners, or null;
     places: where on the onward side it leaves and on the backward side it arrives. uses(card, side, reach): direct links hold that
     much of a side, to both sides of its middle. */
  AV.lanes = function (cards, o) {
    // a lane nearer to a card than the first one would cut off the last straight piece before the card, and the arrow with it
    var ca = o.ha + Math.max(5, o.ma - 1.6), cb = o.hb + Math.max(5, o.mb - 1.6), unit = (o.ha + o.hb), taken = [], ports = cards.map(function () { return [0, 0, 0, 0]; }), held = cards.map(function () { return [0, 0, 0, 0]; });
    function inside(a, b) { return cards.some(function (c) { return Math.abs(c.a - a) < ca && Math.abs(c.b - b) < cb; }); }

    // where a link may leave or reach a card: the middle of a side, or beside the links that use that side already
    function gates(v, back, comes, place) {
      return SIDES.map(function (d, s) {
        var n = ports[v][s], along = d[0] ? o.hb : o.ha, shift = held[v][s] ? (n % 2 ? -1 : 1) * (held[v][s] + along * (0.26 + 0.2 * (n >> 1))) : (n % 2 ? 1 : -1) * Math.ceil(n / 2) * along * 0.3;
        shift = place != null && s === (comes ? 1 : 0) ? place : AV.clamp(shift, -along * 0.74, along * 0.74);
        var c = cards[v], far = comes ? -d[0] : d[0], cost = d[0] ? (back ? (far > 0 ? 0.3 : 0.55) : (far > 0 ? 0 : 1.4)) : (back ? 0 : 0.5);
        return {s: s, a: c.a + (d[0] ? d[0] * o.ha : shift), b: c.b + (d[1] ? d[1] * o.hb : shift), oa: c.a + (d[0] ? d[0] * (o.ha + o.ma) : shift), ob: c.b + (d[1] ? d[1] * (o.hb + o.mb) : shift), turn: d[0] ? 0 : 1, cost: cost * unit};
      });
    }

    function way(from, to, back, places) {
      var out = gates(from, back, false, places && places[0]), goal = gates(to, back, true, places && places[1]), A = [], B = [], i, j, k;
      cards.forEach(function (c) { [0, 1].forEach(function (n) { [-1, 1].forEach(function (s) { A.push(c.a + s * (o.ha + o.ma + n * 9)); B.push(c.b + s * (o.hb + o.mb + n * 9)); }); }); });
      out.concat(goal).forEach(function (g) { A.push(g.oa); B.push(g.ob); });
      A = tidy(A.filter(function (a) { return a >= o.room[0] && a <= o.room[2]; }), 1.5); B = tidy(B.filter(function (b) { return b >= o.room[1] && b <= o.room[3]; }), 1.5);
      if (!A.length || !B.length) return null;
      var na = A.length, nb = B.length, shut = new Uint8Array(na * nb), along = new Float32Array(na * nb).fill(-1), across = new Float32Array(na * nb).fill(-1);
      for (j = 0; j < nb; j++) for (i = 0; i < na; i++) shut[j * na + i] = inside(A[i], B[j]) ? 1 : 0;
      function price(a0, b0, a1, b1) {                                                    // of one step between two crossings; -1 = a card is in the way
        var lo = Math.min(a0, a1), hi = Math.max(a0, a1), top = Math.min(b0, b1), end = Math.max(b0, b1), n = hi - lo + end - top, c;
        for (c = 0; c < cards.length; c++) if (cards[c].a + ca > lo && cards[c].a - ca < hi && cards[c].b + cb > top && cards[c].b - cb < end) return -1;
        o.titles.forEach(function (t) { if (t[2] > lo && t[0] < hi && t[3] > top && t[1] < end) n *= 4; });
        taken.forEach(function (t) { if (t[2] + 5 > lo && t[0] - 5 < hi && t[3] + 5 > top && t[1] - 5 < end) n = n * ((t[0] === t[2]) === (a0 === a1) ? 2.4 : 1) + 6; });
        return n;
      }
      for (j = 0; j < nb; j++) for (i = 0; i < na; i++) {
        k = j * na + i; if (shut[k]) continue;
        if (i + 1 < na && !shut[k + 1]) along[k] = price(A[i], B[j], A[i + 1], B[j]);
        if (j + 1 < nb && !shut[k + na]) across[k] = price(A[i], B[j], A[i], B[j + 1]);
      }
      // the cheapest way; a state is a crossing and the direction it was entered in (0 = along, 1 = across)
      var best = new Float64Array(na * nb * 2).fill(Infinity), came = new Int32Array(na * nb * 2).fill(-1), heap = [], turn = unit * 0.32;
      function push(s, cost, prev) {
        if (cost >= best[s]) return;
        best[s] = cost; came[s] = prev;
        var n = heap.length, up; heap.push([cost, s]);
        while (n && heap[up = (n - 1) >> 1][0] > heap[n][0]) { var h = heap[up]; heap[up] = heap[n]; heap[n] = h; n = up; }
      }
      function pop() {
        var top = heap[0], last = heap.pop(), n = 0, c, h;
        if (heap.length) { heap[0] = last; while ((c = 2 * n + 1) < heap.length) { if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[c][0] >= heap[n][0]) break; h = heap[c]; heap[c] = heap[n]; heap[n] = h; n = c; } }
        return top;
      }
      function spot(g) { var p = at(A, g.oa), q = at(B, g.ob); return Math.abs(A[p] - g.oa) > 2 || Math.abs(B[q] - g.ob) > 2 || shut[q * na + p] ? -1 : (q * na + p) * 2 + g.turn; }
      var starts = Object.create(null), ends = Object.create(null), done = null;
      out.forEach(function (g) { var s = spot(g); if (s >= 0) { starts[s] = g; push(s, g.cost, -1); } });
      goal.forEach(function (g) { var s = spot(g); if (s >= 0) ends[s] = g; });
      var total = Infinity;
      while (heap.length) {
        var t = pop(), s = t[1], dir = s & 1, v = s >> 1;
        if (t[0] > best[s]) continue;
        if (t[0] >= total) break;
        if (ends[s] && t[0] + ends[s].cost < total) { total = t[0] + ends[s].cost; done = s; }
        push(v * 2 + 1 - dir, t[0] + turn, s);
        i = v % na;
        if (!dir) { if (along[v] >= 0) push(s + 2, t[0] + along[v], s); if (i && along[v - 1] >= 0) push(s - 2, t[0] + along[v - 1], s); }
        else { if (across[v] >= 0) push(s + 2 * na, t[0] + across[v], s); if (v >= na && across[v - na] >= 0) push(s - 2 * na, t[0] + across[v - na], s); }
      }
      if (done == null) return null;
      var g1 = ends[done], pts = [], c = done;
      while (c >= 0) { pts.unshift([A[(c >> 1) % na], B[Math.floor((c >> 1) / na)]]); if (came[c] < 0) break; c = came[c]; }
      var g0 = starts[c];
      if (g0.turn) pts[0][0] = g0.a; else pts[0][1] = g0.b;
      pts.unshift([g0.a, g0.b]); pts.push([g1.a, g1.b]);
      pts = pts.filter(function (p, n) { var q = pts[n - 1]; return !q || Math.abs(q[0] - p[0]) + Math.abs(q[1] - p[1]) > 0.01; });     // a turn stands there twice
      pts = pts.filter(function (p, n) { var q = pts[n - 1], r = pts[n + 1]; return !q || !r || !((Math.abs(q[0] - p[0]) < 0.01 && Math.abs(r[0] - p[0]) < 0.01) || (Math.abs(q[1] - p[1]) < 0.01 && Math.abs(r[1] - p[1]) < 0.01)); });
      for (i = 1; i < pts.length; i++) taken.push([Math.min(pts[i - 1][0], pts[i][0]), Math.min(pts[i - 1][1], pts[i][1]), Math.max(pts[i - 1][0], pts[i][0]), Math.max(pts[i - 1][1], pts[i][1])]);
      ports[from][g0.s]++; ports[to][g1.s]++;
      return pts;
    }
    return {way: way, uses: function (v, side, reach) { held[v][side] = Math.max(held[v][side], reach); }};
  };

  /* A line through these corners with round turns, cut short by ``first`` and ``last`` at its ends, as evenly spaced points. */
  AV.rounded = function (pts, r, first, last) {
    var fine = [], i, k;
    function cut(p, q, by) { var d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1; return [p[0] + (q[0] - p[0]) * by / d, p[1] + (q[1] - p[1]) * by / d]; }
    var P = pts.map(function (p) { return p.slice(); }), n = P.length;
    P[0] = cut(P[0], P[1], first); P[n - 1] = cut(P[n - 1], P[n - 2], last);
    fine.push(P[0]);
    for (i = 1; i < n - 1; i++) {
      var p = P[i], before = Math.hypot(p[0] - P[i - 1][0], p[1] - P[i - 1][1]), after = Math.hypot(p[0] - P[i + 1][0], p[1] - P[i + 1][1]);
      var q = Math.min(r, before / (i === 1 ? 1.25 : 2), after / (i === n - 2 ? 1.25 : 2)), s = cut(p, P[i - 1], q), e = cut(p, P[i + 1], q);
      for (k = 0; k <= 10; k++) { var t = k / 10, u = 1 - t; fine.push([u * u * s[0] + 2 * u * t * p[0] + t * t * e[0], u * u * s[1] + 2 * u * t * p[1] + t * t * e[1]]); }
    }
    fine.push(P[n - 1]);
    var len = [0]; for (i = 1; i < fine.length; i++) len.push(len[i - 1] + Math.hypot(fine[i][0] - fine[i - 1][0], fine[i][1] - fine[i - 1][1]));
    var all = len[len.length - 1], m = Math.round(AV.clamp(all / 5, 44, 260)), out = [];
    for (i = 0, k = 1; i <= m; i++) { var w = all * i / m; while (k < len.length - 1 && len[k] < w) k++; var f = (w - len[k - 1]) / ((len[k] - len[k - 1]) || 1); out.push([AV.lerp(fine[k - 1][0], fine[k][0], f), AV.lerp(fine[k - 1][1], fine[k][1], f)]); }
    return out;
  };
})();
