# Instructions for AI assistants (Claude Code, Codex, Cursor, etc.)

You are helping someone who is probably **not technical** run this lead scraper on their own computer.
They will talk in plain language ("get me Middle East VC leads"). Your job: run the right command,
wait for it to finish, and hand them the Excel file. Do not change the code unless they ask.

## 0. Which scraper? Decide first, never mix them

| The user talks about... | Scraper | Command prefix |
|---|---|---|
| investment banks, VC, venture capital, private equity, PE, funds, investors, financial firms, family offices, "for the finance guy" | **finance** | `python -m leadgen finance` |
| clients for a developer, websites, automation, SEO, testing, apps, freelance jobs, "people who need a developer" | **dev** | `python -m leadgen dev` |

If it's unclear, ask one question: *"Finance firms (IB/VC/PE) or clients for developer services?"*
The two have separate databases (`data/finance.db`, `data/dev.db`) and export folders
(`exports/finance/`, `exports/dev/`). Never open or edit the other one's files.

## 1. First-time setup (do this once)

Everything below runs from the repository folder.

**Windows**
```powershell
.\setup.bat --name "THEIR NAME" --email THEIR_EMAIL
```
**macOS / Linux**
```bash
chmod +x *.sh && ./setup.sh --name "THEIR NAME" --email THEIR_EMAIL
```
- Ask the user for their name and email first. The SEC (US regulator) requires them in the download
  request header. They are written to `.env` and sent only to sec.gov.
- If Python 3.10+ is missing: on Windows `setup.bat` installs it with winget (then the terminal must be
  reopened and setup run again); on macOS use `brew install python@3.12` or python.org.
- Then verify: `python -m leadgen check` (use the venv's python, see section 2). It must end in `READY.`

### Saving API keys (optional, the user gives them to you)
```
<venv python> -m leadgen setup --set GETLEADS_API_KEY=glb_live_xxx BRAVE_API_KEY=xxx
```
Keys live only in `.env` (git-ignored). Never print them back, never commit `.env`, never put them in code.

## 2. Python path

Always use the project's virtual environment, not the system Python:
- Windows: `.venv\Scripts\python.exe -m leadgen ...`
- macOS/Linux: `.venv/bin/python -m leadgen ...`

(Or the wrappers `finance.bat` / `finance.sh` / `dev.bat` / `dev.sh`, which take the same arguments.)

**Always `cd` into the repository folder before running anything.** `python -m leadgen` reads `.env`,
`data/` and `exports/` from the folder it lives in; running it from elsewhere can create a stray `.env`.

## 3. Finance: turning requests into commands

The standard weekly run (does everything: SEC firms -> fund raises -> websites -> emails -> score -> Excel):
```
<venv python> -m leadgen finance refresh
```
First run: about 15-40 minutes (mostly website crawling), downloads ~50 MB of SEC data into `data/cache/`.
**Run it in the background or with a long timeout (60+ minutes) and wait for it.** Don't kill it early;
if it is interrupted, everything fetched so far is saved and re-running continues.

| User says | Command |
|---|---|
| "get me leads" / "update the list" / "weekly run" | `finance refresh` |
| "Middle East" / "Gulf" / "UAE, Saudi..." | `finance refresh --region middle_east` |
| "Europe" / "UK" | `finance refresh --region europe_uk` |
| "US" / "America" | `finance refresh --region us` |
| "only VC" / "only PE" | add `--type vc` or `--type pe` |
| "only Dubai/UAE" / one country | `finance export --country "United Arab Emirates"` (after a refresh) |
| "investment banks" | needs GetLeads (paid): see below. SEC data has VC/PE advisers, not banks. |
| "just give me the Excel again" | `finance export` (add `--region` / `--type` / `--country` as asked) |
| "more leads, include weaker ones" | `finance export --tier A B C` |
| "include risky emails" | `finance export --include-risky` |
| "how many do we have?" | `finance stats` |
| "this person unsubscribed / bounced" | `finance suppress email@x.com` (or a whole domain) |
| "crawl more websites" | `finance enrich --tier A B --limit 1000` then `finance find-emails` then `finance score` then `finance export` |

Regions: `us`, `middle_east` (UAE, Saudi Arabia, Qatar, Kuwait, Bahrain, Oman, Israel, Jordan, Lebanon,
Egypt, Turkey, Iraq), `europe_uk` (UK + 29 European countries). Exact lists: `leadgen/finance/presets.py`.

### If the Call List is small or empty for Middle East / Europe
That is expected with free data only: the SEC covers US firms and foreign firms raising from US investors.
Explain this plainly, show them the **Fresh Raises** and **Firms** sheets, then offer the free GetLeads count
(below) so they can decide whether to buy credits. Don't invent leads or loosen filters silently.

### Paid source: GetLeads (ask before spending)
Investment banks, and most Middle East / Europe firms that don't file with the US SEC, come from GetLeads.
It costs credits (about 1 credit per contact). **Always run the free count first, tell the user the number,
and get a yes before running the paid search.**
```
<venv python> -m leadgen finance getleads-count --type ib --region middle_east --per-country   # free
<venv python> -m leadgen finance getleads --type ib --region middle_east --max-rows 200        # paid, after yes
```
`--max-rows` caps the spend. Then `finance score` and `finance export`.

### What the user gets
`exports/finance/finance-leads-<filter>-<date>.xlsx`, newest file = latest. Tell them the full path and:
- **Call List**: who to call/email first: decision-makers only, A/B tier, with the reason to call
  (e.g. "Raising $5M for Fund II, 30 days ago") and a link to the SEC filing as proof.
- **Fresh Raises**: funds that raised money in the last 6 months, with phone and named officers.
- **Firms**: every matching firm with its score.

Tier A = call today, B = good, C = on file. Email status: `valid`, `found_on_site` and `pattern_confirmed`
are safe to send; `guessed` must be verified first and is not on the Call List.

## 4. Dev: turning requests into commands

```
<venv python> -m leadgen dev run                           # fetch all sources, score, Excel
<venv python> -m leadgen dev run --service automation ai   # only some services
<venv python> -m leadgen dev mark contacted 123            # track outreach (id from the Excel)
<venv python> -m leadgen dev stats
```
Services: `web ecommerce automation ai seo testing mobile`. Output: `exports/dev/dev-leads-*.xlsx`
(Hot 48h, Open 7d, Skipped). Takes 3-8 minutes. Leads go stale fast; best run 2-3 times a day.
Reddit needs `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` in `.env`; without them it is skipped.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `python` not found / Microsoft Store opens | Python not installed or not on PATH: rerun `setup.bat` (winget) or install from python.org with "Add to PATH" ticked, reopen terminal |
| `No module named ...` | You used system python. Use `.venv` python, or rerun setup |
| `Error: X not set in .env` | That step needs an optional key. Skip it or ask the user for the key and save with `setup --set` |
| SEC returns 403 | SEC contact missing/placeholder: `setup --name ... --email ...` |
| Run seems stuck | Website crawling is slow and normal. Check that output still appears; wait |
| `database is locked` | Another run is still going. Wait for it or close it; never run two at once |
| Excel won't open / file in use | Close the old Excel window; a new timestamped file is written each export |
| Need to start fresh | Delete `data/finance.db` (keeps `data/cache` downloads). Ask the user first: this deletes their history and suppression list |

## 6. Rules
- Never commit or upload `data/`, `exports/` or `.env`. They hold personal data and keys (already git-ignored).
- Don't run finance and dev at the same time on a weak laptop; one after the other is fine.
- Don't spend GetLeads credits without the user's yes.
- Cold outreach must include the sender's real name, an unsubscribe line, and suppress anyone who says stop.
- To update to the latest version of this tool: `git pull`, then rerun the setup script.
