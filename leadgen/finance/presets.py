"""The search presets from the brief: 3 industries x 3 regions, 1-50 employees.

Middle East and Europe/UK run country by country, as requested.
"""

INDUSTRIES = {
    # LinkedIn has one industry for VC and PE, so they're split by description keywords.
    "investment_banking": {
        "linkedin_industries": ["Investment Banking"],
        "keywords": None,
    },
    "venture_capital": {
        "linkedin_industries": ["Venture Capital and Private Equity Principals"],
        "keywords": "venture capital,venture,seed,early-stage,early stage,startups",
    },
    "private_equity": {
        "linkedin_industries": ["Venture Capital and Private Equity Principals"],
        "keywords": "private equity,buyout,growth equity,lower middle market,middle market",
    },
}

REGIONS = {
    "us": ["United States"],
    "middle_east": [
        "United Arab Emirates", "Saudi Arabia", "Qatar", "Kuwait", "Bahrain", "Oman",
        "Egypt", "Jordan", "Lebanon", "Israel", "Turkey", "Iraq",
    ],
    "europe_uk": [
        "United Kingdom", "Ireland", "Germany", "France", "Netherlands", "Belgium",
        "Luxembourg", "Switzerland", "Austria", "Spain", "Portugal", "Italy",
        "Sweden", "Norway", "Denmark", "Finland", "Iceland", "Poland", "Czech Republic",
        "Hungary", "Romania", "Greece", "Estonia", "Latvia", "Lithuania", "Monaco",
        "Malta", "Cyprus", "Jersey", "Guernsey",
    ],
}

COMPANY_SIZES = ["1 to 10", "11 to 50"]
MAX_EMPLOYEES = 50

# Who to contact at each firm, in priority order.
DECISION_MAKER_TITLES = [
    "Founder", "Co-Founder", "Managing Partner", "General Partner", "Partner",
    "Managing Director", "Principal", "CEO", "Chief Executive Officer",
    "Chief Investment Officer", "CIO", "CFO", "COO", "President", "Head of",
    "Director",
]
SENIORITY = ["c-level", "vp", "director"]


def all_searches():
    """Yield (industry_key, region_key, country) for every search in the brief."""
    for ind in INDUSTRIES:
        for region, countries in REGIONS.items():
            for country in countries:
                yield ind, region, country


def region_of(country: str) -> str:
    for region, countries in REGIONS.items():
        if country in countries:
            return region
    return "other"
