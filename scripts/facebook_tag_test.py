"""One test Tony approved on Dec 29, 2026: can our app tag another brewery's Facebook Page in a post?

Makes ONE hidden (unpublished) post on our own Page that tags one Page, reads back whether Facebook made the tag,
then deletes the post and checks that it is gone. Publishes nothing. Run by hand: .github/workflows/facebook-tag-test.yml
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request

API, TOKEN = "https://graph.facebook.com/v27.0", os.environ.get("META_PAGE_TOKEN", "").strip()
WHO, PAGE_ID = os.environ["TAG_PAGE"].strip(), os.environ.get("TAG_PAGE_ID", "").strip()
if not re.fullmatch(r"[A-Za-z0-9.]+", WHO) or not re.fullmatch(r"\d*", PAGE_ID):
    sys.exit("The Page name or number is not valid.")

def meta(method, path, fields=None):   # (answer, None) or (None, what Meta said)
    data = urllib.parse.urlencode(fields or {})
    url = f"{API}/{path}" + ("?" + data if method != "POST" else "")
    req = urllib.request.Request(url, data=data.encode() if method == "POST" else None, method=method, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        try:
            x = json.loads(e.read())["error"]
            return None, f"{x.get('message')} (code {x.get('code')}/{x.get('error_subcode')})".replace(TOKEN, "[key]")
        except (ValueError, KeyError):
            return None, f"HTTP {e.code}"
    except OSError as e:
        return None, f"no clear answer: {e}".replace(TOKEN, "[key]")

me, err = meta("GET", "me", {"fields": "id,name"})
if err or me.get("name") != "Bay Area Beer Weekly":
    sys.exit(f"Stopped before posting: the key is not our Page's key. {err or me.get('name')}")
if not PAGE_ID:
    found, err = meta("GET", WHO, {"fields": "id,name"})
    if err:
        sys.exit(f"Stopped before posting: Meta would not give the Page number of {WHO}: {err}")
    PAGE_ID = found["id"]
    print(f"{WHO} is Page {PAGE_ID}, '{found.get('name')}'")
post, err = meta("POST", f"{me['id']}/feed", {"message": f"Test of a tag: @[{PAGE_ID}]", "published": "false"})
if err:
    sys.exit(f"RESULT: Meta refused the post with the tag: {err}")
try:
    back, err = meta("GET", post["id"], {"fields": "message,message_tags,is_published"})
    if err:
        print("RESULT: the post was accepted, but could not be read back:", err)
    else:
        print("is_published:", back.get("is_published"), "| message:", back.get("message"))
        tags = [t for t in back.get("message_tags", []) if t.get("id") == PAGE_ID]
        print("RESULT: TAG WORKS " + json.dumps(tags) if tags else "RESULT: accepted, but Facebook made NO tag")
finally:
    _, err = meta("DELETE", post["id"])
    gone, err2 = meta("GET", post["id"], {"fields": "id"})
    print("Delete:", err or "ok", "| still there:", bool(gone))
    if gone:
        sys.exit("The hidden test post could not be deleted. Delete it by hand in Meta Business Suite.")
