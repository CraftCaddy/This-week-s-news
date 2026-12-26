// Bay Area Beer Weekly click counting (Umami Cloud). No cookies, no names, no emails.
// OFF until ID is filled in. Paste the Website ID from Umami between the quotes.
(() => {
  const ID = '9c7f0fbc-64bf-4e87-aef8-e84fec8661b9';
  const params = new URL(location.href).searchParams;
  // Tony's own visits: open the site once with ?count=off (or ?count=on to undo) in each browser
  try {
    if (params.get('count') === 'off') localStorage.setItem('umami.disabled', '1');
    if (params.get('count') === 'on') localStorage.removeItem('umami.disabled');
  } catch (e) {}
  if (!ID) return;

  const page = /\/guild-demo\//.test(location.pathname) ? 'Guild demo' : /embed\.html$/.test(location.pathname) ? 'Website module' : /partners\.html$/.test(location.pathname) ? 'Partner page' : 'Public site';
  const s = document.createElement('script');
  s.defer = true; s.src = 'https://cloud.umami.is/script.js';
  s.dataset.websiteId = ID; s.dataset.tag = page; s.dataset.excludeSearch = 'true'; s.dataset.doNotTrack = 'true';
  document.head.appendChild(s);

  const own = el => el ? [...el.childNodes].filter(n => n.nodeType === 3 || n.tagName === 'A').map(n => n.textContent).join('').trim() : '';
  function describe(a) {
    const t = a.textContent.trim();
    let box;
    if (a.classList.contains('guild-link')) return ['Guild website', ''];
    if (a.classList.contains('bw-tickets')) return ['Beer Week tickets', '', a.dataset.where || ''];
    if (a.classList.contains('bw-official')) return ['Beer Week official site', '', a.dataset.where || ''];
    if (a.classList.contains('shop')) return ['Shop directions', a.dataset.brewery || '', a.dataset.shop || ''];
    if (a.classList.contains('dir')) return ['Directions', a.dataset.brewery || '', (a.querySelector('b') || {}).textContent || ''];
    if ((box = a.closest('.card'))) return [a.classList.contains('buy') ? 'Buy direct' : a.closest('.brew') ? 'Website' : 'Release details', own(box.querySelector('.brew'))];
    if ((box = a.closest('table.dir tr'))) return [t, own(box.querySelector('td.name > div > span:last-child'))];
    if ((box = a.closest('.event'))) return ['Event', box.dataset.brewery || ''];
    if ((box = a.closest('.std .row'))) return ['Event', box.dataset.brewery || ''];
    if (a.closest('.leaflet-popup') && a.closest('li')) return ['Website', t];
    if ((box = a.closest('.box li'))) return [a.classList.contains('buy') ? 'Buy direct' : box.querySelector('.dt') ? 'Event' : 'Release details', own(box.querySelector('.b'))];
    if (a.closest('.box .foot')) return ['Open full site', ''];
    return null;
  }
  // Tracking tags (UTM) on links to breweries and shops, added just before the link opens, so a brewery's own
  // store or website reports show the visit or order came from this site. Social, maps and ticket sites are left alone.
  const SKIP = /(^|\.)(instagram\.com|facebook\.com|fb\.me|x\.com|twitter\.com|threads\.net|tiktok\.com|youtube\.com|youtu\.be|google\.[a-z.]+|goo\.gl|apple\.com|openstreetmap\.org|eventbrite\.[a-z.]+|ovationtix\.com|buttondown\.com|bayareabeerweekly\.com|github\.io|leafletjs\.com|claude\.ai)$/i;
  const campaign = {'Guild demo': 'guild_demo', 'Website module': 'embed', 'Partner page': 'partners'}[page] || 'weekly_guide';
  const tagLink = e => {
    const a = e.target.closest && e.target.closest('a[href^="http"]');
    if (!a || a.dataset.tagged) return;
    try {
      const u = new URL(a.href);
      if (u.host === location.host || SKIP.test(u.hostname) || [...u.searchParams.keys()].some(k => /^utm_/i.test(k))) return;
      const d = describe(a), what = ((d && d[0]) || 'link').toLowerCase().replace(/[^a-z0-9]+/g, '_');
      u.searchParams.set('utm_source', 'bayareabeerweekly'); u.searchParams.set('utm_medium', 'referral');
      u.searchParams.set('utm_campaign', campaign); u.searchParams.set('utm_content', what);
      a.href = u.toString(); a.dataset.tagged = '1';
    } catch (err) {}
  };
  ['pointerdown', 'click', 'auxclick', 'contextmenu', 'keydown'].forEach(t => document.addEventListener(t, tagLink, true));

  const count = e => {
    if (e.type === 'auxclick' && e.button !== 1) return;
    const a = e.target.closest && e.target.closest('a[href^="http"]');
    const d = a && describe(a);
    if (d && d[0] && window.umami) window.umami.track(d[0], Object.assign(d[1] ? {brewery: d[1]} : {}, d[2] ? {location: d[2]} : {}));
  };
  document.addEventListener('click', count, true);
  document.addEventListener('auxclick', count, true);

  const note = () => { const f = document.querySelector('footer .wrap > div'); const c = f && f.querySelector('.credit'); if (c) c.insertAdjacentHTML('beforebegin', '<p>We count visits and link clicks, without cookies or personal details, to see what helps breweries.</p>'); else if (f) f.insertAdjacentHTML('beforeend', '<p>We count visits and link clicks, without cookies or personal details, to see what helps breweries.</p>'); };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', note) : note();
})();
