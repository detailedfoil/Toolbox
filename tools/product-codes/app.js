/* Product Codes page: one search over every range's codes. The ranges are listed in
   product-codes/data/index.json; the search is in codes.js; kerb profile drawings come from learn/learn.js. */
(function () {
  'use strict';
  var P = window.ProductCodes, L = window.Learn;
  var q = document.getElementById('q'), clear = document.getElementById('clear'), out = document.getElementById('out');
  var chips = document.getElementById('chips'), count = document.getElementById('count');
  var ranges = [], byId = {}, rows = [], range = '';

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function getJSON(url) { return fetch(url, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(url + ': ' + r.status); return r.json(); }); }

  getJSON('product-codes/data/index.json').then(function (ix) {
    return Promise.all(ix.ranges.map(function (e) {
      return getJSON(e.file).then(function (j) { return { entry: e, table: P.tableOf(j, e.section) }; });
    }));
  }).then(function (list) {
    ranges = list; list.forEach(function (x) { byId[x.entry.id] = x; });
    rows = P.build(list);
    readHash(); drawChips(); draw();
  }).catch(function (e) {
    out.innerHTML = '<div class="panel empty"><p>Couldn’t load the codes. Check you have signal and try again.</p><p class="muted small">' + esc(e.message) + '</p></div>';
  });

  function readHash() {
    var h = new URLSearchParams(location.hash.replace(/^#/, ''));
    q.value = h.get('q') || '';
    range = byId[h.get('range')] ? h.get('range') : '';
  }
  function writeHash() {
    var h = new URLSearchParams();
    if (q.value.trim()) h.set('q', q.value.trim());
    if (range) h.set('range', range);
    var s = h.toString();
    history.replaceState(null, '', s ? '#' + s : location.pathname + location.search);
  }

  function drawChips() {
    var list = [['', 'All']].concat(ranges.map(function (x) { return [x.entry.id, x.entry.title]; }));
    chips.innerHTML = list.map(function (c) { return '<button type="button" class="chip' + (c[0] === range ? ' on' : '') + '" data-r="' + esc(c[0]) + '" aria-pressed="' + (c[0] === range) + '">' + esc(c[1]) + '</button>'; }).join('');
  }
  chips.addEventListener('click', function (e) {
    var b = e.target.closest('.chip'); if (!b) return;
    range = b.getAttribute('data-r'); drawChips(); draw(); writeHash();
  });

  function bits(r) {
    return [r.kg != null ? r.kg + ' kg each' : '', r.qty ? r.qty + ' a pack' : '', r.pack ? r.pack.toLocaleString('en-GB') + ' kg a pack' : ''].filter(Boolean).join(' · ');
  }
  function rowHtml(x) {
    var r = x.row, t = byId[x.range], key = t.table.key || {}, warn = r.unsure || r.packUnsure, hasDots = Object.keys(key).length > 0;
    return '<details class="row' + (warn ? ' unsure' : '') + '"><summary>' +
      (r.shape && L ? L.shape(r.shape, 48) : '') +
      '<span class="rname">' + esc(r.name) + '<span class="small muted">' + esc(bits(r)) + '</span></span><span class="ref">' + esc(r.ref) + '</span>' +
      (hasDots ? (r.std ? '<span class="dot ' + esc(r.std) + '" title="' + esc(key[r.std]) + '"></span>' : '<span class="dot none"></span>') : '') + '</summary>' +
      '<div class="rmore">' + (r.std && key[r.std] ? '<p class="small">' + esc(key[r.std]) + '</p>' : '') +
      (r.note ? '<p class="small' + (warn ? ' warn' : '') + '">' + esc(r.note) + '</p>' : '') +
      (r.shape ? '<p class="small muted">Drawn end-on, ' + r.shape.w + ' wide x ' + r.shape.h + ' tall.</p>' : '') +
      '<p class="small muted">' + esc(r.group) + ' · ' + esc(t.entry.title) + '</p>' +
      '<div class="acts"><button type="button" class="mini" data-copy="' + esc(r.ref) + '">Copy ' + esc(r.ref) + '</button>' +
      (t.entry.learn ? '<a class="mini" href="' + esc(t.entry.learn) + '">Learn about ' + esc(t.entry.title.toLowerCase()) + '</a>' : '') + '</div></div></details>';
  }

  function draw() {
    clear.hidden = !q.value;
    var found = P.search(rows, q.value, range), html = '', lastR = null, lastG = null;
    found.forEach(function (x) {
      if (x.range !== lastR) {
        var t = byId[x.range], key = t.table.key || {};
        html += '<h2 class="rhead">' + esc(t.entry.title) + '</h2>' + (q.value ? '' : '<p class="small muted">' + esc(t.table.intro || '') + '</p>') +
          (Object.keys(key).length ? '<p class="key small">' + Object.keys(key).map(function (k) { return '<span class="dot ' + esc(k) + '"></span>' + esc(key[k]); }).join(' &nbsp; ') + '</p>' : '');
        lastR = x.range; lastG = null;
      }
      if (x.row.group !== lastG) { html += '<h3 class="rgrp">' + esc(x.row.group) + '</h3>'; lastG = x.row.group; }
      html += rowHtml(x);
    });
    var n = found.length;
    count.textContent = q.value ? (n ? n + (n === 1 ? ' product' : ' products') + ' found' : '') : n + ' products';
    out.innerHTML = n ? '<div class="rows">' + html + '</div>' : '<div class="panel empty"><p>Nothing matches “' + esc(q.value.trim()) + '”' + (range ? ' in ' + esc(byId[range].entry.title) : '') + '.</p><p class="muted small">Try fewer words, or part of the code.' + (range ? ' Or tap All.' : '') + '</p></div>';
    if (n === 1) { var d = out.querySelector('details'); if (d) d.open = true; }
  }

  var timer;
  q.addEventListener('input', function () { draw(); clearTimeout(timer); timer = setTimeout(writeHash, 400); });
  document.getElementById('form').addEventListener('submit', function (e) { e.preventDefault(); q.blur(); });
  clear.addEventListener('click', function () { q.value = ''; draw(); writeHash(); q.focus(); });
  window.addEventListener('hashchange', function () { readHash(); drawChips(); draw(); });

  out.addEventListener('click', function (e) {
    var b = e.target.closest('[data-copy]'); if (!b) return;
    var code = b.getAttribute('data-copy');
    var done = function () { b.textContent = 'Copied'; b.classList.add('done'); setTimeout(function () { b.textContent = 'Copy ' + code; b.classList.remove('done'); }, 1500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(code).then(done, function () { fallback(code); done(); });
    else { fallback(code); done(); }
  });
  function fallback(text) {
    var t = document.createElement('textarea'); t.value = text; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t); t.select(); try { document.execCommand('copy'); } catch (e) {} document.body.removeChild(t);
  }
})();
