// Brewery release pages helper (manual, runs on GitHub Actions; results go to the 'taproom-candidates' branch).
// Tony asked on Dec 26, 2026 that every brewery's own "latest releases" page be checked for release pictures and buy links.
//   node scripts/release_pages.mjs probe   looks at every brewery's website and online store (data/breweries.json) and lists
//                                          links that may lead to a latest-releases, new-beer, beer shop or tap-list page
//                                          -> release-pages/probe.json
//   node scripts/release_pages.mjs read    opens every page in data/release_pages.json in a real browser, scrolls to the end
//                                          and saves its text, its pictures (alt | src | link | y) and a screenshot
//                                          -> release-pages/<slug>.txt, release-pages/<slug>.png, release-pages/index.json
// Never Untappd, BeerMenus or Eventbrite.
import { chromium } from 'playwright';
import fs from 'fs';

const mode = process.argv[2] || 'read';
const OUT = 'release-pages';
fs.mkdirSync(OUT, {recursive: true});
const BLOCKED = /untappd|beermenus|eventbrite/i;
const slug = s => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
const full = u => !u ? '' : /^https?:/i.test(u) ? u : 'https://' + u.replace(/^\/+/, '');
const load = (p, d) => { try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return d; } };

const b = await chromium.launch();
const ctx = await b.newContext({viewport: {width: 1280, height: 1200}, userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'});

// Age checks and similar first screens: click the "yes, I'm 21" button if there is one
async function pastGates(p) {
  for (const re of [/^\s*(yes|yes!|i am 21|i'm 21|i am over 21|21\+|enter|enter site|beer me|i'm of age|i am of age|yes, i am|yes i am)\b/i]) {
    for (const el of await p.$$('button, a, [role=button], input[type=button], input[type=submit]')) {
      try { const t = (await el.innerText().catch(() => '')) || (await el.getAttribute('value')) || ''; if (re.test(t) && t.length < 40 && await el.isVisible()) { await el.click({timeout: 3000}); await p.waitForTimeout(2500); return; } } catch {}
    }
  }
}
// Pages that only show their beers after a choice (Ghost Town's shop asks for a pickup taproom)
async function pastChoices(p) {
  for (const sel of ['text=PICKUP AT WEST OAKLAND', 'text=CONTINUE']) { const m = await p.$(sel); if (m) { try { await m.click(); await p.waitForTimeout(4000); } catch {} } }
}
async function open(p, url) {
  await p.goto(url, {waitUntil: 'commit', timeout: 60000}); await p.waitForTimeout(8000);
  await pastGates(p); await pastChoices(p);
}

if (mode === 'probe') {
  const breweries = (x => Array.isArray(x) ? x : x.breweries || [])(load('data/breweries.json', []));
  const KEY = /(latest|new)[ -]?(release|beer|arrival|drop)s?|just released|now available|fresh (beer|drop|release)|release|beer to go|to-?go|cans?\b|bottles?\b|shop|store|order( online)?|merch|tap ?list|on tap|our beers?|beers?\b|menu/i;
  const result = {};
  const queue = breweries.slice();
  async function worker() {
    for (let br; (br = queue.shift());) {
      const r = {website: full(br.website), store: full(br.store), links: [], pages: {}};
      for (const start of [r.website, r.store].filter(Boolean)) {
        const p = await ctx.newPage();  // a fresh tab for every site: a late redirect on the last site can't interrupt this one
        try {
          await open(p, start);
          const host = new URL(p.url()).hostname.replace(/^www\./, '');
          const links = await p.$$eval('a[href]', as => as.map(a => [(a.innerText || a.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60), a.href]));
          for (const [t, h] of links) {
            if (!h || BLOCKED.test(h) || /^(mailto|tel|javascript):/i.test(h) || /instagram|facebook|twitter|x\.com|tiktok|yelp|google|youtube/i.test(h)) continue;
            if (KEY.test(t) || KEY.test(h)) r.links.push([t, h.split('#')[0]]);
          }
          const imgs = await p.$$eval('img', els => els.filter(e => e.naturalWidth > 120).length);
          const prod = await p.$$eval('a[href] img', els => els.filter(e => /product|item|beer|menu/i.test((e.closest('a') || {}).href || '')).length);
          r.pages[p.url()] = {host, images: imgs, product_images: prod, title: (await p.title()).slice(0, 80)};
        } catch (e) { r.pages[start] = {error: String(e).slice(0, 160)}; }
        await p.close().catch(() => {});
      }
      const seen = new Set(); r.links = r.links.filter(([t, h]) => !seen.has(h) && seen.add(h)).slice(0, 40);
      result[br.name] = r; console.log(br.name, r.links.length);
    }
  }
  await Promise.all([worker(), worker(), worker(), worker()]);
  fs.writeFileSync(`${OUT}/probe.json`, JSON.stringify(result, null, 1));
} else {
  const pages = load('data/release_pages.json', {}).pages || {};
  const index = {};
  // a brewery can have one page or a list of pages
  const queue = Object.entries(pages).flatMap(([n, u]) => (Array.isArray(u) ? u : [u]).map((x, i) => [n, x, i])).filter(([, u]) => u && !BLOCKED.test(u));
  async function worker() {
    for (let item; (item = queue.shift());) {
      const [brewery, url, n] = item, s = slug(brewery) + (n ? '-' + (n + 1) : ''); let text = '';
      const p = await ctx.newPage();  // a fresh tab for every page
      try {
        await open(p, url);
        for (let i = 0; i < 20; i++) { await p.mouse.wheel(0, 2500); await p.waitForTimeout(600); }
        for (const sel of ['text=Show More', 'text=Load more', 'text=Show more beers', 'text=View more']) { const m = await p.$(sel); if (m) { try { await m.click(); await p.waitForTimeout(3000); } catch {} } }
        try { await p.screenshot({path: `${OUT}/${s}.png`, fullPage: true}); } catch {}
        text = await p.innerText('body');
        const imgs = await p.$$eval('img', els => els.map(e => [e.alt || '', e.currentSrc || e.src || e.dataset.src || '', (e.closest('a') || {}).href || '', Math.round(e.getBoundingClientRect().top + window.scrollY)].join(' | ')));
        text += '\n\n[images: alt | src | link | y position on page]\n' + imgs.join('\n');
        (index[brewery] = index[brewery] || []).push({url, final_url: p.url(), file: `${OUT}/${s}.txt`, screenshot: `${OUT}/${s}.png`, chars: text.length});
      } catch (e) { text = 'ERROR ' + String(e).slice(0, 300); (index[brewery] = index[brewery] || []).push({url, error: text}); }
      fs.writeFileSync(`${OUT}/${s}.txt`, `===== ${url}\n` + text); console.log(brewery, text.length);
      await p.close().catch(() => {});
    }
  }
  await Promise.all([worker(), worker(), worker()]);
  fs.writeFileSync(`${OUT}/index.json`, JSON.stringify(index, null, 1));
}
await b.close();
