/* Time (Arnold's own): a calendar (month, week, agenda) and a timeline that reads the dates as they are written,
 * so it can place events to scale, in lanes, with spans and pictures. All text is set with textContent. */
(function () {
  "use strict";
  var AV = window.AV, DAY = 864e5;
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function dayOf(iso) { var p = iso.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]) / DAY; }
  function parts(d) { var x = new Date(d * DAY); return [x.getUTCFullYear(), x.getUTCMonth(), x.getUTCDate(), x.getUTCDay()]; }
  function say(d, lang, o) { return new Date(d * DAY).toLocaleDateString(lang === "pt" ? "pt-BR" : "en-GB", Object.assign({timeZone: "UTC"}, o)); }
  function minutes(t) { return +t.slice(0, 2) * 60 + +t.slice(3); }
  function capital(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function press(el, fn) { el.addEventListener("click", function (e) { e.stopPropagation(); fn(e); }); }

  AV.semantics.calendar = function (spec) {
    function day(t) { var d = dayOf(t), p = parts(d); if (p[0] + "-" + pad(p[1] + 1) + "-" + pad(p[2]) !== t.replace(/^0+/, "")) AV.fail("calendar", "has a date that does not exist"); return d; }
    if (spec.today) day(spec.today);
    spec.events.forEach(function (e) {
      var a = day(e.date), b = e.end ? day(e.end) : a;
      if (b < a || b - a > 400) AV.fail("calendar", "has an event that ends before it starts");
      [e.time, e.until].forEach(function (t) { if (t != null && !(+t.slice(0, 2) < 24 && +t.slice(3) < 60)) AV.fail("calendar", "has a time that does not exist"); });
      if (e.until && (!e.time || (a === b && e.until <= e.time))) AV.fail("calendar", "has an event that ends before it starts");
    });
  };

  /* Colours for named groups: the fixed order of the palette; past eight groups they share a quiet grey. */
  function groups(list) {
    var names = [], map = Object.create(null);
    list.forEach(function (e) { if (e.group && !(e.group in map)) { map[e.group] = names.length; names.push(e.group); } });
    return {names: names, color: function (e) { return !e.group ? AV.color(0) : map[e.group] < 8 ? AV.color(map[e.group]) : "#8a97a4"; }};
  }

  // -- the calendar ---------------------------------------------------------------------------------------------
  AV.renderers.calendar = function (body, spec, ctx) {
    var lang = spec.lang || "en", T = function (s) { return AV.tr(s, lang); }, first = lang === "pt" ? 0 : 1, off = {}, G = groups(spec.events);
    var E = spec.events.map(function (e, i) { return {i: i, e: e, a: dayOf(e.date), b: dayOf(e.end || e.date), t: e.time ? minutes(e.time) : -1, u: e.until ? minutes(e.until) : -1, id: "event-" + i, c: G.color(e)}; });
    E.sort(function (x, y) { return x.a - y.a || (y.b - y.a) - (x.b - x.a) || x.t - y.t || x.i - y.i; });
    var today = spec.today ? dayOf(spec.today) : null, start = dayOf(spec.month + "-01"), view = spec.view || "month", at = start, sel = null, day = null, nodes = {};
    var wrap = AV.el("div", "av-cal"), top = AV.el("div", "av-cal-top"), title = AV.el("h3"), page = AV.el("div", "av-cal-page"), aside = AV.el("div", "av-cal-day");
    var prev = AV.iconButton("left", T("Before~Antes"), function () { go(-1); }), next = AV.iconButton("right", T("After~Depois"), function () { go(1); });
    top.appendChild(prev); top.appendChild(next); top.appendChild(title);
    if (today != null) AV.button(top, {label: T("Today~Hoje"), bare: true, onClick: function () { day = today; at = view === "week" ? today : monthOf(today); draw(0); }});
    var keys = AV.el("div", "av-cal-keys"); top.appendChild(keys);
    if (G.names.length > 1) G.names.forEach(function (g) {
      var b = AV.el("button", "av-key"), k = AV.el("i"); b.type = "button"; k.style.setProperty("--c", G.color({group: g})); b.appendChild(k); b.appendChild(document.createTextNode(g)); b.setAttribute("aria-pressed", "true");
      press(b, function () { off[g] = !off[g]; b.setAttribute("aria-pressed", String(!off[g])); draw(0); }); keys.appendChild(b);
    });
    var modes = AV.segmented(top, [["month", T("Month~Mês")], ["week", T("Week~Semana")], ["agenda", T("Agenda~Agenda")]], view, function (v) { setView(v); });
    wrap.appendChild(top); wrap.appendChild(page); wrap.appendChild(aside); body.appendChild(wrap);
    function monthOf(d) { var p = parts(d); return Date.UTC(p[0], p[1], 1) / DAY; }
    function weekOf(d) { return d - (parts(d)[3] - first + 7) % 7; }
    function live() { return E.filter(function (x) { return !off[x.e.group]; }); }
    function setView(v) { if (v === "week" && view !== "week") at = day != null && monthOf(day) === monthOf(at) ? day : busiest(at); if (v !== "week" && view === "week") at = monthOf(at); view = v; modes.set(v); AV.morph(function () { draw(0); }, wrap, top); }
    /* The first day of the month that has something on it (or its first day). */
    function busiest(m) { var end = nextMonth(m, 1), x = live().filter(function (q) { return q.b >= m && q.a < end; })[0]; return x ? Math.max(m, x.a) : m; }
    function nextMonth(m, k) { var p = parts(m); return Date.UTC(p[0], p[1] + k, 1) / DAY; }
    function go(k) { at = view === "week" ? at + 7 * k : nextMonth(at, k); draw(k); }
    function open(x) { day = Math.max(x.a, Math.min(day == null ? x.a : day, x.b)); ctx.select(x.id); }
    function chip(x, cls) {
      var b = AV.el("button", "av-ev " + cls); b.type = "button"; b.style.setProperty("--c", x.c); b.title = x.e.label;
      if (x.e.time && !/bar/.test(cls)) b.appendChild(AV.el("time", null, x.e.time));
      b.appendChild(AV.el("span", null, x.e.label)); if (sel === x.id) b.classList.add("sel");
      press(b, function () { open(x); }); (nodes[x.id] = nodes[x.id] || []).push(b); return b;
    }

    function month(host) {
      var m = monthOf(at), end = nextMonth(m, 1), from = weekOf(m), weeks = Math.ceil((end - from) / 7), grid = AV.el("div", "av-month"), names = AV.el("div", "av-month-names"), narrow = page.clientWidth < 560;
      for (var i = 0; i < 7; i++) names.appendChild(AV.el("span", null, capital(say(from + i, lang, {weekday: narrow ? "narrow" : "short"}).replace(".", ""))));
      host.appendChild(names); host.appendChild(grid); grid.style.gridTemplateRows = "repeat(" + weeks + ",minmax(0,1fr))";
      var cellH = Math.max(44, (page.clientHeight - 26) / weeks), ROW = narrow ? 9 : 21, room = Math.max(1, Math.floor((cellH - 29) / ROW)), slim = page.clientWidth / 7 < 132, list = live();
      for (var w = 0; w < weeks; w++) {
        var line = AV.el("div", "av-week"), a = from + 7 * w, cells = [];
        for (i = 0; i < 7; i++) (function (d) {
          var c = AV.el("button", "av-daycell"), p = parts(d); c.type = "button"; c.appendChild(AV.el("b", null, p[2])); c.setAttribute("aria-label", say(d, lang, {day: "numeric", month: "long"}));
          if (d < m || d >= end) c.classList.add("out"); if (d === today) c.classList.add("today"); if (d === day) c.classList.add("on");
          press(c, function () { day = d; if (d < m || d >= end) at = monthOf(d); draw(0); }); cells.push(c); line.appendChild(c);
        })(a + i);
        // every event of the week takes the first row free on all of its days
        var used = [], put = [], over = [0, 0, 0, 0, 0, 0, 0];
        list.forEach(function (x) {
          if (x.b < a || x.a > a + 6) return;
          var s = Math.max(0, x.a - a), e = Math.min(6, x.b - a), r = 0;
          for (;; r++) { var free = true; for (var q = s; q <= e; q++) if (used[r] && used[r][q]) free = false; if (free) break; }
          used[r] = used[r] || []; for (q = s; q <= e; q++) used[r][q] = 1;
          put.push([x, s, e, r]);
        });
        var show = used.length > room ? Math.max(0, room - 1) : room;
        put.forEach(function (q) {
          if (q[3] >= show) { for (var k = q[1]; k <= q[2]; k++) over[k]++; return; }
          var x = q[0], bar = x.b > x.a || x.t < 0, c = chip(x, (bar ? "bar" : "dot") + (narrow ? " mini" : slim ? " slim" : "") + (x.a < a ? " from" : "") + (x.b > a + 6 ? " on2" : ""));
          c.style.left = "calc(" + (q[1] / 7 * 100) + "% + 4px)"; c.style.width = "calc(" + ((q[2] - q[1] + 1) / 7 * 100) + "% - 8px)"; c.style.top = 29 + q[3] * ROW + "px"; line.appendChild(c);
        });
        over.forEach(function (n, k) { if (!n) return; var o = AV.el("span", "av-more-n" + (narrow ? " mini" : ""), narrow ? "" : "+" + n); o.style.left = "calc(" + (k / 7 * 100) + "% + 8px)"; o.style.top = 29 + show * ROW + "px"; line.appendChild(o); });
        grid.appendChild(line);
      }
    }
    function week(host) {
      var a = weekOf(at), list = live().filter(function (x) { return x.b >= a && x.a <= a + 6; }), H = 46, head = AV.el("div", "av-wk-head"), all = AV.el("div", "av-wk-all"), roll = AV.el("div", "av-wk-roll"), grid = AV.el("div", "av-wk-grid"), i;
      head.appendChild(AV.el("span"));
      for (i = 0; i < 7; i++) { var h = AV.el("span", a + i === today ? "today" : ""); h.appendChild(AV.el("i", null, capital(say(a + i, lang, {weekday: "short"}).replace(".", "")))); h.appendChild(AV.el("b", null, parts(a + i)[2])); head.appendChild(h); }
      var rows = [], lead = list.filter(function (x) { return x.t < 0 || x.b > x.a; });
      lead.forEach(function (x) { var s = Math.max(0, x.a - a), e = Math.min(6, x.b - a), r = 0; while (rows[r] != null && rows[r] >= s) r++; rows[r] = e; var c = chip(x, "bar"); c.style.left = "calc(48px + (100% - 48px)*" + s / 7 + " + 3px)"; c.style.width = "calc((100% - 48px)*" + (e - s + 1) / 7 + " - 6px)"; c.style.top = 4 + r * 24 + "px"; all.appendChild(c); });
      all.style.height = rows.length ? 8 + rows.length * 24 + "px" : 0;
      grid.style.height = 24 * H + "px";
      for (i = 0; i < 24; i++) { var l = AV.el("div", "h"); l.style.top = i * H + "px"; if (i) l.appendChild(AV.el("span", null, pad(i) + ":00")); grid.appendChild(l); }
      for (i = 0; i < 7; i++) {
        var col = AV.el("div", "c"); col.style.left = "calc(48px + (100% - 48px)*" + i / 7 + ")"; if (a + i === today) col.classList.add("today"); grid.appendChild(col);
        var on = list.filter(function (x) { return x.t >= 0 && x.a === x.b && x.a === a + i; }), lanes = [], group = [], reach = -1;
        var flush = function () { group.forEach(function (q) { q.n = lanes.length; }); group = []; lanes = []; };
        var set = on.map(function (x) { return {x: x, s: x.t, e: x.u > x.t ? Math.max(x.u, x.t + 25) : x.t + 60}; });
        set.forEach(function (q) { if (q.s >= reach) flush(); var k = 0; while (lanes[k] > q.s) k++; lanes[k] = q.e; q.k = k; group.push(q); reach = Math.max(reach, q.e); }); flush();
        set.forEach(function (q) { var c = chip(q.x, "slot"); c.style.top = q.s / 60 * H + 1 + "px"; c.style.height = Math.max(20, (q.e - q.s) / 60 * H - 3) + "px"; c.classList.toggle("short", (q.e - q.s) / 60 * H - 3 < 36); c.style.left = "calc(" + q.k / q.n * 100 + "% + 2px)"; c.style.width = "calc(" + 100 / q.n + "% - 5px)"; col.appendChild(c); });
      }
      roll.appendChild(grid); host.appendChild(head); host.appendChild(all); host.appendChild(roll);
      var early = list.filter(function (x) { return x.t >= 0; }).reduce(function (m, x) { return Math.min(m, x.t); }, 9 * 60);
      requestAnimationFrame(function () { roll.scrollTop = Math.max(0, (early / 60 - 0.6) * H); });
    }
    function when(x) { var s = x.b > x.a ? say(x.a, lang, {day: "numeric", month: "short"}) + " – " + say(x.b, lang, {day: "numeric", month: "short"}) : ""; return [s, x.e.time ? x.e.time + (x.e.until ? "–" + x.e.until : "") : ""].filter(Boolean).join(", ") || T("All day~O dia todo"); }
    function card(x) {
      var c = AV.el("button", "av-card"); c.type = "button"; c.style.setProperty("--c", x.c); c.appendChild(AV.el("time", null, when(x))); c.appendChild(AV.el("b", null, x.e.label)); if (x.e.detail) c.appendChild(AV.el("span", null, x.e.detail));
      if (sel === x.id) c.classList.add("sel"); press(c, function () { open(x); }); (nodes[x.id] = nodes[x.id] || []).push(c); return c;
    }
    function agenda(host) {
      var list = live(), last = null, box = AV.el("div", "av-agenda"), goal = null;
      list.forEach(function (x) { if (x.a !== last) { last = x.a; var h = AV.el("div", "d" + (x.a === today ? " today" : "")); h.appendChild(AV.el("b", null, parts(x.a)[2])); h.appendChild(AV.el("span", null, say(x.a, lang, {weekday: "short"}).replace(".", "") + ", " + say(x.a, lang, {month: "short", year: parts(x.a)[0] !== parts(start)[0] ? "numeric" : undefined}).replace(".", ""))); box.appendChild(h); if (!goal && x.a >= at) goal = h; box.appendChild(AV.el("div", "l")); } box.lastChild.appendChild(card(x)); });
      if (!list.length) box.appendChild(AV.el("p", "none", T("Nothing here.~Nada aqui.")));
      host.appendChild(box); if (goal && goal !== box.firstChild) requestAnimationFrame(function () { box.scrollTop = goal.offsetTop - 4; });
    }
    function side() {
      aside.textContent = ""; if (view !== "month" || day == null) { wrap.classList.remove("with-day"); return; }
      wrap.classList.add("with-day");
      var h = AV.el("div", "h"); h.appendChild(AV.el("b", null, capital(say(day, lang, {weekday: "long"})))); h.appendChild(AV.el("span", null, say(day, lang, {day: "numeric", month: "long"}))); aside.appendChild(h);
      var on = live().filter(function (x) { return x.a <= day && x.b >= day; }).sort(function (x, y) { return x.t - y.t; });
      on.forEach(function (x) { aside.appendChild(card(x)); }); if (!on.length) aside.appendChild(AV.el("p", "none", T("Nothing on this day.~Nada neste dia.")));
    }
    function draw(dir) {
      nodes = {}; wrap.classList.toggle("tight", body.clientWidth < 560); wrap.classList.toggle("roomy", body.clientWidth >= 820);
      if (view === "week") { var a = weekOf(at); title.textContent = say(a, lang, {day: "numeric", month: "short"}) + " – " + say(a + 6, lang, {day: "numeric", month: "short", year: "numeric"}); }
      else title.textContent = view === "agenda" ? T("Agenda~Agenda") : capital(say(at, lang, {month: "long", year: "numeric"}));
      prev.hidden = next.hidden = view === "agenda"; side(); page.textContent = "";
      var host = AV.el("div", "av-cal-in " + view); if (dir && !AV.quiet()) host.classList.add(dir > 0 ? "right" : "left"); page.appendChild(host);
      (view === "week" ? week : view === "agenda" ? agenda : month)(host);
    }
    if (body.clientWidth >= 820) day = today != null && monthOf(today) === start ? today : busiest(start);
    function firstWeek() { var a = today != null ? weekOf(today) : null; return a != null && live().some(function (x) { return x.b >= a && x.a <= a + 6; }) ? today : busiest(start); }
    if (view === "week") at = firstWeek();
    draw(0);
    var size = [body.clientWidth, body.clientHeight];
    return {
      items: spec.events.map(function (e, i) { return {id: "event-" + i, label: e.label, detail: e.date + (e.end && e.end !== e.date ? " to " + e.end : "") + (e.time ? ", " + e.time : "") + (e.until ? "–" + e.until : "") + (e.detail ? " · " + e.detail : "")}; }),
      hint: T("Choose a day or an event; the arrows turn the page.~Escolha um dia ou um evento; as setas viram a página."), ready: Promise.resolve(), about: {lang: lang},
      focus: function (id) {
        sel = id; var x = E.filter(function (q) { return q.id === id; })[0]; if (!x) { draw(0); return; }
        if (day == null || day < x.a || day > x.b) day = x.a; var home = view === "week" ? weekOf(day) : monthOf(day), was = view === "week" ? weekOf(at) : monthOf(at);
        if (view !== "agenda" && home !== was) { at = view === "week" ? day : home; draw(home > was ? 1 : -1); } else draw(0);
        if (view === "agenda" && nodes[id]) AV.bring(nodes[id][0]);
      },
      reset: function () { sel = null; view = spec.view || "month"; modes.set(view); at = view === "week" ? firstWeek() : start; day = body.clientWidth >= 820 ? (today != null && monthOf(today) === start ? today : busiest(start)) : null; draw(0); },
      resize: function () { if (Math.abs(size[0] - body.clientWidth) + Math.abs(size[1] - body.clientHeight) > 6) { size = [body.clientWidth, body.clientHeight]; draw(0); } },
      snapshot: function () { return {view: view, month: say(at, "en", {month: "long", year: "numeric"})}; }
    };
  };

  // -- dates as people write them --------------------------------------------------------------------------------
  var MONTHS = Object.create(null);
  ["jan january janeiro", "feb february fev fevereiro", "mar march março marco", "apr april abr abril", "may mai maio", "jun june junho", "jul july julho", "aug august ago agosto",
   "sep sept september set setembro", "oct october out outubro", "nov november novembro", "dec december dez dezembro"].forEach(function (row, i) { row.split(" ").forEach(function (w) { MONTHS[w] = i + 1; }); });
  var BIG = {thousand: 1e3, mil: 1e3, million: 1e6, "milhão": 1e6, "milhões": 1e6, "milhao": 1e6, "milhoes": 1e6, m: 1e6, ma: 1e6, mya: 1e6, ka: 1e3, billion: 1e9, "bilhão": 1e9, "bilhões": 1e9, "bilhao": 1e9, "bilhoes": 1e9, ga: 1e9, bya: 1e9, gya: 1e9};
  function yearPoint(y, m, d) { var a = Date.UTC(2000, 0, 1), b; if (!m) return y; b = new Date(a); b.setUTCFullYear(y, m - 1, d || 1); var s = new Date(a); s.setUTCFullYear(y, 0, 1); var n = new Date(a); n.setUTCFullYear(y + 1, 0, 1); return y + (b - s) / (n - s); }
  function roman(s) { var V = {i: 1, v: 5, x: 10, l: 50}, t = 0; for (var i = 0; i < s.length; i++) t += (V[s[i + 1]] || 0) > V[s[i]] ? -V[s[i]] : V[s[i]]; return t; }
  /* {k: kind of scale, t: where, u: where it ends (or t), fine: how exact} or null when it is not a date. */
  function readDate(text) {
    if (/^\s*(?:now|today|present|the present|agora|hoje|atualmente|presente)\s*$/i.test(text)) { var x = new Date(); return {k: "year", t: yearPoint(x.getFullYear(), x.getMonth() + 1, x.getDate()), fine: "day"}; }
    var s = String(text).toLowerCase().replace(/[\u2212]/g, "-").replace(/^\s*(?:c\.|ca\.?|circa|around|about|by|~|≈|cerca de|por volta de)\s*/, "").replace(/(\d)(st|nd|rd|th|º|ª)\b/g, "$1").trim(), m, sign = 1;
    if ((m = /^(\d{1,2})[:h](\d{2})$/.exec(s))) return {k: "clock", t: +m[1] + m[2] / 60};
    if ((m = /^(?:day|dia|week|semana|month|mês|mes|year|ano|step|passo|phase|fase|sprint|hour|hora|stage|etapa|q)\s*(\d+(?:\.\d+)?)(?:\s*(?:-|–|to|a)\s*(\d+))?$/.exec(s))) return {k: s.replace(/[\d\s.\-–].*$/, ""), t: +m[1], u: m[2] ? +m[2] + 1 : undefined, count: true};
    if ((m = /^(?:há\s*)?([\d.,]+)\s*(thousand|million|billion|mil(?:h(?:ão|ões|ao|oes))?|bilh(?:ão|ões|ao|oes)|ka|ma|ga|mya|bya|gya|m)?(?:\s*(?:de\s*)?(?:years?|anos?))?\s*(?:ago|atrás)?$/.exec(s)) && (m[2] || /ago|atrás|há/.test(s))) return {k: "year", t: -parseFloat(!m[2] && /^\d{1,3}(?:[.,]\d{3})+$/.test(m[1]) ? m[1].replace(/[.,]/g, "") : m[1].replace(/,/g, ".")) * (BIG[m[2]] || 1), deep: true};   // 300,000 is a whole number, 4.567 billion is not
    if (/\b(?:bce?|a\.?\s?c\.?)$/.test(s)) { sign = -1; s = s.replace(/\s*(?:bce?|a\.?\s?c\.?)$/, ""); } else s = s.replace(/\s*(?:ce|ad|d\.?\s?c\.?)$/, "").replace(/^ad\s*/, "");
    if ((m = /^(early|mid|late|início d[eoa]s?|meados d[eoa]s?|fim d[eoa]s?|final d[eoa]s?)[\s-]*(?:the\s*)?(\d{3,4})(s)?$/.exec(s))) return {k: "year", t: sign * +m[2] + (/^(early|iní)/.test(m[1]) ? 0.15 : /^(mid|mea)/.test(m[1]) ? 0.5 : 0.85) * (m[3] ? 10 : 1)};
    if ((m = /^(?:the\s*|anos\s*)?(\d{3,4})s$/.exec(s))) return {k: "year", t: +m[1], u: +m[1] + (+m[1] % 100 ? 10 : 100)};
    if ((m = /^(?:(\d{1,2})\s*century|s[ée]culo\s*([ivxl]+|\d{1,2}))$/.exec(s))) { var c = m[1] ? +m[1] : /\d/.test(m[2]) ? +m[2] : roman(m[2]); return {k: "year", t: sign > 0 ? (c - 1) * 100 : -c * 100, u: sign > 0 ? c * 100 : -(c - 1) * 100}; }
    if ((m = /^(\d{1,5})(?:\s*(?:-|–|to|a|until|até)\s*(\d{1,5}))$/.exec(s)) && !(m[2].length === 2 && m[1].length === 4 && +m[2] <= 12 && s.indexOf("-") > 0 && !/\s/.test(s))) { var e = +m[2]; if (m[2].length < m[1].length && sign > 0) e = +(m[1].slice(0, m[1].length - m[2].length) + m[2]); return {k: "year", t: sign * +m[1], u: sign * e + (sign > 0 ? 1 : 0)}; }
    if ((m = /^(-?\d{1,5})$/.exec(s))) return {k: "year", t: sign * +m[1]};
    if ((m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(s))) return {k: "year", t: yearPoint(+m[1], +m[2], +(m[3] || 1)), fine: m[3] ? "day" : "month"};
    if ((m = /^(\d{1,2})[\/.](\d{1,2})[\/.](\d{4})$/.exec(s))) return +m[2] <= 12 ? {k: "year", t: yearPoint(+m[3], +m[2], +m[1]), fine: "day", unsure: +m[1] <= 12 && m[1] !== m[2]} : {k: "year", t: yearPoint(+m[3], +m[1], +m[2]), fine: "day"};
    if ((m = /^(?:(\d{1,2})\s*(?:de\s*)?)?([a-zç]{3,9})\.?(?:\s+(\d{1,2})(?!\d),?)?(?:\s*(?:de\s*|,\s*)?(\d{1,5}))?$/.exec(s)) && MONTHS[m[2]]) { var d = m[1] || m[3]; return {k: m[4] ? "year" : "season", t: yearPoint(m[4] ? sign * +m[4] : 2001, MONTHS[m[2]], +(d || 1)) - (m[4] ? 0 : 2001), fine: d ? "day" : "month"}; }
    return null;
  }
  AV.readDate = readDate;
  /* Marks along the scale: [[where, text]], for years, months, days, clock times or plain counts. */
  function marks(kind, a, b, room, lang) {
    var out = [], span = b - a, want = Math.max(2, room / 104), step, v, i, deep = Math.max(Math.abs(a), Math.abs(b));
    if ((kind === "year" || kind === "season") && span < want * 0.9) {                               // months or days
      var base = kind === "season" ? 2001 : 0, days = span * 365.25, y0 = Math.floor(a + base), d0 = Math.round(Date.UTC(2000, 0, 1) / DAY), pick;
      if (days / 28 > want * 0.5) {
        step = [1, 2, 3, 6].filter(function (q) { return days / 30.4 / q <= want * 1.2; })[0] || 6;
        for (i = 0; i < 40 * 12; i += step) { v = yearPoint(y0 + Math.floor(i / 12), i % 12 + 1, 1) - base; if (v > b) break; if (v >= a) { pick = Date.UTC(y0 + Math.floor(i / 12), i % 12, 1) / DAY; out.push([v, i % 12 === 0 && kind === "year" ? String(y0 + i / 12) : capital(say(pick, lang, {month: "short"}).replace(".", ""))]); } }
      } else {
        step = [1, 2, 5, 7, 14].filter(function (q) { return days / q <= want * 1.2; })[0] || 14;
        for (i = 0; i < 800; i += step) { v = yearPoint(y0, 1, 1 + i) - base; if (v > b) break; if (v >= a) { pick = Date.UTC(y0, 0, 1 + i) / DAY; out.push([v, say(pick, lang, {day: "numeric", month: "short"}).replace(".", "")]); } }
      }
      return out.length ? out : [[a, String(d0 && Math.round(a))]];
    }
    step = AV.nice(span / want); if (kind === "clock") step = [0.25, 0.5, 1, 2, 3, 6].filter(function (q) { return span / q <= want * 1.2; })[0] || 6; else if (kind !== "year" || step < 1) step = Math.max(1, Math.round(step));
    for (i = Math.ceil(a / step - 1e-9); i * step <= b + 1e-9; i++) {
      v = i * step;
      if (kind === "clock") out.push([v, pad(Math.floor(v)) + ":" + pad(Math.round(v % 1 * 60))]);
      else if (kind !== "year") out.push([v, String(v)]);
      else if (deep >= 1e5) { var x = Math.abs(v); out.push([v, x < 1 ? AV.tr("now~hoje", lang) : x >= 1e9 ? AV.fmt(x / 1e9, 1) + AV.tr(" bn yr ago~ bi de anos", lang) : x >= 1e6 ? AV.fmt(x / 1e6, 1) + AV.tr(" M yr ago~ mi de anos", lang) : AV.fmt(x / 1e3, 1) + AV.tr("k yr ago~ mil anos", lang)]); }
      else out.push([v, v < 0 ? -v + AV.tr(" BC~ a.C.", lang) : v === 0 && a < 0 ? "0" : String(v)]);
    }
    return out;
  }

  // -- the timeline ------------------------------------------------------------------------------------------------
  AV.renderers.timeline = function (body, spec, ctx) {
    var lang = /[ãõçáéíóú]/i.test(spec.title + spec.summary) ? "pt" : "en", T = function (s) { return AV.tr(s, lang); }, G = groups(spec.events), n = spec.events.length;
    var E = spec.events.map(function (e, i) { var a = readDate(e.date), b = e.end ? readDate(e.end) : null; return {e: e, i: i, id: "event-" + i, c: G.names.length > 1 ? G.color(e) : AV.color(0), at: a, t: a ? a.t : i, u: b && a && b.k === a.k ? (b.u != null ? b.u : b.t + (b.fine === "day" ? 1 / 365.25 : b.fine === "month" ? 1 / 12 : b.count ? 1 : 0)) : a && a.u != null ? a.u : a ? a.t : i}; });
    var kind = E[0].at && E[0].at.k, scaled = !!kind && E.every(function (x) { return x.at && x.at.k === kind && (lang === "pt" || !x.at.unsure); }) && E.some(function (x) { return x.t !== E[0].t; });
    var order = E.slice().sort(function (x, y) { return scaled ? x.t - y.t || x.i - y.i : x.i - y.i; }), spans = E.some(function (x) { return x.u > x.t; });
    var lo = Math.min.apply(null, E.map(function (x) { return x.t; })), hi = Math.max.apply(null, E.map(function (x) { return x.u; }));
    // to scale by default, unless that would press most events into a corner
    var crowd = scaled ? order.filter(function (x, i) { return i && (x.t - order[i - 1].t) / (hi - lo) < 0.25 / n; }).length : n, scale = scaled && (spans || crowd <= n * 0.45), lanes = G.names.length > 1 || (spans && scaled) || n > 16;
    var wrap = AV.el("div", "av-time"), roll = AV.el("div", "av-time-roll"), sheet = AV.el("div", "av-time-in"), sel = null, zoom = 1, drag = null, moved = false, nodes = {}, W = 0, H = 0, wide = 0;
    roll.appendChild(sheet); wrap.appendChild(roll); body.appendChild(wrap);
    var ruler = null, choice = null, asked = false; if (scaled && order.length > 2) { choice = AV.segmented(AV.tools(body), [["scale", T("To scale~Em escala")], ["even", T("Even~Iguais")]], scale ? "scale" : "even", function (v) { scale = v === "scale"; asked = true; zoom = 1; draw(true); }); (ruler = choice.field).classList.add("bare"); }
    var P = {};
    function X(x, room, left) { var k = order.indexOf(x); return left + room * (scale ? (x.t - lo) / (hi - lo) : n === 1 ? 0.5 : k / (n - 1)); }
    function node(x, cls, make) { var b = nodes[x.id]; if (!b || b.kind !== cls) { if (b) b.remove(); b = nodes[x.id] = AV.el("button", "av-event " + cls); b.type = "button"; b.kind = cls; b.style.setProperty("--c", x.c); make(b); press(b, function () { if (!moved) ctx.select(x.id); }); sheet.appendChild(b); b.fresh = true; } return b; }
    function picture(b, x) { var uri = x.e.image && (AV.images || {})[x.e.image.ref]; if (!uri) return; var im = new Image(); im.alt = x.e.label; im.src = uri; im.draggable = false; b.appendChild(im); }
    function fill(b, x) { picture(b, x); var t = AV.el("div", "x"); t.appendChild(AV.el("time", null, x.e.date + (x.e.end ? " – " + x.e.end : ""))); t.appendChild(AV.el("b", null, x.e.label)); t.appendChild(AV.el("span", null, x.e.detail)); b.appendChild(t); }
    function place(b, x, y, k) { var to = "translate(" + x.toFixed(1) + "px," + y.toFixed(1) + "px)"; if (b.fresh) { b.fresh = false; b.style.transform = to; if (!AV.quiet()) b.animate([{opacity: 0, transform: to + " translateY(10px)"}, {opacity: 1, transform: to}], {duration: 420, delay: Math.min(900, 60 + k * 55), easing: "cubic-bezier(.22,.8,.24,1)", fill: "backwards"}); } else b.style.transform = to; }
    var axis = AV.el("div", "av-time-axis"), pins = AV.el("div", "av-time-pins"); sheet.appendChild(axis); sheet.appendChild(pins);
    function rule(y, room, left, tall) {
      axis.textContent = ""; axis.style.top = y + "px"; axis.style.setProperty("--tall", (tall || 0) + "px");
      if (!scale) return;
      marks(kind, lo, hi, room, lang).forEach(function (m) { var s = AV.el("span", null, m[1]); s.style.left = left + room * (m[0] - lo) / (hi - lo) + "px"; axis.appendChild(s); });
    }

    /* Cards over and under one line, in as many rows as fit; it grows sideways until none overlap. */
    function cards() {
      var few = n <= 5 && H > 380 && W > 760, cw = few ? AV.clamp(W / n - 20, 210, 290) : AV.clamp(W / Math.min(n, 5) - 16, 156, 232); wrap.classList.toggle("few", few);
      var list = order.map(function (x) { var b = node(x, "card", function (q) { fill(q, x); }); b.style.width = cw + "px"; return {x: x, b: b}; });
      var tall = 0; list.forEach(function (q) { q.h = q.b.offsetHeight; tall = Math.max(tall, q.h); });
      var half = (H - 34) / 2, rows = Math.max(1, Math.floor((half - 6) / (tall + 14))), base = W * zoom, room, left = Math.min(cw / 2, 90) + 4, best = null;
      for (var width = Math.max(base, W); ; width *= 1.12) {
        room = width - 2 * left; var lanesUp = [], ok = true, put = [];
        for (var r = 0; r < rows * 2; r++) lanesUp.push([]);
        for (var i = 0; i < list.length && ok; i++) {
          var px = X(list[i].x, room, left), l = AV.clamp(px - cw / 2, 2, width - cw - 2), got = -1;
          for (r = 0; r < rows * 2 && got < 0; r++) {
            var lane = (r + (i % 2)) % 2 + Math.floor(r / 2) * 2, side = lane % 2, depth = Math.floor(lane / 2), clash = lanesUp[lane].some(function (o) { return l < o.l + cw + 12; });
            for (var d = 0; d < rows && !clash; d++) clash = lanesUp[d * 2 + side].some(function (o) { return d < depth ? px > o.l - 5 && px < o.l + cw + 5 : d > depth ? o.px > l - 5 && o.px < l + cw + 5 : false; });
            if (!clash) got = lane;
          }
          if (got < 0) ok = false; else { lanesUp[got].push({l: l, px: px}); put.push([list[i], l, px, got]); }
        }
        best = put; if (ok || width > W * (asked ? 14 : 4)) break;
      }
      // several events on one day (or very close together) have no room side by side at any width: evenly spaced unless the reader wants the scale
      if (!ok && scale && !asked) { scale = false; if (choice) choice.set("even"); return cards(); }
      if (!ok) best = beside(list, cw, width = Math.max(W * zoom, W * 1.5, Math.ceil(n / 2) * (cw + 12) + 10), room = width - 2 * left, left);
      wide = width; sheet.style.width = width + "px"; sheet.style.height = H + "px"; rule(H / 2, room, left, 0);
      pins.textContent = "";
      best.forEach(function (q, k) {
        var up = q[3] % 2 === 0, depth = Math.floor(q[3] / 2), h = q[0].h, gap = 26 + depth * (tall + 14), y = up ? H / 2 - gap - h : H / 2 + gap + (up ? 0 : 0), pin = AV.el("i"), dot = AV.el("b");
        place(q[0].b, q[1], y, k); pin.style.cssText = "left:" + AV.clamp(q[2], q[1] + 12, q[1] + cw - 12) + "px;top:" + (up ? H / 2 - gap : H / 2) + "px;height:" + gap + "px"; dot.style.cssText = "left:" + q[2] + "px;top:" + H / 2 + "px"; dot.style.setProperty("--c", q[0].x.c); pins.appendChild(pin); pins.appendChild(dot);
        if (scale && q[0].x.u > q[0].x.t) { var bar = AV.el("em"); bar.style.cssText = "left:" + q[2] + "px;top:" + H / 2 + "px;width:" + Math.max(4, room * (q[0].x.u - q[0].x.t) / (hi - lo)) + "px"; bar.style.setProperty("--c", q[0].x.c); pins.appendChild(bar); }
      });
    }
    /* Every card at its own place on the line or, where that is taken, at the first free one to the right of it. */
    function beside(list, cw, width, room, left) {
      var end = [-1e9, -1e9], put = [];
      list.forEach(function (q) { var px = X(q.x, room, left), a = end[0] <= end[1] ? 0 : 1, l = Math.max(px - cw / 2, 2, end[a] + 12); end[a] = l + cw; put.push([q, l, px, a]); });
      var over = Math.max(end[0], end[1]) - width + 4;
      if (over > 0) put.reverse().forEach(function (p, i, all) { var after = all.slice(0, i).filter(function (o) { return o[3] === p[3]; }), most = after.length ? after[after.length - 1][1] - cw - 12 : width - cw - 2; p[1] = Math.min(p[1], most); });
      return put.sort(function (a, b) { return a[1] - b[1]; });
    }
    /* One lane per group, bars for spans and dots for moments, stacked where they would overlap. */
    function strips() {
      var names = G.names.length > 1 ? G.names.concat(E.some(function (x) { return !x.e.group; }) ? [null] : []) : [null], named = names[0] !== null, side = named && W > 700 ? 128 : 0, left = side + (side ? 14 : 24), width = Math.max(W, W * zoom), room = width - left - (W > 700 ? 150 : 90), between = named && !side ? 26 : 6, y = named && !side ? 26 : 8, k = 0;
      pins.textContent = ""; wide = width; sheet.style.width = width + "px";
      // first find how many rows every lane needs, then give them the height there is
      var plan = names.map(function (g) {
        var ends = [], put = [];
        order.filter(function (x) { return !named || (x.e.group || null) === g; }).forEach(function (x) {
          var a = X(x, room, left), len = scale ? Math.max(0, room * (x.u - x.t) / (hi - lo)) : 0, text = AV.textWidth(x.e.label, 13, 500) + 22, inside = len > text + 8, need = inside ? len : len + text + (len ? 6 : 14), r = 0;
          var back = !inside && a + need > width - 4 && a - text > left, from = back ? a - text - 8 : a;      // no room to the right of it: its name stands at the left
          while (ends[r] != null && ends[r] > from - 8) r++; ends[r] = back ? a + len + 8 : a + need;
          put.push({x: x, a: a, len: len, inside: inside, back: back, r: r});
        });
        return {g: g, put: put, rows: Math.max(1, ends.length)};
      });
      var ROW = AV.clamp((H - 44 - y - plan.length * (8 + between)) / plan.reduce(function (s, q) { return s + q.rows; }, 0), 32, 46); sheet.style.setProperty("--row", ROW.toFixed(1) + "px");
      plan.forEach(function (lane) {
        var g = lane.g, y0 = y;
        lane.put.forEach(function (q) {
          var x = q.x, a = q.a, len = q.len, inside = q.inside, r = q.r;
          var b = node(x, "strip", function (q) { q.appendChild(AV.el("i")); q.appendChild(AV.el("b", null, x.e.label)); }); b.classList.toggle("in", inside); b.classList.toggle("back", q.back); b.classList.toggle("point", !len); b.firstChild.style.width = (len ? Math.max(6, len) : 12) + "px"; b.title = x.e.date + (x.e.end ? " – " + x.e.end : "") + "  " + x.e.label;
          place(b, q.back ? a + (len || 6) - b.offsetWidth : len ? a : a - 6, y + r * ROW + 4, k++);
        });
        var h = lane.rows * ROW + 8, band = AV.el("u"); band.style.cssText = "top:" + (y0 - 4) + "px;height:" + h + "px"; pins.appendChild(band);
        if (named) { var t = AV.el("s", null, g || T("Other~Outros")); t.style.cssText = side ? "top:" + (y0 - 4) + "px;height:" + h + "px;width:" + (side - 12) + "px" : "top:" + (y0 - 24) + "px"; t.style.setProperty("--c", g ? G.color({group: g}) : AV.color(0)); pins.appendChild(t); }
        y += h + between;
      });
      sheet.style.height = Math.max(H - 2, y + 34) + "px"; rule(y, room, left, y);
    }
    /* Narrow: a rail at the left and the events one under the other. */
    function rail() {
      sheet.style.width = "100%"; axis.textContent = ""; pins.textContent = ""; wide = W; var y = 6;
      order.forEach(function (x, k) { var b = node(x, "rail", function (q) { fill(q, x); }); b.style.width = W - 44 + "px"; place(b, 34, y, k); var dot = AV.el("b"); dot.style.cssText = "left:14px;top:" + (y + 17) + "px"; dot.style.setProperty("--c", x.c); pins.appendChild(dot); y += b.offsetHeight + 8; });
      var line = AV.el("i"); line.style.cssText = "left:14px;top:20px;height:" + Math.max(0, y - 60) + "px"; pins.insertBefore(line, pins.firstChild); sheet.style.height = y + "px";
    }
    function draw(glide) {
      W = roll.clientWidth; H = roll.clientHeight; if (W < 2 || H < 2) return;
      var mode = W < 560 ? "rail" : lanes || H < 250 ? "lanes" : "cards"; wrap.className = "av-time " + mode + (glide && !AV.quiet() ? " glide" : "");
      if (ruler) ruler.hidden = mode === "rail";
      (mode === "rail" ? rail : mode === "lanes" ? strips : cards)(); mark(); P.mode = mode;
      wrap.classList.toggle("more", wide > W + 4); if (glide) setTimeout(function () { wrap.classList.remove("glide"); }, 520);
    }
    function mark() { Object.keys(nodes).forEach(function (k) { nodes[k].classList.toggle("sel", k === sel); nodes[k].classList.toggle("dim", !!sel && k !== sel); }); }
    roll.addEventListener("wheel", function (e) {
      if (P.mode === "rail" || (P.mode === "lanes" && !e.ctrlKey && sheet.offsetHeight > H + 4)) return;
      e.preventDefault(); var r = roll.getBoundingClientRect(), px = e.clientX - r.left, f = (roll.scrollLeft + px) / wide, z = AV.clamp(Math.max(zoom, wide / W) * Math.exp(-AV.clamp(e.deltaY, -120, 120) * 0.0022), 1, 30); if (z === zoom) return; zoom = z; draw(); roll.scrollLeft = f * wide - px;
    }, {passive: false});
    roll.addEventListener("pointerdown", function (e) { if (P.mode === "rail" || e.button) return; drag = {x: e.clientX, y: e.clientY, l: roll.scrollLeft, t: roll.scrollTop}; moved = false; });
    roll.addEventListener("pointermove", function (e) { if (!drag) return; if (!moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > 5) { moved = true; try { roll.setPointerCapture(e.pointerId); } catch (x) { /* synthetic */ } } if (moved) { roll.scrollLeft = drag.l - (e.clientX - drag.x); roll.scrollTop = drag.t - (e.clientY - drag.y); } });
    ["pointerup", "pointercancel"].forEach(function (k) { roll.addEventListener(k, function () { drag = null; setTimeout(function () { moved = false; }, 0); }); });
    draw();
    var pics = spec.events.filter(function (e) { return e.image && (AV.images || {})[e.image.ref]; }).length;
    return {
      items: spec.events.map(function (e, i) { return {id: "event-" + i, label: e.date + (e.end ? " – " + e.end : "") + " · " + e.label, detail: e.detail + (e.image && e.image.credit ? " (" + T("picture: ~imagem: ") + e.image.credit + ")" : "")}; }),
      hint: T("Select an event for details; drag to move, scroll to zoom.~Selecione um evento para detalhes; arraste para mover, role para ampliar."),
      ready: pics ? Promise.all(Array.prototype.map.call(sheet.querySelectorAll("img"), function (im) { return im.decode ? im.decode().catch(function () {}) : null; })).then(function () { draw(); }) : Promise.resolve(),
      about: {lang: lang, credits: spec.events.filter(function (e) { return e.image && e.image.credit && (AV.images || {})[e.image.ref]; }).map(function (e) { return e.label + ": " + e.image.credit; })},
      focus: function (id) { sel = id; mark(); var b = nodes[id]; if (b && (wide > W + 4 || P.mode === "rail" || sheet.offsetHeight > H + 4)) { var m = new DOMMatrix(getComputedStyle(b).transform); roll.scrollTo({left: P.mode === "rail" ? 0 : m.m41 - W / 2 + b.offsetWidth / 2, top: m.m42 - H / 2 + b.offsetHeight / 2, behavior: AV.quiet() ? "auto" : "smooth"}); } },
      reset: function () { sel = null; zoom = 1; draw(true); roll.scrollTo(0, 0); },
      resize: function () { if (Math.abs(roll.clientWidth - W) + Math.abs(roll.clientHeight - H) > 6) draw(); },
      snapshot: function () { return {layout: P.mode, to_scale: !!scale}; }
    };
  };
})();
