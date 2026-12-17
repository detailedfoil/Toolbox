/* Product Learning page: the list of categories, then each category's notes, flashcards and quiz.
   Categories are JSON files in learn/data/, listed in learn/data/index.json. The logic is in learn.js. */
(function () {
  'use strict';
  var L = window.Learn;
  var app = document.getElementById('app');
  var back = document.getElementById('back');
  var STORE = 'learn-v1';
  var index = null, cache = {};

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function load() { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch (e) { return {}; } }
  function save(all) { try { localStorage.setItem(STORE, JSON.stringify(all)); } catch (e) {} }
  function prog(id) { var all = load(); return all[id] || { known: {} }; }
  function setProg(id, p) { var all = load(); all[id] = p; save(all); }
  function getJSON(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(url + ': ' + r.status); return r.json(); });
  }
  function getIndex() { return index ? Promise.resolve(index) : getJSON('learn/data/index.json').then(function (j) { index = j; return j; }); }
  function getCat(id) {
    if (cache[id]) return Promise.resolve(cache[id]);
    return getIndex().then(function (ix) {
      var entry = ix.categories.filter(function (c) { return c.id === id; })[0];
      if (!entry) throw new Error('No category called ' + id);
      if (entry.link) { location.replace(entry.link); return new Promise(function () {}); }     // a page of its own
      return getJSON('learn/data/' + entry.file).then(function (c) { cache[id] = c; return c; });
    });
  }

  function route() {
    var parts = location.hash.replace(/^#/, '').split('/');
    var id = decodeURIComponent(parts[0] || ''), view = parts[1] || 'learn', sec = parts[2];
    window.scrollTo(0, 0);
    if (!id) return home();
    back.href = '#'; back.textContent = '← All categories';
    getCat(id).then(function (cat) {
      document.title = cat.title + ' · Product Learning';
      if (view === 'cards') cardsView(cat);
      else if (view === 'quiz') quizView(cat);
      else { learnView(cat); if (sec) { var el = document.getElementById('s-' + sec); if (el) { el.open = true; el.scrollIntoView(); } } }
    }).catch(fail);
  }
  function fail(e) { app.innerHTML = '<div class="panel"><p>Couldn’t load this. Check you have signal and try again.</p><p class="muted small">' + esc(e.message) + '</p></div>'; }

  /* ---------- the list of categories ---------- */
  function home() {
    document.title = 'Product Learning · Keyline';
    back.href = '../keyline.html'; back.textContent = '← Keyline';
    getIndex().then(function (ix) {
      var html = '<header class="head"><p class="eyebrow">Keyline</p><h1>Product Learning</h1><p class="muted">Notes, flashcards and a quiz for each product category, and a game.</p></header><div class="cats">';
      ix.categories.forEach(function (c) {
        if (c.link) {      // a page of its own (a game) keeps its best score in localStorage under the entry's `best`
          var best = 0;
          try { best = Number(JSON.parse(localStorage.getItem(c.best || 'tpp-best'))) || 0; } catch (e) {}
          html += '<a class="cat panel" href="' + esc(c.link) + '"><span class="cat-icon">' + icon(c.icon) + '</span><span class="cat-text"><strong>' + esc(c.title) + '</strong><span class="muted small">' + esc(c.blurb) + '</span>' +
            '<span class="small prog">' + (best ? 'Best score ' + best.toLocaleString('en-GB') : 'Not played yet') + '</span></span><span class="arrow" aria-hidden="true">›</span></a>';
          return;
        }
        var p = prog(c.id), known = Object.keys(p.known || {}).length;
        html += '<a class="cat panel" href="#' + encodeURIComponent(c.id) + '"><span class="cat-icon">' + icon(c.icon) + '</span><span class="cat-text"><strong>' + esc(c.title) + '</strong><span class="muted small">' + esc(c.blurb) + '</span>' +
          '<span class="small prog">' + (known ? known + ' flashcards known' : 'Not started') + (p.best != null ? ' · best quiz ' + p.best + '/' + p.bestOf : '') + '</span></span><span class="arrow" aria-hidden="true">›</span></a>';
      });
      html += '</div><p class="muted small foot">More categories will be added here.</p>';
      app.innerHTML = html;
    }).catch(fail);
  }
  function icon(name) {
    if (name === 'kerb') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 20V9h9l3 3h6v8z"/><path d="M3 14h18"/></svg>';
    if (name === 'box') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5 12 3l9 4.5v9L12 21l-9-4.5z"/><path d="M3 7.5 12 12l9-4.5M12 12v9"/></svg>';
    if (name === 'game') return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="7" width="19" height="11" rx="5.5"/><path d="M7.5 10.5v4M5.5 12.5h4"/><circle cx="15.5" cy="11.5" r=".6"/><circle cx="17.5" cy="13.8" r=".6"/></svg>';
    if (name === 'map') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20z"/><path d="M9 4v13.5M15 6.5V20"/></svg>';
    if (name === 'pipe') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 8h9a5 5 0 0 1 5 5v9"/><path d="M2 14h7a1 1 0 0 1 1 1v7"/></svg>';
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="2"/></svg>';
  }

  function tabs(cat, on) {
    var id = encodeURIComponent(cat.id);
    var t = [['learn', 'Learn'], ['cards', 'Flashcards'], ['quiz', 'Quiz']];
    return '<header class="head"><p class="eyebrow">Product Learning</p><h1>' + esc(cat.title) + '</h1></header><nav class="tabs" role="tablist">' +
      t.map(function (x) { return '<a role="tab" aria-selected="' + (x[0] === on) + '" class="tab' + (x[0] === on ? ' on' : '') + '" href="#' + id + '/' + x[0] + '">' + x[1] + '</a>'; }).join('') + '</nav>';
  }

  /* ---------- Learn ---------- */
  function learnView(cat) {
    var html = tabs(cat, 'learn') + '<p class="intro">' + esc(cat.intro) + '</p><p class="muted small">Source: ' + esc(cat.source) + '</p>';
    html += '<nav class="chips" aria-label="Sections">' + cat.sections.map(function (s) { return '<a class="chip" href="#' + encodeURIComponent(cat.id) + '/learn/' + s.id + '">' + esc(s.title) + '</a>'; }).join('') + '</nav>';
    cat.sections.forEach(function (s, i) {
      html += '<details class="sec panel" id="s-' + s.id + '"' + (i === 0 ? ' open' : '') + '><summary><h2>' + esc(s.title) + '</h2></summary><div class="sec-body">' + (s.intro ? '<p class="muted">' + esc(s.intro) + '</p>' : '') + section(s, cat) + '</div></details>';
    });
    app.innerHTML = html;
    wireTable(); wireRadius(cat); wireProducts();
  }

  function gk(text, link) {
    return '<p class="gk"><b>General knowledge</b> (not from the source): ' + esc(text) + (link ? ' <a href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">Guidance</a>' : '') + '</p>';
  }

  function section(s, cat) {
    if (s.type === 'text') {
      return (s.paras || []).map(function (p) { return '<p>' + esc(p) + '</p>'; }).join('') +
        (s.bullets ? '<ul>' + s.bullets.map(function (b) { return '<li>' + esc(b) + '</li>'; }).join('') + '</ul>' : '') +
        (s.gk ? '<h3>' + esc(s.gk.title) + '</h3>' + s.gk.paras.map(function (p) { return gk(p, s.gk.link); }).join('') : '');
    }
    if (s.type === 'terms') {
      return '<dl class="terms">' + s.items.map(function (t) {
        return '<div class="term">' + (t.shape ? L.shape(t.shape, 64) : '<span class="noshape"></span>') + '<div><dt>' + esc(t.term) + (t.abbr ? ' <span class="abbr">' + esc(t.abbr) + '</span>' : '') + '</dt><dd>' + esc(t.text) + '</dd></div></div>';
      }).join('') + '</dl>';
    }
    if (s.type === 'ranges') {
      return '<div class="ranges">' + s.items.map(function (r) {
        return '<article class="range"><p class="fam">' + esc(r.family) + '</p><h3>' + esc(r.name) + '</h3><p class="tag">' + esc(r.tagline) + '</p>' +
          (r.sizes ? '<p><b>Sizes:</b> ' + esc(r.sizes) + '</p>' : '') +
          (r.profiles ? '<p><b>Profiles:</b> ' + r.profiles.map(esc).join('; ') + '</p>' : '') +
          (r.colours ? '<p><b>Colours:</b> ' + r.colours.map(esc).join(', ') + '</p>' : '') +
          '<ul>' + r.points.map(function (p) { return '<li>' + esc(p) + '</li>'; }).join('') + '</ul></article>';
      }).join('') + '</div>';
    }
    if (s.type === 'matrix') {
      return '<div class="scroll"><table class="matrix"><thead><tr><th>Shape</th>' + s.cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        s.rows.map(function (r, i) {
          var head = (i === 0 || s.rows[i - 1].group !== r.group) ? '<tr class="grp"><th colspan="' + (s.cols.length + 1) + '">' + esc(r.group) + '</th></tr>' : '';
          return head + '<tr><th>' + esc(r.label) + '</th>' + r.has.map(function (h, j) { return '<td>' + (h ? '<span class="tick" aria-label="' + esc(s.cols[j]) + ': yes">✓</span>' : '') + '</td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>';
    }
    if (s.type === 'table') {
      var key = s.key || {};
      var html = (cat ? '<p><a class="codes-link" href="product-codes.html#range=' + encodeURIComponent(cat.id) + '">Open in Product Codes, which searches every range</a></p>' : '') +
        '<input class="filter" type="search" placeholder="' + esc(s.placeholder || 'Search, e.g. HB2, quadrant, RK04') + '" aria-label="Search the table">' +
        '<p class="key small">' + Object.keys(key).map(function (k) { return '<span class="dot ' + k + '"></span>' + esc(key[k]); }).join(' &nbsp; ') + '</p><div class="rows">';
      s.rows.forEach(function (r, i) {
        if (i === 0 || s.rows[i - 1].group !== r.group) html += '<h3 class="rgrp">' + esc(r.group) + '</h3>';
        var bits = [r.kg != null ? r.kg + ' kg each' : '', r.qty ? r.qty + ' a pack' : '', r.pack ? (r.pack.toLocaleString('en-GB') + ' kg a pack') : ''].filter(Boolean).join(' · ');
        html += '<details class="row' + (r.unsure || r.packUnsure ? ' unsure' : '') + '" data-q="' + esc((r.group + ' ' + r.name + ' ' + r.ref).toLowerCase()) + '"><summary>' +
          (r.shape ? L.shape(r.shape, 48) : '<span class="noshape sm"></span>') +
          '<span class="rname">' + esc(r.name) + '<span class="small muted">' + bits + '</span></span><span class="ref">' + esc(r.ref) + '</span>' + (r.std ? '<span class="dot ' + r.std + '" title="' + esc(key[r.std]) + '"></span>' : '<span class="dot none"></span>') + '</summary>' +
          '<div class="rmore">' + (r.std ? '<p class="small">' + esc(key[r.std]) + '</p>' : '') + (r.note ? '<p class="small' + (r.unsure || r.packUnsure ? ' warn' : '') + '">' + esc(r.note) + '</p>' : '') + (r.shape ? '<p class="small muted">Drawn end-on, ' + r.shape.w + ' wide x ' + r.shape.h + ' tall.</p>' : '') + '</div></details>';
      });
      return html + '</div><p class="none-found muted" hidden>Nothing matches.</p>';
    }
    if (s.type === 'qa') {
      return '<dl class="qa">' + s.items.map(function (x) { return '<div><dt>' + esc(x.q) + '</dt><dd>' + esc(x.a) + (x.gk ? gk(x.gk.replace(/^General knowledge:\s*/, '')) : '') + '</dd></div>'; }).join('') + '</dl>';
    }
    if (s.type === 'radius') {
      var opts = s.rows.map(function (r, i) { return '<option value="' + i + '">' + esc(r.type.replace(/:.*/, '') + ' ' + r.type.replace(/^.*: /, '') + ', ' + r.size) + '</option>'; }).join('');
      var tbl = '<div class="scroll"><table class="matrix radius"><thead><tr><th>Unit</th>' + s.radii.map(function (r) { return '<th>' + r + ' m</th>'; }).join('') + '<th>kg</th></tr><tr class="sub"><th>Number per quarter circle</th>' + s.perQuarter.map(function (n) { return '<th>' + n + '</th>'; }).join('') + '<th></th></tr></thead><tbody>' +
        s.rows.map(function (r, i) {
          var head = (i === 0 || s.rows[i - 1].type !== r.type) ? '<tr class="grp"><th colspan="' + (s.radii.length + 2) + '">' + esc(r.type) + '</th></tr>' : '';
          return head + '<tr><th>' + esc(r.size) + '</th>' + s.radii.map(function (v) {
            var on = r.at.indexOf(v) >= 0, long = r.long && r.long[String(v)];
            return '<td>' + (on ? '<span class="tick">✓</span>' + (long ? '<span class="tiny">' + long + '</span>' : '') : '') + '</td>';
          }).join('') + '<td>' + r.kg.toFixed(1) + '</td></tr>';
        }).join('') + '</tbody></table></div><p class="small muted">✓ = ex stock. A small number under a tick is a longer face length (mm) for that one. Droppers aren’t counted per quarter circle.</p>';
      return tbl + '<div class="calc"><h3>Calculator</h3>' +
        '<p class="small">' + esc(s.formula) + '</p>' +
        '<div class="grid2"><label>A: half the line across (m)<input id="rc-a" type="number" inputmode="decimal" min="0" step="0.01"></label><label>B: gap to the curve (m)<input id="rc-b" type="number" inputmode="decimal" min="0" step="0.01"></label></div>' +
        '<label>Or type the radius (m)<input id="rc-r" type="number" inputmode="decimal" min="0" step="0.1"></label>' +
        '<label>Kerb<select id="rc-k">' + opts + '</select></label><div id="rc-out" class="out" aria-live="polite"></div></div>';
    }
    if (s.type === 'products') {
      // one entry per product: photo, name, other names, what it is, then the rest on a tap; its stock lines come from the codes table
      var codes = {};
      cat.sections.forEach(function (t) { if (t.type === 'table') t.rows.forEach(function (r) { if (r.product) (codes[r.product] = codes[r.product] || []).push(r); }); });
      var ph = '<input class="pfilter filter" type="search" placeholder="' + esc(s.placeholder || 'Search the products') + '" aria-label="Search the products"><div class="prods">';
      s.items.forEach(function (it, i) {
        if (i === 0 || s.items[i - 1].group !== it.group) ph += '<h3 class="rgrp pgrp">' + esc(it.group) + '</h3>';
        var lines = codes[it.id] || [];
        var hay = [it.group, it.name, it.aka, it.what, (it.points || []).join(' '), it.source, (it.tips || []).join(' '), lines.map(function (r) { return r.name + ' ' + r.ref; }).join(' ')].join(' ').toLowerCase();
        ph += '<details class="prod" id="p-' + esc(it.id) + '" data-q="' + esc(hay) + '"><summary>' +
          (it.img ? '<img class="pimg" src="learn/' + esc(it.img) + '" alt="" loading="lazy" width="64" height="64">' : '<span class="pimg"></span>') +
          '<span class="pname"><b>' + esc(it.name) + '</b>' + (it.aka ? '<span class="small muted">Also: ' + esc(it.aka) + '</span>' : '') + '</span></summary><div class="pmore">' +
          (it.img ? '<img class="pbig" src="learn/' + esc(it.img) + '" alt="' + esc(it.name) + '" loading="lazy">' : '') +
          '<p>' + esc(it.what) + '</p>' + (it.points && it.points.length ? '<ul>' + it.points.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>' : '') +
          (it.gk ? gk(it.gk) : '') +
          (it.tips ? it.tips.map(function (x) { return '<p class="tip"><b>Tip:</b> ' + esc(x) + '</p>'; }).join('') : '') +
          (it.source ? '<p class="small"><b>Where from:</b> ' + esc(it.source) + '</p>' : '') +
          (lines.length ? '<p class="small"><b>On POS:</b></p><ul class="plines small">' + lines.map(function (r) { return '<li><span class="ref">' + esc(r.ref) + (r.unsure ? ' ?' : '') + '</span> ' + esc(r.name) + '</li>'; }).join('') + '</ul>' : '') +
          '</div></details>';
      });
      return ph + '</div><p class="pnone muted" hidden>Nothing matches.</p>';
    }
    if (s.type === 'flags') {
      return '<ul class="flags">' + s.items.map(function (f) { return '<li>' + esc(f) + '</li>'; }).join('') + '</ul>';
    }
    return '';
  }

  function wireProducts() {
    Array.prototype.forEach.call(app.querySelectorAll('.pfilter'), function (input) {
      var body = input.parentNode;
      input.addEventListener('input', function () {
        var words = input.value.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
        Array.prototype.forEach.call(body.querySelectorAll('.prod'), function (row) {
          var q = row.getAttribute('data-q'), ok = words.every(function (w) { return q.indexOf(w) >= 0; });
          row.hidden = !ok; if (ok) shown++;
        });
        Array.prototype.forEach.call(body.querySelectorAll('.pgrp'), function (h) {
          var n = h.nextElementSibling, any = false;
          while (n && !n.classList.contains('pgrp')) { if (!n.hidden) any = true; n = n.nextElementSibling; }
          h.hidden = !any;
        });
        body.querySelector('.pnone').hidden = shown > 0;
      });
    });
  }

  function wireTable() {
    Array.prototype.forEach.call(app.querySelectorAll('.filter:not(.pfilter)'), function (input) {
      var body = input.parentNode;
      input.addEventListener('input', function () {
        var words = input.value.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
        Array.prototype.forEach.call(body.querySelectorAll('.row'), function (row) {
          var q = row.getAttribute('data-q'), ok = words.every(function (w) { return q.indexOf(w) >= 0; });
          row.hidden = !ok; if (ok) shown++;
        });
        Array.prototype.forEach.call(body.querySelectorAll('.rgrp'), function (h) {
          var n = h.nextElementSibling, any = false;
          while (n && !n.classList.contains('rgrp')) { if (!n.hidden) any = true; n = n.nextElementSibling; }
          h.hidden = !any;
        });
        body.querySelector('.none-found').hidden = shown > 0;
      });
    });
  }

  function wireRadius(cat) {
    var s = cat.sections.filter(function (x) { return x.type === 'radius'; })[0];
    if (!s) return;
    var a = document.getElementById('rc-a'), b = document.getElementById('rc-b'), r = document.getElementById('rc-r'), k = document.getElementById('rc-k'), out = document.getElementById('rc-out');
    function num(el) { return parseFloat(String(el.value).replace(',', '.')); }
    function show() {
      var radius = num(r), row = s.rows[+k.value], msg = '';
      if (!(radius > 0)) { out.innerHTML = '<p class="muted small">Type A and B, or the radius.</p>'; return; }
      var f = L.radiusFit(s, row, radius), nice = function (v) { return (Math.round(v * 100) / 100) + ' m'; };
      msg = '<p class="big">Radius ' + nice(radius) + '</p>';
      if (f.straights) msg += '<p>Over 12 m: straight units can be used.</p>';
      else if (f.exact) msg += '<p>' + esc(row.size) + ' comes in ' + nice(f.below) + (row.dropper ? '' : ': <b>' + f.perBelow + ' units</b> for a quarter circle (' + (f.perBelow * 2) + ' for a half, ' + (f.perBelow * 4) + ' for a full circle)') + '.</p>';
      else {
        var near = [f.below, f.above].filter(function (v) { return v != null; });
        msg += near.length ? '<p>' + esc(row.size) + ' isn’t stocked at that radius. Nearest: ' + near.map(function (v) { var i = s.radii.indexOf(v); return nice(v) + (row.dropper ? '' : ' (' + s.perQuarter[i] + ' per quarter circle)'); }).join(' or ') + '.</p>' : '<p>No stocked radius for this unit near that.</p>';
      }
      out.innerHTML = msg;
    }
    function fromAB() {
      var A = num(a), B = num(b);
      if (A > 0 && B > 0) { var v = L.radiusFrom(A, B); r.value = Math.round(v * 100) / 100; }
      show();
    }
    a.addEventListener('input', fromAB); b.addEventListener('input', fromAB);
    r.addEventListener('input', function () { a.value = ''; b.value = ''; show(); });
    k.addEventListener('change', show);
    show();
  }

  /* ---------- Flashcards ---------- */
  function cardsView(cat) {
    var all = L.cards(cat), p = prog(cat.id), hasCodes = all.some(function (c) { return c.deck === 'codes'; }), hasPics = all.some(function (c) { return c.deck === 'pics'; }), deck = hasCodes || hasPics ? (p.deck || 'all') : 'all', onlyNew = p.onlyNew !== false;
    var queue = [], cur = null, flipped = false;
    function inDeck(c) { return deck === 'all' || c.deck === deck; }
    function counts() { var d = all.filter(inDeck); return { total: d.length, known: d.filter(function (c) { return p.known[c.id]; }).length }; }
    function start() {
      queue = L.shuffle(all.filter(inDeck).filter(function (c) { return !onlyNew || !p.known[c.id]; }));
      next();
    }
    function next() { cur = queue.shift() || null; flipped = false; draw(); }
    function draw() {
      var n = counts();
      var html = tabs(cat, 'cards') +
        '<div class="deckbar">' + (hasCodes || hasPics ? '<select id="fc-deck" aria-label="Which cards"><option value="all">All cards</option><option value="words">' + (hasPics ? 'Questions' : 'Words and ranges') + '</option>' + (hasCodes ? '<option value="codes">Ref Nos</option>' : '') + (hasPics ? '<option value="pics">Name the photo</option>' : '') + '</select>' : '') +
        '<label class="check"><input type="checkbox" id="fc-new"' + (onlyNew ? ' checked' : '') + '> Skip ones I know</label></div>' +
        '<div class="meter"><span style="width:' + (n.total ? Math.round(n.known / n.total * 100) : 0) + '%"></span></div><p class="small muted">' + n.known + ' of ' + n.total + ' known</p>';
      if (cur) {
        html += '<button class="card' + (flipped ? ' flipped' : '') + '" id="fc-card" aria-label="Flashcard, tap to turn over"><span class="side">' + (flipped ? 'Answer' : 'Question') + '</span>' +
          (cur.shape && flipped ? L.shape(cur.shape, 70) : '') + (cur.img ? '<img class="cimg' + (flipped ? ' sm' : '') + '" src="learn/' + esc(cur.img) + '" alt="">' : '') + '<span class="face">' + esc(flipped ? cur.back : cur.front) + '</span>' + (flipped ? '' : '<span class="hint">Tap to turn over</span>') + '</button>';
        html += flipped ? '<div class="btns"><button class="btn again" id="fc-again">Again</button><button class="btn good" id="fc-good">Got it</button></div>' : '<div class="btns"><button class="btn" id="fc-flip">Show answer</button></div>';
        html += '<p class="small muted center">' + (queue.length + 1) + ' left in this go</p>';
      } else {
        html += '<div class="panel done"><p class="big">' + (n.known === n.total ? 'All ' + n.total + ' known. Well done!' : 'End of this go.') + '</p><div class="btns"><button class="btn" id="fc-restart">Go again</button>' + (n.known ? '<button class="btn ghost" id="fc-reset">Forget what I know</button>' : '') + '</div></div>';
      }
      app.innerHTML = html;
      var sel = document.getElementById('fc-deck'); if (sel) sel.value = deck;
      if (sel) sel.addEventListener('change', function () { deck = sel.value; p.deck = deck; setProg(cat.id, p); start(); });
      document.getElementById('fc-new').addEventListener('change', function (e) { onlyNew = e.target.checked; p.onlyNew = onlyNew; setProg(cat.id, p); start(); });
      var flip = function () { flipped = !flipped; draw(); };
      on('fc-card', flip); on('fc-flip', flip);
      on('fc-again', function () { queue.splice(Math.min(3, queue.length), 0, cur); next(); });
      on('fc-good', function () { p.known[cur.id] = 1; setProg(cat.id, p); next(); });
      on('fc-restart', start);
      on('fc-reset', function () { all.filter(inDeck).forEach(function (c) { delete p.known[c.id]; }); setProg(cat.id, p); start(); });
    }
    start();
  }
  function on(id, fn) { var el = document.getElementById(id); if (el) el.addEventListener('click', fn); }

  /* ---------- Quiz ---------- */
  function quizView(cat) {
    var N = 10, qs = [], i = 0, score = 0, picked = null, missed = [];
    function begin() { qs = L.quiz(cat, N); i = 0; score = 0; picked = null; missed = []; draw(); }
    function draw() {
      var html = tabs(cat, 'quiz');
      if (i >= qs.length) {
        var p = prog(cat.id);
        if (p.best == null || score / qs.length > p.best / p.bestOf) { p.best = score; p.bestOf = qs.length; setProg(cat.id, p); }
        html += '<div class="panel done"><p class="big">' + score + ' out of ' + qs.length + '</p><p class="muted">' + (score === qs.length ? 'Perfect!' : score >= qs.length * 0.7 ? 'Good going.' : 'Have another look at the notes and try again.') + ' Best: ' + p.best + '/' + p.bestOf + '</p>' +
          (missed.length ? '<h3>To go over</h3><ul class="missed">' + missed.map(function (m) { return '<li>' + (m.img ? '<img class="mimg" src="learn/' + esc(m.img) + '" alt="">' : esc(m.q)) + ' <b>' + esc(m.options[m.answer]) + '</b></li>'; }).join('') + '</ul>' : '') +
          '<div class="btns"><button class="btn" id="qz-again">New quiz</button></div></div>';
        app.innerHTML = html; on('qz-again', begin); return;
      }
      var q = qs[i];
      html += '<div class="meter"><span style="width:' + Math.round(i / qs.length * 100) + '%"></span></div><p class="small muted">Question ' + (i + 1) + ' of ' + qs.length + ' · ' + score + ' right</p>' +
        '<div class="panel q"><p class="qtext">' + esc(q.q) + '</p>' + (q.img ? '<img class="qimg" src="learn/' + esc(q.img) + '" alt="A product photo">' : '') + '<div class="opts">' + q.options.map(function (o, j) {
          var cls = picked == null ? '' : j === q.answer ? ' right' : j === picked ? ' wrong' : ' dim';
          return '<button class="opt' + cls + '" data-j="' + j + '"' + (picked != null ? ' disabled' : '') + '>' + esc(o) + '</button>';
        }).join('') + '</div>' +
        (picked != null ? '<p class="fb ' + (picked === q.answer ? 'ok' : 'no') + '">' + (picked === q.answer ? 'Right!' : 'Not quite: it’s ' + esc(q.options[q.answer]) + '.') + (q.explain ? ' ' + esc(q.explain) : '') + '</p><div class="btns"><button class="btn" id="qz-next">' + (i + 1 < qs.length ? 'Next' : 'See score') + '</button></div>' : '') + '</div>';
      app.innerHTML = html;
      Array.prototype.forEach.call(app.querySelectorAll('.opt'), function (b) {
        b.addEventListener('click', function () {
          if (picked != null) return;
          picked = +b.getAttribute('data-j');
          if (picked === q.answer) score++; else missed.push(q);
          draw();
          var nx = document.getElementById('qz-next'); if (nx) nx.focus();
        });
      });
      on('qz-next', function () { i++; picked = null; draw(); window.scrollTo(0, 0); });
    }
    begin();
  }

  window.addEventListener('hashchange', route);
  route();
})();
