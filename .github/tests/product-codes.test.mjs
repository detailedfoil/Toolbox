// Product Codes (tools/product-codes.html): every range in product-codes/data/index.json loads, every row has a
// name, code and group, no code is listed twice, and the search finds things the way people type them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const P = loadModule('tools/product-codes/codes.js');
const read = (f) => JSON.parse(fs.readFileSync(path.join(REPO, 'tools', f), 'utf8'));
const index = read('product-codes/data/index.json');
const list = index.ranges.map((e) => ({ entry: e, table: P.tableOf(read(e.file), e.section) }));
const rows = P.build(list);
const codes = (found) => found.map((x) => x.row.ref);

test('every range has its file, a title, and rows with a name, code and group, none listed twice', () => {
  assert.ok(index.ranges.length >= 2);
  const ids = new Set();
  for (const { entry, table } of list) {
    assert.ok(entry.id && !ids.has(entry.id), 'every range needs its own id'); ids.add(entry.id);
    assert.ok(entry.title && entry.blurb, entry.id + ' needs a title and blurb');
    if (entry.learn) assert.ok(fs.existsSync(path.join(REPO, 'tools', entry.learn.split('#')[0])), entry.learn);
    assert.ok(table.rows.length > 0, entry.id + ' has no rows');
    const seen = new Set();
    for (const r of table.rows) {
      assert.ok(r.name && r.ref && r.group, entry.id + ': every row needs a name, ref and group: ' + JSON.stringify(r));
      // the kerb guide gives a few units two uses under one Ref No. (in its Things to check), so only the same code AND name is a repeat
      const k = r.ref + ' ' + r.name;
      assert.ok(!seen.has(k), entry.id + ': ' + k + ' is listed twice'); seen.add(k);
    }
  }
});

test('a code finds its product first, however it is typed', () => {
  assert.equal(codes(P.search(rows, '4D163'))[0], '4D163');
  assert.equal(codes(P.search(rows, '4d163'))[0], '4D163');
  assert.equal(codes(P.search(rows, 'sp0601'))[0], 'SP060/1');
  assert.equal(codes(P.search(rows, 'SP060/1'))[0], 'SP060/1');
  assert.equal(codes(P.search(rows, 'RK0300000'))[0], 'RK0300000');
  // an exact code comes before longer codes that start the same
  const sp1 = codes(P.search(rows, 'SP1'));
  assert.equal(sp1[0], 'SP1');
});

test('words find products in any order, across ranges or in one', () => {
  const bend = P.search(rows, '45 bend');
  assert.ok(codes(bend).includes('4D163') && codes(bend).includes('4D563'));
  assert.ok(bend.every((x) => /45/.test(x.row.name) && /bend/i.test(x.row.name + x.row.group)));
  assert.ok(codes(P.search(rows, 'hb2')).includes('RK0300000'));
  assert.ok(P.search(rows, 'hb2', 'drainage-110').length === 0);
  assert.equal(P.search(rows, '', 'kerbs').length, list.find((x) => x.entry.id === 'kerbs').table.rows.length);
  assert.equal(P.search(rows, '').length, rows.length);
  assert.equal(P.search(rows, 'zzzz nothing').length, 0);
});

test('a range of its own (not from Product Learning) works too', () => {
  const own = [{ entry: { id: 'x', title: 'Test range' }, table: P.tableOf({ title: 'Test range', rows: [{ group: 'G', name: 'Widget 22mm', ref: 'AB-12' }] }) }];
  const r = P.build(own);
  assert.equal(codes(P.search(r, 'ab12'))[0], 'AB-12');
  assert.equal(codes(P.search(r, 'widget 22'))[0], 'AB-12');
  assert.throws(() => P.tableOf({ sections: [] }, 'codes'));
});
