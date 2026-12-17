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
 *  makeRound(world, stats, n)   -> the areas for a game: n of them, ones you got wrong or haven't had come up more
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

  // n areas for a game, none twice. stats: {LU: {seen, right, last: true/false}}; misses and new ones are likelier
  function makeRound(world, stats, n, rand) {
    rand = rand || Math.random;
    stats = stats || {};
    var pool = world.areas.map(function (a) {
      var s = stats[a.c], w = !s || !s.seen ? 2 : s.last === false ? 4 : 1;
      return { c: a.c, w: w };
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
    whereWords: whereWords, judge: judge, makeRound: makeRound, byCode: byCode, name: name, km: km };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.PostcodeGame = api;
})(this);
