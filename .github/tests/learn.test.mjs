// Product Learning (tools/learn.html): every category in learn/data/index.json is the right shape, its quiz
// answers are real, its flashcards and made-up questions work, and the radius sums are right.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { REPO, loadModule } from './load.mjs';

const L = loadModule('tools/learn/learn.js');
const DATA = path.join(REPO, 'tools/learn/data');
const read = (f) => JSON.parse(fs.readFileSync(path.join(DATA, f), 'utf8'));
const index = read('index.json');
const cats = index.categories.map((c) => ({ entry: c, cat: read(c.file) }));
const TYPES = ['text', 'terms', 'ranges', 'matrix', 'table', 'qa', 'radius', 'flags'];

test('every category in the index has its file, a matching id and the parts the page needs', () => {
  assert.ok(index.categories.length > 0);
  const ids = new Set();
  for (const { entry, cat } of cats) {
    assert.ok(!ids.has(entry.id), 'two categories called ' + entry.id); ids.add(entry.id);
    assert.equal(cat.id, entry.id, entry.file + ': its id should be ' + entry.id);
    assert.ok(entry.title && entry.blurb, entry.id + ' needs a title and blurb in the index');
    assert.ok(cat.title && cat.source && cat.intro, entry.id + ' needs a title, source and intro');
    const secIds = new Set();
    for (const s of cat.sections) {
      assert.ok(TYPES.includes(s.type), entry.id + ': unknown section type ' + s.type);
      assert.ok(s.id && s.title && !secIds.has(s.id), entry.id + ': every section needs its own id and a title'); secIds.add(s.id);
      if (s.type === 'matrix') s.rows.forEach((r) => assert.equal(r.has.length, s.cols.length, s.id + ': ' + r.label + ' needs one entry per column'));
      if (s.type === 'radius') {
        assert.equal(s.radii.length, s.perQuarter.length);
        s.rows.forEach((r) => r.at.forEach((v) => assert.ok(s.radii.includes(v), r.size + ': ' + v + ' m is not a column')));
      }
      if (s.type === 'table') s.rows.forEach((r) => assert.ok(r.name && r.ref && r.group, s.id + ': every row needs a name, ref and group'));
    }
    assert.ok(cat.cards.length >= 10 && cat.quiz.length >= 10, entry.id + ' needs at least 10 flashcards and 10 quiz questions');
  }
});

test('every written quiz question has four different options and a real answer', () => {
  for (const { cat } of cats) for (const q of cat.quiz) {
    assert.equal(q.options.length, 4, q.q);
    assert.equal(new Set(q.options).size, 4, 'repeated option: ' + q.q);
    assert.ok(Number.isInteger(q.answer) && q.answer >= 0 && q.answer < 4, q.q);
  }
});

test('a quiz is 10 questions, none repeated, each with one right answer among four options', () => {
  for (const { cat } of cats) for (const seed of [1, 2, 3, 99]) {
    const qs = L.quiz(cat, 10, seed);
    assert.equal(qs.length, 10);
    assert.equal(new Set(qs.map((q) => q.q)).size, 10);
    for (const q of qs) {
      assert.equal(q.options.length, 4, q.q);
      assert.equal(new Set(q.options).size, 4, q.q);
      assert.ok(q.answer >= 0 && q.answer < 4);
    }
  }
});

test('kerbs: made-up questions use the table and leave out Ref Nos the guide is unsure of', () => {
  const kerbs = cats.find((c) => c.entry.id === 'kerbs').cat;
  const made = L.tableQuestions(kerbs);
  const hb2 = made.find((q) => q.q === 'What is the Ref No. of the 125 x 255 HB2 straight?');
  assert.equal(hb2.right, 'RK0300000');
  assert.ok(!hb2.wrong.includes('RK0300000'));
  const weight = made.find((q) => q.q === 'About how much does one 150 x 305 HB1 straight weigh?');
  assert.equal(weight.right, '97 kg');
  for (const bad of ['ED520030', 'RK366000', 'RK368000', 'RK372000']) assert.ok(!made.some((q) => q.right === bad), bad + ' is flagged unsure and should not be asked');
  const cards = L.cards(kerbs);
  assert.equal(new Set(cards.map((c) => c.id)).size, cards.length, 'two flashcards have the same id');
  assert.ok(cards.some((c) => c.deck === 'codes' && c.back === 'RK0100000'));
});

test('kerbs: the figures match the guide', () => {
  const kerbs = cats.find((c) => c.entry.id === 'kerbs').cat;
  const rows = kerbs.sections.find((s) => s.id === 'codes').rows;
  const by = (name) => rows.find((r) => r.name === name);
  assert.deepEqual([by('125 x 255 HB2 straight').ref, by('125 x 255 HB2 straight').kg, by('125 x 255 HB2 straight').qty, by('125 x 255 HB2 straight').pack], ['RK0300000', 66, 16, 1056]);
  assert.equal(by('125 x 255 SP2 straight').ref, 'RK0400000');
  assert.equal(by('455 x 255 QHB quadrant').kg, 99);
  assert.equal(by('50 x 250 EBN bullnosed edging').std, 'o');
  // Ref Nos are 7 digits after the letters, except the three the guide prints short (flagged)
  for (const r of rows) if (!r.unsure) assert.match(r.ref, /^(RK\d{7}|ED\d{6})$/, r.name);
  const matrix = kerbs.sections.find((s) => s.id === 'matrix');
  const droppers = matrix.rows.find((r) => r.label === 'Droppers');
  assert.deepEqual(droppers.has, [1, 1, 1, 1, 0, 0]);
});

test('radius: the formula, and units per quarter circle', () => {
  assert.equal(L.radiusFrom(3, 0.5), 9.25);
  assert.ok(Number.isNaN(L.radiusFrom(3, 0)));
  const kerbs = cats.find((c) => c.entry.id === 'kerbs').cat;
  const sec = kerbs.sections.find((s) => s.type === 'radius');
  const hb2 = sec.rows.find((r) => r.size === '125 x 255 HB2');
  assert.deepEqual({ ...L.radiusFit(sec, hb2, 6) }, { exact: true, below: 6, above: 6, perBelow: 12, perAbove: 12, straights: false });
  const f = L.radiusFit(sec, hb2, 5);   // HB2 has no 5 m external radius
  assert.equal(f.exact, false); assert.equal(f.below, 4); assert.equal(f.above, 6);
  assert.equal(L.radiusFit(sec, hb2, 15).straights, true);
});

test('profile drawings are SVG for every shape used', () => {
  for (const { cat } of cats) for (const s of cat.sections) for (const item of s.items || s.rows || []) {
    if (!item.shape) continue;
    const svg = L.shape(item.shape, 40);
    assert.match(svg, /^<svg class="shape"[^>]*><path d="M[^"]+Z"\/><\/svg>$/);
    assert.doesNotMatch(svg, /NaN|undefined/);
  }
});
