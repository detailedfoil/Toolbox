// The Postcode Map game (Product Learning): its map data (tools/postcode-map/data/areas.json, made by
// .github/postcode-map/make-areas.mjs) and its rules (tools/postcode-map/game.js).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const G = loadModule('tools/postcode-map/game.js');
const world = JSON.parse(fs.readFileSync(path.join(REPO, 'tools/postcode-map/data/areas.json'), 'utf8'));
const names = JSON.parse(fs.readFileSync(path.join(REPO, '.github/postcode-map/names.json'), 'utf8'));
const code = (lng, lat) => { const a = G.locate(world, lng, lat); return a ? a.c : null; };

test('every postcode area in Great Britain is there, with its name, and nothing from Northern Ireland', () => {
  assert.equal(world.areas.length, 120);
  assert.deepEqual(world.areas.map((a) => a.c), Object.keys(names));
  for (const a of world.areas) {
    assert.equal(a.n, names[a.c]);
    assert.ok(a.s.length >= 1 && a.s[0][0].length >= 4, a.c + ' has a shape');
  }
  for (const no of ['BT', 'IM', 'GY', 'JE']) assert.equal(G.byCode(world, no), null, no + ' should be left out');
  assert.ok(world.towns.length > 500);
  assert.ok(!world.towns.some((t) => /Belfast|Derry|Lisburn/.test(t[0])), 'no Northern Ireland towns');
});

test("each area's label point is inside that area and no other", () => {
  for (const a of world.areas) assert.equal(code(a.l[0], a.l[1]), a.c, a.c + ' label');
});

test('places land in the right area', () => {
  const places = {
    LU: [-0.66, 51.917],   // Leighton Buzzard (LU7)
    MK: [-0.76, 52.04],    // Milton Keynes
    AB: [-2.1, 57.15],     // Aberdeen
    CF: [-3.18, 51.48],    // Cardiff
    TR: [-5.54, 50.12],    // Penzance
    ZE: [-1.15, 60.16],    // Lerwick
    G: [-4.25, 55.86],     // Glasgow
    EC: [-0.09, 51.515],   // the City of London
  };
  for (const [c, [lng, lat]] of Object.entries(places)) assert.equal(code(lng, lat), c, c);
  assert.equal(code(-3, 49.5), null, 'the Channel is no area');
  assert.equal(code(-5.93, 54.6), null, 'Belfast is no area: Northern Ireland is left out');
});

test('postcodes and districts come down to their area', () => {
  assert.equal(G.areaOf('LU7 3AB'), 'LU');
  assert.equal(G.areaOf('lu7'), 'LU');
  assert.equal(G.areaOf('B1 1AA'), 'B');
  assert.equal(G.areaOf('  ec1a 1bb'), 'EC');
});

test('distance and points: inside is 1,000, further is fewer', () => {
  const lu = G.byCode(world, 'LU');
  const inside = G.judge(world, lu, -0.42, 51.88);
  assert.equal(inside.right, true);
  assert.equal(inside.points, 1000);
  assert.equal(inside.clicked, 'LU');
  const bedford = G.judge(world, lu, -0.47, 52.136);
  assert.equal(bedford.right, false);
  assert.equal(bedford.clicked, 'MK');
  assert.match(bedford.where, /near Bedford, in MK \(Milton Keynes\)/);
  assert.ok(bedford.km > 3 && bedford.km < 25, 'Bedford is a few miles from LU: ' + bedford.km);
  assert.ok(bedford.points < 900 && bedford.points > 500);
  const york = G.judge(world, lu, -1.08, 53.96);
  assert.ok(york.points < bedford.points && york.km > 200);
  assert.match(york.miles, /miles$/);
  assert.equal(G.points(0.01) <= 900, true);
  assert.equal(G.points(1000), 0);
});

test('a tap in the sea says so, with the nearest town', () => {
  const w = G.whereWords(world, 1.6, 51.2);        // the Strait of Dover
  assert.equal(w.area, null);
  assert.match(w.words, /^the sea \(/);
});

test('a game has 10 different areas, and missed ones come up more', () => {
  const r = G.makeRound(world, {}, 10);
  assert.equal(r.length, 10);
  assert.equal(new Set(r).size, 10);
  const stats = {};
  world.areas.forEach((a) => { stats[a.c] = { seen: 3, right: 3, last: true }; });
  stats.LU = { seen: 3, right: 0, last: false };
  let lu = 0;
  for (let i = 0; i < 300; i++) if (G.makeRound(world, stats, 10).includes('LU')) lu++;
  assert.ok(lu > 300 * 0.2, 'LU came up in ' + lu + ' of 300 games');   // 10 / 120 = 8% if it weren't weighted
});

test('the places bar: every area is ranked once, big cities first, in steps', () => {
  assert.equal(G.RANK.length, 120);
  assert.deepEqual([...G.RANK].sort(), world.areas.map((a) => a.c).sort());
  assert.deepEqual([...G.STEPS], [10, 20, 30, 40, 50, 60, 80, 100, 120]);
  for (const c of ['B', 'M', 'G', 'LS', 'L']) assert.ok(G.chosen(10).includes(c), c + ' is in the first 10');
  for (const c of ['HS', 'KW', 'ZE', 'LD']) assert.ok(!G.chosen(100).includes(c), c + ' comes last');
  assert.deepEqual([...G.STEPS].flatMap((n) => [...G.batch(n)]), [...G.RANK]);
});

test('a game only asks for the places included', () => {
  for (const n of G.STEPS) for (let i = 0; i < 20; i++) {
    const r = G.makeRound(world, {}, 10, Math.random, G.chosen(n));
    assert.equal(new Set(r).size, 10);
    assert.ok(r.every((c) => G.chosen(n).includes(c)));
  }
});

test('a place is mastered when right twice running, and a miss undoes it', () => {
  const stats = {};
  G.record(stats, 'B', true);
  assert.equal(G.isMastered(stats.B), false);
  G.record(stats, 'B', true);
  assert.equal(G.mastered(stats, G.batch(10)), 1);
  G.record(stats, 'B', false);
  assert.equal(G.mastered(stats, G.batch(10)), 0);
  // answers saved before the run was kept
  assert.equal(G.isMastered({ seen: 3, right: 3, last: true }), true);
  assert.equal(G.isMastered({ seen: 3, right: 2, last: true }), false);
  assert.equal(G.isMastered(undefined), false);
});

test('a new batch comes up more than the mastered places', () => {
  const stats = {};
  for (const c of G.chosen(40)) { G.record(stats, c, true); G.record(stats, c, true); }
  let fresh = 0;
  for (let i = 0; i < 300; i++) fresh += G.makeRound(world, stats, 10, Math.random, G.chosen(50)).filter((c) => G.batch(50).includes(c)).length;
  assert.ok(fresh / 300 > 3, 'new places a game: ' + fresh / 300);
});

/* ---------- the learning rules ---------- */
const T = 21000;
const right = (stats, c, turn) => G.record(stats, c, true, { turn });

test('places spread out: right when it comes round makes the next wait longer', () => {
  const stats = {}, gaps = [];
  let turn = T;
  for (let i = 0; i < 9; i++) {
    const s = right(stats, 'LU', turn);
    gaps.push(s.due - turn);
    turn = s.due;
  }
  assert.deepEqual(gaps, [1, 3, 7, 14, 30, 60, 120, 120, 120]);
  assert.equal(right(stats, 'LU', turn - 5).due, turn, 'right before it was ready changes nothing');
});

test('a turn is one a game and one a day, so it works however you play', () => {
  assert.equal(G.turn(5, new Date(2026, 11, 23)) - G.turn(4, new Date(2026, 11, 23)), 1);
  assert.equal(G.turn(5, new Date(2026, 11, 24)) - G.turn(5, new Date(2026, 11, 23, 23)), 1);
});

test('a miss starts it again; getting it on another go in the same game brings it back next game', () => {
  const stats = {};
  for (const d of [0, 1, 4]) right(stats, 'LU', T + d);
  G.record(stats, 'LU', false, { turn: T + 11, tapped: 'MK' });
  assert.equal(stats.LU.box, 0);
  assert.equal(G.mixedWith(stats.LU), 'MK');
  assert.deepEqual([...G.due(stats, ['LU', 'B'], T + 11)], ['LU']);
  G.record(stats, 'LU', true, { turn: T + 11, retry: true });
  G.record(stats, 'LU', true, { turn: T + 11, retry: true });
  assert.equal(G.isMastered(stats.LU), false, "second goes don't count towards mastered");
  assert.equal(stats.LU.due, T + 12);
  assert.equal(stats.LU.seen, 4);
});

test('answers saved before turns were kept still count, and are ready now', () => {
  const stats = { LU: { seen: 5, right: 4, last: true, run: 3 } };
  assert.equal(G.isMastered(stats.LU), true);
  assert.equal(G.due(stats, ['LU'], T).length, 1);
  assert.equal(right(stats, 'LU', T).due, T + 1);
});

test('a game: missed and ready places first, always some new ones, then the rest', () => {
  const stats = {}, codes = G.chosen(40);
  codes.slice(0, 20).forEach((c) => right(stats, c, T - 1));                 // ready
  codes.slice(20, 30).forEach((c) => right(stats, c, T));                    // not ready yet
  G.record(stats, codes[25], false, { turn: T });
  for (let i = 0; i < 50; i++) {
    const r = G.makeRound(world, stats, 10, Math.random, codes, T);
    assert.equal(new Set(r).size, 10);
    assert.ok(r.includes(codes[25]));
    assert.equal(r.filter((c) => codes.indexOf(c) >= 30).length, 3);
    assert.equal(r.filter((c) => codes.indexOf(c) < 20).length, 6);
  }
  const few = {};
  codes.slice(0, 8).forEach((c) => right(few, c, T));
  const r = G.makeRound(world, few, 10, Math.random, codes, T);
  assert.equal(r.filter((c) => !few[c]).length, 5, 'no more than 5 new while there are others');
});

test('places you mix up come one after the other, if both are included', () => {
  const stats = {}, codes = G.chosen(40);
  codes.forEach((c) => right(stats, c, T));
  G.record(stats, 'LU', false, { turn: T, tapped: 'MK' });
  for (let i = 0; i < 50; i++) {
    const r = [...G.makeRound(world, stats, 10, Math.random, codes, T)];
    assert.equal(new Set(r).size, 10);
    assert.equal(r.indexOf('MK'), r.indexOf('LU') + 1);
  }
  G.record(stats, 'LU', false, { turn: T, tapped: 'SG' });
  G.record(stats, 'LU', false, { turn: T, tapped: 'SG' });
  assert.ok(!G.makeRound(world, stats, 10, Math.random, codes, T).includes('SG'), 'SG is not in the first 40');
});

test('a missed place comes back 3 questions later, with a gap even at the end, 3 goes at most', () => {
  const game = () => ['B', 'M', 'LS', 'G', 'L', 'NE'].map((c) => ({ c, kind: 'code', right: true }));
  let l = game();
  assert.equal(G.requeue(l, 0), true);
  assert.deepEqual(l.map((x) => x.c), ['B', 'M', 'LS', 'G', 'B', 'L', 'NE']);
  assert.equal(l[4].retry, true);
  l = game();
  G.requeue(l, 5);
  assert.equal(l.length, 9);
  assert.equal(l[8].c, 'NE');
  assert.ok(l[6].warm && l[7].warm && l[6].c !== l[7].c);
  G.requeue(l, 8);
  assert.equal(l.at(-1).c, 'NE');
  const n = l.length;
  assert.equal(G.requeue(l, n - 1), false);
  assert.equal(l.length, n);
  l = [{ c: 'B' }];
  G.requeue(l, 0);
  assert.equal(l.length, 2, 'nothing got right yet to go in between');
});

test('every area has something to remember its letters by, its neighbours, and which way it is', () => {
  for (const a of world.areas) {
    const h = G.hook(a);
    if (h.marks) assert.equal(h.marks.map((i) => a.n[i].toUpperCase()).join(''), a.c);
    else assert.ok(h.text.startsWith(a.c), a.c);
  }
  assert.deepEqual([...G.hook(G.byCode(world, 'MK')).marks], [0, 7]);
  assert.deepEqual([...G.neighbours(world, G.byCode(world, 'LU'))].map((a) => a.c).sort(), ['AL', 'HP', 'MK', 'SG']);
  assert.equal(G.bearing(-0.42, 51.88, -0.76, 52.04), 'north-west');
  assert.equal(G.bearing(-3, 52, -1, 52), 'east');
});

test('place names only: no postcode letters in what the page shows', () => {
  for (const a of world.areas) assert.ok(!/\b[A-Z]{2}\b/.test(G.placeName(a)), G.placeName(a));
  assert.equal(new Set(world.areas.map((a) => G.placeName(a))).size, 120);
  assert.equal(G.whereWords(world, -0.47, 52.136).plain, 'near Bedford, in the Milton Keynes area');
  assert.equal(G.whereWords(world, -0.42, 51.88).plain, 'near Luton');
});

test('new places next to ones you know come first, then the nearest', () => {
  const stats = {};
  for (const t of [T, T + 1]) right(stats, 'LS', t);                          // Leeds mastered
  const codes = ['LS', 'EX', 'WF', 'TR', 'BD', 'TQ', 'HG', 'DN', 'ZE', 'SA', 'YO', 'CT', 'KW'];
  for (let i = 0; i < 20; i++) {
    const r = [...G.makeRound(world, stats, 6, Math.random, codes, T + 1)];
    assert.deepEqual(r.sort(), ['BD', 'DN', 'HG', 'LS', 'WF', 'YO']);         // Doncaster is the nearest that doesn't touch
  }
  assert.ok(G.knownNextTo(world, stats, G.byCode(world, 'BD')).some((a) => a.c === 'LS'));
  assert.equal(G.knownNextTo(world, stats, G.byCode(world, 'DN')).length, 0);
});

test('the first 20 stay the biggest cities, and every step after grows outwards from them', () => {
  assert.equal([...G.batch(10)].join(' '), 'B M LS G L NE S BS EH CF');
  assert.equal([...G.batch(20)].join(' '), 'NG LE BN SO PO BH CV ST HU PL');
  const have = new Set(G.chosen(20));
  for (const c of G.RANK.slice(20)) {
    if (c !== 'HS' && c !== 'ZE') assert.ok(G.neighbours(world, G.byCode(world, c)).some((n) => have.has(n.c)), c + ' touches an earlier one');
    have.add(c);
  }
  for (const c of ['EC', 'WC', 'E', 'SE', 'SW', 'W', 'NW', 'N']) assert.ok(G.batch(40).includes(c), c + ' is with the rest of inner London');
});

test('the first 20 come before neighbours, in any order', () => {
  const stats = {}, firsts = new Set();
  for (const t of [T, T + 1]) right(stats, 'LS', t);
  for (let i = 0; i < 60; i++) {
    const r = G.makeRound(world, stats, 4, Math.random, G.chosen(60), T + 1).filter((c) => c !== 'LS');
    assert.ok(r.every((c) => G.chosen(20).includes(c)), r.join());
    r.forEach((c) => firsts.add(c));
  }
  assert.equal(firsts.size, 19);
});
