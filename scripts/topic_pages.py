"""Bay Area Beer Weekly topic pages: pages that answer what people type into Google.

Built with the other browse pages during every publish (scripts/seo_pages.py calls build()):
  trivia-nights/     brewery trivia nights, day by day
  live-music/        live music at breweries, day by day
  new-ipa-releases/  this week's new IPAs, by kind, with links to buy

The listings are picked by the words in each event's title and description, or in each beer's
style, so the pages refill themselves from the daily update. A page with nothing to list stays
up but leaves the sitemap and asks Google not to list it until it has listings again.
"""
import re
from datetime import timedelta

import seo_pages as sp
from event_pages import SITE, TODAY, MONTHS, esc, slugify, event_slug, parse_date, place, postal
from utm import signup

TRIVIA = re.compile(r"\btrivia\b|\bjeopardy\b|\bpub quiz\b|\bquiz night\b", re.I)
MUSIC = re.compile(
    r"\blive (?:[\w'-]+ ){0,2}(?:music|bands?|jazz|rock|sets?|cumbia|salsa|mariachi)\b|live at the backyard|\bbands?\b|\bdjs?\b|\bjazz\b"
    r"|bluegrass|\bconcert\b|open mic|irish session|celtic|mariachi|norte[nñ][oa]|\bmusical\b|\bmusic (?:session|festival|event|night|set|series)"
    r"|singer|songwriter|\bacoustic\b|\br&b\b|rock trio|\bsongs (?:from|by)\b|original songs", re.I)
NOT_MUSIC = re.compile(r"\bbingo\b|figure drawing|\btrivia\b", re.I)
IPA = re.compile(r"\bipas?\b|india pale ale", re.I)
HAZY = re.compile(r"hazy|new england|\bneipa\b", re.I)
WEST = re.compile(r"west coast", re.I)

DAYS_AHEAD = 7  # days listed one by one; later dates are gathered per brewery


def text(e):
    return f"{e.get('title') or ''} {e.get('description') or ''}"


def is_trivia(e):
    return bool(TRIVIA.search(text(e)))


def is_music(e):
    return bool(MUSIC.search(text(e))) and not NOT_MUSIC.search(text(e))


def _towns(e, brew):
    """The towns the event is in: a brewery can have taprooms in several, and one event can be at
    more than one of them. Empty when the listing doesn't say which taproom."""
    name, addr, postal_addr = place(e, brew)
    if postal_addr:
        towns = [postal_addr.get("addressLocality") or brew.get("city") or ""]
    elif name == e.get("brewery"):
        towns = []
    else:
        towns = [postal(l.get("address"), l.get("name")).get("addressLocality")
                 for l in brew.get("locations") or [] if l.get("name") and l["name"] in name]
    return [re.sub(r"\s*\(.*\)", "", t) for t in towns if t] or [""]


def _day(d):
    return f"{d.strftime('%A')}, {MONTHS[d.month - 1]} {d.day}"


def _event_topic(path, title, h1, lede, noun, kind, desc, evs, brew_slugs, breweries, cities):
    up = "../"
    region_name = dict(sp.REGIONS)
    town_region = {}
    for b in breweries.values():
        if b.get("city") and "(" not in b["city"]:
            town_region.setdefault(b["city"], b.get("region"))
    last = TODAY + timedelta(days=DAYS_AHEAD - 1)
    soon = [e for e in evs if parse_date(e["date"]) <= last]
    later = [e for e in evs if parse_date(e["date"]) > last]

    # by area: which breweries, which days
    areas = {}
    for e in soon:
        b = breweries.get(e.get("brewery"), {})
        for town in _towns(e, b):
            reg = town_region.get(town, b.get("region"))
            areas.setdefault(reg, {}).setdefault((e.get("brewery", ""), town), []).append(e)
    rows = ""
    for rid, _ in sp.REGIONS:
        if rid not in areas:
            continue
        items = "".join(
            f'<li><a href="{up}breweries/{brew_slugs[n]}/">{esc(n)}</a>{(", " + esc(town)) if town else ""}: '
            f'{", ".join(dict.fromkeys(parse_date(e["date"]).strftime("%A") for e in es))}</li>' if n in brew_slugs else ""
            for (n, town), es in sorted(areas[rid].items(), key=lambda kv: kv[1][0]["date"]))
        rows += f'<div class="area"><h3>{esc(region_name[rid])}</h3><ul>{items}</ul></div>'

    by_day = {}
    for e in soon:
        by_day.setdefault(parse_date(e["date"]), []).append(e)
    days = "".join(f'<h3 class="day">{"Today, " if d == TODAY else ""}{_day(d)}</h3><div class="list">'
                   + "".join(sp.event_item(e, up, brew_slugs) for e in es) + "</div>" for d, es in by_day.items())

    ahead = {}
    for e in later:
        ahead.setdefault(e.get("brewery", ""), []).append(e)
    more = "".join(
        f'<li><b>{esc(n)}</b>: ' + ", ".join(
            f'<a href="{up}events/{esc(event_slug(e))}/" title="{esc(e.get("title"))}">{sp.short(parse_date(e["date"]))}</a>' for e in es) + "</li>"
        for n, es in sorted(ahead.items()))

    span = f"{sp.short(TODAY)} to {sp.short(last)}"
    n_brew = len({e.get("brewery") for e in soon})
    count = f"{len(soon)} {noun} at {n_brew} {'brewery' if n_brew == 1 else 'breweries'} from {span}."
    body = (f"<h1>{esc(h1)}</h1><p class=\"lede\">{esc(count)} {esc(lede)}</p>"
            + (f'<h2>Find one near you</h2><div class="areas">{rows}</div>' if rows else "")
            + "<h2>Day by day</h2>"
            + (days or '<p class="empty">Nothing is listed for the next seven days yet. Check back tomorrow morning.</p>')
            + (f'<h2>Later dates</h2><ul class="later">{more}</ul>' if more else "")
            + signup(kind) + sp.browse_block(up, cities))
    sp.write(path, _page(title, f"{count} {desc}", path + "/", body, bool(evs)))
    return bool(evs), len(soon)


def _page(title, desc, path, body, listed):
    html = sp.shell(title, desc, path, body, 1, badge=True).replace("</style>", CSS + sp.BADGE_CSS + "</style>", 1)
    return html if listed else html.replace("<link rel=\"canonical\"", '<meta name="robots" content="noindex,follow">\n<link rel="canonical"', 1)


CSS = """
.areas{display:grid;grid-template-columns:1fr 1fr;gap:12px}.area{background:#fff;border:2px solid var(--ink);border-radius:14px;padding:12px 16px}
.area h3{font:900 16px/1.25 "Archivo",sans-serif;margin:0 0 6px}.area ul,.later{margin:0;padding-left:18px}.area li,.later li{margin:4px 0;font-size:15px}
.day{font:900 17px/1.25 "Archivo",sans-serif;margin:20px 0 10px}
@media(max-width:620px){.areas{grid-template-columns:1fr}}"""


def _ipas(releases, brew_slugs, breweries, cities):
    path, up = "new-ipa-releases", "../"
    ipas = [r for r in releases if IPA.search(str(r.get("style") or ""))]
    # cans and bottles first, because people can take those home
    order = {"can": 0, "bottle": 0, "": 1, "draft": 2}
    ipas.sort(key=lambda r: (order.get(str(r.get("format") or "").lower(), 1), not r.get("buy_url")))
    groups = [("Hazy IPAs", []), ("West Coast IPAs", []), ("More IPAs", [])]
    for r in ipas:
        s = str(r.get("style"))
        groups[0 if HAZY.search(s) else 1 if WEST.search(s) else 2][1].append(r)
    n_brew = len({r.get("brewery") for r in ipas})
    count = f"{len(ipas)} new and returning IPAs from {n_brew} Bay Area craft breweries this week"
    body = (f'<h1>New Bay Area IPA releases this week</h1><p class="lede">{count}: '
            + ", ".join(f"{len(g)} {name.replace('More IPAs', 'other IPAs').replace('Hazy', 'hazy')}" for name, g in groups if g)
            + ". Where a brewery sells the beer online, the Buy direct button goes to the brewery's own shop.</p>"
            + "".join(sp.section(name, [sp.release_item(r, up, brew_slugs, breweries) for r in g], "") for name, g in groups if g)
            + ("" if ipas else '<p class="empty">No new IPAs are listed yet this week. Check back tomorrow morning.</p>')
            + signup("ipa") + sp.browse_block(up, cities))
    sp.write(path, _page("New Bay Area IPA Releases This Week | Bay Area Beer Weekly",
                         f"{count}: hazy, West Coast and double IPAs, with links to buy direct from the brewery. Updated every morning.",
                         path + "/", body, bool(ipas)))
    return bool(ipas), len(ipas)


def build(upcoming, releases, breweries, brew_slugs, cities):
    """Writes the topic pages and returns the paths of those with listings (for sitemap.xml)."""
    trivia = [e for e in upcoming if is_trivia(e)]
    music = [e for e in upcoming if is_music(e)]
    results = {
        "trivia-nights": _event_topic(
            "trivia-nights", "Brewery Trivia Nights in the Bay Area This Week | Bay Area Beer Weekly",
            "Bay Area brewery trivia nights this week",
            "Updated every morning from the breweries' own listings.", "trivia nights", "trivia",
            "See the day, time and taproom for each one. Updated every morning.", trivia, brew_slugs, breweries, cities),
        "live-music": _event_topic(
            "live-music", "Breweries with Live Music in the Bay Area This Week | Bay Area Beer Weekly",
            "Bay Area breweries with live music this week",
            "Bands, jazz, jams, DJs and open mics in brewery taprooms, updated every morning.", "live music events", "live-music",
            "See who is playing, the time and the taproom. Updated every morning.", music, brew_slugs, breweries, cities),
        "new-ipa-releases": _ipas(releases, brew_slugs, breweries, cities),
    }
    print("Topic pages: " + ", ".join(f"{p} ({n} this week)" for p, (_, n) in results.items()))
    return [p + "/" for p, (listed, _) in results.items() if listed]
