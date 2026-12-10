"""Dev workspace storage: an `opportunities` table in data/dev.db (never in finance.db).

An opportunity = one person/business asking for work you sell, from one post or listing.
"""
import hashlib
import re

from ..core.db import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunities (
    id           INTEGER PRIMARY KEY,
    key          TEXT UNIQUE NOT NULL,     -- <source>:<external id>
    content_hash TEXT,                     -- same post cross-posted elsewhere -> one lead
    source       TEXT,                     -- reddit / freelancer / hn / remotive / wwr
    channel      TEXT,                     -- e.g. r/forhire, freelancer:website
    url          TEXT,
    title        TEXT,
    body         TEXT,
    author       TEXT,
    author_url   TEXT,
    company      TEXT,
    country      TEXT,
    posted_at    TEXT,                     -- ISO UTC
    fetched_at   TEXT,
    budget_min   REAL,
    budget_max   REAL,
    currency     TEXT,
    budget_usd   REAL,                     -- best estimate of max budget in USD
    competition  INTEGER,                  -- bids / comments so far
    services     TEXT,                     -- comma list: web, automation, seo, testing, mobile, ecommerce, ai
    intent       TEXT,                     -- hiring / asking / contract_job / seller (ignored)
    contact_email TEXT,
    score        INTEGER,
    tier         TEXT,
    reasons      TEXT,
    status       TEXT DEFAULT 'new',       -- new / contacted / replied / won / lost / skip
    notes        TEXT,
    updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS ix_opp_posted ON opportunities(posted_at);
CREATE INDEX IF NOT EXISTS ix_opp_hash ON opportunities(content_hash);
"""

FIELDS = ["source", "channel", "url", "title", "body", "author", "author_url", "company", "country",
          "posted_at", "budget_min", "budget_max", "currency", "budget_usd", "competition", "contact_email"]


def prepare(con):
    con.executescript(SCHEMA)
    con.commit()


def content_hash(title: str, body: str) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", f"{title} {body}".lower()).strip()[:600]
    return hashlib.sha1(text.encode()).hexdigest()


def upsert(con, source: str, external_id: str, data: dict) -> bool:
    """Insert a new opportunity or refresh a known one. Returns True if new.
    Cross-posts (same text, different source/id) are skipped."""
    key = f"{source}:{external_id}"
    h = content_hash(data.get("title") or "", data.get("body") or "")
    row = con.execute("SELECT id FROM opportunities WHERE key=?", (key,)).fetchone()
    if row:
        con.execute("UPDATE opportunities SET competition=?, updated_at=? WHERE id=?",
                    (data.get("competition"), now(), row["id"]))
        return False
    if con.execute("SELECT 1 FROM opportunities WHERE content_hash=?", (h,)).fetchone():
        return False
    cols = {k: data.get(k) for k in FIELDS}
    cols.update(source=source, key=key, content_hash=h, fetched_at=now(), updated_at=now())
    con.execute(f"INSERT INTO opportunities ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                list(cols.values()))
    return True
