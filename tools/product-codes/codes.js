/* Product Codes: the parts with no screen, shared with .github/tests/product-codes.test.mjs.
   window.ProductCodes in the page, module.exports in the tests. */
(function (root) {
  'use strict';

  function lower(s) { return String(s == null ? '' : s).toLowerCase(); }
  // letters and digits only, so "SP060/1", "sp 0601" and "sp060-1" are the same
  function compact(s) { return lower(s).replace(/[^a-z0-9]/g, ''); }

  /* The look-up table in a range's file: a Product Learning category's section, or the file itself. */
  function tableOf(json, section) {
    if (!section) return json;
    var s = (json.sections || []).filter(function (x) { return x.id === section; })[0];
    if (!s) throw new Error('No section called ' + section);
    return s;
  }

  /* One list of rows from every range: entry = the index entry, table = what tableOf gave. */
  function build(list) {
    var rows = [];
    list.forEach(function (x) {
      x.table.rows.forEach(function (r) {
        var hay = lower([x.entry.title, r.group, r.name, r.ref, r.note].join(' '));
        rows.push({ range: x.entry.id, row: r, hay: hay, flat: compact(hay), code: compact(r.ref), n: rows.length });
      });
    });
    return rows;
  }

  /* Rows matching every typed word (in the name, group, code, note or range), best first:
     the exact code, then codes starting with what was typed, then everything else in list order. */
  function search(rows, query, range) {
    var words = lower(query).split(/\s+/).filter(Boolean), whole = compact(query);
    var out = rows.filter(function (x) {
      if (range && x.range !== range) return false;
      return words.every(function (w) { var c = compact(w); return x.hay.indexOf(w) >= 0 || (c && x.flat.indexOf(c) >= 0); });
    });
    if (!whole) return out;
    var rank = function (x) { return x.code === whole ? 0 : x.code.indexOf(whole) === 0 ? 1 : 2; };
    return out.sort(function (a, b) { return rank(a) - rank(b) || a.n - b.n; });
  }

  var api = { compact: compact, tableOf: tableOf, build: build, search: search };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.ProductCodes = api;
})(this);
