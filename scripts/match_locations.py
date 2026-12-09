"""Tag events at multi-location breweries with the location(s) they happen at.

Each brewery in data/breweries.json may have "locations": [{"name", "address", "aliases"}].
For an event whose brewery has 2+ locations, this sets "location_names": [<location name>, ...]
by finding location names/aliases inside the event's "location" text.
Usage: python3 scripts/match_locations.py [file ...]   (default: the newest edition + data/candidates.json)
Only fills events that don't already have location_names. Prints what it could not match.
"""
import json, sys

def load_breweries():
    return {b["name"]: b for b in json.load(open("data/breweries.json"))}

def match(brewery, text):
    locs = (brewery or {}).get("locations") or []
    if len(locs) < 2 or not text:
        return []
    t = text.lower()
    hits = []  # (location name, matched candidate)
    for l in locs:
        cands = sorted({c.lower() for c in [l["name"]] + l.get("aliases", []) if c}, key=len, reverse=True)
        for c in cands:
            if c in t:
                hits.append((l["name"], c)); break
    # drop a hit whose matched words are part of another hit's longer words ("berkeley" inside "uc berkeley")
    keep = [h for h in hits if not any(o is not h and h[1] != o[1] and h[1] in o[1] for o in hits)]
    return [h[0] for h in keep]

def tag(events, B):
    missed = []
    for e in events:
        b = B.get(e.get("brewery"))
        if not b or len(b.get("locations") or []) < 2 or e.get("location_names"):
            continue
        names = match(b, e.get("location", ""))
        if names:
            e["location_names"] = names
        else:
            missed.append(f'{e.get("brewery")} | {e.get("date")} | {e.get("title")} | location: {e.get("location") or "(blank)"}')
    return missed

if __name__ == "__main__":
    B = load_breweries()
    files = sys.argv[1:]
    if not files:
        newest = json.load(open("data/editions.json"))["editions"][0]["file"]
        files = [newest, "data/candidates.json"]
    for f in files:
        d = json.load(open(f))
        events = d["events"] if "events" in d else [c for c in d.get("candidates", []) if c.get("type") == "event"]
        missed = tag(events, B)
        raw = open(f).read()
        indent = 1 if raw.startswith("{\n \"") or raw.startswith("[\n {") else 2
        open(f, "w").write(json.dumps(d, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
        print(f"{f}: done" + (f", {len(missed)} not matched:" if missed else ""))
        for m in missed: print("  -", m)
