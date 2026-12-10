"""`python -m leadgen dev <command>`: works only on data/dev.db."""
import argparse

from ..core.db import now
from . import classify, export, store

SOURCES = ["reddit", "freelancer", "hn", "jobboards"]
SERVICES = list(classify.SERVICES)


def prepare(con):
    store.prepare(con)


def score_all(con, offered=None, only_new=False) -> dict:
    tiers = {"A": 0, "B": 0, "C": 0, "X": 0}
    where = "WHERE score IS NULL" if only_new else ""
    rows = con.execute(f"SELECT * FROM opportunities {where}").fetchall()
    updates = []
    for o in rows:
        s, tier, why, c = classify.score(dict(o), offered)
        tiers[tier] += 1
        email = o["contact_email"] or (c["emails"][0].lower() if c["emails"] else None)
        updates.append((s, tier, "; ".join(why), ",".join(c["services"]), c["intent"], email, now(), o["id"]))
    con.executemany("""UPDATE opportunities SET score=?, tier=?, reasons=?, services=?, intent=?,
                       contact_email=?, updated_at=? WHERE id=?""", updates)
    con.commit()
    return tiers


def cmd_fetch(con, a):
    chosen = a.source or SOURCES
    for src in chosen:
        print(f"  {src} ...")
        try:
            if src == "reddit":
                from .sources import reddit
                s = reddit.run(con)
            elif src == "freelancer":
                from .sources import freelancer
                s = freelancer.run(con, services=a.service, max_age_hours=a.max_age_hours)
            elif src == "hn":
                from .sources import hn
                s = hn.run(con)
            else:
                from .sources import jobboards
                s = jobboards.run(con)
            print(f"    {s}")
        except RuntimeError as e:
            print(f"    skipped: {e}")
    print(f"Scored: {score_all(con, set(a.service) if a.service else None)}")


def cmd_score(con, a):
    print(f"Tiers: {score_all(con, set(a.service) if a.service else None)}")


def cmd_export(con, a):
    path, hot, open_ = export.write(con, fmt=a.format, service=a.service[0] if a.service else None)
    print(f"Hot (48h): {hot} | Open (7d): {open_}\n-> {path}")


def cmd_run(con, a):
    cmd_fetch(con, a)
    cmd_export(con, a)


def cmd_mark(con, a):
    n = con.execute(f"UPDATE opportunities SET status=?, notes=COALESCE(?, notes), updated_at=? "
                    f"WHERE id IN ({','.join('?' * len(a.ids))}) OR url IN ({','.join('?' * len(a.ids))})",
                    (a.status, a.note, now(), *a.ids, *a.ids)).rowcount
    con.commit()
    print(f"Marked {n} as {a.status}.")


def cmd_stats(con, a):
    print("Opportunities by source and tier:")
    for r in con.execute("""SELECT source, COUNT(*) n, SUM(tier='A') a, SUM(tier='B') b, SUM(tier='C') c,
                            SUM(tier='X') x, MAX(posted_at) latest FROM opportunities GROUP BY 1 ORDER BY 2 DESC"""):
        print(f"  {r['source']:11} {r['n']:>5} | A {r['a'] or 0:>4}  B {r['b'] or 0:>4}  C {r['c'] or 0:>4}  "
              f"skipped {r['x'] or 0:>4} | newest {(r['latest'] or '')[:16]}")
    print("Pipeline:")
    for r in con.execute("SELECT status, COUNT(*) n FROM opportunities WHERE tier IN ('A','B') GROUP BY 1"):
        print(f"  {r['status']:10} {r['n']}")


def register(sub):
    def common(sp):
        sp.add_argument("--service", nargs="+", choices=SERVICES,
                        help="only leads for these services (default: everything you sell)")

    s = sub.add_parser("run", help="Fetch every source, score, export (the daily command)")
    common(s)
    s.add_argument("--source", nargs="+", choices=SOURCES)
    s.add_argument("--max-age-hours", type=int, default=72)
    s.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("fetch", help="Fetch new posts/listings and score them")
    common(s)
    s.add_argument("--source", nargs="+", choices=SOURCES)
    s.add_argument("--max-age-hours", type=int, default=72)
    s.set_defaults(fn=cmd_fetch)

    s = sub.add_parser("score", help="Re-score everything (after editing classify.py)")
    common(s)
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("export", help="Excel/CSV: Hot 48h, Open 7d, Skipped")
    common(s)
    s.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("mark", help="Track outreach: mark leads contacted/replied/won/lost/skip")
    s.add_argument("status", choices=["new", "contacted", "replied", "won", "lost", "skip"])
    s.add_argument("ids", nargs="+", help="opportunity ids or URLs")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_mark)

    s = sub.add_parser("stats", help="What's in the dev database")
    s.set_defaults(fn=cmd_stats)


__all__ = ["register", "prepare", "argparse"]
