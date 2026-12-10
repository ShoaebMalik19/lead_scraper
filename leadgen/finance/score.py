"""Finance lead scoring: freshness and buying signals first, reachability second.

Every firm gets:
  score   0-100
  tier    A (call today) / B (worth a sequence) / C (keep on file)
  reasons plain-English "why", e.g. "Raised $42.0M for Acme Fund III on 2026-10-14 (57 days ago)"

Edit the weights below to change what "a good lead" means.
"""
import json
from datetime import date

from ..core.titles import title_rank
from .presets import MAX_EMPLOYEES

TARGET_REGIONS = {"us", "middle_east", "europe_uk"}
SMALL_BANDS = {"1 to 10", "11 to 50", "1-10", "11-50", "2-10"}
SENDABLE = {"valid", "provider_valid", "found_on_site", "pattern_confirmed"}
EMAIL_POINTS = {
    "valid": 35, "provider_valid": 32, "found_on_site": 30, "pattern_confirmed": 24, "risky": 12,
    "provider_catch_all": 12, "provider_unknown": 8, "guessed": 5,
}
TIER_A, TIER_B = 70, 50


def _days_ago(iso: str | None, today: date) -> int | None:
    if not iso:
        return None
    try:
        return (today - date.fromisoformat(iso[:10])).days
    except ValueError:
        return None


def score_company(c, signals: list, best_person_status: str | None, today: date) -> tuple[int, list[str]]:
    s, why = 0, []

    # 1. Buying signals: a fund raise is the strongest reason to call.
    raises = sorted((x for x in signals if x["kind"].startswith("fund_raise")),
                    key=lambda x: x["happened_at"] or "", reverse=True)
    if raises:
        r = raises[0]
        d = _days_ago(r["happened_at"], today)
        amt = f"${r['amount_usd'] / 1e6:,.1f}M" if r["amount_usd"] else "undisclosed"
        if d is not None and d <= 90:
            s += 35
        elif d is not None and d <= 180:
            s += 25
        elif d is not None and d <= 365:
            s += 12
        if d is not None and d <= 365:
            verb = "Raising" if r["kind"] == "fund_raise" else "Updated raise"
            why.append(f"{verb} {amt} for {r['title']} ({r['happened_at']}, {d}d ago)")
        if len(raises) > 1:
            s += 5
            why.append(f"{len(raises)} fund filings")

    # 2. New firms buy outside help (they have no back office yet).
    age = _days_ago(c["registered_at"], today)
    if age is not None and age <= 730:
        s += 15
        why.append(f"New firm (registered {c['registered_at']})")

    # 3. Size: the brief is 1-50 people.
    emp, band = c["employees"], (c["employees_band"] or "").strip()
    if emp is not None:
        if emp <= MAX_EMPLOYEES:
            s += 15
            why.append(f"{emp} employees")
        else:
            s -= 40
            why.append(f"Too big ({emp} employees)")
    elif band:
        s += 15 if band in SMALL_BANDS else -40
        why.append(f"{band} employees")
    else:
        s += 5

    if c["aum_usd"] and 5e6 <= c["aum_usd"] <= 2e9:
        s += 10
        why.append(f"${c['aum_usd'] / 1e6:,.0f}M in private funds")

    # 4. Freshness: is the firm alive and is our data current?
    filed = _days_ago(c["filed_at"], today)
    if filed is not None and filed > 540:
        s -= 20
        why.append(f"No filing since {c['filed_at']}")
    if c["enriched_at"] == "unreachable":
        s -= 15
        why.append("Website down")
    elif c["domain"]:
        s += 5
    if c["mx_ok"] == 0:
        s -= 20
        why.append("Domain has no mail server")
    if c["region"] in TARGET_REGIONS:
        s += 5

    # 5. Can we reach a decision-maker?
    if best_person_status in SENDABLE:
        s += 15
        why.append("Decision-maker email confirmed")
    elif json.loads(c["generic_emails"] or "[]"):
        s += 5
    return max(0, min(100, s)), why


def score_person(p, company_score: int) -> int:
    rank = title_rank(p["title"])
    s = (40 - rank * 2) if rank is not None else 0
    s += EMAIL_POINTS.get((p["email_status"] or "").lower(), 0)
    s += 5 if p["linkedin_url"] else 0
    s += round(company_score * 0.4)
    return max(0, min(100, s))


def run(con, today: date | None = None) -> dict:
    today = today or date.today()
    signals: dict[int, list] = {}
    for r in con.execute("SELECT * FROM signals"):
        signals.setdefault(r["company_id"], []).append(r)
    best_status: dict[int, str] = {}
    order = list(EMAIL_POINTS)
    for p in con.execute("SELECT company_id, title, email_status FROM people WHERE email IS NOT NULL"):
        st = (p["email_status"] or "").lower()
        if title_rank(p["title"]) is None and st not in SENDABLE:
            continue
        cur = best_status.get(p["company_id"])
        if st in order and (cur is None or order.index(st) < order.index(cur)):
            best_status[p["company_id"]] = st

    tiers = {"A": 0, "B": 0, "C": 0}
    comp_scores = {}
    updates = []
    for c in con.execute("SELECT * FROM companies"):
        sc, why = score_company(c, signals.get(c["id"], []), best_status.get(c["id"]), today)
        tier = "A" if sc >= TIER_A else "B" if sc >= TIER_B else "C"
        tiers[tier] += 1
        comp_scores[c["id"]] = sc
        updates.append((sc, tier, "; ".join(why), c["id"]))
    con.executemany("UPDATE companies SET score=?, tier=?, reasons=? WHERE id=?", updates)
    con.executemany(
        "UPDATE people SET score=? WHERE id=?",
        [(score_person(p, comp_scores.get(p["company_id"], 0)), p["id"])
         for p in con.execute("SELECT id, company_id, title, email_status, linkedin_url FROM people")],
    )
    con.commit()
    return tiers
