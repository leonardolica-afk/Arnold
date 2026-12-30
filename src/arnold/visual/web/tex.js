/* Typefaces and typeset maths. The page may not load anything, so its fonts travel inside it as data
 * (window.ARNOLD_FONTS, written by the build) and are registered from those bytes. KaTeX draws formulas
 * with "trust" off: no links, no markup, no files; a formula it cannot read is shown as plain text. */
(function () {
  "use strict";
  var AV = window.AV, ready = null;
  function bytes(b64) {
    var s = atob(b64), n = s.length, a = new Uint8Array(n);
    for (var i = 0; i < n; i++) a[i] = s.charCodeAt(i);
    return a.buffer;
  }
  /* Resolves when the page's own typefaces are usable (or after a short wait: text then shows in a
     fallback face, which is never a reason not to draw). */
  AV.fontsReady = function () {
    if (ready) return ready;
    var list = window.ARNOLD_FONTS || [], jobs = [];
    window.ARNOLD_FONTS = null;                          // the text form is not needed again
    list.forEach(function (f) {
      try {
        var face = new FontFace(f.family, bytes(f.data), {weight: f.weight || "400", style: f.style || "normal"});
        document.fonts.add(face);
        jobs.push(face.load().catch(function () {}));
      } catch (e) { /* the fallback face is used */ }
    });
    ready = Promise.race([Promise.all(jobs), new Promise(function (r) { setTimeout(r, 1500); })]).then(function () { AV.textWidth.forget(); });
    return ready;
  };
  /* Typeset ``src`` into ``el``; display: true for a formula on a line of its own. */
  AV.tex = function (src, el, display) {
    el.classList.add("av-tex");
    try {
      katex.render(String(src), el, {displayMode: !!display, throwOnError: true, trust: false, strict: "ignore", output: "html", maxSize: 20, maxExpand: 200,
                                     colorIsTextColor: false});
    } catch (e) {
      el.textContent = String(src);
      el.classList.add("plain");
    }
    return el;
  };
  /* Text with formulas between $ signs: the words as text nodes, the formulas typeset. */
  AV.rich = function (text, el) {
    String(text == null ? "" : text).split(/(\$[^$\n]{1,300}\$)/).forEach(function (part) {
      if (/^\$[^$]+\$$/.test(part)) { var s = AV.el("span"); AV.tex(part.slice(1, -1), s, false); el.appendChild(s); }
      else if (part) el.appendChild(document.createTextNode(part));
    });
    return el;
  };
})();
