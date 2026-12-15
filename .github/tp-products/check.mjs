// Travis Perkins Products: the robot that collects products for the learning game (tools/tp-products.html).
// Run by .github/workflows/tp-products.yml, once a day. Built like the Product Search robot for screwfix.com
// (.github/product-search/check.mjs): slow, uneven, backs off when refused, saves as it goes.
//
//  1. The site maps (www.travisperkins.co.uk/sitemap-categories.xml and sitemap-products-1.xml, read straight from the
//     site at most once a week) say which categories hold products.
//  2. Each category page is read through jina (r.jina.ai, the page reader the Screwfix checks use), one about every
//     25 s (never evenly, a longer break every 30 to 50). A page gives the category's name, where it sits, a short
//     guide and its first 30 products.
//  3. From each category a few different KINDS of product are kept (read.mjs choose: 3 from most categories, 1 or 2
//     where it's one thing in many styles, like doors and worktops): other sizes and colours of the same thing are
//     left out (detailedfoil, 15 Dec 2026).
//  4. Each kept product's photo is fetched at 400 x 400 from the site's own image server and saved in the repo, so
//     phones get photos from the Toolbox itself. A photo that's just a plain square (a paint colour) doesn't count.
//  Categories are read again after REREAD_DAYS, so new products keep being added. At the start of each run every
//  category is checked against the rules again, from the listing saved when it was read, so a change to the rules
//  in read.mjs tidies what's already there (a product now counted as the same kind as another is taken off).
//
// Writes (one entry per line, so each commit shows what changed):
//   tools/tp-products/data/products.json    {code: {n: name, c: category, p: 1 (photo saved), at}} and brands (the
//                                            makes that start a product's name)                     the game reads it
//   tools/tp-products/data/categories.json  {slug: {name, dept, path, total, blurb, at, up: [slugs above it]}}  the game reads it
//   tools/tp-products/data/tiles.json       what each category page listed when last read, and products with no
//                                            usable photo (the robot's own notes)
//   tools/tp-products/photos/<code>.jpg
//
// Env: LIMIT (category pages this run; none = no limit), RUN_MINUTES (stop starting new pages after this long, default
// 200), GAP_MS (default 25000), PER_CATEGORY (the most from one category, default 3), REREAD_DAYS (default 45),
// PAUSE_MS (the pause after failures, default an hour), JINA_API_KEY (optional: jina sometimes turns GitHub's servers
// away without one), and for the tests JINA_URL, TP_SITE, DAM_URL, RELAY_URL, PHOTO_GAP_MS.
import fs from 'node:fs';
import path from 'node:path';
import { parseCategory, parseCategorySitemap, parseProductSitemap, leafCategories, brandsFrom, choose, capFor, SITE, DAM, RULES, SKIP_CATEGORIES, PER_CATEGORY as CAP } from './read.mjs';

const ROOT = process.cwd();
const DATA = 'tools/tp-products/data';
const PHOTOS = 'tools/tp-products/photos';
const JINA = process.env.JINA_URL || 'https://r.jina.ai/';
const TP = process.env.TP_SITE || SITE;
const DAM_URL = process.env.DAM_URL || DAM;
const RELAY = process.env.RELAY_URL || 'https://wsrv.nl/';
const GAP = Number(process.env.GAP_MS || 25000);
const PHOTO_GAP = Number(process.env.PHOTO_GAP_MS || Math.round(GAP / 15));
const PAUSE = Number(process.env.PAUSE_MS || 3600000);
const RUN_MS = Number(process.env.RUN_MINUTES || 200) * 60000;
const PER_CATEGORY = Number(process.env.PER_CATEGORY || CAP);
const REREAD_DAYS = Number(process.env.REREAD_DAYS || 45);
const LIMIT = Number(process.env.LIMIT) > 0 ? Number(process.env.LIMIT) : Infinity;
const PHOTO_PX = 400;
const PLAIN = 2000;      // a 400 px photo smaller than this (bytes) is a plain square of colour, not a product
const FAILS_TO_PAUSE = 4, FAILS_AFTER_PAUSE = 2, MAX_PAUSES = 3;
const STARTED = Date.now();
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
const DEPT_NAMES = {
  'building-materials': 'Building Materials', 'timber-and-sheet-materials': 'Timber & Sheet Materials', 'fixings-and-adhesives': 'Fixings & Adhesives',
  'tools-and-workwear': 'Tools & Workwear', 'plumbing': 'Plumbing', 'heating': 'Heating', 'gardens-and-landscaping': 'Gardens & Landscaping',
  'doors-windows-and-joinery': 'Doors, Windows & Joinery', 'decorating-and-interiors': 'Decorating & Interiors',
  'electrical-and-lighting': 'Electrical & Lighting', 'bathrooms': 'Bathrooms', 'tool-hire': 'Tool Hire', 'benchmarx-kitchens': 'Benchmarx Kitchens'
};

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const log = (...a) => console.log(...a);
const rand = (lo, hi) => lo + Math.random() * (hi - lo);
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London' }).format(new Date());
const daysSince = (iso) => (Date.parse(today) - Date.parse(iso || '2000-01-01')) / 864e5;
const file = (f) => path.join(ROOT, f);
function readJSON(f, fallback) { try { return JSON.parse(fs.readFileSync(file(f), 'utf8')); } catch (e) { return fallback; } }
function annotate(kind, title, text) { console.log(`::${kind} title=${title}::${String(text).replace(/\r?\n/g, ' ')}`); }

const products = readJSON(DATA + '/products.json', {}).products || {};
const catsFile = readJSON(DATA + '/categories.json', {});
const categories = catsFile.categories || {};
const notes = readJSON(DATA + '/tiles.json', {});
notes.categories = notes.categories || {};
notes.bad = notes.bad || {};       // {code: why}: products with no usable photo, never picked
// photos are kept without the image server's address (it's the same for all of them)
const short = (img) => String(img).replace(DAM + '/', '');
const imgUrl = (img) => (/^https?:/.test(img) ? img : DAM + '/' + img);
for (const n of Object.values(notes.categories)) if (n.tiles) n.tiles = n.tiles.map(([code, name, img]) => [code, name, short(img)]);
fs.mkdirSync(file(PHOTOS), { recursive: true });
const photoFile = (code) => file(PHOTOS + '/' + code + '.jpg');

/* one entry per line */
function writeLines(f, head, key, obj, sort) {
  const keys = Object.keys(obj);
  if (sort) keys.sort(sort);
  const top = Object.entries(head).map(([k, v]) => `  ${JSON.stringify(k)}: ${JSON.stringify(v)}`);
  const lines = keys.map((k) => `    ${JSON.stringify(k)}: ${JSON.stringify(obj[k])}`);
  fs.mkdirSync(path.dirname(file(f)), { recursive: true });
  fs.writeFileSync(file(f) + '.tmp', `{\n${top.concat(`  ${JSON.stringify(key)}: {\n${lines.join(',\n')}\n  }`).join(',\n')}\n}\n`);
  fs.renameSync(file(f) + '.tmp', file(f));      // so the workflow can save a copy part-way through without catching it half written
}
// the categories above one, from its address: [department, ..., parent] (the trade words in terms.json can name any of them)
const upOf = (url) => { const m = /\/product\/(.+?)\/c\/\d+/.exec(url || ''); return m ? m[1].split('/').slice(0, -1) : []; };
function writeAll() {
  const withPhoto = Object.values(products).filter((p) => p.p).length;
  for (const c of notes.list || []) if (categories[c.slug]) categories[c.slug].up = upOf(c.url);
  const order = (notes.list || []).map((c) => c.slug);
  const byOrder = (a, b) => (order.indexOf(a) - order.indexOf(b)) || (a < b ? -1 : 1);
  const makers = new Set(notes.makers || []), brands = new Set();
  for (const p of Object.values(products)) {
    const first = String(p.n).toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)[0];
    if (makers.has(first)) brands.add(first);
  }
  writeLines(DATA + '/products.json', { updated: new Date().toISOString(), count: withPhoto,
    note: 'Written by .github/tp-products/check.mjs. n = name on travisperkins.co.uk, c = its category (categories.json), p = photo saved in ../photos. brands = makes that start a name',
    brands: [...brands].sort() },
  'products', products, (a, b) => (a < b ? -1 : 1));
  const depts = {};
  for (const c of Object.values(categories)) depts[c.dept] = DEPT_NAMES[c.dept] || c.path[0] || c.dept;
  writeLines(DATA + '/categories.json', { updated: new Date().toISOString(), departments: depts }, 'categories', categories, byOrder);
  const { categories: noted, ...head } = notes;
  writeLines(DATA + '/tiles.json', head, 'categories', noted, byOrder);
  return withPhoto;
}

/* ---------- reading ---------- */

async function get(url, headers, ms = 60000) {
  const res = await fetch(url, { headers, redirect: 'follow', signal: AbortSignal.timeout(ms) });
  return { status: res.status, body: Buffer.from(await res.arrayBuffer()), type: res.headers.get('content-type') || '' };
}

/* the two site maps, straight from the site, at most once a week (2 requests), and straight away when read.mjs RULES changes */
async function siteMaps() {
  if (notes.list && notes.list.length && daysSince(notes.mapsAt) < 7 && notes.rules === RULES) return;
  try {
    const h = { 'User-Agent': UA, 'Accept': 'application/xml,text/xml,*/*' };
    const c = await get(TP + '/sitemap-categories.xml', h);
    await sleep(Math.round(rand(2000, 5000) * (GAP / 25000)));
    const p = await get(TP + '/sitemap-products-1.xml', h, 120000);
    if (c.status !== 200 || p.status !== 200) throw new Error(`HTTP ${c.status} / ${p.status}`);
    const cats = parseCategorySitemap(c.body.toString('utf8')), prods = parseProductSitemap(p.body.toString('utf8'));
    if (!cats.length || !prods.length) throw new Error(`${cats.length} categories and ${prods.length} products in them`);
    notes.list = leafCategories(cats, prods).map((x) => ({ slug: x.slug, url: x.url, dept: x.dept, products: x.products }));
    notes.brands = brandsFrom(prods);
    notes.makers = brandsFrom(prods, { second: false });
    notes.mapsAt = today;
    notes.rules = RULES;
    log(`Site maps: ${prods.length} products in ${notes.list.length} categories`);
  } catch (e) {
    if (!notes.list || !notes.list.length) throw new Error("Couldn't read the site maps: " + e.message);
    annotate('warning', 'Travis Perkins site maps', `Couldn't read them (${e.message}); using last week's list.`);
  }
}

/* one category page through jina -> {kind: 'found', page} | {kind: 'limited', wait} | {kind: 'fail', why, blocked} */
async function readPage(url) {
  let r;
  const headers = {};
  if (process.env.JINA_API_KEY) headers.Authorization = 'Bearer ' + process.env.JINA_API_KEY;
  try { r = await get(JINA + url, headers, 120000); } catch (e) {
    return { kind: 'fail', why: 'jina: no answer (' + String((e.cause && e.cause.code) || e.message).slice(0, 80) + ')', blocked: true };
  }
  const text = r.body.toString('utf8');
  if (r.status === 429) {
    const m = /"retryAfter"\s*:\s*(\d+)/.exec(text.slice(0, 600));
    return { kind: 'limited', wait: Math.min(Math.max(m ? Number(m[1]) : 0, 10), 90) * 1000 };
  }
  // jina turns some of GitHub's servers away without a key ("bad IP reputation", 15 Dec 2026): the next run gets another server
  if (r.status === 401 || r.status === 403) return { kind: 'fail', why: `jina turned this server away (HTTP ${r.status})`, blocked: true };
  if (r.status !== 200) return { kind: 'fail', why: `jina: HTTP ${r.status}`, blocked: r.status >= 500 };
  const page = parseCategory(text);
  if (page.error) return { kind: 'fail', why: 'page: ' + page.error };
  if (!page.tiles.length) return { kind: 'fail', why: page.total === 0 ? 'no products in the category' : 'no products on the page' };
  return { kind: 'found', page };
}

const isJPEG = (b) => b.length > 100 && b[0] === 0xff && b[1] === 0xd8;
/* one photo at 400 x 400 from the site's image server; anything that isn't a JPEG goes through the image relay wsrv.nl to
   become one -> {kind: 'found', bytes} | {kind: 'none'} | {kind: 'fail', why} */
async function photo(img) {
  const own = img.replace(DAM, DAM_URL) + `?width=${PHOTO_PX}&height=${PHOTO_PX}`;
  const headers = { 'User-Agent': UA, 'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8' };
  let r;
  try { r = await get(own, headers, 30000); } catch (e) { return { kind: 'fail', why: 'image server: no answer' }; }
  if (r.status === 404 || r.status === 410) return { kind: 'none' };
  if (r.status !== 200) return { kind: 'fail', why: `image server: HTTP ${r.status}` };
  if (isJPEG(r.body)) return { kind: 'found', bytes: r.body };
  try {
    const via = `${RELAY}?url=${encodeURIComponent(img + `?width=${PHOTO_PX}&height=${PHOTO_PX}`)}&w=${PHOTO_PX}&h=${PHOTO_PX}&fit=contain&bg=white&output=jpg&q=80`;
    const w = await get(via, headers, 30000);
    if (w.status === 200 && isJPEG(w.body)) return { kind: 'found', bytes: w.body };
    return { kind: 'fail', why: `photo isn't a JPEG and the relay couldn't turn it into one (HTTP ${w.status})` };
  } catch (e) { return { kind: 'fail', why: 'image relay: no answer' }; }
}

/* -> 'ok' (saved), 'bad' (no usable photo: the product is taken off and never picked again) or 'later' (try again
   another day; after 3 goes it's 'bad' too) */
async function getPhoto(code, img, run) {
  const before = products[code] || {};
  const got = await photo(img);
  if (got.kind === 'found' && got.bytes.length >= PLAIN) {
    fs.writeFileSync(photoFile(code), got.bytes);
    products[code] = { ...before, p: 1 };
    delete products[code].pn; delete products[code].pat;
    run.photos++;
    return 'ok';
  }
  const tries = (before.pn || 0) + 1;
  if (got.kind === 'fail' && tries < 3) {
    products[code] = { ...before, pn: tries, pat: today };
    run.photoFails++;
    log(`  ${code} PHOTO FAILED: ${got.why}`);
    return 'later';
  }
  notes.bad[code] = got.kind === 'found' ? 'plain photo' : got.kind === 'none' ? 'no photo' : 'photo failed 3 times';
  log(`  ${code} left out: ${notes.bad[code]}`);
  drop(code);
  run.noPhoto++;
  return 'bad';
}
function drop(code) {
  delete products[code];
  try { fs.unlinkSync(photoFile(code)); } catch (e) { /* there wasn't one */ }
}
const wantsPhoto = (code) => {
  const p = products[code];
  if (!p) return false;
  if (p.p && fs.existsSync(photoFile(code))) return false;
  return !p.pn || daysSince(p.pat) >= 3;
};
const keptIn = (slug) => Object.entries(products).filter(([, p]) => p.c === slug).map(([code, p]) => ({ code, name: p.n }));
const tilesOf = (n) => (n.tiles || []).map(([code, name, img]) => ({ code, name, img }));

/* Bring one category's products in line with the rules (read.mjs choose), from its listing: products that no longer
   fit are taken off, new kinds are added with their photos. A product with no usable photo makes room for the next. */
async function settle(slug, tiles, run) {
  for (let round = 0; round < 4; round++) {
    const kept = keptIn(slug);
    const skip = { ...notes.bad };
    for (const [code, p] of Object.entries(products)) if (p.c !== slug) skip[code] = 'in another category';
    const want = choose(tiles, kept, capFor(slug, PER_CATEGORY), notes.brands || [], skip);
    const wanted = new Set(want.map((w) => w.code));
    for (const k of kept) if (!wanted.has(k.code)) { log(`  ${slug}: taking off ${k.code} ${k.name} (the same kind as another, or over the limit)`); drop(k.code); run.dropped++; }
    const fresh = want.filter((w) => !products[w.code]);
    if (!fresh.length) return;
    let lost = false;
    for (const w of fresh) {
      products[w.code] = { n: w.name, c: slug, at: today };
      run.added++;
      log(`  ${slug}: + ${w.code} ${w.name}`);
      await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5)));
      if ((await getPhoto(w.code, imgUrl(w.img), run)) === 'bad') { lost = true; run.added--; }
    }
    if (!lost) return;
  }
}

/* ---------- the run ---------- */

async function main() {
  await siteMaps();
  const run = { date: today, started: new Date().toISOString(), read: 0, failed: 0, added: 0, dropped: 0, photos: 0, noPhoto: 0, photoFails: 0, pauses: 0, stopped: null, timeUp: false };
  const timeLeft = () => RUN_MS - (Date.now() - STARTED);
  const due = (c) => {
    const n = notes.categories[c.slug];
    if (!n || !n.at) return true;
    if (n.tiles) return daysSince(n.at) >= REREAD_DAYS;
    return (n.tries || 0) < 4 ? daysSince(n.at) >= 2 : daysSince(n.at) >= 30;
  };
  // categories not read any more (read.mjs SKIP_CATEGORIES, like paint colours): their products are taken off
  notes.list = notes.list.filter((c) => !SKIP_CATEGORIES.has(c.slug));
  for (const slug of Object.keys(notes.categories)) if (SKIP_CATEGORIES.has(slug)) {
    const gone = keptIn(slug);
    for (const { code } of gone) drop(code);
    run.dropped += gone.length;
    delete notes.categories[slug]; delete categories[slug];
    log(`  ${slug}: not read any more, ${gone.length} products taken off`);
  }
  // photos saved before plain squares of colour were spotted
  for (const [code, p] of Object.entries(products)) {
    let size;
    try { size = fs.statSync(photoFile(code)).size; } catch (e) { continue; }
    if (p.p && size < PLAIN) { notes.bad[code] = 'plain photo'; log(`  ${code} left out: plain photo`); drop(code); run.noPhoto++; }
  }
  const todo = notes.list.filter(due).slice(0, LIMIT);
  log(`${todo.length} category pages to read, about ${GAP / 1000} s apart; ${Object.keys(products).length} products so far`);

  // photos still missing from earlier runs (a failed photo is tried again after 3 days, 3 goes)
  const imgOf = {};
  for (const n of Object.values(notes.categories)) for (const [code, , img] of (n.tiles || [])) imgOf[code] = img;
  for (const code of Object.keys(products).filter(wantsPhoto)) {
    if (!imgOf[code] || timeLeft() <= 0) continue;
    await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5)));
    await getPhoto(code, imgUrl(imgOf[code]), run);
  }
  // every category read before, against the rules as they are now (no pages read: the listings are saved)
  for (const [slug, n] of Object.entries(notes.categories)) {
    if (n.tiles && timeLeft() > 0) await settle(slug, tilesOf(n), run);
  }
  if (run.added || run.dropped) log(`Tidied what was there: ${run.added} added, ${run.dropped} taken off`);

  let fails = 0, pausesInARow = 0, lastWhy = '', next = Date.now(), sinceBreak = 0, breakAfter = Math.round(rand(30, 50));
  for (const c of todo) {
    if (timeLeft() <= 0) { run.timeUp = true; log('Time for this run is up; the next run carries on'); break; }
    await sleep(Math.max(0, next - Date.now()));
    if (++sinceBreak > breakAfter) {
      const rest = Math.round(rand(2, 5) * 60000 * (GAP / 25000));
      log(`  a break of ${Math.round(rest / 1000)} s`);
      await sleep(rest);
      sinceBreak = 0; breakAfter = Math.round(rand(30, 50));
    }
    next = Date.now() + Math.round(GAP * rand(0.7, 1.3));
    let got = await readPage(c.url);
    if (got.kind === 'limited') { log(`  jina said slow down: waiting ${got.wait / 1000} s`); await sleep(got.wait); got = await readPage(c.url); }
    if (got.kind === 'limited') got = { kind: 'fail', why: 'jina kept saying slow down (HTTP 429)', blocked: true };
    const was = notes.categories[c.slug] || {};
    if (got.kind !== 'found') {
      notes.categories[c.slug] = { ...was, at: today, tries: (was.tries || 0) + 1, why: got.why };
      run.failed++; lastWhy = got.why;
      log(`  ${c.slug} FAILED: ${got.why}`);
      if (got.blocked || !was.tiles) fails++;
    } else {
      const pg = got.page;
      fails = 0; pausesInARow = 0; run.read++;
      notes.categories[c.slug] = { at: today, tiles: pg.tiles.map((t) => [t.code, t.name, short(t.img)]) };
      categories[c.slug] = { name: pg.name, dept: c.dept, path: pg.path.length ? pg.path : [DEPT_NAMES[c.dept] || c.dept], total: pg.total, blurb: pg.blurb || undefined, at: today };
      for (const t of pg.tiles) if (products[t.code]) products[t.code].n = t.name;      // names can change on the site
      const before = keptIn(c.slug).length;
      log(`  ${c.slug}: ${pg.tiles.length} listed of ${pg.total}`);
      await settle(c.slug, tilesOf(notes.categories[c.slug]), run);
      if (keptIn(c.slug).length === before && !before) log(`  ${c.slug}: nothing kept`);
      for (const { code } of keptIn(c.slug)) if (wantsPhoto(code)) {
        const t = pg.tiles.find((x) => x.code === code);
        if (t) { await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5))); await getPhoto(code, t.img, run); }
      }
    }
    writeAll();      // after every page, so a copy saved part-way through matches the photos saved so far

    if (fails >= (pausesInARow ? FAILS_AFTER_PAUSE : FAILS_TO_PAUSE)) {
      if (pausesInARow >= MAX_PAUSES) { run.stopped = `${MAX_PAUSES} pauses of an hour and still failing (last: ${lastWhy})`; break; }
      const wait = Math.round(PAUSE * rand(1, 1.17));
      if (timeLeft() < wait) { run.timeUp = true; log(`${fails} failed in a row and this run is nearly out of time: the next run carries on`); break; }
      pausesInARow++; run.pauses++; fails = 0;
      log(`  ${FAILS_TO_PAUSE} or more failed in a row (last: ${lastWhy}): pausing for ${Math.round(wait / 60000)} minutes`);
      writeAll();
      await sleep(wait);
      next = Date.now();
    }
  }

  // photos whose product isn't kept (a run cut off between saving a photo and saving the list)
  for (const f of fs.readdirSync(file(PHOTOS))) {
    const code = f.replace(/\.jpg$/, '');
    if (!products[code]) { fs.unlinkSync(file(PHOTOS + '/' + f)); log(`  ${f}: no product, photo removed`); }
  }
  notes.lastRun = run;
  const withPhoto = writeAll();
  const read = Object.values(notes.categories).filter((n) => n.tiles).length;
  const summary = `Travis Perkins products: read ${run.read} category pages (${run.failed} failed), ${run.added} new products, ${run.photos} photos saved` +
    `${run.photoFails ? `, ${run.photoFails} photos failed` : ''}${run.noPhoto ? `, ${run.noPhoto} left out with no usable photo` : ''}` +
    `${run.dropped ? `, ${run.dropped} taken off (the same kind as another, or in a category not read any more)` : ''}, ${run.pauses} pauses. ${withPhoto} products with photos from ${read} of ${notes.list.length} categories so far.` +
    (run.stopped ? ` GAVE UP: ${run.stopped}.` : '');
  log(summary);
  if (process.env.RUNNER_TEMP) {
    fs.writeFileSync(path.join(process.env.RUNNER_TEMP, 'tp-commit.txt'),
      `Travis Perkins products: ${run.added} new (${withPhoto} with photos, ${read} of ${notes.list.length} categories read)${run.stopped ? ', gave up' : ''} [skip ci]\n`);
  }
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary + '\n');
  if (run.stopped) {
    annotate('error', 'Travis Perkins products gave up', run.stopped + '. The next run tries again.');
    process.exitCode = 1;
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
