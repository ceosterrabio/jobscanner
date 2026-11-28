"""Scan public Greenhouse job boards and publish new matches as GitHub issues."""
import argparse
import jobboards
from pharma_feeds import employer_jobs
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import concurrent.futures
import html
import json
import os
import re
import subprocess
import sys
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

STATE = Path("scanner-state.json")
from filters import region, track


def fresh(value, now=None):
    if not isinstance(value, str):
        return False
    try:
        posted = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    if posted.tzinfo is None:
        return False
    age = (now or datetime.now(timezone.utc)) - posted
    return timedelta(0) <= age <= timedelta(hours=2)


def eastern(value):
    try:
        zone = ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        zone = timezone.utc
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(zone).strftime("%b %d, %I:%M %p %Z")


def jpmorgan_recent():
    root = "https://jpmc.fa.oraclecloud.com"
    jobs = []
    offset = 0
    while offset < 100:
        finder = f"findReqs;siteNumber=CX_1001,limit=25,offset={offset},sortBy=POSTING_DATES_DESC"
        params = urlencode({"onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder})
        url = f"{root}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?{params}"
        with urlopen(url, timeout=25) as response:
            page = json.load(response)["items"][0]
        rows = page["requisitionList"]
        for row in rows:
            locations = [row["PrimaryLocation"]] + [loc["Name"] for loc in row["secondaryLocations"]]
            jobs.append({"first_published": row.get("PostedDate"), "id": row["Id"], "title": row["Title"], "content": row.get("ShortDescriptionStr") or "", "location": {"name": "; ".join(filter(None, locations))},
                         "absolute_url": f"{root}/hcmUI/CandidateExperience/en/sites/CX_1001/job/{row['Id']}"})
        offset += len(rows)
        if not rows or offset >= int(page["TotalJobsCount"]):
            break
    return jobs


def fetch(board):
    if board == "lonza-workday":
        from lonza import jobs
        return jobs()
    if board.startswith("sr:"):
        return employer_jobs(board[3:])
    if board == "jpmorgan-chase":
        return jpmorgan_recent()
    url = f"https://boards-api.greenhouse.io/v1/boards/{quote(board, safe='')}/jobs"
    with urlopen(Request(url, headers={"User-Agent": "NYC-Boston-career-monitor/1.0"}), timeout=25) as response:
        data = json.load(response)
    rows = data["jobs"]
    if not isinstance(rows, list) or data.get("meta", {}).get("total", len(rows)) != len(rows):
        raise ValueError("Incomplete board response")
    # Retrieve full descriptions only for fresh postings. Older listings still
    # contribute their IDs and job links to cross-source duplicate detection.
    for index, row in enumerate(rows):
        if fresh(row.get("first_published")):
            with urlopen(url + "/" + str(row["id"]), timeout=20) as detail:
                full = json.load(detail)
            rows[index] = {**row, **full}
    return rows


def matching(rows, keywords, biotech):
    result = {}
    for row in rows:
        posted = row.get("first_published")
        if not fresh(posted):
            continue
        title = row["title"]
        if keywords and not any(word.casefold() in title.casefold() for word in keywords):
            continue
        location = row["location"]["name"]
        category = track(row, biotech)
        if not category:
            continue
        match = region(location)
        if not match:
            continue
        link = row["absolute_url"]
        if category and urlsplit(link).scheme == "https" and urlsplit(link).hostname:
            miles, hub = match
            result[str(row["id"])] = [f"[{category}] {title}", f"{location} ({miles:.1f} road mi from {hub}, {miles * 60 / 70:.1f} min at 70 mph)", link, posted]
    return result


def safe(value):
    value = html.escape(" ".join(value.split())).replace("@", "@\u200b")
    return re.sub(r"([\\*_`\[\]<>])", r"\\\1", value)


def scan(config, state, preview=False):
    errors = []
    entries = []
    current = state["current"] = {}
    state["checked"] = datetime.now(timezone.utc).isoformat()
    sources = config.get("job_boards", [])
    history = set(state.get("identities", []))
    represented = set()
    employer_keys = set()

    def collect(source, rows, syndicated):
        accepted = current.setdefault(source, {})
        old_ids = state["seen"].get(source)
        seen = set(old_ids or [])
        for row in rows:
            company = row["company"] if syndicated else config["boards"][source]
            keys = jobboards.identity(company, row)
            if not syndicated:
                employer_keys.update(keys)
            if syndicated and keys & employer_keys:
                continue
            bio = row.get("biotech", False) if syndicated else source in config["biotech_boards"]
            jobs = matching([row], config["title_contains"], bio)
            if not jobs:
                continue
            key, job = next(iter(jobs.items()))
            if not keys & represented:
                if syndicated:
                    job[0] = f"{job[0]} — {company}"
                accepted[key] = job
                if (preview or old_ids is not None or syndicated) and key not in seen and not keys & history:
                    entries.append([source if syndicated else company, *job])
            represented.update(keys)
            history.update(keys)
            seen.add(key)
        state["seen"][source] = sorted(seen)
        print(f"{source}: {len(accepted)} matching openings")

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {board: pool.submit(fetch, board) for board in config["boards"]}
        secondary = {source: pool.submit(jobboards.search, source) for source in sources}
        for board, future in futures.items():
            try:
                collect(board, future.result(), False)
            except Exception as err:
                errors.append(f"{board}: {err}")
        for source, future in secondary.items():
            try:
                rows, problems = future.result()
                collect(source, rows, True)
                if problems:
                    errors.append(f"{source}: " + "; ".join(problems))
            except Exception as err:
                errors.append(f"{source}: {err}")
    state["identities"] = sorted(history)
    state["unavailable"] = [err.split(":", 1)[0] for err in errors]
    if preview:
        for company, title, place, link, posted in entries:
            print(f"{company} — {title} — {place} — {eastern(posted)} — {link}")
    else:
        # A GitHub rerun retries the same digest. A manual dispatch is a new scan.
        scan_id = os.environ.get("GITHUB_RUN_ID") or state["checked"]
        queue = state.setdefault("digests", {})
        if scan_id != state.get("delivered") and scan_id not in queue:
            queue[scan_id] = {"checked": state["checked"], "jobs": entries,
                              "boards": len(config["boards"]) + len(sources), "missed": state["unavailable"]}
    for err in errors:
        print(err, file=sys.stderr)
    return errors


def save(state):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    temp.replace(STATE)


def digest_message(scan_id, digest):
    jobs = [job for job in digest["jobs"] if fresh(job[4])]
    title = f"Job scan — {eastern(digest['checked'])} — {len(jobs)} new matches"
    lines = [f"Checked {digest['boards'] - len(digest['missed'])} of {digest['boards']} complete sources."]
    if digest["missed"]:
        lines.append("Unavailable: " + ", ".join(digest["missed"]))
    if not jobs:
        lines.append("No new verified matches from the last two hours.")
    for company, role, place, link, posted in jobs:
        lines.append(f"{safe(company)} — {safe(role)} — {safe(place)} · posted {eastern(posted)} · <{link.replace('>', '%3E')}>")
    lines.append("Current results: https://github.com/ceosterrabio/jobscanner/blob/main/JOBS.md")
    return title, "\n\n".join(lines)


def publish(state):
    repo = os.environ["GITHUB_REPOSITORY"]
    endpoint = f"repos/{repo}/issues"
    for scan_id, digest in list(state.get("digests", {}).items()):
        title, body = digest_message(scan_id, digest)
        address = os.getenv("ALERT_GMAIL")
        password = os.getenv("GMAIL_APP_PASSWORD")
        if address and password:
            msg = EmailMessage()
            msg["From"] = msg["To"] = address
            msg["Subject"] = title
            msg["Message-ID"] = f"<scan-{scan_id}@{address.split('@')[-1]}>"
            msg.set_content(body)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=25) as smtp:
                smtp.login(address, password)
                smtp.send_message(msg)
        else:
            marker = f"<!-- scan-report-{scan_id} -->"
            since = quote(digest["checked"], safe="")
            existing = subprocess.check_output(["gh", "api", "--paginate", endpoint + "?state=all&per_page=100&since=" + since,
                                                "--jq", '.[] | select(.user.login == "github-actions[bot]") | .body'], text=True)
            if marker not in existing:
                data = {"title": title, "body": body + "\n\n" + marker}
                subprocess.run(["gh", "api", endpoint, "--method", "POST", "--input", "-", "--silent"],
                               input=json.dumps(data), text=True, check=True)
        del state["digests"][scan_id]
        state["delivered"] = scan_id
        save(state)


def report(state, config):
    lines = ["# Fresh job matches", "", f"Checked {eastern(state['checked'])}. Includes verified postings from the preceding two hours.", "", "[Run a scan](https://github.com/ceosterrabio/jobscanner/actions/workflows/scan.yml)", ""]
    for board in state.get("unavailable", []):
        lines.append(f"* {safe(config['boards'].get(board, board))} incomplete. Some listings may be missing.")
    for board, jobs in state["current"].items():
        if not jobs:
            continue
        lines += ["", "## " + safe(config["boards"].get(board, board)), ""]
        for title, location, url, posted in sorted(jobs.values()):
            lines.append(f"* {safe(title)} — {safe(location)} · posted {eastern(posted)} · <{url.replace('>', '%3E')}>")
    if not any(state["current"].values()):
        lines.append("No matching openings found.")
    result = "\n".join(lines) + "\n"
    Path("JOBS.md").write_text(result)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as dest:
            dest.write(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["scan", "preview", "publish", "email"])
    args = parser.parse_args()
    state = json.loads(STATE.read_text()) if STATE.exists() else {"seen": {}, "pending": []}
    if state.get("profile") != "finance-biotech-radius-v1":
        state = {"profile": "finance-biotech-radius-v1", "seen": {}, "pending": []}
    if args.command == "email":
        # Compatibility with older workflow runs that call email after publish.
        pass
        return
    if args.command == "publish":
        publish(state)
        return
    config = json.loads(Path("config.json").read_text())
    errors = scan(config, state, args.command == "preview")
    if args.command == "scan":
        report(state, config)
        save(state)
    if errors:
        missing = set(state["unavailable"])
        if missing.intersection(config["boards"]) or missing.difference(config.get("job_boards", [])):
            sys.exit(1)
        print("::warning::Partial job-board coverage: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
