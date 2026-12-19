"""Keeps data/archive.json: every release and event that has ever been on the site.

The page's week picker shows past weeks as ordinary calendar weeks (Sunday to Saturday),
built from this file: a release belongs to the week of its release date (or, without one,
the day it first appeared on the site); an event belongs to the week of its date.
The daily runs drop events from the current edition once they have passed, so this file is
where they are kept.

Run with no arguments (the publish job does this on every push): adds what is in the
edition files and data/candidates.json today. Never removes anything.
Run with --rebuild to rebuild it from the whole git history (needs a full clone).
"""
import json, os, re, subprocess, sys
from datetime import datetime, timezone, timedelta

PATH = "data/archive.json"
R_FIELDS = ["brewery", "beer", "style", "abv", "format", "description", "release_date", "buy_url", "source_url"]
E_FIELDS = ["brewery", "title", "date", "time", "location", "location_names", "description", "url"]


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def rkey(r):
    return norm(r.get("brewery")) + "|" + norm(r.get("beer"))


def ekey(e):
    return norm(e.get("brewery")) + "|" + str(e.get("date") or "") + "|" + norm(e.get("title"))


def today_pacific():
    return (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")


def merge(arch, releases, events, seen):
    """Add or update items. seen = the date they were on the site (YYYY-MM-DD)."""
    R = {rkey(r): r for r in arch["releases"]}
    for r in releases:
        if not r.get("brewery") or not r.get("beer"):
            continue
        k = rkey(r)
        first = min(x for x in [seen, r.get("found"), (R.get(k) or {}).get("first_seen")] if x)
        new = {f: r.get(f, "") for f in R_FIELDS}
        old = R.get(k) or {}
        for f in R_FIELDS:  # keep a value we had if the newer copy left it blank
            if not new[f] and old.get(f):
                new[f] = old[f]
        new["first_seen"] = first
        R[k] = new
    E = {ekey(e): e for e in arch["events"]}
    for e in events:
        if not e.get("brewery") or not e.get("title") or not e.get("date"):
            continue
        k = ekey(e)
        if k not in E and e.get("url"):  # same event renamed later: same brewery, date and link
            for k2, o in list(E.items()):
                if o.get("url") == e["url"] and o.get("date") == e["date"] and norm(o.get("brewery")) == norm(e["brewery"]):
                    E[k] = E.pop(k2)
                    break
        new = {f: e[f] for f in E_FIELDS if f in e}
        old = E.get(k) or {}
        for f in E_FIELDS:
            if not new.get(f) and old.get(f):
                new[f] = old[f]
        E[k] = new
    arch["releases"] = sorted(R.values(), key=lambda r: (r.get("release_date") or r["first_seen"], r["brewery"], r["beer"]), reverse=True)
    arch["events"] = sorted(E.values(), key=lambda e: (e["date"], e.get("time") or "", e["brewery"]), reverse=True)


def items_from(editions, candidates):
    rel, ev = [], []
    for ed in editions:
        rel += ed.get("releases") or []
        ev += ed.get("events") or []
    for c in (candidates or {}).get("candidates", []):
        # releases only once they were published; events are on the site as soon as they are found
        if c.get("type") == "release" and c.get("status") == "published":
            rel.append(c)
        elif c.get("type") == "event":
            ev.append(c)
    return rel, ev


def load(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout


def rebuild():
    arch = {"releases": [], "events": []}
    for line in git("log", "--reverse", "--format=%H %cI").splitlines():
        sha, when = line.split(" ", 1)
        seen = (datetime.fromisoformat(when).astimezone(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")
        files = [f for f in git("ls-tree", "-r", "--name-only", sha).splitlines() if re.match(r"editions/\d{4}-\d{2}-\d{2}\.json$", f)]
        eds = []
        for f in files:
            try:
                eds.append(json.loads(git("show", f"{sha}:{f}")))
            except Exception:
                pass
        try:
            cand = json.loads(git("show", f"{sha}:data/candidates.json"))
        except Exception:
            cand = {}
        merge(arch, *items_from(eds, cand), seen)
    return arch


def main():
    if "--rebuild" in sys.argv:
        arch = rebuild()
    else:
        arch = load(PATH, {"releases": [], "events": []})
        arch.setdefault("releases", []); arch.setdefault("events", [])
        eds = [load(os.path.join("editions", f), {}) for f in sorted(os.listdir("editions")) if f.endswith(".json")]
        merge(arch, *items_from(eds, load("data/candidates.json", {})), today_pacific())
    arch = {"note": "Every release and event that has been on the site; used for the calendar weeks in the week picker. Kept by scripts/update_archive.py.",
            "releases": arch["releases"], "events": arch["events"]}
    json.dump(arch, open(PATH, "w"), indent=1, ensure_ascii=False)
    print(f"archive: {len(arch['releases'])} releases, {len(arch['events'])} events")


if __name__ == "__main__":
    main()
