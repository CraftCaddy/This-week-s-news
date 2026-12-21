"""Fetch recent public posts from each brewery's Instagram business account
using Meta's Business Discovery API, and save them to data/instagram.json.

Runs on GitHub Actions. Needs:
  IG_ACCESS_TOKEN  (GitHub secret)  long-lived Facebook user access token
  IG_USER_ID       the Instagram business account ID used to read posts
"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

API = "https://graph.facebook.com/v27.0"
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
DAYS = int(os.environ.get("IG_DAYS", "14"))
POSTS_PER_ACCOUNT = 12

if not TOKEN or not IG_USER_ID:
    sys.exit("IG_ACCESS_TOKEN and IG_USER_ID must be set")

def get(params):
    q = urllib.parse.urlencode({**params, "access_token": TOKEN})
    req = urllib.request.Request(f"{API}/{IG_USER_ID}?{q}", headers={"User-Agent": "bayareabeerweekly"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get("error", {})
        except Exception:
            err = {"message": str(e)}
        return None, err
    except Exception as e:
        return None, {"message": str(e)}

breweries = json.load(open("data/breweries.json"))
cutoff = datetime.now(timezone.utc) - timedelta(days=DAYS)
out = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "days": DAYS, "accounts": {}, "errors": []}
auth_failed = False

for b in breweries:
    handle = (b.get("instagram") or "").lstrip("@").strip()
    if not handle or not all(c.isalnum() or c in "._" for c in handle):
        continue
    fields = (f"business_discovery.username({handle})"
              f"{{username,name,media.limit({POSTS_PER_ACCOUNT}){{caption,timestamp,permalink,media_type,media_url,thumbnail_url,children{{media_url,media_type}}}}}}")
    data, err = get({"fields": fields})
    if err and err.get("code") == 100:  # field refused: try without carousel slides, video covers, then pictures
        fields = fields.replace(",children{media_url,media_type}", "")
        data, err = get({"fields": fields})
    if err and err.get("code") == 100:
        fields = fields.replace(",thumbnail_url", "")
        data, err = get({"fields": fields})
        if err and err.get("code") == 100:
            data, err = get({"fields": fields.replace(",media_url", "")})
    if err:
        code = err.get("code")
        out["errors"].append({"brewery": b["name"], "instagram": handle, "code": code, "message": err.get("message", "")[:200]})
        if code in (190, 102):  # token expired or invalid: stop early
            auth_failed = True
            break
        if code in (4, 17, 32, 613):  # rate limit: wait and continue
            time.sleep(60)
        continue
    bd = (data or {}).get("business_discovery", {})
    posts = []
    for m in bd.get("media", {}).get("data", []):
        try:
            ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        except Exception:
            continue
        if ts < cutoff:
            continue
        posts.append({"timestamp": m["timestamp"], "permalink": m.get("permalink", ""),
                      "media_type": m.get("media_type", ""), "caption": (m.get("caption") or "")[:2200],
                      # picture address for the Guild demo (Instagram's links expire after a few days)
                      # (for videos/reels: the cover picture)
                      "media_url": m.get("media_url", "") if m.get("media_type") in ("IMAGE", "CAROUSEL_ALBUM")
                                   else m.get("thumbnail_url", "") if m.get("media_type") == "VIDEO" else "",
                      # carousel slides (pictures only), so the demo can show the slide that matches each beer
                      "slides": [c.get("media_url", "") for c in (m.get("children") or {}).get("data", [])
                                 if c.get("media_type") == "IMAGE" and c.get("media_url")][:10]})
    out["accounts"][handle] = {"brewery": b["name"], "posts": posts}
    time.sleep(1)

json.dump(out, open("data/instagram.json", "w"), indent=1, ensure_ascii=False)
n_posts = sum(len(a["posts"]) for a in out["accounts"].values())
print(f"Saved {n_posts} posts from {len(out['accounts'])} accounts; {len(out['errors'])} errors")
for e in out["errors"]:
    print(f"  - {e['brewery']} (@{e['instagram']}): {e['code']} {e['message']}")
# Shops (data/shops.json): their own posts often name the breweries they just got in.
# Captions only (no pictures), saved separately in data/shop_instagram.json.
if not auth_failed and os.path.exists("data/shops.json"):
    shops = json.load(open("data/shops.json")).get("shops", [])
    sout = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "days": DAYS, "accounts": {}, "errors": []}
    for s in shops:
        handle = (s.get("instagram") or "").lstrip("@").strip()
        if not handle or not all(c.isalnum() or c in "._" for c in handle):
            continue
        data, err = get({"fields": f"business_discovery.username({handle}){{username,name,media.limit({POSTS_PER_ACCOUNT}){{caption,timestamp,permalink}}}}"})
        if err:
            sout["errors"].append({"shop": s["name"], "instagram": handle, "code": err.get("code"), "message": err.get("message", "")[:200]})
            if err.get("code") in (190, 102):
                auth_failed = True
                break
            if err.get("code") in (4, 17, 32, 613):
                time.sleep(60)
            continue
        bd = (data or {}).get("business_discovery", {})
        posts = []
        for m in bd.get("media", {}).get("data", []):
            try:
                ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            except Exception:
                continue
            if ts >= cutoff:
                posts.append({"timestamp": m["timestamp"], "permalink": m.get("permalink", ""), "caption": (m.get("caption") or "")[:2200]})
        sout["accounts"][handle] = {"shop": s["name"], "account_name": bd.get("name", ""), "posts": posts}
        time.sleep(1)
    json.dump(sout, open("data/shop_instagram.json", "w"), indent=1, ensure_ascii=False)
    print(f"Shops: saved {sum(len(a['posts']) for a in sout['accounts'].values())} posts from {len(sout['accounts'])} accounts; {len(sout['errors'])} errors")
    for e in sout["errors"]:
        print(f"  - {e['shop']} (@{e['instagram']}): {e['code']} {e['message']}")

if auth_failed:
    sys.exit("Access token expired or invalid. Create a new long-lived token and update the IG_ACCESS_TOKEN secret.")
