// Temporary: reads a few Travis Perkins product pages through jina (the page reader the Screwfix robot uses), to see
// what comes back for their pages. Pages are a few seconds apart.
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
    const res = await fetch('https://r.jina.ai/' + url, { headers, signal: AbortSignal.timeout(120000) });
    const body = await res.text();
    fs.writeFileSync(path.join(OUT, name), body);
    line = `| ${name} | HTTP ${res.status} | ${body.length} | ${Date.now() - t0} |`;
  } catch (e) {
    fs.writeFileSync(path.join(OUT, name), 'ERROR ' + String((e.cause && e.cause.code) || e.message));
    line = `| ${name} | error ${String((e.cause && e.cause.code) || e.message).slice(0, 80)} | 0 | ${Date.now() - t0} |`;
  }
  index.push(line);
  console.log(line, url);
  await sleep(6000);
}

const pages = {
  timber: '/treated-timber/47mm-x-100mm-x-4-8m-regularised-treated-sawn-timber-c24/p/206910',
  sealant: '/general-purpose-sealants/evo-stik-trade-multi-purpose-silicone-sealant-clear-483422/p/431268',
  flooring: '/flooring-grade-chipboard/22mm-x-2400mm-x-600mm-egger-protect-tongue-and-groove-chipboard-flooring/p/165344',
  door: '/oak-internal-doors/travis-perkins-ash-veneer-hollow-core-door-1981-x-838-x-35mm/p/800114'
};
for (const [name, p] of Object.entries(pages)) await grab(name + '.txt', TP + p, { 'X-With-Images-Summary': 'true' });
await grab('timber-wait.txt', TP + pages.timber, { 'X-Timeout': '30' });
await grab('category.txt', TP + '/product/timber-and-sheet-materials/sawn-timber/treated-timber/c/1500002/', { 'X-With-Images-Summary': 'true' });
fs.writeFileSync(path.join(OUT, 'index.md'), index.join('\n') + '\n');
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, index.join('\n') + '\n');
