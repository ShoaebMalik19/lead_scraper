"""Entry point. Two separate scrapers, never mixed:

    python -m leadgen finance <command>   -> data/finance.db, exports/finance/
    python -m leadgen dev <command>       -> data/dev.db,     exports/dev/
"""
import argparse
import sys

from .core import db
from .core.config import db_path


def main(argv=None):
    p = argparse.ArgumentParser(prog="leadgen", description="Lead scrapers: finance (IB/VC/PE) and dev (clients for dev services).")
    ws = p.add_subparsers(dest="workspace", required=True, metavar="{finance,dev}")

    from .finance import cli as finance_cli
    fin = ws.add_parser("finance", help="IB / VC / PE firms and decision-makers")
    finance_cli.register(fin.add_subparsers(dest="cmd", required=True))

    from .dev import cli as dev_cli
    dev = ws.add_parser("dev", help="Businesses and people who need dev/automation/SEO work")
    dev_cli.register(dev.add_subparsers(dest="cmd", required=True))

    a = p.parse_args(argv)
    con = db.connect(db_path(a.workspace))
    if a.workspace == "dev":
        dev_cli.prepare(con)
    try:
        a.fn(con, a)
    except RuntimeError as e:
        sys.exit(f"Error: {e}")
    except KeyboardInterrupt:
        con.commit()
        sys.exit("Stopped. Everything fetched so far is saved.")
    finally:
        con.close()
