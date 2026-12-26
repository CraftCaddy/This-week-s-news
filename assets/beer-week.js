// SF Beer Week page: lists the events in this week's edition that fall on February 19-28, 2027.
// The daily update adds events to the edition as usual, so nothing here needs changing when breweries announce.
(async () => {
  const {esc, url, parseDate, addDays, today, logo, load, cleanLoc} = CC;
  const demo = document.body.classList.contains('demo'), base = demo ? '../../' : '../';
  const FIRST = new Date(2027, 1, 19), LAST = new Date(2027, 1, 28);
  const TICKETS = document.querySelector('.bw-tickets').href;
  const $ = s => document.querySelector(s), key = d => d.getDate();
  const maps = q => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(q);

  if (today() > FIRST) document.querySelectorAll('.hero .bw-tickets').forEach(a => a.hidden = true);
  if (today() > LAST) $('#about').textContent = 'SF Beer Week 2027 has ended.';

  const data = await load(base);
  const inWeek = data.edition.events.filter(e => {
    const d = parseDate(e.date), b = data.brew(e.brewery);
    return d && d >= FIRST && d <= LAST && (!demo || (b && b.guild_member));
  }).sort((a, b) => a.date.localeCompare(b.date) || String(a.time).localeCompare(String(b.time)));
  // Breweries announce that they pour at the gala; those posts join the gala's own card
  const isGala = e => key(parseDate(e.date)) === 19 && /beer week.*gala|opening gala/i.test(e.title);
  const pouring = [...new Set(inWeek.filter(isGala).map(e => e.brewery))];
  const events = inWeek.filter(e => !isGala(e));

  const galaCard = `<article class="event gala" data-brewery="Bay Area Brewers Guild">
    <h3>SF Beer Week Opening Gala</h3>
    <div class="where">Henry J. Kaiser Center for the Arts, Oakland</div>
    <p>The Bay Area Brewers Guild's opening event, with beer from many Bay Area breweries. You need a ticket.</p>
    ${pouring.length ? `<p>Announced on this site as pouring: ${pouring.map(esc).join(', ')}.</p>` : ''}
    <div class="actions">${today() <= FIRST ? `<a class="btn main bw-tickets" data-where="Event list" href="${TICKETS}" target="_blank" rel="noopener">Buy gala tickets</a>` : ''}
      <a class="btn bw-official" data-where="Event list" href="https://sfbeerweek.org/gala" target="_blank" rel="noopener">Gala details</a>
      <a class="btn dir" data-brewery="Bay Area Brewers Guild" href="${maps('Henry J. Kaiser Center for the Arts, Oakland, CA')}" target="_blank" rel="noopener">Get directions</a></div>
  </article>`;
  const place = e => {
    const locs = ((data.brew(e.brewery) || {}).locations || []).filter(l => (e.location_names || []).includes(l.name) && l.address);
    return locs.length === 1 ? e.brewery + ', ' + locs[0].address : '';
  };
  const card = e => {
    const link = url(e.url), p = place(e);
    return `<article class="event" data-brewery="${esc(e.brewery)}">
      <div class="who">${logo(logoFix(data.brew(e.brewery)), e.brewery, 32)}<span>${esc(e.brewery)}</span></div>
      <h3>${esc(e.title)}</h3>
      <div class="where">${[e.time, cleanLoc(e)].filter(Boolean).map(esc).join(', ')}</div>
      ${e.description ? `<p>${esc(e.description)}</p>` : ''}
      <div class="actions">${link ? `<a class="btn" href="${esc(link)}" target="_blank" rel="noopener">Event details</a>` : ''}${p ? `<a class="btn dir" data-brewery="${esc(e.brewery)}" href="${maps(p)}" target="_blank" rel="noopener">Get directions</a>` : ''}</div>
    </article>`;
  };
  const logoFix = b => b && /^logos\//.test(b.logo || '') ? {...b, logo: new URL(base + b.logo, location.href).href} : b;

  const days = Array.from({length: 10}, (_, i) => addDays(FIRST, i));
  const on = d => events.filter(e => key(parseDate(e.date)) === key(d));
  const count = d => on(d).length + (key(d) === 19 ? 1 : 0);
  const glass = (d, full) => `<svg viewBox="0 0 52 72" aria-hidden="true"><path class="glass" d="M6 10H46L41 69H11Z"/>${full ? '<path class="beer" d="M8.4 20H43.6L39.6 67.4H12.4Z"/><path class="foam" d="M5 20a7 7 0 0 1 3-12a9 9 0 0 1 14-3a10 10 0 0 1 15 1a8 8 0 0 1 10 14Z"/>' : ''}<text x="26" y="51">${key(d)}</text></svg>`;
  let pick = null;
  function draw() {
    $('#days').innerHTML = days.map(d => { const n = count(d);
      return `<button class="day" type="button" data-d="${key(d)}" aria-pressed="${pick === key(d)}" aria-label="${d.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'})}, ${n} event${n === 1 ? '' : 's'}"><span>${CC.DAYS[d.getDay()]}</span>${glass(d, n)}<span class="n">${n ? n + (n === 1 ? ' event' : ' events') : 'None yet'}</span></button>`; }).join('');
    const show = days.filter(d => pick ? key(d) === pick : count(d));
    $('#list').innerHTML = show.map(d => `<h3 class="dayhead">${d.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'})}</h3>` +
      (count(d) ? `<div class="events">${key(d) === 19 ? galaCard : ''}${on(d).map(card).join('')}</div>` : '<p class="sub">No events are listed for this day yet.</p>')).join('') +
      (data.failed ? '<div class="wait"><strong>This week’s update is delayed</strong>Brewery events could not be loaded. Please check again soon.</div>'
        : !events.length && today() <= LAST ? '<div class="wait"><strong>Brewery events are coming</strong>Breweries usually announce their SF Beer Week events in January. We check every morning and add them here.</div>' : '');
  }
  $('#days').addEventListener('click', e => { const b = e.target.closest('.day'); if (!b) return; const n = +b.dataset.d; pick = pick === n ? null : n; draw(); $(`.day[data-d="${n}"]`).focus(); });
  draw();
})();
