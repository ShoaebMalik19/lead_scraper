# Lead Scraper — Research Report
_Researched 2026-12-10. Star counts and last-push dates were pulled live from the GitHub API._

Two products, one shared engine:
- **A. Dev-services leads.** People and businesses who need websites, automation, SEO or testing, ideally ones that are asking for it right now.
- **B. Finance leads for your friend.** Small IB / VC / PE firms (1–50 staff) in the US, the Middle East, and Europe/UK.

---

## 0. Reality check (read first)

| Fact | What it means |
|---|---|
| Your finance filters match **~18,100 firms** in total: US IB 3,008 · US VC/PE 7,044 · Middle East IB+VC/PE 926 · Europe/UK IB+VC/PE 7,166 (free GetLeads count, LinkedIn industry data) | With 3–5 decision-makers per firm, that's **~55k–90k contacts**, not lakhs. Better data beats more data here. |
| LinkedIn lists VC and PE as **one industry** ("Venture Capital and Private Equity Principals") | To split VC from PE you need description keywords or SEC Form ADV fund types (see §3). |
| "Lakhs" is realistic for **Track A** | Google Maps alone has millions of small businesses, and many have no or weak websites. |
| LinkedIn and Instagram actively block scrapers. Logged-in scraping risks bans (account and IP) and breaks their ToS | Use LinkedIn data through providers (GetLeads, AI Ark, Apollo, which you already have connected) or public registries. Use scraping libraries only lightly. |
| GDPR (EU/UK) and UAE PDPL apply to personal emails of EU/UK/ME people. CAN-SPAM applies in the US | B2B cold email is allowed under "legitimate interest" if each email has an unsubscribe link, a real sender, and is relevant. Keep a suppression list. |

---

## 1. Best GitHub repos, by platform

### Google Maps (biggest volume source for Track A)
| Repo | ★ | Last push | Notes |
|---|---|---|---|
| [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper) | 8.7k | 2026-12 | **Top pick.** Go, MIT. CLI + web UI + REST API, `-email` flag crawls each site for emails. ~120 places/min. Docker-ready. |
| [omkarcloud/google-maps-scraper](https://github.com/omkarcloud/google-maps-scraper) | 4.0k | 2026-12 | 50+ fields incl. emails and socials. Python. Good second option. |
| [Mahanaicoach/google-maps-scraper-kit](https://github.com/Mahanaicoach/google-maps-scraper-kit) | 2.8k | 2026-12 | Lead-gen focused, email and phone extraction. |
| [userisaziz/google-maps-leads-scraper](https://github.com/userisaziz/google-maps-leads-scraper) | 294 | 2026-12 | Scans an area tile by tile, so it doesn't stop at Google's 120-result cap. Good idea to copy. |

### LinkedIn
| Repo | ★ | Last push | Notes |
|---|---|---|---|
| [stickerdaniel/linkedin-mcp-server](https://github.com/stickerdaniel/linkedin-mcp-server) | 4.4k | 2026-12 | Apache-2.0. Profiles, companies, jobs via your session. Low volume, high quality. Good for enriching a few hundred top leads. |
| [joeyism/linkedin_scraper](https://github.com/joeyism/linkedin_scraper) | 4.7k | 2026-12 | GPL-3. Selenium/Playwright, person and company pages. |
| [speedyapply/JobSpy](https://github.com/speedyapply/JobSpy) | 5.0k | 2026-11 | MIT. **Jobs** from LinkedIn, Indeed, Glassdoor, ZipRecruiter, Naukri. Companies hiring "web developer / QA / SEO" are warm leads for contract work. |
| [m8sec/CrossLinked](https://github.com/m8sec/CrossLinked) | 1.7k | 2024-11 | Finds employee names via Google/Bing `site:linkedin.com` without logging in. Pair with email permutation. |
| [initstring/linkedin2username](https://github.com/initstring/linkedin2username) | 1.9k | 2026-05 | Employee names to email patterns. |

> **Recommendation:** don't build the LinkedIn search for Track B yourself. Your **GetLeads / AI Ark / Apollo** connectors already do exactly the pasted filter (industry + country + size) with emails. Use the scrapers only to fill gaps.

### Instagram
| Repo | ★ | Last push | Notes |
|---|---|---|---|
| [instaloader/instaloader](https://github.com/instaloader/instaloader) | 14.1k | 2026-12 | MIT. Profiles, hashtags, locations, bios. Bio emails and the "business email" field are where leads come from. |
| [subzeroid/instagrapi](https://github.com/subzeroid/instagrapi) | 7.3k | 2026-12 | Private-API client. More data (public contact email/phone for business accounts) but needs a throwaway account plus proxies. |

Use case: hashtag/location searches (e.g. `#smallbusiness #dubaibusiness #shopifystore`) give business accounts whose bio has no website or a link-in-bio only, which are prospects for website work.

### X / Twitter (intent: "looking for a developer")
| Repo | ★ | Last push | Notes |
|---|---|---|---|
| [d60/twikit](https://github.com/d60/twikit) | 4.8k | 2026-03 | No API key, internal API. Search tweets by keyword. |
| [Altimis/Scweet](https://github.com/Altimis/Scweet) | 1.7k | 2026-12 | Actively maintained. Tweets, profiles, followers. |
| ~~twintproject/twint~~ | 16k | archived | Dead. Don't use. |

### Reddit (best free **intent** source)
| Repo | ★ | Notes |
|---|---|---|
| [praw-dev/praw](https://github.com/praw-dev/praw) | 4.3k | Official API wrapper. Free tier covers keyword monitoring. **Use this.** |
| [JosephLai241/URS](https://github.com/JosephLai241/URS) | 1.1k | Bulk subreddit and keyword scraping. |
| [zarif98/Reddit-Scraper-with-Push-Notifications](https://github.com/zarif98/Reddit-Scraper-with-Push-Notifications) | 29 | Keyword monitor plus Discord/Slack alerts. Nice pattern to copy. |

Subreddits: r/forhire (`[Hiring]` tag, budget required), r/slavelabour, r/jobbit, r/smallbusiness, r/Entrepreneur, r/shopify, r/webdev, r/SEO, r/automation, r/startups, r/SaaS.

### Freelance marketplaces
| Repo | ★ | Notes |
|---|---|---|
| [roperi/UpworkScraper](https://github.com/roperi/UpworkScraper) | 70 | Upwork best-matches jobs. Upwork bans aggressive bots, so use it for **alerts**, not bulk. |
| [omkarcloud/upwork-scraper](https://github.com/omkarcloud/upwork-scraper) | 5 | New, jobs + clients. |
| **[HackerNews/API](https://github.com/HackerNews/API)** (official) | 13.5k | Monthly "Who is hiring?" and "Freelancer? Seeking freelancer?" threads. Free, legal, high-quality tech buyers. |

### Email finding and verification (the step that turns names into leads)
| Repo | ★ | Notes |
|---|---|---|
| [reacherhq/check-if-email-exists](https://github.com/reacherhq/check-if-email-exists) | 10.6k | **Top pick.** Rust, SMTP verify without sending, Docker HTTP API. Needs a server with **port 25 open** (most home ISPs and AWS block it; use Hetzner/OVH). |
| [AfterShip/email-verifier](https://github.com/AfterShip/email-verifier) | 1.7k | Go library. Syntax, MX, disposable, role-based, SMTP. |
| [laramies/theHarvester](https://github.com/laramies/theHarvester) | 18.6k | Pulls emails/names for a domain from search engines and public sources. |
| [Josue87/EmailFinder](https://github.com/Josue87/EmailFinder) | 429 | Emails for a domain via search engines. |

Pattern: name + domain, then permutations (`first@`, `first.last@`, `flast@`…), then Reacher verify. Catch-all domains stay "risky".

### Generic crawling engines (to scrape any site: directories, registries, company websites)
| Repo | ★ | Use |
|---|---|---|
| [D4Vinci/Scrapling](https://github.com/D4Vinci/Scrapling) | 109k | Adaptive scraper with built-in stealth fetchers. Great default for Python. |
| [unclecode/crawl4ai](https://github.com/unclecode/crawl4ai) | 89k | LLM-friendly crawling. Turns company sites into clean markdown for AI scoring. |
| [scrapy/scrapy](https://github.com/scrapy/scrapy) | 66k | Mass crawling of registries and directories. |
| [apify/crawlee](https://github.com/apify/crawlee) | 27k | Node.js equivalent with queues and proxy rotation built in. |
| [ScrapeGraphAI/Scrapegraph-ai](https://github.com/ScrapeGraphAI/Scrapegraph-ai) | 33k | "Extract X from this page" with an LLM. |
| [daijro/camoufox](https://github.com/daijro/camoufox) / [nodriver](https://github.com/ultrafunkamsterdam/nodriver) | 14k / 5k | Anti-detection browsers for hard sites. |

### Outreach and CRM (what you do with the leads)
- [knadh/listmonk](https://github.com/knadh/listmonk) (24.6k★): self-hosted mailer. It's for newsletters, not cold email; for cold email use Instantly/Smartlead with warmed inboxes.
- [twentyhq/twenty](https://github.com/twentyhq/twenty) (62k★): open-source CRM to store and track leads.

---

## 2. Track A — where people are *actively searching* for dev services

Ranked by intent (how likely they are to buy now):

1. **Reddit `[Hiring]` posts plus keyword monitoring** (PRAW). "need a website", "looking for developer", "shopify expert", "automate", "zapier help", "SEO help".
2. **HN "Freelancer? Seeking freelancer?" and "Who is hiring"** (official API).
3. **X/Twitter keyword search** (twikit/Scweet). "looking for a web developer", "need a dev", "anyone know a good SEO".
4. **Job boards via JobSpy.** Companies posting "contract", "freelance", "part-time web developer / QA / automation". Pitch them a contractor instead of a hire.
5. **Upwork/Freelancer alerts.** Keep the volume low (bans). Treat as a notification feed.
6. **Signal-based "silent need"** (volume, not intent). Google Maps businesses with:
   - no website, or a website that fails basic checks (no HTTPS, not mobile-friendly, slow, old copyright year, missing meta tags). Detect with Lighthouse/PageSpeed API or [lissy93/web-check](https://github.com/lissy93/web-check).
   - This is the only source that realistically reaches **lakhs** of leads.
7. **Newly funded startups** (SEC Form D, Companies House SH01 filings). They just got money and need product built.

Each lead gets an **AI score** (Claude reads the post or website and rates fit, urgency and budget 0–100), so you only contact the top ones.

---

## 3. Track B — finance firms (your pasted filters)

### Fastest path: providers you're already connected to
| Connector | Can do your filter? | Notes |
|---|---|---|
| **GetLeads** (connected) | ✅ industry + HQ country + size band, plus emails | Counting is free. Searching/exporting uses credits (986 left). |
| **AI Ark** (connected) | ✅ company + people search, email finder | |
| **Apollo.io** (connector present) | ✅ same filters, the classic tool | |

Flow: company search (your filters) → decision-makers (Founder, Managing Partner, Partner, Principal, MD, CFO, COO) → verified email → CSV/CRM.

### Free official sources (legal, bulk, very accurate)
| Region | Source | What you get |
|---|---|---|
| 🇺🇸 US | **SEC Form ADV** (registered + exempt reporting advisers, monthly data on sec.gov). Schedule D 7.B.(1) tags each private fund as **venture capital / private equity / hedge** | Every US VC/PE manager, AUM, address, phone, website, key people. **Splits VC from PE cleanly.** |
| 🇺🇸 US | **SEC Form D** data sets ([sec.gov/dera/data/form-d](https://www.sec.gov/dera/data/form-d)) | Funds raising money, with "related persons" (GPs, managing members). |
| 🇺🇸 US | **FINRA BrokerCheck** | Broker-dealers, i.e. boutique investment banks. |
| 🇬🇧 UK | **Companies House API** (free key) + bulk snapshot; SIC **64303** (VC), 64209/64999/66300 | Company, officers (directors' names), address. |
| 🇬🇧 UK | **FCA Register** | Authorised firms (corporate finance permissions = boutique IBs). |
| 🇦🇪 UAE | **DFSA public register** (DIFC), **FSRA register** (ADGM) | Every licensed firm in Dubai/Abu Dhabi financial centres, with individuals. |
| 🇸🇦 KSA | **CMA authorised persons list** | Licensed IB and asset-management firms. |
| 🇪🇺 EU | National regulators (BaFin, AMF, AFM, CSSF…) + ESMA registers | Licensed firms per country. |

Then: registry firm → website (crawl4ai) → team page names → email permutation → Reacher verify.

---

## 4. Recommended architecture (combine the best pieces)

```
                ┌──────────── SOURCES (plugins) ────────────┐
 Track A:  gosom-maps · PRAW reddit · HN API · twikit · JobSpy · instaloader
 Track B:  GetLeads/AI Ark/Apollo API · SEC ADV/Form D · Companies House · DFSA/FSRA/CMA
                └───────────────────┬────────────────────────┘
                                    ▼
                 Normalizer  →  Postgres (companies, people, signals)
                                    ▼
           Enrichment: crawl4ai site crawl → emails/socials/team page
                       email permutation → Reacher SMTP verify
                       website audit (PageSpeed) for Track A
                                    ▼
           AI scoring (Claude): fit · intent · urgency · budget → 0-100
                                    ▼
        Dedupe + suppression list → CSV export / CRM (Twenty) / cold-email tool
                                    ▼
                   Web dashboard: filters, saved searches, scheduled runs
```

**Stack:** Python (FastAPI + Celery/RQ workers) · Postgres · Redis · Docker Compose · gosom (Go) as a sidecar service · Reacher as a sidecar · a small VPS with port 25 open (Hetzner ~€5–10/mo) · residential proxies only for Instagram/X.

Two separate "workspaces" in one app (**Dev Leads** and **Finance Leads**) share the engine; each has its own sources, scoring prompt and export.

---

## 5. Build order (suggested)
1. Core: DB schema, plugin interface, CSV export.
2. Track B via GetLeads/Apollo API (fastest real results) + SEC ADV importer.
3. Email pipeline: permutation + Reacher.
4. Track A: gosom Maps + website audit scoring (volume).
5. Intent monitors: Reddit + HN + X with Discord/Telegram alerts.
6. AI scoring + dashboard.
7. UK/UAE registries, Instagram.

---

## Sources
- GitHub API (stars and activity for every repo above, fetched 2026-12-10)
- GetLeads `count_companies` (free counts for your filters)
- [SEC Form D data sets](https://www.sec.gov/dera/data/form-d) · [sec-api.io Form ADV private funds](https://sec-api.io/api-reference/form-adv-private-funds) · [AngelList on Form ADV / ERAs](https://angellist.com/learn/form-adv)
- [Companies House API](https://developer.company-information.service.gov.uk/) · [SIC 64303 listing](https://uksponsors.com/industry/64303-venture-and-development-capital)
- [DFSA public register](https://www.dfsa.ae/ar/public-register/firms)
- [Scrapfly: best lead scraping tools](https://scrapfly.io/blog/posts/best-lead-scraping-tools) · [Apify: best lead scraping tools 2026](https://blog.apify.com/best-lead-scraping-tools/) · [ProductHunt: Google Maps scrapers ranked](https://www.producthunt.com/p/mapsharvest/best-google-maps-scrapers-in-2026-ranked-compared)
- [Fueler: subreddits where freelancers get projects](https://www.fueler.io/blog/subreddits-where-freelancers-are-getting-real-projects) · [DEV: freelance leads from HN data](https://dev.to/brad_20095bd4959b60ad2335/how-i-find-high-quality-freelance-leads-using-hn-data-1m7h)
