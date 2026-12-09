// Retailers helper (manual, runs on GitHub Actions; results go to the 'taproom-candidates' branch).
// Opens shops' and bars' own beer-list pages in a real browser (many lists load with JavaScript),
// scrolls to the end and saves the visible text to shop-lists/<slug>.txt, so member breweries can be matched.
import { chromium } from 'playwright';
import fs from 'fs';
const pages = {
  'toronado': 'https://www.toronado.com/index.html',
  'crafty-fox': 'https://craftyfoxsf.com/',
  'otb-campbell': 'https://www.outofthebarrelbeer.com/campbelltaplist',
  'otb-los-gatos': 'https://www.outofthebarrelbeer.com/losgatos-taplist',
  'ales-unlimited': 'https://www.alesunlimited.com/s/shop',
  'ale-tales-3': 'https://aletales.beer/collections/hoppy?page=3',
  'ale-tales-sour': 'https://aletales.beer/collections/all',
  'craft-alameda': 'https://untappd.com/v/craft-beer-and-wine/1679311',
};
fs.mkdirSync('shop-lists', {recursive: true});
const b = await chromium.launch();
const ctx = await b.newContext({viewport: {width: 1280, height: 1200}, userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'});
for (const [slug, url] of Object.entries(pages)) {
  const p = await ctx.newPage(); let text = '';
  try {
    await p.goto(url, {waitUntil: 'commit', timeout: 90000}); await p.waitForTimeout(12000);
    for (let i = 0; i < 25; i++) { await p.mouse.wheel(0, 2500); await p.waitForTimeout(700); }
    for (const sel of ['text=Show More', 'text=Load more', 'text=Show more beers']) { const m = await p.$(sel); if (m) { try { await m.click(); await p.waitForTimeout(3000); } catch {} } }
    text = await p.innerText('body');
    for (const f of p.frames()) { if (f !== p.mainFrame()) { try { text += '\n\n[frame ' + f.url() + ']\n' + await f.innerText('body'); } catch {} } }
  } catch (e) { text = 'ERROR ' + String(e).slice(0, 300); }
  fs.writeFileSync(`shop-lists/${slug}.txt`, text); console.log(slug, text.length);
  await p.close();
}
await b.close();
