"""Dev export: what to answer first.

Sheets:
  Hot        tier A/B buyer posts from the last 48h, best first (reply within the hour)
  Open       tier A/B from the last 7 days
  Skipped    a sample of what the classifier threw out and why (to tune the rules)
"""
from datetime import datetime, timedelta, timezone

from ..core.config import export_dir
from ..core.export import save_csv, save_xlsx
from .classify import hours_ago

COLS = ["id", "tier", "score", "why", "age_hours", "source", "channel", "title", "services", "budget_usd",
        "competition", "country", "company", "author", "contact_email", "url", "status", "snippet"]


def _rows(con, where: str, params: tuple, limit: int | None = None):
    sql = f"SELECT * FROM opportunities WHERE {where} ORDER BY tier, score DESC, posted_at DESC"
    if limit:
        sql += f" LIMIT {int(limit)}"
    out = []
    for o in con.execute(sql, params):
        h = hours_ago(o["posted_at"])
        out.append({
            "id": o["id"], "tier": o["tier"], "score": o["score"], "why": o["reasons"],
            "age_hours": round(h, 1) if h is not None else None, "source": o["source"],
            "channel": o["channel"], "title": o["title"], "services": o["services"],
            "budget_usd": round(o["budget_usd"]) if o["budget_usd"] else None, "competition": o["competition"],
            "country": o["country"], "company": o["company"], "author": o["author"],
            "contact_email": o["contact_email"], "url": o["url"], "status": o["status"],
            "snippet": (o["body"] or "").replace("\n", " ")[:300],
        })
    return out


def write(con, fmt="xlsx", service: str | None = None):
    now = datetime.now(timezone.utc)
    d2 = (now - timedelta(hours=48)).isoformat()
    d7 = (now - timedelta(days=7)).isoformat()
    svc_sql, svc_p = ("AND services LIKE ?", (f"%{service}%",)) if service else ("", ())
    base = "tier IN ('A','B') AND status NOT IN ('skip','lost') " + svc_sql
    hot = _rows(con, base + " AND posted_at >= ?", (*svc_p, d2))
    open_ = _rows(con, base + " AND posted_at >= ?", (*svc_p, d7))
    skipped = _rows(con, "tier = 'X' AND posted_at >= ?", (d7,), limit=300)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    label = service or "all"
    out = export_dir("dev")
    if fmt == "csv":
        path = save_csv(out / f"dev-hot-{label}-{stamp}.csv", COLS, hot)
        save_csv(out / f"dev-open-{label}-{stamp}.csv", COLS, open_)
    else:
        path = save_xlsx(out / f"dev-leads-{label}-{stamp}.xlsx",
                         [("Hot 48h", COLS, hot), ("Open 7d", COLS, open_), ("Skipped", COLS, skipped)])
    return path, len(hot), len(open_)
