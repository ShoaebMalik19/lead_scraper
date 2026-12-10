"""Finance export: a call sheet, not a data dump.

Sheets:
  Call List   decision-makers only (Founder/Partner/MD/C-level), sendable emails, max 3 per firm,
              ranked by tier then score, each with the reason to call and the fresh signal.
  Fresh Raises funds that filed Form D recently, with the people to contact.
  Firms       every matching firm with tier, score and reasons (for phone outreach / research).
"""
import json
from datetime import date, datetime, timedelta

from ..core.config import export_dir
from ..core.db import is_suppressed
from ..core.export import save_csv, save_xlsx
from ..core.titles import title_rank

SENDABLE = ("valid", "provider_valid", "found_on_site", "pattern_confirmed")
CALL_COLS = ["tier", "score", "why", "full_name", "title", "email", "email_status", "firm_phone",
             "linkedin", "firm", "firm_type", "website", "country", "city", "latest_signal",
             "signal_date", "signal_link", "firm_emails"]
RAISE_COLS = ["filed", "fund", "amount_usd", "detail", "firm", "tier", "firm_phone", "website",
              "country", "people", "filing_link"]
FIRM_COLS = ["tier", "score", "why", "firm", "firm_type", "website", "phone", "firm_emails", "email_pattern",
             "country", "region", "city", "employees", "aum_usd", "filed_at", "registered_at",
             "decision_makers", "linkedin", "sources"]


def _where(region, firm_type, country, alias="c"):
    w, p = [], []
    if region:
        w.append(f"{alias}.region = ?"); p.append(region)
    if country:
        w.append(f"lower({alias}.country) = lower(?)"); p.append(country)
    if firm_type:
        w.append(f"{alias}.firm_types LIKE ?"); p.append(f"%{firm_type}%")
    return w, p


def _latest_signals(con) -> dict:
    out = {}
    for s in con.execute("SELECT * FROM signals ORDER BY happened_at DESC"):
        out.setdefault(s["company_id"], s)
    return out


def call_list(con, region=None, firm_type=None, country=None, tiers=("A", "B"), per_firm=3,
              include_risky=False):
    w, p = _where(region, firm_type, country)
    statuses = SENDABLE + (("risky", "provider_catch_all") if include_risky else ())
    w.append(f"lower(pe.email_status) IN ({','.join('?' * len(statuses))})"); p += list(statuses)
    if tiers:
        w.append(f"c.tier IN ({','.join('?' * len(tiers))})"); p += list(tiers)
    sql = f"""SELECT pe.*, c.name AS firm, c.firm_types, c.website, c.domain, c.country AS c_country,
                     c.city, c.phone AS firm_phone, c.tier, c.score AS c_score, c.reasons, c.generic_emails
              FROM people pe JOIN companies c ON c.id = pe.company_id
              WHERE {' AND '.join(w)}
              ORDER BY c.tier, c.score DESC, pe.score DESC"""
    latest = _latest_signals(con)
    per, rows = {}, []
    for r in con.execute(sql, p):
        if title_rank(r["title"]) is None:
            continue  # analysts, assistants, unknown roles: can't buy
        if per.get(r["company_id"], 0) >= per_firm or is_suppressed(con, r["email"], r["domain"]):
            continue
        per[r["company_id"]] = per.get(r["company_id"], 0) + 1
        sig = latest.get(r["company_id"])
        rows.append({
            "tier": r["tier"], "score": r["score"], "why": r["reasons"], "full_name": r["full_name"],
            "title": r["title"], "email": r["email"], "email_status": r["email_status"],
            "firm_phone": r["firm_phone"], "linkedin": r["linkedin_url"], "firm": r["firm"],
            "firm_type": r["firm_types"], "website": r["website"], "country": r["c_country"],
            "city": r["city"], "latest_signal": f"{sig['title']}: {sig['detail']}" if sig else None,
            "signal_date": sig["happened_at"] if sig else None, "signal_link": sig["url"] if sig else None,
            "firm_emails": ", ".join(json.loads(r["generic_emails"] or "[]")),
        })
    return rows


def fresh_raises(con, days=180, region=None, firm_type=None, country=None):
    since = (date.today() - timedelta(days=days)).isoformat()
    w, p = _where(region, firm_type, country)
    w.append("s.happened_at >= ?"); p.append(since)
    sql = f"""SELECT s.*, c.name AS firm, c.tier, c.phone, c.website, c.country, c.id AS cid, c.domain
              FROM signals s JOIN companies c ON c.id = s.company_id
              WHERE s.kind LIKE 'fund_raise%' AND {' AND '.join(w)}
              ORDER BY s.happened_at DESC"""
    rows = []
    for s in con.execute(sql, p):
        if is_suppressed(con, None, s["domain"]):
            continue
        people = con.execute(
            "SELECT full_name, title, email FROM people WHERE company_id=? ORDER BY score DESC LIMIT 4", (s["cid"],)
        ).fetchall()
        rows.append({
            "filed": s["happened_at"], "fund": s["title"], "amount_usd": s["amount_usd"],
            "detail": s["detail"], "firm": s["firm"], "tier": s["tier"], "firm_phone": s["phone"],
            "website": s["website"], "country": s["country"],
            "people": "; ".join(
                (f"{x['full_name']} ({x['title'] or 'officer'})" if x["full_name"] else "")
                + (f" {x['email']}" if x["email"] else "") for x in people).strip("; "),
            "filing_link": s["url"],
        })
    return rows


def firms(con, region=None, firm_type=None, country=None, tiers=None):
    w, p = _where(region, firm_type, country)
    if tiers:
        w.append(f"c.tier IN ({','.join('?' * len(tiers))})"); p += list(tiers)
    sql = f"""SELECT c.*, (SELECT COUNT(*) FROM people x WHERE x.company_id = c.id) AS n_people
              FROM companies c {('WHERE ' + ' AND '.join(w)) if w else ''}
              ORDER BY c.tier, c.score DESC"""
    rows = []
    for c in con.execute(sql, p):
        if is_suppressed(con, None, c["domain"]):
            continue
        rows.append({
            "tier": c["tier"], "score": c["score"], "why": c["reasons"], "firm": c["name"],
            "firm_type": c["firm_types"], "website": c["website"], "phone": c["phone"],
            "firm_emails": ", ".join(json.loads(c["generic_emails"] or "[]")),
            "email_pattern": c["email_pattern"], "country": c["country"], "region": c["region"],
            "city": c["city"], "employees": c["employees"] if c["employees"] is not None else c["employees_band"],
            "aum_usd": c["aum_usd"], "filed_at": c["filed_at"], "registered_at": c["registered_at"],
            "decision_makers": c["n_people"], "linkedin": c["linkedin_url"], "sources": c["sources"],
        })
    return rows


def write(con, fmt="xlsx", region=None, firm_type=None, country=None, tiers=("A", "B"),
          include_risky=False, raise_days=180):
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    label = "-".join(x for x in (region, country, firm_type) if x) or "all"
    out = export_dir("finance")
    calls = call_list(con, region, firm_type, country, tiers, include_risky=include_risky)
    raises = fresh_raises(con, raise_days, region, firm_type, country)
    all_firms = firms(con, region, firm_type, country)
    if fmt == "csv":
        path = save_csv(out / f"call-list-{label}-{stamp}.csv", CALL_COLS, calls)
        save_csv(out / f"fresh-raises-{label}-{stamp}.csv", RAISE_COLS, raises)
        save_csv(out / f"firms-{label}-{stamp}.csv", FIRM_COLS, all_firms)
    else:
        path = save_xlsx(out / f"finance-leads-{label}-{stamp}.xlsx", [
            ("Call List", CALL_COLS, calls),
            ("Fresh Raises", RAISE_COLS, raises),
            ("Firms", FIRM_COLS, all_firms),
        ])
    return path, len(calls), len(raises), len(all_firms)
