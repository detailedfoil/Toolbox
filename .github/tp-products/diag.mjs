// Temporary: reads a few Travis Perkins category pages through jina and tries their product photos at a small size,
// to work out the robot. Pages are several seconds apart.
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.env.RAW_DIR || path.join(process.env.RUNNER_TEMP || '.', 'raw');
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const TP = 'https://www.travisperkins.co.uk';
const index = ['| file | answer | size | ms |', '|---|---|---|---|'];

async function grab(name, url, headers = {}) {
  const t0 = Date.now();
  let line;
  try {
    const res = await fetch(url, { headers, signal: AbortSignal.timeout(120000) });
    const body = Buffer.from(await res.arrayBuffer());
    fs.writeFileSync(path.join(OUT, name), body);
    line = `| ${name} | HTTP ${res.status} ${res.headers.get('content-type') || ''} | ${body.length} | ${Date.now() - t0} |`;
  } catch (e) {
    fs.writeFileSync(path.join(OUT, name), 'ERROR ' + String((e.cause && e.cause.code) || e.message));
    line = `| ${name} | error ${String((e.cause && e.cause.code) || e.message).slice(0, 80)} | 0 | ${Date.now() - t0} |`;
  }
  index.push(line);
  console.log(line, url);
  await sleep(6000);
}

const IMG = 'https://dam-assets.apps.travisperkins.group/Nm92O/GPID_1000190436_IMG_00.jpg';
await grab('photo-400.jpg', IMG + '?width=400&height=400');
await grab('photo-wsrv.webp', 'https://wsrv.nl/?url=' + encodeURIComponent(IMG + '?width=800&height=800') + '&w=400&h=400&fit=inside&output=webp&q=70');
await grab('photo-wsrv.jpg', 'https://wsrv.nl/?url=' + encodeURIComponent(IMG + '?width=800&height=800') + '&w=400&h=400&fit=inside&output=jpg&q=72');
const cats = {
  sealants: '/product/fixings-and-adhesives/sealants/general-purpose-sealants/c/1500266/',
  sheds: '/product/gardens-and-landscaping/garden-buildings/sheds/c/1500134/',
  hire: '/product/tool-hire/concreting-and-compaction-hire/c/1514015/',
  hammers: '/product/tools-and-workwear/hand-tools/hammers-and-mallets/c/1500504/',
  foam: '/product/fixings-and-adhesives/chemical-fixings-and-expanding-foam/c/1500264/'
};
for (const [name, p] of Object.entries(cats)) await grab('cat-' + name + '.txt', 'https://r.jina.ai/' + TP + p);
fs.writeFileSync(path.join(OUT, 'index.md'), index.join('\n') + '\n');
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, index.join('\n') + '\n');
