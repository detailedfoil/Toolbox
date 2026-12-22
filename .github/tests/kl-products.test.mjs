// Keyline Products (tools/kl-products.html): the list kept by hand in .github/kl-products/list.json, the files made from
// it, and its trade words. The game itself is the Travis Perkins one (tp-products.test.mjs).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const read = (f) => JSON.parse(fs.readFileSync(path.join(REPO, f), 'utf8'));
const list = read('.github/kl-products/list.json');
const products = read('tools/kl-products/data/products.json').products;
const own = read('tools/kl-products/data/terms.json').rules;
const G = loadModule('tools/tp-products/game.js');
const world = G.build(read('tools/kl-products/data/products.json'), read('tools/kl-products/data/categories.json'),
  { rules: own.concat(read('tools/tp-products/data/terms.json').rules) });
const find = (name) => world.items.find((x) => x.name === name);
const words = (name) => [...find(name).terms.map((t) => t.t)];

test('every product on the list has a range, a line on what it is for, no price, and appears once', () => {
  const ranges = new Set(list.ranges.map((r) => r.slug)), seen = new Set(), names = new Set();
  for (const p of list.catalogue) {
    assert.ok(ranges.has(p.range), p.code + ': ' + p.range);
    assert.ok(list.categories[p.cat], p.code + ': ' + p.cat);
    assert.ok(p.n && p.what && p.tp && p.img, p.code);
    assert.ok(!seen.has(p.code), p.code + ' is on the list twice');
    seen.add(p.code);
  }
  for (const x of world.items) {
    assert.ok(!names.has(x.name.toLowerCase()), x.name + ' twice');
    names.add(x.name.toLowerCase());
    assert.ok(x.what, x.name);
  }
  assert.ok(!JSON.stringify(products).includes('£'), 'no prices');
  const sheet = read('tools/learn/data/keyline-products.json').sections.find((s) => s.type === 'products').items;
  assert.deepEqual(list.sheet.map((s) => s.id).sort(), sheet.map((p) => p.id).sort(), 'every product in our own Keyline notes is in the game');
});

test('the files the game reads match the list, and every product has its photo and a link', () => {
  const codes = new Set([...list.catalogue.map((p) => p.code), ...list.sheet.map((s) => s.id), ...list.keyline.map((p) => p.id)]);
  for (const [code, p] of Object.entries(products)) {
    assert.ok(codes.has(code), code + ' is no longer on the list: run node .github/kl-products/make.mjs');
    assert.ok(fs.existsSync(path.join(REPO, 'tools', p.img || `kl-products/photos/${code}.jpg`)), code + ' has no photo');
    assert.match(p.u, /^https:\/\/www\.travisperkins\.co\.uk\/.+\/p\/\d+$|^learn\.html#keyline-products\/|^https:\/\/www\.keyline\.co\.uk\/products\//);
  }
  for (const p of list.catalogue) if (products[p.code]) assert.equal(products[p.code].n, p.n);
  for (const r of list.ranges) assert.ok(world.items.some((x) => x.deptName === r.name), r.name + ' has a product');
  for (const x of world.items) assert.match(x.deptUrl, /^https:\/\/www\.keyline\.co\.uk\/products\/[a-z-]+\/c\/23000\d\d\/$/);
  assert.ok(world.items.length >= 200, world.items.length + ' products');
});

test('Keyline trade words fit the right products and not the wrong ones', () => {
  for (const r of own) {
    assert.ok(r.t && r.say && r.why && r.name, r.t);
    assert.ok(world.items.some((x) => x.terms.some((t) => t.t === r.t)), r.t + ' fits no product');
  }
  assert.ok(words('Manhole cover slab').includes('biscuit'));
  assert.ok(words('Concrete road gully').includes('gully pot'));
  assert.ok(words('Steel Prop').includes('Acrow'));
  assert.ok(words('Plate Compactor').includes('wacker plate'));
  assert.deepEqual(words('Kingspan GreenGuard'), ['XPS']);           // not Celotex: a different material
  assert.deepEqual(words('Ecodeck Grass and Gravel Paver'), []);     // not Terram
  assert.deepEqual(words('Bitumen Cold Joint Sealer'), []);
  assert.deepEqual(words('Barrier pipe'), []);
  assert.deepEqual(words('Woven Geotextile'), []);                  // Terram is the felt kind, not woven
  assert.deepEqual(words('EPS Insulation Board'), ['Jablite']);
});

test('every product makes a question with four answers in every game, and has a word to type', () => {
  world.items.forEach((x, i) => {
    for (const kind of ['name', 'photo', 'zoom']) for (const lvl of [1, 5, 10]) {
      const q = G.question(world, x, kind, lvl, i * 100 + lvl);
      assert.equal(q.options.length, 4, x.name);
      assert.ok(q.answer >= 0);
    }
    assert.ok(G.tokens(x.name).some((w) => G.judgeTyped(world, x, w).ok), x.name + ' has no word that can be typed');
  });
});
