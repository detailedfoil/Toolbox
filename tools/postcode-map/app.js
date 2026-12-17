/* Postcode Map: the page. A postcode area (LU) or the place it's named after (Luton) comes up; tap the map where it is,
 * then Guess. The result says where you tapped (the nearest town and its postcode area), shows the right area in green
 * and how far out you were. 10 a game. Great Britain only (no BT, Northern Ireland).
 * game.js has the rules and sums. Kept on the phone: pcm-set (mode), pcm-stats (per area), pcm-best. */
(function () {
  'use strict';
  var G = window.PostcodeGame;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var fmt = function (n) { return Math.round(n).toLocaleString('en-GB'); };
  function load(k, d) { try { var v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }

  var ROUNDS = 10;
  var GB = [[49.85, -8.3], [60.9, 1.9]];
  var PIN = '<svg viewBox="0 0 24 24"><path d="M12 23s-8-7.2-8-13.5a8 8 0 0 1 16 0C20 15.8 12 23 12 23Z" fill="#e8590c" stroke="#fff" stroke-width="1.6"/><circle cx="12" cy="9.5" r="3" fill="#fff"/></svg>';

  var set = load('pcm-set', { mode: 'code' });
  var world, map, renderer, land, marks = [], pin = null, tapped = null;
  var game = null;          // {list: [{c, kind}], i, total, results: [], answered}

  /* ---------- the map ---------- */
  function ll(ring) { return ring.map(function (p) { return [p[1], p[0]]; }); }
  function shapeLL(a) { return a.s.map(function (poly) { return poly.map(ll); }); }

  function buildMap() {
    map = L.map('map', { zoomControl: true, attributionControl: true, minZoom: 4, maxZoom: 12, zoomSnap: 0.25,
      doubleClickZoom: false, maxBounds: [[47.5, -14], [62.5, 6]], maxBoundsViscosity: 0.8 });
    map.attributionControl.setPrefix(false);
    map.attributionControl.addAttribution('Postcode areas: Wikipedia, © OpenStreetMap contributors (ODbL)');
    renderer = L.canvas({ padding: 0.3, tolerance: 4 });
    // a coastline under the land: every area drawn with a thick edge, then the land on top hides the edges between areas
    world.areas.forEach(function (a) {
      L.polygon(shapeLL(a), { renderer: renderer, interactive: false, smoothFactor: 0.5, color: '#a99a74', weight: 2.6, fill: false }).addTo(map);
    });
    land = world.areas.map(function (a) {
      return L.polygon(shapeLL(a), { renderer: renderer, interactive: false, smoothFactor: 0.5, fillColor: '#f4efe2', fillOpacity: 1 }).addTo(map);
    });
    styleLand();
    home(false);
    // the map's box changes size as the bars above and below it change: keep Leaflet in step
    if (window.ResizeObserver) new ResizeObserver(function () { map.invalidateSize(false); }).observe($('map'));
    map.on('click', function (e) { place(e.latlng); });
    // with a mouse, the area under it lights up (detailedfoil, 17 Dec 2026); the one you've picked stays lit, darker
    if (window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
      var at = null, timer = 0;          // at most one look-up every 40 ms, always ending on where the mouse stopped
      map.on('mousemove', function (e) {
        at = e.latlng;
        if (!timer) timer = setTimeout(function () { timer = 0; if (at) hover(playing() ? G.locate(world, at.lng, at.lat) : null); }, 40);
      });
      $('map').addEventListener('mouseleave', function () { at = null; hover(null); });   // not Leaflet's mouseout, which also fires leaving the pin
    }
  }
  function styleLand() {
    // the area borders always show, with no names on them (detailedfoil, 17 Dec 2026)
    land.forEach(function (p) { p.setStyle({ color: '#9fb0c4', weight: 1, opacity: 1 }); });
  }
  function home(animate) { map.invalidateSize(false); map.fitBounds(GB, { padding: [6, 6], animate: !!animate }); }
  // the area under the mouse (light blue) and the one you've tapped (darker blue; detailedfoil: lighter for hover, darker for selected), both cleared once you've guessed
  var hovLayer = null, hovCode = null, selLayer = null, selCode = null;
  function playing() { return !!(game && !game.answered && $('over').hidden); }
  function hover(a) {
    var c = a ? a.c : null;
    if (c === hovCode) return;
    if (hovLayer) { map.removeLayer(hovLayer); hovLayer = null; }
    hovCode = c;
    if (a && c !== selCode) hovLayer = L.polygon(shapeLL(a), { renderer: renderer, interactive: false, color: '#7fa6d6', weight: 1.2, fillColor: '#c9ddf6', fillOpacity: 0.85 }).addTo(map);
    $('map').style.cursor = a ? 'pointer' : '';
  }
  function select(a) {
    var c = a ? a.c : null;
    if (c === selCode) return;
    if (selLayer) { map.removeLayer(selLayer); selLayer = null; }
    selCode = c;
    if (a) {
      if (hovLayer && hovCode === c) { map.removeLayer(hovLayer); hovLayer = null; hovCode = null; }
      selLayer = L.polygon(shapeLL(a), { renderer: renderer, interactive: false, color: '#0f3f80', weight: 2, fillColor: '#2f6fc4', fillOpacity: 0.7 }).addTo(map);
    }
    if (pin) pin.setZIndexOffset(1000);
  }
  function clearPick() { hover(null); select(null); }
  function clearMarks() { marks.forEach(function (m) { map.removeLayer(m); }); marks = []; }

  function place(latlng) {
    if (!game || game.answered || !$('over').hidden) return;
    tapped = latlng;
    select(G.locate(world, latlng.lng, latlng.lat));
    if (!pin) pin = L.marker(latlng, { icon: L.divIcon({ className: 'pm-pin', html: PIN, iconSize: null }), interactive: false, keyboard: false }).addTo(map);
    else pin.setLatLng(latlng);
    var b = $('go'); if (b) { b.disabled = false; b.textContent = 'Guess'; }
  }

  /* ---------- a game ---------- */
  function newGame() {
    var stats = load('pcm-stats', {});
    var codes = G.makeRound(world, stats, ROUNDS);
    game = { list: codes.map(function (c) { return { c: c, kind: Math.random() < 0.5 ? 'code' : 'place' }; }), i: 0, total: 0, results: [], answered: false };
    $('over').hidden = true;
    ask();
  }
  function kindOf(q) { return set.mode === 'mixed' ? q.kind : set.mode; }
  function ask() {
    var q = game.list[game.i], a = G.byCode(world, q.c);
    clearMarks();
    if (pin) { map.removeLayer(pin); pin = null; }
    clearPick();
    tapped = null; game.answered = false;
    showAsk();
    $('round').textContent = 'Area ' + (game.i + 1) + ' of ' + game.list.length;
    score();
    $('bar').innerHTML = '<div><p class="pm-tip">Tap the area you think it is. Pinch or use + and − to zoom.</p>' +
      '<button type="button" class="pm-btn" id="go" disabled>Tap the map first</button></div>';
    $('go').onclick = guess;
    home(true);
  }
  function showAsk() {
    if (!game) { $('ask').innerHTML = ''; return; }
    var q = game.list[game.i], a = G.byCode(world, q.c), k = kindOf(q);
    $('ask').innerHTML = k === 'code'
      ? '<span class="q">' + esc(a.c) + '</span><span class="hint">Where is this postcode area?' + (game.answered ? ' It\u2019s ' + esc(a.n) + '.' : '') + '</span>'
      : '<span class="q">' + esc(a.n) + '</span><span class="hint">Find its postcode area' + (game.answered ? ': ' + esc(a.c) : '') + '</span>';
  }
  function score() {
    $('score').innerHTML = game ? fmt(game.total) + '<small>points</small>' : '';
  }

  function guess() {
    if (!game || game.answered || !tapped) return;
    var q = game.list[game.i], a = G.byCode(world, q.c);
    var r = G.judge(world, a, tapped.lng, tapped.lat);
    game.answered = true;
    clearPick();
    game.total += r.points;
    game.results.push({ c: a.c, r: r });
    var stats = load('pcm-stats', {}), s = stats[a.c] || { seen: 0, right: 0 };
    s.seen++; if (r.right) s.right++; s.last = r.right;
    stats[a.c] = s; save('pcm-stats', stats);

    // the right area in green, the one you tapped outlined in orange, a dashed line from your pin to the nearest edge
    marks.push(L.polygon(shapeLL(a), { renderer: renderer, interactive: false, color: '#1b8a55', weight: 2.5, fillColor: '#3cb37a', fillOpacity: 0.45 }).addTo(map));
    var you = r.clicked && r.clicked !== a.c ? G.byCode(world, r.clicked) : null;
    if (you) marks.push(L.polygon(shapeLL(you), { renderer: renderer, interactive: false, color: '#e8590c', weight: 2, dashArray: '5 4', fill: false }).addTo(map));
    if (!r.right) marks.push(L.polyline([tapped, [r.at[1], r.at[0]]], { renderer: renderer, interactive: false, color: '#c62828', weight: 2.5, dashArray: '6 5' }).addTo(map));
    marks.push(L.tooltip({ permanent: true, direction: 'center', className: 'pm-lbl' }).setLatLng([a.l[1], a.l[0]]).setContent(esc(a.c)).addTo(map));
    if (you) marks.push(L.tooltip({ permanent: true, direction: 'center', className: 'pm-lbl pm-lbl-you' }).setLatLng([you.l[1], you.l[0]]).setContent(esc(you.c)).addTo(map));


    var verdict = r.right ? ['ok', 'Spot on!'] : r.km < 16 ? ['close', 'So close'] : r.km < 60 ? ['close', 'Not far off'] : ['no', 'Not quite'];
    var html = '<div><div class="pm-res"><div class="top"><span class="verdict ' + verdict[0] + '">' + verdict[1] + '</span><span class="pts">+' + fmt(r.points) + '</span></div>' +
      '<p>You tapped ' + esc(r.where) + '.</p>' +
      (r.right ? '<p>That\u2019s in ' + esc(G.name(a)) + '.</p>'
               : '<p>' + esc(G.name(a)) + ' is the green area, ' + esc(r.miles) + ' from your tap.</p>') +
      '<div class="key"><span><i style="background:#3cb37a"></i>' + esc(a.c) + ', the answer</span>' +
      (you ? '<span><i style="border:2px dashed #e8590c"></i>' + esc(you.c) + ', where you tapped</span>' : '') + '</div></div>' +
      '<button type="button" class="pm-btn" id="next">' + (game.i + 1 < game.list.length ? 'Next' : 'See your score') + '</button></div>';
    $('bar').innerHTML = html;
    $('next').onclick = next;
    showAsk(); score();
    var b = L.latLngBounds([tapped]);
    a.s.forEach(function (poly) { poly[0].forEach(function (p) { b.extend([p[1], p[0]]); }); });
    map.invalidateSize(false);
    map.fitBounds(b, { padding: [36, 36], maxZoom: 9 });

  }
  function next() {
    if (!game || !game.answered) return;
    if (game.i + 1 < game.list.length) { game.i++; ask(); } else end();
  }

  /* ---------- start and end screens ---------- */
  function start() {
    game = null;
    clearMarks(); clearPick(); if (pin) { map.removeLayer(pin); pin = null; }
    showAsk(); score();
    $('round').textContent = 'Find the postcode area';
    var best = load('pcm-best', 0);
    $('over').innerHTML = '<div class="pm-card"><h2>Where\u2019s that postcode?</h2>' +
      '<p>You get a postcode area, like <b>LU</b> (the letters at the start: LU7 is in LU), or the place it\u2019s named after, like <b>Luton</b>. ' +
      'Tap as close to it as you can on the map of Great Britain, then Guess.</p>' +
      '<p class="muted small">Inside the area scores 1,000. Outside, the further away the fewer points. ' + ROUNDS + ' areas a game. Pick Postcodes, Place names or Mixed at the top, any time.</p>' +
      (best ? '<p class="small">Your best: <b>' + fmt(best) + '</b> of ' + fmt(ROUNDS * 1000) + '</p>' : '') +
      '<button type="button" class="pm-btn" id="play">Start</button></div>';
    $('over').hidden = false;
    $('bar').innerHTML = '';
    $('play').onclick = newGame;
  }
  function end() {
    var best = load('pcm-best', 0), isBest = game.total > best;
    if (isBest) save('pcm-best', game.total);
    var right = game.results.filter(function (x) { return x.r.right; }).length;
    var miss = game.results.filter(function (x) { return !x.r.right; });
    var html = '<div class="pm-card"><h2>' + (right === game.results.length ? 'Every one right!' : right + ' of ' + game.results.length + ' spot on') + '</h2>' +
      '<div class="pm-big">' + fmt(game.total) + '</div><p class="muted small">of ' + fmt(game.results.length * 1000) + ' points' +
      (isBest ? ' \u00b7 <b style="color:#1b8a55">a new best!</b>' : best ? ' \u00b7 your best is ' + fmt(best) : '') + '</p>';
    html += '<ul class="pm-list">' + game.results.map(function (x) {
      var a = G.byCode(world, x.c);
      return '<li><span><b>' + esc(a.c) + '</b> ' + esc(a.n) + '</span><span class="' + (x.r.right ? 'ok' : 'no') + '">' +
        (x.r.right ? 'Spot on' : esc(x.r.miles) + ' out') + '</span></li>';
    }).join('') + '</ul>';
    if (miss.length) html += '<p class="small muted">The ones you missed come up more often next time.</p>';
    html += '<button type="button" class="pm-btn" id="again">Play again</button>' +
      '<button type="button" class="pm-btn pm-alt" id="menu">Back to the start</button></div>';
    $('over').innerHTML = html;
    $('over').hidden = false;
    $('bar').innerHTML = '';
    game.answered = true;
    $('again').onclick = newGame;
    $('menu').onclick = start;
  }

  /* ---------- mode switch and keys ---------- */
  function showModes() {
    [].forEach.call($('modes').querySelectorAll('button'), function (b) { b.setAttribute('aria-checked', String(b.dataset.mode === set.mode)); });
  }
  $('modes').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    set.mode = b.dataset.mode; save('pcm-set', set); showModes(); showAsk();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    if (e.target && /INPUT|BUTTON|A/.test(e.target.tagName)) return;
    if (!game || !$('over').hidden) return;
    e.preventDefault();
    if (game.answered) next(); else guess();
  });

  showModes();
  fetch('postcode-map/data/areas.json').then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(function (d) {
    world = d;
    buildMap();
    start();
  }).catch(function (e) {
    $('over').hidden = false;
    $('over').innerHTML = '<div class="pm-card"><p>Couldn\u2019t load the map. Check you have signal and try again.</p><p class="muted small">' + esc(e.message) + '</p></div>';
  });
})();
