"""Bay Area Beer Weekly site check.

Run from the repository root:
    python3 scripts/validate_site.py               # check before publishing
    python3 scripts/validate_site.py --freshness   # also fail if the newest edition is too old

ERRORS block a publish: things that would break the page or leak a secret.
WARNINGS are reported but do not block: content-quality issues to look at.
Writes a Markdown report to report.md (and to the GitHub step summary when run in Actions).
"""
import json, os, re, sys, glob
from datetime import date, datetime, timedelta, timezone

ROOT = os.getcwd()
errors, warnings = [], []
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^(https?://)?[^\s\"<>/]+\.[a-z]{2,}([/?#][^\s\"<>]*)?$", re.I)
MAX_AGE_DAYS = int(os.environ.get("MAX_EDITION_AGE_DAYS", "8"))
TODAY = datetime.now(timezone(timedelta(hours=-8))).date()  # Pacific (standard) date


def err(msg):
    if msg not in errors: errors.append(msg)
def warn(msg): warnings.append(msg)


def load_json(path, required=True):
    if not os.path.exists(path):
        (err if required else warn)(f"`{path}` is missing")
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        err(f"`{path}` is not valid JSON ({e})")
        return None


def parse_date(s):
    if not isinstance(s, str) or not DATE_RE.match(s):
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def check_url(value, where, required=False):
    if value in (None, ""):
        if required:
            err(f"{where}: link is missing")
        return
    if not isinstance(value, str) or not URL_RE.match(value.strip()):
        warn(f"{where}: link doesn't look like a web address: `{str(value)[:80]}`")


# 1. Files the site needs
for p in ["index.html", "assets/cc.js", "guild-demo/index.html", "sw.js", "manifest.webmanifest"]:
    if not os.path.exists(p):
        err(f"`{p}` is missing; the site needs it")
for p in ["index.html", "guild-demo/index.html"]:
    if os.path.exists(p):
        s = open(p, encoding="utf-8", errors="replace").read()
        if "</html>" not in s.lower():
            err(f"`{p}` looks cut off (no closing </html>)")

# 2. Every JSON file must parse
for p in sorted(glob.glob("data/*.json") + glob.glob("editions/*.json")):
    load_json(p)

# 3. Brewery list
breweries = load_json("data/breweries.json") or []
names = set()
LOCS = {}
if not isinstance(breweries, list) or not breweries:
    err("`data/breweries.json` must be a non-empty list")
    breweries = []
for i, b in enumerate(breweries):
    if not isinstance(b, dict) or not str(b.get("name", "")).strip():
        err(f"`data/breweries.json` entry {i + 1} has no name")
        continue
    n = b["name"].strip()
    if n.lower() in names:
        warn(f"Brewery listed twice: {n}")
    names.add(n.lower())
    if b.get("locations") is not None:
        if not isinstance(b["locations"], list) or any(not isinstance(l, dict) or not str(l.get("name", "")).strip() for l in b["locations"]):
            err(f"{n}: every entry in \"locations\" needs a name")
        else:
            LOCS[n.lower()] = b["locations"]
            ln = [l["name"] for l in b["locations"]]
            if len(set(ln)) != len(ln):
                err(f"{n}: two locations have the same name")
    logo = b.get("logo") or ""
    if logo.startswith("logos/") and not os.path.exists(logo):
        err(f"{n}: logo file `{logo}` is missing")
    for key in ("website", "store"):
        v = b.get(key) or ""
        if v and not re.search(r"not |none|unconfirmed|closed", v, re.I):
            check_url(re.sub(r"\s*\(.*\)", "", v), f"{n} ({key})")
    rt = b.get("retailers")
    if rt is not None:  # shops/bars the brewery lists on its own website ("Where to buy" on release cards)
        if not isinstance(rt, dict):
            err(f"{n}: \"retailers\" must be an object")
        else:
            for key in ("source", "finder"):
                if rt.get(key): check_url(rt[key], f"{n} (retailers {key})")
            # "local": shops Bay Area Beer Weekly itself knows carry the brewery (no website source)
            loc = rt.get("local")
            if loc is not None and (not isinstance(loc, dict) or not parse_date(loc.get("checked"))):
                err(f"{n}: \"retailers\" \"local\" needs a \"checked\" date (YYYY-MM-DD)")
            if set(rt) - {"local"}:
                if not rt.get("source"):
                    err(f"{n}: \"retailers\" needs a \"source\" (the brewery page the list comes from)")
                if not parse_date(rt.get("checked")):
                    err(f"{n}: \"retailers\" needs a \"checked\" date (YYYY-MM-DD)")
            for pl in (rt.get("places") or []) + ((loc or {}).get("places") or [] if isinstance(loc, dict) else []):
                if not isinstance(pl, dict) or not str(pl.get("name") or "").strip() or pl.get("type") not in ("shop", "bar"):
                    err(f"{n}: every retailer in \"places\" needs a name and a type (\"shop\" or \"bar\")")
                    break

# Breweries that asked not to have their photos used: a misspelled name would leave the photos up
_ok = load_json("data/photo-ok.json", required=False) or {}
for n in _ok.get("said_no", []):
    if str(n) not in {b.get("name") for b in breweries if isinstance(b, dict)}:
        err(f"`data/photo-ok.json` said_no: '{n}' is not a name in data/breweries.json, so its photos would stay up")

# 4. Edition list and editions
ed_list = load_json("data/editions.json")
editions = (ed_list or {}).get("editions") if isinstance(ed_list, dict) else None
if not isinstance(editions, list) or not editions:
    err("`data/editions.json` must list at least one edition")
    editions = []
seen_dates, prev = set(), None
for i, e in enumerate(editions):
    d, f = parse_date((e or {}).get("date")), (e or {}).get("file")
    if not d:
        err(f"`data/editions.json` entry {i + 1} has a bad date: {(e or {}).get('date')!r}")
        continue
    if d in seen_dates:
        err(f"`data/editions.json` lists {d} twice")
    seen_dates.add(d)
    if prev and d > prev:
        err(f"`data/editions.json` is out of order: {d} comes after {prev} (newest must be first)")
    prev = d
    if not f or not os.path.exists(f):
        err(f"Edition {d}: file `{f}` is missing")

for idx, e in enumerate(editions):
    f = (e or {}).get("file")
    if not f or not os.path.exists(f):
        continue
    ed = load_json(f)
    if not isinstance(ed, dict):
        continue
    newest = idx == 0
    label = f"Edition {e.get('date')}"
    if ed.get("date") != e.get("date"):
        err(f"{label}: the file's date ({ed.get('date')}) doesn't match the list")
    rel, evs = ed.get("releases"), ed.get("events")
    if not isinstance(rel, list) or not isinstance(evs, list):
        err(f"{label}: must have a list of releases and a list of events")
        continue
    if newest and not rel and not evs:
        err(f"{label}: is empty (no releases and no events)")
    ed_date = parse_date(ed.get("date"))
    seen = set()
    for j, r in enumerate(rel):
        if not isinstance(r, dict) or not str(r.get("brewery", "")).strip() or not str(r.get("beer", "")).strip():
            err(f"{label}: release {j + 1} is missing its brewery or beer name")
            continue
        where = f"{label}, release '{r['beer']}' ({r['brewery']})"
        if newest and r["brewery"].lower() not in names:
            warn(f"{where}: brewery isn't in the brewery list (no logo or links will show)")
        if r.get("release_date") and not parse_date(r["release_date"]):
            warn(f"{where}: release date isn't YYYY-MM-DD: {r['release_date']!r}")
        if r.get("format") not in (None, "", "Can", "Bottle", "Draft"):
            warn(f"{where}: unusual format {r.get('format')!r}")
        if newest:
            check_url(r.get("buy_url"), where + " buy link")
            check_url(r.get("source_url"), where + " source link")
            if not r.get("source_url"):
                warn(f"{where}: has no source link")
        key = (r["brewery"].lower(), r["beer"].lower())
        if key in seen:
            warn(f"{where}: listed twice")
        seen.add(key)
    seen = set()
    for j, ev in enumerate(evs):
        if not isinstance(ev, dict) or not str(ev.get("brewery", "")).strip() or not str(ev.get("title", "")).strip():
            err(f"{label}: event {j + 1} is missing its brewery or title")
            continue
        where = f"{label}, event '{ev['title']}' ({ev['brewery']})"
        d = parse_date(ev.get("date"))
        if not d:
            err(f"{where}: date isn't a real YYYY-MM-DD date: {ev.get('date')!r}")
            continue
        if newest:
            if ed_date and d < ed_date:
                warn(f"{where}: dated {d}, before the edition date")
            if ev["brewery"].lower() not in names:
                warn(f"{where}: brewery isn't in the brewery list")
            check_url(ev.get("url"), where + " link")
            # breweries with more than one taproom: which one is this event at?
            locs = [l.get("name") for l in (LOCS.get(ev["brewery"].lower()) or [])]
            if len(locs) > 1:
                tagged = ev.get("location_names")
                if tagged is not None and (not isinstance(tagged, list) or any(t not in locs for t in tagged)):
                    warn(f"{where}: location_names {tagged!r} don't match this brewery's locations ({', '.join(locs)})")
                elif tagged is None:
                    warn(f"{where}: this brewery has {len(locs)} locations but the event isn't tagged with one; use [] if it's somewhere else (location: {ev.get('location') or 'blank'})")
        key = (ev["brewery"].lower(), ev["title"].lower(), ev.get("date"))
        if key in seen:
            warn(f"{where}: listed twice")
        seen.add(key)

# 5. Freshness (daily run only)
if "--freshness" in sys.argv and editions:
    d = parse_date(editions[0].get("date"))
    if d and (TODAY - d).days > MAX_AGE_DAYS:
        err(f"The newest edition is from {d}, {(TODAY - d).days} days ago. Friday's publish may not have run.")
    newest = load_json(editions[0].get("file", ""), required=False) if editions[0].get("file") else None
    u = parse_date((newest or {}).get("updated") or editions[0].get("date"))
    if u and (TODAY - u).days > 1:
        err(f"The site was last updated on {u}, {(TODAY - u).days} days ago. The daily update may not have run.")
    ig = load_json("data/instagram.json", required=False)
    if isinstance(ig, dict) and ig.get("fetched_at"):
        try:
            t = datetime.fromisoformat(ig["fetched_at"].replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - t).days
            if age > 2:
                warn(f"Instagram posts were last fetched {age} days ago ({ig['fetched_at']}). Check the Instagram job.")
        except Exception:
            pass
        if any(str(e.get("code")) in ("190", "102") for e in ig.get("errors", [])):
            err("The Instagram access key has expired or is invalid. Renew it (Graph API Explorer → Extend Access Token → update the IG_ACCESS_TOKEN secret).")

# 6. Leaked secrets
SECRET_PATTERNS = [
    (re.compile(r"(?<![A-Za-z0-9_-])EAA[A-Za-z0-9]{60,}"), "a Meta (Facebook/Instagram) access key"),
    (re.compile(r"(?<![A-Za-z0-9_-])(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"), "a GitHub token"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "an AWS key"),
    (re.compile(r"(?<![A-Za-z0-9_-])sk-(ant-)?[A-Za-z0-9_-]{30,}"), "an API secret key"),
]
for path in glob.glob("**/*", recursive=True):
    if os.path.isdir(path) or path.startswith((".git/", "node_modules/")) or path.endswith((".png", ".jpg", ".jpeg", ".webp", ".ico", ".gif")):
        continue
    if os.path.getsize(path) > 3_000_000:
        continue
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except Exception:
        continue
    for pat, what in SECRET_PATTERNS:
        if pat.search(text):
            err(f"`{path}` appears to contain {what}. Remove it and replace the key.")

# Report
lines = ["# Bay Area Beer Weekly site check", ""]
lines.append(f"**{'FAILED' if errors else 'Passed'}**: {len(errors)} problem(s) that block publishing, {len(warnings)} warning(s).")
lines.append("")
if errors:
    lines += ["## Problems (these block publishing)", ""] + [f"- {m}" for m in errors] + [""]
if warnings:
    lines += ["## Warnings (worth a look, not blocking)", ""] + [f"- {m}" for m in warnings[:150]]
    if len(warnings) > 150:
        lines.append(f"- …and {len(warnings) - 150} more")
report = "\n".join(lines) + "\n"
open("report.md", "w").write(report)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(report)
print(report)
sys.exit(1 if errors else 0)
