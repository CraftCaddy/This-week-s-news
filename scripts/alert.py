"""Open, update or close a GitHub issue for a Bay Area Beer Weekly alert.

GitHub emails the repository owner about new issues and comments, so this is
how the automatic checks reach Tony.

    python3 scripts/alert.py open  "Title" report.md   # open, or comment on the open one
    python3 scripts/alert.py close "Title" "message"   # close the open one, if any

Needs GITHUB_TOKEN and GITHUB_REPOSITORY (both set automatically in Actions).
"""
import json, os, sys, urllib.request, urllib.parse

TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["GITHUB_REPOSITORY"]
RUN = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{REPO}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
LABEL = "site-alert"


def api(method, path, body=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "bayareabeerweekly-alerts"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r) if r.length != 0 else None


def find_open(title):
    issues = api("GET", f"/issues?state=open&labels={LABEL}&per_page=100") or []
    return next((i for i in issues if i.get("title") == title and "pull_request" not in i), None)


action, title = sys.argv[1], sys.argv[2]
arg = sys.argv[3] if len(sys.argv) > 3 else ""
text = open(arg).read() if arg and os.path.exists(arg) else arg
text = (text or "")[:60000] + f"\n\n[See the full run]({RUN})"

try:
    existing = find_open(title)
    if action == "open":
        if existing:
            api("POST", f"/issues/{existing['number']}/comments", {"body": "Still happening:\n\n" + text})
            print(f"Commented on issue #{existing['number']}")
        else:
            try:
                api("POST", "/labels", {"name": LABEL, "color": "d73a4a", "description": "Automatic Bay Area Beer Weekly site alert"})
            except Exception:
                pass
            i = api("POST", "/issues", {"title": title, "body": text, "labels": [LABEL]})
            print(f"Opened issue #{i['number']}")
    elif action == "close" and existing:
        api("POST", f"/issues/{existing['number']}/comments", {"body": "Fixed: " + text})
        api("PATCH", f"/issues/{existing['number']}", {"state": "closed"})
        print(f"Closed issue #{existing['number']}")
except Exception as e:  # an alert problem must never hide the original failure
    print(f"Could not update the alert issue: {e}")
