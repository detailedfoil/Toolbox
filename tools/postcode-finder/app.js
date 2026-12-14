/* Postcode Finder page. Type a postcode, a district (SL6), a postcode area (SL) or a branch name (Hayes).
   The coverage is data/coverage.json, the logic finder.js. To put shared areas closest branch first, a
   postcode or district is looked up on postcodes.io (free, no key, UK only): just the postcode goes, nothing
   else. With no signal the page still works, only without "closest" and the miles. */
(function () {
  'use strict';
  var F = window.BranchFinder;
  var $ = function (id) { return document.getElementById(id); };
  var input = $('q'), out = $('out'), chips = $('chips');
  var cov = null, idx = null, places = {}, seq = 0;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function dot(colour) { return '<span class="dot" style="background:' + esc(colour) + '"></span>'; }
  function colourOf(name) { return (cov.branches[name] || {}).colour || '#888'; }
  // "Milton Keynes 1234": the branch's site number when coverage.json has one (detailedfoil, 11 Dec 2026)
  function code(name) { var c = (cov.branches[name] || {}).code; return c ? ' <span class="code">' + esc(c) + '</span>' : ''; }
  // Verified = on the 2024 coverage maps; Unverified = the nearest branch, a guess (detailedfoil, 12 Dec 2026)
  function tag(ok) { return ok ? '<span class="tag ok">Verified</span>' : '<span class="tag no">Unverified</span>'; }
  function about(m) { return m < 1 ? 'under a mile' : 'about ' + Math.round(m) + (Math.round(m) === 1 ? ' mile' : ' miles'); }

  // Where a postcode or district is, from postcodes.io. Remembered for the visit.
  function locate(q) {
    var key = q.postcode || q.district;
    if (places[key] !== undefined) return Promise.resolve(places[key]);
    function get(path) {
      return fetch('https://api.postcodes.io/' + path).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { return j && j.result && j.result.latitude != null ? { lat: j.result.latitude, lng: j.result.longitude } : null; });
    }
    var first = q.postcode ? get('postcodes/' + encodeURIComponent(q.postcode)) : Promise.resolve(null);
    return first.then(function (p) { return p || get('outcodes/' + encodeURIComponent(q.district)); })
      .then(function (p) { places[key] = p; return p; }, function () { return null; });
  }

  function search(push) {
    var text = input.value, my = ++seq;
    if (push !== false) history.replaceState(null, '', text.trim() ? '#q=' + encodeURIComponent(text.trim()) : location.pathname + location.search);
    var res = F.lookup(cov, idx, text);
    draw(res, false);
    var q = res.query;
    if ((res.kind === 'found' && res.shared) || res.kind === 'guess') {
      locate(q).then(function (where) {
        if (my !== seq) return;                       // they've typed something else since
        draw(F.lookup(cov, idx, text, where), true, !where);
      });
    }
  }

  function draw(res, located, failed) {
    chips.querySelectorAll('.chip').forEach(function (c) { c.classList.toggle('on', res.kind === 'branch' && c.dataset.b === res.branch); });
    if (res.kind === 'empty') { out.innerHTML = ''; return; }
    if (res.kind === 'found') return found(res, located, failed);
    if (res.kind === 'guess') return guess(res, located, failed);
    if (res.kind === 'area') return area(res);
    if (res.kind === 'branch') return branch(res);
    out.innerHTML = '<div class="panel msg"><p>That doesn’t look like a postcode or a branch name. Try something like <b>SL6 1AB</b>, <b>SL6</b> or <b>Hayes</b>.</p></div>';
  }

  function found(res, located, failed) {
    var bs = res.branches, shared = bs.length > 1, near = bs[0].miles != null;
    var h = '<div class="panel result">';
    h += '<p class="eyebrow">' + esc(res.query.postcode || res.district) + (res.query.postcode ? ' · district ' + esc(res.district) : '') + ' ' + tag(true) + '</p>';
    h += '<h2>' + (shared ? 'Shared by ' + bs.length + ' branches' : 'Served by ' + esc(bs[0].name) + code(bs[0].name)) + '</h2>';
    h += '<ol class="branches">';
    bs.forEach(function (b, i) {
      var first = i === 0 && shared && near;
      h += '<li class="br' + (first ? ' first' : '') + '">' + dot(b.colour) +
        '<span class="bn"><a href="#q=' + encodeURIComponent(b.name) + '">' + esc(b.name) + code(b.name) + '</a>' +
        (b.guess ? ' <span class="guess" title="' + esc(cov.guessNote) + '">best guess</span>' : '') +
        (first || b.miles != null ? '<span class="sub">' + (first ? '<span class="badge">Closest</span>' : '') +
          (b.miles != null ? '<span class="mi">' + about(b.miles) + '</span>' : '') + '</span>' : '') + '</span></li>';
    });
    h += '</ol>';
    if (shared && !located) h += '<p class="small muted">Finding the closest…</p>';
    else if (shared && failed) h += '<p class="small muted">Couldn’t check which is closest (no signal?). ' + (bs.length > 2 ? 'They all serve' : 'Both serve') + ' it.</p>';
    if (bs.some(function (b) { return b.guess; })) h += '<p class="small muted"><span class="guess">best guess</span> ' + esc(cov.guessNote) + '</p>';
    h += '<details class="maps"><summary>On the maps</summary><ul>' + res.areas.map(function (a) {
      return '<li>' + esc(a.map) + ' map: ' + dot(colourOf(a.branches[0])) + esc(a.label) + '</li>';
    }).join('') + '</ul></details>';
    h += '</div>';
    out.innerHTML = h;
  }

  function guess(res, located, failed) {
    var h = '<div class="panel result"><p class="eyebrow">' + esc(res.query.postcode || res.district) +
      (res.query.postcode ? ' · district ' + esc(res.district) : '') + ' ' + tag(false) + '</p>';
    if (res.nearest && res.nearest.length) {
      var n = res.nearest[0];
      h += '<h2>Nearest branch: ' + esc(n.name) + code(n.name) + '</h2>';
      h += '<ol class="branches"><li class="br">' + dot(colourOf(n.name)) + '<span class="bn"><a href="#q=' + encodeURIComponent(n.name) + '">' +
        esc(n.name) + code(n.name) + '</a><span class="sub"><span class="mi">' + about(n.miles) + '</span></span></span></li></ol>';
      h += '<p class="small muted">' + esc(res.district) + ' isn’t on the 2024 coverage maps, so this is just the closest branch in a straight line. Check before you promise anything.</p>';
      if (res.nearest.length > 1) h += '<p class="small muted">Also nearby: ' + res.nearest.slice(1).map(function (o) {
        return dot(colourOf(o.name)) + '<a href="#q=' + encodeURIComponent(o.name) + '">' + esc(o.name) + '</a>' + code(o.name) + ' (' + about(o.miles) + ')';
      }).join(', ') + '.</p>';
    } else {
      h += '<h2>' + esc(res.district) + ' isn’t on the maps</h2>';
      if (!located) h += '<p class="small muted">Finding the nearest branch…</p>';
      else h += '<p class="small muted">Couldn’t find where ' + esc(res.query.postcode || res.district) + ' is: check it’s a real postcode, or your signal.</p>';
    }
    out.innerHTML = h + '</div>';
  }

  function area(res) {
    if (!res.districts.length) { out.innerHTML = '<div class="panel msg"><h2>' + esc(res.area) + '</h2><p>No ' + esc(res.area) + ' districts are on the maps. Search a district or postcode to see its nearest branch (unverified).</p></div>'; return; }
    out.innerHTML = '<div class="panel result"><p class="eyebrow">Postcode area ' + tag(true) + '</p><h2>' + esc(res.area) + ' districts on the maps</h2>' +
      '<p class="small muted">Any other ' + esc(res.area) + ' district isn’t on the maps: search it to see its nearest branch (unverified).</p>' +
      '<ul class="dlist">' + res.districts.map(function (d) {
        return '<li><a href="#q=' + encodeURIComponent(d.district) + '">' + esc(d.district) + '</a> ' +
          d.branches.map(function (b) { return dot(colourOf(b)) + esc(b); }).join(' <span class="muted">/</span> ') + '</li>';
      }).join('') + '</ul></div>';
  }

  function grid(list, withOthers) {
    var groups = {};
    list.forEach(function (d) { var a = F.areaOf(d.district); (groups[a] = groups[a] || []).push(d); });
    return Object.keys(groups).sort().map(function (a) {
      return '<div class="grp"><span class="ga">' + esc(a) + '</span>' + groups[a].map(function (d) {
        return '<a class="dc" href="#q=' + encodeURIComponent(d.district) + '"' +
          (withOthers ? ' title="Also ' + esc(d.others.join(', ')) + '"' : '') + '>' + esc(d.district) +
          (withOthers ? d.others.map(function (o) { return dot(colourOf(o)); }).join('') : '') + '</a>';
      }).join('') + '</div>';
    }).join('');
  }

  function branch(res) {
    var d = res.districts, b = cov.branches[res.branch];
    var h = '<div class="panel result"><p class="eyebrow">' + dot(b.colour) + 'Branch</p><h2>' + esc(res.branch) + code(res.branch) + '</h2>';
    if (b.address || b.postcode) h += '<p class="small muted">' + esc(b.address || b.postcode) + '</p>';
    var none = !d.only.length && !d.shared.length;
    if (none) h += '<p>' + esc(res.branch) + ' has no coverage map here, so it has no ' + tag(true).replace('class="tag', 'class="tag inl') +
      ' districts. Postcodes near it show it as their nearest branch, ' + tag(false).replace('class="tag', 'class="tag inl') + '.</p>';
    else if (b.noMap) h += '<p class="small muted">' + esc(res.branch) + ' has no map of its own here: these are the districts other branches’ maps share with it.</p>';
    if (d.only.length) h += '<h3>Only ' + esc(res.branch) + ' (' + d.only.length + ')</h3>' + grid(d.only, false);
    if (d.shared.length) h += '<h3>Shared (' + d.shared.length + ')</h3><p class="small muted">The dots are the other branches.</p>' + grid(d.shared, true);
    out.innerHTML = h + '</div>';
  }

  function chipsHtml() {
    var mine = cov.maps.map(function (m) { return m.map; }).sort();
    var rest = Object.keys(cov.branches).filter(function (n) { return mine.indexOf(n) < 0; }).sort();
    function chip(n) { return '<a class="chip" data-b="' + esc(n) + '" href="#q=' + encodeURIComponent(n) + '">' + dot(colourOf(n)) + esc(n) + code(n) + '</a>'; }
    chips.innerHTML = mine.map(chip).join('') +
      '<p class="small muted chips-note">Other branches (no coverage map, so nearby postcodes are Unverified)</p>' + rest.map(chip).join('');
  }

  function fromHash() {
    var m = /[#&]q=([^&]*)/.exec(location.hash);
    var v = m ? decodeURIComponent(m[1]) : '';
    if (v !== input.value) input.value = v;
    search(false);
  }

  input.addEventListener('input', function () { search(); });
  $('clear').addEventListener('click', function () { input.value = ''; search(); input.focus(); });
  $('form').addEventListener('submit', function (e) { e.preventDefault(); input.blur(); });
  window.addEventListener('hashchange', function () { fromHash(); window.scrollTo(0, 0); });

  fetch('postcode-finder/data/coverage.json', { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (j) {
      cov = j; idx = F.build(j);
      $('count').textContent = Object.keys(idx).length + ' districts on ' + j.maps.length + ' maps';
      chipsHtml(); fromHash();
    })
    .catch(function (e) { out.innerHTML = '<div class="panel msg"><p>Couldn’t load the coverage list (' + esc(e.message) + '). Check your signal and reload.</p></div>'; });
})();
