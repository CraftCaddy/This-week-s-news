"""Friday newsletter: build this week's email from the newest edition and save it in Buttondown.

Runs on GitHub Actions (.github/workflows/newsletter.yml) every Friday morning, after the Friday run
has published the new edition. Needs the BUTTONDOWN_API_KEY secret.

  python3 scripts/newsletter.py --preview      writes newsletter-preview.md only (no Buttondown)
  python3 scripts/newsletter.py                saves this week's email in Buttondown as a DRAFT
  NEWSLETTER_STATUS=about_to_send ...          sends it instead of saving a draft (not used yet)
  NEWSLETTER_FORCE=1 ...                       builds it even if the newest edition is not from today

data/newsletter.json remembers which editions already have an email, so an edition gets only one.
"""
import json, os, re, sys, urllib.request, urllib.error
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
lines = []
d0 = date.fromisoformat(ed_date)
evs = [e for e in ed.get("events", []) if d0 <= date.fromisoformat(e["date"]) < d0 + timedelta(days=EVENT_DAYS)]
lines.append(f"{len(rels)} new releases from Bay Area craft breweries this week, and {len(evs)} taproom events in the next week. "
             f"Filter by region, find where to buy, and see everything on [bayareabeerweekly.com]({SITE}).")
lines.append("")
lines.append("## New releases")
lines.append("")
for r in rels[:MAX_RELEASES]:
    pic = picture(r)
    if pic:
        alt = str(r.get("beer") or "").replace('"', "")
        lines.append(f'<img src="{pic}" alt="{alt}" width="220" style="width:220px;max-width:100%;height:auto;border-radius:6px">')
        lines.append("")
    lines.append(f"**{md(r.get('beer'))}** · {md(r.get('brewery'))}")
    bits = [md(r.get("style")), (md(r.get("abv")) + "% ABV") if r.get("abv") else "", md(r.get("format"))]
    if any(bits):
        lines.append("")
        lines.append(" · ".join(b for b in bits if b))
    if r.get("description"):
        lines.append("")
        lines.append(md(r["description"]))
    links = []
    if r.get("buy_url"):
        links.append(f"[Buy direct]({r['buy_url']})")
    if r.get("source_url"):
        links.append(f"[Details]({r['source_url']})")
    if links:
        lines.append("")
        lines.append(" · ".join(links))
    lines.append("")
    lines.append("---")
    lines.append("")
if len(rels) > MAX_RELEASES:
    lines.append(f"[See all {len(rels)} releases and where to buy them →]({SITE}#releases)")
    lines.append("")

lines.append("## Coming up")
lines.append("")
day = None
for e in evs[:MAX_EVENTS]:
    d = date.fromisoformat(e["date"])
    if d != day:
        if day:
            lines.append("")
        day = d
        lines.append(f"### {nice_date(d)}")
        lines.append("")
    where = " · ".join(md(x) for x in [e.get("time"), e.get("location")] if x)
    link = f" · [Details]({e['url']})" if e.get("url") else ""
    lines.append(f"- **{md(e.get('title'))}** · {md(e.get('brewery'))}{(' · ' + where) if where else ''}{link}")
lines.append("")
if len(evs) > MAX_EVENTS:
    lines.append(f"[See all {len(evs)} events →]({SITE}#events)")
    lines.append("")
lines.append("Releases sell out and plans change, so check with the brewery before you go.")
body = "\n".join(lines)
subject = f"This week in Bay Area craft beer: {len(rels)} new releases, {len(evs)} events ({d0.strftime('%b')} {d0.day})"

if PREVIEW:
    open("newsletter-preview.md", "w").write(f"# {subject}\n\n{body}\n")
    print(f"Preview written: newsletter-preview.md ({len(rels)} releases, {len(evs)} events)")
    sys.exit(0)

key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
if not key:
    sys.exit("BUTTONDOWN_API_KEY is not set. Add it as a GitHub secret.")
req = urllib.request.Request(API, method="POST", data=json.dumps({"subject": subject, "body": body, "status": STATUS}).encode(),
                             headers={"Authorization": f"Token {key}", "Content-Type": "application/json", "User-Agent": "bayareabeerweekly"})
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        out = json.load(resp)
except urllib.error.HTTPError as e:
    sys.exit(f"Buttondown refused the email: {e.code} {e.read().decode(errors='replace')[:500]}")
state["emails"][ed_date] = out.get("id", "saved")
json.dump(state, open("data/newsletter.json", "w"), indent=1)
open("data/newsletter.json", "a").write("\n")
print(f"Saved in Buttondown as {STATUS}: {subject}")
