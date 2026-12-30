/* A short lesson to play through (Arnold's own): explanations, questions with feedback, things to put in
 * order, and simulations with a goal to reach. Everything is judged in the page from the lesson's own data;
 * answers go nowhere. */
(function () {
  "use strict";
  var AV = window.AV;
  var NEEDS = {explain: [], choice: ["options", "answer"], number: ["answer"], order: ["items"], explore: ["lab", "goal"]};
  AV.semantics.lesson = function (spec) {
    spec.steps.forEach(function (s) {
      NEEDS[s.type].forEach(function (k) { if (!(k in s)) AV.fail("lesson", "has a step without " + k); });
      if (s.type === "choice" && !(s.answer % 1 === 0 && s.answer >= 0 && s.answer < s.options.length)) AV.fail("lesson", "marks an answer that does not exist");
      if (s.lab) AV.semantics.lab({lab: s.lab, preset: s.preset, params: s.params});
      if (s.goal) {
        var d = AV.labDef(s.lab || ""), g = s.goal;
        if (!d) AV.fail("lesson", "has a goal but nothing to explore");
        if (!(d.stats || []).some(function (x) { return x[0] === g.figure; }) && !d.controls.some(function (c) { return c.id === g.figure; })) AV.fail("lesson", "measures something the simulation does not show");
        if (!("min" in g) && !("max" in g)) AV.fail("lesson", "has a goal that cannot be reached");
      }
    });
  };
  function numberIn(text) {                                 // "1 250 m", "−3.2 %", "2.1·10⁻⁴" as a number
    var s = String(text == null ? "" : text).replace(/\u2212/g, "-").replace(/(\d)[\s\u00a0](?=\d{3}\b)/g, "$1"), m = /-?\d+(?:\.\d+)?(?:e-?\d+)?/i.exec(s);
    if (!m) return NaN;
    var v = parseFloat(m[0]), p = /·10([⁻⁰¹²³⁴-⁹]+)/.exec(s), k = /-?\d+(?:\.\d+)?([kMBT])\b/.exec(s);
    if (p) v *= Math.pow(10, +p[1].replace(/[⁻⁰¹²³⁴-⁹]/g, function (c) { return c === "⁻" ? "-" : "⁰¹²³⁴⁵⁶⁷⁸⁹".indexOf(c); }));
    if (k) v *= {k: 1e3, M: 1e6, B: 1e9, T: 1e12}[k[1]];
    return v;
  }
  AV.numberIn = numberIn;

  AV.renderers.lesson = function (body, spec, ctx) {
    var lang = spec.lang || "en", T = function (s) { return AV.tr(s, lang); }, n = spec.steps.length, at = -1, room = null, lab = null, watch = null, rnd = AV.random(11), gone = false;
    var log = spec.steps.map(function () { return {done: false, tries: 0, hint: false, shown: false}; });
    var wrap = AV.el("div", "av-lesson"), dots = AV.el("div", "av-steps"), stage = AV.el("div", "av-lesson-stage"), bar = AV.el("div", "av-lesson-bar"), say = AV.el("div", "say");
    [dots, stage, bar].forEach(function (x) { wrap.appendChild(x); });
    body.appendChild(wrap);
    spec.steps.forEach(function (_, i) { var b = AV.el("button"); b.type = "button"; b.setAttribute("aria-label", T("Step~Passo") + " " + (i + 1)); b.addEventListener("click", function () { if (i <= reached()) go(i, true); }); dots.appendChild(b); });
    function reached() { for (var i = 0; i < n; i++) if (!log[i].done) return i; return n; }
    function button(label, primary, icon, fn) { return AV.button(bar, {label: label, primary: primary, icon: icon, bare: true, onClick: fn}); }

    function foot() {
      bar.textContent = "";
      var s = spec.steps[at], q = log[at];
      bar.className = "av-lesson-bar" + (q.verdict ? " " + q.verdict : "");
      say.textContent = ""; bar.appendChild(say);
      if (q.verdict) { say.appendChild(AV.icon(q.verdict === "good" ? "check" : "reset", 18)); var p = AV.el("div"); p.appendChild(AV.el("b", null, q.line)); if (q.more) { var m = AV.el("p"); AV.rich(q.more, m); p.appendChild(m); } say.appendChild(p); }
      if (s.hint && !q.done && !q.hint) button(T("Hint~Dica"), false, "bulb", function () { q.hint = true; q.verdict = "hint"; q.line = T("Hint~Dica"); q.more = s.hint; foot(); });
      if (!q.done && q.tries >= 2 && s.type !== "explore") button(T("Show me~Mostre"), false, null, function () { q.shown = true; room.reveal(); finish(T("Here it is.~Aqui está."), s.why); });
      if (q.done || s.type === "explain") { button(at === n - 1 ? T("Finish~Terminar") : T("Continue~Continuar"), true, null, function () { q.done = true; go(at + 1, true); }); }
      else if (s.type === "explore") button(T("Skip~Pular"), false, null, function () { q.shown = true; q.done = true; go(at + 1, true); });
      else { room.check = button(T("Check~Conferir"), true, null, judge); room.check.disabled = !room.ready(); }
    }
    var YES = ["Right.~Certo.", "Exactly.~Exato.", "Spot on.~Na mosca.", "That's it.~É isso."], NO = ["Not quite.~Ainda não.", "Close, but no.~Quase, mas não.", "Not this one.~Não é essa."];
    function finish(line, more) { var q = log[at]; q.done = true; q.verdict = "good"; q.line = line; q.more = more; room.lock(); foot(); paintDots(); }
    function judge() {
      var s = spec.steps[at], q = log[at];
      if (q.done || !room.ready()) return;
      q.tries++;
      var r = room.judge();
      if (r === true) finish(T(YES[(q.tries + at) % YES.length]), s.why);
      else { q.verdict = "bad"; q.line = (typeof r === "string" ? r : T(NO[(q.tries + at) % NO.length])); q.more = s.hint && q.hint ? s.hint : q.tries === 1 && s.hint ? T("Try again, or take a hint.~Tente de novo ou peça uma dica.") : T("Try again.~Tente de novo."); if (!AV.quiet()) room.el.animate([{transform: "none"}, {transform: "translateX(-7px)"}, {transform: "translateX(6px)"}, {transform: "translateX(-3px)"}, {transform: "none"}], {duration: 320, easing: "ease-out"}); foot(); }
    }
    function paintDots() { Array.prototype.forEach.call(dots.children, function (b, i) { b.className = (log[i].done ? "done" : "") + (i === at ? " now" : ""); b.disabled = i > reached(); }); }

    // -- the ways to answer ----------------------------------------------------------------------------------
    var MAKE = {
      explain: function () { return {ready: function () { return true; }}; },
      choice: function (box, s) {
        var pick = -1, rows = s.options.map(function (o, i) {
          var b = AV.el("button", "av-choice"), t = AV.el("span"); b.type = "button"; b.appendChild(AV.el("i", null, String.fromCharCode(65 + i))); AV.rich(o, t); b.appendChild(t);
          b.addEventListener("click", function () { if (log[at].done) return; pick = i; rows.forEach(function (r, k) { r.classList.toggle("on", k === i); r.classList.remove("bad"); }); room.check.disabled = false; });
          b.addEventListener("dblclick", judge);
          box.appendChild(b); return b;
        });
        return {ready: function () { return pick >= 0; }, judge: function () { var ok = pick === s.answer; rows[pick].classList.toggle("bad", !ok); if (!ok) { rows[pick].classList.remove("on"); pick = -1; } return ok; },
                reveal: function () { pick = s.answer; }, lock: function () { rows.forEach(function (r, k) { r.disabled = true; r.classList.remove("on", "bad"); r.classList.toggle("good", k === s.answer); }); },
                key: function (e) { var k = e.key.toLowerCase(), i = /^[1-9]$/.test(k) ? +k - 1 : /^[a-e]$/.test(k) ? k.charCodeAt(0) - 97 : -1; if (rows[i]) { rows[i].click(); return true; } }};
      },
      number: function (box, s) {
        var f = AV.el("label", "av-answer"), i = document.createElement("input"); i.type = "text"; i.inputMode = "decimal"; i.autocomplete = "off"; i.spellcheck = false; i.setAttribute("aria-label", T("Your answer~Sua resposta")); i.placeholder = "?";
        f.appendChild(i); if (s.unit) f.appendChild(AV.el("span", null, s.unit)); box.appendChild(f);
        function read() { var t = i.value.trim().replace(/(\d),(\d)/g, "$1.$2"); if (!t) return NaN; try { return AV.expr.compile(t, [])(); } catch (e) { return NaN; } }     // "3/4" and "2*pi" are answers too
        i.addEventListener("input", function () { room.check.disabled = !isFinite(read()); });
        i.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); judge(); } });
        setTimeout(function () { if (!gone) i.focus({preventScroll: true}); }, 60);
        var off = s.tolerance != null ? s.tolerance : Math.max(Math.abs(s.answer) * 1e-3, 1e-9);
        return {ready: function () { return isFinite(read()); }, judge: function () { var v = read(); if (Math.abs(v - s.answer) <= off * 1.0000001) return true; return v > s.answer ? T("Too high.~Alto demais.") : T("Too low.~Baixo demais."); },
                reveal: function () { i.value = AV.fmt(s.answer, 6).replace(/ /g, ""); }, lock: function () { i.disabled = true; f.classList.add("good"); }};
      },
      order: function (box, s) {
        var ids = s.items.map(function (_, i) { return i; }), list = AV.el("div", "av-order"), rows = {}, drag = null;
        do { for (var i = ids.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)), x = ids[i]; ids[i] = ids[j]; ids[j] = x; } } while (ids.every(function (v, k) { return v === k; }));
        ids.forEach(function (id) {
          var r = AV.el("div", "av-order-row"), t = AV.el("span"), up = AV.iconButton("up", T("Move up~Subir")), down = AV.iconButton("down", T("Move down~Descer")); AV.rich(s.items[id], t);
          r.appendChild(AV.el("i", null, "")); r.appendChild(t); r.appendChild(up); r.appendChild(down); rows[id] = r; list.appendChild(r);
          up.addEventListener("click", function () { swap(ids.indexOf(id), -1); }); down.addEventListener("click", function () { swap(ids.indexOf(id), 1); });
          r.addEventListener("pointerdown", function (e) { if (log[at].done || e.target.closest("button")) return; drag = {id: id, y: e.clientY}; r.classList.add("held"); try { r.setPointerCapture(e.pointerId); } catch (x) { /* synthetic */ } });
          r.addEventListener("pointermove", function (e) {
            if (!drag || drag.id !== id) return;
            var d = e.clientY - drag.y, k = ids.indexOf(id), h = r.offsetHeight + 8; r.style.transform = "translateY(" + d + "px)";
            if (Math.abs(d) > h * 0.55 && ids[k + Math.sign(d)] != null) { swap(k, Math.sign(d), true); drag.y += Math.sign(d) * h; r.style.transform = "translateY(" + (e.clientY - drag.y) + "px)"; }
          });
          ["pointerup", "pointercancel"].forEach(function (k) { r.addEventListener(k, function () { if (!drag) return; drag = null; r.classList.remove("held"); if (!AV.quiet()) r.animate([{transform: r.style.transform || "none"}, {transform: "none"}], {duration: 160, easing: "ease-out"}); r.style.transform = ""; }); });
        });
        function number() { ids.forEach(function (id, k) { rows[id].firstChild.textContent = k + 1; }); }
        function sort(skip) {                               // rows glide to their new places
          var old = {}; ids.forEach(function (id) { old[id] = rows[id].getBoundingClientRect().top; });
          ids.forEach(function (id) { list.appendChild(rows[id]); }); number();
          if (!AV.quiet()) ids.forEach(function (id) { var d = old[id] - rows[id].getBoundingClientRect().top; if (d && id !== skip) rows[id].animate([{transform: "translateY(" + d + "px)"}, {transform: "none"}], {duration: 220, easing: "cubic-bezier(.22,.8,.24,1)"}); });
        }
        function swap(k, d, held) { var m = k + d; if (log[at].done || m < 0 || m >= ids.length) return; var id = ids[k]; ids[k] = ids[m]; ids[m] = id; sort(held ? id : null); }
        number(); box.appendChild(list);
        return {ready: function () { return true; }, judge: function () { var ok = ids.filter(function (v, k) { return v === k; }).length; return ok === ids.length ? true : T("In place: ~No lugar: ") + ok + " / " + ids.length + "."; }, reveal: function () { ids = ids.slice().sort(function (a, b) { return a - b; }); sort(); }, lock: function () { list.classList.add("good"); }};
      },
      explore: function (box, s) {
        var d = AV.labDef(s.lab), name = ((d.stats || []).filter(function (x) { return x[0] === s.goal.figure; })[0] || [])[1] || d.controls.filter(function (c) { return c.id === s.goal.figure; }).map(function (c) { return c.label; })[0] || s.goal.figure;
        var g = AV.el("div", "av-goal"), v = AV.el("b", null, "–"), lo = s.goal.min, hi = s.goal.max;
        g.appendChild(AV.el("span", null, T("Goal~Meta"))); g.appendChild(AV.el("p", null, T(name) + " " + (lo != null && hi != null ? T("between ~entre ") + AV.fmt(lo) + T(" and ~ e ") + AV.fmt(hi) : lo != null ? "≥ " + AV.fmt(lo) : "≤ " + AV.fmt(hi)))); g.appendChild(v); box.appendChild(g);
        var held = 0;
        watch = setInterval(function () {
          if (!lab || log[at].done) return;
          var raw = s.goal.figure in lab.lab.p ? lab.lab.p[s.goal.figure] : lab.figure(s.goal.figure), x = typeof raw === "number" ? raw : numberIn(raw), ok = isFinite(x) && (lo == null || x >= lo) && (hi == null || x <= hi);
          v.textContent = raw == null ? "–" : typeof raw === "number" ? AV.fmt(raw) : raw; g.classList.toggle("near", ok); held = ok ? held + 1 : 0;
          if (held >= 4) { g.classList.add("good"); finish(T("Goal reached.~Meta alcançada."), s.why); }
        }, 120);
        return {ready: function () { return false; }, lock: function () { g.classList.add("good"); }, reveal: function () {}};
      }
    };

    function clear() { if (watch) { clearInterval(watch); watch = null; } if (lab) { if (lab.ro) lab.ro.disconnect(); if (lab.dispose) lab.dispose(); lab = null; } }
    function build(i) {
      var s = spec.steps[i], page = AV.el("div", "av-lesson-page" + (s.lab ? " with-lab" : "")), text = AV.el("div", "av-lesson-text"), p = AV.el("p", "q"), box = AV.el("div", "av-lesson-box");
      if (s.lab) { var hold = AV.el("div", "av-body av-lesson-lab"); page.appendChild(hold); }
      AV.rich(s.text, p); text.appendChild(p);
      if (s.tex) { var f = AV.el("div", "av-model"); AV.tex(s.tex, f, true); text.appendChild(f); }
      text.appendChild(box); page.appendChild(text); stage.appendChild(page);
      room = MAKE[s.type](box, s); room.el = box; room.lock = room.lock || function () {}; room.reveal = room.reveal || function () {};
      if (s.lab) {
        var def = AV.labDef(s.lab);
        lab = AV.runLab(hold, {select: function () {}, shown: ctx.shown, details: function () {}}, def, AV.labs[s.lab], {params: s.params, preset: s.preset, lang: lang});
        lab.ro = new ResizeObserver(function () { if (lab && !gone) lab.resize(); }); lab.ro.observe(hold);
      }
      return page;
    }
    function done() {
      var page = AV.el("div", "av-lesson-page end"), box = AV.el("div", "av-lesson-text"), asked = 0, first = 0, again = [];
      spec.steps.forEach(function (s, i) { if (s.type === "explain") return; asked++; if (log[i].tries <= 1 && !log[i].hint && !log[i].shown) first++; else again.push(i); });
      box.appendChild(AV.icon("check", 34)); box.appendChild(AV.el("h2", null, T("Lesson done~Lição concluída")));
      if (asked) box.appendChild(AV.el("p", "q", first + " / " + asked + " " + T("right the first time~de primeira")));
      if (again.length) { box.appendChild(AV.el("p", "s", T("Worth another look~Vale rever"))); again.forEach(function (i) { var b = AV.el("button", "av-choice"), t = AV.el("span", null, AV.plainText(spec.steps[i].text)); b.type = "button"; b.appendChild(AV.el("i", null, i + 1)); b.appendChild(t); b.addEventListener("click", function () { log[i] = {done: false, tries: 0, hint: false, shown: false}; go(i, true); }); box.appendChild(b); }); }
      page.appendChild(box); stage.appendChild(page);
      bar.textContent = ""; bar.className = "av-lesson-bar"; say.textContent = ""; bar.appendChild(say); room = {ready: function () { return false; }, lock: function () {}, reveal: function () {}};
      button(T("Start over~Recomeçar"), true, "reset", function () { log = log.map(function () { return {done: false, tries: 0, hint: false, shown: false}; }); go(0, true); });
      return page;
    }
    function go(i, mine) {
      if (i === at) return;
      var dir = i > at ? 1 : -1, old = stage.lastChild; clear(); at = i;
      var page = i >= n ? done() : build(i);
      if (i < n) { if (log[i].done) { room.reveal(); room.lock(); } foot(); }
      paintDots(); page.scrollTop = 0;
      if (old) {
        if (AV.quiet() || !mine) stage.removeChild(old);
        else { old.classList.add("leaving"); old.animate([{opacity: 1, transform: "none"}, {opacity: 0, transform: "translateX(" + (-26 * dir) + "px)"}], {duration: 170, easing: "ease-in", fill: "forwards"}).finished.then(function () { if (old.parentNode) stage.removeChild(old); }, function () {}); page.animate([{opacity: 0, transform: "translateX(" + (30 * dir) + "px)"}, {opacity: 1, transform: "none"}], {duration: 300, delay: 90, easing: "cubic-bezier(.22,.8,.24,1)", fill: "backwards"}); }
      }
      if (mine && i < n) ctx.select("step-" + i);
    }
    function key(e) {
      if (gone || !ctx.shown() || at >= n || /^(INPUT|TEXTAREA)$/.test((e.target && e.target.tagName) || "") || AV.menu.open()) return;
      if (e.key === "Enter" && !(e.target && e.target.closest && e.target.closest("button"))) { e.preventDefault(); if (log[at].done || spec.steps[at].type === "explain") { log[at].done = true; go(at + 1, true); } else judge(); return; }
      if (room.key && !e.ctrlKey && !e.metaKey && !e.altKey && room.key(e)) e.preventDefault();
    }
    window.addEventListener("keydown", key);
    go(0, false);
    return {
      items: spec.steps.map(function (s, i) { var t = AV.plainText(s.text); return {id: "step-" + i, label: String(i + 1), detail: t.length > 200 ? t.slice(0, 199) + "…" : t}; }),
      hint: T("Answer, then continue. Nothing is recorded.~Responda e continue. Nada é gravado."), ready: Promise.resolve(lab ? undefined : null), about: {lang: lang},
      focus: function (id) { var i = +id.slice(5); if (i !== at && i <= reached()) go(i, true); },
      reset: function () { log = log.map(function () { return {done: false, tries: 0, hint: false, shown: false}; }); at = -2; clear(); stage.textContent = ""; go(0, false); },
      resize: function () { if (lab) lab.resize(); },
      snapshot: function () { return {step: at, done: log.filter(function (q) { return q.done; }).length, steps: n}; },
      dispose: function () { gone = true; clear(); window.removeEventListener("keydown", key); }
    };
  };
})();
