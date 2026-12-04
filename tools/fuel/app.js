/* Fuel Prices: ranks the forecourts within 5 miles of your store by petrol (E10) or diesel (B7) price.

   - Tap Closest to me (the phone's location, forecourts within 5 miles of where you are), or pick your store under it
     (it starts on the store you signed in as, and this device remembers the pick).
   - Each time the page opens (and on Check again) it reads PetrolPrices.co.uk's fuel map for that town through jina
     (r.jina.ai), petrol and diesel, with the same reader as the GitHub backup (fuel/parse.js). That page shows the
     UK Government Fuel Finder feed.
   - Leighton Buzzard also has a GitHub backup every 3 hours (tools/fuel/data/prices.json, read from the site and
     from raw.githubusercontent.com), shown when the live check can't get through.
   - The last prices seen for each town stay on this device (fu-town-v2:<place>; one slot, fu-town-v2:here, for the
     latest 'closest to me' spot), so the page has something to show straight away.
   - Only the price is shown, not how it moved: the history lines ("down 2.0p by ...") were removed on 26 Oct 2026 at
     detailedfoil's say. merge() still keeps prev / prevSince in the saved data (the GitHub backup check uses it).
   - A strip under the Petrol/Diesel switch compares this area's average with the UK average for the chosen fuel. The UK
     figure is the government's WEEKLY road fuel average (not live), read once per page open from
     petrolprices.co.uk/fuel-price-index.php through jina (FuelParse.parseAverage), in parallel with the forecourts, and
     kept on this device (fu-avg-v1). If it can't be read the strip just stays hidden. */
(function () {
  'use strict';
  var F = window.FuelParse;
  var embedded = !!document.documentElement.dataset.fuelHome;
  var compact = embedded;
  var mileage = window.parent !== window && new URLSearchParams(location.search).get('source') === 'mileage';
  if (embedded) {
    var wrap = document.querySelector('.fu');
    function tellHeight() {
      window.parent.postMessage({type:'toolbox-fuel-height', height: Math.ceil(wrap.getBoundingClientRect().height) + 4, expanded: !compact}, location.origin);
    }
    if (window.ResizeObserver) new ResizeObserver(tellHeight).observe(wrap);
    window.addEventListener('resize', tellHeight);
    window.addEventListener('load', tellHeight);
    window.addEventListener('message', function (e) {
      if (e.origin !== location.origin || e.source !== window.parent || !e.data || e.data.type !== 'toolbox-fuel-mode') return;
      compact = !e.data.expanded;
      document.documentElement.dataset.fuelHome = compact ? 'compact' : 'full';
      render();
      renderStatusText();
      requestAnimationFrame(tellHeight);
    });
  }
  var BACKUP = { place: 'Leighton Buzzard', site: 'fuel/data/prices.json', raw: 'https://raw.githubusercontent.com/detailedfoil/Toolbox/main/tools/fuel/data/prices.json' };
  var JINA = 'https://r.jina.ai/';
  var LITRES = 55, STALE_DAYS = 3;
  var NAMES = { petrol: 'petrol', diesel: 'diesel' };
  var $ = function (id) { return document.getElementById(id); };
  var state = { hide: [], fuel: 'petrol', mode: 'store', locating: 0, store: null, shown: null, kind: '', run: 0, checking: false, waiting: true, summaryNote: 'Checking prices', hiddenAt: 0, avg: null, avgBusy: false, mean: null };

  function load(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function ms(iso) { var t = iso ? Date.parse(iso) : NaN; return isNaN(t) ? 0 : t; }
  function money(p) { return p.toFixed(1) + 'p'; }
  function townKey(store) { return 'fu-town-v2:' + (store.here ? 'here' : store.place); }
  /* what this device last saw for a store; for 'closest to me' only if it was the same spot (about 100 m) */
  function lastSeen(store) {
    var d = load(townKey(store));
    return d && d.stations && d.place === store.place ? d : null;
  }

  /* "12:03 today", "21:47 yesterday", "09:05 Sat 17 Oct", UK time */
  function when(iso) {
    var t = ms(iso);
    if (!t) return '';
    var d = new Date(t), day = F.ukDate(d), hm = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/London' });
    if (day === F.ukDate(new Date())) return hm + ' today';
    if (day === F.ukDate(new Date(Date.now() - 864e5))) return hm + ' yesterday';
    return hm + ' ' + d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Europe/London' });
  }
  /* a forecourt's report date (YYYY-MM-DD) -> {text, days} */
  function reported(date) {
    if (!date) return null;
    var days = Math.round((Date.parse(F.ukDate(new Date()) + 'T12:00:00Z') - Date.parse(date + 'T12:00:00Z')) / 864e5);
    var text = days <= 0 ? 'today' : days === 1 ? 'yesterday' : new Date(date + 'T12:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
    return { text: text, days: days };
  }

  /* ---------- reading the prices ---------- */

  function getJSON(url) {
    return fetch(url + '?t=' + Date.now(), { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  /* Leighton Buzzard's GitHub backup: the site's copy or raw.githubusercontent.com's, whichever was checked later */
  function loadBackup() {
    return Promise.all([getJSON(BACKUP.site), getJSON(BACKUP.raw)]).then(function (a) {
      var ok = a.filter(function (d) { return d && d.place === BACKUP.place && d.stations && Object.keys(d.stations).length; });
      ok.sort(function (x, y) { return ms(y.checked) - ms(x.checked); });
      return ok[0] || null;
    });
  }

  /* one fuel for a place, through jina -> parse() result, or throws with the reason */
  function readFuel(place, fuel) {
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 45000);
    return fetch(JINA + F.mapURL(place, fuel), { headers: { Accept: 'text/plain', 'X-Timeout': '20', 'X-Cache-Tolerance': '300' }, signal: ctl ? ctl.signal : undefined })
      .then(function (r) {
        if (!r.ok) throw new Error(r.status === 429 ? 'too many checks in a minute, try again shortly' : 'HTTP ' + r.status);
        return r.text();
      })
      .then(function (text) {
        var res = F.parse(text);
        var bad = F.ok(res);
        if (bad) throw new Error(bad);
        return res;
      })
      .catch(function (e) { throw new Error(e && e.name === 'AbortError' ? 'no answer after 45 seconds' : (e && e.message) || 'no connection'); })
      .finally(function () { clearTimeout(timer); });
  }

  /* the UK weekly average pump prices (same for every store): read once per page open, and again on Check again only
     if the saved copy is over 6 hours old. Never delays the forecourts; if it fails the strip just stays hidden. */
  function readAverage() {
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 45000);
    return fetch(JINA + F.AVERAGE_URL, { headers: { Accept: 'text/plain', 'X-Timeout': '20', 'X-Cache-Tolerance': '300' }, signal: ctl ? ctl.signal : undefined })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); })
      .then(function (text) { return F.parseAverage(text); })
      .finally(function () { clearTimeout(timer); });
  }
  function loadAverage(force) {
    if (state.avgBusy) return;
    if (!state.avg) { var kept = load('fu-avg-v1'); if (kept && kept.petrol && kept.diesel) { state.avg = kept; renderAvg(); } }
    if (state.avg && !force && Date.now() - ms(state.avg.read) < 6 * 3600000) return;
    state.avgBusy = true;
    readAverage().then(function (a) {
      if (!a) return;
      a.read = new Date().toISOString();
      state.avg = a;
      save('fu-avg-v1', a);
      renderAvg();
    }).catch(function () { /* leave the strip as it was (or hidden) */ })
      .finally(function () { state.avgBusy = false; });
  }
  /* "Your area averages 172.3p, 2.1p below the UK average of 174.6p" for the fuel picked */
  function renderAvg() {
    var el = $('avg'), a = state.avg, f = state.fuel, m = state.mean && state.mean[f];
    if (!a || !a[f] || m == null) { el.hidden = true; return; }
    var diff = Math.round((m - a[f]) * 100) / 100, cls = Math.abs(diff) <= 0.05 ? 'level' : diff < 0 ? 'below' : 'above';
    var day = a.date ? new Date(a.date + 'T12:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }) : '';
    el.className = 'fu-avg is-' + cls;
    el.innerHTML = 'Your area averages <b>' + money(m) + '</b>, ' +
      (cls === 'level' ? '<b>level with</b>' : '<b>' + Math.abs(diff).toFixed(1) + 'p ' + (cls === 'below' ? 'below' : 'above') + '</b>') +
      ' the UK average of ' + money(a[f]) +
      '<small>UK average ' + money(a[f]) + (day ? ', week of ' + esc(day) : '') + ' (government weekly figure, not live)</small>';
    el.hidden = false;
  }

  /* a loading bar: not a real measure, it eases towards 92% while the prices load, then fills and fades out */
  var barTimer = 0;
  function barStart() {
    var bar = $('bar'), fill = $('barFill');
    clearTimeout(barTimer);
    bar.hidden = false;
    bar.classList.remove('is-out');
    fill.style.transition = 'none';
    fill.style.width = '0%';
    void fill.offsetWidth; // let the reset land before it starts moving
    fill.style.transition = 'width 12s cubic-bezier(.08,.6,.2,1)';
    fill.style.width = '92%';
  }
  function barDone() {
    var bar = $('bar'), fill = $('barFill');
    fill.style.transition = 'width .25s ease-out';
    fill.style.width = '100%';
    clearTimeout(barTimer);
    barTimer = setTimeout(function () {
      bar.classList.add('is-out');
      barTimer = setTimeout(function () { bar.hidden = true; }, 500);
    }, 300);
  }

  function refresh() {
    var store = state.store;
    if (!store) return;
    var run = ++state.run, place = store.place, mine = function () { return run === state.run; };
    state.checking = true;
    if (!state.shown) {
      state.waiting = true;
      state.summaryNote = 'Checking prices';
      sendFuelSummary();
    }
    barStart();
    $('again').disabled = true;
    $('error').hidden = true;
    setStatus(state.shown ? 'Checking for newer prices' : 'Getting the latest prices', true);
    if (!mileage) loadAverage(false);
    var device = lastSeen(store);
    var backup = place === BACKUP.place ? loadBackup() : Promise.resolve(null);
    backup.then(function (gh) {
      if (!mine()) return;
      // what to merge the fresh prices into: whichever of GitHub's and this device's copy is newer
      var base = gh && (!device || ms(gh.checked) > ms(device.checked)) ? gh : device;
      if (gh && base === gh && state.kind !== 'live') show(gh, 'backup', true);
      return Promise.all([readFuel(place, 'petrol'), readFuel(place, 'diesel')]).then(function (two) {
        if (!mine()) return;
        var synced = [two[0].synced, two[1].synced].filter(Boolean).sort().pop() || null;
        var data = F.merge(base, F.combine(two[0], two[1]), synced, new Date().toISOString(), place).data;
        save(townKey(store), data);
        show(data, 'live');
      }, function (err) {
        if (!mine()) return;
        var fall = base || state.shown;
        if (fall) show(fall, fall === gh ? 'fallback' : 'stale', false, err.message);
        else {
          setStatus('', false);
          state.summaryNote = 'Prices unavailable';
          $('view').hidden = true;
          $('error').hidden = false;
          $('error').textContent = "Couldn't get the prices just now (" + err.message + '). Try Check again in a minute.';
        }
      });
    }).finally(function () {
      if (!mine()) return;
      state.checking = false;
      state.waiting = false;
      sendFuelSummary();
      barDone();
      $('again').disabled = false;
    });
  }

  /* ---------- showing them ---------- */

  function renderStatusText() {
    $('statusText').textContent = compact ? state.statusShort : state.statusFull;
  }

  function setStatus(text, busy, shortText) {
    state.statusFull = text;
    state.statusShort = shortText == null ? text : shortText;
    renderStatusText();
    $('status').hidden = !text;
    $('status').classList.toggle('is-busy', !!busy);
    $('status').classList.toggle('is-live', !busy && state.kind === 'live');
  }

  function sendFuelSummary() {
    if (mileage) {
      var local = state.shown;
      function lowest(f) {
        var matches = local && Object.values(local.stations).filter(function (s) {
          var age = s[f] && reported(s[f].date);
          return s[f] && Number.isFinite(s[f].p) && age && Number.isFinite(age.days) &&
            age.days <= 7 && age.days >= 0 && !state.hide.some(function(rule) {return F.isHidden(s, rule);});
        }).sort(function(a,b){return a[f].p-b[f].p || (a.miles||0)-(b.miles||0);});
        var top = matches && matches[0];
        return top ? {price:top[f].p, station:top.brand + ' · ' + firstBit(top.address),
          date:top[f].date, cached:state.kind !== 'live'} : null;
      }
      window.parent.postMessage({type:'toolbox-mileage-fuel', area:BACKUP.place, petrol:lowest('petrol'),
        diesel:lowest('diesel'), loading:state.waiting || state.checking}, location.origin);
      return;
    }
    if (!embedded) return;
    var data = state.shown;
    var top = data && Object.values(data.stations).filter(function(s) {
      return s.petrol && Number.isFinite(s.petrol.p) && !state.hide.some(function(rule) {return F.isHidden(s, rule);});
    }).sort(function(a,b){return a.petrol.p-b.petrol.p || (a.miles||0)-(b.miles||0);})[0];
    var age = top ? reported(top.petrol.date) : null;
    var note = !top ? (data && !state.waiting ? 'No petrol price reported' : state.summaryNote) :
      age && age.days > STALE_DAYS ? 'Price reported ' + age.text :
      state.kind !== 'live' ? 'Last checked ' + (when(data.checked) || 'time unknown') : '';
    window.parent.postMessage({type:'toolbox-fuel-summary',price:top ? top.petrol.p : null,
      station:top ? top.brand + ' · ' + firstBit(top.address) : '',note:note,loading:!top && state.waiting,directions:top ? maps(top) : ''},location.origin);
  }

  function show(data, kind, busy, why) {
    state.shown = data;
    state.kind = kind;
    var syn = when(data.synced), chk = when(data.checked);
    var text = {
      live: 'Live' + (syn ? ', site updated ' + syn : ''),
      backup: 'GitHub backup from ' + chk,
      fallback: "Couldn't check live just now (" + why + "), so these are from GitHub's backup at " + chk,
      stale: "Couldn't check just now (" + why + '). Showing what this phone saw at ' + chk,
      cached: 'Last seen at ' + chk
    }[kind];
    var compactText = kind === 'live' ? 'Latest check' : (kind === 'backup' || kind === 'fallback' ? 'Backup: ' : 'Last seen: ') + (chk || 'time unavailable');
    setStatus(busy ? text + '. Checking for newer prices' : text, busy, compactText);
    render();
  }

  function render() {
    var data = state.shown;
    sendFuelSummary();
    if (!data) { state.mean = null; renderAvg(); return; }
    var f = compact ? 'petrol' : state.fuel, every = Object.keys(data.stations).map(function (k) { var s = data.stations[k]; s.key = k; return s; });
    var held = [], all = every.filter(function (s) {
      var rule = state.hide.filter(function (r) { return F.isHidden(s, r); })[0];
      if (rule) held.push(rule);
      return !rule;
    });
    $('held').hidden = !held.length;
    $('held').innerHTML = held.map(function (r) { return esc(r.name) + ' (' + esc((r.reason || 'hidden').toLowerCase()) + ')'; }).join(', ') + ' hidden until it reports a new price.';
    var priced = all.filter(function (s) { return s[f] && s[f].p != null; })
      .sort(function (a, b) { return a[f].p - b[f].p || (a.miles || 0) - (b.miles || 0); });
    var none = all.filter(function (s) { return !s[f] || s[f].p == null; });
    $('view').hidden = false;
    state.mean = state.mean || {};
    state.mean[f] = priced.length ? priced.reduce(function (t, s) { return t + s[f].p; }, 0) / priced.length : null;
    renderAvg();
    $('compact-empty').hidden = !compact || !!priced.length;
    if (!priced.length) {
      $('best').hidden = true;
      $('list').innerHTML = '<li class="fu-none">No ' + NAMES[f] + ' prices reported around here right now.</li>';
      return;
    }
    var min = priced[0][f].p, max = priced[priced.length - 1][f].p;
    var top = priced[0], rep = reported(top[f].date);

    // the big card is number 1; the list under it carries on from 2
    var best = $('best');
    best.hidden = false;
    best.href = maps(top);
    best.innerHTML = '<span class="fu-best-top"><span class="fu-best-r">1</span><span class="fu-best-k">Cheapest ' + NAMES[f] + '</span></span>' +
      '<span class="fu-best-p">' + min.toFixed(1) + '<small>p</small></span>' +
      '<span class="fu-best-n">' + esc(top.brand) + ' <em>' + esc(firstBit(top.address)) + '</em></span>' +
      '<span class="fu-best-m">' + (top.miles != null ? top.miles + ' mi' : '') +
      (rep && rep.days <= STALE_DAYS ? (top.miles != null ? ' · ' : '') + 'reported ' + esc(rep.text) : '') + '</span>' +
      '<span class="fu-best-s">' + (max > min
        ? (max - min).toFixed(1) + 'p a litre less than the dearest: £' + ((max - min) * LITRES / 100).toFixed(2) + ' on a ' + LITRES + ' litre fill'
        : 'Every forecourt is the same price') + '</span>' +
      (rep && rep.days > STALE_DAYS ? '<span class="fu-best-w">Last reported ' + esc(rep.text) + ', so it may have changed</span>' : '') +
      '<span class="fu-best-go">Directions<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg></span>';

    $('list').innerHTML = priced.slice(1).map(function (s, i) {
      var gap = s[f].p - min, r = reported(s[f].date);
      return '<li><a class="fu-row' + (gap === 0 ? ' is-best' : '') + '" href="' + maps(s) + '" target="_blank" rel="noopener">' +
        '<span class="fu-rank">' + (i + 2) + '</span>' +
        '<span class="fu-who"><b>' + esc(s.brand) + '</b><span>' + esc(s.address) + '</span>' +
        '<span class="fu-meta">' + (s.miles != null ? s.miles + ' mi' : '') +
        (r ? ' · <i class="' + (r.days > STALE_DAYS ? 'is-old' : '') + '">' + (r.days > STALE_DAYS ? 'price from ' : 'reported ') + esc(r.text) + '</i>' : '') + '</span>' +
        '</span>' +
        '<span class="fu-price"><b>' + money(s[f].p) + '</b><span>' + (gap === 0 ? 'Same price' : '+' + gap.toFixed(1) + 'p') + '</span></span>' +
        '</a></li>';
    }).join('') + none.map(function (s) {
      return '<li><a class="fu-row is-none" href="' + maps(s) + '" target="_blank" rel="noopener"><span class="fu-rank">&ndash;</span>' +
        '<span class="fu-who"><b>' + esc(s.brand) + '</b><span>' + esc(s.address) + '</span></span>' +
        '<span class="fu-price"><span>No ' + NAMES[f] + ' price</span></span></a></li>';
    }).join('');
  }

  function firstBit(a) { return String(a || '').split(',')[0]; }
  function maps(s) { return 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(s.brand + ', ' + (s.raw || s.address)); }

  /* ---------- picking ---------- */

  function pickFuel(fuel) {
    state.fuel = NAMES[fuel] ? fuel : 'petrol';
    save('fu-fuel-v1', state.fuel);
    document.body.dataset.fuel = state.fuel;
    Array.prototype.forEach.call(document.querySelectorAll('.fu-switch button'), function (b) {
      b.setAttribute('aria-selected', String(b.dataset.fuel === state.fuel));
    });
    render();
  }

  function setMode(mode) {
    state.mode = mode;
    save('fu-mode-v1', mode);
    $('here').classList.toggle('is-on', mode === 'here');
    $('here').setAttribute('aria-pressed', String(mode === 'here'));
    $('storeBox').classList.toggle('is-off', mode === 'here');
    if (mode === 'here') $('store').value = '';
    $('hereSub').textContent = mode === 'here' ? 'Showing forecourts around where you are' : "Uses your phone's location";
  }

  /* point the page at a store, or at the spot the phone is in (store.here) */
  function use(store) {
    var samePlace = state.store && state.store.place === store.place && !!state.store.here === !!store.here;
    state.store = store;
    $('town').textContent = store.town;
    $('sub').textContent = store.here ? 'Forecourts within ' + F.RADIUS + ' miles of where you are, cheapest first.'
      : 'Forecourts within ' + F.RADIUS + ' miles of ' + store.place.split(',')[0] + ', cheapest first.';
    document.title = 'Fuel near ' + store.town;
    if (samePlace) { refresh(); return; }
    state.shown = null;
    state.mean = null;
    renderAvg();
    state.kind = '';
    state.waiting = true;
    state.summaryNote = 'Checking prices';
    sendFuelSummary();
    $('view').hidden = true;
    $('error').hidden = true;
    var cached = lastSeen(store);
    if (cached) show(cached, 'cached', true);
    refresh();
  }

  function pickStore(name) {
    var store = F.STORES.filter(function (s) { return s.name === name; })[0];
    if (!store) return;
    state.locating++;
    $('here').disabled = false;
    $('hereMsg').hidden = true;
    setMode('store');
    save('fu-store-v1', store.name);
    $('store').value = store.name;
    var same = state.store && !state.store.here && state.store.place === store.place;
    if (same) { state.store = store; return; }
    use(store);
  }

  var HERE_WHY = {
    1: "Location is blocked for this page. Allow it in your browser's site settings, or pick a store.",
    2: "Couldn't work out where you are. Try again outside, or pick a store.",
    3: "Took too long to find where you are. Try again, or pick a store."
  };

  // Never show a previous station while determining a new area. Invalidate its
  // in-flight price request too, in case it finishes after the user picks Near me.
  function clearArea(note, busy) {
    state.run++;
    state.checking = false;
    state.store = null;
    state.shown = null;
    state.mean = null;
    state.kind = '';
    state.waiting = busy;
    state.summaryNote = note;
    $('view').hidden = true;
    $('error').hidden = true;
    $('again').disabled = busy;
    $('town').textContent = 'you';
    $('sub').textContent = 'Use your current location or pick a store.';
    document.title = 'Fuel prices';
    renderAvg();
    setStatus(note, busy);
    if (busy) barStart();
    else if (!$('bar').hidden) barDone();
    sendFuelSummary();
  }

  function pickHere() {
    var msg = $('hereMsg'), token = ++state.locating;
    setMode('here');
    clearArea('Finding your location', true);
    msg.hidden = true;
    $('here').disabled = true;
    $('hereSub').textContent = 'Finding where you are';
    function failed(err) {
      if (token !== state.locating) return;
      $('here').disabled = false;
      $('hereSub').textContent = 'Tap to try again';
      state.waiting = false;
      state.summaryNote = 'Location unavailable. Open tracker to choose an area.';
      $('again').disabled = false;
      setStatus('', false);
      barDone();
      msg.textContent = HERE_WHY[err && err.code] || HERE_WHY[2];
      msg.hidden = false;
      sendFuelSummary();
    }
    if (!navigator.geolocation) { failed({code:1}); return; }
    navigator.geolocation.getCurrentPosition(function (pos) {
      if (token !== state.locating) return;
      $('here').disabled = false;
      var place = pos.coords.latitude.toFixed(3) + ',' + pos.coords.longitude.toFixed(3);
      setMode('here');
      use({ name: 'Near me', town: 'you', place: place, here: true });
    }, failed, { enableHighAccuracy: false, timeout: 15000, maximumAge: 0 });
  }

  /* ---------- start ---------- */

  $('store').innerHTML = '<option value="" disabled hidden>Pick a store</option>' + F.STORES.map(function (s) { return '<option value="' + esc(s.name) + '">' + esc(s.name) + '</option>'; }).join('');
  $('store').addEventListener('change', function () { pickStore(this.value); });
  $('here').addEventListener('click', pickHere);
  Array.prototype.forEach.call(document.querySelectorAll('.fu-switch button'), function (b) {
    b.addEventListener('click', function () { pickFuel(b.dataset.fuel); });
  });
  $('again').addEventListener('click', function () { if (state.mode === 'here') pickHere(); else refresh(); });
  // back on the page after a while (a phone tab left open): check again by itself
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) state.hiddenAt = Date.now();
    else if (state.hiddenAt && Date.now() - state.hiddenAt > 10 * 60000 && !state.checking) { if (state.mode === 'here') pickHere(); else refresh(); }
  });

  // forecourts left out of the lists (closed, say) until they report a new price; the same list for every store
  getJSON('fuel/data/hidden.json').then(function (d) {
    if (d && d.stations && d.stations.length) { state.hide = d.stations; render(); }
  });

  if (!mileage) pickFuel(load('fu-fuel-v1') || 'petrol');
  function startForUser(code) {
    if (mileage) {
      var base = F.STORES.find(function (s) { return s.code === 'FA2'; });
      if (base && code) use(base);
      return;
    }
    var preference = load('fu-mode-v1');
    var remembered = load('fu-store-v1');
    var chosen = load('fu-store-v1-chosen') && F.STORES.some(function (s) {return s.name === remembered;});
    if (preference === 'here') { pickHere(); return; }
    if (chosen) { pickStore(remembered); return; }
    var signedIn = F.STORES.filter(function (s) { return s.code === code; })[0];
    if (signedIn || code !== 'STEPHEN') {
      var fallback = signedIn ? signedIn.name : (remembered || 'Leighton Buzzard (FA2)');
      pickStore(F.STORES.some(function (s) {return s.name === fallback;}) ? fallback : F.STORES[0].name);
      return;
    }
    // A fresh Personal Home can silently use an existing location permission.
    // Otherwise require an explicit choice; don't guess a default town.
    var token = ++state.locating;
    function choose() {
      if (state.locating !== token) return;
      state.mode = 'choose';
      clearArea('Choose a fuel area', false);
      $('store').value = '';
      $('again').disabled = true;
    }
    if (!navigator.geolocation || !navigator.permissions) { choose(); return; }
    clearArea('Checking location settings', true);
    navigator.permissions.query({name:'geolocation'}).then(function (permission) {
      if (state.locating !== token) return;
      if (permission.state === 'granted') pickHere();
      else choose();
    }).catch(choose);
  }

  var me = '';
  try { me = (localStorage.getItem('toolbox.signedIn.area20') || '').toUpperCase(); } catch (e) { /* private mode */ }
  if (me) startForUser(me);
  window.addEventListener('toolbox:login', function (e) {
    try { startForUser((localStorage.getItem('toolbox.signedIn.area20') || (e.detail && e.detail.user) || '').toUpperCase()); } catch (err) { /* storage unavailable */ }
  });
  $('store').addEventListener('change', function () { save('fu-store-v1-chosen', true); });
})();
