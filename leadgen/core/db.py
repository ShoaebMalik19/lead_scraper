"""SQLite storage with merge-on-upsert, so the same firm from several sources becomes one row."""
import json
import sqlite3
from datetime import datetime, timezone

from .util import normalize_domain

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id            INTEGER PRIMARY KEY,
    key           TEXT UNIQUE NOT NULL,      -- d:<domain> or s:<source>:<id>
    name          TEXT,
    domain        TEXT,
    website       TEXT,
    firm_types    TEXT,                       -- comma list: venture_capital,private_equity,investment_banking
    industry      TEXT,
    country       TEXT,
    region        TEXT,
    city          TEXT,
    state         TEXT,
    address       TEXT,
    phone         TEXT,
    employees     INTEGER,
    employees_band TEXT,
    aum_usd       REAL,
    description   TEXT,
    linkedin_url  TEXT,
    generic_emails TEXT,                      -- json list found on website (info@, deals@...)
    email_pattern TEXT,                       -- learned pattern, e.g. first.last
    mx_ok         INTEGER,                    -- 1 domain accepts mail, 0 no MX, NULL unchecked
    catch_all     INTEGER,                    -- 1 domain accepts any address (can't verify people)
    filed_at      TEXT,                       -- latest regulatory filing (freshness: is the firm alive?)
    registered_at TEXT,                       -- when the firm was registered/founded (new firms buy more)
    last_signal_at TEXT,                      -- date of newest buying signal
    tier          TEXT,                       -- A / B / C
    reasons       TEXT,                       -- why this lead scores the way it does (human readable)
    socials       TEXT,                       -- json dict
    sources       TEXT,                       -- comma list
    source_ids    TEXT,                       -- json dict source -> id
    enriched_at   TEXT,
    score         INTEGER,
    created_at    TEXT,
    updated_at    TEXT
);
CREATE INDEX IF NOT EXISTS ix_companies_domain ON companies(domain);
CREATE INDEX IF NOT EXISTS ix_companies_country ON companies(country);

CREATE TABLE IF NOT EXISTS people (
    id            INTEGER PRIMARY KEY,
    key           TEXT UNIQUE NOT NULL,      -- e:<email> or c:<company_id>:<name>
    company_id    INTEGER REFERENCES companies(id),
    full_name     TEXT,
    first_name    TEXT,
    last_name     TEXT,
    title         TEXT,
    seniority     TEXT,
    email         TEXT,
    email_status  TEXT,                       -- valid / risky / invalid / unknown / guessed / provider_<status>
    email_source  TEXT,
    linkedin_url  TEXT,
    phone         TEXT,
    country       TEXT,
    sources       TEXT,
    score         INTEGER,
    created_at    TEXT,
    updated_at    TEXT
);
CREATE INDEX IF NOT EXISTS ix_people_company ON people(company_id);

CREATE TABLE IF NOT EXISTS signals (
    id          INTEGER PRIMARY KEY,
    company_id  INTEGER REFERENCES companies(id),
    kind        TEXT,                         -- e.g. fund_raise, new_firm, hiring
    happened_at TEXT,                         -- ISO date of the event
    amount_usd  REAL,
    title       TEXT,                         -- e.g. "Acme Ventures Fund III, L.P."
    detail      TEXT,
    url         TEXT,
    source      TEXT,
    UNIQUE(company_id, kind, title, happened_at)
);
CREATE INDEX IF NOT EXISTS ix_signals_company ON signals(company_id);

CREATE TABLE IF NOT EXISTS suppression (
    value TEXT PRIMARY KEY,                   -- email or domain that must never be exported
    reason TEXT,
    added_at TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    source TEXT, params TEXT, started_at TEXT, finished_at TEXT,
    companies INTEGER DEFAULT 0, people INTEGER DEFAULT 0, note TEXT
);
"""

COMPANY_FIELDS = [
    "name", "domain", "website", "industry", "country", "region", "city", "state",
    "address", "phone", "employees", "employees_band", "aum_usd", "description",
    "linkedin_url", "enriched_at", "score", "filed_at", "registered_at",
]
# Fields where a newer value should replace the old one (not just fill a gap).
FRESH_FIELDS = {"filed_at", "employees", "aum_usd"}
PERSON_FIELDS = [
    "company_id", "full_name", "first_name", "last_name", "title", "seniority", "email",
    "email_status", "email_source", "linkedin_url", "phone", "country", "score",
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def _migrate(con):
    """Add columns introduced after a database was first created."""
    have = {r["name"] for r in con.execute("PRAGMA table_info(companies)")}
    for col, typ in (("email_pattern", "TEXT"), ("mx_ok", "INTEGER"), ("catch_all", "INTEGER"),
                     ("filed_at", "TEXT"), ("registered_at", "TEXT"), ("last_signal_at", "TEXT"),
                     ("tier", "TEXT"), ("reasons", "TEXT")):
        if col not in have:
            con.execute(f"ALTER TABLE companies ADD COLUMN {col} {typ}")
    con.commit()


def _merge_list(old: str | None, new: str | None) -> str | None:
    items = [x for x in (old or "").split(",") if x]
    for x in (new or "").split(","):
        if x and x not in items:
            items.append(x)
    return ",".join(items) or None


def company_key(domain: str | None, source: str, source_id: str) -> str:
    return f"d:{domain}" if domain else f"s:{source}:{source_id}"


def upsert_company(con, source: str, source_id: str, data: dict) -> int:
    """Insert or merge a company. Non-empty new values fill gaps; existing values are kept."""
    data = dict(data)
    data["domain"] = normalize_domain(data.get("domain") or data.get("website"))
    firm_types = data.pop("firm_types", None)
    if isinstance(firm_types, (list, tuple, set)):
        firm_types = ",".join(sorted(firm_types))

    row = None
    if data["domain"]:
        row = con.execute("SELECT * FROM companies WHERE domain=?", (data["domain"],)).fetchone()
    if row is None:
        row = con.execute(
            "SELECT * FROM companies WHERE key=?", (f"s:{source}:{source_id}",)
        ).fetchone()

    ts = now()
    if row is None:
        cols = {k: data.get(k) for k in COMPANY_FIELDS}
        cols.update(
            key=company_key(data["domain"], source, source_id),
            firm_types=firm_types,
            sources=source,
            source_ids=json.dumps({source: source_id}),
            created_at=ts,
            updated_at=ts,
        )
        names = ",".join(cols)
        cur = con.execute(
            f"INSERT INTO companies ({names}) VALUES ({','.join('?' * len(cols))})",
            list(cols.values()),
        )
        return cur.lastrowid

    updates = {}
    for k in COMPANY_FIELDS:
        v = data.get(k)
        if v in (None, ""):
            continue
        if row[k] in (None, "") or (k in FRESH_FIELDS and k != "filed_at") or (k == "filed_at" and v > row[k]):
            updates[k] = v
    updates["firm_types"] = _merge_list(row["firm_types"], firm_types)
    updates["sources"] = _merge_list(row["sources"], source)
    ids = json.loads(row["source_ids"] or "{}")
    ids[source] = source_id
    updates["source_ids"] = json.dumps(ids)
    if data["domain"] and row["key"].startswith("s:"):
        clash = con.execute("SELECT 1 FROM companies WHERE key=?", (f"d:{data['domain']}",)).fetchone()
        if not clash:
            updates["key"] = f"d:{data['domain']}"
    updates["updated_at"] = ts
    sets = ",".join(f"{k}=?" for k in updates)
    con.execute(f"UPDATE companies SET {sets} WHERE id=?", [*updates.values(), row["id"]])
    return row["id"]


def upsert_person(con, source: str, data: dict) -> int | None:
    email = (data.get("email") or "").strip().lower() or None
    name = (data.get("full_name") or "").strip()
    if not name and data.get("first_name"):
        name = f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
    if not email and not name:
        return None
    data = dict(data, email=email, full_name=name or None)

    row = None
    if email:
        row = con.execute("SELECT * FROM people WHERE email=?", (email,)).fetchone()
    if row is None and name and data.get("company_id"):
        row = con.execute(
            "SELECT * FROM people WHERE company_id=? AND lower(full_name)=lower(?)",
            (data["company_id"], name),
        ).fetchone()

    ts = now()
    if row is None:
        key = f"e:{email}" if email else f"c:{data.get('company_id')}:{name.lower()}"
        cols = {k: data.get(k) for k in PERSON_FIELDS}
        cols.update(key=key, sources=source, created_at=ts, updated_at=ts)
        cur = con.execute(
            f"INSERT OR IGNORE INTO people ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            list(cols.values()),
        )
        return cur.lastrowid or None

    updates = {}
    for k in PERSON_FIELDS:
        v = data.get(k)
        if v not in (None, "") and row[k] in (None, ""):
            updates[k] = v
    # A verified status beats a guess.
    if data.get("email_status") and data.get("email") == row["email"]:
        if _status_rank(data["email_status"]) > _status_rank(row["email_status"]):
            updates["email_status"] = data["email_status"]
            updates["email_source"] = data.get("email_source")
    updates["sources"] = _merge_list(row["sources"], source)
    updates["updated_at"] = ts
    con.execute(
        f"UPDATE people SET {','.join(f'{k}=?' for k in updates)} WHERE id=?",
        [*updates.values(), row["id"]],
    )
    return row["id"]


def _status_rank(s: str | None) -> int:
    order = ["", "invalid", "guessed", "unknown", "risky", "pattern_confirmed", "found_on_site", "provider_valid", "valid"]
    s = (s or "").lower()
    if s.startswith("provider_") and s != "provider_valid":
        s = "unknown"
    return order.index(s) if s in order else 0


def start_run(con, source: str, params: dict) -> int:
    cur = con.execute(
        "INSERT INTO runs (source, params, started_at) VALUES (?,?,?)",
        (source, json.dumps(params), now()),
    )
    con.commit()
    return cur.lastrowid


def finish_run(con, run_id: int, companies: int = 0, people: int = 0, note: str = ""):
    con.execute(
        "UPDATE runs SET finished_at=?, companies=?, people=?, note=? WHERE id=?",
        (now(), companies, people, note, run_id),
    )
    con.commit()


def is_suppressed(con, email: str | None, domain: str | None) -> bool:
    vals = [v for v in ((email or "").lower(), (domain or "").lower()) if v]
    if not vals:
        return False
    q = f"SELECT 1 FROM suppression WHERE value IN ({','.join('?' * len(vals))})"
    return con.execute(q, vals).fetchone() is not None


def add_signal(con, company_id: int, kind: str, happened_at: str | None, title: str,
               amount_usd: float | None = None, detail: str = "", url: str = "", source: str = "") -> bool:
    """Record a buying signal (deduplicated). Returns True if it was new."""
    cur = con.execute(
        """INSERT OR IGNORE INTO signals (company_id, kind, happened_at, amount_usd, title, detail, url, source)
           VALUES (?,?,?,?,?,?,?,?)""",
        (company_id, kind, happened_at, amount_usd, title, detail, url, source),
    )
    if happened_at:
        con.execute(
            "UPDATE companies SET last_signal_at=? WHERE id=? AND (last_signal_at IS NULL OR last_signal_at < ?)",
            (happened_at, company_id, happened_at),
        )
    return cur.rowcount > 0
