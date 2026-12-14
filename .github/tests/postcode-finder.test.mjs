// Postcode Finder (tools/postcode-finder.html): the coverage list from the 2024 branch maps is the right
// shape, postcodes are read the way people type them, and shared areas put the closest branch first.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const F = loadModule('tools/postcode-finder/finder.js');
const cov = JSON.parse(fs.readFileSync(path.join(REPO, 'tools/postcode-finder/data/coverage.json'), 'utf8'));
const idx = F.build(cov);
// results come from the script's own sandbox, so compare them as plain JSON
const same = (a, b, msg) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b, msg);
const DISTRICT = /^[A-Z]{1,2}[0-9][A-Z0-9]?$/;

test('every area names known branches and real-looking districts, and every map is a branch', () => {
  for (const mp of cov.maps) {
    assert.ok(cov.branches[mp.map], mp.map + ' has a map but no branch entry');
    assert.ok(mp.areas.some((a) => a.branches.length === 1 && a.branches[0] === mp.map), mp.map + ' map needs its own colour');
    for (const a of mp.areas) {
      assert.ok(a.branches.includes(mp.map), mp.map + ' map: ' + a.label + ' should include ' + mp.map);
      for (const b of a.branches) assert.ok(cov.branches[b], a.label + ': unknown branch ' + b);
      for (const g of a.guess || []) assert.ok(a.branches.includes(g), a.label + ': guess ' + g + ' is not one of its branches');
      assert.equal(new Set(a.districts).size, a.districts.length, a.label + ' repeats a district');
      for (const d of a.districts) assert.match(d, DISTRICT, a.label + ': ' + d);
    }
    const seen = new Set();
    for (const a of mp.areas) for (const d of a.districts) {
      assert.ok(!seen.has(d), mp.map + ' map has ' + d + ' in two colours'); seen.add(d);
    }
  }
  for (const [n, b] of Object.entries(cov.branches)) {
    assert.ok(b.lat > 49.8 && b.lat < 61 && b.lng > -8.7 && b.lng < 2, n + ' should be in the UK');
    assert.match(b.colour, /^#[0-9a-f]{6}$/i, n);
    if (b.code != null) assert.match(String(b.code), /^[0-9]{4}$/, n + ': a site number is 4 digits');
  }
});

test('postcodes are read however they are typed', () => {
  const p = (t) => F.parse(t, cov);
  same(p('mk40 1ab'), { kind: 'postcode', district: 'MK40', postcode: 'MK40 1AB' });
  same(p('MK401AB'), { kind: 'postcode', district: 'MK40', postcode: 'MK40 1AB' });
  same(p(' sw1a  1aa '), { kind: 'postcode', district: 'SW1A', postcode: 'SW1A 1AA' });
  same(p('E1W 2AB'), { kind: 'postcode', district: 'E1W', postcode: 'E1W 2AB' });
  same(p('sl6'), { kind: 'district', district: 'SL6' });
  same(p('SL6 7'), { kind: 'district', district: 'SL6' });
  same(p('SL6 7A'), { kind: 'district', district: 'SL6' });
  same(p('nn'), { kind: 'area', area: 'NN' });
  same(p('hayes'), { kind: 'branch', branch: 'Hayes' });
  same(p('canning'), { kind: 'branch', branch: 'Canning Town' });
  assert.equal(p('').kind, 'empty');
  assert.equal(p('hello world').kind, 'unknown');
});

test('a few districts from the photos come out as on the wall', () => {
  const at = (d) => idx[d].branches.slice().sort();
  same(at('MK40'), ['Milton Keynes']);
  same(at('NN12'), ['Milton Keynes', 'Northampton']);
  same(at('SL6'), ['Hayes', 'Reading']);
  same(at('TN12'), ['Ashford', 'Northfleet']);
  same(at('BN8'), ['Northfleet', 'Portsmouth']);
  same(at('HP16'), ['Hayes', 'Milton Keynes', 'Reading']);
  same(at('IP14'), ['Braintree', 'Norwich']);
  same(at('SO51'), ['Basingstoke', 'Ferndown']);
  same(at('N17'), ['Canning Town', 'Willesden']);
  assert.ok(!idx.EC1A && !idx.W1D, 'central London is not on the maps');
  assert.equal(F.lookup(cov, idx, 'EC1A 1BB').kind, 'guess');
  assert.equal(F.lookup(cov, idx, 'W1D 3QF').kind, 'guess');
});

test('a cut-off name is a best guess only where no map names that branch for sure', () => {
  same(idx.CV1.guess, ['Birmingham']);
  same(idx.CV35.guess, ['Birmingham']);      // North/Worcs/B...: Worcester is written, B... is not
  same(idx.GL51.guess, []);                   // Swindon/ Worces is written out
  same(idx.GL2.guess, ['Worcester']);
  same(idx.MK40.guess, []);
});

test('shared areas: closest branch first when the postcode is known, map order without it', () => {
  // NN12 (Towcester) is nearer Northampton than Milton Keynes
  const r = F.lookup(cov, idx, 'NN12 6AA', { lat: 52.133, lng: -0.989 });
  assert.equal(r.kind, 'found');
  same(r.branches.map((b) => b.name), ['Northampton', 'Milton Keynes']);
  assert.ok(r.branches[0].miles < r.branches[1].miles);
  // BN8 (Ringmer): Northfleet about 39 miles, Portsmouth (the Havant site) about 47
  const n = F.lookup(cov, idx, 'BN8', { lat: 50.893, lng: 0.075 });
  assert.equal(n.branches[0].name, 'Northfleet');
  // with no place, a branch that has the district on its own colour comes first
  const s = F.lookup(cov, idx, 'SW19');
  assert.equal(s.branches.length, 2);
  assert.ok(s.branches.every((b) => b.miles == null));
  const one = F.lookup(cov, idx, 'RG1', { lat: 51.45, lng: -0.97 });
  assert.equal(one.shared, false);
  assert.equal(one.branches[0].name, 'Reading');
});

test('a branch lists its own and shared districts, and an area lists its districts in order', () => {
  const b = F.lookup(cov, idx, 'Hayes');
  assert.equal(b.kind, 'branch');
  assert.ok(b.districts.only.some((d) => d.district === 'UB3'));
  assert.ok(b.districts.shared.some((d) => d.district === 'SL6' && d.others.includes('Reading')));
  const a = F.lookup(cov, idx, 'NN');
  same(a.districts.slice(0, 3).map((d) => d.district), ['NN1', 'NN2', 'NN3']);
  assert.ok(a.districts.findIndex((d) => d.district === 'NN9') < a.districts.findIndex((d) => d.district === 'NN10'));
});

test('on the maps is Verified; anywhere else is the nearest branch, Unverified', () => {
  const v = F.lookup(cov, idx, 'MK40 1AB');
  assert.equal(v.kind, 'found');
  assert.equal(v.verified, true);
  // Bristol has no map of its own but has a site, so it's the nearest guess for BS1
  const r = F.lookup(cov, idx, 'BS1 4DJ', { lat: 51.452, lng: -2.597 });
  assert.equal(r.kind, 'guess');
  assert.equal(r.verified, false);
  assert.equal(r.nearest[0].name, 'Bristol');
  assert.equal(r.nearest.length, 3);
  assert.ok(r.nearest[0].miles <= r.nearest[1].miles && r.nearest[1].miles <= r.nearest[2].miles);
  // central London: not on the maps, so the closest site
  const ec = F.lookup(cov, idx, 'EC1A 1BB', { lat: 51.5202, lng: -0.0977 });
  assert.equal(ec.verified, false);
  assert.equal(ec.nearest[0].name, 'Canning Town');
  // the whole UK: every Keyline branch from the branch code finder is somewhere to be nearest to
  same(F.lookup(cov, idx, 'G2 1AA', { lat: 55.861, lng: -4.257 }).nearest[0].name, 'Glasgow City');
  same(F.lookup(cov, idx, 'CF10 1AA', { lat: 51.48, lng: -3.18 }).nearest[0].name, 'Cardiff');
  same(F.lookup(cov, idx, 'LS1 1AA', { lat: 53.797, lng: -1.548 }).nearest[0].name, 'Leeds');
  for (const [n, b] of Object.entries(cov.branches)) assert.ok(b.code, n + ' should have its site number');
  assert.ok(Object.keys(cov.branches).length >= 42);
  // without a place (no signal yet) there's no guess
  assert.equal(F.lookup(cov, idx, 'BS1 4DJ').nearest, null);
});
