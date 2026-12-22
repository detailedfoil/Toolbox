// Keyline Ranges (tools/keyline-ranges.html): the Travis Perkins Products game with Keyline's products, which are written by
// hand in tools/keyline-ranges/data. The game's own rules are tested in tp-products.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const G = loadModule('tools/tp-products/game.js');
const DIR = path.join(REPO, 'tools/keyline-ranges');
const read = (f) => JSON.parse(fs.readFileSync(path.join(DIR, 'data', f), 'utf8'));
const products = read('products.json'), categories = read('categories.json');
const w = G.build(products, categories, read('terms.json'));

test('every product has a name of its own, a range, a photo and a line about it, and no prices', () => {
  const list = Object.entries(products.products);
  assert.equal(w.items.length, list.length, 'every product is in the game');
  assert.equal(new Set(list.map(([, p]) => p.n.toLowerCase())).size, list.length, 'two products with the same name');
  for (const [id, p] of list) {
    assert.match(id, /^[a-z0-9-]+$/);
    assert.ok(categories.categories[p.c], id + ': no range called ' + p.c);
    assert.ok(p.about && /[.]$/.test(p.about), id + ' needs a line about it');
    assert.doesNotMatch(JSON.stringify(p), /£/, id);
    const jpg = fs.readFileSync(path.join(DIR, 'photos', id + '.jpg'));
    assert.ok(jpg[0] === 0xff && jpg[1] === 0xd8 && jpg.length > 2000, id + ': its photo');
    for (const t of p.terms || []) assert.ok(t.t && t.say && t.why, id + ': a trade word needs t, say and why');
  }
  for (const f of fs.readdirSync(path.join(DIR, 'photos'))) assert.ok(products.products[f.replace('.jpg', '')], f + ' has no product');
});

test('all 16 Keyline ranges have products, a link to their page, and every department is big enough to play', () => {
  assert.equal(Object.keys(categories.categories).length, 16);
  assert.equal(w.categories, 16);
  for (const c of Object.values(categories.categories)) assert.match(c.url, /^https:\/\/www\.keyline\.co\.uk\/products\/[a-z-]+\/c\/23000\d\d\/$/);
  for (const d of w.depts) assert.ok(d.count >= 8, d.name);
  for (const x of w.items) assert.equal(G.siteUrl(x), categories.categories[x.cat].url);
});

test('every product makes a fair round in every game, and its trade words are accepted when typed', () => {
  for (const x of w.items) {
    for (const kind of ['name', 'photo', 'zoom']) for (const lvl of [1, 5, 10]) for (const seed of [1, 2, 3]) {
      const q = G.question(w, x, kind, lvl, seed);
      assert.equal(new Set(q.options.map((o) => o.code || o.text)).size, 4, x.code);
      if (q.ask === 'trade' && kind !== 'photo') assert.equal(q.options[q.answer].text, q.term.t);
      else assert.equal(q.options[q.answer].code, x.code);
    }
    assert.ok(G.tokens(x.name).some((t) => G.judgeTyped(w, x, t).ok), x.name + ': no word of its name counts');
    for (const t of x.terms) for (const say of [t.t, ...t.also]) assert.ok(G.judgeTyped(w, x, say).ok, `${x.name}: "${say}"`);
  }
});
