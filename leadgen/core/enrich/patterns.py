"""Email address patterns, e.g. 'first.last' -> john.smith@firm.com."""
import re
import unicodedata

# Ordered by how common they are at small finance firms.
PATTERNS = ["first.last", "first", "flast", "firstlast", "f.last", "first_last", "firstl", "last", "last.first", "lastf"]


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def render(pattern: str, first: str, last: str) -> str | None:
    f, l = _clean(first), _clean(last)
    if not f or (not l and pattern != "first"):
        return None
    return {
        "first.last": f"{f}.{l}", "first": f, "flast": f"{f[0]}{l}", "firstlast": f"{f}{l}",
        "f.last": f"{f[0]}.{l}", "first_last": f"{f}_{l}", "firstl": f"{f}{l[:1]}",
        "last": l, "last.first": f"{l}.{f}", "lastf": f"{l}{f[0]}",
    }[pattern]


def candidates(first: str, last: str, domain: str, pattern: str | None = None) -> list[str]:
    order = [pattern] + [p for p in PATTERNS if p != pattern] if pattern else PATTERNS
    out = []
    for p in order:
        local = render(p, first, last)
        if local and f"{local}@{domain}" not in out:
            out.append(f"{local}@{domain}")
    return out


def detect_pattern(local: str, first: str, last: str) -> str | None:
    """Which pattern produced this local part for this person, if any."""
    local = local.lower()
    for p in PATTERNS:
        if render(p, first, last) == local:
            # 'first' and 'last' alone are weak evidence unless they match exactly.
            return p
    return None
