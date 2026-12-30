/* Formulas (Arnold's own): a small, safe reader for maths typed by the user or written by a model.
 * Text becomes a tree, and the tree becomes closures, TeX or Python text. Nothing is ever evaluated as
 * code. The grammar is the same as arnold/visual/expr.py; tests/fixtures/expr_cases.json holds both to it:
 *   + - * / ^ (or **), unary minus, ( ), |x|, x² x³, implicit products (2x, 3sin(x), (x+1)(x-1), kx),
 *   comparisons < > <= >= == != and "and", "or", "not" (1 or 0), functions of one to five arguments,
 *   pi, e, tau, and Greek letters for names (θ is theta). */
(function () {
  "use strict";
  var AV = window.AV = window.AV || {};
  var M = Math, NaNv = NaN;
  function one(f) { return [1, 1, f]; }
  /* A table that inherits nothing, so that "constructor" or "__proto__" is never a known name. */
  function table(o) { return Object.assign(Object.create(null), o); }
  var F = table({
    sin: one(M.sin), cos: one(M.cos), tan: one(M.tan), asin: one(M.asin), acos: one(M.acos), atan: one(M.atan),
    sinh: one(M.sinh), cosh: one(M.cosh), tanh: one(M.tanh), exp: one(M.exp), ln: one(M.log), log: one(M.log),
    log10: one(M.log10), log2: one(M.log2), sqrt: one(M.sqrt), cbrt: one(M.cbrt), abs: one(M.abs), floor: one(M.floor),
    ceil: one(M.ceil), round: one(function (x) { return M.floor(x + 0.5); }), sign: one(M.sign), sec: one(function (x) { return 1 / M.cos(x); }),
    csc: one(function (x) { return 1 / M.sin(x); }), cot: one(function (x) { return 1 / M.tan(x); }),
    step: one(function (x) { return x >= 0 ? 1 : 0; }), sinc: one(function (x) { return x === 0 ? 1 : M.sin(x) / x; }),
    min: [2, 5, function () { return M.min.apply(null, arguments); }], max: [2, 5, function () { return M.max.apply(null, arguments); }],
    mod: [2, 2, function (a, b) { return a - b * M.floor(a / b); }], hypot: [2, 2, function (a, b) { return M.sqrt(a * a + b * b); }],
    atan2: [2, 2, M.atan2], pow: [2, 2, power], clamp: [3, 3, function (x, a, b) { return x < a ? a : x > b ? b : x; }],
    "if": [3, 3, function (c, a, b) { return c ? a : b; }]
  });
  var ALIAS = table({sen: "sin", tg: "tan", arcsin: "asin", arccos: "acos", arctan: "atan", raiz: "sqrt", se: "if", sgn: "sign", heaviside: "step"});
  var CONST = table({pi: M.PI, e: M.E, tau: 2 * M.PI});
  var GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "κ": "kappa", "λ": "lambda", "μ": "mu",
               "ν": "nu", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "ω": "omega", "π": "pi", "Ω": "Omega"};
  function power(a, b) { var v = M.pow(a, b); return typeof v === "number" ? v : NaNv; }
  function bad(msg) { throw new Error(msg); }

  function tokens(src, names) {
    var s = String(src == null ? "" : src).replace(/[\u2212\u2013]/g, "-").replace(/[·×]/g, "*").replace(/÷/g, "/").replace(/√/g, " sqrt ")
      .replace(/≤/g, "<=").replace(/≥/g, ">=").replace(/≠/g, "!=").replace(/[α-ωΩ]/g, function (c) { return GREEK[c] ? " " + GREEK[c] + " " : c; }).trim();
    if (!s) bad("write a formula");
    if (s.length > 200) bad("the formula is too long");
    var re = /\s*(?:(\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+)|([A-Za-z_][A-Za-z0-9_]*)|(\*\*|<=|>=|==|!=|[-+*\/^()|,<>²³]))/y;
    var out = [], pos = 0, m, set = Object.create(null);
    names.forEach(function (n) { set[n] = 1; });
    while (pos < s.length) {
      re.lastIndex = pos;
      m = re.exec(s);
      if (!m) { if (!s.slice(pos).trim()) break; bad("unexpected " + s.slice(pos).trim()[0]); }
      pos = re.lastIndex;
      if (m[1] != null) out.push(["num", parseFloat(m[1])]);
      else if (m[2] != null) word(m[2]);
      else out.push(["op", m[3] === "**" ? "^" : m[3]]);
    }
    function known(w) {
      var low = w.toLowerCase();
      if (set[w]) return ["var", w];
      if (low === "and" || low === "or" || low === "not") return ["op", low];
      if (F[low] || ALIAS[low]) return ["fn", ALIAS[low] || low];
      if (low in CONST) return ["num", CONST[low], low];
      if (set[low]) return ["var", low];
      return null;
    }
    // "kx" or "sinx" without a space: the longest known pieces, left to right
    function word(w) {
      var k = known(w), rest = w, parts = [];
      if (k) { out.push(k); return; }
      while (rest) {
        var hit = null;
        for (var n = rest.length; n > 0; n--) { hit = known(rest.slice(0, n)); if (hit) { parts.push(hit); rest = rest.slice(n); break; } }
        if (!hit) bad("unknown name " + w.slice(0, 16));
      }
      parts.forEach(function (p) { out.push(p); });
    }
    // implicit products
    var full = [], bars = 0;
    out.forEach(function (t) {
      var p = full[full.length - 1], ends = p && (p[0] === "num" || p[0] === "var" || (p[0] === "op" && (p[1] === ")" || p[1] === "²" || p[1] === "³" || p[1] === "|]")));
      if (t[0] === "op" && t[1] === "|") {                 // an opening or a closing bar
        if (bars && ends) { bars--; full.push(["op", "|]"]); return; }
        if (ends) full.push(["op", "*"]);
        bars++; full.push(["op", "[|"]); return;
      }
      if (ends && (t[0] === "num" || t[0] === "var" || t[0] === "fn" || (t[0] === "op" && t[1] === "("))) full.push(["op", "*"]);
      full.push(t);
    });
    return full;
  }

  function parse(src, names) {
    var T = tokens(src, names || ["x"]), i = 0, depth = 0;
    function is(op) { return i < T.length && T[i][0] === "op" && T[i][1] === op; }
    function eat(op) { if (!is(op)) bad(i < T.length ? "unexpected " + String(T[i][1]).replace(/[\[\]]/g, "") : "the formula is not finished"); i++; }
    function deep(fn) { if (++depth > 40) bad("the formula is too deep"); var r = fn(); depth--; return r; }
    function either() { var a = both(); while (is("or")) { i++; a = ["bin", "or", a, both()]; } return a; }
    function both() { var a = negated(); while (is("and")) { i++; a = ["bin", "and", a, negated()]; } return a; }
    function negated() { if (is("not")) { i++; return ["not", deep(negated)]; } return compare(); }
    function compare() {
      var a = sum(), ops = ["<", ">", "<=", ">=", "==", "!="];
      for (var k = 0; k < ops.length; k++) if (is(ops[k])) { i++; return ["bin", ops[k], a, sum()]; }
      return a;
    }
    function sum() { var a = product(); while (is("+") || is("-")) { var op = T[i++][1]; a = ["bin", op, a, product()]; } return a; }
    function product() { var a = unary(); while (is("*") || is("/")) { var op = T[i++][1]; a = ["bin", op, a, unary()]; } return a; }
    function unary() {
      if (is("-")) { i++; return ["neg", deep(unary)]; }
      if (is("+")) { i++; return deep(unary); }
      return raised();
    }
    function raised() { var a = postfix(); if (is("^")) { i++; return ["bin", "^", a, deep(unary)]; } return a; }
    function postfix() { var a = atom(); while (is("²") || is("³")) { a = ["bin", "^", a, ["num", T[i++][1] === "²" ? 2 : 3]]; } return a; }
    function atom() {
      var t = T[i];
      if (!t) bad("the formula is not finished");
      if (t[0] === "num") { i++; return t; }
      if (t[0] === "var") { i++; return t; }
      if (t[0] === "fn") {
        i++;
        var f = F[t[1]], args = [];
        if (is("(")) {
          i++; args.push(deep(either));
          while (is(",")) { i++; args.push(deep(either)); }
          eat(")");
        } else if (f[0] === 1) args.push(deep(unary));
        else bad(t[1] + " needs brackets");
        if (args.length < f[0] || args.length > f[1]) bad(t[1] + " takes " + (f[0] === f[1] ? f[0] : f[0] + " to " + f[1]) + " values");
        return ["call", t[1], args];
      }
      if (is("(")) { i++; var a = deep(either); eat(")"); return a; }
      if (is("[|")) { i++; var b = deep(either); eat("|]"); return ["call", "abs", [b]]; }
      return bad("unexpected " + String(t[1]).replace(/[\[\]]/g, ""));
    }
    var tree = either();
    if (i < T.length) bad("unexpected " + String(T[i][1]).replace(/[\[\]]/g, ""));
    return tree;
  }

  /* The tree as nested closures over one array of values: fast enough for thousands of points a frame. */
  function closure(n, at) {
    if (n[0] === "num") { var c = n[1]; return function () { return c; }; }
    if (n[0] === "var") { var k = at[n[1]]; return function (v) { return v[k]; }; }
    if (n[0] === "neg") { var g = closure(n[1], at); return function (v) { return -g(v); }; }
    if (n[0] === "not") { var h = closure(n[1], at); return function (v) { return h(v) ? 0 : 1; }; }
    if (n[0] === "call") {
      var f = F[n[1]][2], a = n[2].map(function (x) { return closure(x, at); });
      if (n[1] === "if") return function (v) { return a[0](v) ? a[1](v) : a[2](v); };
      if (a.length === 1) { var a0 = a[0]; return function (v) { return f(a0(v)); }; }
      if (a.length === 2) return function (v) { return f(a[0](v), a[1](v)); };
      return function (v) { return f.apply(null, a.map(function (x) { return x(v); })); };
    }
    var l = closure(n[2], at), r = closure(n[3], at);
    switch (n[1]) {
      case "+": return function (v) { return l(v) + r(v); };
      case "-": return function (v) { return l(v) - r(v); };
      case "*": return function (v) { return l(v) * r(v); };
      case "/": return function (v) { return l(v) / r(v); };
      case "^":
        if (n[3][0] === "num" && n[3][1] === 2) return function (v) { var x = l(v); return x * x; };
        if (n[3][0] === "num" && n[3][1] === 3) return function (v) { var x = l(v); return x * x * x; };
        return function (v) { return power(l(v), r(v)); };
      case "<": return function (v) { return l(v) < r(v) ? 1 : 0; };
      case ">": return function (v) { return l(v) > r(v) ? 1 : 0; };
      case "<=": return function (v) { return l(v) <= r(v) ? 1 : 0; };
      case ">=": return function (v) { return l(v) >= r(v) ? 1 : 0; };
      case "==": return function (v) { return l(v) === r(v) ? 1 : 0; };
      case "!=": return function (v) { return l(v) !== r(v) ? 1 : 0; };
      case "and": return function (v) { return l(v) && r(v) ? 1 : 0; };
      default: return function (v) { return l(v) || r(v) ? 1 : 0; };
    }
  }
  function compile(src, names) {
    names = names || ["x"];
    var tree = parse(src, names), at = {};
    names.forEach(function (n, i) { at[n] = i; });
    var run = closure(tree, at), n = names.length, box = new Array(n), fn;
    if (n === 1) fn = function (a) { box[0] = a; return run(box); };
    else if (n === 2) fn = function (a, b) { box[0] = a; box[1] = b; return run(box); };
    else fn = function () { for (var i = 0; i < n; i++) box[i] = arguments[i]; return run(box); };
    fn.of = run;                                      // fn.of([values in the order of the names])
    fn.tree = tree;
    return fn;
  }

  // -- the tree as TeX and as Python text -------------------------------------------------------------
  var NAMES = /^(alpha|beta|gamma|delta|epsilon|theta|kappa|lambda|mu|nu|rho|sigma|tau|phi|omega|Omega|pi)$/;
  function texName(s) {
    var m = /^([A-Za-z]+?)_?(\d+)$/.exec(s);
    if (m) return texName(m[1]) + "_{" + m[2] + "}";
    if (NAMES.test(s)) return "\\" + s;
    return s.length === 1 ? s : "\\mathrm{" + s.replace(/_/g, "\\_") + "}";
  }
  function num(v) { return String(+v.toPrecision(12)); }
  var RANK = {or: 1, and: 2, "<": 3, ">": 3, "<=": 3, ">=": 3, "==": 3, "!=": 3, "+": 4, "-": 4, "*": 5, "/": 5, "^": 7};
  function rank(n) { return n[0] === "bin" ? (n[1] === "/" ? 8 : RANK[n[1]]) : n[0] === "neg" ? 4.5 : n[0] === "not" ? 2.5 : 9; }
  function tex(n) {
    function wrap(x, min) { return rank(x) < min ? "\\left(" + tex(x) + "\\right)" : tex(x); }
    if (n[0] === "num") return n[2] === "pi" ? "\\pi" : n[2] === "e" ? "e" : n[2] === "tau" ? "\\tau" : num(n[1]);
    if (n[0] === "var") return texName(n[1]);
    if (n[0] === "neg") return "-" + wrap(n[1], 4.6);
    if (n[0] === "not") return "\\lnot " + wrap(n[1], 9);
    if (n[0] === "call") {
      var a = n[2].map(tex), f = n[1];
      if (f === "sqrt") return "\\sqrt{" + a[0] + "}";
      if (f === "cbrt") return "\\sqrt[3]{" + a[0] + "}";
      if (f === "abs") return "\\left|" + a[0] + "\\right|";
      if (f === "exp") return "e^{" + a[0] + "}";
      if (f === "floor" || f === "ceil") return "\\l" + f + " " + a[0] + " \\r" + f;
      var op = /^(sin|cos|tan|sinh|cosh|tanh|ln|log|min|max|sec|csc|cot)$/.test(f) ? "\\" + (f === "log" ? "ln" : f)
        : f === "asin" ? "\\arcsin" : f === "acos" ? "\\arccos" : f === "atan" ? "\\arctan" : f === "log10" ? "\\log_{10}" : f === "log2" ? "\\log_{2}"
        : "\\operatorname{" + f + "}";
      return op + "\\left(" + a.join(",\\,") + "\\right)";
    }
    var o = n[1], l = n[2], r = n[3];
    if (o === "/") return "\\frac{" + tex(l) + "}{" + tex(r) + "}";
    if (o === "^") return (l[0] === "bin" || l[0] === "neg" || l[0] === "call" ? "\\left(" + tex(l) + "\\right)" : tex(l)) + "^{" + tex(r) + "}";
    if (o === "*") {
      var a1 = wrap(l, 5), b1 = wrap(r, 5);
      var figure = /^\d/.test(b1) || r[0] === "neg";                  // 2·3 and x·(-1) need their dot
      return a1 + (figure ? " \\cdot " : l[0] === "num" && !l[2] ? "" : " ") + b1;
    }
    var sym = {"<=": "\\le ", ">=": "\\ge ", "==": "=", "!=": "\\ne ", and: "\\land ", or: "\\lor ", "<": "\\lt ", ">": "\\gt "}[o] || o;
    return wrap(l, RANK[o]) + " " + sym + " " + wrap(r, RANK[o] + 0.5);
  }
  var PY = {ln: "np.log", log: "np.log", abs: "np.abs", asin: "np.arcsin", acos: "np.arccos", atan: "np.arctan", atan2: "np.arctan2", min: "np.minimum",
            max: "np.maximum", mod: "np.mod", clamp: "np.clip", "if": "np.where", pow: "np.power"};
  function python(n) {
    function wrap(x, min) { return rank(x) < min || (x[0] === "bin" && x[1] === "/" && min > 5) ? "(" + python(x) + ")" : python(x); }
    if (n[0] === "num") return n[2] === "pi" ? "np.pi" : n[2] === "e" ? "np.e" : n[2] === "tau" ? "2 * np.pi" : num(n[1]);
    if (n[0] === "var") return n[1] === "lambda" ? "lam" : n[1];
    if (n[0] === "neg") return "-" + wrap(n[1], 4.6);
    if (n[0] === "not") return "np.logical_not(" + python(n[1]) + ")";
    if (n[0] === "call") {
      var a = n[2].map(python).join(", ");
      if (n[1] === "sec" || n[1] === "csc" || n[1] === "cot") return "1 / np." + {sec: "cos", csc: "sin", cot: "tan"}[n[1]] + "(" + a + ")";
      if (n[1] === "step") return "np.heaviside(" + a + ", 1)";
      if (n[1] === "sinc") return "np.sinc((" + a + ") / np.pi)";
      return (PY[n[1]] || "np." + n[1]) + "(" + a + ")";
    }
    if (n[1] === "and" || n[1] === "or") return "np.logical_" + n[1] + "(" + python(n[2]) + ", " + python(n[3]) + ")";
    if (n[1] === "^") return n[2][2] === "e" ? "np.exp(" + python(n[3]) + ")" : wrap(n[2], 8) + "**" + wrap(n[3], 8);
    if (n[1] === "/") return wrap(n[2], 5) + " / " + wrap(n[3], 5.5);
    return wrap(n[2], RANK[n[1]]) + " " + n[1] + " " + wrap(n[3], RANK[n[1]] + 0.5);
  }
  function uses(tree, name) {
    if (tree[0] === "var") return tree[1] === name;
    return tree.some(function (x) { return Array.isArray(x) && (typeof x[0] === "string" ? uses(x, name) : x.some(function (y) { return uses(y, name); })); });
  }
  AV.expr = {parse: parse, compile: compile, uses: uses,
             tex: function (src, names) { return tex(typeof src === "string" ? parse(src, names) : src); },
             texName: texName,
             python: function (src, names) { return python(typeof src === "string" ? parse(src, names) : src); }};
})();
