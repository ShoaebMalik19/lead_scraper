"""SEC Form ADV firm roster: every SEC-registered adviser and exempt reporting adviser (ERA).

Free, official and updated monthly. Item 7.B flags whether a firm manages venture capital
and/or private equity funds, which separates VC from PE (LinkedIn can't).
Includes non-US firms that advise US investors (UK, Israel, UAE, Europe...).

Page: https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers
"""
import csv
import io
import re
import zipfile

from ...core import db
from ...core.config import CACHE_DIR, SEC_USER_AGENT
from ..presets import MAX_EMPLOYEES, region_of
from ...core.util import client, first_website, request_with_retry

LIST_URL = (
    "https://www.sec.gov/data-research/sec-markets-data/"
    "information-about-registered-investment-advisers-exempt-reporting-advisers"
)
BASE = "https://www.sec.gov"


def _latest_files(c) -> dict[str, str]:
    """Return {'exempt': url, 'registered': url} for the newest month on the SEC page."""
    html = request_with_retry(c, "GET", LIST_URL).text
    links = set(re.findall(r'href="([^"]+/ia(\d{8}|\d{6})[^"/]*\.zip)"', html))
    best: dict[str, tuple[tuple, str]] = {}
    for href, digits in links:
        if "/node/" in href:
            continue
        # Names look like ia120126.zip (MMDDYY) or ia11022026-exempt.zip (MMDDYYYY).
        mm, dd, yy = digits[:2], digits[2:4], digits[4:]
        year = int(yy) + 2000 if len(yy) == 2 else int(yy)
        key = (year, int(mm), int(dd))
        # Only look at the file name: the folder name itself contains "exempt".
        kind = "exempt" if "exempt" in href.rsplit("/", 1)[-1].lower() else "registered"
        if kind not in best or key > best[kind][0]:
            best[kind] = (key, BASE + href if href.startswith("/") else href)
    found = {k: v[1] for k, v in best.items()}
    if not found:
        raise RuntimeError("No Form ADV zip links found on the SEC page; the layout may have changed.")
    return found


def _download(c, url: str) -> bytes:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / url.rsplit("/", 1)[-1]
    if path.exists() and path.stat().st_size > 0:
        return path.read_bytes()
    r = request_with_retry(c, "GET", url, timeout=180)
    r.raise_for_status()
    path.write_bytes(r.content)
    return r.content


def _rows(zip_bytes: bytes):
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
    raw = z.read(name)
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    yield from csv.DictReader(io.StringIO(text))


def _num(v: str | None) -> float | None:
    v = (v or "").replace(",", "").strip()
    try:
        return float(v) if v else None
    except ValueError:
        return None


def _int(v: str | None) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _iso(v: str | None) -> str | None:
    """'05/28/2026' -> '2026-05-28'"""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", (v or "").strip())
    return f"{m[3]}-{m[1]}-{m[2]}" if m else None


def _phone(v: str | None) -> str | None:
    digits = re.sub(r"\D", "", v or "")
    return digits or None


def parse_row(row: dict, kind: str) -> tuple[str, dict] | None:
    types = []
    if row.get("Any VC Funds") == "Y":
        types.append("venture_capital")
    if row.get("Any PE Funds") == "Y":
        types.append("private_equity")
    if not types:
        return None

    country = (row.get("Main Office Country") or "").strip()
    if not country and (row.get("Main Office State") or "").strip():
        country = "United States"
    employees = _int(row.get("5A")) if kind == "registered" else None
    addr = ", ".join(
        p.strip() for p in (
            row.get("Main Office Street Address 1"), row.get("Main Office Street Address 2"),
            row.get("Main Office Postal Code"),
        ) if p and p.strip()
    )
    aum = _num(row.get("Total Gross Assets of Private Funds")) or _num(row.get("5F(2)(c)"))
    website = first_website(row.get("Website Address"))
    data = {
        "name": (row.get("Primary Business Name") or row.get("Legal Name") or "").strip().title(),
        "website": website,
        "domain": website,
        "firm_types": types,
        "industry": "Venture Capital & Private Equity",
        "country": country or None,
        "region": region_of(country) if country else "unknown",
        "city": (row.get("Main Office City") or "").strip().title() or None,
        "state": (row.get("Main Office State") or "").strip() or None,
        "address": addr or None,
        "phone": _phone(row.get("Main Office Telephone Number")),
        "employees": employees,
        "filed_at": _iso(row.get("Latest ADV Filing Date")),
        "registered_at": _iso(row.get("SEC Status Effective Date")),
        "aum_usd": aum,
        "description": f"SEC {('registered adviser' if kind == 'registered' else 'exempt reporting adviser')}; "
                       f"{_int(row.get('Count of Private Funds - 7B(1)')) or 0} private funds",
    }
    return row.get("Organization CRD#", "").strip(), data


def run(con, countries: list[str] | None = None, firm_type: str | None = None,
        max_employees: int | None = MAX_EMPLOYEES, include_unknown_size: bool = True) -> int:
    """Import VC/PE advisers. Filters: country list, firm_type ('venture_capital'/'private_equity'),
    max employees (registered advisers report headcount; ERAs don't, so they're kept as unknown)."""
    run_id = db.start_run(con, "sec_adv", {"countries": countries, "firm_type": firm_type})
    want = {c.lower() for c in countries} if countries else None
    n = 0
    with client(headers={"User-Agent": SEC_USER_AGENT}, timeout=60) as c:
        files = _latest_files(c)
        for kind, url in files.items():
            print(f"  SEC {kind}: {url.rsplit('/', 1)[-1]}")
            for row in _rows(_download(c, url)):
                parsed = parse_row(row, kind)
                if not parsed:
                    continue
                crd, data = parsed
                if firm_type and firm_type not in data["firm_types"]:
                    continue
                if want and (data["country"] or "").lower() not in want:
                    continue
                emp = data["employees"]
                if max_employees is not None:
                    if emp is None and not include_unknown_size:
                        continue
                    if emp is not None and emp > max_employees:
                        continue
                db.upsert_company(con, "sec_adv", crd, data)
                n += 1
    con.commit()
    db.finish_run(con, run_id, companies=n)
    return n
