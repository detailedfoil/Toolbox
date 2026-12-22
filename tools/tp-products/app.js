/* Travis Perkins Products: the game page (tools/tp-products.html). The rules are in game.js (window.TPGame); this draws
   the screens: home (the games, a department picker), a game, the end of a game, high scores and a list of every
   product to look through. Scores and what you've got right stay on this phone (localStorage). */
(function () {
  'use strict';
  var G = window.TPGame;
  var app = document.getElementById('app');
  // The Keyline Products game (tools/kl-products.html) is this same code with its own settings, set by the page before
  // this file loads (window.TPGAME). A fix here fixes both.
  var CFG = Object.assign({
    title: 'Travis Perkins Products', dir: 'tp-products/', key: 'tpp', site: 'travisperkins.co.uk', short: 'TP', lede: 'Learn the products on travisperkins.co.uk: what they look like, what TP call them and what the trade call them.',
    company: 'Travis Perkins', tryWords: '\u201cKango\u201d or \u201c4x2\u201d',
    terms: ['tp-products/data/terms.json'], codeLabel: 'Product Code', deptWord: 'department', deptsWord: 'Departments',
    more: 'More are added every day.', fromWord: 'categories'
  }, window.TPGAME || {});
  var KEY = { scores: CFG.key + '-scores-v1', progress: CFG.key + '-progress-v1', name: CFG.key + '-name', dept: CFG.key + '-dept', best: CFG.key + '-best' };
  var MODES = [
    { id: 'name', title: 'Name it', line: 'See the photo, pick its name.', code: 'NAME-IT',
      how: 'A photo comes up: tap its name. Now and then it asks what the trade call it instead.',
      icon: '<path d="M3 12.5V4a1 1 0 0 1 1-1h8.5L21 11.5 12.5 20z"/><circle cx="7.5" cy="7.5" r="1.6"/>' },
    { id: 'photo', title: 'Spot it', line: 'A customer asks for something. Tap the right photo.', code: 'SPOT-IT',
      how: 'A customer asks for a product, by its name or in the trade\'s own words. Tap its photo.',
      icon: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><path d="m14.5 17 2 2 4-4.5"/>' },
    { id: 'type', title: 'Type it', line: 'See the photo, type a word from its name.', code: 'TYPE-IT',
      how: 'Type any word from its name (or what the trade call it). Small spelling slips are fine. Hints cost half the points.',
      icon: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>' },
    { id: 'zoom', title: 'Close up', line: 'A close-up zooms slowly out. Name it before it gets easy.', code: 'CLOSE-UP',
      how: 'The photo starts zoomed right in and zooms out. Answer early for more points.',
      icon: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5M10.5 7.5v6M7.5 10.5h6"/>' },
    { id: 'mix', title: 'Mixed bag', line: 'All four games, shuffled together.', code: 'MIXED-BAG',
      how: 'A bit of everything: Name it, Spot it, Close up and Type it rounds, mixed up.',
      icon: '<path d="M3 7h3.5c2 0 3.2.9 4.3 2.6l2.4 4.8c1.1 1.7 2.3 2.6 4.3 2.6H21M17.5 13.5 21 17l-3.5 3.5M3 17h3.5c1.3 0 2.2-.4 3-1.1M13.5 8.1c.8-.7 1.7-1.1 3-1.1H21M17.5 3.5 21 7l-3.5 3.5"/>' }
  ];
  var HAT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 17h18v2.2H3z" fill="#f8ac00"/><path d="M4.5 17c0-4.6 3.1-8.4 7.5-8.4s7.5 3.8 7.5 8.4z" fill="#f8ac00"/><path d="M10.2 8.8 11 5.6h2l.8 3.2" fill="#ffd15c"/></svg>';
  var PERSON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z"/></svg>';
  var OUT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>';
  var RIGHT = ['Right!', 'Spot on!', 'Nailed it!', 'Sorted!', 'Bang on!', 'Correct!'];

  var world = null, game = null;

  /* ---------- little helpers ---------- */
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
  function load(k, d) { try { var v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: no saving */ } }
  function photo(code) {
    var it = world && world.byCode[code];
    return it && it.img ? it.img : CFG.dir + 'photos/' + encodeURIComponent(code) + '.jpg';
  }
  function modeOf(id) { return MODES.filter(function (m) { return m.id === id; })[0] || MODES[0]; }
  function icon(m) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + m.icon + '</svg>'; }
  // where it sits: in Keyline Products the range links to its page on keyline.co.uk (which has no page for one product)
  function where(it) {
    if (it.deptUrl) return '<a href="' + esc(it.deptUrl) + '" target="_blank" rel="noopener">' + esc(it.deptName) + ' on ' + esc(CFG.site) + '</a>';
    return esc(it.deptName) + ' &rsaquo; ' + esc(it.catName);
  }
  function codeOf(it) { return /^\d+$/.test(it.code) ? esc(CFG.codeLabel) + ' ' + esc(it.code) : ''; }
  // its page on the merchant's site, in a new tab, so the game stays where it was (detailedfoil, 15 Dec 2026)
  function siteLink(it, cls) {
    return '<a class="' + (cls || 'tp-site') + '" href="' + esc(G.siteUrl(it)) + '" target="_blank" rel="noopener">' + (G.siteUrl(it) === it.deptUrl ? 'See the range' : /^http/.test(G.siteUrl(it)) ? 'See it on ' + esc(CFG.short) : 'Read the notes') + OUT + '</a>';
  }
  // the part of the screen a phone's keyboard leaves free, for Type it (the keyboard stays up there)
  function fit() {
    var vv = window.visualViewport, s = document.documentElement.style;
    s.setProperty('--vvh', Math.round(vv ? vv.height : window.innerHeight) + 'px');
    s.setProperty('--vvt', Math.round(vv ? vv.offsetTop : 0) + 'px');
  }
  if (window.visualViewport) { window.visualViewport.addEventListener('resize', fit); window.visualViewport.addEventListener('scroll', fit); }
  window.addEventListener('resize', fit);
  function learned() { var p = load(KEY.progress, {}), n = 0; for (var k in p) if (p[k][0] > 0) n++; return n; }
  function setBasket() { document.getElementById('basketN').textContent = fmt(learned()); }
  function deptOf(slug) { return world.depts.filter(function (d) { return d.slug === slug; })[0]; }
  function chosenDept() { var d = load(KEY.dept, ''); return d && deptOf(d) ? d : ''; }
  function getJSON(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(url + ': ' + r.status); return r.json(); });
  }
  function fail(e) {
    app.innerHTML = '<div class="card tp-empty"><p>Couldn’t load the products. Check you have signal and try again.</p><p class="muted small">' + esc(e && e.message) + '</p></div>';
  }

  var ready = Promise.all([CFG.dir + 'data/products.json', CFG.dir + 'data/categories.json'].concat(CFG.terms).map(getJSON))
    .then(function (a) {
      world = G.build(a[0], a[1], { rules: a.slice(2).reduce(function (all, t) { return all.concat(t.rules); }, []) });
      return world;
    });

  /* ---------- moving between screens ---------- */
  function route() {
    stopGame();
    var parts = location.hash.replace(/^#/, '').split('/');
    window.scrollTo(0, 0);
    ready.then(function () {
      setBasket();
      if (parts[0] === 'play') return intro(parts[1]);
      if (parts[0] === 'scores') return scoresView(parts[1]);
      if (parts[0] === 'browse') return browseView(decodeURIComponent(parts.slice(1).join('/')));
      home();
    }).catch(fail);
  }
  window.addEventListener('hashchange', route);
  document.getElementById('search').addEventListener('submit', function (e) {
    e.preventDefault();
    var q = document.getElementById('q').value.trim();
    location.hash = '#browse/' + encodeURIComponent(q);
    document.getElementById('q').blur();
  });

  /* ---------- home ---------- */
  function home() {
    document.title = CFG.title + ' · Product Learning';
    var dept = chosenDept(), scores = load(KEY.scores, {});
    var count = dept ? deptOf(dept).count : world.items.length, enough = count >= 8;
    var html = '<p class="tp-crumb"><a href="learn.html">Product Learning</a> &rsaquo; ' + esc(CFG.title) + '</p>' +
      '<h1>' + esc(CFG.title) + '</h1>' +
      '<p class="tp-lede">' + esc(CFG.lede) + '</p>' +
      '<p class="tp-count"><b>' + fmt(world.items.length) + '</b> products from <b>' + fmt(CFG.fromWord === 'categories' ? world.categories : world.depts.length) + '</b> ' + esc(CFG.fromWord) + ', one of each kind. ' + esc(CFG.more) + '</p>';
    if (!enough) {
      html += '<div class="card tp-empty"><p><b>Not enough products yet' + (dept ? ' in ' + esc(deptOf(dept).name) : '') + '.</b></p>' +
        '<p class="muted">' + (dept ? 'Pick All ' + esc(CFG.deptWord) + 's for now.' : 'Check back tomorrow.') + '</p></div>';
    }
    html += '<div class="tp-modes">' + MODES.map(function (m) {
      var best = (scores[m.id] || [])[0];
      return '<article class="tp-mode card"><div class="tp-mode-pic">' + icon(m) + '</div><div><h2>' + esc(m.title) + '</h2><p>' + esc(m.line) + '</p>' +
        '<p class="tp-code">Product Code: ' + m.code + '</p><div class="tp-mode-foot"><span class="tp-best">' + (best ? 'Best <b>' + fmt(best.score) + '</b>' : 'Not played yet') + '</span>' +
        '<a class="tp-btn" href="#play/' + m.id + '"' + (enough ? '' : ' aria-disabled="true" onclick="return false" style="opacity:.45"') + '>Play</a></div></div></article>';
    }).join('') + '</div>';
    html += '<p class="tp-section-h">' + esc(CFG.deptsWord) + '</p><div class="tp-chips" role="group" aria-label="Which ' + esc(CFG.deptWord) + ' to play">' +
      chip('', 'All ' + esc(CFG.deptWord) + 's', world.items.length, !dept) +
      world.depts.filter(function (d) { return d.count >= 8 || d.slug === dept; }).map(function (d) { return chip(d.slug, d.name, d.count, d.slug === dept); }).join('') + '</div>' +
      '<div class="tp-links"><a class="tp-btn ghost" href="#scores">High scores</a><a class="tp-btn ghost" href="#browse">Look through the products</a></div>';
    app.innerHTML = html;
    app.querySelectorAll('.tp-chip').forEach(function (b) {
      b.addEventListener('click', function () { save(KEY.dept, b.getAttribute('data-d')); home(); });
    });
    var on = app.querySelector('.tp-chip[aria-pressed="true"]');
    if (on && on.scrollIntoView && dept) on.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  function chip(slug, name, n, on) {
    return '<button type="button" class="tp-chip" data-d="' + esc(slug) + '" aria-pressed="' + on + '">' + esc(name) + '<small>' + fmt(n) + '</small></button>';
  }

  /* ---------- a game ---------- */
  function intro(modeId) {
    var m = modeOf(modeId), dept = chosenDept();
    document.title = m.title + ' · ' + CFG.title;
    app.innerHTML = '<p class="tp-crumb"><a href="#">' + esc(CFG.title) + '</a> &rsaquo; ' + esc(m.title) + '</p>' +
      '<div class="card" style="padding:16px"><div class="tp-mode-pic" style="margin-bottom:10px">' + icon(m) + '</div><h1>' + esc(m.title) + '</h1>' +
      '<p>' + esc(m.how) + '</p><p>You have three hard hats. A wrong answer or running out of time loses one. Every three right answers you get promoted, and the clock gets quicker. Three right in a row doubles your points.</p>' +
      '<p class="muted small">' + (dept ? 'Playing: <b>' + esc(deptOf(dept).name) + '</b>. ' : 'All ' + esc(CFG.deptWord) + 's. ') +
      'On a computer: keys 1 to 4 answer, Enter goes on.</p>' +
      '<button type="button" class="tp-btn wide" id="go">Start your shift</button></div>';
    var go = document.getElementById('go');
    go.addEventListener('click', function () { start(m.id); });
    go.focus();
  }

  function start(modeId) {
    var dept = chosenDept(), progress = load(KEY.progress, {});
    var deck = G.makeDeck(world, dept ? [dept] : null, progress);
    if (deck.length < 8) { home(); return; }
    game = {
      mode: modeId, dept: dept, deck: deck, pool: deck.slice(), i: 0, score: 0, lives: G.LIVES, correct: 0, streak: 0,
      bestStreak: 0, rounds: 0, missed: [], progress: progress, raf: 0, q: null, broken: 0, skipped: 0
    };
    document.body.classList.add('tp-playing');
    window.scrollTo(0, 0);
    next();
  }

  function stopGame() {
    if (!game) return;
    stopClock();
    game = null;
    document.body.classList.remove('tp-playing');
    document.documentElement.classList.remove('tp-typing');
    var r = document.querySelector('.tp-reveal');
    if (r) r.remove();
    document.querySelectorAll('.tp-pop').forEach(function (p) { p.remove(); });
  }

  function next() {
    if (!game) return;
    var old = document.querySelector('.tp-reveal');
    if (old) old.remove();
    if (game.lives <= 0) return over();
    if (game.i >= game.deck.length) { game.deck = G.makeDeck(world, game.dept ? [game.dept] : null, game.progress); game.i = 0; }
    var item = game.deck[game.i++];
    var kind = game.mode === 'mix' ? G.mixedKind(Math.random) : game.mode;
    var q = G.question(world, item, kind, G.level(game.correct), null, game.pool);
    if (q.options && q.options.length < 4) { if (++game.broken < 5) return next(); }
    game.q = q; game.answered = false; game.hints = 0; game.tries = 0; game.t0 = 0; game.gone = 0;
    game.rounds++;
    draw(q);
  }

  function bar() {
    var lvl = G.level(game.correct), hats = '';
    for (var i = 0; i < G.LIVES; i++) hats += '<span class="' + (i < game.lives ? '' : 'lost') + '">' + HAT + '</span>';
    return '<div class="tp-bar"><button type="button" class="tp-quit" id="quit" aria-label="Finish now">&times;</button>' +
      '<div class="tp-rank"><b>' + esc(G.rank(game.correct)) + '</b><small>Speed ' + lvl + (game.streak >= 3 ? ' &middot; ' + G.multiplier(game.streak) + 'x points' : '') + '</small></div>' +
      '<div class="tp-lives" aria-label="' + game.lives + ' hard hats left">' + hats + '</div>' +
      '<div class="tp-score" aria-label="Score">' + fmt(game.score) + '</div></div>';
  }
  function refreshBar() {
    var b = app.querySelector('.tp-bar');
    if (!b) return;
    b.outerHTML = bar();
    document.getElementById('quit').addEventListener('click', over);
  }

  function draw(q) {
    var it = q.item, body = '', imgs, kinds = { name: 'Name it', photo: 'Spot it', type: 'Type it', zoom: 'Close up' };
    var tag = game.mode === 'mix' ? '<span class="tp-kindtag">' + kinds[q.kind] + '</span>' : '';
    var streak = game.streak >= 3 ? '<span class="tp-streak">' + game.streak + ' in a row</span>' : '';
    if (q.kind === 'type') imgs = drawType(q, tag, streak);
    else {
      document.documentElement.classList.remove('tp-typing');
      if (q.kind === 'photo') {
        body = '<p class="tp-prompt">' + tag + esc(q.prompt) + streak + '</p>' +
          '<div class="tp-say"><span class="tp-say-who">' + PERSON + '</span>' + (q.ask === 'trade' ? '“' + esc(q.say) + '”' : esc(q.say)) + '</div>' +
          '<div class="tp-grid">' + q.options.map(function (o, i) {
            return '<button type="button" class="tp-tile" data-i="' + i + '" aria-label="Photo ' + (i + 1) + '"><kbd>' + (i + 1) + '</kbd><img alt="" src="' + photo(o.code) + '"></button>';
          }).join('') + '</div>';
      } else {
        body = '<p class="tp-prompt">' + tag + esc(q.prompt) + streak + '</p>' +
          '<div class="tp-photo' + (q.kind === 'zoom' ? ' zoom' : '') + '"><img alt="A product photo" src="' + photo(it.code) + '"></div>' +
          '<div class="tp-opts' + (q.ask === 'trade' ? ' two' : '') + '">' + q.options.map(function (o, i) {
            return '<button type="button" class="tp-opt" data-i="' + i + '"><kbd>' + (i + 1) + '</kbd><span>' + esc(o.text) + '</span></button>';
          }).join('') + '</div>';
      }
      app.innerHTML = bar() + '<div class="tp-timer" id="timer"><i></i></div><div class="tp-q tp-k-' + q.kind + '">' + body + '</div>';
      document.getElementById('quit').addEventListener('click', over);
      app.querySelectorAll('[data-i]').forEach(function (b) {
        b.addEventListener('click', function () { choose(Number(b.getAttribute('data-i'))); });
      });
      imgs = [].slice.call(app.querySelectorAll('.tp-q img'));
    }
    // the clock starts once the photos are in (a slow connection shouldn't cost time)
    var waiting = imgs.length, started = false;
    var go = function () {
      if (started || !game || game.q !== q) return;
      started = true; game.skipped = 0;
      if (q.kind === 'zoom') q.focus = focusOf(imgs[0]);
      startClock(q);
    };
    // a missing photo: skip this question without counting it (a run of them means no signal)
    var bad = function () {
      if (!game || game.q !== q || started) return;
      started = true; game.rounds--;
      if (++game.skipped >= 8) { stopGame(); fail(new Error('The photos didn’t load.')); return; }
      setTimeout(next, 0);
    };
    imgs.forEach(function (img) {
      var done = function () { if (--waiting <= 0) go(); };
      if (img.complete) { if (img.naturalWidth) done(); else bad(); }
      else {
        img.addEventListener('load', done);
        img.addEventListener('error', bad);
      }
    });
    setTimeout(go, 6000);
    preload();
  }
  /* Type it: the screen is made once and its answer box kept from one question to the next, so a phone's keyboard stays
     up the whole game; the screen shrinks to the space above the keyboard (fit, tp.css .tp-typing) and the answer
     shows under the box, not in a card from the bottom that the keyboard would hide (detailedfoil, 15 Dec 2026).
     The box's Go (or Enter) answers, then moves on. -> the photos to wait for */
  function drawType(q, tag, streak) {
    var view = app.querySelector('.tp-k-type');
    if (!view) {
      app.innerHTML = bar() + '<div class="tp-timer" id="timer"><i></i></div><div class="tp-q tp-k-type">' +
        '<p class="tp-prompt" id="tprompt"></p><div class="tp-photobox"><div class="tp-photo" id="tphoto"></div></div>' +
        '<form class="tp-typeform" id="typed" autocomplete="off"><input id="word" type="text" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="go" placeholder="One word is enough" aria-label="A word from its name">' +
        '<button class="tp-btn" type="submit" id="goBtn">Go</button></form><div class="tp-under" id="under"></div></div>';
      document.getElementById('quit').addEventListener('click', over);
      view = app.querySelector('.tp-k-type');
      document.getElementById('typed').addEventListener('submit', function (e) {
        e.preventDefault();
        if (!game) return;
        if (!game.answered) typed();
        else if (document.querySelector('.tp-res')) next();
      });
      // a tap on this screen (a button, the photo) leaves the answer box focused, so the keyboard stays up
      view.addEventListener('mousedown', function (e) { if (!e.target.closest('input, a')) e.preventDefault(); });
    } else {
      refreshBar();
      document.querySelector('#timer i').style.transform = '';
      document.getElementById('timer').classList.remove('low');
    }
    document.documentElement.classList.add('tp-typing');
    fit();
    document.getElementById('tprompt').innerHTML = tag + esc(q.prompt) + streak;
    document.getElementById('tphoto').innerHTML = '<img alt="A product photo" src="' + photo(q.item.code) + '">';
    document.getElementById('goBtn').textContent = 'Go';
    document.getElementById('under').innerHTML = '<p class="tp-try" id="try" role="status"></p>' +
      '<div class="tp-hintrow"><button type="button" class="tp-hint" id="hint">Hint (half points)</button><button type="button" class="tp-hint" id="pass">Pass</button></div>' +
      '<p class="tp-hinttext" id="hinttext"></p>';
    document.getElementById('hint').addEventListener('click', hint);
    document.getElementById('pass').addEventListener('click', function () {
      if (game && !game.answered) { game.answered = true; stopClock(); finish(false, { passed: true }); }
    });
    var input = document.getElementById('word');
    input.value = '';
    // focused straight away, in the tap or key press that brought the question up, so a phone opens its keyboard
    try { input.focus({ preventScroll: true }); } catch (e) { input.focus(); }
    return [document.querySelector('#tphoto img')];
  }
  function preload() {
    var up = game.deck[game.i];
    if (up) { var im = new Image(); im.src = photo(up.code); }
  }

  /* the point the Close up zooms in on: somewhere on the product, not the white background */
  function focusOf(img) {
    try {
      var n = 40, c = document.createElement('canvas');
      c.width = c.height = n;
      var x = c.getContext('2d');
      x.drawImage(img, 0, 0, n, n);
      var d = x.getImageData(0, 0, n, n).data, pts = [];
      for (var i = 0; i < n * n; i++) {
        var r = d[i * 4], g = d[i * 4 + 1], b = d[i * 4 + 2], hi = Math.max(r, g, b), lo = Math.min(r, g, b);
        if (lo < 215 || hi - lo > 40) pts.push(i);
      }
      if (pts.length < 6) return { x: 50, y: 50 };
      var p = pts[Math.floor(Math.random() * pts.length)];
      return { x: ((p % n) + 0.5) / n * 100, y: (Math.floor(p / n) + 0.5) / n * 100 };
    } catch (e) { return { x: 50, y: 50 }; }
  }

  /* ---------- the clock ---------- */
  function startClock(q) {
    game.t0 = performance.now(); game.gone = 0;
    var barEl = document.querySelector('#timer i'), timerEl = document.getElementById('timer');
    var img = q.kind === 'zoom' ? document.querySelector('.tp-photo img') : null;
    var s0 = Math.min(7, 3.4 + 0.4 * q.level);
    if (img) img.style.transformOrigin = q.focus.x + '% ' + q.focus.y + '%';
    var tick = function (now) {
      if (!game || game.q !== q || game.answered) return;
      if (!document.hidden) game.gone = (now - game.t0) / 1000;
      var left = Math.max(0, q.limit - game.gone), f = left / q.limit;
      barEl.style.transform = 'scaleX(' + f.toFixed(4) + ')';
      timerEl.classList.toggle('low', f < 0.25);
      if (img) {
        var p = Math.min(1, game.gone / (q.limit * 0.7));
        q.zoomLeft = 1 - p;
        img.style.transform = 'scale(' + Math.pow(s0, 1 - p).toFixed(4) + ')';
      }
      if (left <= 0) { game.answered = true; return finish(false, { timeout: true }); }
      game.raf = requestAnimationFrame(tick);
    };
    game.raf = requestAnimationFrame(tick);
  }
  function stopClock() { if (game && game.raf) cancelAnimationFrame(game.raf); }
  // a phone call or another app: the clock waits
  document.addEventListener('visibilitychange', function () {
    if (!game || game.answered || !game.t0) return;
    if (document.hidden) game.hiddenAt = performance.now();
    else if (game.hiddenAt) { game.t0 += performance.now() - game.hiddenAt; game.hiddenAt = 0; }
  });

  /* ---------- answering ---------- */
  function choose(i) {
    if (!game || game.answered || !game.t0) return;
    var q = game.q;
    game.answered = true; stopClock();
    finish(i === q.answer, { picked: q.options[i], index: i });
  }

  function typed() {
    if (!game || game.answered || !game.t0) return;
    var input = document.getElementById('word'), text = input.value.trim(), tryEl = document.getElementById('try');
    if (!text) return;
    var r = G.judgeTyped(world, game.q.item, text);
    if (r.ok) {
      game.answered = true; stopClock();
      tryEl.textContent = '';
      return finish(true, { typed: text, judged: r });
    }
    game.tries++;
    tryEl.textContent = r.tooMany ? 'Just one or two words.' : '“' + text + '” isn’t in its name. Try another word.';
    input.select();
  }

  function hint() {
    if (!game || game.answered || game.hints >= 2) return;
    game.hints++;
    var it = game.q.item, el = document.getElementById('hinttext');
    if (game.hints === 1) el.innerHTML = 'It’s in <b>' + esc(it.catName) + '</b>.';
    else {
      el.innerHTML = 'It’s in <b>' + esc(it.catName) + '</b>: <b>' + esc(G.masked(it.name)) + '</b>';
      document.getElementById('hint').hidden = true;
    }
    var w = document.getElementById('word');
    if (w && window.matchMedia('(pointer: fine)').matches) w.focus();
  }

  function finish(ok, info) {
    var q = game.q, it = q.item, before = G.level(game.correct), pts = 0;
    var left = Math.max(0, q.limit - (game.gone || 0));
    G.record(game.progress, it.code, ok);
    save(KEY.progress, game.progress);
    if (ok) {
      game.correct++; game.streak++;
      game.bestStreak = Math.max(game.bestStreak, game.streak);
      pts = G.points({ kind: q.kind, left: left, limit: q.limit, streak: game.streak, hints: game.hints,
        brand: info.judged && info.judged.kind === 'brand', trade: q.ask === 'trade', zoomLeft: q.zoomLeft });
      game.score += pts;
    } else {
      game.streak = 0; game.lives--;
      if (game.missed.indexOf(it) < 0) game.missed.push(it);
      if (navigator.vibrate) try { navigator.vibrate(90); } catch (e) { /* not allowed */ }
    }
    // colour the answers
    if (q.options) {
      app.querySelectorAll('[data-i]').forEach(function (b) {
        var i = Number(b.getAttribute('data-i'));
        b.disabled = true;
        b.classList.add(i === q.answer ? 'right' : i === info.index ? 'wrong' : 'dim');
        if (q.kind === 'photo' && (i === q.answer || i === info.index)) {
          b.insertAdjacentHTML('beforeend', '<span class="tp-cap">' + esc(q.options[i].item.name) + '</span>');
        }
      });
    }
    // Type it: the answer box stays as it is (focused, so the keyboard stays up); its Go now moves on
    refreshBar();
    if (ok && G.level(game.correct) > before) pop('Promoted!', G.rank(game.correct) + ' · faster now');
    reveal(ok, pts, info);
  }

  function pop(big, small) {
    var p = document.createElement('div');
    p.className = 'tp-pop';
    p.innerHTML = esc(big) + '<small>' + esc(small) + '</small>';
    document.body.appendChild(p);
    setTimeout(function () { p.remove(); }, 1900);
  }

  function tradeBox(it, q, most) {
    if (!it.terms.length) return '';
    most = most || 2;
    var shown = it.terms.slice(0, most);
    if (q && q.term && shown.indexOf(q.term) < 0) shown = [q.term].concat(shown).slice(0, most);
    return '<div class="tp-trade">' + shown.map(function (t) {
      return '<p>' + (t.keep ? '<b>' + esc(t.t) + ':</b> ' : 'The trade say <b>' + esc(t.t) + '</b>. ') + esc(t.why) + '</p>';
    }).join('') + '</div>';
  }

  /* the answer. The game waits here until Next (nothing moves on by itself: the clock has stopped), so there's time to
     read it or look the product up on the TP site (detailedfoil, 15 Dec 2026) */
  function reveal(ok, pts, info) {
    var q = game.q, it = q.item, over = game.lives <= 0;
    var verdict = ok ? RIGHT[Math.floor(Math.random() * RIGHT.length)] : info.timeout ? 'Out of time!' : info.passed ? 'Passed.' : 'Not quite.';
    var score = ok ? '+' + fmt(pts) : (game.lives > 0 ? game.lives + ' hard hat' + (game.lives === 1 ? '' : 's') + ' left' : 'No hard hats left');
    var note = '';
    if (ok && info.judged) {
      var j = info.judged;
      note = j.kind === 'brand' ? '“' + esc(j.word) + '” is the make, so half points. What is it, though?'
        : j.kind === 'trade' ? 'That’s what the trade call it.'
        : '“' + esc(info.typed) + '”' + (j.close ? ' is close enough to “' + esc(j.word) + '”' : ' is in its name') + '.';
    } else if (!ok && info.picked && info.picked.item && q.kind === 'photo') {
      note = 'You picked: ' + esc(info.picked.item.name);
    } else if (!ok && info.picked && q.ask === 'trade') {
      note = 'You picked “' + esc(info.picked.text) + '”. The answer was “' + esc(q.term.t) + '”.';
    } else if (!ok && info.picked && info.picked.item) {
      note = 'You picked: ' + esc(info.picked.item.name);
    }
    if (q.kind === 'type') {
      // under the answer box, above the keyboard; the box's Go button (and the keyboard's) moves on
      document.getElementById('under').innerHTML = '<div class="tp-res' + (ok ? '' : ' bad') + '" role="status">' +
        '<p class="tp-verdict"><b>' + verdict + '</b><span>' + score + '</span></p>' +
        '<p class="tp-res-name"><b>' + esc(it.name) + '</b>' + siteLink(it) + '</p>' +
        (note ? '<p class="tp-picked">' + note + '</p>' : '') + (tradeBox(it, null, 1) || (it.what ? '<p class="tp-more">' + esc(it.what) + '</p>' : '')) + '</div>';
      document.getElementById('goBtn').innerHTML = over ? 'Score' : 'Next &rsaquo;';
      return;
    }
    var blurb = it.what ? '<p class="tp-more">' + esc(it.what) + '</p>' : !ok && it.blurb ? '<p class="tp-more">' + esc(it.blurb.length > 220 ? it.blurb.slice(0, 217).replace(/\s+\S*$/, '') + '…' : it.blurb) + '</p>' : '';
    var r = document.createElement('div');
    r.className = 'tp-reveal' + (ok ? '' : ' bad');
    r.setAttribute('role', 'dialog');
    r.setAttribute('aria-label', verdict);
    r.innerHTML = '<div class="tp-reveal-in"><p class="tp-verdict"><b>' + verdict + '</b><span>' + score + '</span></p>' +
      '<div class="tp-prod"><img alt="" src="' + photo(it.code) + '"><div><b>' + esc(it.name) + '</b><span>' + where(it) + (codeOf(it) ? ' &middot; ' + codeOf(it) : '') + '</span></div></div>' +
      (note ? '<p class="tp-picked">' + note + '</p>' : '') + tradeBox(it, q) + blurb +
      '<div class="tp-next-row">' + siteLink(it, 'tp-btn ghost tp-site') + '<button type="button" class="tp-btn" id="next">' + (over ? 'See your score' : 'Next &rsaquo;') + '</button></div></div>';
    document.body.appendChild(r);
    var nextBtn = document.getElementById('next');
    nextBtn.addEventListener('click', function () { next(); });
    if (window.matchMedia('(pointer: fine)').matches) nextBtn.focus({ preventScroll: true });
  }

  document.addEventListener('keydown', function (e) {
    if (!game || e.altKey || e.ctrlKey || e.metaKey) return;
    var typing = document.activeElement && document.activeElement.id === 'word';
    if (!game.answered && !typing && /^[1-4]$/.test(e.key) && game.q && game.q.options) { e.preventDefault(); choose(Number(e.key) - 1); }
    else if (game.answered && !typing && (e.key === 'Enter' || e.key === ' ') && (document.getElementById('next') || document.querySelector('.tp-res'))) {
      // (in the answer box, its own Go does it)
      if (document.activeElement && (document.activeElement.id === 'next' || document.activeElement.tagName === 'A')) return;  // the button or link does it
      e.preventDefault(); next();
    } else if (e.key === 'Escape') over();
  });

  /* ---------- the end of a game ---------- */
  function over() {
    if (!game) return;
    var g = game;
    stopGame();
    history.replaceState(null, '', '#scores/' + g.mode);
    var m = modeOf(g.mode), scores = load(KEY.scores, {}), list = scores[g.mode] || [];
    var entry = null, at = -1;
    if (G.madeTable(list, g.score)) {
      entry = { name: load(KEY.name, '') || 'Me', score: g.score, right: g.correct, rank: G.rank(g.correct), dept: g.dept ? deptOf(g.dept).name : '', when: Date.now() };
      var added = G.addScore(list, entry);
      scores[g.mode] = added.list; at = added.at;
      save(KEY.scores, scores);
    }
    save(KEY.best, Math.max(load(KEY.best, 0), g.score));
    setBasket();
    var html = '<section class="tp-end"><p class="tp-crumb"><a href="#">' + esc(CFG.title) + '</a> &rsaquo; ' + esc(m.title) + '</p>' +
      '<h1>' + (g.lives > 0 ? 'Shift finished' : 'Shift over!') + '</h1>' +
      '<p class="muted" style="text-align:center;margin:0">You made it to <b>' + esc(G.rank(g.correct)) + '</b>.</p>' +
      '<div class="tp-stats"><div class="tp-stat card big"><b>' + fmt(g.score) + '</b><span>points</span></div>' +
      '<div class="tp-stat card"><b>' + g.correct + '</b><span>right</span></div><div class="tp-stat card"><b>' + g.missed.length + '</b><span>missed</span></div>' +
      '<div class="tp-stat card"><b>' + g.bestStreak + '</b><span>best run</span></div><div class="tp-stat card"><b>' + G.level(g.correct) + '</b><span>top speed</span></div></div>';
    if (entry) {
      html += '<div class="tp-namebox card"><p>' + (at === 0 ? 'A new best score!' : 'You’re on the high score table, at number ' + (at + 1) + '.') + '</p>' +
        '<form id="nameform"><input id="nm" maxlength="16" autocomplete="nickname" aria-label="Your name for the table" value="' + esc(entry.name === 'Me' ? '' : entry.name) + '" placeholder="Your name">' +
        '<button class="tp-btn" type="submit">Save</button></form></div>';
    }
    html += '<p class="tp-section-h">' + esc(m.title) + ' high scores</p><div class="card tp-tablewrap" id="table">' + table(scores[g.mode] || [], entry) + '</div>';
    if (g.missed.length) {
      html += '<p class="tp-section-h">Products to learn</p><div class="tp-missed">' + g.missed.map(function (it) {
        return '<div class="card"><div class="tp-prod" style="padding:8px"><img alt="" loading="lazy" src="' + photo(it.code) + '"><div><b>' + esc(it.name) + '</b><span>' + where(it) + '</span>' + siteLink(it) + '</div></div>' + (it.what ? '<p class="tp-more" style="padding:0 8px">' + esc(it.what) + '</p>' : '') +
          (it.terms.length ? '<div style="padding:0 8px 8px">' + tradeBox(it) + '</div>' : '') + '</div>';
      }).join('') + '</div>';
    }
    html += '<div class="tp-end-btns"><button type="button" class="tp-btn" id="again">Play again</button><a class="tp-btn ghost" href="#">Home</a></div></section>';
    app.innerHTML = html;
    window.scrollTo(0, 0);
    document.getElementById('again').addEventListener('click', function () { history.replaceState(null, '', '#play/' + g.mode); start(g.mode); });
    var form = document.getElementById('nameform');
    if (form) {
      var nm = document.getElementById('nm');
      var keep = function () {
        var name = nm.value.trim().slice(0, 16) || 'Me';
        save(KEY.name, name === 'Me' ? '' : name);
        var s = load(KEY.scores, {}), l = s[g.mode] || [];
        l.forEach(function (x) { if (x.when === entry.when && x.score === entry.score) x.name = name; });
        entry.name = name;
        save(KEY.scores, s);
        document.getElementById('table').innerHTML = table(l, entry);
      };
      form.addEventListener('submit', function (e) { e.preventDefault(); keep(); nm.blur(); form.parentNode.querySelector('p').textContent = 'Saved.'; });
      nm.addEventListener('change', keep);
    }
  }

  function table(list, mine) {
    if (!list.length) return '<p class="muted" style="margin:10px 4px">No scores yet. Have a go!</p>';
    return '<table class="tp-table"><thead><tr><th>#</th><th>Name</th><th style="text-align:right">Points</th></tr></thead><tbody>' +
      list.map(function (x, i) {
        var me = mine && x.when === mine.when && x.score === mine.score;
        var when = new Date(x.when || 0).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
        return '<tr' + (me ? ' class="me"' : '') + '><td>' + (i + 1) + '</td><td class="who">' + esc(x.name) + '<small>' + esc(x.rank) + ' &middot; ' + x.right + ' right' +
          (x.dept ? ' &middot; ' + esc(x.dept) : '') + ' &middot; ' + when + '</small></td><td class="n">' + fmt(x.score) + '</td></tr>';
      }).join('') + '</tbody></table>';
  }

  /* ---------- high scores ---------- */
  function scoresView(modeId) {
    var m = modeOf(modeId), scores = load(KEY.scores, {});
    document.title = 'High scores · ' + CFG.title;
    app.innerHTML = '<p class="tp-crumb"><a href="#">' + esc(CFG.title) + '</a> &rsaquo; High scores</p><h1>High scores</h1>' +
      '<p class="muted">The best ten for each game on this phone.</p><div class="tp-tabs">' + MODES.map(function (x) {
        return '<a class="tp-chip" href="#scores/' + x.id + '" aria-pressed="' + (x.id === m.id) + '" style="text-decoration:none">' + esc(x.title) + '</a>';
      }).join('') + '</div><div class="card tp-tablewrap">' + table(scores[m.id] || []) + '</div>' +
      '<div class="tp-links"><a class="tp-btn" href="#play/' + m.id + '">Play ' + esc(m.title) + '</a><a class="tp-btn ghost" href="#">Home</a></div>';
  }

  /* ---------- looking through the products ---------- */
  function itemCard(it) {
    return '<div class="tp-item"><img alt="" loading="lazy" src="' + photo(it.code) + '"><b>' + esc(it.name) + '</b>' + (codeOf(it) ? '<div class="code">' + codeOf(it) + '</div>' : '') + (it.what ? '<div class="code">' + esc(it.what) + '</div>' : '') +
      (it.terms.length ? '<div class="tp-tags">' + it.terms.map(function (t) { return '<span class="tp-tag' + (t.keep ? ' keep' : '') + '" title="' + esc(t.why) + '">' + esc(t.t) + '</span>'; }).join('') + '</div>' : '') +
      siteLink(it) + '</div>';
  }
  function browseView(q) {
    document.title = 'All the products · ' + CFG.title;
    document.getElementById('q').value = q || '';
    var html = '<p class="tp-crumb"><a href="#">' + esc(CFG.title) + '</a> &rsaquo; ' + (q ? 'Search' : 'All the products') + '</p>';
    if (q) {
      var words = G.tokens(q).map(G.stem);
      var hits = world.items.filter(function (it) {
        var hay = G.tokens([it.name, it.catName, it.deptName, it.code].concat(it.terms.map(function (t) { return t.t + ' ' + t.also.join(' '); })).join(' ')).map(G.stem);
        return words.every(function (w) { return hay.some(function (h) { return h.indexOf(w) === 0; }); });
      });
      html += '<h1>“' + esc(q) + '”</h1><p class="tp-results-note">' + (hits.length ? fmt(hits.length) + ' product' + (hits.length === 1 ? '' : 's') + (hits.length > 120 ? ', the first 120 shown' : '') : 'Nothing found. Try another word, or a trade word like ' + CFG.tryWords + '.') + '</p>' +
        '<div class="tp-items">' + hits.slice(0, 120).map(itemCard).join('') + '</div>';
      app.innerHTML = html;
      return;
    }
    html += '<h1>All the products</h1><p class="tp-results-note">' + fmt(world.items.length) + ' products, one of each kind. Gold tags are what the trade call them; tap a ' + esc(CFG.deptWord) + ' to open it.</p>';
    html += world.depts.map(function (d) {
      return '<details class="tp-dept card" data-d="' + esc(d.slug) + '"><summary>' + esc(d.name) + '<small>' + fmt(d.count) + '</small></summary><div class="tp-deptin"></div></details>';
    }).join('');
    app.innerHTML = html;
    app.querySelectorAll('.tp-dept').forEach(function (det) {
      det.addEventListener('toggle', function () {
        var box = det.querySelector('.tp-deptin');
        if (!det.open || box.childNodes.length) return;
        var slug = det.getAttribute('data-d'), byCat = {}, order = [];
        world.items.forEach(function (it) {
          if (it.dept !== slug) return;
          if (!byCat[it.cat]) { byCat[it.cat] = []; order.push(it.cat); }
          byCat[it.cat].push(it);
        });
        order.sort(function (a, b) { return byCat[a][0].catName < byCat[b][0].catName ? -1 : 1; });
        box.innerHTML = order.map(function (c) {
          var first = byCat[c][0];
          return '<div class="tp-cat"><h3>' + esc(first.catName) + '</h3>' + (first.blurb && !first.what ? '<p class="blurb">' + esc(first.blurb) + '</p>' : '') +
            '<div class="tp-items">' + byCat[c].map(itemCard).join('') + '</div></div>';
        }).join('');
      });
    });
  }

  route();
})();
