// Travis Perkins Products: the robot that collects products for the learning game (tools/tp-products.html).
// Run by .github/workflows/tp-products.yml, once a day. Built like the Product Search robot for screwfix.com
// (.github/product-search/check.mjs): slow, uneven, backs off when refused, saves as it goes.
//
//  1. The site maps (www.travisperkins.co.uk/sitemap-categories.xml and sitemap-products-1.xml, read straight from the
//     site at most once a week) say which categories hold products.
//  2. Each category page is read through jina (r.jina.ai, the page reader the Screwfix checks use), one about every
//     25 s (never evenly, a longer break every 30 to 50). A page gives the category's name, where it sits, a short
//     guide and its first 30 products.
//  3. From each category up to PER_CATEGORY different KINDS of product are kept (read.mjs pickKinds): other sizes and
//     colours of the same thing are left out (detailedfoil, 15 Dec 2026).
//  4. Each kept product's photo is fetched at 400 x 400 from the site's own image server and saved in the repo, so
//     phones get photos from the Toolbox itself.
//  Categories are read again after REREAD_DAYS, so new products keep being added; nothing is ever taken off.
//
// Writes (one entry per line, so each commit shows what changed):
//   tools/tp-products/data/products.json    {code: {n: name, c: category, p: 1 (photo saved), at}}   the game reads it
//   tools/tp-products/data/categories.json  {slug: {name, dept, path, total, blurb, at}}               the game reads it
//   tools/tp-products/data/tiles.json       what each category page listed when last read (the robot's own notes)
//   tools/tp-products/photos/<code>.jpg
//
// Env: LIMIT (category pages this run; none = no limit), RUN_MINUTES (stop starting new pages after this long, default
// 200), GAP_MS (default 25000), PER_CATEGORY (default 5), REREAD_DAYS (default 45), PAUSE_MS (the pause after failures,
// default an hour), JINA_API_KEY (optional: jina sometimes turns GitHub's servers away without one), and for the tests
// JINA_URL, TP_SITE, DAM_URL, RELAY_URL, PHOTO_GAP_MS.
import fs from 'node:fs';
import path from 'node:path';
import { parseCategory, parseCategorySitemap, parseProductSitemap, leafCategories, brandsFrom, pickKinds, SITE } from './read.mjs';

const ROOT = process.cwd();
const DATA = 'tools/tp-products/data';
const PHOTOS = 'tools/tp-products/photos';
const JINA = process.env.JINA_URL || 'https://r.jina.ai/';
const TP = process.env.TP_SITE || SITE;
const DAM = 'https://dam-assets.apps.travisperkins.group';
const DAM_URL = process.env.DAM_URL || DAM;
const RELAY = process.env.RELAY_URL || 'https://wsrv.nl/';
const GAP = Number(process.env.GAP_MS || 25000);
const PHOTO_GAP = Number(process.env.PHOTO_GAP_MS || Math.round(GAP / 15));
const PAUSE = Number(process.env.PAUSE_MS || 3600000);
const RUN_MS = Number(process.env.RUN_MINUTES || 200) * 60000;
const PER_CATEGORY = Number(process.env.PER_CATEGORY || 5);
const REREAD_DAYS = Number(process.env.REREAD_DAYS || 45);
const LIMIT = Number(process.env.LIMIT) > 0 ? Number(process.env.LIMIT) : Infinity;
const PHOTO_PX = 400;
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
function writeAll() {
  const withPhoto = Object.values(products).filter((p) => p.p).length;
  const order = (notes.list || []).map((c) => c.slug);
  const byOrder = (a, b) => (order.indexOf(a) - order.indexOf(b)) || (a < b ? -1 : 1);
  writeLines(DATA + '/products.json', { updated: new Date().toISOString(), count: withPhoto,
    note: 'Written by .github/tp-products/check.mjs. n = name on travisperkins.co.uk, c = its category (categories.json), p = photo saved in ../photos' },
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

/* the two site maps, straight from the site, at most once a week (2 requests) */
async function siteMaps() {
  if (notes.list && notes.list.length && daysSince(notes.mapsAt) < 7) return;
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
    notes.mapsAt = today;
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

const isJPEG = (b) => b.length > 300 && b[0] === 0xff && b[1] === 0xd8;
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

async function getPhoto(code, img, run) {
  const before = products[code] || {};
  const got = await photo(img);
  if (got.kind === 'found') {
    fs.writeFileSync(photoFile(code), got.bytes);
    products[code] = { ...before, p: 1 };
    delete products[code].pn; delete products[code].pat;
    run.photos++;
    return true;
  }
  products[code] = { ...before, pn: (before.pn || 0) + 1, pat: today };
  if (got.kind === 'fail') { run.photoFails++; log(`  ${code} PHOTO FAILED: ${got.why}`); return false; }
  run.noPhoto++;
  return true;
}
const wantsPhoto = (code) => {
  const p = products[code];
  if (!p) return false;
  if (p.p && fs.existsSync(photoFile(code))) return false;
  return (p.pn || 0) < 3 && (!p.pn || daysSince(p.pat) >= 3);
};

/* ---------- the run ---------- */

async function main() {
  await siteMaps();
  const run = { date: today, started: new Date().toISOString(), read: 0, failed: 0, added: 0, photos: 0, noPhoto: 0, photoFails: 0, pauses: 0, stopped: null, timeUp: false };
  const timeLeft = () => RUN_MS - (Date.now() - STARTED);
  const due = (c) => {
    const n = notes.categories[c.slug];
    if (!n || !n.at) return true;
    if (n.tiles) return daysSince(n.at) >= REREAD_DAYS;
    return (n.tries || 0) < 4 ? daysSince(n.at) >= 2 : daysSince(n.at) >= 30;
  };
  const todo = notes.list.filter(due).slice(0, LIMIT);
  log(`${todo.length} category pages to read, about ${GAP / 1000} s apart; ${Object.keys(products).length} products so far`);

  // photos still missing from earlier runs (a failed photo is tried again after 3 days, 3 goes)
  const imgOf = {};
  for (const n of Object.values(notes.categories)) for (const [code, , img] of (n.tiles || [])) imgOf[code] = img;
  for (const code of Object.keys(products).filter(wantsPhoto)) {
    if (!imgOf[code] || timeLeft() <= 0) continue;
    await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5)));
    await getPhoto(code, imgOf[code], run);
  }

  const taken = new Set(Object.keys(products));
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
      notes.categories[c.slug] = { at: today, tiles: pg.tiles.map((t) => [t.code, t.name, t.img]) };
      categories[c.slug] = { name: pg.name, dept: c.dept, path: pg.path.length ? pg.path : [DEPT_NAMES[c.dept] || c.dept], total: pg.total, blurb: pg.blurb || undefined, at: today };
      const have = Object.entries(products).filter(([, p]) => p.c === c.slug).map(([code, p]) => ({ code, name: p.n }));
      const fresh = pickKinds(pg.tiles.filter((t) => !taken.has(t.code)), have, PER_CATEGORY, notes.brands || []);
      for (const t of pg.tiles) if (products[t.code]) products[t.code].n = t.name;      // names can change on the site
      log(`  ${c.slug}: ${pg.tiles.length} listed of ${pg.total}, ${fresh.length} new kinds: ${fresh.map((t) => t.name).join(' | ')}`);
      for (const t of fresh) {
        taken.add(t.code);
        products[t.code] = { n: t.name, c: c.slug, at: today };
        run.added++;
        await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5)));
        await getPhoto(t.code, t.img, run);
      }
      for (const [code] of have) if (wantsPhoto(code)) {
        const t = pg.tiles.find((x) => x.code === code);
        if (t) { await sleep(Math.round(PHOTO_GAP * rand(0.7, 1.5))); await getPhoto(code, t.img, run); }
      }
    }
    if ((run.read + run.failed) % 10 === 0) writeAll();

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

  notes.lastRun = run;
  const withPhoto = writeAll();
  const read = Object.values(notes.categories).filter((n) => n.tiles).length;
  const summary = `Travis Perkins products: read ${run.read} category pages (${run.failed} failed), ${run.added} new products, ${run.photos} photos saved` +
    `${run.photoFails ? `, ${run.photoFails} photos failed` : ''}, ${run.pauses} pauses. ${withPhoto} products with photos from ${read} of ${notes.list.length} categories so far.` +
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
