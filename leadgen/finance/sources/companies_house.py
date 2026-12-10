"""UK Companies House (free API key): firms by SIC code, plus their directors' names.

Key: https://developer.company-information.service.gov.uk/  (rate limit 600 requests / 5 min)
Companies House has no website field; the enrichment step tries to find each firm's domain.
"""
import time

from ...core import db
from ...core.config import COMPANIES_HOUSE_API_KEY
from ...core.util import client, request_with_retry, split_name

BASE = "https://api.company-information.service.gov.uk"

# SIC 2007 codes per firm type. VC and PE share 64303 in the UK.
SIC_CODES = {
    "venture_capital": ["64303"],
    "private_equity": ["64303", "66300"],
    "investment_banking": ["66120", "64991"],
}
DIRECTOR_ROLES = {"director", "llp-designated-member", "llp-member", "corporate-director"}


def _client():
    if not COMPANIES_HOUSE_API_KEY:
        raise RuntimeError("COMPANIES_HOUSE_API_KEY is not set in .env.")
    return client(auth=(COMPANIES_HOUSE_API_KEY, ""), timeout=60)


def _get(c, path: str, params=None) -> dict | None:
    r = request_with_retry(c, "GET", BASE + path, params=params)
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise RuntimeError(f"Companies House {path} -> HTTP {r.status_code}: {r.text[:300]}")
    time.sleep(0.5)  # stay well under 600 req / 5 min
    return r.json()


def _director_name(raw: str) -> str:
    # "SMITH, John Michael" -> "John Michael Smith"
    if "," in raw:
        last, first = raw.split(",", 1)
        return f"{first.strip()} {last.strip().title()}"
    return raw.title()


def run(con, firm_type: str, max_companies: int = 500, with_officers: bool = True,
        incorporated_from: str | None = None) -> tuple[int, int]:
    run_id = db.start_run(con, "companies_house", {"firm_type": firm_type, "max": max_companies})
    n_comp = n_people = 0
    start = 0
    with _client() as c:
        while n_comp < max_companies:
            params = {
                "sic_codes": ",".join(SIC_CODES[firm_type]),
                "company_status": "active",
                "size": min(500, max_companies - n_comp),
                "start_index": start,
            }
            if incorporated_from:
                params["incorporated_from"] = incorporated_from
            res = _get(c, "/advanced-search/companies", params) or {}
            items = res.get("items") or []
            if not items:
                break
            for it in items:
                num = it["company_number"]
                a = it.get("registered_office_address") or {}
                data = {
                    "name": (it.get("company_name") or "").title(),
                    "firm_types": [firm_type],
                    "industry": f"SIC {','.join(it.get('sic_codes') or [])}",
                    "country": "United Kingdom",
                    "region": "europe_uk",
                    "city": (a.get("locality") or "").title() or None,
                    "address": ", ".join(
                        x for x in (a.get("address_line_1"), a.get("address_line_2"), a.get("postal_code")) if x
                    ) or None,
                    "description": f"UK company {num}, incorporated {it.get('date_of_creation')}",
                }
                cid = db.upsert_company(con, "companies_house", num, data)
                n_comp += 1
                if with_officers:
                    off = _get(c, f"/company/{num}/officers", {"items_per_page": 50}) or {}
                    for o in off.get("items") or []:
                        if o.get("resigned_on") or o.get("officer_role") not in DIRECTOR_ROLES:
                            continue
                        if o.get("officer_role") == "corporate-director":
                            continue
                        name = _director_name(o.get("name", ""))
                        first, last = split_name(name)
                        db.upsert_person(con, "companies_house", {
                            "company_id": cid, "full_name": name, "first_name": first,
                            "last_name": last, "title": "Director", "seniority": "director",
                            "country": "United Kingdom",
                        })
                        n_people += 1
            con.commit()
            print(f"    {n_comp} companies, {n_people} directors so far")
            start += len(items)
            if start >= (res.get("hits") or 0):
                break
    db.finish_run(con, run_id, companies=n_comp, people=n_people)
    return n_comp, n_people
