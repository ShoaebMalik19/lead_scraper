"""Remote job boards, contract / freelance / part-time roles only (full-time hires are skipped).

- Remotive public API: https://remotive.com/api/remote-jobs
- We Work Remotely RSS feeds
"""
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from ...core.util import client, request_with_retry
from .. import store

REMOTIVE = "https://remotive.com/api/remote-jobs"
REMOTIVE_CATEGORIES = ["software-dev", "qa", "devops", "marketing", "data"]
WWR_FEEDS = [
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
]
CONTRACT_RE = re.compile(r"\b(contract|freelanc\w*|part[- ]time|temporary|project)\b", re.I)


def _strip(h: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", h or "")).strip()


def run(con) -> dict:
    stats = {"seen": 0, "new": 0}
    with client(timeout=60) as c:
        for cat in REMOTIVE_CATEGORIES:
            r = request_with_retry(c, "GET", REMOTIVE, params={"category": cat})
            if r.status_code >= 400:
                continue
            for j in r.json().get("jobs", []):
                if j.get("job_type") not in ("contract", "freelance", "part_time"):
                    continue
                stats["seen"] += 1
                stats["new"] += store.upsert(con, "remotive", str(j["id"]), {
                    "channel": f"remotive:{cat}:{j['job_type']}", "url": j.get("url"),
                    "title": f"{j.get('title')} ({j['job_type'].replace('_', '-')})",
                    "body": _strip(j.get("description"))[:5000] + (f"\nSalary: {j['salary']}" if j.get("salary") else ""),
                    "company": j.get("company_name"), "country": j.get("candidate_required_location"),
                    "posted_at": j.get("publication_date"),
                })
        for feed in WWR_FEEDS:
            r = request_with_retry(c, "GET", feed)
            if r.status_code >= 400:
                continue
            try:
                root = ET.fromstring(r.content)
            except ET.ParseError:
                continue
            for it in root.iter("item"):
                g = lambda tag: (it.findtext(tag) or "").strip()  # noqa: E731
                title, body = g("title"), _strip(g("description"))
                jtype = g("type")
                if not CONTRACT_RE.search(jtype) and not CONTRACT_RE.search(title):
                    continue
                stats["seen"] += 1
                try:
                    posted = parsedate_to_datetime(g("pubDate")).isoformat()
                except (TypeError, ValueError):
                    posted = None
                company = title.split(":", 1)[0] if ":" in title else None
                stats["new"] += store.upsert(con, "wwr", g("guid") or g("link"), {
                    "channel": "weworkremotely", "url": g("link"), "title": title, "body": body[:5000],
                    "company": company, "country": g("region") or None, "posted_at": posted,
                })
        con.commit()
    return stats
