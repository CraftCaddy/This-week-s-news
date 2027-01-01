"""Weekly Instagram and Facebook post, made from the newest edition (Tony approved the look on Dec 26, 2026).
KEEP THIS TEMPLATE (Tony, Dec 31, 2026, about the Dec 25 post): the same cover (logo grid, date range, "Where To Go &
What To Drink", counts), the same slides and the same caption layout (intro line, WHERE TO GO, WHAT TO DRINK, "See everything
and find where to buy", hashtags). Only each week's beers and events change. Don't redesign it unless Tony asks.

Runs on GitHub Actions (.github/workflows/social.yml) after the Friday email. Needs the META_PAGE_TOKEN secret:
a long-lived access token of the Facebook PAGE Bay Area Beer Weekly, which is linked to @bay_area_beer_weekly.

  python3 scripts/social_post.py slides          makes the 10 slides and both captions in social-out/ (posts nothing)
                                                 (SOCIAL_TEST=1: with stand-in stories if the edition has no cards yet)
  python3 scripts/social_post.py check           tests the token and hands the slides to Meta WITHOUT publishing them
  python3 scripts/social_post.py post            publishes, only if SOCIAL_POSTING=on and every check passes

The 8 stories are the picture cards of the Friday email: the edition's "intro" (see scripts/newsletter.py).
PHOTOS (Tony, Dec 29 and Dec 31, 2026): only breweries that said yes ("breweries" in data/photo-ok.json) get their photo;
every other brewery gets its logo. A brewery in "said_no" always gets its logo. No photo = the logo, or the brewery's name if it has no logo.
REEL (Tony, Dec 31, 2026): 2 hours after the slide post, the same slides go to Instagram as a Reel with a song from Instagram's own
music library (data/social-reel.json). "python3 scripts/social_post.py reel" posts it; "check" also tests the song and the Reel upload.

By hand: SOCIAL_NOW=2026-12-25 posts that edition now, with the stories in data/social-extra/2026-12-25.json. Only when Tony asks.

Never twice: data/social.json remembers what was posted, and before posting, the accounts themselves are asked whether
this week's post is already there. If something is missing, the first Friday run leaves it for the second one
(SOCIAL_LAST_TRY=1); if it is still missing then, nothing is posted and social-report.md says why (the workflow makes it an alert).
The slides must be on a public address, because Instagram fetches them: the workflow puts them on the branch
"social-slides" and passes the address in SLIDES_URL.
"""
import base64, html, io, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MODE = sys.argv[1] if len(sys.argv) > 1 else "slides"
API = os.environ.get("META_API", "https://graph.facebook.com/v27.0")
TOKEN = os.environ.get("META_PAGE_TOKEN", "").strip()
SLIDES_URL = os.environ.get("SLIDES_URL", "").rstrip("/")
LAST_TRY = os.environ.get("SOCIAL_LAST_TRY") == "1"
ON = os.environ.get("SOCIAL_POSTING", "off") == "on"
NOW = os.environ.get("SOCIAL_NOW", "").strip()   # a post by hand that Tony asked for: the date of the edition to post
FRIDAY = (os.environ.get("SOCIAL_FRIDAY") == "1" or MODE in ("post", "reel")) and not NOW
REEL = os.environ.get("SOCIAL_REEL") == "1" or MODE == "reel"   # the weekly Reel, 2 hours after the slide post (data/social-reel.json)   # the scheduled run: only this week's edition counts
TEST = os.environ.get("SOCIAL_TEST") == "1" or MODE == "check"      # a test by hand: may use stand-in stories
IG_NAME, IG_ID, PAGE_NAME = "bay_area_beer_weekly", "17841457406074388", "Bay Area Beer Weekly"
OUT, STATE = "social-out", "data/social.json"
EVENT_DAYS = 8   # the same days as the email
POLL = float(os.environ.get("SOCIAL_POLL", "5"))
today = datetime.now(ZoneInfo("America/Los_Angeles")).date()


def load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default
def output(name, value):
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"{name}={value}\n")
def stop(why):   # end as failed; the workflow sends social-report.md as an alert
    open("social-report.md", "w").write(why + "\n")
    sys.exit(why)
def wait_or_stop(why):   # not ready: leave it for the second run, or give up if this is the second run
    if FRIDAY and not LAST_TRY:
        print("Not ready yet; the second Friday run will try again: " + why)
        sys.exit(0)
    stop("The Friday Instagram and Facebook post was NOT published: " + why)


# ---- The week's stories -------------------------------------------------------------------------------------------
edition_file = os.environ.get("SOCIAL_EDITION") or (f"editions/{NOW}.json" if NOW else None)
if not edition_file:
    eds = load("data/editions.json", {}).get("editions", [])
    if not eds:
        stop("No editions found.")
    edition_file = eds[0]["file"]
ed = load(edition_file, {})
ed_date = ed.get("date") or ""
if not ed_date:
    stop(f"{edition_file} could not be read.")
extra = load(f"data/social-extra/{NOW}.json", {}) if NOW else {}   # {"from": first day of events to show, "intro": like the edition's}
if NOW and not extra.get("intro"):
    stop(f"data/social-extra/{NOW}.json, with the stories for this post, is missing.")
last_day = date.fromisoformat(ed_date) + timedelta(days=EVENT_DAYS - 1)
d0 = date.fromisoformat(extra.get("from") or ed_date)
rels = ed.get("releases", [])
evs = [e for e in ed.get("events", []) if d0 <= date.fromisoformat(e["date"]) <= last_day]
intro = extra.get("intro") or (ed.get("intro") if isinstance(ed.get("intro"), dict) else {})
people = {b["name"]: b for b in load("data/breweries.json", []) if b.get("name")}
base_city = {n: re.split(r"\s*[(+]", b.get("city") or "")[0].strip() for n, b in people.items()}
photo_ok = load("data/photo-ok.json", {})
allowed = set(photo_ok.get("breweries", []))
if photo_ok.get("every_brewery") or ed_date in photo_ok.get("editions", []):   # Tony, Dec 26, 2026: use every brewery's photo
    allowed |= set(people)
refused = set(photo_ok.get("said_no", []))   # a no always wins
allowed -= refused
if photo_ok.get("logos_from") and ed_date >= photo_ok["logos_from"]:   # Tony, Dec 29, 2026: from this edition on, logos and no brewery photos
    allowed = set()
for n in (allowed | refused) - set(people):
    print(f"data/photo-ok.json: '{n}' is not a name in data/breweries.json, so it has no effect.")

if MODE == "post":
    if not ON:
        print("Automatic posting is switched off (SOCIAL_POSTING in .github/workflows/social.yml). Nothing posted.")
        sys.exit(0)
if FRIDAY:
    if ed_date != today.isoformat():
        wait_or_stop(f"the newest edition on the site is from {ed_date}, not today ({today}).")

    if MODE == "slides" and not REEL and set(load(STATE, {}).get("posts", {}).get(ed_date, {})) >= {"instagram", "facebook"}:
        print(f"The post for {ed_date} is already on Instagram and Facebook. Nothing to do.")
        sys.exit(0)

def everyday(name):   # as in scripts/newsletter.py: "Faction Brewing" -> "Faction"
    n = re.sub(r"(\s+(Brewing|Brewery|Brewers|Belgian|Beer|Beerworks|Works|Project|Co\.?))+$", "", name.strip())
    return re.sub(r"\s+Co\.?$", "", name.strip()) if n in base_city.values() or n.endswith("&") else n
def handle(name):   # "" = no tag: the brewery's plain name is used
    if ed_date in photo_ok.get("no_tags", []):
        return ""
    h = (people.get(name, {}).get("instagram") or "").strip().lstrip("@")
    return h if re.fullmatch(r"[A-Za-z0-9._]+", h) else ""
def short(d):
    return d.strftime("%a %b ") + str(d.day)
def long(d):
    return d.strftime("%B ") + str(d.day)
def place(x):   # the city of an event, or "" if it isn't certain
    b = people.get(x["brewery"], {})
    where = " ".join([x.get("location") or ""] + (x.get("location_names") or []))
    def named(names):
        return max((n for n in names if n and re.search(rf"\b{re.escape(n)}\b", where)), key=len, default="")
    one_place = len(b.get("locations") or []) < 2 and "+" not in (b.get("city") or "")
    return named(set(base_city.values())) or (base_city.get(x["brewery"], "") if one_place else named(l.get("name", "") for l in b.get("locations") or []))

photo_index = load("demo-photos/index.json", {})
event_fix = load("demo-photos/events.json", {}).get("events", {})   # "skip_post": the event's post picture is wrong
photo_by_hand = load("demo-photos/releases.json", {})
taprooms = load("demo-photos/taprooms.json", {})
taprooms = taprooms.get("taprooms", taprooms)
def photo(card, x):   # the brewery's photo file, only if the brewery agreed
    if x["brewery"] not in allowed or card.get("photo") == "logo":
        return None
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|tv)/([A-Za-z0-9_-]+)", x.get("source_url") or x.get("url") or "")
    code = m.group(1) if m else None
    if x.get("beer"):
        hand = photo_by_hand.get(f"{x['brewery']}|{x['beer']}") or {}
        usual = (photo_index.get(f"{code}-{hand['slide']}") if hand.get("slide") else None) or (hand.get("file") if hand.get("override") else None) \
            or photo_index.get(code) or hand.get("file")
    else:
        skip = (event_fix.get(f"{x['brewery']}|{x.get('date')}|{x.get('title')}") or {}).get("skip_post")
        usual = (None if skip else photo_index.get(code)) or (taprooms.get(x["brewery"]) or {}).get("file")  # events: own post picture first (Tony, Dec 26, 2026)
    f = card.get("photo") or usual
    return f if f and os.path.exists(f) else None

def find(c):
    if c.get("beer"):
        return next((r for r in rels if r["brewery"] == c.get("brewery") and r["beer"] == c["beer"]), None)
    return next((e for e in evs if e["brewery"] == c.get("brewery") and e["title"] == c.get("event") and c.get("date") in (None, e["date"])), None)
def cards_of(key, items):
    found = [(c, find(c)) for c in (intro.get(key) or {}).get("cards") or []]
    found = [(c, x) for c, x in found if x]
    if len(found) != 4 and TEST:   # a test may run before the week's cards are written: take the first 4 breweries
        firsts = {}
        for x in items:
            firsts.setdefault(x["brewery"], x)
        found = [({"text": ""}, x) for x in list(firsts.values())[:4]]
    return found
go, drink = cards_of("go", evs), cards_of("drink", rels)
if len(go) != 4 or len(drink) != 4:
    wait_or_stop(f"the edition has {len(go)} usable event cards and {len(drink)} usable beer cards instead of 4 and 4.")

def credit(name, f):   # who the photo comes from: a shop or website it was taken from, else the brewery's Instagram account
    hand = next((v for v in photo_by_hand.values() if isinstance(v, dict) and v.get("file") == f), None) \
        or next((v for v in taprooms.values() if isinstance(v, dict) and v.get("file") == f), None) or {}
    site = hand.get("site")
    if hand.get("instagram"):
        return hand["instagram"] if hand["instagram"].startswith("@") else "@" + hand["instagram"]
    if site and site != "Instagram":
        return site
    return "@" + handle(name) if handle(name) else everyday(name)

stories = []
for key, cards in (("go", go), ("drink", drink)):
    for c, x in cards:
        name = x["brewery"]
        if key == "go":
            t = re.sub(r"\s*[-–]\s*", "–", (x.get("time") or "").replace(":00", ""))
            named = everyday(name).lower() in (c.get("headline") or x["title"]).lower()   # some logos have no name in them
            over = " · ".join(p for p in [short(date.fromisoformat(x["date"])), t, "" if named else everyday(name)] if p)
        else:
            over = " · ".join(p for p in [everyday(name), base_city.get(name)] if p)
        stories.append({"key": key, "brewery": name, "x": x, "over": over, "title": c.get("headline") or x.get("beer") or x["title"],
                        "text": c.get("text") or "", "photo": photo(c, x), "focus": float(c.get("focus", 0.5))})
# Slides alternate event, beer, event, beer..., so people who swipe only a little see both (Tony, Dec 26, 2026).
# The captions keep the two lists, which use "stories" in its own order.
in_slides = [s for pair in zip(stories[:4], stories[4:]) for s in pair]


# ---- Captions -----------------------------------------------------------------------------------------------------
MARKS = ("WHERE TO GO", "WHAT TO DRINK")   # also how an earlier post is recognised
def caption(instagram):
    who = lambda n: "@" + handle(n) if instagram and handle(n) else everyday(n)
    hello = re.sub(r"^Welcome to Bay Area Beer Weekly[.!]\s*", "", str(intro.get("welcome") or "").strip())
    if not hello or re.search(r"\b(e-?mail|newsletter|inbox|subscri\w*)\b", hello, re.I):
        hello = f"{len(evs)} events and {len(rels)} new releases from Bay Area craft breweries this week."
    lines = [hello, "", MARKS[0]]
    for s in stories:
        if s["key"] == "drink" and MARKS[1] not in lines:
            lines += ["", MARKS[1]]
        w, short_name = who(s["brewery"]), everyday(s["brewery"])
        if s["key"] == "go":
            named = re.sub(rf"\b{re.escape(short_name)}(?!\w)", lambda m: w, s["title"], count=1)
            if w not in named:
                named += f" at {w}"
            city = place(s["x"])
            line = ", ".join(p for p in [named, "" if city in s["text"] else city] if p) + f" ({short(date.fromisoformat(s['x']['date']))})"
        else:
            line = f"{s['title']} from {w}"
        lines.append(f"{line}: {s['text']}" if s["text"] else line)
    end = ["", "See everything and find where to buy: " + ("bayareabeerweekly.com (link in bio)." if instagram else "https://bayareabeerweekly.com"),
           "Get this list by email every Thursday: sign up at bayareabeerweekly.com"]
    shown = list(dict.fromkeys(everyday(s["brewery"]) for s in stories if s["photo"]))   # tagged above already: saves tags
    if shown:
        end += ["", "Photos: " + ", ".join(shown)]
    if instagram:
        end += ["", "#bayareabeer #craftbeer #bayareabreweries"]

    # The other breweries of the week. Instagram allows 20 tags, so after those the names are plain, and 2,200 characters.
    featured = {s["brewery"] for s in stories}
    more = [[n for n in dict.fromkeys(x["brewery"] for x in items) if n not in featured]
            for items in (sorted(evs, key=lambda e: e["date"]), rels)]
    left, tagged = 20 - "\n".join(lines + end).count("@"), [[], []]
    for turn in range(max(map(len, more), default=0)):   # events and beers take turns, so both lists get tags
        for i in (0, 1):
            n = more[i][turn] if turn < len(more[i]) else ""
            if instagram and handle(n) and left > 0 and n not in tagged[0] + tagged[1]:
                tagged[i].append(n)
                left -= 1
    lists = [[who(n) for n in tagged[i]] + [everyday(n) for n in more[i] if n not in tagged[i]] for i in (0, 1)]
    cut = [0, 0]
    while True:
        rest = []
        for i, head in enumerate(("MORE EVENTS AT", "MORE NEW BEERS FROM")):
            names = lists[i] + ([f"{cut[i]} more"] if cut[i] else [])
            if lists[i]:
                rest += ["", head, (", ".join(names[:-1]) + " and " if len(names) > 1 else "") + names[-1]]
        text = "\n".join(lines + rest + end)
        if not instagram or len(text) <= 2200 or not any(lists):
            return text
        i = 0 if len(lists[0]) >= len(lists[1]) else 1
        lists[i].pop()
        cut[i] += 1
CAPTION_IG, CAPTION_FB = caption(True), caption(False)
if len(CAPTION_IG) > 2200 or CAPTION_IG.count("@") > 20:   # Instagram's limits
    wait_or_stop("the Instagram caption is over Instagram's limits (2,200 characters, 20 tags).")


# ---- Slides (1080 x 1350, drawn by Chrome) --------------------------------------------------------------------------
CSS = """*{box-sizing:border-box;margin:0}body{width:1080px;height:1350px;overflow:hidden;font-family:Inter,Arial,sans-serif}
.s{width:1080px;height:1350px;position:relative;overflow:hidden;background:#141a24;color:#fff}
.ph{width:1080px;height:820px;object-fit:cover;display:block}
.lg{width:1080px;height:820px;display:flex;align-items:center;justify-content:center;padding-top:50px}
.chip{position:absolute;left:56px;top:56px;background:#d9822b;color:#141a24;font-weight:800;font-size:36px;padding:14px 26px;border-radius:12px}
.cr{position:absolute;right:28px;top:762px;background:#141a24cc;font-size:25px;padding:6px 14px;border-radius:8px}
.t{position:absolute;top:820px;left:0;right:0;bottom:0;border-top:10px solid #d9822b;padding:44px 56px}
.o{font-size:36px;font-weight:700;color:#f0a457}.h{font-size:68px;line-height:1.08;font-weight:800;letter-spacing:-.02em;margin-top:12px;text-wrap:balance}
.h.long{font-size:52px}.x{font-size:38px;line-height:1.3;color:#d5d9e0;margin-top:16px}.f{position:absolute;left:56px;bottom:40px;font-size:27px;color:#aab1bd}
.name{font-weight:800;letter-spacing:-.02em;text-align:center;line-height:1.1}"""
esc = html.escape
def data_uri(raw, kind):
    return f"data:image/{kind};base64," + base64.b64encode(raw).decode()
def logo_tile(name, w, h, big):   # the whole logo on a background that it stands out from (as in scripts/newsletter.py)
    from PIL import Image
    light, dark = "#f3f0e8", "#1b2533"
    b = people.get(name, {})
    try:
        im = Image.open(b.get("logo") or "").convert("RGBA")
    except OSError:
        return light, f'<div class="name" style="color:#141a24;font-size:{92 if big else 38}px;max-width:{w}px">{esc(everyday(name))}</div>'
    a, z = im.size
    corners = [im.getpixel(c) for c in ((0, 0), (a - 1, 0), (0, z - 1), (a - 1, z - 1))]
    if all(c[3] > 250 for c in corners) and all(max(abs(p - q) for p, q in zip(c, corners[0])) < 25 for c in corners):
        back = "#%02x%02x%02x" % corners[0][:3]   # the logo has its own background: continue it
    else:
        back = dark if b.get("logo_dark") else light
    scale = min(w / a, h / z, 4)   # very small logos are not blown up more than 4 times
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return back, f'<img src="{data_uri(buf.getvalue(), "png")}" style="width:{round(a * scale)}px;height:{round(z * scale)}px;display:block">'
def pages():
    unique = list({s["brewery"]: s for s in in_slides}.values())
    tiles = ""
    for s in unique:
        if s["photo"]:
            tiles += f'<img src="{data_uri(open(s["photo"], "rb").read(), "jpeg")}" style="flex:1 0 25%;width:25%;height:330px;object-fit:cover;object-position:50% {s["focus"] * 100:.0f}%">'
        else:
            back, inside = logo_tile(s["brewery"], 200, 200, False)
            tiles += f'<div style="flex:1 0 25%;height:330px;background:{back};display:flex;align-items:center;justify-content:center;box-shadow:inset 0 0 0 2px #141a2418">{inside}</div>'
    yield (f'<div class="s"><div style="display:flex;flex-wrap:wrap;height:660px;overflow:hidden">{tiles}</div><div style="border-top:10px solid #d9822b;padding:56px">'
           f'<div style="font-size:38px;font-weight:700;color:#f0a457">{long(d0)} to {long(last_day)}</div>'
           '<div style="font-size:104px;line-height:1.02;font-weight:800;letter-spacing:-.03em;margin-top:18px">Where To Go &amp;<br>What To Drink</div>'
           f'<div style="font-size:42px;margin-top:28px;color:#d5d9e0">{len(evs)} events and {len(rels)} new releases from Bay Area craft breweries</div></div>'
           f'<div class="f">{PAGE_NAME}</div></div>')
    for s in in_slides:
        if s["photo"]:
            top = (f'<img class="ph" src="{data_uri(open(s["photo"], "rb").read(), "jpeg")}" style="object-position:50% {s["focus"] * 100:.0f}%">'
                   f'<div class="cr">Photo: {esc(credit(s["brewery"], s["photo"]))}</div>')
        else:
            back, inside = logo_tile(s["brewery"], 720, 440, True)
            top = f'<div class="lg" style="background:{back}">{inside}</div>'
        yield (f'<div class="s">{top}<div class="chip">{"Where To Go" if s["key"] == "go" else "What To Drink"}</div><div class="t"><div class="o">{esc(s["over"])}</div>'
               f'<div class="h{" long" if len(s["title"]) > 42 else ""}">{esc(s["title"])}</div><div class="x">{esc(s["text"])}</div></div><div class="f">{PAGE_NAME}</div></div>')
    badge = data_uri(open("social-assets/badge.png", "rb").read(), "png")  # Tony's round logo; the pale rim keeps its black ring visible
    yield (f'<div class="s" style="padding:90px 80px"><img src="{badge}" style="width:330px;padding:10px;background:#fdfaf6;border-radius:50%;display:block"><div style="font-size:100px;line-height:1.04;font-weight:800;letter-spacing:-.03em;margin-top:56px">'
           f'See all {len(evs)} events and {len(rels)} new releases</div><div style="font-size:44px;line-height:1.35;color:#d5d9e0;margin-top:40px">Filter by region and find where to buy.</div>'
           '<div style="display:inline-block;background:#d9822b;color:#141a24;font-weight:800;font-size:54px;padding:26px 38px;border-radius:18px;margin-top:70px">bayareabeerweekly.com</div>'
           '<div class="f" style="left:80px;bottom:110px">Plans change and beers sell out, so check with the brewery before you go.</div></div>')
def make_slides():
    from PIL import Image
    chrome = next((p for p in (os.environ.get("CHROME"), "google-chrome", "chromium") if p and shutil.which(p)), None)
    if not chrome:
        stop("Chrome was not found, so the slides could not be drawn.")
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    for i, page in enumerate(pages(), 1):
        base = os.path.abspath(f"{OUT}/slide-{i:02d}")
        open(base + ".html", "w").write(f'<!DOCTYPE html><meta charset="utf-8"><style>{CSS}</style><body>{page}')
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--window-size=1080,1500", "--force-device-scale-factor=1",
                        f"--screenshot={base}.png", f"file://{base}.html"], capture_output=True, timeout=90)
        im = Image.open(base + ".png").convert("RGB").crop((0, 0, 1080, 1350))
        if len(im.resize((40, 50)).getcolors(2000) or range(99)) < 5:
            stop(f"Slide {i} came out empty.")
        im.save(base + ".jpg", quality=92)
        os.remove(base + ".png"), os.remove(base + ".html")
    open(f"{OUT}/caption-instagram.txt", "w").write(CAPTION_IG + "\n")
    open(f"{OUT}/caption-facebook.txt", "w").write(CAPTION_FB + "\n")
    json.dump({"date": ed_date}, open(f"{OUT}/edition.json", "w"))

def make_reel():   # the 10 slides as a 9:16 video (Tony, Dec 31, 2026); no sound: Instagram adds the song from its library
    from PIL import Image
    tmp = os.path.abspath(f"{OUT}/reel-frames")
    os.makedirs(tmp, exist_ok=True)
    secs = [3.2] + [2.4] * 8 + [3.4]
    args = []
    for i in range(1, 11):
        frame = Image.new("RGB", (1080, 1920), "#141a24")
        frame.paste(Image.open(f"{OUT}/slide-{i:02d}.jpg").convert("RGB"), (0, 230))   # above the middle: Instagram covers the bottom with its caption
        frame.save(f"{tmp}/{i:02d}.png")
        args += ["-loop", "1", "-t", str(secs[i - 1]), "-framerate", "30", "-i", f"{tmp}/{i:02d}.png"]
    chain, prev, at = [], "[0:v]", 0.0
    for i in range(1, 10):
        at += secs[i - 1] - 0.4
        chain.append(f"{prev}[{i}:v]xfade=transition=slideleft:duration=0.4:offset={at:.2f}[v{i}]")
        prev = f"[v{i}]"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", ";".join(chain), "-map", "[v9]", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", f"{OUT}/reel.mp4"], capture_output=True, text=True, timeout=300)
    shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode or not os.path.exists(f"{OUT}/reel.mp4"):
        print("The Reel video could not be made: " + (r.stderr or "")[-500:])

if MODE == "slides":
    make_slides()
    make_reel()
    print(f"10 slides and 2 captions for {ed_date} are in {OUT}/. Photos: {', '.join(s['brewery'] for s in stories if s['photo']) or 'none (logos only)'}")
    sys.exit(0)


# ---- Meta ---------------------------------------------------------------------------------------------------------
class Refused(Exception):   # Meta answered no: nothing happened
    pass
class Unclear(Exception):   # no clear answer: it may or may not have happened
    pass
def meta(method, path, fields=None, picture=None):
    url, body, head = f"{API}/{path}", None, {"Authorization": f"Bearer {TOKEN}", "User-Agent": "bayareabeerweekly"}   # the token never goes in an address
    if method == "GET" or method == "DELETE":
        url += "?" + urllib.parse.urlencode(fields or {})
    elif picture:
        cut = uuid.uuid4().hex
        body = b"".join(f'--{cut}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (fields or {}).items())
        body += f'--{cut}\r\nContent-Disposition: form-data; name="source"; filename="slide.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + open(picture, "rb").read() + f"\r\n--{cut}--\r\n".encode()
        head["Content-Type"] = f"multipart/form-data; boundary={cut}"
    else:
        body = urllib.parse.urlencode(fields or {}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method, headers=head), timeout=90) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            err = json.loads(raw)["error"]
            why = f"{err.get('message')} (code {err.get('code')}, {err.get('error_subcode', 'no subcode')}) {err.get('error_user_msg') or ''}".strip()
        except (ValueError, KeyError, TypeError):
            why = f"HTTP {e.code}"
        raise (Refused if e.code < 500 else Unclear)(why.replace(TOKEN, "[key]"))
    except (OSError, ValueError) as e:
        raise Unclear(str(e).replace(TOKEN, "[key]"))

KEY_HELP = "The key is the GitHub secret META_PAGE_TOKEN."
def who_am_i():   # the Page this token belongs to; stops if it is the wrong kind of token
    if not TOKEN:
        wait_or_stop("the key is not saved in GitHub yet. " + KEY_HELP)
    try:
        me = meta("GET", "me", {"fields": "id,name"})
        try:
            page = meta("GET", "me", {"fields": "id,name,instagram_business_account{id,username}"})
        except Refused as e:
            stop(f"NOT published: the key belongs to '{me.get('name')}' but is not a Page key, or a permission is missing. Copy the access_token shown for the Page (from me/accounts). {KEY_HELP} Meta says: {e}")
    except (Refused, Unclear) as e:
        wait_or_stop(f"Meta did not accept the key. {KEY_HELP} Meta says: {e}")
    ig = page.get("instagram_business_account") or {}
    if ig.get("id") != IG_ID:
        stop(f"NOT published: the key is for the Page '{page.get('name')}', which is linked to the Instagram account '{ig.get('username') or 'none'}', not to {IG_NAME}.")
    return page
REEL_MARK = "This week in Bay Area beer"   # the first words of the Reel's caption: how an earlier Reel is recognised
def earlier_posts(page_id):   # this week's posts if the accounts already have them: {"instagram": id, "facebook": id, "instagram_reel": id}
    found = {}
    d = date.fromisoformat(ed_date)
    start = datetime(d.year, d.month, d.day, tzinfo=ZoneInfo("America/Los_Angeles"))
    for name, path, text, when in (("instagram", f"{IG_ID}/media", "caption", "timestamp"), ("facebook", f"{page_id}/published_posts", "message", "created_time")):
        extra_field = ",media_product_type" if name == "instagram" else ""
        for p in meta("GET", path, {"fields": f"id,{text},{when}{extra_field}", "limit": 25}).get("data", []):
            made = datetime.strptime(p[when], "%Y-%m-%dT%H:%M:%S%z")
            if made < start:
                continue
            if p.get("media_product_type") == "REELS":
                if (p.get(text) or "").startswith(REEL_MARK):
                    found["instagram_reel"] = p["id"]
            elif all(m in (p.get(text) or "") for m in MARKS):
                found[name] = p["id"]
    return found
def slide_files():
    if load(f"{OUT}/edition.json", {}).get("date") != ed_date or not SLIDES_URL:
        stop("NOT published: the slides for this edition were not made or have no public address.")
    return [f"slide-{i:02d}.jpg" for i in range(1, 11)]
def finished(container, tries=36):   # wait until Instagram has processed a picture, the post or the Reel
    for _ in range(tries):
        s = meta("GET", container, {"fields": "status_code,status"})
        if s.get("status_code") == "FINISHED":
            return container
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise Refused(f"Instagram could not process a slide: {s.get('status')}")
        time.sleep(POLL)
    raise Refused("Instagram took too long to process the slides")
def alt(i):
    if i == 1:
        return f"Where To Go and What To Drink, {long(d0)} to {long(last_day)}"
    if i == 10:
        return "See everything at bayareabeerweekly.com"
    s = in_slides[i - 2]
    return ". ".join(p for p in [s["over"], s["title"], s["text"].rstrip(".")] if p)[:900]
def prepare_instagram():   # hands Instagram the slides and caption; nothing is visible until media_publish
    children = [meta("POST", f"{IG_ID}/media", {"image_url": f"{SLIDES_URL}/{f}", "is_carousel_item": "true", "alt_text": alt(i)})["id"]
                for i, f in enumerate(slide_files(), 1)]
    for c in children:
        finished(c)
    return finished(meta("POST", f"{IG_ID}/media", {"media_type": "CAROUSEL", "children": ",".join(children), "caption": CAPTION_IG})["id"])
def post_instagram(page_id):
    return meta("POST", f"{IG_ID}/media_publish", {"creation_id": prepare_instagram()})["id"]
def post_facebook(page_id):
    ids = [meta("POST", f"{page_id}/photos", {"published": "false"}, picture=f"{OUT}/{f}")["id"] for f in slide_files()]
    return meta("POST", f"{page_id}/feed", {"message": CAPTION_FB, **{f"attached_media[{i}]": json.dumps({"media_fbid": p}) for i, p in enumerate(ids)}})["id"]

# ---- The Reel (Tony, Dec 31, 2026) ----------------------------------------------------------------------------------
REEL_CFG = load("data/social-reel.json", {})
REEL_CAPTION = "\n".join([f"{REEL_MARK}, {long(d0)} to {long(last_day)}: {len(evs)} events and {len(rels)} new releases.", "",
                           "The full list, with where to buy: bayareabeerweekly.com (link in bio).", "", "#bayareabeer #craftbeer #bayareabreweries"])
def audio_name(a):
    bits = [str(a.get(k)) for k in ("title", "name", "song_name", "display_artist", "artist", "artist_name") if a.get(k)]
    return " · ".join(bits) or json.dumps(a, ensure_ascii=False)[:160]
SONG = (REEL_CFG.get("song_searches") or [""])[0]
def find_song():   # (audio id, what Instagram offered): the song must be in Instagram's library for this account
    want, offered = [w.lower() for w in REEL_CFG.get("must_match", [])], []
    for q in REEL_CFG.get("song_searches", []):
        found = meta("GET", "ig_audio", {"audio_type": "music", "user_id": IG_ID, "search_query": q}).get("data", [])
        print(f"    music search '{q}': {len(found)} results" + (f", first: {json.dumps(found[0], ensure_ascii=False)[:300]}" if found else ""))
        offered += found
        for a in found:
            if want and all(w in json.dumps(a, ensure_ascii=False).lower().replace("\u2019", "'") for w in want):
                return a.get("audio_id") or a.get("id"), offered
    if not offered:   # does the search give this account anything at all?
        trending = meta("GET", "ig_audio", {"audio_type": "music", "user_id": IG_ID}).get("data", [])
        print(f"    trending music with no search: {len(trending)} results" + (f", first: {json.dumps(trending[0], ensure_ascii=False)[:300]}" if trending else ""))
    return None, offered
MUSIC = REEL_CFG.get("music", True)   # False: the Reel goes out with no song (Tony, Jan 1, 2027: the account can't use licensed music)
def prepare_reel(audio_id):   # hands Instagram the video, song (if any) and caption; nothing is visible until media_publish
    if not os.path.exists(f"{OUT}/reel.mp4") or load(f"{OUT}/edition.json", {}).get("date") != ed_date:
        stop("The Reel was NOT posted: its video was not made.")
    fields = {"media_type": "REELS", "upload_type": "resumable", "caption": REEL_CAPTION, "share_to_feed": "true"}
    if audio_id:
        fields["audio_configuration"] = json.dumps({"audio_id": audio_id, "audio_volume": 100, "video_volume": 0})
    c = meta("POST", f"{IG_ID}/media", fields)["id"]
    raw = open(f"{OUT}/reel.mp4", "rb").read()
    up = urllib.request.Request(f"https://rupload.facebook.com/ig-api-upload/{API.rstrip('/').rsplit('/', 1)[-1]}/{c}", data=raw, method="POST",
                                headers={"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(raw)), "User-Agent": "bayareabeerweekly"})
    try:
        with urllib.request.urlopen(up, timeout=300) as r:
            answer = json.load(r)
    except urllib.error.HTTPError as e:
        raise Refused(f"the video upload was refused (HTTP {e.code}): {e.read().decode(errors='replace')[:300]}".replace(TOKEN, "[key]"))
    except (OSError, ValueError) as e:
        raise Unclear(f"the video upload got no clear answer: {e}".replace(TOKEN, "[key]"))
    if answer.get("success") is False:
        raise Refused(f"the video upload was refused: {answer}")
    return finished(c, tries=120)

if MODE == "check":   # publishes nothing
    page = who_am_i()
    print(f"OK  the key works for the Page '{page['name']}', linked to @{page['instagram_business_account'].get('username')}")
    bad = []
    def test(what, do):
        try:
            print(f"OK  {what}: {do() or 'done'}")
        except (Refused, Unclear, KeyError) as e:
            bad.append(f"{what}: {e}")
            print(f"PROBLEM  {what}: {e}")
    test("read both accounts, to never post twice", lambda: str(earlier_posts(page["id"]) or "no post for this week yet"))
    test("web address in the Instagram profile", lambda: meta("GET", IG_ID, {"fields": "website"}).get("website") or "EMPTY: the caption says 'link in bio', so add https://bayareabeerweekly.com there")
    test("Instagram accepts the slides and caption (not published; Instagram drops them after 24 hours)", prepare_instagram)
    def hidden_photo():
        i = meta("POST", f"{page['id']}/photos", {"published": "false"}, picture=f"{OUT}/slide-01.jpg")["id"]
        meta("DELETE", i)
        return "accepted unpublished, then deleted"
    test("Facebook accepts a slide", hidden_photo)
    if REEL_CFG.get("on") and not MUSIC:
        test("Instagram accepts the Reel video with no song (not published; Instagram drops it after 24 hours)", lambda: prepare_reel(None))
    elif REEL_CFG.get("on"):
        song = {}
        def song_test():
            song["id"], offered = find_song()
            if not song["id"]:
                raise Refused(f"Instagram's music library did not offer '{SONG}'. It offered: " + ("; ".join(audio_name(a) for a in offered[:10]) or "nothing"))
            return f"found ({song['id']})"
        test("the Reel's song is in Instagram's music library", song_test)
        if song.get("id"):
            test("Instagram accepts the Reel video with the song (not published; Instagram drops it after 24 hours)", lambda: prepare_reel(song["id"]))
    if bad:
        stop("The test of the Instagram and Facebook post found a problem (nothing was published):\n\n- " + "\n- ".join(bad))
    sys.exit(0)

if MODE == "reel":   # the Reel, 2 hours after this week's slide post on Instagram (Tony, Dec 31, 2026)
    if not REEL_CFG.get("on"):
        print("The weekly Reel is switched off (data/social-reel.json). Nothing posted.")
        sys.exit(0)
    if not ON:
        print("Automatic posting is switched off (SOCIAL_POSTING in .github/workflows/social.yml). Nothing posted.")
        sys.exit(0)
    page = who_am_i()
    state = load(STATE, {"note": "Friday posts that are already on Instagram and Facebook, by edition.", "posts": {}})
    done = state["posts"].setdefault(ed_date, {})
    def save():
        with open(STATE, "w") as f:
            json.dump(state, f, indent=1)
            f.write("\n")
    try:
        done.update(earlier_posts(page["id"]))
        save()
    except (Refused, Unclear, KeyError) as e:
        wait_or_stop(f"the Instagram account could not be read, so it was not certain that this week's Reel isn't there already. Meta says: {e}")
    if done.get("instagram_reel"):
        print("This week's Reel is already on Instagram. Nothing to do.")
        sys.exit(0)
    if not done.get("instagram"):
        wait_or_stop("this week's slide post is not on Instagram yet, and the Reel goes out 2 hours after it. The Reel was NOT posted.")
    went = datetime.strptime(meta("GET", done["instagram"], {"fields": "timestamp"})["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
    wait = (went + timedelta(hours=float(REEL_CFG.get("gap_hours", 2))) - datetime.now(went.tzinfo)).total_seconds()
    if wait > 3600:
        wait_or_stop(f"the slide post went out at {went.astimezone(ZoneInfo('America/Los_Angeles')):%-I:%M %p}, so it is not yet 2 hours later. The Reel was NOT posted yet.")
    if wait > 0:
        print(f"Waiting {wait / 60:.0f} minutes, so the Reel goes out 2 hours after the slide post.")
        time.sleep(wait)
    audio_id, offered = None, []
    if MUSIC:
        try:
            audio_id, offered = find_song()
        except (Refused, Unclear) as e:
            wait_or_stop(f"Instagram's music library could not be searched. The Reel was NOT posted. Meta says: {e}")
    if MUSIC and not audio_id:
        stop(f"This week's Reel was NOT posted: Instagram's music library did not offer the song '{SONG}' to the account. "
             "It offered: " + ("; ".join(audio_name(a) for a in offered[:10]) or "nothing") + ". Tell Claude which song to use instead.")
    try:
        rid = meta("POST", f"{IG_ID}/media_publish", {"creation_id": prepare_reel(audio_id)})["id"]
    except (Refused, Unclear) as e:
        time.sleep(POLL * 4)
        try:
            rid = earlier_posts(page["id"]).get("instagram_reel")
        except (Refused, Unclear, KeyError):
            rid = None
        if not rid:
            wait_or_stop(f"Instagram did not take the Reel. Meta says: {e}")
    done["instagram_reel"] = rid
    save()
    try:
        print(f"instagram reel: posted ({rid}) {meta('GET', rid, {'fields': 'permalink'}).get('permalink')}")
    except (Refused, Unclear):
        print(f"instagram reel: posted ({rid})")
    output("posted", "1")
    sys.exit(0)

page = who_am_i()
state = load(STATE, {"note": "Friday posts that are already on Instagram and Facebook, by edition.", "posts": {}})
done = state["posts"].setdefault(ed_date, {})
def remember(name, post_id):
    done[name] = post_id
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
        f.write("\n")
try:
    for name, post_id in earlier_posts(page["id"]).items():
        remember(name, post_id)
except (Refused, Unclear, KeyError) as e:
    wait_or_stop(f"the accounts' own posts could not be read, so it was not certain that this week's post isn't there already. Meta says: {e}")
problems = []
for name, do in (("instagram", post_instagram), ("facebook", post_facebook)):
    if done.get(name):
        print(f"{name}: this week's post is already there. Nothing to do.")
        continue
    try:
        remember(name, do(page["id"]))
        print(f"{name}: posted ({done[name]})")
    except (Refused, Unclear, KeyError) as e:   # it may have been posted all the same: ask the account before saying so
        time.sleep(POLL * 4)
        try:
            there = earlier_posts(page["id"]).get(name)
        except (Refused, Unclear, KeyError):
            there = None
        if there:
            remember(name, there)
            print(f"{name}: posted ({there}), although Meta's answer was unclear")
        else:
            problems.append(f"{name.capitalize()}: {e}")
for name, field in (("instagram", "permalink"), ("facebook", "permalink_url")):   # the links, for the log
    if done.get(name):
        try:
            print(f"{name} link: {meta('GET', done[name], {'fields': field}).get(field)}")
        except (Refused, Unclear) as e:
            print(f"{name} link could not be read: {e}")
if problems and not LAST_TRY:
    print("Not everything was posted; the second Friday run will try the rest again: " + "; ".join(problems))
    sys.exit(0)
if problems:
    stop("Part of the Friday post was NOT published. Look at both accounts before posting anything by hand.\n\n- " + "\n- ".join(problems))
output("posted", "1")
