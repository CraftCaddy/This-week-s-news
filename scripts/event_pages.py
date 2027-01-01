"""Bay Area Beer Weekly pages for Google: event pages, browse pages (scripts/seo_pages.py), sitemap, and this week's listings written into the homepage.

Builds one page per event (events/<slug>/index.html) and a sitemap.xml, so Google can show
the site's events in its event search results. Runs during every publish (see
.github/workflows/publish.yml); the pages are built fresh each time and are not saved in the
repository (they are listed in .gitignore).

- Upcoming events in the newest edition get a normal page with Google's event code (JSON-LD)
  and are listed in sitemap.xml.
- Events whose date has passed get an "This event has ended" page that points to this week's
  events. These pages carry no event code, tell Google not to list them (noindex) and are left
  out of the sitemap, so they drop out of Google on their own.
- Upcoming events that were in an older edition but are no longer listed (cancelled or dropped)
  get the same treatment, with "This event is no longer listed".

Run from the repository root:  python3 scripts/event_pages.py
The site address comes from the SITE environment variable (set in the workflow).
"""
import html, json, os, re, shutil, unicodedata
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

SITE = os.environ.get("SITE", "https://bayareabeerweekly.com/").rstrip("/") + "/"
TZ = ZoneInfo("America/Los_Angeles")
TODAY = datetime.now(TZ).date()
OUT = "events"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
esc = lambda s: html.escape(str(s or ""), quote=True)


def slugify(s):
    # Must match evSlug() in index.html
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60].strip("-")


def event_slug(e):
    return "-".join(p for p in [e.get("date", ""), slugify(e.get("brewery")), slugify(e.get("title"))] if p)


def parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


# ---------- times: "6:30 pm", "6 - 9 pm", "3:00–5:00pm", "11:30 am–9 pm", "All day", "" ----------
T = r"(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?"
RANGE = re.compile(rf"^\s*{T}\s*(?:-|–|—|to)\s*{T}\s*$", re.I)
ONE = re.compile(rf"^\s*{T}\s*$", re.I)


def _h(h, m, ap):
    h, m = int(h), int(m or 0)
    if ap:
        ap = ap[0].lower()
        if ap == "p" and h != 12: h += 12
        if ap == "a" and h == 12: h = 0
    return h, m


def parse_time(t):
    """Returns ((h, m) start, (h, m) end or None), or None when there is no usable time."""
    t = str(t or "").strip()
    m = RANGE.match(t)
    if m:
        h1, m1, a1, h2, m2, a2 = m.groups()
        if not (a1 or a2): return None
        end = _h(h2, m2, a2 or a1)
        start = _h(h1, m1, a1 or a2)
        if not a1 and start > end:  # "11 - 2 pm" means 11 am
            start = _h(h1, m1, "am")
        return start, end
    m = ONE.match(t)
    if m and m.group(3):
        return _h(*m.groups()), None
    return None


def iso(d, hm):
    dt = datetime(d.year, d.month, d.day, hm[0] % 24, hm[1], tzinfo=TZ)
    return dt.isoformat(timespec="minutes")


# ---------- price and performers, for Google's event code: only what the brewery published, never guessed ----------
def load_details():
    """data/event_details.json: prices and performers checked on the breweries' own pages."""
    try:
        d = json.load(open("data/event_details.json", encoding="utf-8")).get("events")
        return d if isinstance(d, dict) else {}
    except Exception as ex:  # never stop the event pages because of the extra details
        print(f"Event details skipped: {ex}")
        return {}


DETAILS = load_details()
# Listing wordings that can only mean one thing. Anything else ("free pizza", "$2 off") is left alone.
PRICE = re.compile(r";\s*(?:\$(\d+(?:\.\d{2})?)|(free))(?: (?:entry|admission))?\.?\s*$", re.I)
ACT = re.compile(r"^live (?:music|at the backyard):\s*(.+)$", re.I)
NOT_AN_ACT = re.compile(r"\b(?:tba|tbd|night|open mic|jam|with|feat|ft|festival|party|series|beers?)\b", re.I)


def offers(e):
    """Ticket prices as Google Offers, or [] when no price was published."""
    found = (DETAILS.get(event_slug(e)) or {}).get("offers")
    if not found:
        m = PRICE.search(str(e.get("description") or ""))
        found = [{"price": float(m[1]) if m[1] else 0}] if m else []
    return [{"@type": "Offer", **({"name": o["name"]} if o.get("name") else {}),
             "price": f"{o['price']:.2f}", "priceCurrency": "USD"} for o in found]


def performers(e):
    """Named acts, or [] when nobody was named. "Live music: Love Creek" names Love Creek."""
    found = (DETAILS.get(event_slug(e)) or {}).get("performers")
    if not found:
        m = ACT.match(str(e.get("title") or "").strip())
        found = [{"name": m[1].strip()}] if m and not NOT_AN_ACT.search(m[1]) else []
    return [{"@type": p.get("type", "PerformingGroup"), "name": p["name"]} for p in found]


# ---------- places ----------
ADDR = re.compile(r"^(?P<street>.+?),\s*(?P<city>[^,]+?),\s*CA\b\.?\s*(?P<zip>\d{5})?\s*$", re.I)


def postal(addr, city=""):
    m = ADDR.match(addr or "")
    if m:
        a = {"@type": "PostalAddress", "streetAddress": m["street"].strip(), "addressLocality": m["city"].strip(),
             "addressRegion": "CA", "addressCountry": "US"}
        if m["zip"]: a["postalCode"] = m["zip"]
        return a
    a = {"@type": "PostalAddress", "addressLocality": city or "", "addressRegion": "CA", "addressCountry": "US"}
    if addr and addr != city: a["streetAddress"] = addr
    return a


def match_locs(brew, text):
    t = str(text or "").lower()
    hits = []
    for l in brew.get("locations") or []:
        if not l.get("name"): continue
        names = sorted({x.lower() for x in [l["name"], *(l.get("aliases") or [])] if x}, key=len, reverse=True)
        c = next((x for x in names if x in t), None)
        if c: hits.append((l, c))
    return [l for l, c in hits if not any(c2 != c and c in c2 for _, c2 in hits)]


def place(e, brew):
    """Returns (place name, display address, PostalAddress dict)."""
    brewery, text = e.get("brewery", ""), str(e.get("location") or "").strip()
    locs = [l for l in (brew.get("locations") or []) if l.get("name")]
    chosen = []
    if isinstance(e.get("location_names"), list):
        chosen = [l for n in e["location_names"] for l in locs if l["name"] == n]
    elif locs:
        chosen = match_locs(brew, text)
        if not chosen and len(locs) == 1 and (not text or text.lower().startswith(brewery.lower()[:8]) or "taproom" in text.lower()):
            chosen = locs
    if not chosen and len(locs) > 1 and (not text or text.lower().startswith(brewery.lower()[:8])):
        return brewery, f"{brewery}, CA", None  # which taproom isn't known: no Google event code
    if len(chosen) > 1:  # one event at several taprooms: no single place, so no Google event code
        return f"{brewery} ({' and '.join(l['name'] for l in chosen)})", chosen[0].get("address") or text, None
    if len(chosen) == 1 and chosen[0].get("address"):
        l = chosen[0]
        name = brewery if len(locs) == 1 else f"{brewery} ({l['name']})"
        return name, l["address"], postal(l["address"])
    if text:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) >= 3 and re.match(r"^\d", parts[1]):          # "Whole Foods, 230 Bay Place, Oakland"
            addr = f"{parts[1]}, {parts[-1]}, CA"
            return parts[0], addr, postal(addr)
        if len(parts) >= 2:                                           # "Temescal Brewing, Oakland"
            name, city = ", ".join(parts[:-1]), parts[-1]
            return name, f"{name}, {city}, CA", postal("", city)
        return text, f"{text}, CA", postal("", brew.get("city", ""))  # "Drake's Barrel House" / "Livermore"
    return brewery, f"{brewery}, {brew.get('city', '')}, CA", postal("", brew.get("city", ""))


from utm import tag, signup, SIGNUP_CSS, FOLLOW, OWNER  # tracking tags on links to breweries


def abs_url(u):
    u = str(u or "").strip()
    if not u: return ""
    return u if re.match(r"^https?://", u) else "https://" + u


# ---------- page ----------
CSS = """:root{--ink:#141a24;--paper:#f7f5f0;--line:#e3dfd6;--muted:#5d6470;--accent:#d9822b;--accent-soft:#fbeedd}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 "Quicksand",system-ui,-apple-system,sans-serif;font-weight:500}
a{color:inherit}.wrap{max-width:760px;margin:0 auto;padding:0 18px}
header{background:var(--accent-soft);border-bottom:2px solid var(--ink)}
header a{text-decoration:none;display:flex;align-items:center;justify-content:center;gap:18px;padding:10px 12px;font:900 28px/1 "Archivo",sans-serif;letter-spacing:.2em;text-transform:uppercase;text-align:center;color:var(--ink)}
header img{flex:none;width:96px;height:96px}
@media (max-width:640px){header a{font-size:clamp(18px,6vw,28px);line-height:1.08;letter-spacing:.06em;gap:12px;padding:8px 12px;text-align:left}header img{width:68px;height:68px}header span{max-width:8.8em}}
.back{display:inline-block;margin:22px 0 14px;font:700 14px "Archivo",sans-serif;letter-spacing:.04em}
.card{background:#fff;border:2px solid var(--ink);border-radius:16px;padding:20px 22px;display:flex;gap:18px;box-shadow:5px 5px 0 var(--accent)}
.date{flex:0 0 auto;text-align:center;border:2px solid var(--ink);border-radius:12px;padding:8px 12px;min-width:70px;align-self:flex-start;background:var(--accent-soft)}
.date .mo,.date .dow{font:700 12px "Archivo",sans-serif;letter-spacing:.12em;text-transform:uppercase}.date .d{font:900 30px/1.1 "Archivo",sans-serif}
.who{display:flex;align-items:center;gap:8px;font:700 13px "Archivo",sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.who img{width:28px;height:28px;object-fit:contain;border-radius:6px;background:#fff}
h1{font:900 26px/1.2 "Archivo",sans-serif;margin:6px 0 6px}.where{color:var(--muted);margin:0 0 10px}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.btn{display:inline-block;text-decoration:none;font:700 14px "Archivo",sans-serif;padding:9px 14px;border-radius:10px;border:2px solid var(--ink);background:#fff}
.btn.main{background:var(--ink);color:#fff}
.ended{background:var(--accent-soft);border:2px solid var(--ink);border-radius:12px;padding:12px 16px;margin:0 0 16px;font-weight:600}
.note{color:var(--muted);font-size:14px;margin:18px 0 40px}
@media(max-width:520px){.card{flex-direction:column}}"""

def badge_header(up):
    """The round logo and site title, as at the top of the home page (index.html, .region-name)."""
    return (f'<header><a href="{up}"><img src="{up}assets/logo-badge.png" alt="" width="96" height="96">'
            '<span>Bay Area Beer Weekly</span></a></header>')



def page(e, brew, state):
    """state: 'upcoming', 'ended' or 'removed'"""
    d = parse_date(e["date"])
    slug = event_slug(e)
    url = f"{SITE}{OUT}/{slug}/"
    brewery, title = e.get("brewery", ""), e.get("title", "")
    pname, addr, paddr = place(e, brew)
    times = parse_time(e.get("time"))
    when = f"{d.strftime('%A')}, {d.strftime('%B')} {d.day}, {d.year}"
    where_line = " · ".join(x for x in [e.get("time"), e.get("location") or pname] if x)
    desc = e.get("description") or f"{title} at {pname}."
    meta_desc = f"{when}{' · ' + e['time'] if e.get('time') else ''} · {pname}. {desc}"[:300]
    raw = str(brew.get("logo") or "")
    if re.match(r"^logos/[\w.-]+\.(png|jpe?g|webp|svg)$", raw, re.I):   # saved on the site
        logo_abs, logo_src = SITE + raw, "../../" + raw
    elif raw:                                                            # on the brewery's own site
        logo_abs = logo_src = abs_url(raw)
    else:
        logo_abs, logo_src = SITE + "icons/icon-512.png", "../../icons/icon-512.png"
    details = abs_url(e.get("url"))
    site_link = abs_url(brew.get("website"))
    maps = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(addr)

    head_extra, banner = "", ""
    if state == "upcoming" and paddr:
        ld = {
            "@context": "https://schema.org", "@type": "Event", "name": title,
            "startDate": iso(d, times[0]) if times else d.isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {"@type": "Place", "name": pname, "address": paddr},
            "description": desc, "image": [logo_abs], "url": url,
            "organizer": {"@type": "Organization", "name": brewery, **({"url": site_link} if site_link else {})},
        }
        if times and times[1]:
            ends_next_day = times[1] <= times[0]  # "9 pm - 1 am"
            ld["endDate"] = iso(d + timedelta(days=1) if ends_next_day else d, times[1])
        elif str(e.get("time") or "").strip().lower() == "all day":
            ld["endDate"] = d.isoformat()
        try:
            if offers(e): ld["offers"] = offers(e)
            if performers(e): ld["performer"] = performers(e)
        except Exception as ex:  # a mistake in event_details.json must not cost the event its page
            print(f"Price and performers skipped for {slug}: {ex}")
        head_extra = ('<script type="application/ld+json">' +
                      json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
        robots = "index,follow"
    elif state == "upcoming":
        robots = "index,follow"
    else:
        robots = "noindex,follow"
        msg = "This event has ended." if state == "ended" else "This event is no longer listed. It may have been cancelled or changed."
        banner = f'<div class="ended">{msg} <a href="../../#events">See what&rsquo;s happening this week</a></div>'

    # An organizer that isn't in the brewery list (the Brewers Guild) has no brewery page to link to
    who = f'<a href="../../breweries/{slugify(brewery)}/" style="text-decoration:none">{esc(brewery)}</a>' if brew else esc(brewery)
    actions = []
    if state == "upcoming" and details:
        actions.append(f'<a class="btn main" href="{esc(tag(details, "referral", "google_pages", "event"))}" rel="noopener">Event details from {esc(brewery)}</a>')
    if state == "upcoming":
        actions.append(f'<a class="btn" href="{esc(maps)}" rel="noopener">Get directions</a>')
    actions.append('<a class="btn" href="../../#events">More Bay Area beer events</a>')

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} at {esc(pname)} · {esc(d.strftime('%b'))} {d.day} · Bay Area Beer Weekly</title>
<meta name="description" content="{esc(meta_desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:title" content="{esc(title)} · {esc(brewery)}">
<meta property="og:description" content="{esc(meta_desc)}">
<meta property="og:image" content="{esc(logo_abs)}">
<meta property="og:url" content="{esc(url)}">
<link rel="icon" href="../../icons/favicon-32.png">
<meta name="theme-color" content="#141a24">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@700;900&family=Quicksand:wght@500;600;700&display=swap" rel="stylesheet">
<style>{CSS}{SIGNUP_CSS}</style>
{head_extra}
</head>
<body>
{badge_header("../../")}
<main class="wrap">
<a class="back" href="../../#events">&larr; This week&rsquo;s Bay Area beer events</a>
{banner}
<article class="card">
  <div class="date"><div class="mo">{MONTHS[d.month - 1]}</div><div class="d">{d.day}</div><div class="dow">{d.strftime('%a')}</div></div>
  <div>
    <div class="who"><img src="{esc(logo_src)}" alt=""><span>{who}</span></div>
    <h1>{esc(title)}</h1>
    <p class="where">{esc(when)}{(' · ' + esc(where_line)) if where_line else ''}</p>
    <p>{esc(desc)}</p>
    <div class="actions">{''.join(actions)}</div>
  </div>
</article>
{signup("event")}
<p class="note">Listed by Bay Area Beer Weekly, which tracks new releases and taproom events from Bay Area craft breweries every morning. Plans change, so check with {esc(brewery)} before you go.</p>
{OWNER}
{FOLLOW}
</main>
</body>
</html>
"""


def main():
    breweries = {b["name"]: b for b in json.load(open("data/breweries.json", encoding="utf-8"))}
    eds = json.load(open("data/editions.json", encoding="utf-8"))["editions"]
    eds = sorted(eds, key=lambda x: x["date"])  # oldest first, so newer editions win
    events, latest = {}, set()
    for i, ed in enumerate(eds):
        try:
            data = json.load(open(ed["file"], encoding="utf-8"))
        except Exception as ex:
            print(f"skipping {ed['file']}: {ex}")
            continue
        for e in data.get("events") or []:
            if not parse_date(e.get("date")) or not e.get("title"):
                continue  # Google needs a date; undated events get no page
            k = event_slug(e)
            events[k] = e
            if i == len(eds) - 1:
                latest.add(k)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    upcoming = []
    counts = {"upcoming": 0, "ended": 0, "removed": 0}
    for k, e in events.items():
        d = parse_date(e["date"])
        state = "ended" if d < TODAY else ("upcoming" if k in latest else "removed")
        counts[state] += 1
        os.makedirs(os.path.join(OUT, k), exist_ok=True)
        with open(os.path.join(OUT, k, "index.html"), "w", encoding="utf-8") as f:
            f.write(page(e, breweries.get(e.get("brewery"), {}), state))
        if state == "upcoming":
            upcoming.append(k)
            if 'application/ld+json' not in open(os.path.join(OUT, k, "index.html"), encoding="utf-8").read():
                counts["no_code"] = counts.get("no_code", 0) + 1

    latest_ed = json.load(open(eds[-1]["file"], encoding="utf-8"))
    browse_paths, cities = [], []
    try:
        import seo_pages  # this weekend, region, city and brewery pages
        browse_paths, cities = seo_pages.build(latest_ed, breweries)
    except Exception as ex:  # never stop the event pages because of the browse pages
        print(f"Browse pages skipped: {ex}")
    try:
        prerender_home(latest_ed, breweries, cities)
    except Exception as ex:  # never stop the event pages because of the homepage
        print(f"Homepage listings skipped: {ex}")
    urls = [(SITE, TODAY.isoformat())] + [(SITE + p, TODAY.isoformat()) for p in browse_paths] + [(f"{SITE}{OUT}/{k}/", TODAY.isoformat()) for k in sorted(upcoming)]
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u, lm in urls:
            f.write(f"  <url><loc>{html.escape(u)}</loc><lastmod>{lm}</lastmod></url>\n")
        f.write("</urlset>\n")
    print(f"Event pages: {counts['upcoming']} upcoming, {counts['ended']} ended, {counts['removed']} no longer listed; "
          f"{counts.get('no_code', 0)} upcoming without Google code (several places); "
          f"sitemap has {len(urls)} addresses")


# ---------- homepage: write this week's listings into index.html so Google sees them without running script ----------
def _clean_loc(e):
    loc, b = str(e.get("location") or ""), str(e.get("brewery") or "")
    if loc and b and loc.lower().startswith(b.lower()):
        return re.sub(r"^[,\s]+", "", loc[len(b):])
    return loc


def _abv(r):
    a = str(r.get("abv") or "")
    return (a if "%" in a else a + "% ABV") if a else ""


def prerender_home(latest_edition, breweries, cities=()):
    """Fills the <!--prerender:...--> markers in index.html with plain versions of the release and
    event cards. The page's script replaces them with the full cards as soon as it loads."""
    if not os.path.exists("index.html"):
        return
    s = open("index.html", encoding="utf-8").read()
    if "<!--prerender:" not in s:
        return
    rel = []
    for r in latest_edition.get("releases") or []:
        b = breweries.get(r.get("brewery"), {})
        fmt = str(r.get("format") or "").lower()
        bits = " · ".join(esc(x) for x in [r.get("style"), _abv(r)] if x)
        city = re.sub(r"\s*\(.*\)", "", str(r.get("city") or b.get("city") or ""))
        city_html = f'<span class="rg">{esc(city)}</span>' if city else ""
        pill = f'<span class="pill {esc(fmt)}">{esc(r.get("format"))}</span>' if fmt else ""
        bits_html = f"<span>{bits}</span>" if bits else ""
        desc = f'<p>{esc(r.get("description"))}</p>' if r.get("description") else ""
        rel.append(f'<article class="card"><div class="head"><div class="brew">{esc(r.get("brewery"))}{city_html}</div></div>'
                   f'<h3>{esc(r.get("beer"))}</h3><div class="meta">{pill}{bits_html}</div>{desc}</article>')
    evs = sorted((e for e in latest_edition.get("events") or [] if parse_date(e.get("date")) and parse_date(e["date"]) >= TODAY),
                 key=lambda e: (e["date"], str(e.get("time") or "")))
    ev = []
    for e in evs:
        d = parse_date(e["date"])
        where = " · ".join(esc(x) for x in [e.get("time"), _clean_loc(e)] if x)
        where_html = f'<div class="where">{where}</div>' if where else ""
        desc = f'<p>{esc(e.get("description"))}</p>' if e.get("description") else ""
        ev.append(f'<article class="event"><div class="date"><div class="mo">{MONTHS[d.month - 1]}</div><div class="d">{d.day}</div>'
                  f'<div class="dow">{d.strftime("%a")}</div></div><div><div class="who"><span>{esc(e.get("brewery"))}</span></div>'
                  f'<h4><a class="evpage" href="events/{esc(event_slug(e))}/">{esc(e.get("title"))}</a></h4>{where_html}{desc}</div></article>')
    if cities:
        import seo_pages
        s = s.replace("<!--prerender:browse-->", '<div class="wrap">' + seo_pages.browse_block("", cities) + "</div>", 1)
    s = s.replace("<!--prerender:releases-->", "".join(rel), 1)
    s = s.replace("<!--prerender:events-->", '<div class="events">' + "".join(ev) + "</div>" if ev else "", 1)
    open("index.html", "w", encoding="utf-8").write(s)
    print(f"Homepage: wrote {len(rel)} releases and {len(ev)} upcoming events into the page")


if __name__ == "__main__":
    main()
