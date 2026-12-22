// Keyline Products (the learning game in Product Learning, tools/kl-products.html): makes the game's files from the
// hand-kept list in list.json. keyline.co.uk has no pages for single products (only 16 range pages, looked at on
// 22 Dec 2026), so there is nothing for a robot to collect: the products are detailedfoil's own 55 Keyline products
// (tools/learn/data/keyline-products.json) and ones on travisperkins.co.uk (the same group) that fit Keyline's ranges.
//
//   node .github/kl-products/make.mjs            writes tools/kl-products/data/products.json and categories.json
//   node .github/kl-products/make.mjs --photos   also fetches photos that are missing, from the image server
//
// noTerms on a line = the TP trade words for its category don't fit it. `keyline` in the list = products shown on
// Keyline's own range pages: their photos are saved by hand and they link to the range. A product without a saved photo is left out of the game. To add one: add its line to list.json and push; the workflow
// kl-products.yml fetches the photo and runs this. A product already in the Travis Perkins game has its photo copied.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { DAM } from '../tp-products/read.mjs';

const { siteUrl } = createRequire(import.meta.url)('../../tools/tp-products/game.js');

const ROOT = process.env.KL_ROOT || path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const f = (p) => path.join(ROOT, p);
const read = (p) => JSON.parse(fs.readFileSync(f(p), 'utf8'));
const OUT = 'tools/kl-products';
const PLAIN = 2000;       // a 400 px photo smaller than this is a plain square, not a product
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
const isJPEG = (b) => b.length > 100 && b[0] === 0xff && b[1] === 0xd8;
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

const list = read('.github/kl-products/list.json');
const photo = (code) => f(`${OUT}/photos/${code}.jpg`);
fs.mkdirSync(f(OUT + '/photos'), { recursive: true });
fs.mkdirSync(f(OUT + '/data'), { recursive: true });

async function get(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA, Accept: 'image/*,*/*;q=0.8' }, signal: AbortSignal.timeout(30000) });
  return { status: r.status, body: Buffer.from(await r.arrayBuffer()) };
}
async function fetchPhoto(img) {
  const url = `${DAM}/${img}?width=400&height=400`;
  let r = await get(url);
  if (r.status === 200 && !isJPEG(r.body)) r = await get(`https://wsrv.nl/?url=${encodeURIComponent(url)}&w=400&h=400&fit=contain&bg=white&output=jpg&q=80`);
  if (r.status !== 200 || !isJPEG(r.body)) throw new Error('HTTP ' + r.status);
  if (r.body.length < PLAIN) throw new Error('a plain square, not a photo');
  return r.body;
}

// photos of products taken off the list
const listed = new Set(list.catalogue.map((p) => p.code + '.jpg'));
for (const name of fs.readdirSync(f(OUT + '/photos'))) if (/^\d+\.jpg$/.test(name) && !listed.has(name)) fs.unlinkSync(f(`${OUT}/photos/${name}`));

let failed = 0;
for (const p of list.catalogue) {
  if (fs.existsSync(photo(p.code))) continue;
  const tp = f(`tools/tp-products/photos/${p.code}.jpg`);
  if (fs.existsSync(tp)) { fs.copyFileSync(tp, photo(p.code)); continue; }
  if (!process.argv.includes('--photos')) continue;
  try { fs.writeFileSync(photo(p.code), await fetchPhoto(p.img)); console.log('photo', p.code, p.n); }
  catch (e) { failed++; console.log(`::warning title=Keyline product photo::${p.code} ${p.n}: ${e.message}`); }
  await sleep(1500 + Math.random() * 1500);
}

const products = {}, categories = {}, departments = {}, links = {};
// ('kl-' keeps a range from being taken for a TP category of the same name, like insulation, by the TP trade words)
for (const r of list.ranges) { departments['kl-' + r.slug] = r.name; links['kl-' + r.slug] = `https://www.keyline.co.uk/products/${r.slug}/c/${r.id}/`; }
// a category is one TP category inside one Keyline range; `up` holds the TP categories above it, for the trade words
const catOf = (range, like) => {
  const key = like ? `${range}/${like}` : 'kl-' + range, c = like && list.categories[like];
  if (like && !c) throw new Error('list.json has no category ' + like);
  categories[key] = { name: departments['kl-' + range], dept: 'kl-' + range, path: [departments['kl-' + range]], up: c ? [...c.up, like] : [] };
  return key;
};
const sheet = Object.fromEntries(read('tools/learn/data/keyline-products.json').sections.find((s) => s.type === 'products').items.map((p) => [p.id, p]));
for (const s of list.sheet) {
  const p = sheet[s.id];
  if (!p) throw new Error('not in keyline-products.json: ' + s.id);
  if (!departments['kl-' + s.range]) throw new Error('no range ' + s.range);
  products[s.id] = { n: p.name, c: catOf(s.range, s.like), p: 1, img: `learn/${p.img}`, d: p.what, u: 'learn.html#keyline-products/learn/products' };
}
for (const p of list.keyline) {
  if (!departments['kl-' + p.range]) throw new Error('no range ' + p.range);
  if (!fs.existsSync(photo(p.id))) throw new Error('no photo saved for ' + p.id);
  products[p.id] = { n: p.n, c: catOf(p.range), p: 1, d: p.what, u: links['kl-' + p.range] };
}
for (const p of list.catalogue) {
  if (!departments['kl-' + p.range]) throw new Error('no range ' + p.range);
  if (!fs.existsSync(photo(p.code))) { console.log('left out, no photo yet:', p.code, p.n); continue; }
  products[p.code] = { n: p.n, c: catOf(p.range, p.noTerms ? '' : p.cat), p: 1, d: p.what, u: siteUrl({ code: p.code, name: p.tp, cat: p.cat }) };
}
// the makes that start a name: typing only the make scores half in Type it
const brands = ['aco', 'marshalls', 'celcon', 'ibstock', 'celotex', 'kingspan', 'catnic', 'plasson', 'osmadrain', 'wavin', 'fernco', 'sika', 'visqueen', 'pavetuf', 'chillington', 'tensar', 'kooltherm', 'superfoil', 'cubis'];
const lines = (o) => '{\n' + Object.entries(o).map(([k, v]) => `    ${JSON.stringify(k)}: ${JSON.stringify(v)}`).join(',\n') + '\n  }';
fs.writeFileSync(f(OUT + '/data/products.json'), `{\n  "note": "Made by .github/kl-products/make.mjs from list.json: don't edit by hand. n = name, c = category, d = what it's for, u = its page on travisperkins.co.uk our notes or its range on keyline.co.uk, img = a photo that isn't in ../photos",\n  "brands": ${JSON.stringify(brands)},\n  "products": ${lines(products)}\n}\n`);
fs.writeFileSync(f(OUT + '/data/categories.json'), `{\n  "departments": ${lines(departments)},\n  "links": ${lines(links)},\n  "categories": ${lines(categories)}\n}\n`);
console.log(`${Object.keys(products).length} products${failed ? `, ${failed} photos failed` : ''}`);
