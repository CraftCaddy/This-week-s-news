// Retailers helper (manual, runs on GitHub Actions; results go to the 'taproom-candidates' branch).
// Opens shops' and bars' own beer-list pages in a real browser (many lists load with JavaScript),
// scrolls to the end and saves the visible text to shop-lists/<slug>.txt, so member breweries can be matched.
import { chromium } from 'playwright';
import fs from 'fs';
const pages = {  // shops' own pages only (never Untappd or BeerMenus)
  'raleighs': 'https://www.raleighspub.com/',
  'ghost-town-shop': 'https://www.ghosttownbrewing.com/shop',  // brewery's own store (Tony, Dec 26, 2026): pick a pickup taproom so the beers load
  'parliament-draftbeer': 'https://www.parliamentbrewing.com/draftbeer',  // brewery's own beer page with pictures (Tony, Dec 26, 2026)
  'alvarado-latest': 'https://asb.beer/collections/latest-releases',  // brewery's own store, newest beers (Tony, Dec 26, 2026)
};
const imagePages = new Set(['ghost-town-shop', 'parliament-draftbeer', 'alvarado-latest']);  // also list their pictures (for release photos and buy links)
fs.mkdirSync('shop-lists', {recursive: true});
const b = await chromium.launch();
const ctx = await b.newContext({viewport: {width: 1280, height: 1200}, userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'});
for (const [slug, url] of Object.entries(pages)) {
  const p = await ctx.newPage(); let text = '';
  try {
    await p.goto(url, {waitUntil: 'commit', timeout: 90000}); await p.waitForTimeout(12000);
    for (const sel of ['text=PICKUP AT WEST OAKLAND', 'text=CONTINUE']) { const m = await p.$(sel); if (m) { try { await m.click(); await p.waitForTimeout(4000); } catch {} } }
    for (let i = 0; i < 25; i++) { await p.mouse.wheel(0, 2500); await p.waitForTimeout(700); }
    for (const sel of ['text=Show More', 'text=Load more', 'text=Show more beers']) { const m = await p.$(sel); if (m) { try { await m.click(); await p.waitForTimeout(3000); } catch {} } }
    try { await p.screenshot({path: `shop-lists/${slug}.png`, fullPage: true}); } catch {}  // tap lists that are pictures
    text = await p.innerText('body');
    if (imagePages.has(slug)) {
      const imgs = await p.$$eval('img', els => els.map(e => [e.alt || '', e.currentSrc || e.src || e.dataset.src || '', (e.closest('a') || {}).href || '', Math.round(e.getBoundingClientRect().top + window.scrollY)].join(' | ')));
      text += '\n\n[images: alt | src | link | y position on page]\n' + imgs.join('\n');
    }
    for (const f of p.frames()) { if (f !== p.mainFrame()) { try { text += '\n\n[frame ' + f.url() + ']\n' + await f.innerText('body'); } catch {} } }
  } catch (e) { text = 'ERROR ' + String(e).slice(0, 300); }
  fs.writeFileSync(`shop-lists/${slug}.txt`, text); console.log(slug, text.length);
  await p.close();
}
await b.close();
