"""Read-only check (Tony asked on Dec 29, 2026): find wording in Buttondown that mentions a word, "Friday" by default.

Runs only by hand on GitHub Actions (.github/workflows/buttondown-wording.yml), with the BUTTONDOWN_API_KEY secret.
It only reads (GET requests): the newsletter's settings, its emails (drafts, scheduled and sent) and its
automations (such as a welcome email). It never reads subscribers and never changes anything.
It prints, for every match, where it is (which item and which field) and a short piece of the text around it.
"""
import json, os, re, sys, urllib.request, urllib.error

KEY = os.environ.get("BUTTONDOWN_API_KEY", "")
WORD = os.environ.get("FIND_WORD", "friday").strip() or "friday"
BASE = "https://api.buttondown.com/v1/"
pat = re.compile(re.escape(WORD), re.I)

def get(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Token {KEY}", "User-Agent": "bayareabeerweekly"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))

def items(path):
    """All results of a list endpoint, following pages. Returns (list, error)."""
    out, url = [], BASE + path
    try:
        while url and len(out) < 2000:
            d = get(url)
            if isinstance(d, dict) and "results" in d:
                out += d["results"]
                url = d.get("next")
            else:
                out.append(d)
                url = None
        return out, None
    except urllib.error.HTTPError as e:
        return out, f"HTTP {e.code}"
    except Exception as e:
        return out, str(e)[:120]

def text_of(v):
    v = re.sub(r"<[^>]+>", " ", v)          # drop HTML tags
    return re.sub(r"\s+", " ", v)

hits = []
def scan(obj, where, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in ("secondary_id", "absolute_url") or "token" in k.lower() or "key" in k.lower():
                continue
            scan(v, where, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            scan(v, where, f"{path}[{i}]")
    elif isinstance(obj, str) and pat.search(obj):
        t = text_of(obj)
        for m in pat.finditer(t):
            a, b = max(0, m.start() - 70), min(len(t), m.end() + 70)
            hits.append((where, path, ("…" if a else "") + t[a:b].strip() + ("…" if b < len(t) else "")))

def label(kind, x):
    if not isinstance(x, dict):
        return kind
    name = x.get("subject") or x.get("name") or x.get("username") or x.get("id") or ""
    extra = []
    for k in ("status", "publish_date", "creation_date", "trigger"):
        if x.get(k):
            extra.append(f"{k} {str(x[k])[:19]}")
    return f"{kind}: {name}" + (f" ({', '.join(extra)})" if extra else "")

if not KEY:
    sys.exit("No BUTTONDOWN_API_KEY.")

report = []
for kind, path in [("Newsletter settings", "newsletters"), ("Email", "emails"), ("Automation", "automations")]:
    got, err = items(path)
    report.append(f"- {kind}s read: {len(got)}" + (f" (stopped: {err})" if err else ""))
    for x in got:
        scan(x, label(kind, x))

print(f'Looking for "{WORD}" in Buttondown (read only).')
print("\n".join(report))
print()
if not hits:
    print(f'No "{WORD}" found in what could be read.')
else:
    print(f'{len(hits)} match(es):')
    for where, path, snip in hits:
        print(f"* {where}\n  field: {path}\n  text: {snip}")
