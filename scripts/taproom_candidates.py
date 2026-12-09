"""Guild demo helper: collect each Guild member's recent Instagram photos so a person can pick a taproom photo.
Writes candidates/<n>/<i>.jpg (640 px wide) and sheets/sheet-XX.jpg contact sheets (numbered thumbnails),
plus candidates/index.json. Runs on GitHub Actions; the results go to the 'taproom-candidates' branch, not the site."""
import io, json, os, re, urllib.request
from PIL import Image, ImageDraw, ImageFont

ig = json.load(open("data/instagram.json"))
B = {b["name"]: b for b in json.load(open("data/breweries.json"))}
members = sorted(n for n, b in B.items() if b.get("guild_member"))
os.makedirs("candidates", exist_ok=True); os.makedirs("sheets", exist_ok=True)
posts_by = {}
for acct in ig.get("accounts", {}).values():
    posts_by.setdefault(acct.get("brewery"), []).extend(p for p in acct.get("posts", []) if p.get("media_url"))

index = {}
try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22); small = ImageFont.truetype("DejaVuSans-Bold.ttf", 16)
except Exception:
    font = small = ImageFont.load_default()
for n, name in enumerate(members, 1):
    got = []
    for i, p in enumerate(posts_by.get(name, [])[:12], 1):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(p["media_url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            if im.width > 640: im = im.resize((640, round(im.height * 640 / im.width)))
            os.makedirs(f"candidates/{n:02d}", exist_ok=True)
            im.save(f"candidates/{n:02d}/{i}.jpg", "JPEG", quality=80)
            got.append({"i": i, "permalink": p.get("permalink"), "caption": (p.get("caption") or "")[:120]})
        except Exception as e:
            print("skip", name, i, e)
    index[f"{n:02d}"] = {"brewery": name, "instagram": B[name].get("instagram"), "photos": got}
json.dump(index, open("candidates/index.json", "w"), indent=1, ensure_ascii=False)

# contact sheets: 4 breweries per sheet, one row each, 12 thumbs of 150x150
T, PER = 150, 4
keys = list(index)
for s in range(0, len(keys), PER):
    rows = keys[s:s + PER]
    sheet = Image.new("RGB", (12 * (T + 4) + 4, len(rows) * (T + 34) + 4), "white"); d = ImageDraw.Draw(sheet)
    for r, k in enumerate(rows):
        y = 4 + r * (T + 34)
        d.text((6, y), f"{k}  {index[k]['brewery']}", fill="black", font=font)
        for c, ph in enumerate(index[k]["photos"]):
            im = Image.open(f"candidates/{k}/{ph['i']}.jpg"); w, h = im.size; m = min(w, h)
            im = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m)).resize((T, T))
            x = 4 + c * (T + 4); sheet.paste(im, (x, y + 28))
            d.rectangle([x, y + 28, x + 26, y + 50], fill="black"); d.text((x + 4, y + 30), str(ph["i"]), fill="white", font=small)
    sheet.save(f"sheets/sheet-{s // PER + 1:02d}.jpg", "JPEG", quality=82)
print(len(members), "members;", sum(len(v["photos"]) for v in index.values()), "photos")
