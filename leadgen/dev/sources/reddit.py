"""Reddit: people posting that they need a developer, site, automation or SEO.

Reliable mode (recommended): a free Reddit "script" app -> REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET
in .env (https://www.reddit.com/prefs/apps). Uses the official OAuth API, ~100 requests/min.
Fallback without keys: public RSS feeds, slow and often rate-limited.
"""
import base64
import html
import re
import time
import xml.etree.ElementTree as ET

import httpx

from ...core.config import env
from .. import store

# Subreddits where buyers post. [Hiring]/[Task] flairs are filtered by the classifier, not here.
SUBREDDITS = ["forhire", "slavelabour", "hiring", "jobbit", "freelance_forhire", "HireaProgrammer",
              "smallbusiness", "Entrepreneur", "startups", "shopify", "ecommerce", "SEO", "automation",
              "nocode", "zapier", "n8n", "webdev", "wordpress", "SaaS", "sweatystartup"]
# Searches across all of Reddit for explicit asks.
SEARCHES = ['"need a website"', '"looking for a web developer"', '"need a developer"',
            '"looking for a developer"', '"recommend a web developer"', '"need someone to build"',
            '"looking for someone to automate"', '"need help with seo"', '"shopify developer"',
            '"zapier expert"', '"hire a developer"', '"looking for an agency"']
UA = "windows:leadgen-dev:0.2 (lead research)"
ATOM = "{http://www.w3.org/2005/Atom}"


class Reddit:
    def __init__(self):
        self.id, self.secret = env("REDDIT_CLIENT_ID"), env("REDDIT_CLIENT_SECRET")
        self.http = httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
        self.token = None
        if self.id and self.secret:
            auth = base64.b64encode(f"{self.id}:{self.secret}".encode()).decode()
            r = self.http.post("https://www.reddit.com/api/v1/access_token",
                               data={"grant_type": "client_credentials"},
                               headers={"Authorization": f"Basic {auth}"})
            if r.status_code >= 400:
                raise RuntimeError(f"Reddit login failed (HTTP {r.status_code}); check REDDIT_CLIENT_ID/SECRET.")
            self.token = r.json()["access_token"]

    def listing(self, path: str, params: dict) -> list[dict]:
        if self.token:
            r = self.http.get(f"https://oauth.reddit.com{path}", params={**params, "raw_json": 1},
                              headers={"Authorization": f"Bearer {self.token}"})
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "10")))
                return self.listing(path, params)
            if r.status_code >= 400:
                return []
            time.sleep(0.7)
            return [c["data"] for c in r.json().get("data", {}).get("children", [])]
        return self._rss(path, params)

    def _rss(self, path: str, params: dict) -> list[dict]:
        url = f"https://www.reddit.com{path}.rss"
        for attempt in range(3):
            r = self.http.get(url, params=params)
            if r.status_code == 429:
                time.sleep(8 * (attempt + 1))
                continue
            if "xml" not in r.headers.get("content-type", ""):
                return []
            break
        else:
            return []
        time.sleep(3)
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            return []
        out = []
        for e in root.iter(f"{ATOM}entry"):
            content = html.unescape(re.sub(r"<[^>]+>", " ", e.findtext(f"{ATOM}content") or ""))
            author = (e.find(f"{ATOM}author/{ATOM}name").text or "").replace("/u/", "") if e.find(f"{ATOM}author/{ATOM}name") is not None else None
            link = e.find(f"{ATOM}link").get("href") if e.find(f"{ATOM}link") is not None else None
            cat = e.find(f"{ATOM}category")
            out.append({"id": (e.findtext(f"{ATOM}id") or "").replace("t3_", ""), "title": e.findtext(f"{ATOM}title"),
                        "selftext": content, "author": author, "permalink": link,
                        "created_iso": e.findtext(f"{ATOM}updated") or e.findtext(f"{ATOM}published"),
                        "subreddit": cat.get("term") if cat is not None else None, "num_comments": None,
                        "link_flair_text": None})
        return out

    def close(self):
        self.http.close()


def _save(con, p: dict, channel: str) -> bool:
    from datetime import datetime, timezone
    posted = p.get("created_iso")
    if not posted and p.get("created_utc"):
        posted = datetime.fromtimestamp(p["created_utc"], timezone.utc).isoformat()
    link = p.get("permalink") or ""
    url = link if link.startswith("http") else f"https://www.reddit.com{link}"
    flair = p.get("link_flair_text")
    title = (f"[{flair}] " if flair and f"[{flair.lower()}]" not in (p.get("title") or "").lower() else "") + (p.get("title") or "")
    return store.upsert(con, "reddit", p.get("id") or url, {
        "channel": channel, "url": url, "title": title, "body": (p.get("selftext") or "")[:6000],
        "author": p.get("author"), "author_url": f"https://www.reddit.com/user/{p.get('author')}" if p.get("author") else None,
        "posted_at": posted, "competition": p.get("num_comments"),
    })


def run(con, max_age: str = "week") -> dict:
    stats = {"seen": 0, "new": 0, "mode": "oauth" if env("REDDIT_CLIENT_ID") else "rss (slow; add REDDIT_CLIENT_ID)"}
    rd = Reddit()
    try:
        for sub in SUBREDDITS:
            for p in rd.listing(f"/r/{sub}/new", {"limit": 100}):
                stats["seen"] += 1
                stats["new"] += _save(con, p, f"r/{sub}")
            con.commit()
        for q in SEARCHES:
            for p in rd.listing("/search", {"q": q, "sort": "new", "t": max_age, "limit": 100}):
                stats["seen"] += 1
                stats["new"] += _save(con, p, f"reddit search {q}")
            con.commit()
    finally:
        rd.close()
    return stats
