// Temporary: saves what Travis Perkins pages look like through jina and straight from GitHub, to work out how to read them.
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.env.RAW_DIR || path.join(process.env.RUNNER_TEMP || '.', 'raw');
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const TP = 'https://www.travisperkins.co.uk';
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
const index = ['| file | answer | size | ms |', '|---|---|---|---|'];

async function grab(name, url, headers = {}, viaJina = true) {
  const t0 = Date.now();
  let line;
  try {
    const res = await fetch(viaJina ? 'https://r.jina.ai/' + url : url, {
      headers: viaJina ? headers : { 'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'en-GB,en;q=0.9', ...headers },
      redirect: 'follow', signal: AbortSignal.timeout(120000)
    });
    const body = await res.text();
    fs.writeFileSync(path.join(OUT, name), body);
    line = `| ${name} | HTTP ${res.status} ${res.headers.get('content-type') || ''} | ${body.length} | ${Date.now() - t0} |`;
  } catch (e) {
    fs.writeFileSync(path.join(OUT, name), 'ERROR ' + String((e.cause && e.cause.code) || e.message));
    line = `| ${name} | error ${String((e.cause && e.cause.code) || e.message).slice(0, 80)} | 0 | ${Date.now() - t0} |`;
  }
  index.push(line);
  console.log(line, url);
  await sleep(4000);
}

const CAT = TP + '/product/fixings-and-adhesives/sealants/general-purpose-sealants/c/1500266';
const PROD = TP + '/evo-stik-trade-multi-purpose-silicone-sealant-clear-483422/p/431268';
await grab('robots.direct.txt', TP + '/robots.txt', {}, false);
await grab('sitemap.direct.xml', TP + '/sitemap.xml', {}, false);
await grab('home.direct.html', TP + '/', {}, false);
await grab('cat.direct.html', CAT, {}, false);
await grab('prod.direct.html', PROD, {}, false);
await grab('home.jina.txt', TP + '/', { 'X-With-Links-Summary': 'true' });
await grab('cat.jina.txt', CAT, { 'X-With-Images-Summary': 'true', 'X-With-Links-Summary': 'true' });
await grab('cat.jina.html', CAT, { 'X-Return-Format': 'html' });
await grab('cat.jina-wait.txt', CAT, { 'X-Timeout': '25', 'X-With-Images-Summary': 'true' });
await grab('prod.jina.txt', PROD, { 'X-With-Images-Summary': 'true' });
await grab('prod.jina.html', PROD, { 'X-Return-Format': 'html' });
await grab('bare.jina.txt', TP + '/p/206910', { 'X-With-Images-Summary': 'true' });
await grab('robots.jina.txt', TP + '/robots.txt');
fs.writeFileSync(path.join(OUT, 'index.md'), index.join('\n') + '\n');
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, index.join('\n') + '\n');
