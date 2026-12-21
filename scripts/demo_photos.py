"""Guild demo only: save small copies of the Instagram pictures for this week's releases and events.

Reads data/instagram.json (which has each post's picture address) and the two newest editions.
For each release/event whose link is a brewery Instagram post, downloads that post's picture,
shrinks it to 640 px wide and saves demo-photos/<post id>.jpg. Writes demo-photos/index.json.
The public site does not use these. Never fails the job: problems are only printed.
"""
import io, json, os, re, sys, urllib.request

OUT = "demo-photos"
os.makedirs(OUT, exist_ok=True)

def code(url):
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|tv)/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else None

try:
    from PIL import Image
except ImportError:
    Image = None

ig = json.load(open("data/instagram.json"))
pics = {}
for acct in ig.get("accounts", {}).values():
    for p in acct.get("posts", []):
        c = code(p.get("permalink"))
        if c and p.get("media_url"):
            pics[c] = p["media_url"]
        for n, u in enumerate(p.get("slides") or [], 1):  # carousel slides: <post id>-<n>.jpg
            if c and n > 1: pics[f"{c}-{n}"] = u

eds = json.load(open("data/editions.json")).get("editions", [])[:2]
wanted = set()
for e in eds:
    try:
        ed = json.load(open(e["file"]))
    except Exception:
        continue
    for r in ed.get("releases", []):
        c = code(r.get("source_url"))
        if c: wanted.add(c)
    for ev in ed.get("events", []):
        c = code(ev.get("url"))
        if c: wanted.add(c)

# also every carousel slide of the wanted posts (the first slide is the post's own picture)
wanted |= {k for k in pics if "-" in k[11:] and k.rsplit("-", 1)[0] in wanted}

saved = got = missing = 0
for c in sorted(wanted):
    path = f"{OUT}/{c}.jpg"
    if os.path.exists(path):
        continue
    if c not in pics:
        missing += 1
        continue
    try:
        req = urllib.request.Request(pics[c], headers={"User-Agent": "Mozilla/5.0 bayareabeerweekly-demo"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        if Image:
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            if im.width > 640:
                im = im.resize((640, round(im.height * 640 / im.width)))
            im.save(path, "JPEG", quality=78, optimize=True)
        else:
            open(path, "wb").write(raw)
        got += 1
    except Exception as e:
        print(f"  could not save {c}: {e}")

# drop pictures no longer used by the two newest editions
for f in os.listdir(OUT):
    if f.endswith(".jpg") and f[:-4] not in wanted:
        os.remove(os.path.join(OUT, f))
index = {f[:-4]: f"{OUT}/{f}" for f in sorted(os.listdir(OUT)) if f.endswith(".jpg")}
json.dump(index, open(f"{OUT}/index.json", "w"), indent=1)
print(f"Demo photos: {len(index)} available ({got} new); {missing} posts had no picture in the latest Instagram fetch")
