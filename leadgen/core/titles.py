"""Job titles that make someone a decision-maker, in priority order (used to rank and filter people)."""

DECISION_MAKER_TITLES = [
    "Founder", "Co-Founder", "Owner", "Managing Partner", "General Partner", "Managing Member",
    "Partner", "Managing Director", "Principal", "CEO", "Chief Executive Officer",
    "Chief Investment Officer", "CIO", "CFO", "Chief Financial Officer", "COO",
    "Chief Operating Officer", "CTO", "President", "Head of", "Director",
]

# Roles we never want to pitch: they can't buy.
NON_BUYER_TITLES = [
    "assistant", "intern", "receptionist", "analyst", "associate", "coordinator",
    "administrator", "accountant", "trader", "student", "recruiter",
]


def title_rank(title: str | None) -> int | None:
    """0 = most senior. None = not a decision-maker."""
    t = (title or "").lower()
    if not t or any(w in t for w in NON_BUYER_TITLES) and "partner" not in t and "founder" not in t:
        return None
    for i, kw in enumerate(DECISION_MAKER_TITLES):
        if kw.lower() in t:
            return i
    return None
