"""Weekly link and logo check for the live Bay Area Beer Weekly data.

Checks the newest edition's buy, source and event links, plus every brewery's
website, store and logo. Writes links-report.md. Exits 1 if any link is clearly
broken (page not found, site gone). Sites that block automatic checks (403, 429,
timeouts) are listed separately as "couldn't check", not as broken.
"""
import json, sys, re, concurrent.futures, urllib.request, urllib.error, ssl, socket

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 BayAreaBeerWeeklyLinkCheck"
SKIP = re.compile(r"instagram\.com|facebook\.com", re.I)  # these block automated checks


def norm(u):
    u = re.sub(r"\s*\(.*\)", "", (u or "").strip())
    if not u or re.search(r"\bnot |none|unconfirmed|closed", u, re.I):
        return ""
    return u if u.startswith("http") else "https://" + u


targets = {}
def load(path):
    try:
        return json.load(open(path))
    except Exception as e:
        open("links-report.md", "w").write(f"# Bay Area Beer Weekly link check\n\n**Could not run**: `{path}` could not be read ({e}). Fix that file first.\n")
        print(f"Could not read {path}: {e}")
        sys.exit(1)

breweries = load("data/breweries.json")
for b in breweries:
    for key in ("website", "store"):
        u = norm(b.get(key))
        if u:
            targets.setdefault(u, []).append(f"{b['name']} – {key}")
    logo = b.get("logo") or ""
    if logo.startswith("http"):
        targets.setdefault(logo, []).append(f"{b['name']} – logo")
newest = load("data/editions.json")["editions"][0]
ed = load(newest["file"])
for r in ed.get("releases", []):
    for key in ("buy_url", "source_url"):
        u = norm(r.get(key))
        if u:
            targets.setdefault(u, []).append(f"{r['brewery']} – {r['beer']} ({'buy' if key == 'buy_url' else 'details'})")
for e in ed.get("events", []):
    u = norm(e.get("url"))
    if u:
        targets.setdefault(u, []).append(f"{e['brewery']} – {e['title']} ({e.get('date')})")


def check(url):
    if SKIP.search(url):
        return url, "skipped", ""
    ctx = ssl.create_default_context()
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
                return url, "ok", str(r.status)
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (400, 403, 405, 406, 429, 500, 501, 503):
                continue  # many sites refuse HEAD; try a normal request
            if e.code in (404, 410):
                return url, "broken", str(e.code)
            return url, "unknown", str(e.code)
        except (urllib.error.URLError, socket.timeout, ssl.SSLError, ConnectionError) as e:
            reason = str(getattr(e, "reason", e))
            if re.search(r"Name or service not known|nodename nor servname|No address|getaddrinfo", reason):
                return url, "broken", "site not found"
            if method == "HEAD":
                continue
            return url, "unknown", reason[:60]
        except Exception as e:
            if method == "HEAD":
                continue
            return url, "unknown", str(e)[:60]
    return url, "unknown", ""


with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    results = list(pool.map(check, sorted(targets)))

broken = [(u, c) for u, s, c in results if s == "broken"]
unknown = [(u, c) for u, s, c in results if s == "unknown"]
ok = sum(1 for _, s, _ in results if s == "ok")
lines = ["# Bay Area Beer Weekly weekly link check", "",
         f"Checked {len(results)} links: **{ok} working**, **{len(broken)} broken**, {len(unknown)} couldn't be checked automatically "
         f"(the site refused or timed out; usually fine), {sum(1 for _, s, _ in results if s == 'skipped')} Instagram/Facebook links skipped.", ""]
if broken:
    lines += ["## Broken (page not found or site gone)", ""]
    for u, c in broken:
        lines.append(f"- {'; '.join(targets[u])}: {u} ({c})")
    lines.append("")
if unknown:
    lines += ["## Couldn't check automatically (open by hand if in doubt)", ""]
    for u, c in unknown:
        lines.append(f"- {'; '.join(targets[u])}: {u} ({c})")
report = "\n".join(lines) + "\n"
open("links-report.md", "w").write(report)
print(report)
sys.exit(1 if broken else 0)
