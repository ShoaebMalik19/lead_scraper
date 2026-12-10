import re
import time
from urllib.parse import urlparse

import httpx

from .config import BROWSER_UA

# Hosts that are never a firm's own domain.
NON_FIRM_HOSTS = {
    "linkedin.com", "facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com",
    "crunchbase.com", "google.com", "bloomberg.com", "sec.gov", "wix.com", "squarespace.com",
    "about.me", "medium.com", "github.com", "angel.co", "wellfound.com", "pitchbook.com",
}


def normalize_domain(value: str | None) -> str | None:
    """'https://www.Example.com/about' -> 'example.com'. Returns None for junk or social hosts."""
    if not value:
        return None
    v = value.strip().lower()
    if not v or " " in v:
        return None
    if "://" not in v:
        v = "http://" + v
    try:
        host = urlparse(v).hostname or ""
    except ValueError:
        return None
    host = host.removeprefix("www.").strip(".")
    if "." not in host or not re.fullmatch(r"[a-z0-9.-]+", host):
        return None
    if any(host == h or host.endswith("." + h) for h in NON_FIRM_HOSTS):
        return None
    return host


def first_website(raw: str | None) -> str | None:
    """SEC 'Website Address' can hold several URLs; return the first non-social one."""
    if not raw:
        return None
    for part in re.split(r"[\s,;]+", raw):
        dom = normalize_domain(part)
        if dom:
            scheme = "http" if part.lower().startswith("http://") else "https"
            return f"{scheme}://{dom}"
    return None


def split_name(full: str) -> tuple[str, str]:
    parts = [p for p in re.split(r"\s+", full.strip()) if p]
    parts = [p for p in parts if p.lower().strip(".") not in {"mr", "mrs", "ms", "dr", "jr", "sr", "ii", "iii", "cfa", "cpa", "phd", "mba"}]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def client(**kw) -> httpx.Client:
    headers = {"User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"}
    headers.update(kw.pop("headers", {}))
    return httpx.Client(headers=headers, timeout=kw.pop("timeout", 30), follow_redirects=True, **kw)


def request_with_retry(c: httpx.Client, method: str, url: str, tries: int = 4, **kw) -> httpx.Response:
    """Retries 429/5xx with Retry-After or exponential backoff."""
    delay = 2.0
    for attempt in range(tries):
        try:
            r = c.request(method, url, **kw)
        except (httpx.TransportError, httpx.TimeoutException):
            if attempt == tries - 1:
                raise
            time.sleep(delay)
            delay *= 2
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == tries - 1:
                return r
            wait = r.headers.get("Retry-After")
            time.sleep(float(wait) if wait and wait.isdigit() else delay)
            delay *= 2
            continue
        return r
    return r
