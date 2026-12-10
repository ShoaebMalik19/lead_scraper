"""SEC Form D: funds that are raising money RIGHT NOW (the freshest buying signal there is).

A fund files Form D within 15 days of its first sale and amends it each year, so a
filing in the last few months means the managers are actively raising or deploying.
Each filing names the fund's executive officers/directors (with titles), the amount
raised, and the issuer's phone and address.

We link each fund to its management firm (from SEC Form ADV) by phone number first,
then by name, and record a `fund_raise` signal plus the named people.

Data: https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets (quarterly)
"""
import csv
import io
import re
import zipfile
from collections import defaultdict
from datetime import datetime

from ...core import db
from ...core.config import CACHE_DIR, SEC_USER_AGENT
from ...core.util import client, request_with_retry, split_name
from ..presets import region_of

LIST_URL = "https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets"
US_STATES = set(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
    "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR".split()
)
# EDGAR country descriptions -> names used everywhere else
COUNTRY_FIX = {"Korea, Republic Of": "South Korea", "Hong Kong": "Hong Kong", "Uae": "United Arab Emirates"}
FUND_TYPES = {"Venture Capital Fund": "venture_capital", "Private Equity Fund": "private_equity"}
PERSON_ROLES = {"Executive Officer", "Director", "Promoter"}
# Words stripped from a fund's name to get its manager's name: "Acme Ventures Fund III, L.P." -> "acme ventures"
FUND_WORDS = re.compile(
    r"\b(fund|funds|feeder|parallel|offshore|onshore|co-?invest(ment)?|opportunit(y|ies)|series|"
    r"l\.?p\.?|llc|ltd|limited|inc|sca|scsp|sicav|holdings|aggregator|blocker|master|"
    r"[ivx]+|\d+|a|b|c|the|and|&)\b", re.I)


def _quarter_files(c, quarters: int) -> list[str]:
    html = request_with_retry(c, "GET", LIST_URL).text
    links = sorted(set(re.findall(r'href="([^"]+/(\d{4})q(\d)_d\.zip)"', html)),
                   key=lambda x: (int(x[1]), int(x[2])), reverse=True)
    return ["https://www.sec.gov" + h if h.startswith("/") else h for h, _, _ in links[:quarters]]


def _load(c, url: str) -> zipfile.ZipFile:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / url.rsplit("/", 1)[-1]
    if not path.exists() or path.stat().st_size == 0:
        r = request_with_retry(c, "GET", url, timeout=300)
        r.raise_for_status()
        path.write_bytes(r.content)
    return zipfile.ZipFile(path)


def _tsv(z: zipfile.ZipFile, table: str) -> list[dict]:
    name = next(n for n in z.namelist() if n.upper().endswith(f"/{table}.TSV") or n.upper() == f"{table}.TSV")
    text = z.read(name).decode("utf-8", "replace")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def _date(v: str) -> str | None:
    try:
        return datetime.strptime(v.strip(), "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def _money(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def phone_key(v: str | None) -> str | None:
    d = re.sub(r"\D", "", v or "")
    return d[-10:] if len(d) >= 10 else None


def manager_key(name: str) -> str:
    return re.sub(r"\s+", " ", FUND_WORDS.sub(" ", re.sub(r"[,.()]", " ", name.lower()))).strip()


# Single-deal SPVs on platforms (AngelList, Sydecar, Assure...) and feeder/access vehicles from
# wealth platforms: not a firm raising its own fund, so they're noise for outreach.
SPV_RE = re.compile(
    r"\ba series of\b|\bseries [a-z0-9-]+ of\b|\bspv\b|\bco-?invest|\baccess fund\b|\bfeeder\b|"
    r"\bsidecar\b|\baggregator\b|\bblocker\b|\bparallel\b|\b(icapital|cais|moonfare|equityzen|"
    r"equitybee|forge|alumni ventures|augment)\b", re.I)


def _fund_rows(z) -> list[dict]:
    subs = {r["ACCESSIONNUMBER"]: r for r in _tsv(z, "FORMDSUBMISSION")}
    issuers = {}
    for r in _tsv(z, "ISSUERS"):
        if r.get("IS_PRIMARYISSUER_FLAG") == "YES":
            issuers[r["ACCESSIONNUMBER"]] = r
    people = defaultdict(list)
    for r in _tsv(z, "RELATEDPERSONS"):
        people[r["ACCESSIONNUMBER"]].append(r)
    out = []
    for o in _tsv(z, "OFFERING"):
        ftype = FUND_TYPES.get(o.get("INVESTMENTFUNDTYPE", ""))
        acc = o["ACCESSIONNUMBER"]
        if not ftype or acc not in issuers or acc not in subs:
            continue
        if SPV_RE.search(issuers[acc].get("ENTITYNAME", "")):
            continue
        out.append({"acc": acc, "type": ftype, "offering": o, "issuer": issuers[acc],
                    "sub": subs[acc], "people": people.get(acc, [])})
    return out


def run(con, quarters: int = 2, countries: list[str] | None = None, firm_type: str | None = None,
        create_unmatched: bool = True) -> dict:
    """Import VC/PE fund raises from the last `quarters` quarters (2 = about 6 months)."""
    run_id = db.start_run(con, "sec_formd", {"quarters": quarters})
    want = {c.lower() for c in countries} if countries else None

    by_phone, by_name = {}, {}
    for r in con.execute("SELECT id, name, phone FROM companies"):
        if (k := phone_key(r["phone"])):
            by_phone.setdefault(k, r["id"])
        if r["name"]:
            by_name.setdefault(manager_key(r["name"]), r["id"])

    stats = {"funds": 0, "matched_firms": 0, "new_firms": 0, "people": 0, "signals": 0}
    with client(headers={"User-Agent": SEC_USER_AGENT}, timeout=120) as c:
        files = _quarter_files(c, quarters)
        loaded = [(url, _fund_rows(_load(c, url))) for url in files]
    # A phone used by many unrelated managers is a fund administrator's switchboard: don't link on it.
    managers_per_phone = defaultdict(set)
    for _, rows in loaded:
        for f in rows:
            if (k := phone_key(f["issuer"].get("ISSUERPHONENUMBER"))):
                managers_per_phone[k].add(manager_key(f["issuer"]["ENTITYNAME"]))
    shared = {k for k, v in managers_per_phone.items() if len(v) > 4}
    for k in shared:
        by_phone.pop(k, None)
    if True:
        for url, rows in loaded:
            print(f"  Form D {url.rsplit('/', 1)[-1]}: {len(rows)} VC/PE fund filings (SPVs excluded)")
            for f in rows:
                if firm_type and f["type"] != firm_type:
                    continue
                iss, off, sub = f["issuer"], f["offering"], f["sub"]
                code = (iss.get("STATEORCOUNTRY") or "").strip().upper()
                country = "United States" if code in US_STATES else \
                    (iss.get("STATEORCOUNTRYDESCRIPTION") or "").strip().title() or None
                country = COUNTRY_FIX.get(country, country)
                if want and country.lower() not in want:
                    continue
                fund_name = iss["ENTITYNAME"].strip()
                filed = _date(sub["FILING_DATE"])
                stats["funds"] += 1

                cid = by_phone.get(phone_key(iss.get("ISSUERPHONENUMBER")) or "") \
                    or by_name.get(manager_key(fund_name))
                if cid:
                    stats["matched_firms"] += 1
                elif create_unmatched:
                    mgr = clean_manager_name(fund_name)
                    cid = db.upsert_company(con, "sec_formd", f"{mgr}|{phone_key(iss.get('ISSUERPHONENUMBER'))}", {
                        "name": mgr,
                        "firm_types": [f["type"]],
                        "industry": "Venture Capital & Private Equity",
                        "country": country or None,
                        "region": region_of(country) if country else "unknown",
                        "city": (iss.get("CITY") or "").title() or None,
                        "state": iss.get("STATEORCOUNTRY") if country == "United States" else None,
                        "address": ", ".join(x for x in (iss.get("STREET1"), iss.get("ZIPCODE")) if x) or None,
                        "phone": re.sub(r"\D", "", iss.get("ISSUERPHONENUMBER") or "") or None,
                        "description": f"Manager of {fund_name} (from Form D; not matched to an SEC adviser)",
                    })
                    if (k := phone_key(iss.get("ISSUERPHONENUMBER"))) and k not in shared:
                        by_phone[k] = cid
                    by_name[manager_key(fund_name)] = cid
                    stats["new_firms"] += 1
                else:
                    continue

                sold, total = _money(off.get("TOTALAMOUNTSOLD")), _money(off.get("TOTALOFFERINGAMOUNT"))
                investors = off.get("TOTALNUMBERALREADYINVESTED") or "?"
                is_new = sub.get("SUBMISSIONTYPE") == "D"
                detail = (f"{'New raise' if is_new else 'Raise update'}: "
                          f"${(sold or 0) / 1e6:,.1f}M sold"
                          + (f" of ${total / 1e6:,.1f}M target" if total else " (open-ended)")
                          + f", {investors} investors")
                cik = iss.get("CIK", "").lstrip("0")
                url_f = f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['acc'].replace('-', '')}/" if cik else ""
                kind = "fund_raise" if is_new else "fund_raise_update"
                if db.add_signal(con, cid, kind, filed, fund_name, sold, detail, url_f, "sec_formd"):
                    stats["signals"] += 1
                con.execute("UPDATE companies SET filed_at=MAX(COALESCE(filed_at,''), ?) WHERE id=?", (filed, cid))

                for p in f["people"]:
                    roles = {p.get("RELATIONSHIP_1"), p.get("RELATIONSHIP_2"), p.get("RELATIONSHIP_3")}
                    if not roles & PERSON_ROLES or not _real_person(p.get("FIRSTNAME"), p.get("LASTNAME")):
                        continue  # entities (the GP LLC) and placeholders like "N/A"
                    first = p["FIRSTNAME"].strip().title()
                    last = p["LASTNAME"].strip().title()
                    title = (p.get("RELATIONSHIPCLARIFICATION") or "").strip()
                    title = title.title() if title.isupper() else title
                    if not title or len(title) > 80:
                        title = "Executive Officer" if "Executive Officer" in roles else sorted(roles - {None, ""})[0]
                    db.upsert_person(con, "sec_formd", {
                        "company_id": cid, "full_name": f"{first} {last}", "first_name": first,
                        "last_name": split_name(f"{first} {last}")[1] or last, "title": title[:120],
                        "country": country or None,
                    })
                    stats["people"] += 1
            con.commit()
    db.finish_run(con, run_id, companies=stats["matched_firms"] + stats["new_firms"], people=stats["people"])
    return stats


ENTITY_WORDS = re.compile(r"\b(llc|l\.?p\.?|gp|inc|ltd|limited|fund|partners|capital|holdings|trust|corp|company|management)\b", re.I)


def _real_person(first: str | None, last: str | None) -> bool:
    f, l = (first or "").strip(), (last or "").strip()
    if not f or not l or f.lower().strip(".*") in {"n/a", "na", "none", "", "-"} or l.lower() in {"n/a", "none"}:
        return False
    if not re.fullmatch(r"[A-Za-z][A-Za-z'\-. ]*", f) or not re.search(r"[A-Za-z]{2}", l):
        return False
    return not ENTITY_WORDS.search(f"{f} {l}")


def clean_manager_name(fund_name: str) -> str:
    """'Litquidity Ventures Fund LLC - Series 3' -> 'Litquidity Ventures'."""
    base = re.split(r"\s+-\s+|,|\(", fund_name)[0]
    words = [w for w in base.split() if not FUND_WORDS.fullmatch(w.strip(".,"))]
    name = " ".join(words).strip(" -,.") or fund_name
    return name if not name.isupper() else name.title()
