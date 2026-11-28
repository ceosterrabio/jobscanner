# NYC and Boston job scanner

[Open the latest results](JOBS.md) · [Run a scan now](https://github.com/ceosterrabio/jobscanner/actions/workflows/scan.yml)

Automatic scans run hourly at minute 17. Both automatic and manual scans include only openings with a timezone-aware employer publication time within the past two hours. Missing, date-only and update-only timestamps are skipped. An already alerted job ID stays suppressed. Current results can be empty.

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

2. In the repository open **Settings → Secrets and variables → Actions → New repository secret**. Create `ALERT_GMAIL` with your Gmail address and `GMAIL_APP_PASSWORD` with a Google app password generated for that same account. The scanner sends from that account to its own inbox. Enter these only in GitHub secrets. To generate an app password, enable Google 2-Step Verification and open https://myaccount.google.com/apppasswords.
3. Enable Issues and Actions on the repository. Run the workflow once as described above. The initial baseline populates JOBS.md. Later scans email newly observed matches with direct links and record them as issues. Quiet scans do not send email. If Gmail delivery fails, the workflow retains the pending batch for retry. A failure after SMTP acceptance but before checkpointing can produce a repeat delivery.

## Coverage and timing

The schedule requests a run hourly at minute 17. GitHub can delay or skip scheduled runs under load. Only the default branch is monitored. GitHub may disable schedules after 60 days of public repository inactivity. Re-enable the workflow from Actions if needed. This workflow skips private repositories to avoid consuming billable private runner minutes. Use a standalone public repository that allows Actions to write issues and commit scanner-state.json to its default branch. An organization policy or branch protection rule may restrict those operations.

config.json lists every monitored board. The 29 Greenhouse feeds return their full public job lists. JPMorgan Chase uses a separate Oracle careers feed. Each scan checks the 100 most recent postings worldwide, including secondary locations. A long gap or unusually large batch of new postings can cause misses on that feed. Only the configured boards are covered.

## Search profile

Both tracks use straight-line distances of 20 miles from Lower Manhattan (40.7128, -74.0060) or 50 miles from downtown Boston (42.3601, -71.0589). Each alert shows the nearest qualifying hub and approximate miles. Distances use the advertised municipality's representative point. They do not measure a commute or locate a specific office. The offline lookup in cities.json uses the US Census Bureau's 2024 Gazetteer places and county subdivisions. Statewide listings, remote-only listings, and unrecognized locations are skipped. A plain “New York” or “Boston” is interpreted as the city. Multi-location listings qualify when one recognized site is in range.

Finance matches require finance-specific wording in the title or, for finance employers, the department. Entry-level signals include junior or graduate titles, internships, and relevant analyst or associate titles with early-career or zero-to-two-year experience language. Senior titles and recognized requirements of three or more years are excluded. Employer wording varies, and a JPMorgan feed summary may omit eligibility details. The scanner favors explicit evidence and can miss suitable roles.

Biotech matches include research, scientific, clinical, quality, biomanufacturing, regulatory and commercial roles at the configured biotech employers. Experienced individual contributors, including Senior Research Associates and QC Analyst II roles, qualify. Executive, director, and principal titles are excluded. Education and individual prerequisites still need review. Finance roles at biotech companies follow the finance rules.

After upgrading an existing installation, the first scan establishes a fresh baseline under the new profile. Old pending alerts are cleared.

## Customize

Set `title_contains` in config.json to optionally narrow both tracks further. An empty list uses the search profile above. To add a Greenhouse employer, add its board token and display name to `boards`. Include its token in `biotech_boards` for biotech coverage. New boards establish their own baseline. Other hiring platforms require a feed adapter.

## Reliability

The workflow commits seen job IDs and pending alerts before sending issues. Retried deliveries check existing bot-created issues, including closed issues. Keep scanner-state.json and the original issue titles to preserve deduplication. Unavailable boards retain their previous state and are retried on the next run. A failed source marks the run red while successful sources still deliver.

Run `python3 -m unittest -v` for offline regression tests and `python3 scanner.py preview` for a live read-only check.
