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
