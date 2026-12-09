// Craft Caddy browser test.
// Opens the site like a visitor would, on a phone and a desktop screen, and fails if the
// page shows errors or doesn't show this week's content. Also feeds the page broken data
// on purpose to make sure it shows "update is delayed" instead of crashing.
//
//   SITE=https://craftcaddy.github.io/This-week-s-news/ node scripts/browser_test.mjs
// Screenshots go to ./screenshots, a Markdown report to browser-report.md.
import { chromium, devices } from 'playwright';
import fs from 'node:fs';

const SITE = (process.env.SITE || 'https://craftcaddy.github.io/This-week-s-news/').replace(/\/?$/, '/');
const pages = [
  { name: 'Public site', path: '' },
  { name: 'Guild demo', path: 'guild-demo/' },
  { name: 'Embed widget', path: 'embed.html' },
];
const screens = [
  { name: 'phone', opts: { ...devices['iPhone 13'] } },
  { name: 'desktop', opts: { viewport: { width: 1366, height: 900 } } },
];
const problems = [], notes = [];
fs.mkdirSync('screenshots', { recursive: true });
const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});

async function visit(p, s, { breakData = false } = {}) {
  const ctx = await browser.newContext({ ...s.opts, serviceWorkers: 'block' });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message || e)));
  page.on('console', m => { if (m.type() === 'error' && !/favicon|Failed to load resource/i.test(m.text())) errs.push(m.text()); });
  if (breakData) await page.route(/editions\/.*\.json/, r => r.fulfill({ status: 200, contentType: 'application/json', body: '{ this is not valid json' }));
  const label = `${p.name} (${s.name}${breakData ? ', broken data' : ''})`;
  let resp;
  try { resp = await page.goto(SITE + p.path, { waitUntil: 'networkidle', timeout: 45000 }); }
  catch (e) { problems.push(`${label}: page did not load (${e.message.split('\n')[0]})`); await ctx.close(); return; }
  if (!resp || resp.status() >= 400) problems.push(`${label}: page returned status ${resp && resp.status()}`);
  await page.waitForTimeout(1500);
  const text = await page.evaluate(() => document.body.innerText);
  const file = `screenshots/${p.name.replace(/\W+/g, '-').toLowerCase()}-${s.name}${breakData ? '-broken-data' : ''}.png`;
  await page.screenshot({ path: file, fullPage: false });
  if (p.path !== 'embed.html') {
    if (breakData) {
      if (!/update is delayed/i.test(text)) problems.push(`${label}: with broken data the page did not show the "update is delayed" message`);
      else notes.push(`${label}: correctly showed "update is delayed"`);
    } else {
      if (/update is delayed/i.test(text)) problems.push(`${label}: shows "update is delayed" — this week's data didn't load`);
      if (!/Week of/i.test(text)) problems.push(`${label}: no "Week of …" date at the top`);
      const cards = await page.locator('article, .card, .event').count();
      if (cards < 3) problems.push(`${label}: only ${cards} release/event items showed`);
      else notes.push(`${label}: ${cards} items showed`);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (s.name === 'phone' && overflow > 8) problems.push(`${label}: page is ${overflow}px wider than the phone screen (sideways scrolling)`);
    }
  }
  const realErrs = errs.filter(e => !(breakData && /json|Unexpected token|could not be loaded/i.test(e)));
  if (realErrs.length) problems.push(`${label}: page errors: ${[...new Set(realErrs)].slice(0, 3).join(' | ')}`);
  await ctx.close();
}

for (const p of pages) for (const s of screens) await visit(p, s);
for (const p of pages.filter(p => p.path !== 'embed.html')) await visit(p, screens[0], { breakData: true });
await browser.close();

const report = ['# Craft Caddy browser test', '', `Site: ${SITE}`, '',
  problems.length ? `**FAILED** with ${problems.length} problem(s):` : '**Passed.**', '',
  ...problems.map(x => `- ${x}`), '', '## Details', '', ...notes.map(x => `- ${x}`), ''].join('\n');
fs.writeFileSync('browser-report.md', report);
console.log(report);
process.exit(problems.length ? 1 : 0);
