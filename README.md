# Lead Scraper

Two separate lead tools in one download. Pick the one you need: they never mix.

| | **Finance** | **Dev** |
|---|---|---|
| Finds | Small investment banks, VC and PE firms (1-50 staff) in the US, Middle East, Europe/UK, and the decision-makers to call | People and businesses asking for a developer right now (websites, automation, SEO, testing, apps) |
| Run it | double-click `finance.bat` (Mac: `./finance.sh`) | double-click `dev.bat` (Mac: `./dev.sh`) |
| Excel appears in | `exports/finance/` | `exports/dev/` |

Everything runs on **your own computer**. Nothing is uploaded anywhere. Free to run: the optional paid
add-ons are clearly marked.

---

## Quick start: no technical skills needed (10 minutes, once)

### Step 1: Download it
- **Easiest:** on the GitHub page click the green **Code** button, then **Download ZIP**. Unzip it somewhere
  simple, like `Documents\lead_scraper`.
- Or, if you have Git: `git clone https://github.com/ShoaebMalik19/lead_scraper.git`

### Step 2: Set it up
- **Windows:** open the folder and double-click **`setup.bat`**.
  - If Python is missing it installs it for you. Then close the window and double-click `setup.bat` again.
  - It asks for your **name and email**. The US SEC requires this to download its data. It is sent only to sec.gov.
- **Mac:** open Terminal in the folder and run `chmod +x *.sh && ./setup.sh`.

It ends with `READY.` If it says `NOT READY`, the lines marked `FAIL` say exactly what to fix.

### Step 3: Get leads
- **Finance:** double-click **`finance.bat`** (Mac: `./finance.sh`). It takes about 15-40 minutes; leave it running.
  When it's done the folder with your Excel file opens by itself.
- **Developer clients:** double-click **`dev.bat`** (Mac: `./dev.sh`). Takes a few minutes.

Run finance **once a week**; dev **2-3 times a day**, because those posts go stale within hours.

---

## Prefer to just ask an AI? (Claude Code, Codex, Cursor...)

Open the folder in your AI coding assistant and paste this:

> Read AGENTS.md in this folder and set this project up for me on this computer. My name is ____ and my
> email is ____ (only for the SEC download header). Then get me **finance** leads for ____
> (e.g. "VC and PE firms in the Middle East" / "all regions") and tell me where the Excel file is and
> who I should call first. Ask me before spending any paid credits.

The AI finds full instructions in [`AGENTS.md`](AGENTS.md): which command matches which request,
how long each step takes, and how to fix common errors. Other things you can simply say:
- *"Update my finance leads"* / *"only Europe and UK"* / *"only private equity"* / *"only Dubai"*
- *"Give me the Excel again but include weaker leads too"*
- *"This person asked not to be contacted: john@firm.com"*
- *"Add my API key: ..."* (saved privately in `.env` on your computer only)

---

## Reading the finance Excel

| Sheet | What it is | What to do |
|---|---|---|
| **Call List** | Founders, partners, MDs and C-level people at the best-matching firms, with a checked email and the **reason to call now** (e.g. *"Raising $5M for Fund II, 30 days ago; new firm; 6 employees"*) plus a link to the official filing as proof | Start at the top. Tier **A** = call today, **B** = this week |
| **Fresh Raises** | Funds that raised money in the last 6 months, with the firm's phone and the named officers | Great for phone calls, even where no email is known |
| **Firms** | Every matching firm, with its score and reasons | Background research and filtering |

A new file is created on every run (the date is in the name), so old ones are never overwritten.

**Honest coverage note:** the free data comes from the US SEC, so it's strongest for **US VC/PE firms**,
plus foreign firms that raise money from US investors. Most **investment banks** and many Middle East / Europe
firms only come through the optional **GetLeads** add-on below.

## Optional add-ons (more leads)

Each one is optional. Add a key by asking your AI (*"save my Brave key: ..."*) or run:
`.venv\Scripts\python -m leadgen setup --set BRAVE_API_KEY=your_key` (Mac: `.venv/bin/python ...`).
`python -m leadgen check` shows which ones are switched on.

| Key | Unlocks | Cost | Get it |
|---|---|---|---|
| `GETLEADS_API_KEY` | Investment banks and non-US firms with verified work emails; the brief's exact filters (industry x country x 1-50 staff) | paid credits (~1 per contact; counting is free) | app.getleads.io, then API keys |
| `BRAVE_API_KEY` | Finds websites for firms known only from a filing, which means more emails | free tier (2,000/month) | brave.com/search/api |
| `COMPANIES_HOUSE_API_KEY` | UK firms and their directors | free | developer.company-information.service.gov.uk |
| `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | Dev only: Reddit posts from people needing a developer | free | reddit.com/prefs/apps, create a "script" app |

## Updating to the newest version
Downloaded the ZIP? Download it again and copy your old `data` folder and `.env` file into the new folder.
Used git? Run `git pull`, then `setup.bat` again. Your leads and settings are kept either way.

## Privacy and safety
- Your leads (`data/`, `exports/`) and keys (`.env`) stay on your computer and are never uploaded, even if you push to GitHub (they're git-ignored).
- When someone asks not to be contacted: `finance.bat suppress their@email.com`. They will never appear in an export again.

---

# Reference (details for the curious and for AI assistants)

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
