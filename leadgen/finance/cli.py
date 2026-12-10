"""`python -m leadgen finance <command>`: works only on data/finance.db."""
import argparse
import sys

from ..core.enrich import email_finder, website
from . import export, score
from .presets import INDUSTRIES, REGIONS

TYPE_ALIASES = {"vc": "venture_capital", "pe": "private_equity", "ib": "investment_banking"}


def _type(v):
    v = TYPE_ALIASES.get(v, v)
    if v not in INDUSTRIES:
        raise argparse.ArgumentTypeError("use vc, pe or ib")
    return v


def _countries(a):
    if getattr(a, "country", None):
        return a.country
    if getattr(a, "region", None):
        return REGIONS[a.region]
    return None


def cmd_sec(con, a):
    from .sources import sec_adv
    n = sec_adv.run(con, countries=_countries(a), firm_type=a.type, max_employees=a.max_employees,
                    include_unknown_size=not a.known_size_only)
    print(f"SEC Form ADV: {n} VC/PE firms imported or updated.")


def cmd_formd(con, a):
    from .sources import sec_formd
    s = sec_formd.run(con, quarters=a.quarters, countries=_countries(a), firm_type=a.type)
    print(f"Form D: {s['funds']} fund filings | {s['matched_firms']} linked to known firms | "
          f"{s['new_firms']} new firms | {s['people']} named officers | {s['signals']} new signals")


def cmd_gl_count(con, a):
    from .sources import getleads
    types = [a.type] if a.type else list(INDUSTRIES)
    regions = [a.region] if a.region else list(REGIONS)
    print(f"{'industry':20} {'country':26} {'firms':>7} {'people w/ email':>16}")
    for t in types:
        for r in regions:
            countries = a.country or REGIONS[r]
            groups = [[c] for c in countries] if a.per_country else [countries]
            for g in groups:
                res = getleads.count(t, g)
                label = g[0] if len(g) == 1 else f"{r} ({len(g)} countries)"
                print(f"{t:20} {label:26} {res['companies'] or 0:>7} {res['contacts_with_email'] or 0:>16}")
            if a.country:
                break


def cmd_getleads(con, a):
    from .sources import getleads
    if not a.type:
        sys.exit("--type is required (vc, pe or ib)")
    countries = _countries(a) or sys.exit("give --region or --country")
    budget = a.max_rows
    for g in ([[c] for c in countries] if a.per_country else [countries]):
        if budget <= 0:
            break
        print(f"  {a.type} / {', '.join(g)} (budget left {budget})")
        if a.firms_only:
            budget -= getleads.run_companies(con, a.type, g, max_rows=budget)
        else:
            comps, people = getleads.run_contacts(con, a.type, g, max_rows=budget,
                                                  max_per_company=a.per_company, verified_only=a.verified)
            budget -= people
            print(f"    -> {people} contacts at {comps} firms")


def cmd_ch(con, a):
    from .sources import companies_house
    c, p = companies_house.run(con, a.type or "venture_capital", max_companies=a.max,
                               with_officers=not a.no_officers, incorporated_from=a.since)
    print(f"Companies House: {c} firms, {p} directors.")


def cmd_enrich(con, a):
    score.run(con)  # crawl the best leads first
    where, params = [], []
    if a.region:
        where.append("AND region = ?"); params.append(a.region)
    if a.tier:
        where.append(f"AND tier IN ({','.join('?' * len(a.tier))})"); params += a.tier
    s = website.run(con, limit=a.limit, workers=a.workers, where=" ".join(where), params=tuple(params),
                    recrawl_days=a.recrawl_days)
    print(f"Websites: {s['reachable']}/{s['sites']} reachable, {s['people']} team members, {s['emails']} emails.")


def cmd_domains(con, a):
    from ..core.enrich import domains
    score.run(con)
    where, params = "", ()
    if a.tier:
        where = f"AND tier IN ({','.join('?' * len(a.tier))})"
        params = tuple(a.tier)
    s = domains.run(con, limit=a.limit, where=where, params=params)
    print(f"Websites found for {s['found']} of {s['firms']} firms.")


def cmd_emails(con, a):
    print(f"Email finder: {email_finder.run(con, limit=a.limit)}")


def cmd_score(con, a):
    print(f"Tiers: {score.run(con)}")


def cmd_export(con, a):
    score.run(con)
    path, n_calls, n_raises, n_firms = export.write(
        con, fmt=a.format, region=a.region, firm_type=a.type, country=a.country[0] if a.country else None,
        tiers=tuple(a.tier) if a.tier else ("A", "B"), include_risky=a.include_risky, raise_days=a.raise_days)
    print(f"Call list: {n_calls} decision-makers | Fresh raises: {n_raises} | Firms: {n_firms}\n-> {path}")


def cmd_refresh(con, a):
    """The whole pipeline in one go: newest filings -> crawl best firms -> emails -> score -> export."""
    print("[1/6] SEC Form ADV (who exists, size, AUM)")
    cmd_sec(con, argparse.Namespace(region=a.region, country=None, type=a.type, max_employees=50, known_size_only=False))
    print("[2/6] SEC Form D (who is raising right now)")
    cmd_formd(con, argparse.Namespace(region=a.region, country=None, type=a.type, quarters=a.quarters))
    from ..core.config import env
    if env("BRAVE_API_KEY"):
        print("[2b] Find websites for top firms known only by name")
        cmd_domains(con, argparse.Namespace(limit=min(a.crawl, 300), tier=["A", "B"]))
    print("[3/6] Crawl the highest-scoring firms' websites")
    cmd_enrich(con, argparse.Namespace(region=a.region, tier=["A", "B"], limit=a.crawl, workers=12, recrawl_days=60))
    print("[4/6] Emails for named decision-makers")
    cmd_emails(con, argparse.Namespace(limit=5000))
    print("[5/6] Score")
    cmd_score(con, a)
    print("[6/6] Export")
    cmd_export(con, argparse.Namespace(format="xlsx", region=a.region, type=a.type, country=None,
                                       tier=None, include_risky=False, raise_days=180))


def cmd_suppress(con, a):
    from ..core.db import now
    for v in a.values:
        con.execute("INSERT OR REPLACE INTO suppression VALUES (?,?,?)", (v.lower(), a.reason, now()))
    con.commit()
    print(f"Suppressed {len(a.values)} value(s). They'll never be exported.")


def cmd_stats(con, a):
    q = lambda sql, *p: con.execute(sql, p).fetchall()  # noqa: E731
    print("Firms by region (tier A / B / C):")
    for r in q("""SELECT COALESCE(region,'?') r, COUNT(*) n, SUM(tier='A') a, SUM(tier='B') b, SUM(tier='C') c,
                  SUM(domain IS NOT NULL) web FROM companies GROUP BY 1 ORDER BY 2 DESC"""):
        print(f"  {r['r']:12} {r['n']:>6} firms | A {r['a'] or 0:>5}  B {r['b'] or 0:>5}  C {r['c'] or 0:>5} | {r['web']:>5} with website")
    print("Signals:")
    for r in q("SELECT kind, COUNT(*) n, MAX(happened_at) latest FROM signals GROUP BY 1"):
        print(f"  {r['kind']:20} {r['n']:>6} (latest {r['latest']})")
    print("People by email status:")
    for r in q("""SELECT COALESCE(email_status, CASE WHEN email IS NULL THEN 'no email' END, 'unknown') s,
                  COUNT(*) n FROM people GROUP BY 1 ORDER BY 2 DESC"""):
        print(f"  {r['s']:20} {r['n']}")


def register(sub):
    """Attach finance commands to an argparse subparsers object."""
    def geo(sp):
        sp.add_argument("--region", choices=list(REGIONS))
        sp.add_argument("--country", nargs="+", help='e.g. --country "United Arab Emirates" Qatar')
        sp.add_argument("--type", type=_type, help="vc, pe or ib")

    s = sub.add_parser("refresh", help="Run everything: filings -> crawl -> emails -> score -> export")
    s.add_argument("--region", choices=list(REGIONS))
    s.add_argument("--type", type=_type)
    s.add_argument("--quarters", type=int, default=2, help="Form D quarters to load (2 = ~6 months)")
    s.add_argument("--crawl", type=int, default=400, help="max firm websites to crawl this run")
    s.set_defaults(fn=cmd_refresh)

    s = sub.add_parser("sec", help="SEC Form ADV: every VC/PE adviser (free, monthly)")
    geo(s)
    s.add_argument("--max-employees", type=int, default=50)
    s.add_argument("--known-size-only", action="store_true")
    s.set_defaults(fn=cmd_sec)

    s = sub.add_parser("formd", help="SEC Form D: funds raising money now + their officers (free)")
    geo(s)
    s.add_argument("--quarters", type=int, default=2)
    s.set_defaults(fn=cmd_formd)

    s = sub.add_parser("getleads-count", help="Free counts for the brief's filters")
    geo(s)
    s.add_argument("--per-country", action="store_true")
    s.set_defaults(fn=cmd_gl_count)

    s = sub.add_parser("getleads", help="Decision-makers with work emails (costs credits)")
    geo(s)
    s.add_argument("--max-rows", type=int, default=100, help="credit budget for this run")
    s.add_argument("--per-company", type=int, default=3)
    s.add_argument("--per-country", action="store_true")
    s.add_argument("--verified", action="store_true", help="only VALID emails")
    s.add_argument("--firms-only", action="store_true")
    s.set_defaults(fn=cmd_getleads)

    s = sub.add_parser("ch", help="UK Companies House firms + directors (free key)")
    s.add_argument("--type", type=_type)
    s.add_argument("--max", type=int, default=500)
    s.add_argument("--since", help="incorporated from YYYY-MM-DD")
    s.add_argument("--no-officers", action="store_true")
    s.set_defaults(fn=cmd_ch)

    s = sub.add_parser("enrich", help="Crawl firm websites (best-scored first) for team + emails")
    s.add_argument("--limit", type=int, default=200)
    s.add_argument("--workers", type=int, default=8)
    s.add_argument("--region", choices=list(REGIONS))
    s.add_argument("--tier", nargs="+", choices=["A", "B", "C"])
    s.add_argument("--recrawl-days", type=int, default=60, help="re-crawl sites older than this")
    s.set_defaults(fn=cmd_enrich)

    s = sub.add_parser("find-domains", help="Find websites for firms known only by name (Brave API key)")
    s.add_argument("--limit", type=int, default=100)
    s.add_argument("--tier", nargs="+", choices=["A", "B", "C"], default=["A", "B"])
    s.set_defaults(fn=cmd_domains)

    s = sub.add_parser("find-emails", help="Guess/verify emails for named decision-makers")
    s.add_argument("--limit", type=int, default=500)
    s.set_defaults(fn=cmd_emails)

    s = sub.add_parser("score", help="Recompute scores, tiers and reasons")
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("export", help="Excel/CSV: Call List, Fresh Raises, Firms")
    geo(s)
    s.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    s.add_argument("--tier", nargs="+", choices=["A", "B", "C"], help="default A B")
    s.add_argument("--include-risky", action="store_true", help="add catch-all/risky emails")
    s.add_argument("--raise-days", type=int, default=180)
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("suppress", help="Never export these emails/domains again")
    s.add_argument("values", nargs="+")
    s.add_argument("--reason", default="unsubscribed")
    s.set_defaults(fn=cmd_suppress)

    s = sub.add_parser("stats", help="What's in the finance database")
    s.set_defaults(fn=cmd_stats)
