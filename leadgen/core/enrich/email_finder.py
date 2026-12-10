"""Find emails for people we know by name but have no email for.

1. Check the firm's domain accepts mail (MX record).
2. If a Reacher verifier is configured (REACHER_URL), test the likely patterns over SMTP,
   detect catch-all domains, and keep the first address that verifies.
3. Without Reacher, use the firm's learned pattern (from emails seen on its website) or the
   most common pattern, and mark it 'guessed' so it's never mistaken for verified.

Reacher: https://github.com/reacherhq/check-if-email-exists (Docker, needs outbound port 25).
"""
import uuid

import dns.exception
import dns.resolver
import httpx

from .. import db
from ..config import REACHER_FROM_EMAIL, REACHER_URL
from .patterns import candidates

_mx_cache: dict[str, bool] = {}


def has_mx(domain: str) -> bool:
    if domain in _mx_cache:
        return _mx_cache[domain]
    ok = False
    try:
        ok = len(dns.resolver.resolve(domain, "MX", lifetime=8)) > 0
    except (dns.exception.DNSException, OSError):
        try:  # RFC 5321: fall back to A record
            ok = len(dns.resolver.resolve(domain, "A", lifetime=8)) > 0
        except (dns.exception.DNSException, OSError):
            ok = False
    _mx_cache[domain] = ok
    return ok


class Reacher:
    def __init__(self, url: str):
        self.url = url
        self.http = httpx.Client(timeout=90)

    def check(self, email: str) -> str:
        """Returns safe / risky / invalid / unknown."""
        body = {"to_email": email}
        if REACHER_FROM_EMAIL:
            body["from_email"] = REACHER_FROM_EMAIL
        try:
            r = self.http.post(f"{self.url}/v0/check_email", json=body)
            r.raise_for_status()
            return r.json().get("is_reachable", "unknown")
        except (httpx.HTTPError, ValueError):
            return "unknown"


def run(con, limit: int = 500) -> dict:
    rows = con.execute(
        """SELECT p.id, p.first_name, p.last_name, c.id AS cid, c.domain, c.email_pattern, c.catch_all
           FROM people p JOIN companies c ON c.id = p.company_id
           WHERE (p.email IS NULL OR p.email = '') AND c.domain IS NOT NULL
             AND p.first_name IS NOT NULL AND p.last_name IS NOT NULL AND p.last_name != ''
             AND (c.mx_ok IS NULL OR c.mx_ok = 1)
           ORDER BY c.score DESC NULLS LAST, p.id LIMIT ?""",
        (limit,),
    ).fetchall()
    reacher = Reacher(REACHER_URL) if REACHER_URL else None
    stats = {"people": len(rows), "valid": 0, "risky": 0, "pattern_confirmed": 0, "guessed": 0, "no_mx": 0}
    catch_all: dict[str, bool] = {}

    for i, r in enumerate(rows, 1):
        domain = r["domain"]
        if not has_mx(domain):
            con.execute("UPDATE companies SET mx_ok=0 WHERE id=?", (r["cid"],))
            stats["no_mx"] += 1
            continue
        con.execute("UPDATE companies SET mx_ok=1 WHERE id=? AND mx_ok IS NULL", (r["cid"],))
        cands = candidates(r["first_name"], r["last_name"], domain, r["email_pattern"])
        if not cands:
            continue

        # A pattern learned from real addresses on the firm's own site beats a blind guess.
        email, status = cands[0], ("pattern_confirmed" if r["email_pattern"] else "guessed")
        if reacher:
            if domain not in catch_all:
                probe = reacher.check(f"zz{uuid.uuid4().hex[:10]}@{domain}")
                catch_all[domain] = probe in ("safe", "risky")
                con.execute("UPDATE companies SET catch_all=? WHERE id=?", (int(catch_all[domain]), r["cid"]))
            if catch_all[domain]:
                status = "risky"  # server accepts everything; best pattern is a guess
            else:
                for cand in cands[:6]:
                    res = reacher.check(cand)
                    if res == "safe":
                        email, status = cand, "valid"
                        break
                    if res == "risky" and status != "valid":
                        email, status = cand, "risky"
                else:
                    if status == "guessed":
                        continue  # every pattern bounced: don't store a known-bad address
        stats[status] = stats.get(status, 0) + 1
        con.execute(
            "UPDATE people SET email=?, email_status=?, email_source=?, updated_at=? WHERE id=?",
            (email, status, "reacher" if reacher else "pattern", db.now(), r["id"]),
        )
        if i % 25 == 0:
            con.commit()
            print(f"    {i}/{len(rows)} {stats}")
    con.commit()
    return stats
