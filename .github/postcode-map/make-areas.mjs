// Makes the Postcode Map game's map: tools/postcode-map/data/areas.json.
//
//   cd .github && npm ci && node postcode-map/make-areas.mjs /path/to/geojson
//
// The folder holds one file per postcode area (LU.geojson ...) from github.com/missinglink/uk-postcode-polygons
// (geojson/), which copies the postcode district maps attached to Wikipedia's "List of postcode districts in the United
// Kingdom" (OpenStreetMap data, ODbL / CC BY-SA). Download them with:
//   for a in $(node -e "console.log(Object.keys(require('./postcode-map/names.json')).join(' '))"); do
//     curl -s -o /path/to/geojson/$a.geojson https://raw.githubusercontent.com/missinglink/uk-postcode-polygons/master/geojson/$a.geojson; done
// Great Britain only: BT (Northern Ireland), the Isle of Man and the Channel Islands are left out (names.json lists the
// areas, with the place name each is named after).
//
// Each area's districts are joined into one shape, simplified to about 250 m and rounded to 3 decimals; islands under
// 3 km2 are dropped. Town names come from the Screwfix store list (tools/area-map/data/stores.json, the town part of each
// store's name) and ./cities.json (Natural Earth's big cities, public domain), used to say where a tap landed.
//
// areas.json: {areas: [{c: 'LU', n: 'Luton', s: MultiPolygon coordinates [lng, lat], l: [lng, lat] label point}],
//              towns: [[name, lng, lat], ...]}
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import pc from 'polygon-clipping';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const SRC = process.argv[2];
if (!SRC) { console.error('Give the folder of postcode area geojson files'); process.exit(1); }
const NAMES = JSON.parse(fs.readFileSync(path.join(HERE, 'names.json'), 'utf8'));
const CITIES = JSON.parse(fs.readFileSync(path.join(HERE, 'cities.json'), 'utf8'));
const STORES = JSON.parse(fs.readFileSync(path.join(ROOT, 'tools/area-map/data/stores.json'), 'utf8'));
const OUT = path.join(ROOT, 'tools/postcode-map/data/areas.json');

const D = Math.PI / 180;
const KX = Math.cos(54.5 * D) * 111.32, KY = 111.32; // km per degree near the middle of Britain
const r3 = (n) => Math.round(n * 1000) / 1000;

function polys(geom) {
  if (!geom) return [];
  if (geom.type === 'Polygon') return [geom.coordinates];
  if (geom.type === 'MultiPolygon') return geom.coordinates;
  if (geom.type === 'GeometryCollection') return geom.geometries.flatMap(polys);
  return [];
}
const flat = (ring) => ring.map((p) => [p[0], p[1]]);

function ringKm2(ring) {
  let a = 0;
  for (let i = 0; i < ring.length - 1; i++) a += ring[i][0] * KX * ring[i + 1][1] * KY - ring[i + 1][0] * KX * ring[i][1] * KY;
  return Math.abs(a / 2);
}

// Douglas-Peucker in km
function simplify(ring, tol) {
  const pts = ring.slice(0, -1);
  if (pts.length < 4) return ring;
  const keep = new Uint8Array(pts.length); keep[0] = 1; keep[pts.length - 1] = 1;
  const stack = [[0, pts.length - 1]];
  while (stack.length) {
    const [a, b] = stack.pop();
    const ax = pts[a][0] * KX, ay = pts[a][1] * KY, bx = pts[b][0] * KX, by = pts[b][1] * KY;
    const dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy;
    let best = -1, bi = -1;
    for (let i = a + 1; i < b; i++) {
      const px = pts[i][0] * KX - ax, py = pts[i][1] * KY - ay;
      let d;
      if (!len) d = Math.hypot(px, py);
      else { const t = Math.max(0, Math.min(1, (px * dx + py * dy) / len)); d = Math.hypot(px - t * dx, py - t * dy); }
      if (d > best) { best = d; bi = i; }
    }
    if (best > tol) { keep[bi] = 1; stack.push([a, bi], [bi, b]); }
  }
  const out = [];
  for (let i = 0; i < pts.length; i++) if (keep[i]) {
    const p = [r3(pts[i][0]), r3(pts[i][1])];
    const q = out[out.length - 1];
    if (!q || q[0] !== p[0] || q[1] !== p[1]) out.push(p);
  }
  out.push(out[0].slice());
  return out;
}

function inRing([x, y], ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
// the point inside a polygon furthest from its edges (grid search, then finer)
function labelPoint(poly) {
  const ring = poly[0];
  const xs = ring.map((p) => p[0]), ys = ring.map((p) => p[1]);
  const edgeDist = ([x, y]) => {
    let best = Infinity;
    for (const r of poly) for (let i = 0; i < r.length - 1; i++) {
      const ax = r[i][0] * KX, ay = r[i][1] * KY, bx = r[i + 1][0] * KX, by = r[i + 1][1] * KY;
      const px = x * KX, py = y * KY, dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
      const t = l ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l)) : 0;
      best = Math.min(best, Math.hypot(px - ax - t * dx, py - ay - t * dy));
    }
    return best;
  };
  const inside = (p) => inRing(p, ring) && !poly.slice(1).some((h) => inRing(p, h));
  let [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  let best = [(x0 + x1) / 2, (y0 + y1) / 2], bd = -1;
  for (let round = 0; round < 3; round++) {
    const N = 24, sx = (x1 - x0) / N, sy = (y1 - y0) / N;
    for (let i = 0; i <= N; i++) for (let j = 0; j <= N; j++) {
      const p = [x0 + i * sx, y0 + j * sy];
      if (!inside(p)) continue;
      const d = edgeDist(p);
      if (d > bd) { bd = d; best = p; }
    }
    [x0, x1, y0, y1] = [best[0] - sx * 2, best[0] + sx * 2, best[1] - sy * 2, best[1] + sy * 2];
  }
  return [r3(best[0]), r3(best[1])];
}

const areas = [];
for (const [code, name] of Object.entries(NAMES)) {
  const g = JSON.parse(fs.readFileSync(path.join(SRC, code + '.geojson'), 'utf8'));
  const parts = g.features.flatMap((f) => polys(f.geometry)).map((p) => [p.map(flat)]);
  // outer rings only: districts never have real holes, and a hole in one is another district of the same area
  const merged = pc.union(...parts.map((p) => [[p[0][0]]]));
  const shape = [];
  for (const poly of merged) {
    if (ringKm2(poly[0]) < 3) continue;
    const s = poly.map((r) => simplify(r, 0.25)).filter((r, i) => r.length >= 4 && (i === 0 || ringKm2(r) >= 3));
    if (s.length && s[0].length >= 4) shape.push(s);
  }
  shape.sort((a, b) => ringKm2(b[0]) - ringKm2(a[0]));
  areas.push({ c: code, n: name, s: shape, l: labelPoint(shape[0]) });
}

// towns: one per store town (the part of the name before " - "), big cities from Natural Earth on top
const tidy = { 'Ashbourne UK': 'Ashbourne', 'Hainault Works': 'Hainault', 'Cam and Dursley': 'Dursley' };
const drop = /BBC|Temporary/;
const towns = new Map();
for (const s of STORES) {
  if (/Ireland|Isle of Man/.test(s.country) || s.postcode.startsWith('BT')) continue;
  let n = s.name.split(' - ')[0].trim();
  if (drop.test(n)) continue;
  n = tidy[n] || n;
  const t = towns.get(n) || { n, x: 0, y: 0, k: 0 };
  t.x += s.lng; t.y += s.lat; t.k++;
  towns.set(n, t);
}
for (const c of CITIES) towns.set(c[0], { n: c[0], x: c[1], y: c[2], k: 1 });
const townList = [...towns.values()].map((t) => [t.n, r3(t.x / t.k), r3(t.y / t.k)]).sort((a, b) => a[0].localeCompare(b[0]));

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify({
  note: 'Made by .github/postcode-map/make-areas.mjs. Postcode area shapes from Wikipedia\'s postcode district maps (OpenStreetMap contributors, ODbL), simplified. Great Britain only.',
  areas, towns: townList,
}));
const pts = areas.reduce((n, a) => n + a.s.flat(2).length, 0);
console.log(`${areas.length} areas, ${pts} points, ${townList.length} towns, ${(fs.statSync(OUT).size / 1024).toFixed(0)} KB`);
