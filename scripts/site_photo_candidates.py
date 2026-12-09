"""Guild demo helper: download taproom photos found on brewery websites (links listed in
scripts/site_photo_urls.txt as 'brewery|page|image url') so a person can pick one per brewery.
Writes site/<n>/<i>.jpg (640 px wide), site/index.json and sheets/site-XX.jpg contact sheets.
Runs on GitHub Actions; results go to the 'taproom-candidates' branch, not the site."""
import io, json, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageFont

rows = [l.rstrip("\n").split("|", 2) for l in open(sys.argv[1] if len(sys.argv) > 1 else "scripts/site_photo_urls.txt") if l.count("|") >= 2]
names = list(dict.fromkeys(r[0] for r in rows))
os.makedirs("site", exist_ok=True); os.makedirs("sheets", exist_ok=True)
try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22); small = ImageFont.truetype("DejaVuSans-Bold.ttf", 16)
except Exception:
    font = small = ImageFont.load_default()
index = {}
for n, name in enumerate(names, 1):
    got = []
    for i, (_, page, url) in enumerate([r for r in rows if r[0] == name], 1):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            if im.width > 640: im = im.resize((640, round(im.height * 640 / im.width)))
            os.makedirs(f"site/{n:02d}", exist_ok=True)
            im.save(f"site/{n:02d}/{i}.jpg", "JPEG", quality=80)
            got.append({"i": i, "page": page, "url": url})
        except Exception as e:
            print(f"{name} #{i}: {e}")
    index[f"{n:02d}"] = {"brewery": name, "photos": got}
json.dump(index, open("site/index.json", "w"), indent=1)
keys = list(index)
for s in range(0, len(keys), 4):
    sheet = Image.new("RGB", (12 * 154 + 4, 4 * 184), "white"); d = ImageDraw.Draw(sheet)
    for r, k in enumerate(keys[s:s + 4]):
        y = r * 184; d.text((6, y + 2), f"{k}  {index[k]['brewery']}", fill="black", font=font)
        for c, p in enumerate(index[k]["photos"][:12]):
            im = Image.open(f"site/{k}/{p['i']}.jpg"); im.thumbnail((150, 150))
            x = 4 + c * 154; sheet.paste(im, (x, y + 32))
            d.rectangle([x, y + 32, x + 26, y + 54], fill="black"); d.text((x + 5, y + 33), str(p["i"]), fill="white", font=small)
    sheet.save(f"sheets/site-{s // 4 + 1:02d}.jpg", quality=75)
print(f"{sum(1 for v in index.values() if v['photos'])} of {len(index)} breweries have at least one website photo")
