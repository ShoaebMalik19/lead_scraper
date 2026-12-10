"""Freelancer.com public projects API: real buyers with a budget, bid count and posting time.
No key needed. Docs: https://developers.freelancer.com/docs/projects/projects
"""
import time
from datetime import datetime, timezone

from ...core.util import client, request_with_retry
from .. import store

API = "https://www.freelancer.com/api/projects/0.1/projects/active/"
QUERIES = {
    "web": ["website", "web development", "landing page", "wordpress", "react", "web app"],
    "ecommerce": ["shopify", "woocommerce", "ecommerce"],
    "automation": ["automation", "zapier", "n8n", "web scraping", "api integration", "python script"],
    "ai": ["ai chatbot", "ai agent", "openai"],
    "seo": ["seo", "technical seo"],
    "testing": ["qa testing", "test automation", "bug fix"],
    "mobile": ["mobile app", "flutter"],
}


def run(con, services: list[str] | None = None, per_query: int = 50, max_age_hours: int = 72) -> dict:
    stats = {"seen": 0, "new": 0}
    cutoff = time.time() - max_age_hours * 3600
    with client(timeout=40) as c:
        for svc, queries in QUERIES.items():
            if services and svc not in services:
                continue
            for q in queries:
                params = {"query": q, "limit": per_query, "full_description": "true", "job_details": "true",
                          "user_details": "true", "user_country_details": "true", "sort_field": "time_updated",
                          "compact": "true"}
                r = request_with_retry(c, "GET", API, params=params)
                if r.status_code >= 400:
                    print(f"    freelancer '{q}': HTTP {r.status_code}")
                    continue
                res = r.json().get("result") or {}
                users = res.get("users") or {}
                for p in res.get("projects") or []:
                    ts = p.get("time_submitted") or p.get("submitdate") or 0
                    if ts and ts < cutoff:
                        continue
                    stats["seen"] += 1
                    budget = p.get("budget") or {}
                    cur = p.get("currency") or {}
                    rate = cur.get("exchange_rate") or 1.0
                    hi = budget.get("maximum") or budget.get("minimum")
                    hourly = p.get("type") == "hourly"
                    owner = users.get(str(p.get("owner_id"))) or {}
                    country = ((owner.get("location") or {}).get("country") or {}).get("name")
                    upgrades = p.get("upgrades") or {}
                    flags = [k for k in ("urgent", "featured", "sealed", "NDA") if upgrades.get(k)]
                    skills = [j.get("name") for j in (p.get("jobs") or []) if j.get("name")]
                    body = ((p.get("description") or "")
                            + (f"\n[Skills: {', '.join(skills)}]" if skills else "")
                            + (f"\n[Freelancer flags: {', '.join(flags)}]" if flags else ""))
                    data = {
                        "channel": f"freelancer:{q}",
                        "url": f"https://www.freelancer.com/projects/{p.get('seo_url')}",
                        "title": p.get("title"),
                        "body": body,
                        "author": owner.get("username"),
                        "country": country,
                        "posted_at": datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None,
                        "budget_min": budget.get("minimum"),
                        "budget_max": budget.get("maximum"),
                        "currency": cur.get("code"),
                        "budget_usd": (hi * rate * (80 if hourly else 1)) if hi else None,
                        "competition": (p.get("bid_stats") or {}).get("bid_count"),
                    }
                    stats["new"] += store.upsert(con, "freelancer", str(p["id"]), data)
                con.commit()
                time.sleep(1.0)
    return stats
