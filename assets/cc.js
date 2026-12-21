// Bay Area Beer Weekly shared helpers: used by index.html, embed.html and partners.html
const CC = (() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const url = u => { if (!u) return ''; u = String(u).trim(); if (!/^https?:\/\//i.test(u)) u = 'https://' + u; return /^https:\/\/[^\s"<>\/]+\.[a-z]{2,}([\/?#][^\s"<>]*)?$/i.test(u) ? u : ''; };
  const ig = h => { h = String(h || '').replace(/^@/, '').trim(); return /^[A-Za-z0-9._]+$/.test(h) ? 'https://www.instagram.com/' + h + '/' : ''; };
  const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const DAYS = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
  const parseDate = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? new Date(+m[1], +m[2]-1, +m[3]) : null; };
  const longDate = d => d.toLocaleDateString('en-US', {month:'long', day:'numeric', year:'numeric'});
  const today = () => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  const REGIONS = [
    {id:'sf', name:'San Francisco', short:'SF'},
    {id:'eb', name:'East Bay', short:'East Bay'},
    {id:'nb', name:'North Bay', short:'North Bay'},
    {id:'sb', name:'Peninsula & South Bay', short:'Peninsula & South Bay'},
    {id:'sc', name:'Santa Cruz & Monterey', short:'Santa Cruz & Monterey'},
  ];
  const regionName = id => (REGIONS.find(r => r.id === id) || {}).name || '';
  const initials = n => String(n||'').replace(/[^A-Za-z0-9\s\/&-]/g,'').replace(/\b(Brewing|Brewery|Co\.?|Company|Beer|Beerworks|The)\b/gi,'').trim().split(/[\s/&-]+/).filter(Boolean).slice(0,2).map(w=>w[0]).join('').toUpperCase() || '?';
  const logoSrc = (b, base = '') => { const raw = b && b.logo; if (/^logos\/[\w.-]+\.(png|jpe?g|webp|svg)$/i.test(raw || '')) return base + raw; return url(raw); };
  const logo = (b, name, sz) => { const u = logoSrc(b); const n = esc(name); const st = sz ? ` style="--sz:${sz}px"` : '';
    return u ? `<span class="blogo${b && b.logo_dark ? ' dark' : ''}"${st}><img src="${u}" alt="${n} logo" loading="lazy" referrerpolicy="no-referrer" data-init="${esc(initials(name))}"></span>` : `<span class="blogo init"${st} aria-hidden="true">${esc(initials(name))}</span>`; };
  document.addEventListener('error', e => { const t = e.target; if (t.tagName === 'IMG' && t.dataset.init !== undefined) { const s = t.parentElement; s.classList.add('init'); s.textContent = t.dataset.init; } }, true);

  const getJSON = async (p, base = '') => (await fetch(base + p, {cache: 'no-cache'})).json();
  // Loads breweries, the edition list and one edition (the newest unless a file is given)
  async function load(base = '', file) {
    let breweries = [], editions = [], edition = {releases: [], events: []}, failed = false;
    try { breweries = await getJSON('data/breweries.json', base); } catch (e) { failed = true; }
    try { editions = (await getJSON('data/editions.json', base)).editions || []; } catch (e) { failed = true; }
    const f = file || (editions[0] && editions[0].file);
    if (f) { try { edition = await getJSON(f, base); if (!edition || !Array.isArray(edition.releases) || !Array.isArray(edition.events)) throw new Error('bad edition'); } catch (e) { failed = true; edition = {releases: [], events: []}; } }
    else failed = true;
    if (failed && typeof console !== 'undefined') console.warn('Bay Area Beer Weekly: this week\'s data could not be loaded');
    const byName = new Map((Array.isArray(breweries) ? breweries : []).map(b => [String(b.name || '').toLowerCase(), b]));
    const brew = n => byName.get(String(n || '').toLowerCase()) || null;
    return {breweries: Array.isArray(breweries) ? breweries : [], editions, edition, brew, failed};
  }
  // Start date for event windows: the edition date, or today if the edition is older
  const refDate = ed => { const d = parseDate(ed && ed.date) || today(); const t = today(); return d < t ? t : d; };
  const upcoming = (events, ref) => [...events].filter(e => { const d = parseDate(e.date); return !d || d >= ref; })
    .sort((a, b) => String(a.date).localeCompare(String(b.date)) || String(a.time).localeCompare(String(b.time)));
  const cleanLoc = e => (e.location && e.brewery && e.location.toLowerCase().startsWith(String(e.brewery).toLowerCase())) ? e.location.slice(e.brewery.length).replace(/^[,\s]+/, '') : (e.location || '');
  const abv = r => r.abv ? r.abv + (String(r.abv).includes('%') ? '' : '% ABV') : '';

  return {esc, url, ig, MONTHS, DAYS, parseDate, longDate, today, addDays, REGIONS, regionName, initials, logoSrc, logo, load, refDate, upcoming, cleanLoc, abv};
})();
