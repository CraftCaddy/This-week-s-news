"""Bay Area Beer Weekly browse pages for Google search.

Built during every publish by scripts/event_pages.py (not saved in the repository):
  this-weekend/          Bay Area brewery events this weekend, plus this week's releases
  region/<region>/       one page per site region (San Francisco, East Bay, ...)
  city/<city>/           one page per city with at least two breweries (Oakland, San Jose, ...)
  trivia-nights/, live-music/, new-ipa-releases/   topic pages (scripts/topic_pages.py)
  breweries/<brewery>/   one page per brewery: its upcoming events, this week's releases, taprooms and links

Each page has its own search-friendly title and description and is listed in sitemap.xml.
"""
import os, re, shutil
from datetime import timedelta
from urllib.parse import quote_plus
from utm import tag, signup, SIGNUP_CSS, FOLLOW  # tracking tags on links to breweries

from event_pages import (SITE, TODAY, MONTHS, CSS, BADGE_CSS, badge_header, esc, slugify, event_slug, parse_date, abs_url, _abv, _clean_loc)

REGIONS = [("sf", "San Francisco"), ("eb", "East Bay"), ("nb", "North Bay"),
           ("sb", "Peninsula & South Bay"), ("sc", "Santa Cruz & Monterey")]
TOPICS = [("trivia-nights", "Trivia nights"), ("live-music", "Live music"), ("new-ipa-releases", "New IPA releases")]
DIRS = ["this-weekend", "region", "city", "breweries"] + [p for p, _ in TOPICS]
MIN_BREWERIES_PER_CITY = 2

LIST_CSS = """
h1{font:900 28px/1.2 "Archivo",sans-serif;margin:22px 0 8px}
.lede{color:var(--muted);margin:0 0 22px;max-width:680px}
h2{font:900 21px/1.2 "Archivo",sans-serif;margin:30px 0 12px}
.list{display:grid;gap:12px}
.item{background:#fff;border:2px solid var(--ink);border-radius:14px;padding:12px 16px;display:flex;gap:14px;align-items:flex-start}
.item .date{padding:6px 8px;min-width:58px}.item .date .d{font-size:24px}
.item h3{font:900 17px/1.25 "Archivo",sans-serif;margin:2px 0 4px}.item h3 a{text-decoration:none}.item h3 a:hover{text-decoration:underline}
.item p{margin:4px 0 0;font-size:15px}.item .where{font-size:14px;margin:0}
.who a{text-decoration:none}.who a:hover{text-decoration:underline}
.pill{font:700 11px "Archivo",sans-serif;letter-spacing:.06em;text-transform:uppercase;padding:2px 8px;border-radius:999px;color:#fff;background:var(--muted);margin-right:6px}
.pill.can{background:#2f6fb5}.pill.bottle{background:#7a4b9e}.pill.draft{background:#2e8a57}
.item .actions{margin-top:10px}.btn.sm{font-size:13px;padding:6px 10px}
.empty{color:var(--muted);background:#fff;border:2px dashed var(--line);border-radius:14px;padding:14px 16px}
.links{display:flex;flex-wrap:wrap;gap:8px;margin:0}
.links a{display:inline-block;background:#fff;border:2px solid var(--ink);border-radius:999px;padding:5px 12px;text-decoration:none;font:700 13px "Archivo",sans-serif}
.links a:hover{background:var(--accent-soft)}
.browse{border-top:2px solid var(--line);margin-top:36px;padding-top:6px}.browse h2{font-size:17px;margin:18px 0 10px}
.locs{display:grid;gap:8px}.locs a{display:block;background:#fff;border:2px solid var(--ink);border-radius:12px;padding:10px 14px;text-decoration:none}
.locs b{display:block}.locs span{color:var(--muted);font-size:14px}"""


def shell(title, desc, path, body, depth, badge=False):
    up = "../" * depth
    url = SITE + path
    # badge=True: the round logo on top, as on the home page (so far the topic pages only)
    header = badge_header(up) if badge else (f'<header><div class="wrap"><a href="{up}" style="font:900 18px/1 Archivo,sans-serif;letter-spacing:.04em;text-decoration:none">Bay Area Beer Weekly</a></div></header>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE}assets/share-picture.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}icons/favicon-32.png">
<meta name="theme-color" content="#141a24">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@700;900&family=Quicksand:wght@500;600;700&display=swap" rel="stylesheet">
<style>{CSS}{LIST_CSS}{SIGNUP_CSS}</style>
</head>
<body>
{header}
<main class="wrap">
<a class="back" href="{up}">&larr; All Bay Area releases and events</a>
{body}
<p class="note">Bay Area Beer Weekly tracks new releases and taproom events from Bay Area craft breweries and updates every morning. Releases sell out and plans change, so check with the brewery before you go.</p>
{FOLLOW}
</main>
</body>
</html>
"""


def short(d):
    return f"{MONTHS[d.month - 1]} {d.day}"


def event_item(e, up, brew_slugs):
    d = parse_date(e["date"])
    b = e.get("brewery", "")
    who = (f'<a href="{up}breweries/{brew_slugs[b]}/">{esc(b)}</a>' if b in brew_slugs else esc(b))
    where = " · ".join(esc(x) for x in [e.get("time"), _clean_loc(e)] if x)
    desc = f'<p>{esc(e.get("description"))}</p>' if e.get("description") else ""
    return (f'<article class="item"><div class="date"><div class="mo">{MONTHS[d.month - 1]}</div><div class="d">{d.day}</div>'
            f'<div class="dow">{d.strftime("%a")}</div></div><div><div class="who"><span>{who}</span></div>'
            f'<h3><a href="{up}events/{esc(event_slug(e))}/">{esc(e.get("title"))}</a></h3>'
            f'{f"<p class=where>{where}</p>" if where else ""}{desc}</div></article>')


def release_item(r, up, brew_slugs, breweries):
    b = r.get("brewery", "")
    brew = breweries.get(b, {})
    who = (f'<a href="{up}breweries/{brew_slugs[b]}/">{esc(b)}</a>' if b in brew_slugs else esc(b))
    fmt = str(r.get("format") or "").lower()
    pill = f'<span class="pill {esc(fmt)}">{esc(r.get("format"))}</span>' if fmt else ""
    bits = " · ".join(esc(x) for x in [r.get("style"), _abv(r)] if x)
    desc = f'<p>{esc(r.get("description"))}</p>' if r.get("description") else ""
    buy, src = abs_url(r.get("buy_url")), abs_url(r.get("source_url"))
    acts = "".join([f'<a class="btn sm main" href="{esc(tag(buy, "referral", "google_pages", "buy_direct"))}" rel="noopener">Buy direct</a> ' if buy else "",
                    f'<a class="btn sm" href="{esc(tag(src, "referral", "google_pages", "release_details"))}" rel="noopener">Details</a>' if src else ""])
    city = re.sub(r"\s*\(.*\)", "", str(r.get("city") or brew.get("city") or ""))
    return (f'<article class="item"><div><div class="who"><span>{who}{(" · " + esc(city)) if city else ""}</span></div>'
            f'<h3>{esc(r.get("beer"))}</h3><p class="where">{pill}{bits}</p>{desc}'
            f'{f"<div class=actions>{acts}</div>" if acts else ""}</div></article>')


def section(heading, items, empty):
    inner = f'<div class="list">{"".join(items)}</div>' if items else f'<p class="empty">{esc(empty)}</p>'
    return f"<h2>{esc(heading)}</h2>{inner}"


def browse_block(up, cities):
    regions = "".join(f'<a href="{up}region/{slugify(n)}/">{esc(n)}</a>' for _, n in REGIONS)
    city_links = "".join(f'<a href="{up}city/{slugify(c)}/">{esc(c)}</a>' for c in cities)
    topics = "".join(f'<a href="{up}{p}/">{esc(n)}</a>' for p, n in TOPICS)
    return (f'<nav class="browse" aria-label="Browse"><h2>This weekend</h2><div class="links">'
            f'<a href="{up}this-weekend/">Bay Area brewery events this weekend</a></div>'
            f'<h2>Browse by topic</h2><div class="links">{topics}</div>'
            f'<h2>Browse by region</h2><div class="links">{regions}</div>'
            f'<h2>Browse by city</h2><div class="links">{city_links}</div></nav>')


def weekend_window(today):
    # Mon-Thu: the coming Fri-Sun. Fri-Sun: today through Sunday.
    wd = today.weekday()  # Mon=0
    start = today + timedelta(days=4 - wd) if wd < 4 else today
    end = today + timedelta(days=6 - wd)
    return start, end


def write(path, html):
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def build(edition, breweries):
    """Writes every browse page and returns their site paths (for sitemap.xml)."""
    for d in DIRS:
        if os.path.isdir(d):
            shutil.rmtree(d)
    brew_slugs = {n: slugify(n) for n in breweries}
    upcoming = sorted((e for e in edition.get("events") or [] if parse_date(e.get("date")) and parse_date(e["date"]) >= TODAY),
                      key=lambda e: (e["date"], str(e.get("time") or "")))
    releases = list(edition.get("releases") or [])
    city_count = {}
    for b in breweries.values():
        if b.get("city"):
            city_count[b["city"]] = city_count.get(b["city"], 0) + 1
    region_slugs = {slugify(n) for _, n in REGIONS}  # "San Francisco" is already a region page
    cities = sorted(c for c, n in city_count.items() if n >= MIN_BREWERIES_PER_CITY and slugify(c) not in region_slugs)
    paths = []

    # this weekend
    start, end = weekend_window(TODAY)
    wk = [e for e in upcoming if start <= parse_date(e["date"]) <= end]
    span = f"{short(start)}–{end.day}" if start.month == end.month else f"{short(start)}–{short(end)}"
    up = "../"
    body = (f'<h1>Bay Area brewery events this weekend ({span})</h1>'
            f'<p class="lede">{len(wk)} taproom events at Bay Area craft breweries this weekend, from trivia and live music to release parties, '
            f'plus {len(releases)} new beers released this week. Updated every morning.</p>'
            + section(f"Events this weekend, {span}", [event_item(e, up, brew_slugs) for e in wk],
                      "No events are listed for this weekend yet. Check back tomorrow morning.")
            + section("New releases this week", [release_item(r, up, brew_slugs, breweries) for r in releases],
                      "No new releases listed yet this week.")
            + signup("weekend")
            + browse_block(up, cities))
    write("this-weekend", shell(f"Bay Area Brewery Events This Weekend ({span}) | Bay Area Beer Weekly",
                                f"{len(wk)} Bay Area craft brewery events this weekend, {span}: taproom parties, trivia, live music and release events, plus this week's new beers.",
                                "this-weekend/", body, 1))
    paths.append("this-weekend/")

    # topics: trivia nights, live music, new IPAs. Never stops the other pages.
    try:
        import topic_pages
        paths += topic_pages.build(upcoming, releases, breweries, brew_slugs, cities)
    except Exception as ex:
        print(f"Topic pages skipped: {ex}")

    # regions and cities
    def area_page(kind, name, brew_names, match_loc):
        up = "../../"
        evs = [e for e in upcoming if e.get("brewery") in brew_names or (match_loc and match_loc.lower() in str(e.get("location") or "").lower())]
        rels = [r for r in releases if r.get("brewery") in brew_names]
        listed = sorted(brew_names)
        brew_links = "".join(f'<a href="{up}breweries/{brew_slugs[n]}/">{esc(n)}</a>' for n in listed)
        body = (f'<h1>{esc(name)} craft beer: brewery events and new releases</h1>'
                f'<p class="lede">Taproom events and new can, bottle and draft releases from {len(listed)} craft breweries in {esc(name)}, '
                f'updated every morning. {len(evs)} upcoming events and {len(rels)} new releases this week.</p>'
                + section(f"Upcoming {name} brewery events", [event_item(e, up, brew_slugs) for e in evs],
                          f"No upcoming events listed for {name} breweries right now. Check back tomorrow morning.")
                + section(f"New beer releases in {name} this week", [release_item(r, up, brew_slugs, breweries) for r in rels],
                          f"No new releases from {name} breweries this week yet.")
                + signup(kind)
                + f'<h2>{esc(name)} breweries</h2><div class="links">{brew_links}</div>'
                + browse_block(up, cities))
        path = f"{kind}/{slugify(name)}/"
        write(path, shell(f"{name} Brewery Events & New Beer Releases | Bay Area Beer Weekly",
                          f"Upcoming taproom events and this week's new beer releases from {len(listed)} craft breweries in {name}. Updated every morning.",
                          path, body, 2))
        paths.append(path)

    for rid, rname in REGIONS:
        area_page("region", rname, {n for n, b in breweries.items() if b.get("region") == rid}, None)
    for c in cities:
        area_page("city", c, {n for n, b in breweries.items() if b.get("city") == c}, c)

    # breweries
    for n, b in breweries.items():
        up = "../../"
        evs = [e for e in upcoming if e.get("brewery") == n]
        rels = [r for r in releases if r.get("brewery") == n]
        links = []
        for label, val in [("Website", b.get("website")), ("Online store", b.get("store"))]:
            if abs_url(val):
                links.append(f'<a href="{esc(tag(abs_url(val), "referral", "google_pages", "brewery_" + label.lower().replace(" ", "_")))}" rel="noopener">{label}</a>')
        ig = str(b.get("instagram") or "").lstrip("@").strip()
        if ig:
            links.append(f'<a href="https://www.instagram.com/{esc(quote_plus(ig))}/" rel="noopener">Instagram</a>')
        locs = [l for l in b.get("locations") or [] if l.get("address")]
        loc_html = "".join(
            f'<a href="https://www.google.com/maps/search/?api=1&amp;query={esc(quote_plus(n + ", " + l["address"]))}" rel="noopener">'
            f'<b>{esc(l.get("name") or n)}</b><span>{esc(l["address"])}</span></a>' for l in locs)
        city = b.get("city", "")
        body = (f'<h1>{esc(n)}: events and new releases</h1>'
                f'<p class="lede">Upcoming taproom events and this week\'s new beers from {esc(n)}{(" in " + esc(city)) if city else ""}, '
                f'gathered from the brewery\'s website, newsletter and Instagram and updated every morning.</p>'
                + (f'<div class="links">{"".join(links)}</div>' if links else "")
                + section(f"Upcoming {n} events", [event_item(e, up, brew_slugs) for e in evs],
                          f"No upcoming events listed for {n} right now. Check back tomorrow morning.")
                + section(f"New {n} releases this week", [release_item(r, up, brew_slugs, breweries) for r in rels],
                          f"No new {n} releases listed this week.")
                + signup("brewery")
                + (f'<h2>Taprooms and directions</h2><div class="locs">{loc_html}</div>' if loc_html else "")
                + browse_block(up, cities))
        path = f"breweries/{brew_slugs[n]}/"
        write(path, shell(f"{n} Events & New Releases{(' · ' + city) if city else ''} | Bay Area Beer Weekly",
                          f"{n}{(' (' + city + ')') if city else ''}: upcoming taproom events, this week's new beer releases, taproom addresses and where to buy. Updated every morning.",
                          path, body, 2))
        paths.append(path)

    print(f"Browse pages: this weekend ({len(wk)} events), {len(REGIONS)} regions, {len(cities)} cities, {len(breweries)} breweries")
    return paths, cities
