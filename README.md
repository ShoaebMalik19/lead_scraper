# Lead Scraper

Two separate lead engines in one codebase. They share plumbing (crawler, email finder, Excel
writer) but **never share data**: each has its own database, commands and export folder.

| | Finance | Dev |
|---|---|---|
| Finds | Small IB / VC / PE firms and their decision-makers | Businesses and people who need dev, automation, SEO, testing |
| Command | `python -m leadgen finance <cmd>` | `python -m leadgen dev <cmd>` |
| Database | `data/finance.db` | `data/dev.db` |
| Exports | `exports/finance/` | `exports/dev/` |
| Code | `leadgen/finance/` | `leadgen/dev/` |

Shared code lives in `leadgen/core/` and has no idea which scraper is calling it.

## Setup (Windows, once)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # then fill in the keys you have
```

---

## Finance scraper

**Quality over volume.** A lead only reaches the call list when the firm matches the brief, has a
fresh reason to talk *now*, and we can reach a decision-maker.

### Where the leads come from
| Source | What it gives | Cost |
|---|---|---|
| SEC Form ADV (monthly) | Every SEC-registered and exempt VC/PE adviser: VC vs PE flag, headcount, private-fund AUM, phone, website, filing dates. Includes UK, Israel, UAE, EU firms advising US investors. | free |
| SEC Form D (quarterly) | **Funds raising money right now**: fund name, amount sold vs target, investor count, filing date, and the named officers with titles. SPVs and platform vehicles are filtered out. | free |
| Firm websites | Team pages → names, titles, published emails, the firm's email pattern | free |
| GetLeads API | LinkedIn-based search with the brief's exact filters (industry + HQ country + 1-50 staff + seniority + work email). Needed for **investment banks** and non-US firms. | credits |
| Companies House | UK firms by SIC code + directors | free key |
| Brave Search API | Finds websites for firms known only from a filing (verified against the homepage) | free tier |

### What "quality" means here (`leadgen/finance/score.py`)
Every firm gets a **score (0-100)**, a **tier**, and a plain-English **why**:

- **Fresh raise**: Form D in the last 90 / 180 / 365 days (+35 / +25 / +12)
- **New firm**: registered in the last 2 years (+15). New managers have no back office yet.
- **Right size**: ≤50 employees (+15); bigger firms are pushed down (−40)
- **Sweet-spot AUM**: $5M–$2B (+10)
- **Alive**: no filing in 18 months (−20), website down (−15), no mail server (−20)
- **Reachable**: a decision-maker's email is confirmed (+15)

Tier **A** ≥ 70 (call today) · **B** ≥ 50 (sequence) · **C** (keep on file)

Example *why*: `Raising $5.0M for NVP View LP (2026-09-08, 93d ago); New firm (registered 2026-08-05); 6 employees; $281M in private funds`

### The export (`exports/finance/*.xlsx`)
- **Call List**: decision-makers only (Founder, Managing Partner, Partner, MD, C-level; no analysts or assistants), max 3 per firm, tiers A and B, only emails we can stand behind. Each row has the reason to call and a link to the SEC filing.
- **Fresh Raises**: every VC/PE fund raise in the last 180 days with the firm's phone and named officers. Good for phone outreach even where no email is known.
- **Firms**: all firms with tier, score and reasons.

### Email statuses (best → worst)
| status | meaning | on call list |
|---|---|---|
| `valid` | SMTP-verified (Reacher) | ✅ |
| `provider_valid` | verified by GetLeads | ✅ |
| `found_on_site` | published on the firm's own website | ✅ |
| `pattern_confirmed` | built from the pattern the firm uses for its other published addresses | ✅ |
| `risky` / `provider_catch_all` | server accepts anything | only with `--include-risky` |
| `guessed` | common pattern, unverified | ❌ verify first |

### Commands
```powershell
# Everything in one go: filings -> websites -> emails -> score -> Excel
.venv\Scripts\python -m leadgen finance refresh
.venv\Scripts\python -m leadgen finance refresh --region middle_east --type vc

# Step by step
.venv\Scripts\python -m leadgen finance sec                       # firms (Form ADV)
.venv\Scripts\python -m leadgen finance formd --quarters 2        # who is raising (Form D)
.venv\Scripts\python -m leadgen finance find-domains --limit 200  # websites for filing-only firms (Brave key)
.venv\Scripts\python -m leadgen finance enrich --tier A B --limit 500
.venv\Scripts\python -m leadgen finance find-emails
.venv\Scripts\python -m leadgen finance export --region us --type pe
.venv\Scripts\python -m leadgen finance stats

# The brief's 9 searches via GetLeads (investment banks need this)
.venv\Scripts\python -m leadgen finance getleads-count --type ib --region middle_east --per-country   # free
.venv\Scripts\python -m leadgen finance getleads --type ib --region us --max-rows 200                # ~1 credit/contact

# Unsubscribes / bounces: never exported again
.venv\Scripts\python -m leadgen finance suppress john@firm.com badfirm.com
```
`--type`: `ib` · `vc` · `pe`  `--region`: `us` · `middle_east` · `europe_uk` (lists in `leadgen/finance/presets.py`)

Run `refresh` weekly: Form ADV updates monthly, Form D quarterly, and websites are re-crawled after 60 days.

---

## Dev scraper

**Intent first.** Only people who are asking for dev work *right now*, scored on how winnable the job is.

### Sources
| Source | What it gives | Key |
|---|---|---|
| Freelancer.com API | Live projects with budget, bid count, buyer country, skill tags | none |
| Hacker News | Contract/freelance posts from the monthly "Who is hiring", plus "looking for a developer" asks | none |
| Remotive + We Work Remotely | Remote contract / freelance / part-time dev roles (full-time skipped) | none |
| Reddit | r/forhire, r/smallbusiness, r/shopify, r/SEO, r/n8n... and site-wide "need a website" searches | free Reddit app (`REDDIT_CLIENT_ID/SECRET`) |

### Scoring (`leadgen/dev/classify.py`, plain lists you can edit)
- **Intent**: hiring now (+35), contract listing (+28), asking for help (+22). Seller and "for hire" posts are dropped.
- **Fit**: matches what you sell: `web` `ecommerce` `automation` `ai` `seo` `testing` `mobile`. Marketplace skill tags are trusted over free text. Non-dev work (sales, data entry, video, writing, CAD...) is dropped.
- **Money**: budget ≥ $3k (+20) down to tiny budgets (−10). Under $100 is never above C.
- **Freshness**: ≤6h (+20), ≤24h (+15), ≤3d (+8), older than a week (−15).
- **Competition**: ≤5 bids (+12), 100+ bids (−30).
- Equity-only, rev-share, unpaid, homework and full-time W-2 posts are disqualified.

Tier **A** ≥ 65 (reply within the hour) · **B** ≥ 45 · **C** · **X** (skipped, with the reason)

### Commands
```powershell
.venv\Scripts\python -m leadgen dev run                          # fetch all -> score -> Excel (run a few times a day)
.venv\Scripts\python -m leadgen dev run --service automation ai  # only what you want to sell today
.venv\Scripts\python -m leadgen dev fetch --source freelancer hn
.venv\Scripts\python -m leadgen dev score                        # re-score after editing classify.py
.venv\Scripts\python -m leadgen dev mark contacted 123 456       # track outreach (contacted/replied/won/lost/skip)
.venv\Scripts\python -m leadgen dev stats
```
Export (`exports/dev/*.xlsx`): **Hot 48h** · **Open 7d** · **Skipped** (what was thrown out and why, for tuning).

---

## Staying legal and deliverable
- Every cold email: real sender name and address, an unsubscribe line, a relevant offer (CAN-SPAM, GDPR legitimate interest, UAE PDPL).
- `suppress` anyone who says stop, the same day.
- Send from a separate warmed domain, 30–50 emails per inbox per day.
- To verify `guessed` emails, run [Reacher](https://github.com/reacherhq/check-if-email-exists) on a VPS with outbound port 25 and set `REACHER_URL`.

## Layout
```
leadgen/
  cli.py                 entry point: picks the workspace, opens only its database
  core/                  shared: config, db, util, titles, export, enrich/{website,email_finder,patterns,domains}
  finance/               finance only: presets, score, export, cli, sources/{sec_adv,sec_formd,getleads,companies_house}
  dev/                   dev only
```
