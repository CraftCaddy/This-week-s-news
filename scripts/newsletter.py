"""Friday newsletter: build this week's email from the newest edition and save it in Buttondown.

Runs on GitHub Actions (.github/workflows/newsletter.yml) every Friday morning, after the Friday run
has published the new edition. Needs the BUTTONDOWN_API_KEY secret.

  python3 scripts/newsletter.py --preview      writes newsletter-preview.html only (no Buttondown)
  python3 scripts/newsletter.py                saves this week's email in Buttondown as a DRAFT
  NEWSLETTER_STATUS=about_to_send ...          sends it instead of saving a draft (not used yet)
  NEWSLETTER_FORCE=1 ...                       builds it even if the newest edition is not from today

The email opens with the edition's optional "intro": {"welcome": [...], "where_to_go": [...], "what_to_drink": [...]},
each a list of paragraphs with links as [Brewery name](https://...). Where To Go names every brewery with an event in the
email's dates and What To Drink every brewery with a release; any the text leaves out are added at the end of that section.
That text is the left column and the releases are the right column; on a phone the releases follow the text.
Without an intro the email opens with a plain count of releases and events, then the releases across the whole width.

data/newsletter.json remembers which editions already have an email, so an edition gets only one.
"""
import html, json, os, re, sys, urllib.request, urllib.error
from utm import tag  # tracking tags on links to breweries
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo

SITE = os.environ.get("SITE", "https://bayareabeerweekly.com/").rstrip("/") + "/"
API = "https://api.buttondown.com/v1/emails"
MAX_RELEASES, MAX_EVENTS, EVENT_DAYS = 15, 30, 8
PREVIEW = "--preview" in sys.argv
FORCE = os.environ.get("NEWSLETTER_FORCE") == "1"
STATUS = os.environ.get("NEWSLETTER_STATUS", "draft")
today = datetime.now(ZoneInfo("America/Los_Angeles")).date()

def load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default

def code(url):
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|tv)/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else None

def md(s):  # keep text from breaking Markdown
    return re.sub(r"([\[\]*_`<>#|])", r"\\\1", str(s or "").strip())

eds = load("data/editions.json", {}).get("editions", [])
if not eds:
    sys.exit("No editions found.")
ed_date = eds[0]["date"]
ed = load(eds[0]["file"], {})
state = load("data/newsletter.json", {"note": "Editions that already have a Friday email in Buttondown.", "emails": {}})
if not PREVIEW and not FORCE:
    if ed_date != today.isoformat():
        print(f"Newest edition is {ed_date}, not today ({today}); the Friday run may not have published yet. No email made.")
        sys.exit(0)
    if ed_date in state["emails"]:
        print(f"Edition {ed_date} already has an email in Buttondown ({state['emails'][ed_date]}). Nothing to do.")
        sys.exit(0)

# Pictures: the same ones the site shows (demo-photos/, plus hand-picked ones in demo-photos/releases.json)
saved = load("demo-photos/index.json", {})
by_hand = load("demo-photos/releases.json", {})
def picture(r):
    c, hand = code(r.get("source_url")), by_hand.get(f"{r.get('brewery')}|{r.get('beer')}") or {}
    if hand.get("slide") and c and f"{c}-{hand['slide']}" in saved:
        return SITE + saved[f"{c}-{hand['slide']}"]
    if hand.get("override"):
        return SITE + hand["file"] if hand.get("file") else None
    if c and c in saved:
        return SITE + saved[c]
    return SITE + hand["file"] if hand.get("file") else None

def nice_date(d):
    return d.strftime("%A, %B ") + str(d.day)

rels = ed.get("releases", [])
d0 = date.fromisoformat(ed_date)
evs = [e for e in ed.get("events", []) if d0 <= date.fromisoformat(e["date"]) < d0 + timedelta(days=EVENT_DAYS)]

# The email is written in HTML (inline styles, simple tables) so every email app shows it the same way.
INK, MUTED, ACCENT, LINE = "#141a24", "#5d6470", "#d9822b", "#e3dfd6"
def h(x):
    return html.escape(str(x or "").strip())
def link(url, text):
    return f'<a href="{h(url)}" style="color:{ACCENT};font-weight:bold;text-decoration:none">{h(text)}</a>'
def btn(url, text, dark):
    bg, fg = (INK, "#ffffff") if dark else ("#ffffff", INK)
    return (f'<a href="{h(url)}" style="display:inline-block;padding:6px 12px;margin:6px 6px 0 0;border:2px solid {INK};'
            f'border-radius:8px;background:{bg};color:{fg};font-size:14px;font-weight:bold;text-decoration:none">{h(text)}</a>')
H2 = f'style="margin:28px 0 8px;font-size:22px;line-height:1.2;color:{INK}"'
H2_TOP = H2.replace("margin:28px", "margin:0")
out = []
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
def story(text):  # one paragraph of the edition's "intro": plain text, with links written as [words](https://...)
    parts = LINK.split(text)
    return "".join(html.escape(parts[i]) + (link(tag(parts[i + 2], "email", "friday_email", "story"), parts[i + 1]) if i + 2 < len(parts) else "")
                   for i in range(0, len(parts), 3))
def short(name):  # "Faction Brewing" -> "faction", so the story can use a brewery's everyday name
    return re.sub(r"(\s+(brewing|brewery|brewers|belgian|beer|beerworks|works|project|co\.?))+$", "", name.strip(), flags=re.I).lower()
def left_out(paras, items):  # breweries in items whose name is not a link in the paragraphs: {name: its first item}
    named = [t.lower() for p in paras for t, _ in LINK.findall(p)]
    firsts = {}
    for x in items:
        firsts.setdefault(x["brewery"], x)
    return {n: x for n, x in firsts.items() if not any(re.match(re.escape(short(n)) + r"(?!\w)", t) for t in named)}
P = f'style="margin:0 0 16px;font-size:16px;line-height:1.5;color:{INK}"'
intro = ed.get("intro") if isinstance(ed.get("intro"), dict) else {}
def paras(key):
    v = intro.get(key)
    return [p.strip() for p in v if isinstance(p, str) and p.strip()] if isinstance(v, list) else []
welcome, go, drink = paras("welcome"), paras("where_to_go"), paras("what_to_drink")
two_columns = bool(welcome and go and drink)
if two_columns:   # the week's story, written with the edition
    out += [f'<p {P}>{story(p)}</p>' for p in welcome]
    for head, ps, items, also in [("Where To Go", go, evs, "Also hosting events"), ("What To Drink", drink, rels, "Also releasing new beer")]:
        out.append(f'<h2 {H2}>{head}</h2>')
        out += [f'<p {P}>{story(p)}</p>' for p in ps]
        rest = left_out(ps, items)   # every brewery is named, even one the story forgot
        if rest:
            print(f"{head}: the story left out {', '.join(rest)}; added at the end of the section.")
            out.append(f'<p {P}>{also}: ' + ", ".join(
                link(tag(u, "email", "friday_email", "story"), n) if (u := x.get("buy_url") or x.get("url") or x.get("source_url")) else h(n)
                for n, x in rest.items()) + '.</p>')
    out.append(f'<p {P}>See every release and event, filter by region and find where to buy on {link(SITE, "bayareabeerweekly.com")}.</p>')
else:       # no story this week: the plain summary
    out.append(f'<p {P}>{len(rels)} new releases from Bay Area craft breweries '
               f'this week, and {len(evs)} taproom events in the next seven days. Filter by region, find where to buy, and see everything on '
               f'{link(SITE, "bayareabeerweekly.com")}.</p>')
def col(width, inner, pad=0):  # one column: side by side where there is room, stacked on a phone (works without media queries)
    return (f'<div style="display:inline-block;vertical-align:top;width:100%;max-width:{width}px;font-size:16px">'
            f'<div style="padding-right:{pad}px">{inner}</div></div>')
if two_columns:   # the story on the left, a compact list of the releases on the right
    side = [f'<h2 {H2_TOP}>New releases</h2>']
    for r in rels[:MAX_RELEASES]:
        pic = picture(r)
        img = (f'<td width="64" valign="top" style="width:64px;padding:0 10px 0 0">'
               f'<img src="{h(pic)}" alt="{h(r.get("beer"))}" width="64" style="display:block;width:64px;height:64px;object-fit:cover;border-radius:8px"></td>') if pic else ""
        meta = " · ".join(h(b) for b in [r.get("style"), (str(r.get("abv")) + "% ABV") if r.get("abv") else ""] if b)
        buttons = (btn(tag(r["buy_url"], "email", "friday_email", "buy_direct"), "Buy direct", True) if r.get("buy_url") else "") + (btn(tag(r["source_url"], "email", "friday_email", "release_details"), "Details", False) if r.get("source_url") else "")
        side.append(f'<div style="border-top:1px solid {LINE};padding:12px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
                    f'<tr>{img}<td valign="top" style="font-size:14px;line-height:1.35;color:{INK}">'
                    f'<div style="font-size:11px;letter-spacing:.04em;text-transform:uppercase;color:{MUTED};font-weight:bold">{h(r.get("brewery"))}</div>'
                    f'<div style="font-size:16px;font-weight:bold;margin:2px 0">{h(r.get("beer"))}</div>'
                    + (f'<div style="font-size:13px;color:{MUTED}">{meta}</div>' if meta else "")
                    + '</td></tr>' + (f'<tr><td colspan="{2 if img else 1}">{buttons}</td></tr>' if buttons else "") + '</table></div>')
    if len(rels) > MAX_RELEASES:
        side.append(f'<p style="margin:12px 0 0;font-size:15px">{link(SITE + "#releases", f"See all {len(rels)} releases and where to buy them →")}</p>')
    out = [f'<div style="max-width:600px">{col(335, "".join(out), 20)}{col(245, "".join(side))}</div>']
else:             # no story: the releases across the whole width
    out.append(f'<h2 {H2}>New releases</h2>')
    for r in rels[:MAX_RELEASES]:
        pic = picture(r)
        img = (f'<td width="112" valign="top" style="width:112px;padding:0 14px 0 0">'
               f'<img src="{h(pic)}" alt="{h(r.get("beer"))}" width="112" style="display:block;width:112px;height:112px;object-fit:cover;border-radius:8px"></td>') if pic else ""
        meta = " · ".join(h(b) for b in [r.get("style"), (str(r.get("abv")) + "% ABV") if r.get("abv") else "", r.get("format")] if b)
        buttons = (btn(tag(r["buy_url"], "email", "friday_email", "buy_direct"), "Buy direct", True) if r.get("buy_url") else "") + (btn(tag(r["source_url"], "email", "friday_email", "release_details"), "Details", False) if r.get("source_url") else "")
        out.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border-top:1px solid {LINE}">'
                   f'<tr><td style="padding:16px 0" valign="top"><table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>{img}'
                   f'<td valign="top" style="font-size:15px;line-height:1.45;color:{INK}">'
                   f'<div style="font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:{MUTED};font-weight:bold">{h(r.get("brewery"))}</div>'
                   f'<div style="font-size:18px;font-weight:bold;margin:2px 0">{h(r.get("beer"))}</div>'
                   + (f'<div style="font-size:14px;color:{MUTED}">{meta}</div>' if meta else "")
                   + (f'<div style="margin-top:4px">{h(r.get("description"))}</div>' if r.get("description") else "")
                   + (f'<div>{buttons}</div>' if buttons else "")
                   + '</td></tr></table></td></tr></table>')
    if len(rels) > MAX_RELEASES:
        out.append(f'<p style="margin:12px 0 0;font-size:16px">{link(SITE + "#releases", f"See all {len(rels)} releases and where to buy them →")}</p>')
out.append(f'<h2 {H2}>Coming up</h2>')
day = None
for e in evs[:MAX_EVENTS]:
    d = date.fromisoformat(e["date"])
    if d != day:
        day = d
        out.append(f'<h3 style="margin:20px 0 6px;padding-bottom:4px;border-bottom:2px solid {INK};font-size:15px;letter-spacing:.06em;'
                   f'text-transform:uppercase;color:{INK}">{h(nice_date(d))}</h3>')
    where = " · ".join(h(x) for x in [e.get("time"), e.get("location")] if x)
    title = link(tag(e["url"], "email", "friday_email", "event"), e.get("title")) if e.get("url") else f'<b>{h(e.get("title"))}</b>'
    out.append(f'<p style="margin:0 0 10px;font-size:15px;line-height:1.45;color:{INK}">{title}<br>'
               f'<span style="color:{MUTED}">{h(e.get("brewery"))}{(" · " + where) if where else ""}</span></p>')
if len(evs) > MAX_EVENTS:
    out.append(f'<p style="margin:12px 0 0;font-size:16px">{link(SITE + "#events", f"See all {len(evs)} events →")}</p>')
out.append(f'<p style="margin:28px 0 0;font-size:13px;color:{MUTED}">Releases sell out and plans change, so check with the brewery before you go.</p>')
out.append(f'<p style="margin:16px 0 0;font-size:15px;color:{MUTED}">Did someone forward you this? {link(SITE, "Subscribe to this newsletter")}.</p>')
body = "\n".join(out)
subject = f"This week in Bay Area craft beer: {len(evs)} events, {len(rels)} new releases ({d0.strftime('%b')} {d0.day})"

if PREVIEW:
    open("newsletter-preview.html", "w").write(f'<html><head><meta charset="utf-8"><title>{h(subject)}</title></head>'
                                              f'<body style="max-width:600px;margin:20px auto;font-family:Helvetica,Arial,sans-serif">'
                                              f'<h1 style="font-size:24px">{h(subject)}</h1>{body}</body></html>')
    print(f"Preview written: newsletter-preview.html ({len(rels)} releases, {len(evs)} events)")
    sys.exit(0)

key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
if not key:
    sys.exit("BUTTONDOWN_API_KEY is not set. Add it as a GitHub secret.")
existing = state["emails"].get(ed_date)   # with NEWSLETTER_FORCE=1, an existing draft is updated instead of making a second one
url, method = (f"{API}/{existing}", "PATCH") if existing and existing != "saved" else (API, "POST")
req = urllib.request.Request(url, method=method, data=json.dumps({"subject": subject, "body": body, "status": STATUS}).encode(),
                             headers={"Authorization": f"Token {key}", "Content-Type": "application/json", "User-Agent": "bayareabeerweekly"})
def send(req):
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode(errors='replace')[:500]}"
res, err = send(req)
if err and method == "PATCH":   # that email was already sent (or deleted): make a new draft instead
    method = "POST"
    res, err = send(urllib.request.Request(API, method="POST", data=req.data, headers=dict(req.header_items())))
if err:
    sys.exit(f"Buttondown refused the email: {err}")
state["emails"][ed_date] = res.get("id", existing or "saved")
json.dump(state, open("data/newsletter.json", "w"), indent=1)
open("data/newsletter.json", "a").write("\n")
print(f"{'Updated' if method == 'PATCH' else 'Saved'} in Buttondown as {STATUS}: {subject}")
