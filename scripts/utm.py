"""Tracking tags (UTM parameters) for links that send visitors to breweries and shops.

A brewery's own store or website reports (Shopify, Square, Google Analytics...) then show that a
visit or order came from Bay Area Beer Weekly. Links to social sites, maps, ticket sites and our
own site are left as they are. The live pages add the same tags when a link is clicked
(assets/track.js); this module does it for the Friday email and the pages built for Google."""
import re
from urllib.parse import urlsplit, urlunsplit, urlencode, parse_qsl

SKIP = re.compile(r"(^|\.)(instagram\.com|facebook\.com|fb\.me|x\.com|twitter\.com|threads\.net|tiktok\.com|youtube\.com|youtu\.be|"
                  r"google\.[a-z.]+|goo\.gl|apple\.com|openstreetmap\.org|eventbrite\.[a-z.]+|buttondown\.com|bayareabeerweekly\.com|"
                  r"github\.io|leafletjs\.com|claude\.ai)$", re.I)


# Bay Area Beer Weekly's own pages, linked at the bottom of the email and of the pages built for Google.
# index.html and partners.html have the same two links in their footers.
FACEBOOK = "https://www.facebook.com/BayAreaBeerWeekly/"
INSTAGRAM = "https://www.instagram.com/bay_area_beer_weekly/"
# Tony, Dec 31, 2026: this line goes at the bottom of every public page and of the email, word for word.
INDEPENDENT = "Bay Area Beer Weekly is independent and is not affiliated with SF Beer Week or the Bay Area Brewers Guild."
FOLLOW = (f'<p class="note">Follow Bay Area Beer Weekly on <a href="{FACEBOOK}" rel="noopener">Facebook</a> '
          f'and <a href="{INSTAGRAM}" rel="noopener">Instagram</a>. '
          '<a href="https://bayareabeerweekly.com/privacy/">Privacy</a></p>'
          f'<p class="note">{INDEPENDENT}</p>')

OWNER = '<p class="note">Brewery owner? <a href="mailto:tony@coastlinecommercepartners.com?subject=Brewery%20listing">Email us</a> to change or remove anything.</p>'   # bottom of the pages built for Google

SIGNUP_CSS = """
.signup{background:#fff;border:2px solid var(--ink);border-radius:14px;padding:14px 16px;margin:22px 0;box-shadow:4px 4px 0 var(--accent)}
.signup label{display:block;font:900 18px/1.25 "Archivo",sans-serif}.signup p{margin:4px 0 10px;font-size:15px}
.signup .row{display:flex;gap:8px}.signup input[type=email]{flex:1 1 auto;min-width:0;font:600 16px "Quicksand",sans-serif;padding:8px 12px;min-height:44px;border:2px solid var(--ink);border-radius:10px;background:#fff;color:var(--ink)}
.signup .btn{cursor:pointer;white-space:nowrap}"""


def signup(page):
    """The newsletter sign-up box for the pages built for Google. index.html has its own version in the header.
    page: the kind of page, stored with the subscriber in Buttondown, so it shows which pages bring sign-ups."""
    return (f'<form class="signup" action="https://buttondown.com/api/emails/embed-subscribe/bayareabeerweekly" method="post" target="_blank">'
            f'<label for="nl-email">Get next week\'s beer events and releases</label>'
            # Wording chosen by Tony, Dec 29, 2026: keep "before the weekend"; do not change it to "every Friday" or "every Thursday".
            f'<p>One free email before the weekend, covering breweries across the Bay Area.</p>'
            f'<div class="row"><input type="email" name="email" id="nl-email" placeholder="you@example.com" autocomplete="email" required>'
            f'<button class="btn main" type="submit">Subscribe</button></div>'
            f'<input type="hidden" name="embed" value="1"><input type="hidden" name="tag" value="public site">'
            f'<input type="hidden" name="metadata__page" value="{page}"></form>')


def tag(url, medium, campaign, content=""):
    """Add utm_source/medium/campaign/content to an outside http(s) link, unless it already has tags."""
    u = str(url or "").strip()
    if not re.match(r"^https?://", u, re.I):
        return u
    parts = urlsplit(u)
    if not parts.netloc or SKIP.search(parts.hostname or ""):
        return u
    q = parse_qsl(parts.query, keep_blank_values=True)
    if any(k.lower().startswith("utm_") for k, _ in q):
        return u
    q += [("utm_source", "bayareabeerweekly"), ("utm_medium", medium), ("utm_campaign", campaign)]
    if content:
        q.append(("utm_content", content))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))
