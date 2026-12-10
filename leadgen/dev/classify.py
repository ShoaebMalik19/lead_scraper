"""Read a post and decide: is this a BUYER asking for something we sell? How good is it?

Services, buyer phrases and seller phrases are plain lists here: edit them to tune.
"""
import re
from datetime import datetime, timezone

# What we sell -> words that reveal the need.
SERVICES = {
    "web": [r"website", r"web ?site", r"landing page", r"web app", r"webapp", r"wordpress", r"webflow", r"elementor",
            r"\bdivi\b", r"\bphp\b", r"\bhtml\b", r"\bcss\b", r"javascript", r"typescript", r"\btheme\b", r"plugin",
            r"web design", r"site (fix|update|redesign)",
            r"wix", r"squarespace", r"front.?end", r"back.?end", r"full.?stack", r"react", r"next\.?js",
            r"vue", r"django", r"laravel", r"node\.?js", r"saas", r"mvp", r"dashboard", r"portal", r"web developer"],
    "ecommerce": [r"shopify", r"woo ?commerce", r"woodmart", r"online store", r"e-?commerce", r"checkout", r"bigcommerce",
                  r"magento", r"shop page", r"product page", r"payment gateway", r"stripe"],
    "automation": [r"automat", r"zapier", r"make\.com", r"integromat", r"\bn8n\b", r"workflow", r"integrat",
                   r"\bapi\b", r"\bscript(s|ing)?\b", r"\bbot\b", r"scrap(e|er|ing)", r"crm (integration|automation|setup|development|customi[sz]ation)", r"hubspot (integration|automation)", r"airtable", r"google sheets",
                   r"excel macro", r"\bvba\b", r"\betl\b", r"pipeline"],
    "ai": [r"ai (chat ?bot|agent|automation|integration|assistant|app|tool|workflow)", r"chatbot", r"\bgpt\b", r"openai", r"\bllm\b", r"claude", r"ai agent", r"\brag\b", r"machine learning"],
    "seo": [r"\bseo\b", r"search engine", r"google ranking", r"rank (on|in) google", r"backlink", r"page ?speed",
            r"core web vitals", r"organic traffic", r"google business profile", r"local seo"],
    "testing": [r"\bqa\b", r"quality assurance", r"software test", r"app testing", r"\btesters?\b", r"selenium", r"playwright", r"cypress",
                r"test automation", r"bug fix", r"debug", r"fix (my|our|a) (site|website|app|bug)"],
    "mobile": [r"mobile app", r"\bios\b", r"android", r"flutter", r"react native", r"app store", r"\bapp\b"],
}

BUYER = [
    r"\[hiring\]", r"\bhiring\b", r"looking for (a |an |some )?(freelance |experienced |good |reliable )?"
    r"(developer|dev|programmer|freelancer|engineer|designer|expert|agency|someone|somebody|person|help)",
    r"need (a |an |some |someone |somebody |help|to hire)", r"seeking (a )?(freelance|developer|contractor)",
    r"who can (build|make|create|fix|help)", r"can (someone|anyone) (build|make|help)", r"\bwill pay\b",
    r"\bpaid\b", r"\bbudget\b", r"\brfp\b", r"\bquote\b", r"\bhire\b", r"\bcontract(or)?\b", r"recommend (a|an) (developer|agency)",
    r"\[task\]", r"\bpaying\b",
]
SELLER = [
    r"\[for hire\]", r"\bfor hire\b", r"hire me", r"\bi am a (freelance|web|full)", r"\bi'?m a (freelance|web|full)",
    r"my services", r"\bi (build|create|develop|design|offer)\b", r"available for (work|hire|projects)",
    r"\bportfolio\b.*\bdm\b", r"\bseeking work\b", r"\boffering\b", r"\bmy agency\b", r"check out my",
]
DISQUALIFY = [
    r"equity only", r"equity-only", r"rev(enue)? share", r"\bunpaid\b", r"for free\b", r"no budget",
    r"\bvolunteer\b", r"\bcofounder\b", r"co-founder wanted", r"\bhomework\b", r"business partner wanted",
    r"sales (rep|contractor|agent)s?\b", r"commission only", r"\bmentorship\b", r"\btutor(ing)? (me|needed)",
    r"full[- ]time (employee|position|role)", r"\bw-?2\b",
]
# Titles that are clearly not development work, whatever the description says.
NOT_DEV_TITLE = [
    r"\bsales\b", r"cold call", r"telemarket", r"business development", r"\bbdm\b", r"commission",
    r"data entry", r"transcri", r"\bcad\b", r"revit", r"solidworks", r"\blogo\b", r"video", r"voice ?over",
    r"translat", r"proofread", r"copywrit", r"article", r"blog (post|writ|comment)", r"social media (content|manag|post)",
    r"photo", r"illustrat", r"book cover", r"kindle", r"resume", r"\bcv\b", r"virtual assistant", r"appointment sett",
    r"lead generation", r"recruit", r"\btutor", r"mentor", r"trainer", r"site verification",
    r"\bexecutive\b", r"coach", r"interview", r"ai training", r"data (label|annotat)", r"youtube", r"tiktok",
    r"instagram", r"image generat", r"animation", r"\bunity\b", r"\bgame\b", r"\bmodel(l)?ing\b", r"\bmanager\b",
    r"\bwriter\b", r"\bnative (english|speaker)", r"\bteacher\b", r"\bmusic\b", r"\bpodcast\b",
]
MONEY_RE = re.compile(
    r"(?:(?P<cur>[$€£])\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s?(?P<k>k)?)"
    r"(?:\s?(?:-|to|–)\s?[$€£]?\s?(?P<b>\d[\d,]*(?:\.\d+)?)\s?(?P<k2>k)?)?"
    r"(?:\s?(?:/|per)\s?(?P<per>hr|hour|h)\b)?", re.I)
FX = {"$": 1.0, "€": 1.08, "£": 1.27}
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


def _any(patterns, text):
    return [p for p in patterns if re.search(p, text, re.I)]


def services_of(strong: str, weak: str = "") -> list[str]:
    """A service counts if it shows up in the title/skill tags (strong), or at least twice,
    via different clues, in the body (weak). One stray word in a long post is not a need."""
    found = []
    for s, pats in SERVICES.items():
        if _any(pats, strong) or len(_any(pats, weak)) >= 2:
            found.append(s)
    # "app" alone is weak: only count mobile if something specific matched too
    if "mobile" in found and not re.search(r"mobile app|\bios\b|android|flutter|react native|app store", f"{strong} {weak}", re.I):
        found.remove("mobile")
    return found


def budget_from_text(text: str) -> tuple[float | None, float | None, bool]:
    """Returns (min_usd, max_usd, hourly)."""
    best = None
    for m in MONEY_RE.finditer(text):
        fx = FX[m["cur"]]
        a = float(m["a"].replace(",", "")) * (1000 if m["k"] else 1)
        b = float(m["b"].replace(",", "")) * (1000 if (m["k2"] or m["k"]) else 1) if m["b"] else a
        lo, hi = sorted((a * fx, b * fx))
        if hi < 5 or hi > 2_000_000:
            continue
        hourly = bool(m["per"])
        cand = (lo, hi, hourly)
        if best is None or (not hourly and best[2]) or hi > best[1]:
            best = cand
    return best if best else (None, None, False)


SKILLS_RE = re.compile(r"\[Skills: ([^\]]*)\]")


def classify(title: str, body: str, source: str) -> dict:
    text = f"{title}\n{body or ''}"
    skills = " ".join(SKILLS_RE.findall(body or ""))
    head = title or ""
    sellers = _any(SELLER, head) or (_any(SELLER, text[:300]) and not _any(BUYER, head))
    buyers = _any(BUYER, text)
    disq = _any(DISQUALIFY, text) + _any(NOT_DEV_TITLE, title or "")
    if source in ("freelancer", "remotive", "wwr", "hn"):
        intent = "contract_job" if source != "freelancer" else "hiring"   # these are listings by buyers
    elif sellers:
        intent = "seller"
    elif buyers:
        intent = "hiring" if re.search(r"\[hiring\]|\[task\]|\bhiring\b|will pay|budget|paid|\$", text, re.I) else "asking"
    else:
        intent = "unclear"
    if skills:
        # Marketplace skill tags are chosen by the buyer: trust them over free text.
        services = services_of(skills)
    else:
        services = services_of(title, body or "")
    return {"intent": intent, "services": services,
            "disqualifiers": disq,
            "emails": EMAIL_RE.findall(text)}


def hours_ago(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600


def score(o: dict, offered: set[str] | None = None) -> tuple[int, str, list[str], dict]:
    """Return (score, tier, reasons, classification) for an opportunity row."""
    c = classify(o["title"] or "", o["body"] or "", o["source"])
    why, s = [], 0
    if c["intent"] == "seller":
        return 0, "X", ["Seller/competitor post"], c
    if c["disqualifiers"]:
        return 0, "X", [f"Disqualified: {c['disqualifiers'][0].strip(chr(92) + 'b')}"], c

    s += {"hiring": 35, "contract_job": 28, "asking": 22, "unclear": 5}[c["intent"]]
    why.append({"hiring": "Hiring now", "contract_job": "Contract/freelance listing",
                "asking": "Asking for help", "unclear": "Unclear intent"}[c["intent"]])

    svc = [x for x in c["services"] if offered is None or x in offered]
    if not svc:
        return max(0, s - 30), "X", why + ["Not a service we sell"], c
    s += min(20, 10 + 5 * (len(svc) - 1))
    why.append("Needs " + ", ".join(svc))

    budget = o.get("budget_usd")
    hourly = False
    if budget is None:
        _, hi, hourly = budget_from_text(f"{o['title']} {o['body'] or ''}")
        budget = hi * (80 if hourly else 1) if hi else None   # ~2 weeks of hours
    if budget is None:
        s += 6
    elif budget >= 3000:
        s += 20; why.append(f"Budget ~${budget:,.0f}")
    elif budget >= 1000:
        s += 16; why.append(f"Budget ~${budget:,.0f}")
    elif budget >= 300:
        s += 10; why.append(f"Budget ~${budget:,.0f}")
    elif budget >= 100:
        s += 3; why.append(f"Small budget ~${budget:,.0f}")
    else:
        s -= 10; why.append(f"Tiny budget ~${budget:,.0f}")

    h = hours_ago(o.get("posted_at"))
    if h is not None:
        if h <= 6: s += 20; why.append(f"Posted {h:.0f}h ago")
        elif h <= 24: s += 15; why.append(f"Posted {h:.0f}h ago")
        elif h <= 72: s += 8; why.append(f"Posted {h / 24:.0f}d ago")
        elif h <= 168: s += 3; why.append(f"Posted {h / 24:.0f}d ago")
        else: s -= 15; why.append(f"Old ({h / 24:.0f}d)")

    comp = o.get("competition")
    if comp is not None and o.get("source") == "freelancer":
        # On marketplaces your odds fall fast with every bid.
        if comp <= 5: s += 12; why.append(f"Only {comp} bids")
        elif comp <= 15: s += 6; why.append(f"{comp} bids")
        elif comp <= 40: s -= 5; why.append(f"{comp} bids")
        elif comp <= 100: s -= 18; why.append(f"Crowded ({comp} bids)")
        else: s -= 30; why.append(f"Saturated ({comp} bids)")
    elif comp is not None:
        if comp <= 5: s += 8; why.append(f"{comp} replies so far")
        elif comp > 40: s -= 5; why.append(f"Busy thread ({comp} replies)")

    if c["emails"] or o.get("contact_email"):
        s += 5; why.append("Direct email in post")
    s = max(0, min(100, s))
    tier = "A" if s >= 65 else "B" if s >= 45 else "C"
    # Hard caps: small money is never a top lead, however fresh.
    if budget is not None and budget < 100:
        tier = "C"
    elif budget is not None and budget < 300 and tier == "A":
        tier = "B"
    return s, tier, why, c
