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
 *  makeRound(world, stats, n, rand, codes, turn) -> the areas for a game: n of them, out of codes (all of them if left out);
 *                                  ones you missed, then ones ready to come round again, a few new ones, then the rest
 *  requeue(list, i, rand)       -> after a miss at i: puts it back in the game a few questions later
 *  RANK, STEPS                  -> the areas in the order to learn them (the 20 biggest, then outwards), and how many the bar along the top can include
 *  chosen(level), batch(level)  -> the first `level` areas, and just the ones that step added
 *  record(stats, code, right, how) -> notes an answer (how: {turn, retry, tapped}); mastered(stats, codes) counts the ones right
 *                                  twice running, due(stats, codes, turn) the ones ready to come round again
 *  placeName(area)              -> its name with no postcode letters in it
 *  hook(area)                   -> how the letters fit the name: {marks: [0, 2]} or {text: 'FY is for the Fylde...'}
 *  neighbours(world, area)      -> the areas that touch it; bearing(...) -> "north-west"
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

  // the name alone, for when postcodes are left out (the two central London ones only differ by their letters)
  var PLAIN = { EC: 'Central London (east side)', WC: 'Central London (west side)' };
  function placeName(area) { return PLAIN[area.c] || area.n; }
  function name(area) { return area.c + ' (' + area.n + ')'; }

  // where a point is, in words: "near Dunstable, in LU (Luton)"
  function whereWords(world, lng, lat) {
    var a = locate(world, lng, lat), t = nearestTown(world, lng, lat);
    var near = t[1] <= 8 ? 'near ' + t[0] : 'about ' + miles(t[1]) + ' from ' + t[0];
    if (!a) return { area: null, words: 'the sea (' + near + ')', plain: 'the sea (' + near + ')' };
    return { area: a, words: near + ', in ' + name(a), plain: near + (t[0] === a.n ? '' : ', in the ' + placeName(a) + ' area') };
  }

  function judge(world, target, lng, lat) {
    var d = distanceKm(target, lng, lat), w = whereWords(world, lng, lat);
    return {
      target: target.c, right: d.km === 0, km: d.km, miles: d.km ? miles(d.km) : '', points: points(d.km),
      at: d.at, clicked: w.area ? w.area.c : null, where: w.words, plain: w.plain,
    };
  }

  // One line per step of the bar. The first 20 are the biggest cities (detailedfoil, 22 Dec 2026) and stay as they are (23 Dec: "keep the
  // first 10 the same as i got them", then "actually keep the first 20"). After that each step grows outwards: the next biggest place that touches one already in
  // (23 Dec: "i find it easier to learn new places that are next to ones i already know"). Inner London is kept together as the
  // fourth step, reached through St Albans and Enfield; the islands come last. A test checks each place touches an earlier one.
  var BATCHES = [
    'B M LS G L NE S BS EH CF',
    'NG LE BN SO PO BH CV ST HU PL',
    'DE SA BD RG SR TS NN MK LU PR',
    'AL EN N NW W SW SE E EC WC',
    'WV NP SN OX PE NR IP CB YO GL',
    'EX SL WA FY CO LN DN TF BB WN',
    'BL HD OL SK TQ CM SS ME WR BA CH CT WF ML CR CA SY TR HX DY',
    'WS PA PH AB DD IV WD LA DL DH GU SG HP HG CW SP HR TA KY KA',
    'FK BR HA IG RM KT SM TW UB DA RH TN DT DG LL LD TD KW HS ZE',
  ].map(function (b) { return b.split(' '); });
  var RANK = [].concat.apply([], BATCHES);
  var STEPS = BATCHES.map(function (b, i) { return BATCHES.slice(0, i + 1).reduce(function (t, x) { return t + x.length; }, 0); });
  function chosen(level) { return RANK.slice(0, level); }
  function batch(level) { return BATCHES[STEPS.indexOf(level)] || []; }

  /* How it helps you remember (detailedfoil, 23 Dec 2026: "do some research into the best ways of learning and implement them").
   *  - Spaced out: each time a place is right when it comes round, it waits longer before the next (GAPS), a miss starts it again:
   *    remembering after a gap is what makes it last (Cepeda 2008, Latimier 2021). There is NO schedule and nothing about it
   *    on the page (detailedfoil, 23 Dec 2026: "I want to pick up and play whenever"): it only decides which places a game picks.
   *    The gaps are in turns: one a game, plus one a day, so time away counts too (turn()).
   *  - Missed ones come back later in the same game until you get them (successive relearning: Rawson and Dunlosky).
   *  - Places you mix up are asked in the same game, one after the other (interleaving: Brunmair and Richter 2019).
   *  - New places next to (or else nearest) ones you've mastered come first (detailedfoil, 23 Dec 2026: "i find it easier to learn
   *    new places that are next to ones i already know"): nearKnown().
   *  - No more than NEW_MAX new places a game while there are others to go over.
   * stats: {LU: {seen, right, last: true/false, run: right in a row (once a game at most), box: how many times running it was right
   *  when it came round, due: the turn it's next ready, mix: {MK: 2} what you tapped instead}}. Mastered = right twice running. */
  var MASTER = 2, NEW_MAX = 5, NEW_MIN = 3, TRIES = 3, KEPT = 20;
  var GAPS = [1, 1, 3, 7, 14, 30, 60, 120];      // turns until it's ready again, by box
  function turn(games, d) { d = d || new Date(); return Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5) + (games || 0); }
  function runOf(s) {
    if (!s || !s.last) return 0;
    if (s.run != null) return s.run;
    return s.right === s.seen ? s.seen : 1;      // answers from before the run was kept
  }
  function isMastered(s) { return runOf(s) >= MASTER; }
  // answers from before this was kept have no due turn: they're ready now
  function isDue(s, now) { return !!s && s.seen > 0 && (s.due == null || s.due <= now); }
  function mastered(stats, codes) { return codes.filter(function (c) { return isMastered(stats[c]); }).length; }
  function due(stats, codes, now) { return codes.filter(function (c) { return isDue(stats[c], now); }); }
  function record(stats, code, right, how) {
    how = how || {};
    var now = how.turn == null ? turn(0) : how.turn;
    var s = stats[code] || { seen: 0, right: 0 }, run = runOf(s), wasDue = !s.seen || isDue(s, now);
    if (!how.retry) { s.seen++; if (right) s.right++; }
    if (!right) {
      s.run = 0; s.box = 0; s.due = now;
      if (how.tapped && how.tapped !== code) { s.mix = s.mix || {}; s.mix[how.tapped] = (s.mix[how.tapped] || 0) + 1; }
    } else if (how.retry) {                      // another go in the same game: it's back, but not proved until another game
      s.run = Math.max(run, 1);
      if (wasDue) s.due = now + 1;
    } else {
      s.run = run + 1;
      if (wasDue) { s.box = (s.box || 0) + 1; s.due = now + GAPS[Math.min(s.box, GAPS.length - 1)]; }
      if (s.run >= MASTER) delete s.mix;
    }
    s.last = !!right;
    stats[code] = s;
    return s;
  }
  // what it's most often mixed up with
  function mixedWith(s) {
    var m = (s && s.mix) || {};
    return Object.keys(m).sort(function (a, b) { return m[b] - m[a]; })[0] || null;
  }

  function shuffle(list, rand) {
    list = list.slice();
    for (var i = list.length - 1; i > 0; i--) { var j = Math.floor(rand() * (i + 1)), t = list[i]; list[i] = list[j]; list[j] = t; }
    return list;
  }

  // new places in the order to bring them in: touching a mastered one first, then the nearest to one; as they come if none is mastered
  // the first 20 (KEPT) are left out of this: they just come in any order, before the rest
  function nearKnown(world, stats, fresh) {
    var first = fresh.filter(function (c) { return RANK.indexOf(c) < KEPT; });
    if (first.length) return first.concat(nearKnown(world, stats, fresh.filter(function (c) { return first.indexOf(c) < 0; })));
    var known = RANK.filter(function (c) { return isMastered(stats[c]); }).map(function (c) { return byCode(world, c); });
    if (!known.length) return fresh;
    var far = {};
    fresh.forEach(function (c) {
      var a = byCode(world, c);
      far[c] = knownNextTo(world, stats, a).length ? 0 : Math.min.apply(null, known.map(function (k) { return km(a.l[0], a.l[1], k.l[0], k.l[1]); }));
    });
    return fresh.slice().sort(function (a, b) { return far[a] - far[b]; });
  }
  function knownNextTo(world, stats, area) { return neighbours(world, area).filter(function (n) { return isMastered(stats[n.c]); }); }

  // n areas for a game, none twice
  function makeRound(world, stats, n, rand, codes, now) {
    rand = rand || Math.random;
    stats = stats || {};
    if (now == null) now = turn(0);
    var pool = shuffle(codes || RANK, rand), out = [], pairs = [];
    function missed(c) { var s = stats[c]; return s.last === false || (s.box === 0 && !isMastered(s)); }
    function dueOf(c) { return stats[c].due == null ? -1 : stats[c].due; }
    function sooner(a, b) { return dueOf(a) - dueOf(b); }
    function add(list, most) { list.forEach(function (c) { if (most > 0 && out.length < n && out.indexOf(c) < 0) { out.push(c); most--; } }); }
    var fresh = nearKnown(world, stats, pool.filter(function (c) { return !stats[c] || !stats[c].seen; }));
    var seen = pool.filter(function (c) { return fresh.indexOf(c) < 0; });
    var weak = seen.filter(missed), rest = seen.filter(function (c) { return !missed(c); });
    var review = rest.filter(function (c) { return isDue(stats[c], now); }).sort(sooner);
    var early = rest.filter(function (c) { return !isDue(stats[c], now); })
      .sort(function (a, b) { return isMastered(stats[a]) - isMastered(stats[b]) || sooner(a, b); });
    add(weak.concat(review), n - Math.min(NEW_MIN, fresh.length));
    out.slice().forEach(function (c) {           // and what it gets mixed up with
      var x = mixedWith(stats[c]);
      if (!x || pool.indexOf(x) < 0 || pairs.length >= 2) return;
      if (out.indexOf(x) < 0 && out.length >= n) return;
      if (pairs.some(function (p) { return p.indexOf(c) >= 0 || p.indexOf(x) >= 0; })) return;
      add([x], 1); pairs.push([c, x]);
    });
    add(fresh, NEW_MAX);
    add(early, n);
    add(fresh, n);
    out = shuffle(out, rand);
    pairs.forEach(function (p) {
      out.splice(out.indexOf(p[1]), 1);
      out.splice(out.indexOf(p[0]) + 1, 0, p[1]);
    });
    return out;
  }

  // After a miss at list[i]: the same place again 3 questions on. Near the end of a game there aren't 3 left, so one or two you
  // got right go in between (a gap is what makes the second go worth having). Gives up after 3 goes in a game.
  function requeue(list, i, rand) {
    var q = list[i], goes = list.slice(0, i + 1).filter(function (x) { return x.c === q.c; }).length;
    if (goes >= TRIES || list.slice(i + 1).some(function (x) { return x.c === q.c; })) return false;
    var ahead = list.length - 1 - i;
    if (ahead < 2) {
      var used = list.slice(i).map(function (x) { return x.c; });
      shuffle(list.slice(0, i).filter(function (x) { return x.right && !x.retry && used.indexOf(x.c) < 0; }), rand || Math.random)
        .slice(0, 2 - ahead).forEach(function (x) { list.push({ c: x.c, kind: x.kind, retry: true, warm: true }); });
    }
    list.splice(Math.min(i + 4, list.length), 0, { c: q.c, kind: q.kind, retry: true });
    return true;
  }

  // how the letters fit the name, for the ones that don't just start with them
  var HOOKS = {
    E: 'E is for East.', N: 'N is for North.', W: 'W is for West.', SE: 'SE is for South East.', SW: 'SW is for South West.', NW: 'NW is for North West.',
    EC: 'EC is for Eastern Central.', WC: 'WC is for Western Central.', DG: 'DG is for Dumfries and Galloway.', FY: 'FY is for the Fylde, the coast round Blackpool.',
    IG: 'IG is for Ilford and BarkinG.', ME: 'ME is for Medway, the river through Rochester.', SM: 'SM is for Sutton and Morden.',
    TD: 'TD is for Tweeddale, the valley of the River Tweed.', TS: 'TS is for Teesside.', UB: 'UB is for Uxbridge.', ZE: 'ZE is for Zetland, the old name for Shetland.',
    HS: 'HS is for the HebrideS.', SP: 'SP: think of Salisbury Plain.',
  };
  function hook(area) {
    if (HOOKS[area.c]) return { text: HOOKS[area.c] };
    var up = area.n.toUpperCase(), at = -1, marks = area.c.split('').map(function (l) {
      var word = up.slice(at + 1).search(new RegExp('\\b' + l));       // the start of a word if it can be (Milton Keynes)
      at = word >= 0 ? at + 1 + word : up.indexOf(l, at + 1);
      return at;
    });
    return marks.indexOf(-1) < 0 ? { marks: marks } : { text: '' };
  }

  // the areas that touch this one (their shapes share corners)
  function neighbours(world, area) {
    if (area._n) return area._n;
    var keys = {};
    area.s.forEach(function (poly) { poly.forEach(function (r) { r.forEach(function (p) { keys[p[0] + ',' + p[1]] = 1; }); }); });
    var list = world.areas.filter(function (a) {
      return a !== area && a.s.some(function (poly) { return poly.some(function (r) { return r.some(function (p) { return keys[p[0] + ',' + p[1]]; }); }); });
    });
    Object.defineProperty(area, '_n', { value: list, enumerable: false });
    return list;
  }
  function bearing(lng1, lat1, lng2, lat2) {
    var x = (lng2 - lng1) * Math.cos((lat1 + lat2) / 2 * Math.PI / 180) * KM_LNG, y = (lat2 - lat1) * KM_LAT;
    return ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'][Math.round((Math.atan2(x, y) * 180 / Math.PI + 360) / 45) % 8];
  }

  function byCode(world, code) {
    for (var i = 0; i < world.areas.length; i++) if (world.areas[i].c === code) return world.areas[i];
    return null;
  }

  var api = { areaOf: areaOf, locate: locate, distanceKm: distanceKm, nearestTown: nearestTown, points: points, miles: miles,
    whereWords: whereWords, judge: judge, makeRound: makeRound, byCode: byCode, name: name, km: km,
    RANK: RANK, STEPS: STEPS, chosen: chosen, batch: batch, isMastered: isMastered, mastered: mastered, record: record,
    due: due, turn: turn, placeName: placeName, mixedWith: mixedWith, requeue: requeue, hook: hook, neighbours: neighbours, knownNextTo: knownNextTo, bearing: bearing };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.PostcodeGame = api;
})(this);
