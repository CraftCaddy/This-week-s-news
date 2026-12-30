// Brewery websites, read every morning on GitHub Actions (.github/workflows/site-texts.yml), so the
// daily update can check them without fetching pages itself. For each brewery in data/breweries.json:
// its homepage, plus up to 3 of its own pages whose link mentions events, calendar, news, beers,
// on tap, releases or shop (answering "yes" to an age check; sites with a security check are not read). Saves the visible text to out/<slug>.txt and a summary to out/index.json;
// the workflow pushes out/ to the "site-texts" branch (not the live site).
import { chromium } from 'playwright';
import fs from 'fs';

const breweries = JSON.parse(fs.readFileSync('data/breweries.json', 'utf8'));
const MAX_CHARS = 25000, EXTRA_PAGES = 3, WORKERS = 4;
const WANT = /(event|calendar|happening|news|blog|beer|on-?tap|taplist|tap-list|release|shop|store|menu)/i;
const slug = s => s.toLowerCase().replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
fs.mkdirSync('out', {recursive: true});

const b = await chromium.launch();
const ctx = await b.newContext({viewport: {width: 1280, height: 1200}, userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'});

async function read(url) {
  const p = await ctx.newPage();
  try {
    await p.goto(url, {waitUntil: 'domcontentloaded', timeout: 45000});
    await p.waitForTimeout(4000);
    // Age check ("Are you 21 or older?"): answer yes, as every visitor does. Security checks are left alone.
    const body0 = await p.innerText('body').catch(() => '');
    if (/\b21\b/.test(body0) && /(years|age|old)/i.test(body0) && body0.length < 3000) {
      for (const sel of ['button:has-text("Yes")', 'a:has-text("Yes")', 'text=/^\\s*(yes|i am 21|i\'m 21|enter)\\b/i']) {
        const el = await p.$(sel); if (el) { try { await el.click(); await p.waitForTimeout(3000); break; } catch {} }
      }
    }
    for (let i = 0; i < 6; i++) { await p.mouse.wheel(0, 2500); await p.waitForTimeout(400); }
    let text = await p.innerText('body').catch(() => '');
    for (const f of p.frames()) {   // calendars and tap lists are often in frames
      if (f !== p.mainFrame()) { try { const t = await f.innerText('body'); if (t.trim()) text += `\n\n[frame ${f.url()}]\n` + t; } catch {} }
    }
    const host = new URL(p.url()).hostname.replace(/^www\./, '');
    const links = await p.$$eval('a[href]', as => as.map(a => [a.href, (a.innerText || '').trim()]));
    return {ok: true, url: p.url(), text: text.replace(/\n{3,}/g, '\n\n').slice(0, MAX_CHARS), host, links};
  } catch (e) {
    return {ok: false, url, error: String(e).slice(0, 200)};
  } finally { await p.close(); }
}

const index = {fetched_at: new Date().toISOString(), breweries: {}};
const queue = breweries.filter(x => x.website);
async function worker() {
  while (queue.length) {
    const br = queue.shift();
    // "site_pages" (optional): more start pages for a brewery whose news is on other sites, e.g. one site per location
    const starts = [br.website, ...(Array.isArray(br.site_pages) ? br.site_pages : [])].map(u => /^https?:/.test(u) ? u : 'https://' + u);
    const pages = [];
    for (const start of starts) {
    const home = await read(start);
    pages.push(home);
    if (home.ok) {
      const seen = new Set([home.url.split('#')[0]]), extra = [];
      for (const [href, label] of home.links) {
        let u; try { u = new URL(href); } catch { continue; }
        if (u.hostname.replace(/^www\./, '') !== home.host) continue;
        const key = u.href.split('#')[0];
        if (seen.has(key) || !(WANT.test(u.pathname) || WANT.test(label))) continue;
        seen.add(key); extra.push(key);
        if (extra.length >= EXTRA_PAGES) break;
      }
      for (const u of extra) pages.push(await read(u));
    }
    }
    const out = pages.map(pg => pg.ok ? `===== ${pg.url}\n${pg.text}` : `===== ${pg.url}\nCOULD NOT BE READ: ${pg.error}`).join('\n\n');
    const file = slug(br.name) + '.txt';
    fs.writeFileSync('out/' + file, out);
    index.breweries[br.name] = {file, pages: pages.map(pg => ({url: pg.url, ok: pg.ok, chars: pg.ok ? pg.text.length : 0}))};
    console.log(br.name, pages.map(pg => pg.ok ? 'ok' : 'FAILED').join(' '));
  }
}
await Promise.all(Array.from({length: WORKERS}, worker));
fs.writeFileSync('out/index.json', JSON.stringify(index, null, 1));
await b.close();
