/* Postcode Finder: which branch serves a postcode, from the 2024 branch coverage maps (data/coverage.json).
   The parts with no screen, shared with .github/tests/postcode-finder.test.mjs.
   window.BranchFinder in the page (other tools can use it too), module.exports in the tests.

   coverage.json keeps the maps as they are on the wall: one map per branch, each colour on it an "area" with
   the branches its legend names and the postcode districts in that colour. A district can be on several maps
   (Hayes's map and Reading's both colour SL6, for example): build() joins them up, so a district is served by
   every branch any map names for it. */
(function (root) {
  'use strict';

  var FULL = /^([A-Z]{1,2}[0-9][A-Z0-9]?)\s*([0-9][A-Z]{2})$/;   // MK40 1AB, mk401ab
  var OUT = /^[A-Z]{1,2}[0-9][A-Z0-9]?$/;                         // MK40, SW1A, E1W
  var PART = /^([A-Z]{1,2}[0-9][A-Z0-9]?)\s*[0-9][A-Z]?$/;       // MK40 1, MK40 1A: still typing

  function clean(text) { return String(text == null ? '' : text).toUpperCase().replace(/[^A-Z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim(); }

  // What was typed: a full postcode, a district, a postcode area (letters only) or a branch name.
  function parse(text, cov) {
    var t = clean(text), m;
    if (!t) return { kind: 'empty' };
    if ((m = FULL.exec(t))) return { kind: 'postcode', district: m[1], postcode: m[1] + ' ' + m[2] };
    var squash = t.replace(/ /g, '');
    if ((m = FULL.exec(squash))) return { kind: 'postcode', district: m[1], postcode: m[1] + ' ' + m[2] };
    if (OUT.test(t)) return { kind: 'district', district: t };
    if ((m = PART.exec(t))) return { kind: 'district', district: m[1] };
    if (/^[A-Z]{1,2}$/.test(t)) return { kind: 'area', area: t };
    if (cov) {
      var b = findBranch(t, cov);
      if (b) return { kind: 'branch', branch: b };
    }
    return { kind: 'unknown', text: t };
  }

  function findBranch(t, cov) {
    var names = Object.keys(cov.branches), low = t.toLowerCase();
    var exact = names.filter(function (n) { return n.toLowerCase() === low; })[0];
    if (exact) return exact;
    if (low === 'mk') return 'Milton Keynes';
    var starts = names.filter(function (n) { return n.toLowerCase().indexOf(low) === 0; });
    return starts.length ? starts[0] : null;
  }

  // the letters at the front of a district (NN12 -> NN, E1W -> E)
  function areaOf(d) { return (/^[A-Z]+/.exec(d) || [''])[0]; }
  function sortKey(d) { var m = /^([A-Z]+)([0-9]+)(.*)$/.exec(d) || [d, d, 0, '']; return [m[1], +m[2], m[3]]; }
  function byDistrict(a, b) {
    var x = sortKey(a), y = sortKey(b);
    return x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : x[1] - y[1] || (x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0);
  }

  // district -> { branches (its own colour on a map first, then the most maps, then branches with a map of their
  // own, then names that aren't guesses), areas: [{ map, label, guess }], guess: names that are best guesses }
  function build(cov) {
    var idx = {};
    cov.maps.forEach(function (mp) {
      mp.areas.forEach(function (a) {
        a.districts.forEach(function (d) {
          var e = idx[d] || (idx[d] = { district: d, count: {}, solo: {}, areas: [], guess: {} });
          e.areas.push({ map: mp.map, label: a.label, branches: a.branches, guess: a.guess || [] });
          a.branches.forEach(function (b) {
            e.count[b] = (e.count[b] || 0) + 1;
            if (a.branches.length === 1) e.solo[b] = 1;
          });
          (a.guess || []).forEach(function (g) { e.guess[g] = 1; });
        });
      });
    });
    Object.keys(idx).forEach(function (d) {
      var e = idx[d];
      // A guessed name is only a guess while no map names it for sure.
      e.areas.forEach(function (a) { a.branches.forEach(function (b) { if (a.guess.indexOf(b) < 0) delete e.guess[b]; }); });
      var own = function (b) { return cov.branches[b] && !cov.branches[b].noMap ? 1 : 0; };
      var sure = function (b) { return e.guess[b] ? 0 : 1; };
      e.branches = Object.keys(e.count).sort(function (a, b) {
        return (e.solo[b] || 0) - (e.solo[a] || 0) || e.count[b] - e.count[a] || own(b) - own(a) || sure(b) - sure(a) || (a < b ? -1 : 1);
      });
      e.guess = Object.keys(e.guess);
      delete e.count; delete e.solo;
    });
    return idx;
  }

  // The district to look up for what was typed: SW1A 1AA is on the maps as SW1A. Districts that end in a
  // letter and aren't on the maps (W1D, EC2A) fall back to their number (W1), which isn't on them either.
  function entry(idx, district) {
    if (idx[district]) return idx[district];
    var base = /^([A-Z]{1,2}[0-9]+)[A-Z]$/.exec(district);
    return base && idx[base[1]] ? idx[base[1]] : null;
  }

  function miles(a, b) {
    var R = 3958.8, rad = Math.PI / 180;
    var dLat = (b.lat - a.lat) * rad, dLng = (b.lng - a.lng) * rad;
    var h = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) * Math.sin(dLng / 2);
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
  }

  // The branches for a district, closest first when we know where the postcode is (detailedfoil, 11 Dec 2026:
  // "the closest one is the one that should be prioritised, but show both"). Without a place, the order
  // build() gave: a branch whose map gives it the district on its own, then the one most maps name.
  function rank(cov, e, where) {
    return e.branches.map(function (name, i) {
      var b = cov.branches[name] || {}, r = { name: name, colour: b.colour || '#888', guess: e.guess.indexOf(name) >= 0, order: i };
      if (where && b.lat != null) r.miles = miles(where, b);
      return r;
    }).sort(function (a, b) {
      if (a.miles != null && b.miles != null) return a.miles - b.miles;
      if (a.miles != null) return -1;
      if (b.miles != null) return 1;
      return a.order - b.order;
    });
  }

  // Everything one search needs. where = { lat, lng } of the postcode, when known.
  function lookup(cov, idx, text, where) {
    var q = parse(text, cov);
    if (q.kind === 'postcode' || q.kind === 'district') {
      var e = entry(idx, q.district);
      // Not on any map: the nearest branch is a guess, "Unverified" (detailedfoil, 12 Dec 2026: the maps' districts
      // say verified, "the ones you are guessing based on the most local branch say unverified").
      if (!e) return { kind: 'guess', verified: false, query: q, district: q.district, nearest: where ? nearest(cov, where) : null };
      return { kind: 'found', verified: true, query: q, district: e.district, branches: rank(cov, e, where), areas: e.areas, shared: e.branches.length > 1 };
    }
    if (q.kind === 'area') {
      var list = Object.keys(idx).filter(function (d) { return areaOf(d) === q.area; }).sort(byDistrict);
      return { kind: 'area', query: q, area: q.area, districts: list.map(function (d) { return { district: d, branches: idx[d].branches }; }) };
    }
    if (q.kind === 'branch') return { kind: 'branch', query: q, branch: q.branch, districts: districtsFor(idx, q.branch) };
    return { kind: q.kind, query: q };
  }

  // Every district a branch serves, split into "only this branch" and "shared", in postcode order.
  function districtsFor(idx, name) {
    var only = [], shared = [];
    Object.keys(idx).sort(byDistrict).forEach(function (d) {
      var bs = idx[d].branches;
      if (bs.indexOf(name) < 0) return;
      (bs.length === 1 ? only : shared).push({ district: d, others: bs.filter(function (b) { return b !== name; }) });
    });
    return { only: only, shared: shared };
  }

  // every branch with a place, closest first (for a postcode on none of the maps): the first is the guess,
  // the next two are shown as other branches nearby
  function nearest(cov, where) {
    return Object.keys(cov.branches).filter(function (n) { return cov.branches[n].lat != null; })
      .map(function (n) { return { name: n, miles: miles(where, cov.branches[n]) }; })
      .sort(function (a, b) { return a.miles - b.miles || (a.name < b.name ? -1 : 1); }).slice(0, 3);
  }

  var api = { parse: parse, build: build, entry: entry, rank: rank, lookup: lookup, districtsFor: districtsFor, nearest: nearest, miles: miles, areaOf: areaOf, byDistrict: byDistrict };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.BranchFinder = api;
})(this);
