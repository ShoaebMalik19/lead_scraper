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
    ws = p.add_subparsers(dest="workspace", required=True, metavar="{finance,dev,setup,check}")

    from . import setup_tools
    s = ws.add_parser("setup", help="Create .env and save your SEC contact / API keys")
    s.add_argument("--name", help="your name (sent only to sec.gov)")
    s.add_argument("--email", help="your email (sent only to sec.gov)")
    s.add_argument("--set", nargs="+", metavar="KEY=VALUE", help="save API keys, e.g. --set BRAVE_API_KEY=abc")
    s.set_defaults(fn=setup_tools.cmd_setup, needs_db=False)
    s = ws.add_parser("check", help="Is everything installed and configured?")
    s.set_defaults(fn=setup_tools.cmd_check, needs_db=False)

    from .finance import cli as finance_cli
    fin = ws.add_parser("finance", help="IB / VC / PE firms and decision-makers")
    finance_cli.register(fin.add_subparsers(dest="cmd", required=True))

    from .dev import cli as dev_cli
    dev = ws.add_parser("dev", help="Businesses and people who need dev/automation/SEO work")
    dev_cli.register(dev.add_subparsers(dest="cmd", required=True))

    a = p.parse_args(argv)
    if getattr(a, "needs_db", True) is False:
        return a.fn(a)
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
