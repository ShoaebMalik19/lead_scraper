"""Shared settings. Each scraper ("workspace") gets its own database and export folder,
so finance and dev leads can never mix:

    data/finance.db  -> exports/finance/
    data/dev.db      -> exports/dev/
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")

WORKSPACES = ("finance", "dev")


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


SEC_USER_AGENT = env("SEC_USER_AGENT", "FinanceLeads research contact@example.com")
GETLEADS_API_KEY = env("GETLEADS_API_KEY")
COMPANIES_HOUSE_API_KEY = env("COMPANIES_HOUSE_API_KEY")
REACHER_URL = env("REACHER_URL").rstrip("/")
REACHER_FROM_EMAIL = env("REACHER_FROM_EMAIL")

DATA_DIR = ROOT / env("DATA_DIR", "data")
EXPORT_ROOT = ROOT / env("EXPORT_DIR", "exports")
CACHE_DIR = DATA_DIR / "cache"

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def db_path(workspace: str) -> Path:
    assert workspace in WORKSPACES, workspace
    return DATA_DIR / f"{workspace}.db"


def export_dir(workspace: str) -> Path:
    assert workspace in WORKSPACES, workspace
    return EXPORT_ROOT / workspace
