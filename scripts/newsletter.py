"""Friday newsletter: build this week's email from the newest edition and save it in Buttondown.

Runs on GitHub Actions (.github/workflows/newsletter.yml) every Friday morning, after the Friday run
has published the new edition. Needs the BUTTONDOWN_API_KEY secret.

  python3 scripts/newsletter.py --preview      writes newsletter-preview.html only (no Buttondown)
  python3 scripts/newsletter.py                saves this week's email in Buttondown as a DRAFT
  NEWSLETTER_STATUS=about_to_send ...          sends it, but only if every check below passes
  python3 scripts/newsletter.py --check        runs the checks and reads the list of emails in Buttondown; saves and sends nothing
  NEWSLETTER_FORCE=1 ...                       builds it even if the newest edition is not from today (always a draft, never sent)

Sending: the email goes out only if the edition is from today, has events, releases and all 8 picture cards, and the
pictures (or, at the second run, the logo pictures) are on the live site. If not, the first Friday run leaves it for the second one (NEWSLETTER_LAST_TRY=1); if it is
still not right then, the email is saved as a draft and newsletter-report.md says why (the workflow turns it into an alert).
An edition is never sent twice: it must be missing from data/newsletter.json and from Buttondown's own list.

The top of the email comes from the edition's optional "intro" (without one, the email opens with a plain summary):
  {"welcome": "One or two sentences.",
   "go":    {"cards": [4 of {"brewery", "event": exact title, "date", "headline", "text"}],
             "more":  [{"label": "Trivia and games", "items": [{"brewery", "note": "Belmont"}]}]},
   "drink": {"cards": [4 of {"brewery", "beer": exact name, "text"}], "more": [{"label": "Hoppy", "items": [{"brewery"}]}]}}
Optional in a card: "photo" (a picture file in demo-photos/ to use instead of the usual one) and "focus" (0 = keep the top
of the picture, 1 = keep the bottom). Dates, times, cities and links are looked up in the listings, never typed in the intro.
"go" names every brewery with an event in the email's dates and "drink" every brewery with a release; any that are left out
are added at the end of that section.

  python3 scripts/newsletter.py --cards        cuts the card pictures to size into demo-photos/email/ (needs Pillow)

LAST RESORT (Tony approved this on Dec 26, 2026): a card without any usable photo gets the brewery's logo, whole, on a plain
background, or the brewery's name if it has no logo. --cards says so when it happens: first look for a real photo or choose
another event or beer that has one. ("photo": "logo" on a card asks for the logo.) demo-photos/email/logos/ holds a ready logo picture for every brewery, which the email
uses if a card's own picture is still missing at the second Friday run.

data/newsletter.json remembers which editions already have an email, so an edition gets only one.
"""
import html, json, os, re, sys, urllib.request, urllib.error
from utm import tag, FACEBOOK, INSTAGRAM  # tracking tags on links to breweries; our own pages
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo

SITE = os.environ.get("SITE", "https://bayareabeerweekly.com/").rstrip("/") + "/"
API = os.environ.get("BUTTONDOWN_API", "https://api.buttondown.com/v1/emails")
MAX_RELEASES, MAX_EVENTS, EVENT_DAYS = 15, 30, 8
PREVIEW = "--preview" in sys.argv
CARDS = "--cards" in sys.argv
CHECK = "--check" in sys.argv
FORCE = os.environ.get("NEWSLETTER_FORCE") == "1"
SENDING = os.environ.get("NEWSLETTER_STATUS", "draft") == "about_to_send" and not FORCE
LAST_TRY = os.environ.get("NEWSLETTER_LAST_TRY") == "1"
today = datetime.now(ZoneInfo("America/Los_Angeles")).date()

def stop(why):   # end the run as failed; the workflow sends newsletter-report.md as an alert
    open("newsletter-report.md", "w").write(why + "\n")
    sys.exit(why)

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
if not PREVIEW and not CARDS and not CHECK and not FORCE:
    if ed_date != today.isoformat():
        if SENDING and LAST_TRY:
            stop(f"The Friday email was NOT sent and no draft was made: the newest edition on the site is from {ed_date}, not today ({today}). "
                 "The Friday task may not have run or its update may not have been published.")
        print(f"Newest edition is {ed_date}, not today ({today}); the Friday run may not have published yet. No email made.")
        sys.exit(0)
    if ed_date in state["emails"]:
        print(f"Edition {ed_date} already has an email in Buttondown ({state['emails'][ed_date]}). Nothing to do.")
        sys.exit(0)

# Pictures: the same ones the site shows (demo-photos/, plus hand-picked ones in demo-photos/releases.json)
saved = load("demo-photos/index.json", {})
event_fix = load("demo-photos/events.json", {}).get("events", {})   # "skip_post": the event's post picture is wrong
def post_picture(x):
    return None if (event_fix.get(f"{x['brewery']}|{x.get('date')}|{x.get('title')}") or {}).get("skip_post") else saved.get(code(x.get("url")))
by_hand = load("demo-photos/releases.json", {})
said_no = set(load("data/photo-ok.json", {}).get("said_no", []))   # breweries that asked not to have their photos used
# Tony, Dec 29 and Dec 31, 2026: only breweries that said yes ("breweries" in data/photo-ok.json) get their photos; every other brewery gets its logo
_ok = load("data/photo-ok.json", {})
said_yes = set(_ok.get("breweries", [])) - said_no
if not _ok.get("every_brewery"):
    said_no |= ({b.get("name") for b in load("data/breweries.json", [])} | {x.get("brewery") for x in ed.get("releases", []) + ed.get("events", [])}) - said_yes
logos_from = _ok.get("logos_from")   # older setting: from this edition on, logos for every brewery
if bool(logos_from) and ed_date >= logos_from:
    said_no |= {b.get("name") for b in load("data/breweries.json", [])} | {x.get("brewery") for x in ed.get("releases", []) + ed.get("events", [])}
def picture_file(r):
    if r.get("brewery") in said_no:
        return None
    c, hand = code(r.get("source_url")), by_hand.get(f"{r.get('brewery')}|{r.get('beer')}") or {}
    if hand.get("slide") and c and f"{c}-{hand['slide']}" in saved:
        return saved[f"{c}-{hand['slide']}"]
    if hand.get("override"):
        return hand.get("file")
    if c and c in saved:
        return saved[c]
    return hand.get("file")
def picture(r):
    f = picture_file(r)
    return SITE + f if f else None

def nice_date(d):
    return d.strftime("%A, %B ") + str(d.day)

rels = ed.get("releases", [])
d0 = date.fromisoformat(ed_date)
evs = [e for e in ed.get("events", []) if d0 <= date.fromisoformat(e["date"]) < d0 + timedelta(days=EVENT_DAYS)]

# The email is written in HTML (inline styles, simple tables) so every email app shows it the same way.
INK, MUTED, ACCENT, LINE = "#141a24", "#5d6470", "#d9822b", "#e3dfd6"
def h(x):
    return html.escape(str(x or "").strip())
def link(url, text, color=ACCENT):  # the inner span keeps the colour when an email app or Buttondown recolours links
    return f'<a href="{h(url)}" style="color:{color};font-weight:bold;text-decoration:none"><span style="color:{color}">{h(text)}</span></a>'
def btn(url, text, dark):
    bg, fg = (INK, "#ffffff") if dark else ("#ffffff", INK)
    return (f'<a href="{h(url)}" style="display:inline-block;padding:6px 12px;margin:6px 6px 0 0;border:2px solid {INK};'
            f'border-radius:8px;background:{bg};color:{fg};font-size:14px;font-weight:bold;text-decoration:none"><span style="color:{fg}">{h(text)}</span></a>')
H2 = f'style="margin:28px 0 8px;font-size:22px;line-height:1.2;color:{INK}"'
out = []
P = f'style="margin:0 0 16px;font-size:16px;line-height:1.5;color:{INK}"'

# The top of the email: a title band, a welcome, then Where To Go and What To Drink as picture cards
cities = {b["name"]: re.split(r"\s*[(+]", b.get("city") or "")[0] for b in load("data/breweries.json", []) if b.get("name")}
taprooms = load("demo-photos/taprooms.json", {})
taprooms = taprooms.get("taprooms", taprooms)
def everyday(name):  # "Faction Brewing" -> "Faction", but "Alameda Brewing Co." -> "Alameda Brewing" (Alameda is a city)
    n = re.sub(r"(\s+(Brewing|Brewery|Brewers|Belgian|Beer|Beerworks|Works|Project|Co\.?))+$", "", name.strip())
    return re.sub(r"\s+Co\.?$", "", name.strip()) if n in cities.values() or n.endswith("&") else n
def find(c):  # the listing that a card is about
    if c.get("beer"):
        return next((r for r in rels if r["brewery"] == c.get("brewery") and r["beer"] == c["beer"]), None)
    return next((e for e in evs if e["brewery"] == c.get("brewery") and e["title"] == c.get("event") and c.get("date") in (None, e["date"])), None)
def go_link(x):
    return tag(x.get("buy_url") or x.get("url") or x.get("source_url"), "email", "friday_email", "top")
intro = ed.get("intro") if isinstance(ed.get("intro"), dict) else {}
SECTIONS = [("go", "Where To Go", evs, "Also hosting events", 380), ("drink", "What To Drink", rels, "Also releasing new beer", 460)]
def cards_of(key):  # [(card, its listing, its picture file)]; a card that matches no listing is dropped
    found = []
    for i, c in enumerate((intro.get(key) or {}).get("cards") or [], 1):
        x = find(c)
        if x:
            found.append((c, x, f"demo-photos/email/{ed_date}-{key}-{i}.jpg"))
        else:
            print(f"Card skipped, not in this edition's listings: {c.get('brewery')} / {c.get('beer') or c.get('event')}")
    return found

def card_source(c, x):   # the photo a card is cut from; None = no photo, so the card shows the brewery's logo
    if x["brewery"] in said_no:
        return None
    return c.get("photo") or (picture_file(x) if x.get("beer") else post_picture(x) or (taprooms.get(x["brewery"]) or {}).get("file"))  # events: own post picture first (Tony, Dec 26, 2026)
def credit(name, f):   # who the photo comes from: the shop or website it was taken from, else the brewery
    if not f or not os.path.exists(f):
        return ""        # no photo (the logo is shown)
    hand = next((v for v in [*by_hand.values(), *taprooms.values()] if isinstance(v, dict) and v.get("file") == f), {})
    site = hand.get("site")
    return "Photo: " + (site if site and site != "Instagram" else everyday(name))

logos = {b["name"]: b.get("logo") for b in load("data/breweries.json", []) if b.get("name")}
light_logos = {b["name"] for b in load("data/breweries.json", []) if b.get("logo_dark")}   # logos the site shows on a dark background
def logo_file(name):   # the ready logo picture of a brewery
    return "demo-photos/email/logos/" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".jpg"

if CARDS:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    os.makedirs("demo-photos/email/logos", exist_ok=True)
    def logo_picture(name, height):   # the whole logo on a plain background that it stands out from
        light, dark = (243, 240, 232), (27, 37, 51)
        try:
            logo = Image.open(logos.get(name) or "").convert("RGBA")
        except OSError:               # no logo, or one that can't be read: the brewery's name
            tile, words, size = Image.new("RGB", (588, height), light), everyday(name), 64
            while ImageDraw.Draw(tile).textlength(words, ImageFont.load_default(size)) > 480 and size > 20:
                size -= 4
            ImageDraw.Draw(tile).text((294, height // 2), words, fill=(20, 26, 36), font=ImageFont.load_default(size), anchor="mm")
            return tile
        w, h_ = logo.size
        corners = [logo.getpixel(c) for c in ((0, 0), (w - 1, 0), (0, h_ - 1), (w - 1, h_ - 1))]
        if all(c[3] > 250 for c in corners) and all(max(abs(a - b) for a, b in zip(c, corners[0])) < 25 for c in corners):
            back = corners[0][:3]     # the logo has its own background: continue it
        else:
            back = dark if name in light_logos else light
        scale = min(588 * 0.62 / w, height * 0.62 / h_)
        logo = logo.resize((max(1, round(w * scale)), max(1, round(h_ * scale))), Image.LANCZOS)
        tile = Image.new("RGB", (588, height), back)
        tile.paste(logo, ((588 - logo.width) // 2, (height - logo.height) // 2), logo)
        return tile
    for name in logos:   # ready logo pictures, for breweries that don't have one yet
        if not os.path.exists(logo_file(name)):
            logo_picture(name, 420).save(logo_file(name), quality=88)
    for key, _, _, _, height in SECTIONS:
        for c, x, f in cards_of(key):
            src = card_source(c, x)
            try:
                im = ImageOps.exif_transpose(Image.open(src or "")).convert("RGB")
            except OSError:
                logo_picture(x["brewery"], height).save(f, quality=88)
                if x["brewery"] in said_no:
                    print(f"{f}  logo, on purpose (data/photo-ok.json): {x['brewery']}. Don't look for a photo.")
                    continue
                print(f"{f}  LOGO USED, no photo found: {x['brewery']} / {x.get('beer') or x.get('title')}. "
                      "This is the last resort: first look for a real photo, or choose another event or beer that has one.")
                continue
            ImageOps.fit(im, (588, height), centering=(0.5, float(c.get("focus", 0.5)))).save(f, quality=85)
            print(f"{f}  from {src}")
    sys.exit(0)

live = {}
def on_site(f):   # is this picture on the live site?
    if f not in live:
        try:
            with urllib.request.urlopen(urllib.request.Request(SITE + f, headers={"User-Agent": "bayareabeerweekly"}), timeout=30) as resp:
                live[f] = resp.headers.get("Content-Type", "").startswith("image/")
        except OSError:
            live[f] = False
    return live[f]
def shown(x, f):   # the picture a card uses: its own, or as a last resort the brewery's logo; None if there is neither
    if x["brewery"] in said_no:   # also when the card was cut before the brewery said no
        f = logo_file(x["brewery"])
    if SENDING and LAST_TRY:
        return next((p for p in (f, logo_file(x["brewery"])) if os.path.exists(p) and on_site(p)), None)
    return next((p for p in (f, logo_file(x["brewery"])) if os.path.exists(p)), None)

def card(c, x, f):
    own, f = f, shown(x, f)
    by = credit(x["brewery"], card_source(c, x)) if f and f == own else ""
    by = f'<div style="font-size:11px;line-height:1.4;color:{MUTED};margin-top:4px">{h(by)}</div>' if by else ""
    if x.get("beer"):
        over = " · ".join(b for b in [everyday(x["brewery"]), cities.get(x["brewery"])] if b)
    else:
        d = date.fromisoformat(x["date"])
        over = " · ".join(b for b in [d.strftime("%a %b ") + str(d.day), re.sub(r"\s*[-–]\s*", "–", (x.get("time") or "").replace(":00", ""))] if b)
    title, url = c.get("headline") or x.get("beer") or x.get("title"), go_link(x)
    img = (f'<a href="{h(url)}"><img src="{SITE}{f}" alt="{h(title)}" width="294" style="display:block;width:100%;height:auto;border:0;border-radius:10px"></a>'
           if f else "")
    return (f'{img}{by}<div style="font-size:11px;line-height:1.4;letter-spacing:.05em;text-transform:uppercase;font-weight:bold;color:{MUTED};margin-top:8px">{h(over)}</div>'
            f'<div style="font-size:16px;line-height:1.25;margin-top:2px">{link(url, title, INK)}</div>'
            + (f'<div style="font-size:14px;line-height:1.4;color:{MUTED};margin-top:2px">{h(c.get("text"))}</div>' if c.get("text") else ""))
def section(key, head, items, also):
    firsts = {}   # every brewery with something this week, and its first listing
    for x in items:
        firsts.setdefault(x["brewery"], x)
    cards, named = cards_of(key), set()
    html_ = [f'<h2 style="margin:26px 0 12px;font-size:24px;line-height:1.2;color:{INK}">{head}</h2>']
    if cards:
        html_.append('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;table-layout:fixed">')
        for i in range(0, len(cards), 2):
            row = cards[i:i + 2]
            cells = "".join(f'<td width="50%" valign="top" style="width:50%;padding:0 {0 if j else 6}px 18px {6 if j else 0}px">{card(*t)}</td>' for j, t in enumerate(row))
            html_.append("<tr>" + cells + ("" if len(row) == 2 else '<td width="50%"></td>') + "</tr>")
            named |= {x["brewery"] for _, x, _ in row}
        html_.append("</table>")
    def line(label, entries):
        return (f'<p style="margin:0 0 10px;font-size:15px;line-height:1.5;color:{INK}"><b>{h(label)}:</b> '
                + ", ".join(link(go_link(firsts[n]), everyday(n)) + (f" ({h(note)})" if note else "") for n, note in entries) + "</p>")
    for g in (intro.get(key) or {}).get("more") or []:
        entries = []
        for i in g.get("items") or []:
            if i.get("brewery") in firsts and i["brewery"] not in named:
                entries.append((i["brewery"], i.get("note")))
                named.add(i["brewery"])
            elif i.get("brewery") not in firsts:
                print(f"{head}: {i.get('brewery')} has nothing listed this week, so it was left out.")
        if entries:
            html_.append(line(g.get("label"), entries))
    rest = [(n, None) for n in firsts if n not in named]   # every brewery is named, even one the intro forgot
    if rest:
        print(f"{head}: the intro left out {', '.join(n for n, _ in rest)}; added at the end of the section.")
        html_.append(line(also, rest))
    return "\n".join(html_)

if intro.get("welcome") and cards_of("go") and cards_of("drink"):
    out.append(f'<div style="background:{INK};border-radius:10px 10px 0 0;border-bottom:4px solid {ACCENT};padding:16px 20px;margin:0 0 18px">'
               f'<div style="color:#ffffff;font-size:24px;line-height:1.2;font-weight:bold">Bay Area Beer Weekly</div>'
               f'<div style="color:#c9ced8;font-size:14px;line-height:1.4;margin-top:3px">{h(d0.strftime("%B ") + str(d0.day) + d0.strftime(", %Y"))} · {len(evs)} events · {len(rels)} new releases</div></div>')
    out.append(f'<p {P}>{h(intro["welcome"])}</p>')
    for key, head, items, also, _ in SECTIONS:
        out.append(section(key, head, items, also))
    out.append(f'<p style="margin:18px 0 0;font-size:16px;line-height:1.5;color:{INK}">See everything, filter by region and find where to buy on {link(SITE, "bayareabeerweekly.com")}.</p>')
else:       # no intro this week: the plain summary
    out.append(f'<p {P}>{len(rels)} new releases from Bay Area craft breweries '
               f'this week, and {len(evs)} taproom events in the next seven days. Filter by region, find where to buy, and see everything on '
               f'{link(SITE, "bayareabeerweekly.com")}.</p>')
out.append(f'<h2 {H2}>New releases</h2>')
for r in rels[:MAX_RELEASES]:
    pic = picture(r)
    logo = logo_file(r["brewery"]) if r.get("brewery") in said_no else ""   # a brewery that said no: its logo (Tony, Dec 27, 2026)
    if logo and os.path.exists(logo):
        img = (f'<td width="112" valign="top" style="width:112px;padding:0 14px 0 0">'
               f'<img src="{SITE}{logo}" alt="{h(r.get("brewery"))}" width="112" style="display:block;width:112px;height:auto;border-radius:8px"></td>')
    else:
        img = (f'<td width="112" valign="top" style="width:112px;padding:0 14px 0 0">'
           f'<img src="{h(pic)}" alt="{h(r.get("beer"))}" width="112" style="display:block;width:112px;height:112px;object-fit:cover;border-radius:8px">'
           f'<div style="font-size:11px;line-height:1.3;color:{MUTED};margin-top:4px">{h(credit(r.get("brewery"), picture_file(r)))}</div></td>') if pic else ""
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
out.append(f'<p style="margin:16px 0 0;font-size:15px;color:{MUTED}">Follow Bay Area Beer Weekly on {link(FACEBOOK, "Facebook")} and {link(INSTAGRAM, "Instagram")}.</p>')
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
    stop("BUTTONDOWN_API_KEY is not set. Add it as a GitHub secret.")
DRAFTS = "Open it at https://buttondown.com/emails"
def api(method, url, data=None, extra=None):   # (answer, None) or (None, what went wrong)
    headers = {"Authorization": f"Token {key}", "Content-Type": "application/json", "User-Agent": "bayareabeerweekly"}
    headers.update(extra or {})
    req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data is not None else None,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode(errors='replace')[:500]}"
    except (OSError, ValueError) as e:
        return None, f"no clear answer ({e})"
def remember(email_id):
    state["emails"][ed_date] = email_id
    with open("data/newsletter.json", "w") as f:
        json.dump(state, f, indent=1)
        f.write("\n")

def not_ready():   # reasons not to send this week's email
    why = []
    if not rels: why.append("the edition has no new releases")
    if not evs: why.append("the edition has no events for the coming week")
    if not str(intro.get("welcome") or "").strip(): why.append("the welcome text is missing")
    for key_, head, *_ in SECTIONS:
        cards = cards_of(key_)
        if len(cards) != 4:
            why.append(f"{head} has {len(cards)} usable picture cards instead of 4")
        for _, x, f in cards:
            name = f"{x['brewery']} / {x.get('beer') or x.get('title')}"
            if LAST_TRY:   # by now the logo may stand in
                if not shown(x, f):
                    why.append(f"neither a picture nor a logo for {name} is on the live site")
            elif not os.path.exists(f) or not on_site(f):
                why.append(f"the picture for {name} is not on the live site")
    return why
def already_there():   # emails for this edition that Buttondown already has, whatever data/newsletter.json says
    res, err = api("GET", f"{API}?creation_date__start={ed_date}&excluded_fields=body")
    if err or not isinstance(res, dict) or "results" not in res:
        return None, err or "unexpected answer"
    end = f"({d0.strftime('%b')} {d0.day})"
    return [m for m in res["results"] if str(m.get("subject", "")).endswith(end) and m.get("status") != "deleted"], None

if CHECK:
    found, err = already_there()
    print("Reasons not to send:", not_ready() or "none")
    print("Buttondown's list could not be read: " + err if err else f"Emails for {ed_date} in Buttondown: {[(m.get('id'), m.get('status'), m.get('subject')) for m in found]}")
    sys.exit(1 if err else 0)

if SENDING:
    why = not_ready()
    if why and not LAST_TRY:
        print("Not ready to send yet; the second Friday run will try again: " + "; ".join(why))
        sys.exit(0)
    found, err = already_there()
    if err:
        stop(f"The Friday email was NOT sent: Buttondown's list of emails could not be read, so it was not certain that it hadn't gone out already. {err}")
    if found:
        remember(found[0].get("id") or "saved")
        if any(m.get("status") != "draft" for m in found):
            print(f"Buttondown already sent or is sending the email for {ed_date}. Nothing to do.")
            sys.exit(0)
        stop(f"The Friday email was NOT sent: Buttondown already holds a draft for it. {DRAFTS}, check it and publish it there.")
    res, err = api("POST", API, {"subject": subject, "body": body, "status": "draft"})   # a draft first, then sent
    if err or not res.get("id"):
        stop(f"The Friday email was NOT sent: Buttondown did not confirm the draft. {err or 'no id in the answer'}")
    remember(res["id"])
    if why:
        stop("The Friday email was saved as a draft and NOT sent, because " + "; ".join(why) + f". {DRAFTS}, check it and publish it there if it looks right.")
    # Buttondown's one-time "yes, really send" confirmation for API keys on newer API versions (Tony, Jan 1, 2027)
    _, err = api("PATCH", f"{API}/{res['id']}", {"status": "about_to_send"}, {"X-Buttondown-Live-Dangerously": "true"})
    if err:   # no clear answer: ask Buttondown what happened instead of trying again
        now, _ = api("GET", f"{API}/{res['id']}")
        if (now or {}).get("status") in (None, "draft"):
            stop(f"The Friday email is probably still a draft: Buttondown did not confirm that it is sending it. {DRAFTS} and look at its status before you publish it. {err}")
    print(f"Sending from Buttondown: {subject}")
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write("sent=1\n")   # closes an earlier alert
    sys.exit(0)

existing = state["emails"].get(ed_date)   # with NEWSLETTER_FORCE=1, an existing draft is updated instead of making a second one
draft = {"subject": subject, "body": body, "status": "draft"}
res = err = None
if existing and existing != "saved":
    now, _ = api("GET", f"{API}/{existing}")
    if (now or {}).get("status") == "draft":
        res, err = api("PATCH", f"{API}/{existing}", draft)
if not res and not err:   # none yet, or it was already sent (or deleted): make a new draft
    res, err = api("POST", API, draft)
if err:
    stop(f"The Friday draft could not be saved: Buttondown refused the email. {err}")
remember(res.get("id") or "saved")
print(f"Saved in Buttondown as a draft: {subject}")
