/* Postcode Map: the game's rules and sums, with no page code, so the tests can run them too
 * (.github/tests/postcode-map.test.mjs). app.js draws the page.
 *
 * data/areas.json (made by .github/postcode-map/make-areas.mjs) holds Great Britain's postcode areas (LU, MK, ...; no BT)
 * as shapes in [lng, lat], and towns to say where a tap landed.
 *
 *  areaOf(code)                 -> the postcode area of a postcode or district ("LU7 3AB", "lu7", "LU" -> "LU")
 *  locate(world, lng, lat)      -> the area a point is in, or null (the sea, or abroad)
 *  distanceKm(area, lng, lat)   -> how far a point is from an area (0 inside it), and the nearest point of it
 *  nearestTown(world, lng, lat) -> [name, km]
 *  points(km)                   -> 1,000 inside the area, then less the further away (900 just outside, about 370 at 25 miles)
 *  makeRound(world, stats, n, rand, codes) -> the areas for a game: n of them, out of codes (all of them if left out);
 *                                  ones you got wrong or haven't mastered come up more
 *  RANK, STEPS                  -> the areas with the biggest places first, and how many the bar along the top can include
 *  chosen(level), batch(level)  -> the biggest `level` areas, and just the ones that step added
 *  record(stats, code, right)   -> notes an answer; mastered(stats, codes) counts the ones right twice running
 *  judge(world, target, lng, lat) -> everything the result screen says
 */
(function (root) {
  'use strict';

  var KM_LAT = 110.57, KM_LNG = 111.32;
  var MILE = 1.609344;

  function areaOf(text) {
    var m = String(text || '').toUpperCase().replace(/\s+/g, '').match(/^[A-Z]{1,2}/);
    return m ? m[0] : '';
  }

  function inRing(x, y, ring) {
    var inside = false;
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      var xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function inArea(area, lng, lat) {
    return area.s.some(function (poly) {
      return inRing(lng, lat, poly[0]) && !poly.slice(1).some(function (h) { return inRing(lng, lat, h); });
    });
  }
  function bbox(area) {
    if (area._b) return area._b;
    var b = [Infinity, Infinity, -Infinity, -Infinity];
    area.s.forEach(function (poly) { poly[0].forEach(function (p) {
      if (p[0] < b[0]) b[0] = p[0]; if (p[1] < b[1]) b[1] = p[1]; if (p[0] > b[2]) b[2] = p[0]; if (p[1] > b[3]) b[3] = p[1];
    }); });
    Object.defineProperty(area, '_b', { value: b, enumerable: false });
    return b;
  }

  function locate(world, lng, lat) {
    for (var i = 0; i < world.areas.length; i++) {
      var a = world.areas[i], b = bbox(a);
      if (lng < b[0] || lng > b[2] || lat < b[1] || lat > b[3]) continue;
      if (inArea(a, lng, lat)) return a;
    }
    return null;
  }

  // km from a point to the area's edge (0 inside), and the nearest point of the area as [lng, lat]
  function distanceKm(area, lng, lat) {
    if (inArea(area, lng, lat)) return { km: 0, at: [lng, lat] };
    var kx = Math.cos(lat * Math.PI / 180) * KM_LNG, best = Infinity, at = null;
    area.s.forEach(function (poly) { poly.forEach(function (ring) {
      for (var i = 0; i < ring.length - 1; i++) {
        var ax = (ring[i][0] - lng) * kx, ay = (ring[i][1] - lat) * KM_LAT;
        var bx = (ring[i + 1][0] - lng) * kx, by = (ring[i + 1][1] - lat) * KM_LAT;
        var dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
        var t = l ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l)) : 0;
        var px = ax + t * dx, py = ay + t * dy, d = Math.sqrt(px * px + py * py);
        if (d < best) { best = d; at = [lng + px / kx, lat + py / KM_LAT]; }
      }
    }); });
    return { km: best, at: at };
  }

  function km(lng1, lat1, lng2, lat2) {
    var kx = Math.cos((lat1 + lat2) / 2 * Math.PI / 180) * KM_LNG;
    return Math.hypot((lng2 - lng1) * kx, (lat2 - lat1) * KM_LAT);
  }

  function nearestTown(world, lng, lat) {
    var best = null, bd = Infinity;
    world.towns.forEach(function (t) {
      var d = km(lng, lat, t[1], t[2]);
      if (d < bd) { bd = d; best = t[0]; }
    });
    return [best, bd];
  }

  function points(dkm) {
    if (dkm <= 0) return 1000;
    return Math.round(900 * Math.exp(-dkm / 45));
  }

  function miles(dkm) {
    var m = dkm / MILE;
    if (m < 1) return 'under a mile';
    var r = m < 10 ? Math.round(m) : Math.round(m / 5) * 5;
    return r + (r === 1 ? ' mile' : ' miles');
  }

  function name(area) { return area.c + ' (' + area.n + ')'; }

  // where a point is, in words: "near Dunstable, in LU (Luton)"
  function whereWords(world, lng, lat) {
    var a = locate(world, lng, lat), t = nearestTown(world, lng, lat);
    var near = t[1] <= 8 ? 'near ' + t[0] : 'about ' + miles(t[1]) + ' from ' + t[0];
    if (!a) return { area: null, words: 'the sea (' + near + ')' };
    return { area: a, words: near + ', in ' + name(a) };
  }

  function judge(world, target, lng, lat) {
    var d = distanceKm(target, lng, lat), w = whereWords(world, lng, lat);
    return {
      target: target.c, right: d.km === 0, km: d.km, miles: d.km ? miles(d.km) : '', points: points(d.km),
      at: d.at, clicked: w.area ? w.area.c : null, where: w.words,
    };
  }

  // Biggest places first (detailedfoil, 22 Dec 2026), one line per step of the bar. Roughly the population of the town each
  // area is named after and what's built up round it (Wikipedia's list of UK urban areas), then by eye: inner London is kept together
  // (compass letters, best learnt as a set), and the outer London boroughs and the most rural areas come last.
  var BATCHES = [
    'B M LS G L NE S BS EH CF',
    'NG LE BN SO PO BH CV ST HU PL',
    'EC WC E SE SW W NW N DE SA',
    'BD AB NR MK LU RG TS SR NN PR',
    'SS WV NP ME SN IP OX PE CB DD',
    'YO GL EX SL WA FY CO LN DN TF',
    'BB WN BL HD OL SK TQ CM WR BA CH CT WF ML IV PH CR CA SY TR',
    'HX DY WS PA WD LA DL DH GU SG HP AL HG CW SP HR TA KY KA FK',
    'BR EN HA IG RM KT SM TW UB DA RH TN DT DG LL LD TD HS KW ZE',
  ].map(function (b) { return b.split(' '); });
  var RANK = [].concat.apply([], BATCHES);
  var STEPS = BATCHES.map(function (b, i) { return BATCHES.slice(0, i + 1).reduce(function (t, x) { return t + x.length; }, 0); });
  function chosen(level) { return RANK.slice(0, level); }
  function batch(level) { return BATCHES[STEPS.indexOf(level)] || []; }

  // stats: {LU: {seen, right, last: true/false, run: right answers in a row}}. Mastered = right twice running.
  var MASTER = 2;
  function runOf(s) {
    if (!s || !s.last) return 0;
    if (s.run != null) return s.run;
    return s.right === s.seen ? s.seen : 1;      // answers from before the run was kept
  }
  function isMastered(s) { return runOf(s) >= MASTER; }
  function mastered(stats, codes) { return codes.filter(function (c) { return isMastered(stats[c]); }).length; }
  function record(stats, code, right) {
    var s = stats[code] || { seen: 0, right: 0 }, run = runOf(s);
    s.seen++; if (right) s.right++;
    s.last = !!right; s.run = right ? run + 1 : 0;
    stats[code] = s;
    return s;
  }

  // n areas for a game, none twice; misses, new ones and ones not mastered yet are likelier
  function makeRound(world, stats, n, rand, codes) {
    rand = rand || Math.random;
    stats = stats || {};
    var pool = (codes || RANK).map(function (c) {
      var s = stats[c], w = !s || !s.seen ? 4 : s.last === false ? 5 : isMastered(s) ? 1 : 3;
      return { c: c, w: w };
    });
    var out = [];
    while (out.length < n && pool.length) {
      var total = pool.reduce(function (t, p) { return t + p.w; }, 0), r = rand() * total, i = 0;
      while (i < pool.length - 1 && (r -= pool[i].w) >= 0) i++;
      out.push(pool[i].c); pool.splice(i, 1);
    }
    return out;
  }

  function byCode(world, code) {
    for (var i = 0; i < world.areas.length; i++) if (world.areas[i].c === code) return world.areas[i];
    return null;
  }

  var api = { areaOf: areaOf, locate: locate, distanceKm: distanceKm, nearestTown: nearestTown, points: points, miles: miles,
    whereWords: whereWords, judge: judge, makeRound: makeRound, byCode: byCode, name: name, km: km,
    RANK: RANK, STEPS: STEPS, chosen: chosen, batch: batch, isMastered: isMastered, mastered: mastered, record: record };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.PostcodeGame = api;
})(this);
