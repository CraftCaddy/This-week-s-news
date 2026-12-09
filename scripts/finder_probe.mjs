// Guild demo / retailers helper (manual, runs on GitHub Actions; results go to the 'taproom-candidates' branch).
// Opens each brewery's own store-finder page in a real browser and records what the finder widget loads
// (network requests, frame addresses, a screenshot), so the finder's results can be read for Bay Area ZIP codes.
import { chromium } from 'playwright';
import fs from 'fs';
const pages = {
  'headlands': 'https://www.headlandsbrewing.com/beer-finder',
  'drakes': 'https://drinkdrakes.com/beers/find/',
  'fathers': 'https://www.fathersbrewing.com/find-fathers',
  'east-brother': 'https://www.eastbrotherbeer.com/find-our-beer',
  'fort-point': 'https://fortpointbeer.com/pages/stockists',
  'alvarado': 'https://asb.beer/pages/findourbeer',
  'henhouse': 'https://henhousebrewing.com/beer-finder/',
  'otherwise': 'https://www.otherwisebrewing.com/where-to-buy',
  'russian-river': 'https://www.russianriverbrewing.com/find-our-beer/',
  'morgan-territory': 'https://www.morganterritorybrewing.com/beer-finder',
  'sante-adairius': 'https://rusticales.com/find-or-sell-our-beer/',
  'enterprise': 'https://my.atlist.com/map/d558042a-e1a5-4249-83ff-bae3c3a3b367?share=true',
};
const b = await chromium.launch();
fs.mkdirSync('finder', {recursive: true});
for (const [slug, url] of Object.entries(pages)) {
  const dir = `finder/${slug}`; fs.mkdirSync(dir, {recursive: true});
  const ctx = await b.newContext({viewport: {width: 1280, height: 1000}, userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'});
  const p = await ctx.newPage(); const log = [];
  p.on('request', r => { if (['xhr', 'fetch', 'document', 'script'].includes(r.resourceType())) log.push({type: r.resourceType(), method: r.method(), url: r.url(), post: (r.postData() || '').slice(0, 500)}); });
  const bodies = [];
  p.on('response', async r => { const t = r.request().resourceType(); if (!['xhr', 'fetch'].includes(t)) return; try { const txt = await r.text(); if (txt.length > 50) bodies.push({url: r.url(), status: r.status(), body: txt.slice(0, 20000)}); } catch {} });
  try {
    await p.goto(url, {waitUntil: 'domcontentloaded', timeout: 45000}); await p.waitForTimeout(12000);
    await p.screenshot({path: `${dir}/page.png`, fullPage: false});
    fs.writeFileSync(`${dir}/frames.json`, JSON.stringify(p.frames().map(f => f.url()), null, 1));
  } catch (e) { log.push({error: String(e).slice(0, 300)}); }
  fs.writeFileSync(`${dir}/requests.json`, JSON.stringify(log, null, 1));
  fs.writeFileSync(`${dir}/responses.json`, JSON.stringify(bodies, null, 1));
  console.log(slug, log.length, 'requests', bodies.length, 'responses');
  await ctx.close();
}
await b.close();
