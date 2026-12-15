// Temporary: saves what Travis Perkins pages look like straight from GitHub, to work out how to read them.
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.env.RAW_DIR || path.join(process.env.RUNNER_TEMP || '.', 'raw');
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const TP = 'https://www.travisperkins.co.uk';
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
const index = ['| file | answer | size | ms |', '|---|---|---|---|'];

async function grab(name, url, headers = {}) {
  const t0 = Date.now();
  let line;
  try {
    const res = await fetch(url, {
      headers: { 'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-GB,en;q=0.9', ...headers },
      redirect: 'follow', signal: AbortSignal.timeout(120000)
    });
    const body = Buffer.from(await res.arrayBuffer());
    fs.writeFileSync(path.join(OUT, name), body);
    line = `| ${name} | HTTP ${res.status} ${res.headers.get('content-type') || ''} | ${body.length} | ${Date.now() - t0} |`;
  } catch (e) {
    fs.writeFileSync(path.join(OUT, name), 'ERROR ' + String((e.cause && e.cause.code) || e.message));
    line = `| ${name} | error ${String((e.cause && e.cause.code) || e.message).slice(0, 80)} | 0 | ${Date.now() - t0} |`;
  }
  index.push(line);
  console.log(line, url);
  await sleep(3000);
}

await grab('sitemap-categories.xml', TP + '/sitemap-categories.xml');
await grab('sitemap-products-1.xml', TP + '/sitemap-products-1.xml');
await grab('sitemap-thematic-1.xml', TP + '/sitemap-thematic-1.xml');
await grab('tp.js', TP + '/react_ui/scripts/tp.53da9a81068195831977.js');
await grab('main.js', TP + '/react_ui/scripts/main.cc5a1e6763ad45073183.js');
await grab('tpplc.js', TP + '/react_ui/scripts/tpplc.5d3f768ab94bc8d5a44d.js');
fs.writeFileSync(path.join(OUT, 'index.md'), index.join('\n') + '\n');
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, index.join('\n') + '\n');
