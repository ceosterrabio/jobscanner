# NYC and Boston job scanner

[See monitored companies](COVERAGE.md) · [Open the latest results](JOBS.md) · [Run a scan now](https://github.com/ceosterrabio/jobscanner/actions/workflows/scan.yml)

Automatic scans run twice per hour at minutes 17 and 47. Both automatic and manual scans include only openings with a timezone-aware employer publication time within the past two hours. Missing, date-only and update-only timestamps are skipped. An already alerted job ID stays suppressed. Current results can be empty.

For the interactive dashboard, download the latest repository using Code → Download ZIP, extract it and run Start-Scanner.cmd (Windows with Python) or python3 dashboard.py. The dashboard opens directly to your recent results and supports a manual scan.

## Scan now and see the links

On Windows with Python 3 installed, extract the whole ZIP and double-click **Start-Scanner.cmd**. On other computers, extract this folder and run `python3 dashboard.py` (Windows: `py dashboard.py`). Your browser opens the dashboard. Press **Scan now** to refresh the list and click a job title to apply. The local button works without a GitHub login. Keep the terminal open while using it.

On GitHub, open **Actions → Job scanner → Run workflow**, choose the default branch and press **Run workflow**. The completed run summary and [JOBS.md](JOBS.md) contain the matching jobs and application links. Scheduled scans refresh the same list even while your computer is off.

## Turn on scheduled scans and email

1. Extract the ZIP. Open a terminal in the folder containing scanner.py. With Git and the GitHub CLI installed, run the commands below. They publish this starter code in a new public repository under your account. If you already have a public repository, commit the extracted files there instead, including the hidden .github folder.

   ```sh
   gh auth login
   git init -b main
   git add .
   git commit -m "Add NYC and Boston job scanner"
   gh repo create nyc-boston-job-scanner --public --source=. --remote=origin --push
   ```

2. Enable Actions and Issues. Select Watch → Custom → Issues for this repository. In GitHub notification settings enable email for Watching and select your verified destination address. Every completed GitHub scan publishes one summary issue, including when zero jobs match or some boards fail. GitHub handles delivery to subscribers. Local dashboard scans are previews.
3. If both optional Actions secrets ALERT_GMAIL and GMAIL_APP_PASSWORD are configured, the workflow sends the digest directly to that Gmail account instead of opening an issue. Every digest includes newly seen qualifying jobs, coverage and a link to current results.

## Coverage and timing

The schedule requests a run twice per hour at minutes 17 and 47. GitHub can delay or skip scheduled runs under load. Only the default branch is monitored. GitHub may disable schedules after 60 days of public repository inactivity. Re-enable the workflow from Actions if needed. This workflow skips private repositories to avoid consuming billable private runner minutes. Use a standalone public repository that allows Actions to write issues and commit scanner-state.json to its default branch. An organization policy or branch protection rule may restrict those operations.

config.json lists every monitored board. Greenhouse feeds return public listings. The scanner fetches full descriptions for fresh listings. SmartRecruiters feeds supply recent US postings with release timestamps. JPMorgan Chase uses a separate Oracle careers feed. Each scan checks the 100 most recent postings worldwide, including secondary locations. A long gap or unusually large batch of new postings can cause misses on that feed. Only the configured boards are covered.

## Search profile

Both tracks accept a driving route strictly under 91 miles from Lower Manhattan, downtown Boston, East Taunton MA, or Portsmouth NH. Estimated minutes equal road miles × 60 / 70, with no traffic or stops. Locations use municipal reference points and OSRM driving routes on OpenStreetMap data. City-only origin matches use the origin point. Ferry routes are excluded. Unknown locations and unavailable routes cannot qualify. Broad job-board searches supply candidates; the route check determines eligibility. Handshake publishes searchable category pages for Boston and New York. The four-origin commute filter still applies to listings from all sources. Coverage depends on public pages and employer labels.

Finance matches require finance-specific wording in the title or, for finance employers, the department. Entry-level signals include junior or graduate titles, internships, and relevant analyst or associate titles with early-career or zero-to-two-year experience language. Senior titles and recognized requirements of three or more years are excluded. Employer wording varies, and a JPMorgan feed summary may omit eligibility details. The scanner favors explicit evidence and can miss suitable roles.

Biotech matches include research, scientific, clinical, quality, biomanufacturing, regulatory and commercial roles at the configured biotech employers. Experienced individual contributors, including Senior Research Associates and QC Analyst II roles, qualify. Executive, director, and principal titles are excluded. Education and individual prerequisites still need review. Finance roles at biotech companies follow the finance rules.

After upgrading an existing installation, the first scan establishes a fresh baseline under the new profile. Old pending alerts are cleared.

## Customize

Set `title_contains` in config.json to optionally narrow both tracks further. An empty list uses the search profile above. To add a Greenhouse employer, add its board token and display name to `boards`. Include its token in `biotech_boards` for biotech coverage. New boards establish their own baseline. Other hiring platforms require a feed adapter.

## Reliability

The workflow commits seen job IDs and pending alerts before sending issues. Retried deliveries check existing bot-created issues, including closed issues. Keep scanner-state.json and the original issue titles to preserve deduplication. Unavailable boards retain their previous state and are retried on the next run. Unavailable supplementary boards produce a partial-coverage warning. Employer-feed and delivery failures still fail the run.

Run `python3 -m unittest -v` for offline regression tests and `python3 scanner.py preview` for a live read-only check.

## Supplementary job boards

Each scan also checks public Handshake finance and life-sciences listings for Boston and New York, plus public Indeed and LinkedIn finance analyst and biotech searches for the two areas. These are bounded public searches: school-only Handshake postings and additional pages may be missing. LinkedIn detail checks are limited to ten per query. The two-hour posting-time cutoff, role filters and local radius still apply. Relative or date-only timestamps are skipped.

Employer feeds take priority. A board result is compared against all listings returned by the monitored employer feeds, including older ones. A canonical job link or normalized company, title and city can identify a repeat across boards and scans. Differently worded postings can escape matching; distinct requisitions with identical employer, title and city may be grouped. An unavailable or rate-limited board is marked incomplete in reports; accessible sources still contribute results. A board-only result means no equivalent was found in the monitored feeds.

## Finding additional employers

The discovery workflow runs weekly. It cross-references regional BioPharmGuy company directories with the latest dated LastRound AI ATS directory, also checks finance and life-sciences name patterns, verifies their live Greenhouse postings, and enrolls qualifying feeds when a posting identifies a town within the geographic search area. The existing road-distance check still decides which jobs appear in alerts. BioSpace supplements direct company feeds using its published RSS and timestamped job pages, including employers outside config.json.

Initial employer research used regional BioPharmGuy directories and FDIC BankFind branch data alongside live career feeds. Directory and job-board coverage is incomplete, particularly for private companies, employers using unsupported recruiting systems and postings without a precise publication time. The registry counts company feeds, not verified vacancies.

ATS directory credit: [LastRound AI ATS company directory](https://github.com/fyrosofttech/lastroundai-hiring-data/tree/main/ats-directory), CC BY 4.0. The scanner uses it for candidate discovery and validates feeds independently.

Company discovery uses municipal locations throughout the four search areas, including suburbs. The [coverage list](COVERAGE.md) is refreshed with each discovery run. Unsupported recruiting platforms remain gaps; discovering a company is not the same as having a working feed for it.

Finance discovery also checks the explicit `finance_company_names` roster, so names such as Aksia and Man Group do not need industry keywords to qualify. This roster includes discovery targets without supported feeds. Only entries in `boards` are scanned directly. The coverage page separates these groups. Separate campus feeds use the same employer display name as their main feed to support duplicate suppression.

Lonza has a direct Workday adapter for Portsmouth, Boston and Morristown searches, including pagination. Its date-only postings do not qualify for strict two-hour alerts. The coverage list records this limitation and major missing biotech/pharma feeds. The employer registry is not a complete regional industry census.
