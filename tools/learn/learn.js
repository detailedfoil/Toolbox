/* Product Learning: the parts with no screen, shared with .github/tests/learn.test.mjs.
   window.Learn in the page, module.exports in the tests. */
(function (root) {
  'use strict';

  function fill(tpl, row) {
    return String(tpl).replace(/\{(\w+)\}/g, function (all, k) { return row[k] == null ? '' : String(row[k]); });
  }

  // a small seeded random (so the tests can repeat a quiz); Math.random when no seed
  function rng(seed) {
    if (seed == null) return Math.random;
    var s = seed >>> 0;
    return function () { s = (s + 0x6D2B79F5) >>> 0; var t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  function shuffle(list, rand) {
    var a = list.slice(), r = rand || Math.random;
    for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(r() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; }
    return a;
  }

  // a short stable id for a card or question, for saving progress
  function key(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0).toString(36);
  }

  function tables(cat) { return (cat.sections || []).filter(function (s) { return s.type === 'table'; }); }
  function usable(row) { return !row.unsure && !row.noQuiz; }

  /* Every flashcard for a category: the written ones (deck "words") and one per table row (deck "codes"). */
  function cards(cat) {
    // a picture card's id includes its photo, as every picture card asks the same question
    var out = (cat.cards || []).map(function (c) { return { id: key(c.front + (c.img || '')), front: c.front, back: c.back, deck: c.img ? 'pics' : 'words', img: c.img }; });
    tables(cat).forEach(function (t) {
      if (!t.card) return;
      t.rows.filter(usable).forEach(function (r) {
        var front = fill(t.card.front, r), back = fill(t.card.back, r);
        out.push({ id: key(front), front: front, back: back, deck: 'codes', shape: r.shape });
      });
    });
    return out;
  }

  /* Questions made from a table: for {ask, field}, a row's field is the answer and three other rows' values are the wrong ones. */
  function tableQuestions(cat) {
    var out = [];
    tables(cat).forEach(function (t) {
      var rows = t.rows.filter(usable);
      (t.quiz || []).forEach(function (spec) {
        rows.forEach(function (r) {
          var right = String(r[spec.field]) + (spec.suffix || '');
          var others = [];
          rows.forEach(function (o) {
            var v = String(o[spec.field]) + (spec.suffix || '');
            if (v !== right && others.indexOf(v) < 0) others.push(v);
          });
          if (others.length < 3) return;
          out.push({ id: key(fill(spec.ask, r)), q: fill(spec.ask, r), right: right, wrong: others, made: true });
        });
      });
    });
    return out;
  }

  /* A quiz of n questions: about two thirds written questions, the rest made from the tables. Options shuffled.
     Photo questions ({img}, "Which product is in the photo?") are at most 4 in 10, so the rest of the quiz isn't crowded out. */
  function quiz(cat, n, seed) {
    var rand = rng(seed);
    var all = shuffle(cat.quiz || [], rand).map(function (q) {
      return { id: key(q.q + (q.img || '')), q: q.q, img: q.img, right: q.options[q.answer], wrong: q.options.filter(function (o, i) { return i !== q.answer; }), explain: q.explain };
    });
    var pics = all.filter(function (q) { return q.img; }), plain = all.filter(function (q) { return !q.img; });
    var wantPics = Math.min(pics.length, Math.max(Math.round(n * 0.4), n - plain.length));
    var written = plain.slice(0, n - wantPics).concat(pics.slice(0, wantPics));
    var made = shuffle(tableQuestions(cat), rand);
    var wantMade = Math.min(made.length, Math.round(n / 3)), wantWritten = Math.min(written.length, n - wantMade);
    wantMade = Math.min(made.length, n - wantWritten);
    var picked = shuffle(written.slice(0, wantWritten).concat(made.slice(0, wantMade).map(function (q) {
      return { id: q.id, q: q.q, right: q.right, wrong: shuffle(q.wrong, rand).slice(0, 3) };
    })), rand);
    return picked.map(function (q) {
      var options = shuffle([q.right].concat(q.wrong), rand);
      return { id: q.id, q: q.q, img: q.img, options: options, answer: options.indexOf(q.right), explain: q.explain };
    });
  }

  /* Radius: (A² + B²) / 2B. a = half the chord, b = the rise, both in metres. */
  function radiusFrom(a, b) { return b > 0 ? (a * a + b * b) / (2 * b) : NaN; }

  /* Which radius units suit a radius r (metres) for one table row: the nearest stocked radius at or below and above. */
  function radiusFit(sec, row, r) {
    var at = row.at.slice().sort(function (x, y) { return x - y; });
    var below = null, above = null;
    at.forEach(function (v) { if (v <= r + 1e-9) below = v; if (v >= r - 1e-9 && above == null) above = v; });
    var per = function (v) { var i = sec.radii.indexOf(v); return i < 0 ? null : sec.perQuarter[i]; };
    return { exact: below != null && Math.abs(below - r) < 1e-9, below: below, above: above, perBelow: below == null ? null : per(below), perAbove: above == null ? null : per(above), straights: r > 12 };
  }

  /* An end-on drawing of a profile, as SVG, from its width and height in mm. */
  function shape(s, px) {
    if (!s) return '';
    var w = s.w, h = s.h, k = s.k, d, extra = '';
    var r = Math.min(w, h) * 0.14;
    if (k === 'HB') {
      var off = Math.min(w * 0.3, 100 * Math.tan(15 * Math.PI / 180)), fr = Math.min(w, h) * 0.12;
      d = 'M0 ' + h + 'V0H' + (w - off - fr) + 'Q' + (w - off) + ' 0 ' + (w - off + fr * 0.3) + ' ' + fr + 'L' + w + ' 100V' + h + 'Z';
    } else if (k === 'BN' || k === 'EBN') {
      d = 'M0 ' + h + 'V0H' + (w - r) + 'Q' + w + ' 0 ' + w + ' ' + r + 'V' + h + 'Z';
    } else if (k === 'BNF') {
      d = 'M0 ' + h + 'V0H' + (w - r) + 'Q' + w + ' 0 ' + w + ' ' + r + 'V' + h + 'Z';
    } else if (k === 'SP') {
      var c = Math.min(75, w * 0.6);
      d = 'M0 ' + h + 'V0H' + (w - c) + 'L' + w + ' ' + c + 'V' + h + 'Z';
    } else if (k === 'ER') {
      d = 'M0 ' + h + 'V' + (w / 2) + 'A' + (w / 2) + ' ' + (w / 2) + ' 0 0 1 ' + w + ' ' + (w / 2) + 'V' + h + 'Z';
    } else if (k === 'CD') {
      var m = s.m || 25, dd = s.d || 25;
      d = 'M0 ' + h + 'V0H' + m + 'Q' + (w / 2) + ' ' + (dd * 2) + ' ' + (w - m) + ' 0H' + w + 'V' + h + 'Z';
    } else if (k === 'CDV') {
      var mv = s.m || 38, dv = s.d || 13;
      d = 'M0 ' + h + 'V0H' + mv + 'L' + (mv + 25) + ' ' + dv + 'H' + (w - mv - 25) + 'L' + (w - mv) + ' 0H' + w + 'V' + h + 'Z';
    } else if (k === 'CG') {
      var n = s.n || 3, step = w / (n + 1), g = 12;
      d = 'M0 ' + h + 'V0';
      for (var i = 1; i <= n; i++) d += 'H' + (i * step - g) + 'L' + (i * step) + ' ' + g + 'L' + (i * step + g) + ' 0';
      d += 'H' + w + 'V' + h + 'Z';
    } else {
      d = 'M0 0H' + w + 'V' + h + 'H0Z';
    }
    var size = px || 64, pad = 8, vw = w + pad * 2, vh = h + pad * 2, big = Math.max(vw, vh);
    return '<svg class="shape" viewBox="' + (-pad - (big - vw) / 2) + ' ' + (-pad - (big - vh) / 2) + ' ' + big + ' ' + big + '" width="' + size + '" height="' + size + '" role="img" aria-label="' + k + ' profile, ' + w + ' x ' + h + ' mm"><path d="' + d + '"/>' + extra + '</svg>';
  }

  var api = { fill: fill, shuffle: shuffle, rng: rng, key: key, cards: cards, tableQuestions: tableQuestions, quiz: quiz, radiusFrom: radiusFrom, radiusFit: radiusFit, shape: shape };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Learn = api;
})(this);
