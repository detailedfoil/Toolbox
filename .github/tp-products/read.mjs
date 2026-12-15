// Travis Perkins Products: reading travisperkins.co.uk for the learning game (tools/tp-products.html).
// Used by .github/tp-products/check.mjs (the robot) and .github/tests/tp-products.test.mjs.
//
//  - the site maps (sitemap-categories.xml, sitemap-products-1.xml) are the list of every category and product
//  - a category page, as jina reads it, gives its name, where it sits, a short guide and its first 30 products
//    (name, code, photo); see parseCategory
//  - choose keeps a few DIFFERENT products from a category: other sizes and colours of the same thing are left
//    out (detailedfoil, 15 Dec 2026: "I don't need every single size of each product and colour"; "different things
//    like tongue and groove, and then another one which is like a wooden door")

export const SITE = 'https://www.travisperkins.co.uk';
export const DAM = 'https://dam-assets.apps.travisperkins.group';
// Bump this when SKIP_CATEGORIES or the brand rules change: the robot then reads the site maps again on its next run
// (it otherwise reads them once a week) and takes off the products of any category it no longer reads.
export const RULES = 2;

// collections of offers rather than kinds of product, and paint colours (every product the same tin, its photo a
// plain square of the colour)
export const SKIP_CATEGORIES = new Set(['clearance', 'big-trade-deals', 'online-only', 'benchmarx-deals', 'trade-offers', 'discontinued-lines',
  'mixed-coloured-paint']);

/* How many different products to keep from a category. Most categories hold different kinds of thing (a hammer
   category has claw, club and sledge hammers), so 3. Some are one thing in many styles, colours and finishes (oak
   doors called Brixton, Amalfi and Cambridge; facing bricks; worktops): there one or two is plenty. */
export const PER_CATEGORY = 3;
const FEWER = [
  [/doors$|^garage-doors$|^wardrobe-doors/, 1],
  [/windows$|^velux-top-hung$|^roof-lanterns|flashings$|^velux-blinds$|^velux-sun-tunnels$/, 1],
  [/worktops$|^zenith$|^splashbacks$/, 1],
  [/flooring$|^spc-stone-polymer-composite$|^artificial-grass$|^wall-panelling$/, 1],
  [/radiators$|boilers$|^water-heaters$|^fires$/, 1],
  [/baths$|^bath-panels$|^shower-trays$|^bathroom-vanity-units$|^bathroom-mirrors$|^digital-showers$|enclosures$|^bath-screens$/, 1],
  [/block-paving$|^driveway-project-packs$|brick-slips|brick-slip-systems|^trellis-panels-and-screens$|^pendant-lighting$/, 1],
  [/^ceramic-tiles$|^porcelain-tiles$/, 1],
  [/^facing-bricks$|^engineering-bricks$|paving-slabs$|^walling$|^decorative-stones-and-gravel$|^garden-gates$|^driveway-gates$/, 2],
  [/^sheds$|^potting-sheds-and-greenhouses$|^log-cabins-and-summerhouses$|^garden-storage$|^garden-bars$|^fence-panels$/, 2],
  [/taps$|showers$|^toilets$|^basin-and-pedestals$|^bathroom-wall-panels$|^heated-towel-rails|^kitchen-sinks$/, 2],
  [/^emulsion-paints$|^ovens$|^hobs$|^refrigeration$|^dishwashers$|^laundry$|^range-cookers$|^wine-coolers$|^compact-and-warming-drawers$/, 2],
  [/^cooker-hoods-filters-and-vents$|^outdoor-lighting$|^cabinet-lighting$|^garden-furniture$|^planters-and-raised-beds$|cladding$|^arches-and-pergolas$/, 2]
];
export function capFor(slug, fallback = PER_CATEGORY) {
  for (const [re, n] of FEWER) if (re.test(slug)) return Math.min(n, fallback);
  return fallback;
}

// the order the departments are read in, one category from each in turn, so every department has products early on
export const DEPARTMENTS = ['building-materials', 'timber-and-sheet-materials', 'fixings-and-adhesives', 'tools-and-workwear', 'plumbing',
  'heating', 'gardens-and-landscaping', 'doors-windows-and-joinery', 'decorating-and-interiors', 'electrical-and-lighting', 'bathrooms',
  'tool-hire', 'benchmarx-kitchens'];

const unescape = (s) => String(s).replace(/\\([\\`*_{}\[\]()#+\-.!|])/g, '$1').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();

/* sitemap-categories.xml -> [{slug, path: [slugs...], code, url}] */
export function parseCategorySitemap(xml) {
  const out = [];
  for (const m of String(xml).matchAll(/<loc>\s*(https:\/\/www\.travisperkins\.co\.uk\/product\/([^<\s]+?)\/c\/(\d+)\/?)\s*<\/loc>/g)) {
    const path = m[2].split('/').filter(Boolean);
    out.push({ slug: path[path.length - 1], path, code: m[3], url: m[1].replace(/\/?$/, '/') });
  }
  return out;
}

/* sitemap-products-1.xml -> [{leaf, slug, code}] (the first part of a product's address is the category it lives in) */
export function parseProductSitemap(xml) {
  const out = [];
  for (const m of String(xml).matchAll(/<loc>\s*https:\/\/www\.travisperkins\.co\.uk\/([^/<\s]+)\/([^/<\s]+)\/p\/(\d+)\/?\s*<\/loc>/g)) {
    out.push({ leaf: m[1], slug: m[2], code: m[3] });
  }
  return out;
}

/* The categories worth reading: the ones products actually live in (the first part of their addresses), each
   with one address (the deepest, outside the offers), in the order to read them: one from each department in turn,
   bigger categories first within a department. */
export function leafCategories(cats, products) {
  const count = new Map();
  for (const p of products) count.set(p.leaf, (count.get(p.leaf) || 0) + 1);
  const best = new Map();
  for (const c of cats) {
    if (!count.has(c.slug) || SKIP_CATEGORIES.has(c.slug) || SKIP_CATEGORIES.has(c.path[0])) continue;
    const was = best.get(c.slug);
    if (!was || c.path.length > was.path.length) best.set(c.slug, c);
  }
  const byDept = new Map();
  for (const c of best.values()) {
    const d = c.path[0];
    if (!byDept.has(d)) byDept.set(d, []);
    byDept.get(d).push({ ...c, dept: d, products: count.get(c.slug) });
  }
  for (const list of byDept.values()) list.sort((a, b) => b.products - a.products || (a.slug < b.slug ? -1 : 1));
  const depts = [...DEPARTMENTS.filter((d) => byDept.has(d)), ...[...byDept.keys()].filter((d) => !DEPARTMENTS.includes(d)).sort()];
  const out = [];
  for (let i = 0; out.length < best.size; i++) for (const d of depts) { const c = byDept.get(d)[i]; if (c) out.push(c); }
  return out;
}

/* Words that start a lot of product names and hardly appear anywhere else are brands (Marshalls, Velux, 4TRADE...),
   and so is a word that nearly always comes straight after one (Richard BURBIDGE, JG SPEEDFIT, Heatrae SADIA, Wavin
   OSMAWELD: the second half of a brand, or its range). They're left out when deciding whether two products are the
   same kind of thing. { second: false } gives the first kind only: the makes, for the game. */
export function brandsFrom(products, { second = true } = {}) {
  const first = new Map(), any = new Map(), pairsAt = new Map();
  for (const p of products) {
    const toks = p.slug.split('-').filter(Boolean);
    if (!toks.length) continue;
    first.set(toks[0], (first.get(toks[0]) || 0) + 1);
    if (toks[1]) pairsAt.set(toks[0] + ' ' + toks[1], (pairsAt.get(toks[0] + ' ' + toks[1]) || 0) + 1);
    for (const t of new Set(toks)) any.set(t, (any.get(t) || 0) + 1);
  }
  const ok = (t) => !/\d/.test(t) && !NOT_BRANDS.has(t) && !DROP.has(t) && t.length > 1;
  const out = new Set();
  for (const [t, n] of first) if (n >= 4 && n / any.get(t) >= 0.8 && ok(t)) out.add(t);
  const firsts = new Set(out);
  if (second) for (const [pair, n] of pairsAt) {
    const [a, b] = pair.split(' ');
    if (firsts.has(a) && n >= 4 && n / any.get(b) >= 0.8 && ok(b)) out.add(b);
  }
  return [...out].sort();
}
const NOT_BRANDS = new Set(('flush internal external white black grey oak pine sawn treated double single large small heavy light standard ' +
  'premium trade pack set kit box bag round square flat half full mini multi universal pvc upvc galvanised stainless steel copper brass ' +
  'chrome plastic concrete clay natural rustic green brown red blue yellow orange silver gold solid wall base end colour cill filler ' +
  'larder breakfast modern slimline continuous appliance knurled pressure quick head rock alloy the classic glow ashlar customer dip ' +
  'extenal inclined underground vibrating flatpack').split(' '));

/* One category page as jina reads it -> {name, path: [names of the categories above it], total, blurb, tiles: [{code, name, img}]}
   or {error}. The tiles are the products in the listing (the first 30), in the site's own order. */
export function parseCategory(text) {
  const t = String(text || '');
  if (!/^Title:/m.test(t) && !/Markdown Content:/.test(t)) return { error: "jina didn't send a page" };
  const h = /^# (.+)$/m.exec(t);
  if (!h) return { error: 'no category heading on the page' };
  const name = unescape(h[1]);
  // the breadcrumb: the links from "Product" down to this category, just above its heading
  const before = t.slice(0, h.index);
  const start = before.lastIndexOf('[Product](' + SITE + '/product/c/1000000/)');
  const path = [];
  if (start >= 0) {
    for (const m of before.slice(start).matchAll(/^\[([^\]]+)\]\((https:\/\/www\.travisperkins\.co\.uk\/product\/[^)\s]+)\)\s*$/gm)) {
      if (m[1] !== 'Product') path.push(unescape(m[1]));
    }
  }
  const shown = /Showing \d+\D{1,3}\d+ items of (\d+)/.exec(t) || /^(\d+) items?$/m.exec(t);
  const total = shown ? Number(shown[1]) : null;
  // the listing: an image link to the product, its alt text being the product's name
  const after = t.slice(h.index);
  const end = after.search(/^## /m);
  const listing = end > 0 ? after.slice(0, end) : after;
  const tiles = [], seen = new Set();
  // a badge can come first inside the link ("[NEW ![Image 8: ...")
  const re = /\[(?:[^\[\]\n]{0,40}\s)?!\[Image \d+: ([\s\S]*?)\]\((https:\/\/dam-assets\.apps\.travisperkins\.group\/[^)\s?]+)(?:\?[^)\s]*)?\)\]\((https:\/\/www\.travisperkins\.co\.uk\/([^/)\s]+)\/[^/)\s]+\/p\/(\d+))\/?\)/g;
  for (const m of listing.matchAll(re)) {
    const code = m[5];
    if (seen.has(code)) continue;
    seen.add(code);
    tiles.push({ code, name: unescape(m[1]), img: m[2], leaf: m[4] });
  }
  // the first paragraph of "Learn more about ...", cut at a full stop near 350 characters
  let blurb = '';
  const lm = /^## Learn more about [^\n]*\n+([^\n#*][^\n]+)/m.exec(t);
  if (lm) blurb = trimTo(unescape(lm[1].replace(/\*\*\[([^\]]+)\]\([^)]*\)\*\*/g, '$1').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/\*\*/g, '')), 350);
  return { name, path, total, blurb, tiles };
}

export function trimTo(s, max) {
  if (s.length <= max) return s;
  const cut = s.slice(0, max);
  const stop = cut.lastIndexOf('. ');
  return stop > max * 0.4 ? cut.slice(0, stop + 1) : cut.replace(/\s+\S*$/, '') + '…';
}

/* What a product is: its name's words without sizes, amounts, codes, colours, brands and little words, plurals made
   singular, so "47mm x 100mm x 4.8m Regularised Treated Sawn Timber C24" and "47mm x 50mm x 4.8m Sawn Treated Timber
   Regularised" come out the same. Single letters stay ("D Handle", "T Hinge", "P Trap"). */
const DROP = new Set(('mm cm m km kg g ml l ltr ltrs litre litres liter in inch inches ft x by pack packs pk pcs pc piece pieces qty ' +
  'box boxes bag bags carton pallet tonne each set of and with for the a an to in on inc incl including plus or per approx ' +
  'white black grey gray anthracite charcoal brown red blue green yellow orange purple pink cream ivory magnolia beige buff sand ' +
  'stone natural clear translucent silver gold chrome nickel bronze satin matt matte gloss polished brushed graphite slate ' +
  'light dark mid small medium large xl xxl xxxl size sizes length lengths wide long short deep high tall left right hand lh rh ' +
  'new improved pro trade value only body single double twin duty heavy mini micro midi compact slim antique aged').split(' '));
const words = (name) => String(name).toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, ' ').split(' ').filter(Boolean);
export function stem(w) {
  if (w.length > 4 && /ies$/.test(w)) return w.slice(0, -3) + 'y';
  if (w.length > 4 && /(ss|x|z|ch|sh)es$/.test(w)) return w.slice(0, -2);
  if (w.length > 3 && /s$/.test(w) && !/(ss|us|is)$/.test(w)) return w.slice(0, -1);
  return w;
}
export function kindList(name, brands) {
  const b = brands instanceof Set ? brands : new Set(brands || []);
  return words(name).filter((w) => !/\d/.test(w) && !DROP.has(w) && !b.has(w)).map(stem);
}
export const kindWords = (name, brands) => new Set(kindList(name, brands));
const pairs = (list) => new Set(list.slice(1).map((w, i) => list[i] + ' ' + w));
const share = (a, b) => { for (const x of a) if (b.has(x)) return true; return false; };
const jaccard = (a, b) => {
  let both = 0;
  for (const w of a) if (b.has(w)) both++;
  const all = a.size + b.size - both;
  return all ? both / all : 1;
};
// two names that start with the same three words or more (brands, numbers and sizes left out), at least half of the
// shorter name: the same range in another colour ("Dulux Trade Vinyl Matt 5L Egyptian Cotton" / "... Polished Pebble")
function samePrefix(a, b, brands) {
  const keep = (w) => !/\d/.test(w) && w !== 'x' && !brands.has(w);
  const wa = words(a).filter(keep), wb = words(b).filter(keep);
  let n = 0;
  while (n < wa.length && n < wb.length && stem(wa[n]) === stem(wb[n])) n++;
  return n >= 3 && n >= 0.5 * Math.min(wa.length, wb.length);
}
/* Two products are the same kind of thing when 2 in 5 of their words are shared, or two words side by side are
   ("Cement Mixer Tip Up 110v" and "Cement Mixer Site 110V"; "Claw Hammer" in two hammers' names; "D Handle"), or
   their names start the same for at least half their words (the same range in another colour or finish). */
export function sameKind(a, b, brands) {
  const bs = brands instanceof Set ? brands : new Set(brands || []);
  const la = kindList(a, bs), lb = kindList(b, bs);
  if (!la.length || !lb.length) return false;
  return jaccard(new Set(la), new Set(lb)) >= 0.4 || share(pairs(la), pairs(lb)) || samePrefix(a, b, bs);
}

/* Up to `cap` products from a category's listing that are different kinds of thing, in the listing's order (the
   site's own, best sellers near the top). `have` is the products already kept from that category: they count
   towards the cap, and new ones must differ from them too. */
export function pickKinds(tiles, have, cap, brands) {
  const b = brands instanceof Set ? brands : new Set(brands || []);
  const kept = (have || []).map((h) => h.name);
  const out = [];
  for (const t of tiles) {
    if (kept.length >= cap) break;
    if ((have || []).some((h) => h.code === t.code)) continue;
    if (!kindList(t.name, b).length) continue;
    if (kept.some((k) => sameKind(k, t.name, b))) continue;
    kept.push(t.name);
    out.push(t);
  }
  return out;
}

/* Which products a category should have, from its listing (`tiles`, the site's order) and what's kept already
   (`kept`: [{code, name}]): products already kept come first, so nothing is swapped for no reason, but a kept product
   that's now the same kind as an earlier one, or over the cap, goes. `bad` = codes with no usable photo, left out.
   -> [{code, name, img?}] in the order chosen */
export function choose(tiles, kept, cap, brands, bad) {
  const no = bad || {};
  const keptCodes = new Set(kept.map((k) => k.code));
  const order = [];
  for (const t of tiles) if (keptCodes.has(t.code)) order.push(t);
  for (const k of kept) if (!tiles.some((t) => t.code === k.code)) order.push(k);
  for (const t of tiles) if (!keptCodes.has(t.code)) order.push(t);
  return pickKinds(order.filter((t) => !no[t.code]), [], cap, brands);
}
