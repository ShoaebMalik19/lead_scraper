"""Find the website of firms we only know by name (e.g. Form D raises), via the Brave Search API.

Key (free tier, 2,000 queries/month): https://brave.com/search/api/  -> BRAVE_API_KEY in .env
A result is accepted only if the site's homepage mentions the firm's distinctive name words,
so we never attach a wrong domain (a wrong domain means emails to the wrong company).
"""
import re
import time

import httpx

from .. import db
from ..config import BROWSER_UA, env
from ..util import normalize_domain

API = "https://api.search.brave.com/res/v1/web/search"
GENERIC = {"capital", "partners", "ventures", "venture", "fund", "funds", "management", "equity",
           "private", "group", "holdings", "investments", "investment", "advisors", "advisers",
           "llc", "lp", "ltd", "inc", "the", "and", "global", "growth", "opportunity", "series"}
SKIP_HOSTS = ("sec.gov", "linkedin.com", "crunchbase.com", "pitchbook.com", "bloomberg.com",
              "opencorporates.com", "zoominfo.com", "dnb.com", "wikipedia.org", "facebook.com",
              "x.com", "twitter.com", "youtube.com", "instagram.com", "signal.nfx.com", "cbinsights.com",
              "tracxn.com", "privateequityinfo.com", "fintrx.com", "wellfound.com", "prnewswire.com",
              "businesswire.com", "globenewswire.com", "bizapedia.com", "formds.com", "adviserinfo.sec.gov")


def distinctive_words(name: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w not in GENERIC and len(w) >= 3]


def _confirm(http: httpx.Client, domain: str, words: list[str]) -> bool:
    try:
        r = http.get(f"https://{domain}/", timeout=12)
    except httpx.HTTPError:
        return False
    text = r.text[:200_000].lower()
    return r.status_code < 400 and all(w in text for w in words)


def run(con, limit: int = 100, where: str = "", params: tuple = ()) -> dict:
    key = env("BRAVE_API_KEY")
    if not key:
        raise RuntimeError("BRAVE_API_KEY is not set in .env (free key: https://brave.com/search/api/).")
    rows = con.execute(
        f"""SELECT id, name, city, country FROM companies
            WHERE domain IS NULL AND name IS NOT NULL AND (enriched_at IS NULL OR enriched_at != 'no_domain') {where}
            ORDER BY score DESC NULLS LAST LIMIT ?""", (*params, limit)).fetchall()
    stats = {"firms": len(rows), "found": 0}
    api = httpx.Client(headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=20)
    http = httpx.Client(headers={"User-Agent": BROWSER_UA}, follow_redirects=True, verify=False)
    try:
        for i, r in enumerate(rows, 1):
            words = distinctive_words(r["name"])
            found = None
            if words:
                q = f"\"{r['name']}\" {r['city'] or ''} investment".strip()
                resp = api.get(API, params={"q": q, "count": 8})
                if resp.status_code == 429:
                    time.sleep(2)
                    resp = api.get(API, params={"q": q, "count": 8})
                if resp.status_code >= 400:
                    raise RuntimeError(f"Brave API HTTP {resp.status_code}: {resp.text[:200]}")
                for res in (resp.json().get("web") or {}).get("results", []):
                    dom = normalize_domain(res.get("url"))
                    if not dom or any(dom == h or dom.endswith("." + h) for h in SKIP_HOSTS):
                        continue
                    if _confirm(http, dom, words):
                        found = dom
                        break
                time.sleep(1.1)  # free tier: 1 query/second
            if found:
                con.execute("UPDATE companies SET domain=?, website=?, updated_at=? WHERE id=?",
                            (found, f"https://{found}", db.now(), r["id"]))
                stats["found"] += 1
            else:
                con.execute("UPDATE companies SET enriched_at='no_domain' WHERE id=?", (r["id"],))
            if i % 20 == 0:
                con.commit()
                print(f"    {i}/{len(rows)} searched, {stats['found']} websites confirmed")
    finally:
        api.close()
        http.close()
        con.commit()
    return stats
