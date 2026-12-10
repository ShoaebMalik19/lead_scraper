"""Crawl each firm's own website (home + team/about/contact pages) for:
- emails (generic like info@/deals@ and personal ones),
- team members (name + title) from team pages,
- the firm's email pattern (first.last@, flast@...), learned from personal emails,
- LinkedIn company URL.

Polite: obeys robots.txt, max ~6 pages per site, one site per worker.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .. import db
from ..config import BROWSER_UA
from ..titles import DECISION_MAKER_TITLES
from ..util import split_name
from .patterns import detect_pattern

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
OBFUSCATED_RE = re.compile(
    r"([a-zA-Z0-9._%+-]+)\s*[\[\(\{]\s*at\s*[\]\)\}]\s*([a-zA-Z0-9-]+(?:\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*[a-zA-Z0-9-]+)+)",
    re.I,
)
PAGE_HINTS = ("team", "people", "about", "contact", "leadership", "partners", "who-we-are", "our-firm", "staff")
GENERIC_LOCALS = {
    "info", "contact", "hello", "office", "admin", "enquiries", "inquiries", "deals", "ir",
    "investors", "investor", "invest", "team", "general", "mail", "support", "press", "media",
    "careers", "jobs", "hr", "compliance", "operations", "ops", "submissions", "pitch",
    "dealflow", "proposals", "partners", "london", "dubai", "newyork", "privacy", "legal", "webmaster",
}
JUNK_EMAIL = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js)$|example\.|sentry|wixpress|@2x", re.I)
TITLE_WORDS = [t.lower() for t in DECISION_MAKER_TITLES] + [
    "associate", "analyst", "vice president", "venture partner", "operating partner", "advisor",
    "chairman", "chief", "officer", "head", "investment", "counsel", "controller", "vp",
]
NAME_RE = re.compile(r"^[A-Z][a-zA-Z'\-\.]+(?:\s+[A-Z][a-zA-Z'\-\.]+){1,3}$")
NOT_NAME_WORDS = {
    "our", "the", "team", "about", "contact", "investment", "partners", "capital", "management",
    "portfolio", "news", "read", "more", "view", "privacy", "policy", "learn", "fund", "funds",
    "venture", "ventures", "private", "equity", "advisory", "group", "holdings", "llc", "ltd",
    "inc", "limited", "lp", "home", "menu", "login", "careers", "investor", "strategy", "approach",
    "insights", "follow", "linkedin", "email", "back", "all", "rights", "reserved", "street",
    "avenue", "road", "suite", "floor", "new", "york", "london", "san", "francisco", "dubai",
    "circle", "case", "study", "studies", "manager", "ceo", "cto", "cfo", "coo", "director",
    "officer", "partner", "founder", "analyst", "associate", "board", "advisory", "committee",
    "member", "members", "office", "services", "solutions", "technologies", "industries",
    "center", "centre", "foundation", "university", "bank", "global", "international",
    "apply", "filters", "filter", "future", "market", "markets", "leaders", "meet", "growth",
    "search", "subscribe", "cookie", "cookies", "terms", "sector", "sectors", "companies",
    "targeted", "target", "ebitda", "revenue", "vice", "president", "see", "profile", "company",
    "range", "size", "acquires", "acquired", "portfolio", "overview", "chief", "head", "senior",
    "executive", "chairman", "principal", "contact", "us", "info", "click", "here", "download",
    "leadership", "perspective", "wealth", "strategies", "strategy", "bespoke", "crafting", "values",
    "mission", "vision", "philosophy", "process", "track", "record", "featured", "latest", "welcome",
}
ORG_SUFFIX_RE = re.compile(
    r"\b(partners|capital|ventures|group|holdings|inc|llc|ltd|limited|bank|fund|funds|"
    r"management|advisors|advisers|associates|corp|corporation|plc|gmbh|ag|sa|lp|llp|"
    r"biosciences|technologies|labs|systems)\b\.?$", re.I)
# Titles that describe a role somewhere else (portfolio founders, board members, alumni).
OUTSIDE_ROLE_RE = re.compile(r"\b(former|formerly|ex-|previously|board member|independent director)\b|\bat\b", re.I)


HEADING_SUFFIX = re.compile(r"(ly|ing|ive|ies|tion|tions|ment|ness|ship|ity|ism|ure|ous|ful|ics)$")


def _is_name(s: str) -> bool:
    if not (4 <= len(s) <= 40) or not NAME_RE.match(s) or s.endswith("."):
        return False
    words = s.lower().replace(".", "").split()
    if any(w in NOT_NAME_WORDS for w in words):
        return False
    # Headings ("Crafting Bespoke Wealth Strategies") are full of -ing/-ive/-ies words; names rarely are.
    return sum(1 for w in words if len(w) > 4 and HEADING_SUFFIX.search(w)) < 2


def _is_title(s: str) -> bool:
    t = s.lower()
    if len(s) > 70 or " is " in t or s.endswith("."):
        return False  # a bio sentence, not a title
    return any(w in t for w in TITLE_WORDS)


def _firm_tokens(name: str | None, domain: str | None) -> set[str]:
    stop = {"llc", "lp", "ltd", "limited", "inc", "management", "partners", "capital", "fund", "the", "and", "co"}
    toks = set(re.findall(r"[a-z0-9]{3,}", (name or "").lower())) | set(re.findall(r"[a-z0-9]{3,}", (domain or "").split(".")[0]))
    return toks - stop


def is_own_staff(title: str, firm_tokens: set[str]) -> bool:
    """Keep 'Partner' or 'Managing Partner, Viola Ventures'; drop 'CBO, Codiak BioSciences' and 'Former CEO of X'."""
    if OUTSIDE_ROLE_RE.search(title):
        return False
    # "CEO of Payoneer" is someone else's company; "Head of Investor Relations" is fine.
    if re.search(r"\b(ceo|cto|cfo|coo|founder|president|chairman|chairwoman)\s+(of|at)\s+[A-Z]", title, re.I) \
            and not any(t in title.lower() for t in firm_tokens):
        return False
    if re.match(r"(meet|our|the)\b", title, re.I) or title.lower().strip() in {"advisory board", "board"}:
        return False
    for sep in (",", "|", " - ", " – "):
        if sep in title:
            org = title.split(sep, 1)[1].strip()
            if not org or any(t in org.lower() for t in firm_tokens):
                continue
            # 'Partner, Head of IR' is a second role; 'Senior Advisor, Berkshire Partners' is another firm.
            if ORG_SUFFIX_RE.search(org) or not _is_title(org):
                return False
    return True


def extract_team(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """Find 'Name' followed closely by 'Title' in the page's text flow."""
    strings = [s.strip() for s in soup.stripped_strings if s.strip()]
    found, seen = [], set()
    for i, s in enumerate(strings):
        if not _is_name(s) or s in seen:
            continue
        for nxt in strings[i + 1:i + 3]:
            if _is_title(nxt) and not _is_name(nxt):
                found.append((s, nxt))
                seen.add(s)
                break
    return found[:60]


def extract_emails(html: str, soup: BeautifulSoup) -> set[str]:
    emails = set()
    for a in soup.select('a[href^="mailto:"]'):
        addr = a["href"][7:].split("?")[0].strip()
        if EMAIL_RE.fullmatch(addr):
            emails.add(addr.lower())
    text = soup.get_text(" ")
    emails.update(m.lower() for m in EMAIL_RE.findall(text))
    for user, dom in OBFUSCATED_RE.findall(text):
        dom = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", dom, flags=re.I)
        emails.add(f"{user}@{dom}".lower())
    # Cloudflare email protection
    for enc in re.findall(r'data-cfemail="([0-9a-f]+)"', html):
        try:
            key = int(enc[:2], 16)
            emails.add("".join(chr(int(enc[i:i + 2], 16) ^ key) for i in range(2, len(enc), 2)).lower())
        except ValueError:
            pass
    return {e.strip(".") for e in emails if not JUNK_EMAIL.search(e)}


class SiteCrawler:
    def __init__(self, max_pages: int = 6, timeout: float = 15):
        self.max_pages = max_pages
        self.http = httpx.Client(
            headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"},
            timeout=timeout, follow_redirects=True, verify=False,
        )

    def close(self):
        self.http.close()

    def _get(self, url: str) -> httpx.Response | None:
        try:
            r = self.http.get(url)
        except (httpx.HTTPError, ValueError):
            return None
        ctype = r.headers.get("content-type", "")
        if r.status_code >= 400 or "html" not in ctype:
            return None
        return r

    def _robots(self, base: str) -> RobotFileParser | None:
        rp = RobotFileParser()
        r = None
        try:
            r = self.http.get(urljoin(base, "/robots.txt"))
        except httpx.HTTPError:
            return None
        if r.status_code != 200:
            return None
        rp.parse(r.text.splitlines())
        return rp

    def crawl(self, domain: str) -> dict:
        out = {"emails": set(), "team": [], "linkedin": None, "pages": 0, "ok": False, "final_domain": None}
        home = None
        for scheme in ("https://", "http://"):
            for host in (domain, "www." + domain):
                home = self._get(scheme + host + "/")
                if home:
                    break
            if home:
                break
        if not home:
            return out
        out["ok"] = True
        base = str(home.url)
        out["final_domain"] = (urlparse(base).hostname or "").removeprefix("www.")
        robots = self._robots(base)
        allowed = lambda u: robots is None or robots.can_fetch(BROWSER_UA, u)  # noqa: E731

        queue, seen = [home], {base.rstrip("/")}
        soup0 = BeautifulSoup(home.text, "html.parser")
        site_host = urlparse(base).hostname
        candidates = []
        for a in soup0.find_all("a", href=True):
            u = urljoin(base, a["href"]).split("#")[0]
            p = urlparse(u)
            if p.hostname != site_host:
                if "linkedin.com/company" in u and not out["linkedin"]:
                    out["linkedin"] = u.split("?")[0]
                continue
            path = p.path.lower()
            if any(h in path for h in PAGE_HINTS) and u.rstrip("/") not in seen:
                seen.add(u.rstrip("/"))
                # Team/people pages first: they carry names.
                rank = 0 if any(h in path for h in ("team", "people", "leadership", "partners")) else 1
                candidates.append((rank, len(path), u))
        for _, _, u in sorted(candidates)[: self.max_pages - 1]:
            if allowed(u):
                r = self._get(u)
                if r:
                    queue.append(r)

        names = set()
        for r in queue:
            soup = soup0 if r is home else BeautifulSoup(r.text, "html.parser")
            out["emails"] |= extract_emails(r.text, soup)
            path = urlparse(str(r.url)).path.lower()
            # Names only from team-type pages: home pages mostly show portfolio founders.
            if r is home or not any(h in path for h in ("team", "people", "leadership", "partners", "about", "who-we-are", "our-firm", "staff")):
                continue
            for name, title in extract_team(soup):
                if name not in names:
                    names.add(name)
                    out["team"].append((name, title))
            out["pages"] += 1
        return out


def _apply(con, company: dict, res: dict) -> tuple[int, int]:
    domain = company["domain"]
    doms = {domain, res.get("final_domain") or domain}
    own = {e for e in res["emails"] if e.split("@")[1].removeprefix("www.") in doms}
    generic = sorted(e for e in own if e.split("@")[0] in GENERIC_LOCALS)
    personal = sorted(own - set(generic))

    added = 0
    tokens = _firm_tokens(company["name"], domain)
    for name, title in res["team"]:
        if not is_own_staff(title, tokens):
            continue
        if any(t in name.lower().split() for t in tokens):
            continue  # the firm's own name, e.g. "Viola Growth"
        if name.isupper():
            name = name.title()
        title = title.title() if title.isupper() else title
        first, last = split_name(name)
        db.upsert_person(con, "website", {
            "company_id": company["id"], "full_name": name, "first_name": first,
            "last_name": last, "title": title[:120], "country": company["country"],
        })
        added += 1

    # Match personal emails to people; learn the firm's pattern.
    people = con.execute(
        "SELECT id, full_name, first_name, last_name, email FROM people WHERE company_id=?", (company["id"],)
    ).fetchall()
    pattern = None
    for e in personal:
        local = e.split("@")[0]
        match = None
        for p in people:
            pat = detect_pattern(local, p["first_name"] or "", p["last_name"] or "")
            if pat:
                match, pattern = p, pattern or pat
                break
        if match and not match["email"]:
            con.execute(
                "UPDATE people SET email=?, email_status='found_on_site', email_source='website', updated_at=? WHERE id=?",
                (e, db.now(), match["id"]),
            )
        elif not match:
            db.upsert_person(con, "website", {
                "company_id": company["id"], "email": e, "email_status": "found_on_site",
                "email_source": "website", "country": company["country"],
            })

    socials = json.loads(company["socials"] or "{}")
    if res.get("linkedin"):
        socials["linkedin"] = res["linkedin"]
    con.execute(
        """UPDATE companies SET generic_emails=?, socials=?, email_pattern=COALESCE(email_pattern, ?),
               linkedin_url=COALESCE(linkedin_url, ?), enriched_at=?, updated_at=? WHERE id=?""",
        (json.dumps(generic), json.dumps(socials), pattern, res.get("linkedin"),
         db.now() if res["ok"] else "unreachable", db.now(), company["id"]),
    )
    return added, len(own)


def run(con, limit: int = 200, workers: int = 8, where: str = "", params: tuple = (),
        recrawl_days: int | None = 60) -> dict:
    """Crawl firms with a domain that were never crawled, or were crawled more than
    `recrawl_days` ago (teams change; stale data loses deals). Best-scored first."""
    import warnings
    warnings.filterwarnings("ignore")  # verify=False noise
    stale = ""
    if recrawl_days:
        stale = f" OR (enriched_at != 'unreachable' AND enriched_at < datetime('now', '-{int(recrawl_days)} days'))"
    rows = con.execute(
        f"""SELECT * FROM companies WHERE domain IS NOT NULL AND (enriched_at IS NULL{stale}) {where}
            ORDER BY score DESC NULLS LAST, id LIMIT ?""",
        (*params, limit),
    ).fetchall()
    stats = {"sites": len(rows), "reachable": 0, "people": 0, "emails": 0}
    if not rows:
        return stats

    def work(row):
        crawler = SiteCrawler()
        try:
            return row, crawler.crawl(row["domain"])
        finally:
            crawler.close()

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, dict(r)) for r in rows]
        for i, f in enumerate(as_completed(futs), 1):
            company, res = f.result()
            p, e = _apply(con, company, res)
            stats["reachable"] += res["ok"]
            stats["people"] += p
            stats["emails"] += e
            if i % 10 == 0 or i == len(rows):
                con.commit()
                print(f"    crawled {i}/{len(rows)} | people {stats['people']} | emails {stats['emails']}")
    con.commit()
    return stats
