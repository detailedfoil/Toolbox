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
const cats = index.categories.filter((c) => c.file).map((c) => ({ entry: c, cat: read(c.file) }));     // a link is a page of its own
const TYPES = ['text', 'terms', 'ranges', 'matrix', 'table', 'qa', 'radius', 'flags', 'products'];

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

test('every entry in the index has a file or links to a page of its own (the Travis Perkins Products game)', () => {
  const ids = index.categories.map((c) => c.id);
  assert.equal(new Set(ids).size, ids.length, 'every entry needs its own id');
  for (const c of index.categories) {
    assert.ok(!c.file !== !c.link, c.id + ': needs a file or a link, not both');
    assert.ok(c.id && c.title && c.blurb, c.id + ' needs an id, title and blurb');
    if (c.link) assert.ok(fs.existsSync(path.join(REPO, 'tools', c.link)), c.link + ' should be a page in tools/');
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
    assert.equal(new Set(qs.map((q) => q.id)).size, 10);   // photo questions share their wording, so go by id
    assert.equal(new Set(qs.map((q) => q.q + (q.img || ''))).size, 10);
    for (const q of qs) {
      assert.equal(q.options.length, 4, q.q);
      assert.equal(new Set(q.options).size, 4, q.q);
      assert.ok(q.answer >= 0 && q.answer < 4);
    }
  }
});

test('kerbs: no Ref No. memorising in the flashcards or quiz (detailedfoil, 10 Dec 2026: not important for now)', () => {
  const kerbs = cats.find((c) => c.entry.id === 'kerbs').cat;
  const refs = /\b(RK|ED)\d{6,7}\b|Ref No/;
  assert.equal(L.tableQuestions(kerbs).length, 0);
  const cards = L.cards(kerbs);
  assert.equal(new Set(cards.map((c) => c.id)).size, cards.length, 'two flashcards have the same id');
  for (const c of cards) assert.doesNotMatch(c.front + ' ' + c.back, refs, c.front);
  for (const q of kerbs.quiz) assert.doesNotMatch(q.q + ' ' + q.options.join(' '), refs, q.q);
  // weights aren't relevant either: no card or question asks for one (a weight can still be a wrong option)
  for (const c of cards) assert.doesNotMatch(c.front + ' ' + c.back, /\bkg\b|weigh|heavy/i, c.front);
  for (const q of kerbs.quiz) assert.doesNotMatch(q.q + ' ' + q.options[q.answer], /\bkg\b|weigh|heavy/i, q.q);
});

test('a table with quiz and card templates makes questions and cards from its rows, leaving out unsure ones', () => {
  const rows = ['A', 'B', 'C', 'D', 'E'].map((x, i) => ({ group: 'g', name: 'unit ' + x, ref: 'R' + i, kg: 10 + i }));
  rows.push({ group: 'g', name: 'unit F', ref: 'R9', kg: 99, unsure: true });
  const cat = { sections: [{ type: 'table', rows, quiz: [{ ask: 'Ref of {name}?', field: 'ref' }, { ask: 'Weight of {name}?', field: 'kg', suffix: ' kg' }], card: { front: '{name}', back: '{ref}' } }], cards: [], quiz: [] };
  const made = L.tableQuestions(cat);
  assert.equal(made.length, 10);
  const q = made.find((m) => m.q === 'Ref of unit B?');
  assert.equal(q.right, 'R1'); assert.ok(!q.wrong.includes('R1') && !q.wrong.includes('R9'));
  assert.equal(made.find((m) => m.q === 'Weight of unit A?').right, '10 kg');
  assert.equal(L.cards(cat).length, 5);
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

test('every flashcard front and quiz question is a full question (detailedfoil, 10 Dec 2026: "Angle size" was unclear)', () => {
  for (const { cat } of cats) {
    for (const c of cat.cards) assert.match(c.front, /\?$/, 'flashcard: ' + c.front);
    for (const q of cat.quiz) assert.match(q.q, /\?$/, 'quiz: ' + q.q);
  }
});

test('110mm drainage: no product code memorising and no weights in the flashcards or quiz (detailedfoil, 12 Dec 2026)', () => {
  const pipe = cats.find((c) => c.entry.id === 'drainage-110').cat;
  const table = pipe.sections.find((s) => s.type === 'table');
  const codes = table.rows.map((r) => r.ref);
  assert.equal(new Set(codes).size, codes.length, 'a product code is listed twice');
  assert.equal(L.tableQuestions(pipe).length, 0);
  const cards = L.cards(pipe);
  assert.equal(new Set(cards.map((c) => c.id)).size, cards.length, 'two flashcards have the same id');
  const has = (text) => codes.some((c) => new RegExp('(^|[^\\w/])' + c.replace(/[/.]/g, '\\$&') + '($|[^\\w/])').test(text));
  for (const c of cards) assert.ok(!has(c.front + ' ' + c.back), 'a product code in flashcard: ' + c.front);
  for (const q of pipe.quiz) assert.ok(!has(q.q + ' ' + q.options.join(' ') + ' ' + (q.explain || '')), 'a product code in question: ' + q.q);
  for (const c of cards) assert.doesNotMatch(c.front + ' ' + c.back, /\bkg\b|weigh|heavy/i, c.front);
  for (const q of pipe.quiz) assert.doesNotMatch(q.q + ' ' + q.options[q.answer], /\bkg\b|weigh|heavy/i, q.q);
});

test('Keyline products (15 Dec 2026, from the Products tab of detailedfoil\'s database): photos, POS lines, no prices, no code learning', () => {
  const cat = cats.find((c) => c.entry.id === 'keyline-products').cat;
  const prods = cat.sections.find((s) => s.type === 'products').items;
  const ids = new Set();
  for (const p of prods) {
    assert.ok(p.id && p.name && p.group && p.what && !ids.has(p.id), 'product needs an id, name, group and what: ' + p.id); ids.add(p.id);
    assert.ok(fs.existsSync(path.join(REPO, 'tools/learn', p.img)), 'missing photo for ' + p.name);
  }
  const table = cat.sections.find((s) => s.type === 'table');
  for (const r of table.rows) assert.ok(ids.has(r.product), r.ref + ' points at a product that isn\'t listed: ' + r.product);
  // the repo is public: no costs or prices from the sheet
  assert.doesNotMatch(JSON.stringify(cat), /£|cost/i);
  // codes are for looking up only
  const codes = table.rows.map((r) => r.ref);
  const cards = L.cards(cat);
  assert.equal(new Set(cards.map((c) => c.id)).size, cards.length, 'two flashcards have the same id');
  for (const c of cards) for (const k of codes) assert.ok(!(c.front + ' ' + c.back).includes(k), 'a code in flashcard: ' + c.front);
  for (const q of cat.quiz) for (const k of codes) assert.ok(!(q.q + ' ' + q.options.join(' ') + ' ' + (q.explain || '')).includes(k), 'a code in question: ' + q.q);
  // every photo is a picture card and a picture question; a quiz has at most 4 photo questions when there are enough others
  assert.equal(cards.filter((c) => c.img).length, prods.length);
  for (const seed of [1, 2, 3]) assert.ok(L.quiz(cat, 10, seed).filter((q) => q.img).length <= 4);
});
