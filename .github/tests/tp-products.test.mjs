// Travis Perkins Products (tools/tp-products.html): the robot that collects products from travisperkins.co.uk
// (.github/tp-products/read.mjs and check.mjs) on real pages saved from the site and against a pretend site, the
// trade words in tools/tp-products/data/terms.json, and the game's rules (tools/tp-products/game.js).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { REPO, loadModule } from './load.mjs';
import {
  parseCategory, parseCategorySitemap, parseProductSitemap, leafCategories, brandsFrom, sameKind, kindList, choose, capFor,
  SKIP_CATEGORIES, RULES, PER_CATEGORY
} from '../tp-products/read.mjs';

const FX = path.join(REPO, '.github/tests/fixtures');
const fixture = (f) => fs.readFileSync(path.join(FX, f), 'utf8');
const PAGES = { foam: 'tp-category-foam.txt', hire: 'tp-category-hire.txt', sealants: 'tp-category-sealants.txt', timber: 'tp-category-treated-timber.txt' };
const page = (k) => parseCategory(fixture(PAGES[k]));
const G = loadModule('tools/tp-products/game.js');
const plain = (x) => JSON.parse(JSON.stringify(x));          // game.js runs in its own context: compare its answers as plain data
const TERMS = JSON.parse(fs.readFileSync(path.join(REPO, 'tools/tp-products/data/terms.json'), 'utf8'));
const RULES_C = G.compile(TERMS);
// every real category, with the ones above it (department/.../category), from the site maps
const CATEGORY_PATHS = fixture('tp-categories.txt').split('\n').filter((l) => l && !l.startsWith('#')).map((l) => l.split('/'));

/* ---------- reading the site (real pages saved through jina) ---------- */

test('a category page gives its name, where it sits, how many products, a guide and the listing', () => {
  const t = page('timber');
  assert.equal(t.name, 'Treated Timber');
  assert.deepEqual(t.path, ['Timber & Sheet Materials', 'Sawn Timber']);
  assert.equal(t.total, 267);
  assert.equal(t.tiles.length, 30);
  assert.match(t.blurb, /^Our range of treated timber is ideal/);
  assert.ok(t.blurb.length <= 351);
  assert.deepEqual(t.tiles[0], { code: '206905', name: '47mm x 100mm x 2.4m Regularised Treated Sawn Timber C24',
    img: 'https://dam-assets.apps.travisperkins.group/o50w9rk/GPID_1000190432_IMG_00.jpg', leaf: 'treated-timber' });
  for (const k of Object.keys(PAGES)) {
    const p = page(k);
    assert.ok(p.tiles.length > 0, k);
    assert.equal(new Set(p.tiles.map((x) => x.code)).size, p.tiles.length, k + ': each product once');
    for (const x of p.tiles) {
      assert.match(x.code, /^\d+$/);
      assert.ok(x.name && !/[\\*]|!\[/.test(x.name), k + ': a clean name: ' + x.name);
      assert.match(x.img, /^https:\/\/dam-assets\.apps\.travisperkins\.group\/[^?]+$/);
    }
  }
  assert.equal(page('foam').tiles.length, 14);                  // a category with fewer than 30
  assert.equal(page('foam').total, 14);
  assert.deepEqual(page('hire').path, []);                     // no breadcrumb on the hire pages
  assert.equal(page('hire').blurb, '');
});

test('a product with a NEW badge in the listing is still read', () => {
  const s = page('sealants');
  assert.ok(/\[NEW !\[Image/.test(fixture(PAGES.sealants)));
  assert.ok(s.tiles.some((x) => /^Evo Stik The Dog's White Adhesive & Sealant 290ml$/.test(x.name)));
  assert.equal(s.tiles.length, 30);
});

test('something that is not a page is reported, not read as an empty category', () => {
  assert.ok(parseCategory('').error);
  assert.ok(parseCategory('{"code":451,"message":"blocked"}').error);
  assert.ok(parseCategory('Title: x\n\nMarkdown Content:\nnothing here').error);
});

/* ---------- the site maps ---------- */

const CATS_XML = '<urlset>' + [
  ['timber-and-sheet-materials/sawn-timber/treated-timber', '1500002'],
  ['timber-and-sheet-materials/sawn-timber', '1500001'],
  ['fixings-and-adhesives/chemical-fixings-and-expanding-foam', '1500264'],
  ['fixings-and-adhesives/sealants/general-purpose-sealants', '1500266'],
  ['tool-hire/concreting-and-compaction-hire', '1514015'],
  ['clearance/treated-timber', '1574001'],
  ['decorating-and-interiors/paint/mixed-coloured-paint', '1574002']
].map(([p, c]) => `<url><loc>https://www.travisperkins.co.uk/product/${p}/c/${c}/</loc></url>`).join('') + '</urlset>';
const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const PRODUCTS_XML = '<urlset>' + Object.keys(PAGES).flatMap((k) => page(k).tiles.map((x) => `https://www.travisperkins.co.uk/${x.leaf}/${slug(x.name)}/p/${x.code}`))
  .concat(['https://www.travisperkins.co.uk/mixed-coloured-paint/dulux-trade-vinyl-matt-5l-egyptian-cotton/p/100203'])
  .map((u) => `<url><loc>${u}</loc></url>`).join('') + '</urlset>';

test('the site maps give the categories to read: where products live, the deepest address, no offers or paint colours', () => {
  const cats = parseCategorySitemap(CATS_XML), prods = parseProductSitemap(PRODUCTS_XML);
  assert.equal(cats.length, 7);
  assert.deepEqual(cats[0], { slug: 'treated-timber', path: ['timber-and-sheet-materials', 'sawn-timber', 'treated-timber'], code: '1500002',
    url: 'https://www.travisperkins.co.uk/product/timber-and-sheet-materials/sawn-timber/treated-timber/c/1500002/' });
  assert.equal(prods.length, 14 + 38 - 8 + 30 + 30 + 1 - 22 + 22);           // every listed product, and the paint one
  const leafs = leafCategories(cats, prods);
  assert.deepEqual(leafs.map((c) => c.slug).sort(), ['chemical-fixings-and-expanding-foam', 'concreting-and-compaction-hire', 'general-purpose-sealants', 'treated-timber']);
  assert.equal(leafs.find((c) => c.slug === 'treated-timber').url, 'https://www.travisperkins.co.uk/product/timber-and-sheet-materials/sawn-timber/treated-timber/c/1500002/');
  assert.ok(SKIP_CATEGORIES.has('mixed-coloured-paint') && SKIP_CATEGORIES.has('clearance'));
  // one from each department in turn
  assert.deepEqual(leafs.map((c) => c.dept), ['timber-and-sheet-materials', 'fixings-and-adhesives', 'tool-hire', 'fixings-and-adhesives']);
});

test('brands are the words that start many names and hardly appear anywhere else, and the word that always follows one', () => {
  const p = (s) => ({ slug: s });
  const list = ['wavin-osmaweld-bend-40mm', 'wavin-osmaweld-tee-40mm', 'wavin-osmaweld-pipe-3m', 'wavin-osmaweld-boss-40mm', 'wavin-osmasoil-pipe',
    'white-paint-1l', 'white-paint-5l', 'white-gloss', 'white-spirit', 'cement-mixer', 'paint-white-10l', 'marshalls-kerb', 'marshalls-flag', 'marshalls-edging', 'marshalls-sett']
    .map(p);
  assert.deepEqual(brandsFrom(list), ['marshalls', 'osmaweld', 'wavin']);       // "white" is a colour, not a brand
  assert.deepEqual(brandsFrom(list, { second: false }), ['marshalls', 'wavin']);
});

/* ---------- one of each kind ---------- */

test('other sizes and colours of the same thing count as the same kind; different things do not', () => {
  const brands = ['dulux', 'wavin', 'osmaweld', 'jg', 'speedfit', 'stanley', 'dewalt', 'paslode', 'axxys', 'deanta', 'roughneck', 'claremont'];
  const same = [
    ['47mm x 100mm x 2.4m Regularised Treated Sawn Timber C24', '47mm x 50mm x 4.8m Sawn Treated Timber Regularised'],
    ['Dulux Trade Vinyl Matt 5L Egyptian Cotton', 'Dulux Trade Vinyl Matt 5L Polished Pebble'],
    ['Dulux Trade Vinyl Matt 7.5L Pure Brilliant White', 'Dulux Trade Vinyl Matt Emulsion Paint 10L White'],
    ['Wavin OsmaWeld bend 87.5 degree 50mm white', 'Wavin OsmaWeld bend 45 degree 40mm white'],
    ['Arden Fluted D Handle With Backplate 160mm Matt Black', 'Didsbury Knurled D Handle 192mm Aged Brass'],
    ['Stanley Impact Safety Boots Honey Size 9', 'DeWalt Mentor Waterproof Safety Boot Wheat Size 8'],
    ['Cement Mixer Tip Up 110v', 'Cement Mixer Site 110V'],
    ['Mini Excavator 1.5T', 'Micro Excavator 0.8T']
  ];
  const different = [
    ['JG Speedfit reducing tee 22 x 22 x 15mm Pack 5', 'JG Speedfit 90° Equal Elbow Elbow 15mm'],
    ['JG Speedfit straight connector 15mm', 'JG Speedfit stop end 15mm'],
    ['Wavin OsmaWeld access plug 40mm white', 'Wavin OsmaWeld double socket 50mm white'],
    ['Claremont Knob Antique Bronze', 'Claremont Cup Handle 64mm Antique Bronze'],
    ['Apache Safety Dealer Boot Black Size 10', 'Stanley Impact Safety Boots Honey Size 9'],
    ['Roughneck 20oz Claw Hammer', 'Roughneck 4lb Club Hammer'],
    ['Axxys Newel Post 1.5m', 'Axxys Spindle 900mm'],
    ['Coping Flat 400 Bath 890 x 400 x 50', 'Plinth Bath 890 x 150 x 140'],
    ['Deanta Amalfi Prefinished Oak 1981mm x 610mm x 35mm', 'Treated Timber Gate Post 100 x 100 x 2400mm']
  ];
  for (const [a, b] of same) assert.ok(sameKind(a, b, brands), `${a} / ${b} should be the same kind`);
  for (const [a, b] of different) assert.ok(!sameKind(a, b, brands), `${a} / ${b} should be different kinds`);
  assert.deepEqual(kindList('T Hinge 150mm Black', []), ['t', 'hinge']);        // single letters stay
});

test('most categories keep 3 different things; categories of one thing in many styles keep 1 or 2', () => {
  assert.equal(PER_CATEGORY, 3);
  const caps = { 'oak-internal-doors': 1, 'internal-fire-doors': 1, 'upvc-windows': 1, 'velux-top-hung': 1, 'roof-window-flashings': 1,
    'ceramic-tiles': 1, 'laminate-worktops': 1, 'combi-gas-boilers': 1, 'double-panel-radiators': 1, 'facing-bricks': 2, 'emulsion-paints': 2,
    'sheds': 2, 'basin-taps': 2, 'kitchen-sinks': 2, 'hammers-and-mallets': 3, 'geotextiles': 3, 'clay-roof-tiles': 3, 'site-lighting': 3,
    'treated-timber': 3 };
  for (const [s, n] of Object.entries(caps)) assert.equal(capFor(s), n, s);
  assert.equal(capFor('oak-internal-doors', 5), 1);
  assert.equal(capFor('hammers-and-mallets', 2), 2);         // PER_CATEGORY set lower wins
  // every rule in FEWER names at least one real category (a typo would quietly do nothing)
  const src = fs.readFileSync(path.join(REPO, '.github/tp-products/read.mjs'), 'utf8');
  const fewer = /const FEWER = \[([\s\S]*?)\n\];/.exec(src)[1];
  const leaves = CATEGORY_PATHS.map((p) => p[p.length - 1]);
  for (const m of fewer.matchAll(/\[\/(.+?)\/, (\d)\]/g)) {
    for (const part of m[1].split('|')) {
      const re = new RegExp(part);
      assert.ok(leaves.some((l) => re.test(l)), `read.mjs FEWER: /${part}/ matches no category on the site`);
    }
  }
});

test('choosing a category\'s products: kept ones stay, repeats and the over-the-limit go, no photo = never picked', () => {
  const tiles = page('timber').tiles, brands = [];
  const first = choose(tiles, [], 3, brands, {});
  assert.equal(first.length, 3);
  for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) assert.ok(!sameKind(first[i].name, first[j].name, brands));
  assert.equal(first[0].code, tiles[0].code);                 // the site's own order: best sellers first
  // what's kept stays, even when an earlier product in the listing would do
  const keptLater = first.slice(1).map((x) => ({ code: x.code, name: x.name }));
  const again = choose(tiles, keptLater, 3, brands, {});
  assert.deepEqual(again.slice(0, 2).map((x) => x.code), keptLater.map((x) => x.code));
  // a kept product that's now a repeat goes
  const twin = tiles.find((x) => x.code !== first[0].code && sameKind(x.name, first[0].name, brands));
  const tidy = choose(tiles, [first[0], twin].map((x) => ({ code: x.code, name: x.name })), 3, brands, {});
  assert.ok(!tidy.some((x) => x.code === twin.code));
  assert.equal(tidy.length, 3);
  // no usable photo: the next kind takes its place
  const skip = choose(tiles, [], 3, brands, { [first[0].code]: 'no photo' });
  assert.ok(!skip.some((x) => x.code === first[0].code));
  assert.equal(skip.length, 3);
  // a lower limit
  assert.equal(choose(tiles, keptLater, 1, brands, {}).length, 1);
});

/* ---------- the robot, against a pretend site ---------- */

const BIG_JPEG = Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), Buffer.alloc(3000, 7)]);
const PLAIN_JPEG = Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), Buffer.alloc(600, 7)]);
const PAGE_OF = { '1500002': 'timber', '1500264': 'foam', '1500266': 'sealants', '1514015': 'hire' };

function pretendSite({ plain = [], missing = [], pages = 'ok' } = {}) {
  const hits = [];
  const server = http.createServer((req, res) => {
    const u = decodeURIComponent(req.url);
    hits.push(u);
    if (u === '/sitemap-categories.xml') return res.end(CATS_XML);
    if (u === '/sitemap-products-1.xml') return res.end(PRODUCTS_XML);
    if (u.startsWith('/dam/')) {
      const file = u.slice(5).split('?')[0];
      if (missing.some((m) => file.endsWith(m))) { res.statusCode = 404; return res.end('not found'); }
      if (/\.png$/i.test(file)) { res.setHeader('content-type', 'image/png'); return res.end(Buffer.from('\x89PNG\r\n\x1a\n' + 'x'.repeat(4000))); }
      res.setHeader('content-type', 'image/jpeg');
      return res.end(plain.some((m) => file.endsWith(m)) ? PLAIN_JPEG : BIG_JPEG);
    }
    if (u.startsWith('/relay/')) { res.setHeader('content-type', 'image/jpeg'); return res.end(BIG_JPEG); }
    const m = /^\/https:\/\/www\.travisperkins\.co\.uk\/product\/.+\/c\/(\d+)\/$/.exec(u);
    if (m && PAGE_OF[m[1]]) {
      if (pages === 'refused') { res.statusCode = 401; return res.end('{"code":401,"message":"bad IP reputation"}'); }
      return res.end(fixture(PAGES[PAGE_OF[m[1]]]));
    }
    res.statusCode = 500; res.end('the pretend site has no ' + u);
  });
  return new Promise((ok) => server.listen(0, '127.0.0.1', () => ok({ server, hits, port: server.address().port })));
}

function runRobot(dir, site, extra = {}) {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'tp-temp-'));
  const base = `http://127.0.0.1:${site.port}`;
  const env = { PATH: process.env.PATH, HOME: process.env.HOME, JINA_URL: base + '/', TP_SITE: base, DAM_URL: base + '/dam', RELAY_URL: base + '/relay/',
    GAP_MS: '20', PHOTO_GAP_MS: '1', PAUSE_MS: '50', RUNNER_TEMP: temp, GITHUB_STEP_SUMMARY: path.join(temp, 'summary.md'), ...extra };
  return new Promise((ok) => {
    const p = spawn(process.execPath, [path.join(REPO, '.github/tp-products/check.mjs')], { cwd: dir, env });
    let out = '';
    p.stdout.on('data', (d) => { out += d; });
    p.stderr.on('data', (d) => { out += d; });
    p.on('close', (code) => {
      const read = (f) => { try { return fs.readFileSync(path.join(temp, f), 'utf8'); } catch (e) { return ''; } };
      ok({ code, out, commit: read('tp-commit.txt'), summary: read('summary.md') });
      fs.rmSync(temp, { recursive: true, force: true });
    });
  });
}
const data = (dir, f) => JSON.parse(fs.readFileSync(path.join(dir, 'tools/tp-products/data', f), 'utf8'));
const photoOf = (dir, code) => path.join(dir, 'tools/tp-products/photos', code + '.jpg');
const writeData = (dir, f, j) => fs.writeFileSync(path.join(dir, 'tools/tp-products/data', f), JSON.stringify(j, null, 1));

test('the robot: a few different products from each category, with their photos, and a second run tidies to the rules', async () => {
  const brands = brandsFrom(parseProductSitemap(PRODUCTS_XML));
  const timber = page('timber').tiles;
  const wouldPick = choose(timber, [], capFor('treated-timber'), brands, {});
  const plainOne = wouldPick[0], missingOne = wouldPick[1];
  const site = await pretendSite({ plain: [plainOne.img.split('/').pop()], missing: [missingOne.img.split('/').pop()] });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'tp-robot-'));
  try {
    const run = await runRobot(dir, site);
    assert.equal(run.code, 0, run.out);
    const products = data(dir, 'products.json'), cats = data(dir, 'categories.json'), notes = data(dir, 'tiles.json');
    // what was read
    assert.equal(site.hits.filter((h) => h.startsWith('/https://')).length, 4, 'one page per category, no paint colours or offers');
    assert.deepEqual(Object.keys(cats.categories).sort(), ['chemical-fixings-and-expanding-foam', 'concreting-and-compaction-hire', 'general-purpose-sealants', 'treated-timber']);
    assert.deepEqual(cats.categories['treated-timber'].up, ['timber-and-sheet-materials', 'sawn-timber']);
    assert.equal(cats.categories['treated-timber'].name, 'Treated Timber');
    assert.equal(cats.categories['treated-timber'].total, 267);
    assert.equal(cats.departments['tool-hire'], 'Tool Hire');
    assert.equal(notes.rules, RULES);
    assert.equal(notes.categories['treated-timber'].tiles.length, 30);
    assert.ok(!notes.categories['treated-timber'].tiles[0][2].startsWith('http'), 'photo addresses kept short');
    // what was kept
    const byCat = {};
    for (const [code, p] of Object.entries(products.products)) (byCat[p.c] = byCat[p.c] || []).push({ code, ...p });
    for (const [c, list] of Object.entries(byCat)) {
      assert.ok(list.length <= capFor(c), c + ': ' + list.length);
      for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
        assert.ok(!sameKind(list[i].n, list[j].n, notes.brands), `${c}: ${list[i].n} / ${list[j].n} are the same kind`);
      }
      for (const p of list) {
        assert.equal(p.p, 1, p.n + ' has its photo');
        assert.ok(fs.statSync(photoOf(dir, p.code)).size >= 2000);
      }
    }
    assert.equal(byCat['treated-timber'].length, 3, 'two photos failed, so two more kinds were picked');
    assert.equal(notes.bad[plainOne.code], 'plain photo');
    assert.equal(notes.bad[missingOne.code], 'no photo');
    assert.ok(!products.products[plainOne.code] && !products.products[missingOne.code]);
    assert.ok(!fs.existsSync(photoOf(dir, plainOne.code)));
    // a .png on the image server comes through the relay as a JPEG
    const png = page('sealants').tiles.find((x) => /\.png$/i.test(x.img) && products.products[x.code]);
    assert.ok(png, 'a sealant with a .png photo was kept');
    assert.ok(site.hits.some((h) => h.startsWith('/relay/')));
    assert.equal(products.count, Object.keys(products.products).length);
    assert.match(run.commit, /^Travis Perkins products: \d+ new \(\d+ with photos, 4 of 4 categories read\) \[skip ci\]/);
    assert.match(run.summary, /read 4 category pages \(0 failed\)/);
    // the files have one entry per line (so each commit shows what changed)
    const lines = fs.readFileSync(path.join(dir, 'tools/tp-products/data/products.json'), 'utf8').split('\n');
    assert.equal(lines.filter((l) => /^ {4}"\d+": \{/.test(l)).length, Object.keys(products.products).length);

    // ---- the second run: rules changed since (an old copy of the lists) ----
    const kept = Object.entries(products.products);
    const foamKept = kept.find(([, p]) => p.c === 'chemical-fixings-and-expanding-foam')[0];
    fs.writeFileSync(photoOf(dir, foamKept), PLAIN_JPEG);                      // a plain photo saved before they were spotted
    const twin = timber.find((x) => !products.products[x.code] && !notes.bad[x.code] && byCat['treated-timber'].some((k) => sameKind(k.n, x.name, notes.brands)));
    products.products[twin.code] = { n: twin.name, c: 'treated-timber', at: '2026-12-01', p: 1 };     // a repeat the old rules let in
    fs.writeFileSync(photoOf(dir, twin.code), BIG_JPEG);
    products.products['100203'] = { n: 'Dulux Trade Vinyl Matt 5L Egyptian Cotton', c: 'mixed-coloured-paint', at: '2026-12-01', p: 1 };
    fs.writeFileSync(photoOf(dir, '100203'), BIG_JPEG);
    cats.categories['mixed-coloured-paint'] = { name: 'Mixed Coloured Paint', dept: 'decorating-and-interiors', path: ['Decorating & Interiors'], total: 900, at: '2026-12-01' };
    notes.categories['mixed-coloured-paint'] = { at: '2026-12-01', tiles: [['100203', 'Dulux Trade Vinyl Matt 5L Egyptian Cotton', 'x/paint.jpg']] };
    fs.writeFileSync(photoOf(dir, '999999'), BIG_JPEG);                           // a photo with no product
    notes.rules = RULES - 1;
    writeData(dir, 'products.json', products); writeData(dir, 'categories.json', cats); writeData(dir, 'tiles.json', notes);
    site.hits.length = 0;
    const run2 = await runRobot(dir, site);
    assert.equal(run2.code, 0, run2.out);
    const p2 = data(dir, 'products.json').products, c2 = data(dir, 'categories.json').categories, n2 = data(dir, 'tiles.json');
    assert.ok(site.hits.includes('/sitemap-categories.xml'), 'new rules: the site maps are read again');
    assert.equal(site.hits.filter((h) => h.startsWith('/https://')).length, 0, 'no pages read: they were read today');
    assert.ok(!p2['100203'] && !c2['mixed-coloured-paint'] && !n2.categories['mixed-coloured-paint'], 'paint colours taken off');
    assert.ok(!fs.existsSync(photoOf(dir, '100203')));
    assert.ok(!p2[twin.code] && !fs.existsSync(photoOf(dir, twin.code)), 'the repeat taken off');
    assert.ok(!p2[foamKept] && n2.bad[foamKept] === 'plain photo', 'the plain photo taken off');
    assert.equal(Object.values(p2).filter((p) => p.c === 'chemical-fixings-and-expanding-foam').length,
      kept.filter(([, p]) => p.c === 'chemical-fixings-and-expanding-foam').length, 'and another kind took its place');
    assert.ok(!fs.existsSync(photoOf(dir, '999999')), 'a photo with no product is removed');
    for (const code of Object.keys(p2)) assert.ok(fs.existsSync(photoOf(dir, code)), code + ' still has its photo');
    assert.match(run2.out, /Tidied what was there/);
  } finally {
    site.server.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('the robot: when jina turns it away it notes each failure, pauses, and finishes without losing anything', async () => {
  const site = await pretendSite({ pages: 'refused' });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'tp-robot-'));
  try {
    const run = await runRobot(dir, site);
    assert.equal(run.code, 0, run.out);
    const notes = data(dir, 'tiles.json');
    assert.equal(Object.keys(data(dir, 'products.json').products).length, 0);
    for (const n of Object.values(notes.categories)) {
      assert.equal(n.tries, 1);
      assert.match(n.why, /turned this server away \(HTTP 401\)/);
    }
    assert.match(run.summary, /read 0 category pages \(4 failed\).*1 pauses/);
    // the same day, nothing is tried again
    site.hits.length = 0;
    const again = await runRobot(dir, site);
    assert.equal(again.code, 0, again.out);
    assert.equal(site.hits.filter((h) => h.startsWith('/https://')).length, 0);
  } finally {
    site.server.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

/* ---------- the trade words (terms.json) ---------- */

const known = new Set(CATEGORY_PATHS.flat());
const item = (name, catPath) => {
  const parts = catPath.split('/');
  return { name, cat: parts[parts.length - 1], dept: parts[0], up: parts.slice(0, -1) };
};
const words = (name, catPath) => plain(G.termsFor(item(name, catPath), RULES_C).map((t) => t.t));
const catPathOf = (leaf) => CATEGORY_PATHS.find((p) => p[p.length - 1] === leaf).join('/');

test('every trade word rule is well formed and names real categories', () => {
  assert.ok(TERMS.rules.length >= 200);
  for (const r of TERMS.rules) {
    const what = r.t || JSON.stringify(r.sizes).slice(0, 40);
    assert.ok(r.t || r.sizes, 'a rule needs a word or sizes');
    assert.ok(r.say && r.why, what + ' needs say and why');
    if (r.name) new RegExp(r.name, 'i');
    if (r.not) new RegExp(r.not, 'i');
    for (const c of r.cats || []) assert.ok(known.has(c), `${what}: no category called ${c} on the site`);
    for (const k of Object.keys(r)) assert.ok(['t', 'say', 'why', 'also', 'cats', 'name', 'not', 'keep', 'sizes'].includes(k), `${what}: unknown field ${k}`);
    if (r.sizes) for (const [k, v] of Object.entries(r.sizes)) {
      const [lo, hi] = k.split('x').map(Number);
      assert.ok(lo <= hi, `${k}: smaller size first`);
      assert.match(v, /^[\d½¼¾]+x[\d½¼¾]+$/);
    }
  }
  // the user knows this one already (detailedfoil, 15 Dec 2026)
  assert.ok(!TERMS.rules.some((r) => /mastic/i.test(r.t || '') || (r.also || []).some((a) => /mastic/i.test(a))));
});

test('trade words fit the right products', () => {
  const tt = catPathOf('treated-timber');
  assert.deepEqual(words('47mm x 100mm x 2.4m Regularised Treated Sawn Timber C24', tt), ['tanalised', 'carcassing', '4x2']);
  assert.deepEqual(words('22mm x 150mm x 4.8m Green Treated Board', tt), ['tanalised', '6x1']);
  assert.ok(words('38mm x 89mm x 2.4m CLS Profile Kiln Dried Studwork Timber', catPathOf('cls-studwork-timber')).includes('4x2'));
  assert.ok(words('18mm x 2440mm x 1220mm Softwood Shuttering Plywood', catPathOf('plywood')).includes('8x4'));
  assert.deepEqual(words('Breaker M/D 110V', catPathOf('breaking-drilling-and-fixing-hire')), ['Kango', '110']);
  assert.ok(words('Reversible Plate Compactor', catPathOf('concreting-and-compaction-hire')).includes('wacker plate'));
  assert.ok(words('Everbuild Pink Grip 350ml', catPathOf('filling-and-grab-adhesives')).includes('No More Nails'));
  assert.ok(words('Kudox Type 22 600mm x 1400mm Double Panel Radiator White', catPathOf('double-panel-radiators')).includes('K2'));
  assert.ok(words('Rawlplug 40mm x 8mm Interset Cavity Fixings Qty 6', catPathOf('wall-fixings-and-wall-plugs')).includes('molly bolt'));
  assert.ok(words('Flush Prefinished Ash Fire Door 60min 1981mm x 533mm x 54mm', catPathOf('external-fire-doors')).includes('FD60'));
  assert.ok(!words('Flush Prefinished Ash Fire Door 60min 1981mm x 533mm x 54mm', catPathOf('external-fire-doors')).includes('FD30'));
  assert.ok(words('Bosch Cutting Disc Straight 115 x 22.2 x 1mm', catPathOf('grinding-and-cutting-discs')).includes('slitting discs'));
  // ... and not the wrong ones
  assert.deepEqual(words('Punk 115mm x 3mm Metal Cutting Disc', catPathOf('grinding-and-cutting-discs')), []);
  assert.ok(!words('Multipanel MPAPSA Classic Type 102 Angle Profile Satin Anodised 2.45m Length', catPathOf('bathroom-wall-panels')).length);
  assert.ok(!words('Ram Stop Cock Key RAM0169', catPathOf('plumbing-consumables')).includes('stopcock'));
  assert.ok(!words('Era Fortress British Standard 5 Lever Deadlock 64mm', catPathOf('mortice-locks')).includes('sashlock'));
  assert.ok(!words('Simpson Strong-Tie THM230/47 Mono Truss Hanger 47mm', catPathOf('joist-hangers')).includes('monobloc'));
  assert.ok(!words('4Trade Lightweight Filler 1L', catPathOf('fillers')).includes('Thermalite'));
  assert.ok(!words('Celotex PIR Insulation Board 2400mm x 1200mm x 50mm 62.5mm Overall', catPathOf('thermal-insulated-plasterboard')).includes('boiler suit'));
  assert.ok(!words('Maxam Pura Plus Quick Trigger Spray 1L', catPathOf('cleaners-and-wipes')).includes('riggers'));
  // a word already in the name isn't news, unless it's one that needs explaining
  assert.ok(!words('Wavin OsmaSoil Soil System Pipe 110mm', catPathOf('soil-pipe-and-fittings')).includes('soil pipe'));
  assert.deepEqual(words('Drayton RT212 TRV 15mm Angle & Lockshield', catPathOf('radiator-valves')), ['lockshield']);
});

test('the old inch sizes: timber in inches, sheets in feet', () => {
  assert.deepEqual(plain(G.dims('47mm x 100mm x 4.8m')), [47, 100, 4800]);
  assert.deepEqual(plain(G.dims('2440 x 1220 x 18mm')), [2440, 1220, 18]);
  const t = G.termsFor(item('47mm x 100mm x 2.4m Regularised Treated Sawn Timber C24', catPathOf('treated-timber')), RULES_C).find((x) => x.t === '4x2');
  assert.match(t.why, /47 x 100mm is about 4 by 2 inches/);
  assert.deepEqual(plain(t.also), ['4 by 2']);
});

/* ---------- the game ---------- */

function world(n = 40) {
  const products = { products: {}, brands: ['marshalls', 'wavin'] };
  const categories = { departments: { a: 'Dept A', b: 'Dept B', c: 'Dept C' }, categories: {} };
  const kinds = ['Hammer', 'Saw', 'Drill', 'Spade', 'Trowel', 'Level', 'Chisel', 'Bucket', 'Ladder', 'Rake'];
  for (let i = 0; i < n; i++) {
    const cat = 'cat' + (i % 8), dept = 'abc'[i % 3];
    categories.categories[cat] = categories.categories[cat] || { name: 'Category ' + (i % 8), dept, path: ['Dept ' + dept.toUpperCase()], up: [dept] };
    products.products[String(100000 + i)] = { n: (i % 4 === 0 ? 'Marshalls ' : '') + kinds[i % 10] + ' Number ' + i, c: cat, p: 1 };
  }
  products.products['999998'] = { n: 'No Photo Thing', c: 'cat1', p: 0 };
  products.products['999999'] = { n: 'Lost Category Thing', c: 'gone', p: 1 };
  products.products['200001'] = { n: '47mm x 100mm x 2.4m Regularised Treated Sawn Timber C24', c: 'treated-timber', p: 1 };
  products.products['200002'] = { n: 'Breaker M/D 110V', c: 'breaking-drilling-and-fixing-hire', p: 1 };
  products.products['200003'] = { n: 'Kudox Type 22 600mm x 1400mm Double Panel Radiator White', c: 'double-panel-radiators', p: 1 };
  products.products['200004'] = { n: 'Reversible Plate Compactor', c: 'concreting-and-compaction-hire', p: 1 };
  for (const [slug, p] of [['treated-timber', ['timber-and-sheet-materials', 'sawn-timber']], ['breaking-drilling-and-fixing-hire', ['tool-hire']],
    ['double-panel-radiators', ['heating', 'radiators-and-radiator-valves']], ['concreting-and-compaction-hire', ['tool-hire']]]) {
    categories.categories[slug] = { name: slug, dept: p[0], path: [p[0]], up: p };
  }
  return G.build(products, categories, TERMS);
}

test('the game\'s world: products with a photo and a known category, their trade words, departments', () => {
  const w = world();
  assert.equal(w.items.length, 44);
  assert.ok(!w.items.some((x) => x.code === '999998' || x.code === '999999'));
  assert.deepEqual(plain(w.items.find((x) => x.code === '200001').terms.map((t) => t.t)), ['tanalised', 'carcassing', '4x2']);
  assert.ok(w.termList.some((t) => t.t === 'Kango') && w.termList.some((t) => t.t === 'K2'));
  assert.ok(!w.termList.some((t) => t.t === '110'), 'explanations are not trade-word answers');
  assert.deepEqual(plain(w.depts.map((d) => d.slug).slice(0, 2)), ['timber-and-sheet-materials', 'heating']);
  assert.equal(w.depts.reduce((s, d) => s + d.count, 0), w.items.length);
  assert.ok(w.brands.marshalls);
});

test('every round has four different answers, one of them right', () => {
  const w = world();
  for (const kind of ['name', 'photo', 'zoom']) {
    for (let lvl = 1; lvl <= 10; lvl++) {
      for (const it of w.items) {
        const q = G.question(w, it, kind, lvl, lvl * 1000 + Number(it.code));
        assert.equal(q.options.length, 4, kind);
        const keys = q.options.map((o) => o.code || o.text);
        assert.equal(new Set(keys).size, 4, kind + ': four different answers');
        if (q.ask === 'trade' && kind !== 'photo') {
          assert.equal(q.options[q.answer].text, q.term.t);
          const mine = it.terms.map((t) => G.flat(t.t));
          q.options.forEach((o, i) => { if (i !== q.answer) assert.ok(!mine.includes(G.flat(o.text)), 'a wrong answer that is also right'); });
        } else {
          assert.equal(q.options[q.answer].code, it.code);
        }
        if (kind === 'photo' && q.ask === 'trade') {
          const key = G.flat(q.term.t);
          q.options.forEach((o, i) => { if (i !== q.answer) assert.ok(!o.item.terms.some((t) => G.flat(t.t) === key), 'another photo the trade word also fits'); });
        }
      }
    }
  }
  // trade questions do come up
  const kango = w.items.find((x) => x.code === '200002');
  let trade = 0;
  for (let s = 0; s < 200; s++) if (G.question(w, kango, 'name', 1, s).ask === 'trade') trade++;
  assert.ok(trade > 30 && trade < 110, trade + ' trade questions in 200');
  // a typing round has no options
  assert.equal(G.question(w, kango, 'type', 1, 1).options, undefined);
});

test('the choices get harder as you go up: other departments first, then the same department and category', () => {
  const w = world();
  const it = w.items.find((x) => x.code === '100001');
  const sameDept = (lvl) => {
    let n = 0;
    for (let s = 0; s < 50; s++) n += G.others(w, it, 3, lvl, G.rng(s)).filter((x) => x.dept === it.dept).length;
    return n;
  };
  assert.equal(sameDept(1), 0);
  assert.ok(sameDept(10) > sameDept(4));
});

test('typed answers: any word from the name, small slips allowed, brands half points, trade words count', () => {
  const w = world();
  const timber = w.items.find((x) => x.code === '200001'), kango = w.items.find((x) => x.code === '200002'), m = w.items.find((x) => /^Marshalls/.test(x.name));
  assert.deepEqual(plain(G.judgeTyped(w, timber, 'timber')), { ok: true, kind: 'name', word: 'timber', close: false });
  assert.ok(G.judgeTyped(w, timber, 'Treated').ok);
  assert.equal(G.judgeTyped(w, timber, 'regularized').close, true);           // a slip
  assert.equal(G.judgeTyped(w, timber, 'tmber').ok, true);
  assert.equal(G.judgeTyped(w, timber, 'tanalised').kind, 'trade');
  assert.equal(G.judgeTyped(w, timber, '4 by 2').kind, 'trade');
  assert.equal(G.judgeTyped(w, timber, '4x2').kind, 'trade');
  assert.equal(G.judgeTyped(w, kango, 'kango').kind, 'trade');
  assert.equal(G.judgeTyped(w, m, 'marshalls').kind, 'brand');
  assert.equal(G.judgeTyped(w, timber, 'wood').ok, false);
  assert.equal(G.judgeTyped(w, timber, 'mm').ok, false);                      // sizes and filler don't count
  assert.equal(G.judgeTyped(w, timber, '100').ok, false);
  assert.equal(G.judgeTyped(w, timber, 'x').ok, false);
  assert.equal(G.judgeTyped(w, timber, 'tim').ok, false);                     // too short to be a slip
  assert.equal(G.judgeTyped(w, timber, 'one two three four five').tooMany, true);
  assert.equal(G.judgeTyped(w, timber, '  ').empty, true);
  // part of a joined-up word
  const board = { name: 'Gyproc Wallboard Plasterboard 2400 x 1200', terms: [] };
  assert.ok(G.judgeTyped(w, board, 'plaster').ok);
  assert.ok(G.judgeTyped(w, board, 'board').ok);
  assert.equal(G.masked('Expanding Foam 750ml'), 'E•••••••• F••• 750ml');
});

test('the clock gets quicker with every promotion, and points add up', () => {
  for (const kind of ['name', 'photo', 'type', 'zoom']) {
    let last = Infinity;
    for (let lvl = 1; lvl <= G.RANKS.length; lvl++) {
      const t = G.timeLimit(kind, lvl);
      assert.ok(t <= last && t >= G.SPEED[kind].min, `${kind} level ${lvl}: ${t}`);
      last = t;
    }
    assert.ok(G.timeLimit(kind, 1) > G.timeLimit(kind, 8));
  }
  assert.equal(G.level(0), 1);
  assert.equal(G.level(G.PER_RANK), 2);
  assert.equal(G.rank(1000), 'Legend');
  assert.equal(G.multiplier(1), 1);
  assert.equal(G.multiplier(3), 2);
  assert.equal(G.multiplier(99), 5);
  assert.equal(G.points({ kind: 'name', left: 6, limit: 12, streak: 1 }), 150);
  assert.equal(G.points({ kind: 'name', left: 6, limit: 12, streak: 3 }), 300);
  assert.equal(G.points({ kind: 'type', left: 0, limit: 24, streak: 1, hints: 1 }), 75);
  assert.equal(G.points({ kind: 'type', left: 24, limit: 24, streak: 1, brand: true }), 125);
  assert.equal(G.points({ kind: 'zoom', zoomLeft: 1, streak: 1, trade: true }), 300);
});

test('the deck: new products and ones got wrong come up first, never two from one category in a row', () => {
  const w = world();
  const deck = G.makeDeck(w, null, {}, 7);
  assert.equal(deck.length, w.items.length);
  let together = 0;
  for (let i = 1; i < deck.length; i++) if (deck[i].cat === deck[i - 1].cat) together++;
  assert.ok(together <= 1, together + ' pairs from one category');
  // a department on its own
  const heat = G.makeDeck(w, ['heating'], {}, 1);
  assert.deepEqual(plain(heat.map((x) => x.code)), ['200003']);
  // got wrong 3 times comes up sooner, on average, than got right 5 times
  const progress = {}, wrongs = w.items.slice(0, 5).map((x) => x.code), rights = w.items.slice(5, 10).map((x) => x.code);
  wrongs.forEach((c) => { progress[c] = [0, 3]; });
  rights.forEach((c) => { progress[c] = [5, 0]; });
  let early = 0, late = 0;
  for (let s = 0; s < 40; s++) {
    const d = G.makeDeck(w, null, progress, s).map((x) => x.code);
    wrongs.forEach((c) => { early += d.indexOf(c); });
    rights.forEach((c) => { late += d.indexOf(c); });
  }
  assert.ok(early < late);
});

test('the high score table keeps the best ten', () => {
  let list = [];
  for (let i = 1; i <= 12; i++) list = G.addScore(list, { name: 'P' + i, score: i * 100, when: i }).list;
  assert.equal(list.length, G.TABLE);
  assert.equal(list[0].score, 1200);
  assert.equal(list[9].score, 300);
  assert.equal(G.madeTable(list, 250), false);
  assert.equal(G.madeTable(list, 350), true);
  assert.equal(G.madeTable([], 0), false);
  const r = G.addScore(list, { name: 'New', score: 1250, when: 99 });
  assert.equal(r.at, 0);
  assert.equal(G.addScore(list, { name: 'Low', score: 10, when: 99 }).at, -1);
  const p = G.record(G.record({}, 'A', true), 'A', false);
  assert.deepEqual(plain(p.A), [1, 1]);
});

test('"See it on TP" goes to the product\'s own page on travisperkins.co.uk, the way its site maps write it', () => {
  assert.equal(G.siteUrl({ code: '758775', name: 'Wavin OsmaWeld double socket 50mm white', cat: 'solvent-weld-waste-pipe' }),
    'https://www.travisperkins.co.uk/solvent-weld-waste-pipe/wavin-osmaweld-double-socket-50mm-white/p/758775');
  // & and + are spelt out, accents and other marks dropped, runs of anything else become one dash
  assert.equal(G.siteUrl({ code: '1', name: 'Nuts & Bolts + Washers (Pack of 10) – Café', cat: 'fixings' }),
    'https://www.travisperkins.co.uk/fixings/nuts-and-bolts-plus-washers-pack-of-10-cafe/p/1');
  assert.equal(G.siteUrl({ code: '2', name: '18 × 1.5m', cat: '' }), 'https://www.travisperkins.co.uk/18-1-5m/p/2');
  // the site finds a product by its code alone, so the address always ends with it
  assert.match(G.siteUrl({ code: '3' }), /\/p\/3$/);
});
