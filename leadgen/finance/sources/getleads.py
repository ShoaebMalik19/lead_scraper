"""GetLeads REST API (LinkedIn-derived B2B database): runs the brief's filters directly.

Docs: https://www.getleads.io/docs.txt
Counts are free. Contact/company search costs 1 plan credit per row returned, so every
paid call here is capped by `max_rows`.
"""
from ...core import db
from ...core.config import GETLEADS_API_KEY
from ..presets import COMPANY_SIZES, DECISION_MAKER_TITLES, INDUSTRIES, SENIORITY, region_of
from ...core.util import client, normalize_domain, request_with_retry

BASE = "https://app.getleads.io"

CONTACT_COLUMNS = [
    "full_name", "first_name", "last_name", "current_title", "seniority_level", "work_email",
    "email_status", "linkedin_url", "contact_country", "current_employer",
    "current_employer_website", "company_linkedin_url", "company_industry",
    "company_hq_country", "company_hq_city", "employee_count_range", "company_description",
    "company_domain",
]
COMPANY_COLUMNS = [
    "company_name", "company_domain", "company_website", "company_linkedin_url",
    "company_industry", "company_hq_country", "company_hq_city", "employee_count_range",
    "company_description",
]


class GetLeadsError(RuntimeError):
    pass


def _client():
    if not GETLEADS_API_KEY:
        raise GetLeadsError("GETLEADS_API_KEY is not set in .env (create one at app.getleads.io/api-keys).")
    return client(headers={"Authorization": f"Bearer {GETLEADS_API_KEY}"}, timeout=90)


def _post(c, path: str, body: dict) -> dict:
    r = request_with_retry(c, "POST", BASE + path, json=body)
    if r.status_code >= 400:
        raise GetLeadsError(f"{path} -> HTTP {r.status_code}: {r.text[:400]}")
    return r.json()


def company_filters(industry: str, countries: list[str]) -> dict:
    spec = INDUSTRIES[industry]
    f = {
        "industries": spec["linkedin_industries"],
        "headquarters_countries": countries,
        "company_size": COMPANY_SIZES,
    }
    if spec["keywords"]:
        f["company_description"] = spec["keywords"]
    return f


def count(industry: str, countries: list[str]) -> dict:
    """Free: number of matching firms and of decision-makers with a work email."""
    with _client() as c:
        firms = _post(c, "/api/v1/companies/search/count", {"filters": company_filters(industry, countries)})
        people_f = dict(company_filters(industry, countries), seniority=SENIORITY, require_email=True)
        people = _post(c, "/api/v1/contacts/search/count", {"filters": people_f})
    return {"companies": firms.get("total_matching"), "contacts_with_email": people.get("total_matching")}


def _company_from_contact(p: dict, industry: str) -> dict:
    website = (p.get("current_company_website") or p.get("current_employer_website")
               or p.get("org_domain") or p.get("company_domain"))
    country = p.get("company_hq_country")
    return {
        "name": p.get("current_company_name") or p.get("current_employer"),
        "website": website,
        "domain": website,
        "firm_types": [industry],
        "industry": p.get("current_company_industry") or p.get("company_industry"),
        "country": country,
        "region": region_of(country) if country else None,
        "city": p.get("company_hq_city"),
        "employees_band": p.get("employee_count_range"),
        "linkedin_url": p.get("current_company_linkedin_url") or p.get("company_linkedin_url"),
        "description": (p.get("co_description") or p.get("company_description") or "")[:1000] or None,
    }


def _title_rank(title: str | None) -> int:
    t = (title or "").lower()
    for i, kw in enumerate(DECISION_MAKER_TITLES):
        if kw.lower() in t:
            return i
    return len(DECISION_MAKER_TITLES)


def run_contacts(con, industry: str, countries: list[str], max_rows: int = 100,
                 max_per_company: int = 3, verified_only: bool = False) -> tuple[int, int]:
    """Pull decision-makers (with work emails) at firms matching the brief. Costs ~1 credit/row."""
    filters = dict(company_filters(industry, countries), seniority=SENIORITY, require_email=True)
    if verified_only:
        filters["email_status"] = ["VALID"]
    run_id = db.start_run(con, "getleads", {"industry": industry, "countries": countries, "max_rows": max_rows})
    companies, people, offset = set(), 0, 0
    with _client() as c:
        while people < max_rows:
            page = min(100, max_rows - people)
            body = {"filters": filters, "columns": CONTACT_COLUMNS, "limit": page,
                    "offset": offset, "max_per_company": max_per_company}
            res = _post(c, "/api/v1/contacts/search", body)
            rows = res.get("contacts") or []
            for p in rows:
                comp = _company_from_contact(p, industry)
                key = normalize_domain(comp["website"]) or comp.get("linkedin_url") or comp.get("name") or "?"
                company_id = db.upsert_company(con, "getleads", key, comp)
                companies.add(company_id)
                email = p.get("work_email")
                status = (p.get("email_status") or "").lower()
                db.upsert_person(con, "getleads", {
                    "company_id": company_id,
                    "full_name": p.get("full_name"),
                    "first_name": p.get("first_name"),
                    "last_name": p.get("last_name"),
                    "title": p.get("current_title"),
                    "seniority": p.get("current_seniority") or p.get("seniority_level"),
                    "email": email,
                    "email_status": f"provider_{status}" if status else None,
                    "email_source": "getleads" if email else None,
                    "linkedin_url": p.get("linkedin_url"),
                    "country": p.get("contact_country"),
                })
                people += 1
            con.commit()
            print(f"    page: {len(rows)} contacts (credits left: {res.get('creditsRemaining')})")
            if not res.get("has_more") or not rows:
                break
            offset = res.get("next_offset", offset + len(rows))
    db.finish_run(con, run_id, companies=len(companies), people=people)
    return len(companies), people


def run_companies(con, industry: str, countries: list[str], max_rows: int = 100) -> int:
    """Firms only (no people). Costs ~1 credit per firm."""
    run_id = db.start_run(con, "getleads_companies", {"industry": industry, "countries": countries})
    n, offset = 0, 0
    with _client() as c:
        while n < max_rows:
            body = {"filters": company_filters(industry, countries), "columns": COMPANY_COLUMNS,
                    "limit": min(1000, max_rows - n), "offset": offset}
            res = _post(c, "/api/v1/companies/search", body)
            rows = res.get("companies") or []
            for r in rows:
                website = r.get("co_website") or r.get("org_domain")
                country = r.get("company_hq_country")
                data = {
                    "name": r.get("co_name"), "website": website, "domain": r.get("org_domain") or website,
                    "firm_types": [industry], "industry": r.get("current_company_industry"),
                    "country": country, "region": region_of(country) if country else None,
                    "city": r.get("company_hq_city"), "employees_band": r.get("employee_count_range"),
                    "linkedin_url": r.get("current_company_linkedin_url"),
                    "description": (r.get("co_description") or "")[:1000] or None,
                }
                key = normalize_domain(website) or data["linkedin_url"] or data["name"] or "?"
                db.upsert_company(con, "getleads", key, data)
                n += 1
            con.commit()
            if not res.get("has_more") or not rows:
                break
            offset = res.get("next_offset", offset + len(rows))
    db.finish_run(con, run_id, companies=n)
    return n
