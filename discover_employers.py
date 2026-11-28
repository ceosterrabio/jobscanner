"""Enroll newly verified regional employer feeds from the public ATS directory."""
import concurrent.futures
import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from filters import possible_commute

DIRECTORY = "https://api.github.com/repos/fyrosofttech/lastroundai-hiring-data/contents/ats-directory"
PHARMA = re.compile(r"therapeutic|pharma|biotech|bioscien|biologics|genomics|biomedicine|biomanufactur", re.I)
FINANCE = re.compile(r"\b(?:bank|banking|capital management|capital partners|asset management|investment[s]?|financial services|securities|credit union|wealth management|payments|trading)\b", re.I)


def download(url):
    req = Request(url, headers={"User-Agent": "ceosterrabio-regional-employer-discovery"})
    with urlopen(req, timeout=15) as response:
        return response.read()


def verify(record):
    key = record["board_slug"]
    data = json.loads(download("https://boards-api.greenhouse.io/v1/boards/" + quote(key, safe="") + "/jobs"))
    for job in data["jobs"]:
        name = (job.get("company_name") or "").strip()
        if not (PHARMA.search(name) or FINANCE.search(name)):
            continue
        if possible_commute(job["location"]["name"] or ""):
            return key, name, bool(PHARMA.search(name))
    return None


def main():
    config_path = Path("config.json")
    config = json.loads(config_path.read_text())
    known = {key.casefold() for key in config["boards"]}
    # This index supplies candidates. Verify sector and a real regional listing on the employer's own feed.
    files = sorted(item["name"] for item in json.loads(download(DIRECTORY))
                   if re.fullmatch(r"lastroundai-ats-company-directory-\d{4}-\d{2}\.csv", item["name"]))
    if not files:
        raise RuntimeError("No dated ATS directory available")
    url = "https://raw.githubusercontent.com/fyrosofttech/lastroundai-hiring-data/main/ats-directory/" + files[-1]
    records = [rec for rec in csv.DictReader(download(url).decode("utf-8-sig").splitlines())
               if rec["ats_vendor"] == "greenhouse" and rec["board_slug"].casefold() not in known
               and (FINANCE.search(rec["company_name"]) or PHARMA.search(rec["company_name"]))]
    added = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        checks = {pool.submit(verify, rec): rec["board_slug"] for rec in records}
        for future in concurrent.futures.as_completed(checks):
            try:
                result = future.result()
            except (OSError, ValueError, KeyError) as exc:
                print(f"Skipped {checks[future]}: {exc}", file=sys.stderr)
                continue
            if result:
                key, name, bio = result
                if key.casefold() in known:
                    continue
                known.add(key.casefold())
                config["boards"][key] = name
                if bio:
                    config["biotech_boards"].append(key)
                added += 1
    if added:
        config["boards"] = dict(sorted(config["boards"].items()))
        config["biotech_boards"].sort()
        config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    print(f"Verified {added} new direct employer feeds")


if __name__ == "__main__":
    main()
