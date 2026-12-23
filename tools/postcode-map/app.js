/* Postcode Map: the page. A postcode area (LU) or the place it's named after (Luton) comes up; tap the map where it is,
 * then tap the same area again, or Guess. The result says where you tapped (the nearest town and its postcode area), shows the right area in green
 * and how far out you were. 10 a game. Great Britain only (no BT, Northern Ireland).
 * game.js has the rules and sums. The bar along the top says how many places to include, biggest first (detailedfoil, 22 Dec 2026).
 * How it helps you remember (spacing, second goes, mix-ups) is explained in game.js.
 * Kept on the phone: pcm-set (mode, level), pcm-games (games started), pcm-stats (per area), pcm-best (the best of any), pcm-bests (per level). */
(function () {
  'use strict';
  var G = window.PostcodeGame;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var fmt = function (n) { return Math.round(n).toLocaleString('en-GB'); };
  function load(k, d) { try { var v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }

  var POSTCODES = false;     // place names only for now (detailedfoil, 23 Dec 2026: "we'll worry about that later"): true brings the postcodes and the mode switch back
  function lbl(a) { return POSTCODES ? a.c : G.placeName(a); }
  var ROUNDS = 10;
  var GB = [[49.85, -8.3], [60.9, 1.9]];
  var PIN = '<svg viewBox="0 0 24 24"><path d="M12 23s-8-7.2-8-13.5a8 8 0 0 1 16 0C20 15.8 12 23 12 23Z" fill="#e8590c" stroke="#fff" stroke-width="1.6"/><circle cx="12" cy="9.5" r="3" fill="#fff"/></svg>';

  var set = load('pcm-set', { mode: 'code' });
  if (G.STEPS.indexOf(set.level) < 0) set.level = G.STEPS[0];
  var bests = load('pcm-bests', null);
  if (!bests) { bests = {}; if (load('pcm-best', 0)) bests[G.RANK.length] = load('pcm-best', 0); save('pcm-bests', bests); }   // games from before the bar had every area
  var world, map, renderer, land, marks = [], pin = null, tapped = null;
  var game = null;          // {list: [{c, kind, retry, right}], n: areas in the game (second goes are on top), i, total, results: [], answered}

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
    map.on('click', function (e) { place(e.latlng, e.originalEvent); });
    map.on('moveend', placeNames);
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
  function clearMarks() { named = null; unname(); marks.forEach(function (m) { map.removeLayer(m); }); marks = []; }

  // A second click or tap on the area you've picked is the guess (detailedfoil, 23 Dec 2026). A mouse can double-click; on a touch
  // screen a second tap straight after the first is ignored, as it's more likely a slip, or a try at zooming in.
  // On the answer, a click anywhere on the map goes on to the next place (same day: "third click should go to next"), but not one in
  // the first half second, so clicking quickly to guess can't skip the answer; nor does a double click there pick the next place.
  var pickedAt = 0, answeredAt = 0, askedAt = 0, SLIP = { mouse: 60, touch: 350, answer: 500, asked: 350 };
  function place(latlng, ev) {
    if (!game || !$('over').hidden) return;
    var now = Date.now();
    if (game.answered) { if (now - answeredAt >= SLIP.answer) { askedAt = now; next(); } return; }
    if (now - askedAt < SLIP.asked) return;
    var a = G.locate(world, latlng.lng, latlng.lat);
    // in the sea there's no area, so it's the same spot, give or take a fingertip
    if (tapped && (a ? a.c === selCode : !selCode && map.latLngToContainerPoint(latlng).distanceTo(map.latLngToContainerPoint(tapped)) < 24)) {
      var mouse = ev && ev.pointerType ? ev.pointerType === 'mouse' : window.matchMedia('(hover: hover) and (pointer: fine)').matches;
      if (now - pickedAt >= (mouse ? SLIP.mouse : SLIP.touch)) guess();
      return;
    }
    pickedAt = now;
    tapped = latlng;
    select(a);
    if (!pin) pin = L.marker(latlng, { icon: L.divIcon({ className: 'pm-pin', html: PIN, iconSize: null }), interactive: false, keyboard: false }).addTo(map);
    else pin.setLatLng(latlng);
    var b = $('go'); if (b) { b.disabled = false; b.textContent = 'Guess'; }
    var tip = $('bar').querySelector('.pm-tip');
    if (tip) tip.textContent = (wide.matches ? 'Click' : 'Tap') + ' the same place again to guess, or pick another.';
  }

  /* ---------- a game ---------- */
  function newGame() {
    var stats = load('pcm-stats', {}), games = load('pcm-games', 0) + 1, turn = G.turn(games);
    save('pcm-games', games);
    var codes = G.makeRound(world, stats, ROUNDS, Math.random, G.chosen(set.level), turn);
    game = { turn: turn, list: codes.map(function (c) { return { c: c, kind: Math.random() < 0.5 ? 'code' : 'place' }; }), n: codes.length, i: 0, total: 0, results: [], answered: false };
    $('over').hidden = true;
    ask();
  }
  function kindOf(q) { return !POSTCODES ? 'place' : set.mode === 'mixed' ? q.kind : set.mode; }
  function ask() {
    var q = game.list[game.i], a = G.byCode(world, q.c);
    clearMarks();
    if (pin) { map.removeLayer(pin); pin = null; }
    clearPick();
    tapped = null; game.answered = false;
    showAsk();
    $('round').textContent = q.retry ? (q.warm ? 'Quick recap' : 'Another go at one you missed') + ' \u00b7 no points'
      : 'Place ' + game.list.slice(0, game.i + 1).filter(function (x) { return !x.retry; }).length + ' of ' + game.n;
    var s = load('pcm-stats', {})[q.c];
    score();
    $('bar').innerHTML = '<div><p class="pm-tip">' + (q.retry || (s && s.seen) ? (wide.matches ? 'Click the area you think it is. Scroll to zoom, Enter to guess.' : 'Tap the area you think it is. Pinch or use + and − to zoom.') : 'A new one: have a guess, then you\u2019ll see where it is.') + '</p>' +
      '<button type="button" class="pm-btn" id="go" disabled>Tap the map first</button></div>';
    $('go').onclick = guess;
    home(true);
  }
  function showAsk() {
    if (!game) { $('ask').innerHTML = ''; return; }
    var q = game.list[game.i], a = G.byCode(world, q.c), k = kindOf(q);
    $('ask').innerHTML = k === 'code'
      ? '<span class="q">' + esc(a.c) + '</span><span class="hint">Where is this postcode area?' + (game.answered ? ' It\u2019s ' + esc(a.n) + '.' : '') + '</span>'
      : '<span class="q' + (G.placeName(a).length > 15 ? ' long' : '') + '">' + esc(G.placeName(a)) + '</span><span class="hint">' + (!POSTCODES ? 'Where is it?' : 'Find its postcode area' + (game.answered ? ': ' + esc(a.c) : '')) + '</span>';
  }
  function score() {
    $('score').innerHTML = game ? fmt(game.total) + '<small>points</small>' : '';
  }

  function guess() {
    if (!game || game.answered || !tapped) return;
    var q = game.list[game.i], a = G.byCode(world, q.c);
    var r = G.judge(world, a, tapped.lng, tapped.lat);
    game.answered = true; answeredAt = Date.now();
    clearPick();
    q.right = r.right;
    if (!q.retry) { game.total += r.points; game.results.push({ c: a.c, r: r }); }
    else if (r.right) game.results.forEach(function (x) { if (x.c === a.c) x.got = true; });
    var stats = load('pcm-stats', {}), isNew = !stats[a.c] || !stats[a.c].seen;
    var s = G.record(stats, a.c, r.right, { turn: game.turn, retry: q.retry, tapped: r.clicked });
    save('pcm-stats', stats);
    var again = !r.right && G.requeue(game.list, game.i);
    showSteps();

    // the right area in green, the one you tapped outlined in orange, a dashed line from your pin to the nearest edge
    marks.push(L.polygon(shapeLL(a), { renderer: renderer, interactive: false, color: '#1b8a55', weight: 2.5, fillColor: '#3cb37a', fillOpacity: 0.45 }).addTo(map));
    var you = r.clicked && r.clicked !== a.c ? G.byCode(world, r.clicked) : null;
    if (you) marks.push(L.polygon(shapeLL(you), { renderer: renderer, interactive: false, color: '#e8590c', weight: 2, dashArray: '5 4', fill: false }).addTo(map));
    if (!r.right) marks.push(L.polyline([tapped, [r.at[1], r.at[0]]], { renderer: renderer, interactive: false, color: '#c62828', weight: 2.5, dashArray: '6 5' }).addTo(map));
    marks.push(L.tooltip({ permanent: true, direction: 'center', className: 'pm-lbl' }).setLatLng([a.l[1], a.l[0]]).setContent(esc(lbl(a))).addTo(map));
    if (you) marks.push(L.tooltip({ permanent: true, direction: 'center', className: 'pm-lbl pm-lbl-you' }).setLatLng([you.l[1], you.l[0]]).setContent(esc(lbl(you))).addTo(map));

    var verdict = r.right ? ['ok', 'Spot on!'] : r.km < 16 ? ['close', 'So close'] : r.km < 60 ? ['close', 'Not far off'] : ['no', 'Not quite'];
    var known = G.knownNextTo(world, stats, a).slice(0, 2).map(G.placeName);
    var mixes = you && s.mix ? s.mix[you.c] : 0;
    var html = '<div><div class="pm-res"><div class="top"><span class="verdict ' + verdict[0] + '">' + verdict[1] + '</span><span class="pts">' + (q.retry ? '' : '+' + fmt(r.points)) + '</span></div>' +
      (r.right ? '<p>You tapped ' + esc(POSTCODES ? r.where : r.plain) + '.</p>'
               : '<p>You tapped ' + esc(POSTCODES ? r.where : r.plain) + '. ' + esc(G.placeName(a)) + ' is the green area, ' + esc(r.miles) + ' ' + G.bearing(tapped.lng, tapped.lat, r.at[0], r.at[1]) + '.</p>') +
      (POSTCODES ? '<p class="hook">' + hookWords(a) + '</p>' : '') +
      (known.length && (isNew || !r.right) ? '<p class="by">It\u2019s next to ' + esc(known.join(' and ')) + ', which you know.</p>' : '') +
      (mixes > 1 ? '<p class="mix">You\u2019ve tapped ' + esc(lbl(you)) + ' for ' + esc(lbl(a)) + ' ' + mixes + ' times: look at where the two sit.</p>' : '') +
      (again ? '<p class="mix">This one will come back in a moment.</p>' : '') +
      '<div class="key"><span><i style="background:#3cb37a"></i>' + esc(lbl(a)) + ', the answer</span>' +
      (you ? '<span><i style="border:2px dashed #e8590c"></i>' + esc(lbl(you)) + ', where you tapped</span>' : '') + '</div></div>' +
      '<button type="button" class="pm-btn" id="next">' + (game.i + 1 < game.list.length ? 'Next' : 'See your score') + '</button>' +
      (wide.matches ? '<p class="pm-tip pm-tip-next">Or click anywhere on the map.</p>' : '') + '</div>';
    $('bar').innerHTML = html;
    $('next').onclick = next;
    showAsk(); score();
    var b = L.latLngBounds([tapped]);
    a.s.forEach(function (poly) { poly[0].forEach(function (p) { b.extend([p[1], p[0]]); }); });
    map.invalidateSize(false);
    map.fitBounds(b, { padding: [36, 36], maxZoom: 9, animate: false });
    nameAround(a, you);
  }
  // the letters picked out in the name (LUton), or where they come from
  function hookWords(a) {
    var h = G.hook(a);
    if (!h.marks) return '<b>' + esc(a.c) + '</b> ' + esc(a.n) + (h.text ? '. ' + esc(h.text) : '');
    return '<b>' + esc(a.c) + '</b> ' + a.n.split('').map(function (l, i) { return h.marks.indexOf(i) < 0 ? esc(l) : '<u>' + esc(l) + '</u>'; }).join('');
  }
  // small grey names on the map after an answer, to place it by: the areas next door first (darker), then every other one in view, biggest
  // places first (detailedfoil, 23 Dec 2026: "can you name a bunch more places on this screen"). Any that would sit on another name, or
  // off the map, is left out, so zooming in or moving the map (moveend) names more
  var named = null, names = [];
  function unname() { names.forEach(function (m) { map.removeLayer(m); }); names = []; }
  function nameAround(a, you) { named = { a: a, you: you }; placeNames(); }
  function placeNames() {
    unname();
    if (!named) return;
    var size = map.getSize(), a = named.a, you = named.you, next = G.neighbours(world, a);
    function box(x, em) { var p = map.latLngToContainerPoint([x.l[1], x.l[0]]); return { x: p.x, y: p.y, w: lbl(x).length * em / 2 + 3, h: 9 }; }
    var used = [box(a, 9)];
    if (you) used.push(box(you, 9));
    if (tapped) { var t = map.latLngToContainerPoint(tapped); used.push({ x: t.x, y: t.y - 13, w: 13, h: 13 }); }
    next.concat(G.RANK.map(function (c) { return G.byCode(world, c); }).filter(function (n) { return next.indexOf(n) < 0; })).forEach(function (n) {
      if (n === a || n === you) return;
      var p = box(n, 7.5);
      if (p.x < p.w || p.y < 12 || p.x > size.x - p.w || p.y > size.y - 24) return;
      if (used.some(function (u) { return Math.abs(u.x - p.x) < u.w + p.w && Math.abs(u.y - p.y) < u.h + p.h; })) return;
      used.push(p);
      names.push(L.tooltip({ permanent: true, direction: 'center', className: 'pm-lbl pm-lbl-by' + (next.indexOf(n) < 0 ? ' pm-lbl-far' : '') })
        .setLatLng([n.l[1], n.l[0]]).setContent(esc(lbl(n))).addTo(map));
    });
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
    $('round').textContent = 'Find the place';
    var best = bests[set.level] || 0;
    $('over').innerHTML = '<div class="pm-card"><h2>' + (POSTCODES ? 'Where\u2019s that postcode?' : 'Where\u2019s that place?') + '</h2>' +
      (POSTCODES ? '<p>You get a postcode area, like <b>LU</b> (the letters at the start: LU7 is in LU), or the place it\u2019s named after, like <b>Luton</b>. '
        : '<p>You get a place, like <b>Luton</b>. ') +
      'Tap as close to it as you can on the map of Great Britain, then tap the same place again (or press Guess). Once you\u2019ve seen the answer, tap the map for the next one.</p>' +
      '<p class="muted small">Inside its area scores 1,000. Outside, the further away the fewer points. ' + ROUNDS + ' places a game.' + (POSTCODES ? ' Pick Postcodes, Place names or Mixed at the top, any time.' : '') + '</p>' +
      '<p class="muted small"><b>The 20 biggest first, then outwards:</b> the numbers along the top are how many places you get. Each step after 20 adds places next to ones you\u2019ve had. ' +
      'Right twice running is mastered, and fills the green line.</p>' +
      '<details class="pm-how"><summary>How it helps you remember</summary><ul>' +
      '<li><b>Play whenever you like.</b> The game keeps track and picks what you need most.</li>' +
      '<li><b>Misses come back</b> later in the same game until you get them.</li>' +
      '<li><b>New places start near ones you know,</b> so each one has something to hang on to.</li>' +
      '<li><b>Mix-ups are asked together,</b> so you learn to tell them apart.</li>' +
      '<li><b>Places you know come up less and less,</b> but never vanish, so they don\u2019t fade.</li>' +
      '<li><b>Guess before you look.</b> Pulling it from memory teaches more than reading a map.</li></ul></details>' +
      nextBatch().html +
      (best ? '<p class="small">Your best with ' + levelWords(set.level) + ': <b>' + fmt(best) + '</b> of ' + fmt(ROUNDS * 1000) + '</p>' : '') +
      '<button type="button" class="pm-btn" id="play">Start</button></div>';
    $('over').hidden = false; $('over').scrollTop = 0;
    $('bar').innerHTML = '';
    $('play').onclick = newGame;
    wireNext();
  }
  function end() {
    var best = bests[set.level] || 0, isBest = game.total > best;
    if (isBest) { bests[set.level] = game.total; save('pcm-bests', bests); }
    if (game.total > load('pcm-best', 0)) save('pcm-best', game.total);       // the Product Learning tile shows this one
    var right = game.results.filter(function (x) { return x.r.right; }).length;
    var miss = game.results.filter(function (x) { return !x.r.right; });
    var done = game.results;
    $('ask').innerHTML = ''; $('round').textContent = 'Your score';
    clearMarks(); if (pin) { map.removeLayer(pin); pin = null; }
    if (wide.matches) done.forEach(function (x) {          // the whole game on the map: green for spot on, orange (named) for missed
      var a = G.byCode(world, x.c), ok = x.r.right;
      marks.push(L.polygon(shapeLL(a), { renderer: renderer, interactive: false, color: ok ? '#1b8a55' : '#c2500a', weight: 1.5, fillColor: ok ? '#3cb37a' : '#f08c4a', fillOpacity: 0.6 }).addTo(map));
      if (!ok) marks.push(L.tooltip({ permanent: true, direction: 'right', className: 'pm-lbl pm-lbl-you' }).setLatLng([a.l[1], a.l[0]]).setContent(esc(lbl(a))).addTo(map));
    });
    home(false);
    var html = '<div class="pm-card"><h2>' + (right === game.results.length ? 'Every one right!' : right + ' of ' + game.results.length + ' spot on') + '</h2>' +
      '<div class="pm-big">' + fmt(game.total) + '</div><p class="muted small">of ' + fmt(game.results.length * 1000) + ' points' +
      (isBest ? ' \u00b7 <b style="color:#1b8a55">a new best!</b>' : best ? ' \u00b7 your best is ' + fmt(best) : '') + '</p>' + nextBatch().html;
    html += '<ul class="pm-list">' + game.results.map(function (x) {
      var a = G.byCode(world, x.c);
      return '<li><span>' + (POSTCODES ? '<b>' + esc(a.c) + '</b> ' + esc(a.n) : '<b>' + esc(lbl(a)) + '</b>') + '</span><span class="' + (x.r.right ? 'ok' : 'no') + '">' +
        (x.r.right ? 'Spot on' : esc(x.r.miles) + ' out' + (x.got ? ', then got it' : '')) + '</span></li>';
    }).join('') + '</ul>';
    if (miss.length) html += '<p class="small muted">The ones you missed come up first next time.</p>';
    html += '<button type="button" class="pm-btn" id="again">Play again</button>' +
      '<button type="button" class="pm-btn pm-alt" id="menu">Back to the start</button></div>';
    $('over').innerHTML = html;
    $('over').hidden = false; $('over').scrollTop = 0;
    $('bar').innerHTML = '';
    game.answered = true;
    $('again').onclick = newGame;
    $('menu').onclick = start;
    wireNext();
  }

  /* ---------- how many places ---------- */
  function levelWords(n) { return n === G.RANK.length ? 'all ' + n + ' places' : 'the top ' + n + ' places'; }
  function showSteps() {
    var stats = load('pcm-stats', {});
    $('steps').innerHTML = G.STEPS.map(function (n) {
      var b = G.batch(n), m = G.mastered(stats, b), all = n === G.RANK.length;
      return '<button type="button" role="radio" data-level="' + n + '" aria-checked="' + (n === set.level) + '" class="' + (n < set.level ? 'in' : '') +
        '" aria-label="' + levelWords(n) + ', ' + m + ' of this batch of ' + b.length + ' mastered">' + (all ? 'All' : n) +
        '<i><b style="width:' + Math.round(m / b.length * 100) + '%"></b></i></button>';
    }).join('');
    var w = levelWords(set.level);
    $('placesNote').innerHTML = '<b>' + w[0].toUpperCase() + w.slice(1) + '</b> \u00b7 ' + G.mastered(stats, G.chosen(set.level)) + ' of ' + set.level + ' mastered';
  }
  function setLevel(n) {
    if (n === set.level) return false;
    set.level = n; save('pcm-set', set); showSteps();
    return true;
  }
  // once the batch you're on is all mastered: the offer to add the next one
  function nextBatch() {
    var n = G.STEPS[G.STEPS.indexOf(set.level) + 1], b = G.batch(set.level);
    if (G.mastered(load('pcm-stats', {}), b) < b.length) return { html: '' };
    if (!n) return { html: '<div class="pm-done"><b>You\u2019ve mastered the last batch.</b></div>' };
    var add = G.batch(n);
    return { html: '<div class="pm-done"><b>You\u2019ve mastered this batch!</b><p>Next: ' +
      esc(add.map(function (c) { return G.placeName(G.byCode(world, c)); }).join(', ')) + '.</p>' +
      '<button type="button" class="pm-btn" id="more" data-level="' + n + '">Add the next ' + add.length + ' places</button></div>' };
  }
  function wireNext() {
    var m = $('more'); if (m) m.onclick = function () { setLevel(Number(m.dataset.level)); newGame(); };
  }
  $('steps').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b || !world) return;
    var mid = game && $('over').hidden;
    if (!setLevel(Number(b.dataset.level))) return;
    if (mid) newGame(); else start();        // part way through a game: a new one with the new places
  });

  /* ---------- mode switch and keys ---------- */
  function showModes() {
    $('modes').hidden = !POSTCODES;
    [].forEach.call($('modes').querySelectorAll('button'), function (b) { b.setAttribute('aria-checked', String(b.dataset.mode === set.mode)); });
  }
  $('modes').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    set.mode = b.dataset.mode; save('pcm-set', set); showModes(); showAsk();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    if (e.target && /INPUT|BUTTON|A/.test(e.target.tagName)) return;
    if (!$('over').hidden) { var b = $('again') || $('play'); if (b) { e.preventDefault(); b.click(); } return; }
    if (!game) return;
    e.preventDefault();
    if (game.answered) next(); else guess();
  });

  // on a computer the start and end cards sit in the panel on the left, not over the map (the same query as pcm.css)
  var wide = window.matchMedia('(min-width:900px) and (min-height:501px) and (min-aspect-ratio:1/1)');
  function seat() { (wide.matches ? document.body : document.querySelector('.pm-stage')).appendChild($('over')); }
  seat();
  if (wide.addEventListener) wide.addEventListener('change', seat);

  showModes(); showSteps();
  fetch('postcode-map/data/areas.json').then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(function (d) {
    world = d;
    buildMap();
    start();
  }).catch(function (e) {
    $('over').hidden = false;
    $('over').innerHTML = '<div class="pm-card"><p>Couldn\u2019t load the map. Check you have signal and try again.</p><p class="muted small">' + esc(e.message) + '</p></div>';
  });
})();
