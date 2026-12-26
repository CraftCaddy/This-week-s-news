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
FOLLOW = (f'<p class="note">Follow Bay Area Beer Weekly on <a href="{FACEBOOK}" rel="noopener">Facebook</a> '
          f'and <a href="{INSTAGRAM}" rel="noopener">Instagram</a>. '
          '<a href="https://bayareabeerweekly.com/privacy/">Privacy</a></p>')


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
