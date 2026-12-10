"""Hacker News via the official Algolia API (free, no key).

1. The monthly "Ask HN: Who is hiring?" thread: keep only CONTRACT / FREELANCE / part-time posts.
2. Recent comments and posts where someone asks for a freelancer/agency/contractor.
"""
import html
import re
from datetime import datetime, timedelta, timezone

from ...core.util import client, request_with_retry
from .. import store

API = "https://hn.algolia.com/api/v1/search_by_date"
CONTRACT_RE = re.compile(r"\b(contract|contractor|freelanc\w*|part[- ]time|consult\w*|fractional|project[- ]based)\b", re.I)
ASK_QUERIES = ['"looking for a freelance"', '"looking for a contractor"', '"need a developer"',
               '"looking for an agency"', '"hire a freelancer"', '"looking for a developer"']


def _text(h: str | None) -> str:
    t = re.sub(r"<p>", "\n", h or "")
    return html.unescape(re.sub(r"<[^>]+>", "", t)).strip()


def run(con, days: int = 30) -> dict:
    stats = {"seen": 0, "new": 0}
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    with client(timeout=40) as c:
        threads = request_with_retry(c, "GET", API, params={
            "tags": "story,author_whoishiring", "hitsPerPage": 6}).json().get("hits", [])
        hiring = next((t for t in threads if "who is hiring" in t["title"].lower()), None)
        if hiring:
            page = 0
            while True:
                res = request_with_retry(c, "GET", API, params={
                    "tags": f"comment,story_{hiring['objectID']}", "hitsPerPage": 1000, "page": page}).json()
                for h in res.get("hits", []):
                    if str(h.get("parent_id")) != str(hiring["objectID"]):
                        continue  # replies, not job posts
                    text = _text(h.get("comment_text"))
                    first = text.split("\n", 1)[0]
                    if not CONTRACT_RE.search(first) and not CONTRACT_RE.search(text[:400]):
                        continue
                    stats["seen"] += 1
                    company = first.split("|")[0].strip()[:80]
                    stats["new"] += store.upsert(con, "hn", h["objectID"], {
                        "channel": hiring["title"], "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
                        "title": first[:200], "body": text[:5000], "author": h.get("author"),
                        "author_url": f"https://news.ycombinator.com/user?id={h.get('author')}",
                        "company": company, "posted_at": h.get("created_at"),
                    })
                page += 1
                if page >= res.get("nbPages", 0):
                    break
        for q in ASK_QUERIES:
            res = request_with_retry(c, "GET", API, params={
                "query": q, "tags": "(story,comment)", "numericFilters": f"created_at_i>{since}", "hitsPerPage": 100}).json()
            for h in res.get("hits", []):
                text = _text(h.get("comment_text") or h.get("story_text") or "")
                title = h.get("title") or text.split("\n", 1)[0][:160]
                stats["seen"] += 1
                stats["new"] += store.upsert(con, "hn", h["objectID"], {
                    "channel": f"hn search {q}", "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
                    "title": title, "body": text[:5000], "author": h.get("author"),
                    "author_url": f"https://news.ycombinator.com/user?id={h.get('author')}",
                    "posted_at": h.get("created_at"),
                })
        con.commit()
    return stats
