"""Setup helpers that need no database:

    python -m leadgen setup                       interactive: create .env, ask for SEC contact
    python -m leadgen setup --name "Jane Doe" --email jane@firm.com
    python -m leadgen setup --set GETLEADS_API_KEY=glb_live_xxx BRAVE_API_KEY=xxx
    python -m leadgen check                       is everything ready? what is missing?
"""
import os
import re
import shutil
import sys
from pathlib import Path

from .core.config import DATA_DIR, EXPORT_ROOT, ROOT

ENV = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"
PLACEHOLDER_RE = re.compile(r"(example\.com|yourdomain\.com|^\s*$)", re.I)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)

# key -> (scraper, what it unlocks, where to get it)
KEYS = {
    "GETLEADS_API_KEY": ("finance", "investment banks + non-US firms with verified emails (paid credits)",
                         "https://app.getleads.io/api-keys"),
    "BRAVE_API_KEY": ("finance", "finds websites for firms known only from filings (free tier)",
                      "https://brave.com/search/api/"),
    "COMPANIES_HOUSE_API_KEY": ("finance", "UK firms and directors (free)",
                                "https://developer.company-information.service.gov.uk/"),
    "REACHER_URL": ("finance", "SMTP-verifies guessed emails (needs your own server)",
                    "https://github.com/reacherhq/check-if-email-exists"),
    "REDDIT_CLIENT_ID": ("dev", "Reddit buyer posts (free 'script' app)", "https://www.reddit.com/prefs/apps"),
    "REDDIT_CLIENT_SECRET": ("dev", "Reddit buyer posts (pair with REDDIT_CLIENT_ID)", "https://www.reddit.com/prefs/apps"),
}


def _read_env() -> dict:
    out = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def set_env(key: str, value: str):
    """Set KEY=value in .env, keeping comments and other lines as they are."""
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    for i, line in enumerate(lines):
        if re.match(rf"\s*{re.escape(key)}\s*=", line):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_setup(a):
    if not ENV.exists():
        shutil.copy(EXAMPLE, ENV)
        print(f"Created {ENV.name} from .env.example")
    for pair in a.set or []:
        if "=" not in pair:
            sys.exit(f"Error: --set needs KEY=VALUE, got '{pair}'")
        k, v = pair.split("=", 1)
        set_env(k.strip(), v.strip())
        print(f"Saved {k.strip()}")

    current = _read_env().get("SEC_USER_AGENT", "")
    needs_contact = bool(PLACEHOLDER_RE.search(current))
    name, email = a.name, a.email
    if needs_contact and not (name and email) and sys.stdin.isatty() and not a.set:
        print("\nThe SEC (US regulator) asks every tool that downloads its data to say who is using it.")
        print("Your name and email are sent only to sec.gov, nowhere else.\n")
        name = name or input("  Your name: ").strip()
        email = email or input("  Your email: ").strip()
    if name and email:
        if not EMAIL_RE.match(email):
            sys.exit(f"Error: '{email}' does not look like an email address.")
        set_env("SEC_USER_AGENT", f"{name} {email}")
        print("Saved SEC contact.")
    elif needs_contact:
        print("Note: SEC contact not set yet. Run:  python -m leadgen setup --name \"Your Name\" --email you@example.org")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (EXPORT_ROOT / "finance").mkdir(parents=True, exist_ok=True)
    (EXPORT_ROOT / "dev").mkdir(parents=True, exist_ok=True)
    print("\nSetup done. Next:  python -m leadgen check")


def cmd_check(a):
    ok = True

    def line(status, text):
        print(f"  [{status}] {text}")

    print("Checking setup...\n")
    v = sys.version_info
    if v >= (3, 10):
        line("OK", f"Python {v.major}.{v.minor}")
    else:
        ok = False
        line("FAIL", f"Python {v.major}.{v.minor}: need 3.10 or newer (https://www.python.org/downloads/)")

    missing = []
    for mod in ("httpx", "bs4", "dns", "openpyxl", "dotenv"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        ok = False
        line("FAIL", f"Missing packages {missing}: run the setup script again")
    else:
        line("OK", "Packages installed")

    env = _read_env()
    if not ENV.exists():
        ok = False
        line("FAIL", ".env missing: run  python -m leadgen setup")
    else:
        line("OK", ".env present")
        ua = env.get("SEC_USER_AGENT", "")
        if PLACEHOLDER_RE.search(ua):
            ok = False
            line("FAIL", 'SEC contact not set: python -m leadgen setup --name "Your Name" --email you@example.org')
        else:
            line("OK", "SEC contact set")

    try:
        import httpx
        r = httpx.get("https://www.sec.gov/", headers={"User-Agent": env.get("SEC_USER_AGENT") or "leadgen check"},
                      timeout=15, follow_redirects=True)
        line("OK" if r.status_code < 400 else "WARN", f"Internet / sec.gov reachable (HTTP {r.status_code})")
    except Exception as e:  # noqa: BLE001
        ok = False
        line("FAIL", f"Cannot reach sec.gov: {e.__class__.__name__}. Check internet / VPN / firewall.")

    free_gb = shutil.disk_usage(ROOT).free / 1e9
    line("OK" if free_gb > 2 else "WARN", f"{free_gb:.0f} GB free disk (needs ~1 GB)")

    print("\nOptional keys (each one unlocks more leads):")
    for k, (ws, what, url) in KEYS.items():
        has = bool(env.get(k) or os.getenv(k))
        print(f"  [{'set' if has else '   '}] {k:24} {ws:8} {what}")
        if not has:
            print(f"        get it: {url}")

    for ws in ("finance", "dev"):
        db = DATA_DIR / f"{ws}.db"
        if db.exists():
            print(f"\n{ws} database: {db.stat().st_size / 1e6:.0f} MB  (python -m leadgen {ws} stats)")
    print("\nREADY." if ok else "\nNOT READY: fix the FAIL lines above.")
    sys.exit(0 if ok else 1)
