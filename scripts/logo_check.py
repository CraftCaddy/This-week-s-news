"""Guild demo helper: download every brewery's logo, save a cleaned PNG copy (logocheck/NN.png,
max 400 px, transparent edges trimmed) and contact sheets (sheets/logos-XX.jpg) that show each logo
in the white box and the dark box the site uses, so a person can see which ones are faint or blank.
Runs on GitHub Actions; results go to the 'taproom-candidates' branch, not the site."""
import io, json, os, urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageStat
try:
    import cairosvg
except Exception:
    cairosvg = None

L = json.load(open("data/breweries.json")); L = L["breweries"] if isinstance(L, dict) else L
members = sorted((b for b in L if b.get("logo")), key=lambda b: b["name"])  # every brewery with a logo (was Guild members only)
os.makedirs("logocheck", exist_ok=True); os.makedirs("sheets", exist_ok=True)
try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 15)
except Exception:
    font = ImageFont.load_default()
INK = (27, 37, 51)

def load(src):
    raw = open(src, "rb").read() if not src.startswith("http") else urllib.request.urlopen(
        urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*,*/*"}), timeout=30).read()
    if src.split("?")[0].lower().endswith(".svg") or raw[:200].lstrip().startswith((b"<svg", b"<?xml")):
        raw = cairosvg.svg2png(bytestring=raw, output_width=600)
    im = Image.open(io.BytesIO(raw)); im.seek(0)
    return im.convert("RGBA")

index = {}
for n, b in enumerate(members, 1):
    k = f"{n:02d}"; info = {"brewery": b["name"], "logo": b.get("logo"), "logo_dark": bool(b.get("logo_dark"))}
    try:
        im = load(b["logo"])
        bbox = im.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
        if bbox: im = im.crop(bbox)
        im.thumbnail((400, 400)); im.save(f"logocheck/{k}.png")
        a = im.getchannel("A"); rgb = im.convert("RGB")
        vis = sum(1 for x in a.getdata() if x > 20) / (im.width * im.height)
        # brightness of the visible pixels only
        px = [p for p, al in zip(rgb.getdata(), a.getdata()) if al > 20]
        lum = sum(0.3 * r + 0.59 * g + 0.11 * bl for r, g, bl in px) / max(1, len(px))
        info.update(ok=True, w=im.width, h=im.height, visible=round(vis, 2), brightness=round(lum))
    except Exception as e:
        info.update(ok=False, error=str(e)[:150])
    index[k] = info
json.dump(index, open("logocheck/index.json", "w"), indent=1)

keys = list(index); per = 12
for s in range(0, len(keys), per):
    sheet = Image.new("RGB", (4 * 460, 3 * 200), (235, 235, 235)); d = ImageDraw.Draw(sheet)
    for j, k in enumerate(keys[s:s + per]):
        x, y = (j % 4) * 460 + 8, (j // 4) * 200 + 6; i = index[k]
        d.text((x, y), f"{k} {i['brewery'][:30]}", fill="black", font=font)
        d.text((x, y + 18), "FAILED: " + i.get("error", "")[:40] if not i["ok"] else
               f"vis {i['visible']} bright {i['brightness']} {'dark box' if i['logo_dark'] else 'white box'}", fill="red" if not i["ok"] else (60, 60, 60), font=font)
        for c, bg in enumerate([(255, 255, 255), INK]):
            bx = x + c * 220; d.rectangle([bx, y + 40, bx + 200, y + 190], fill=bg, outline="black")
            if i["ok"]:
                im = Image.open(f"logocheck/{k}.png"); im.thumbnail((190, 140))
                sheet.paste(im, (bx + 100 - im.width // 2, y + 115 - im.height // 2), im)
    sheet.save(f"sheets/logos-{s // per + 1:02d}.jpg", quality=80)
print(sum(1 for i in index.values() if not i["ok"]), "logos failed to load")
