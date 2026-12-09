"""Guild demo: list this week's releases that will have NO picture on the demo.

A release gets a picture from (1) its Instagram post's photo or video cover, saved in demo-photos/,
(2) a post the morning Instagram fetch already knows has a picture (it is saved on the next fetch), or
(3) a photo added by hand in demo-photos/releases.json ("Brewery|Beer").
Prints one line per release with none of these, or a line saying every release has one.
"""
import json, re

def code(url):
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|tv)/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else None

def load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default

saved = set(load("demo-photos/index.json", {}))
by_hand = load("demo-photos/releases.json", {})
known = {code(p.get("permalink")) for a in load("data/instagram.json", {}).get("accounts", {}).values()
         for p in a.get("posts", []) if p.get("media_url")}
eds = load("data/editions.json", {}).get("editions", [])
ed = load(eds[0]["file"], {}) if eds else {}
B = load("data/breweries.json", {}); B = B.get("breweries", []) if isinstance(B, dict) else B
members = {b["name"] for b in B if b.get("guild_member")}
rels = [r for r in ed.get("releases", []) if r.get("brewery") in members]  # the demo shows Guild members only
missing = [r for r in rels
           if code(r.get("source_url")) not in saved | known and f"{r.get('brewery')}|{r.get('beer')}" not in by_hand]
if not missing:
    print(f"Release pictures: all {len(rels)} releases have one.")
else:
    print(f"Release pictures: {len(missing)} of {len(rels)} releases have none on the Guild demo:")
    for r in missing:
        print(f"- {r.get('brewery')}: {r.get('beer')} ({r.get('source_url') or 'no link'})")
