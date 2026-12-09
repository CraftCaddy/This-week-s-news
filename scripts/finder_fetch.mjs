// Retailers helper (manual, runs on GitHub Actions; results go to the 'taproom-candidates' branch).
// Reads the store lists behind breweries' own store-finder pages: opens each page in a real browser and keeps
// the full list the finder loads (or asks the finder for a few Bay Area spots), saving it to finder-data/<slug>.json.
import { chromium } from 'playwright';
import fs from 'fs';
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36';
const SPOTS = [[37.7849, -122.4294, '94115'], [37.8044, -122.2712, '94612'], [37.8716, -122.2727, '94704'], [37.3337, -121.8907, '95113'],
  [37.5630, -122.3255, '94401'], [38.2324, -122.6367, '94952'], [37.9101, -122.0652, '94596'], [36.9741, -122.0308, '95060'], [38.4404, -122.7141, '95401'], [38.2975, -122.2869, '94559']];
fs.mkdirSync('finder-data', {recursive: true});
const b = await chromium.launch();
const ctx = await b.newContext({viewport: {width: 1280, height: 1000}, userAgent: UA});
const save = (slug, data) => { fs.writeFileSync(`finder-data/${slug}.json`, JSON.stringify(data)); console.log(slug, Array.isArray(data) ? data.length : Object.keys(data).length); };

// 1. Pages whose finder loads its whole list at once
const whole = {
  'alvarado': ['https://asb.beer/pages/findourbeer', /stockist\.co\/api\/v1\/u10857\/locations\/search/],
  'fort-point': ['https://fortpointbeer.com/pages/stockists', /stockist\.co\/api\/v1\/u15928\/locations\/search/],
  'henhouse': ['https://henhousebrewing.com/beer-finder/', /stockist\.co\/api\/v1\/map_63vzkw73\/locations\/search/],
  'russian-river': ['https://www.russianriverbrewing.com/find-our-beer/', /asl_load_stores/],
  'morgan-territory': ['https://www.morganterritorybrewing.com/beer-finder', /wpgmza\/v1\/features/],
  'otherwise': ['https://www.otherwisebrewing.com/where-to-buy', /\/api\/wheretofind/],
};
for (const [slug, [url, re]] of Object.entries(whole)) {
  const p = await ctx.newPage(); const got = [];
  p.on('response', async r => { if (re.test(r.url())) { try { got.push(await r.json()); } catch {} } });
  try { await p.goto(url, {waitUntil: 'commit', timeout: 90000}); await p.waitForTimeout(25000); } catch (e) { console.log(slug, 'error', String(e).slice(0, 200)); }
  // stockist: ask again centred on the Bay Area in case the first answer was cut short
  if (/stockist/.test(String(re)) && got.length) {
    const tag = String(re).match(/v1\\\/([a-z0-9_]+)/)[1];
    for (const [la, lo] of SPOTS) { try { got.push(await p.evaluate(async u => (await fetch(u)).json(), `https://stockist.co/api/v1/${tag}/locations/search?tag=${tag}&latitude=${la}&longitude=${lo}&filter_operator=and&distance=40&sort=distance`)); } catch {} }
  }
  save(slug, got); await p.close();
}

// 2. Sante Adairius (WP Store Locator answers 25 at a time around a point)
{ const p = await ctx.newPage(); const got = [];
  try { await p.goto('https://rusticales.com/find-or-sell-our-beer/', {waitUntil: 'domcontentloaded', timeout: 45000}); await p.waitForTimeout(5000);
    for (const [la, lo] of SPOTS) { try { got.push(await p.evaluate(async u => (await fetch(u)).json(), `https://rusticales.com/wp-admin/admin-ajax.php?action=store_search&lat=${la}&lng=${lo}&max_results=100&search_radius=25&distance_unit=mi`)); } catch (e) { console.log('sara', String(e).slice(0, 100)); } }
  } catch (e) { console.log('sante-adairius error', String(e).slice(0, 200)); }
  save('sante-adairius', got); await p.close(); }

// 3. VTinfo finders (Drake's, Headlands, East Brother, Fathers): type a ZIP code and keep the results
const vt = {
  'drakes': 'https://finder.vtinfo.com/finder/web/v2/iframe?custID=BRB&theme=bs-flatly&themeVersion=3',
  'headlands': 'https://finder.vtinfo.com/finder/web/v2/iframe?custID=S79&UUID=ZWSMQDSSUbcCib8UVFY3LTVztS3lO0HIkeAQ',
  'east-brother': 'https://finder.vtinfo.com/finder/web/v2/iframe?custID=ZD8&themeVersion=3&theme=bs-simplex',
  'fathers': 'https://finder.vtinfo.com/finder/web/v2/iframe?custID=C0J&XlMVP2ykwCyN4Z60v4hy0qV4jbdaaDa30ie2&themeVersion=3',
};
for (const [slug, url] of Object.entries(process.env.SKIP_VT ? {} : vt)) {
  const out = {};
  for (const [, , zip] of SPOTS) {
    const p = await ctx.newPage(); const bodies = [];
    p.on('response', async r => { if (r.request().method() === 'POST' && !/filterMenu/.test(r.url()) && /vtinfo/.test(r.url())) { try { bodies.push({url: r.url(), post: r.request().postData(), body: await r.text()}); } catch {} } });
    try {
      await p.goto(url, {waitUntil: 'domcontentloaded', timeout: 45000}); await p.waitForTimeout(4000);
      const input = await p.$('input[name="addr"], input[id*="addr" i], input[placeholder*="zip" i], input[placeholder*="address" i], input[type="search"], input[type="text"]');
      if (input) { await input.fill(zip); await input.press('Enter'); await p.waitForTimeout(8000); }
      const sub = await p.$('button[type="submit"], input[type="submit"], button:has-text("Search"), button:has-text("Find")');
      if (!bodies.length && sub) { await sub.click(); await p.waitForTimeout(8000); }
      out[zip] = {bodies, text: (await p.innerText('body')).slice(0, 30000)};
      if (zip === '94115') await p.screenshot({path: `finder-data/${slug}-94115.png`, fullPage: true});
    } catch (e) { out[zip] = {error: String(e).slice(0, 200)}; }
    await p.close();
  }
  save(slug, out);
}
await b.close();
