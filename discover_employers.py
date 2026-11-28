"""Enroll newly verified regional employer feeds from the public ATS directory."""
import concurrent.futures
import csv
import json
import html
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from filters import possible_commute

DIRECTORY = "https://api.github.com/repos/fyrosofttech/lastroundai-hiring-data/contents/ats-directory"
PHARMA = re.compile(r"therapeutic|pharma|biotech|bioscien|biologics|genomics|biomedicine|biomanufactur|biotherapeutic|diagnostics|life sciences", re.I)
FINANCE = re.compile(r"\b(?:bank|banking|capital management|capital partners|asset management|investment[s]?|financial services|securities|credit union|wealth management|payments|trading|insurance|reinsurance|credit)\b", re.I)


def download(url):
    req = Request(url, headers={"User-Agent": "ceosterrabio-regional-employer-discovery"})
    with urlopen(req, timeout=15) as response:
        return response.read()


def company_key(name):
    # Keep substantive words: stripping Therapeutics can merge unrelated companies.
    name = re.sub(r"\b(?:incorporated|inc|llc|ltd|corporation|corp|plc)\b", "", name.casefold())
    return re.sub(r"[^a-z0-9]", "", name)


def regional_biotech_names():
    names = set()
    for region in ("new-england", "njnypa"):
        url = "https://biopharmguy.com/links/company-by-location-" + region + ".php"
        try:
            page = download(url).decode("utf-8")
            rows = re.findall(r'<td class="company">(.*?)</td>\s*<td class="location">([A-Z]{2}) - ([^<]*)</td>', page, re.S)
            if not rows:
                raise ValueError("Regional directory format changed")
            for company, state, city in rows:
                if possible_commute(html.unescape(city).strip() + ", " + state):
                    name = html.unescape(re.sub(r"<[^>]+>", "", company)).strip()
                    names.add(company_key(name))
        except (OSError, ValueError) as exc:
            print(f"Regional discovery incomplete for {region}: {exc}", file=sys.stderr)
    return names


def sector(name, regional_names, finance_names=()):
    if company_key(name) in regional_names or PHARMA.search(name):
        return "bio"
    if company_key(name) in finance_names or FINANCE.search(name):
        return "finance"
    return None


def verify(record, regional_names, finance_names=()):
    key = record["board_slug"]
    data = json.loads(download("https://boards-api.greenhouse.io/v1/boards/" + quote(key, safe="") + "/jobs"))
    for job in data["jobs"]:
        name = (job.get("company_name") or "").strip()
        if not sector(name, regional_names, finance_names):
            continue
        if possible_commute(job["location"]["name"] or ""):
            return key, name, sector(name, regional_names, finance_names) == "bio"
    return None


def write_coverage(config):
    lines = ["# Monitored employers", "",
             f"{len(config['boards'])} configured direct employer feeds. This is not an exhaustive list of companies in the region.", "",
             "Jobs must be strictly under 91 driving miles from NYC, Boston, East Taunton MA, or Portsmouth NH. Nearby towns are included automatically when their job locations can be resolved. Company headquarters do not determine eligibility.", "",
             "Only postings with a precise publication timestamp within two hours can enter results. A monitored company may have zero qualifying jobs, and a configured feed may be temporarily unavailable. See JOBS.md for the latest scan errors.", "",
             "| Employer | Track | Direct careers page |", "|---|---|---|"]
    for key, name in sorted(config["boards"].items(), key=lambda item: item[1].casefold()):
        if key == "lonza-workday":
            url = "https://lonza.wd3.myworkdayjobs.com/en-US/Lonza_Careers"
        elif key.startswith("sr:"):
            url = "https://jobs.smartrecruiters.com/" + quote(key[3:], safe="")
        elif key == "jpmorgan-chase":
            url = "https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001"
        else:
            url = "https://job-boards.greenhouse.io/" + quote(key, safe="")
        track = "Biotech / pharma / related life sciences" if key in config["biotech_boards"] else "Finance"
        lines.append(f"| {name.replace('|', '/')} | {track} | [Careers]({url}) |")
    finance_feeds = [name for key, name in config["boards"].items() if key not in config["biotech_boards"]]
    lines[2] += f" Of these, {len(finance_feeds)} are finance feeds across {len(set(finance_feeds))} distinct configured employer labels; some firms have separate campus boards."
    covered = {company_key(name) for name in finance_feeds}
    pending = [name for name in config.get("finance_company_names", []) if company_key(name) not in covered]
    if pending:
        lines += ["", "## Finance discovery targets without a direct feed", "",
                  "These names are discovery targets only. They are NOT included in the direct-company scan count. A working feed adapter and usable publication timestamps still need verification. Supplementary job boards may surface their jobs, but that is not complete direct coverage.", ""]
        lines += ["- " + name for name in sorted(pending)]
    lines += ["", "## Biotech and pharma coverage limitations", "",
              "Lonza is scanned directly for Portsmouth, Boston and Morristown listings. Its inspected Workday posting exposes a date without a time. Date-only postings cannot trigger the strict two-hour alerts. A successful feed check is not proof that alerts can be generated.", "",
              "Major employers still without a configured direct feed include Bristol Myers Squibb, Pfizer, Merck, Novartis, Sanofi, Takeda, Moderna, Biogen, Vertex, Regeneron, Amgen, Eli Lilly, AstraZeneca, Thermo Fisher Scientific, and Charles River Laboratories. This is a known-gap list, not a completed regional employer census. Supplementary job boards do not close these direct-coverage gaps."]
    Path("COVERAGE.md").write_text("\n".join(lines) + "\n")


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
    regional_names = regional_biotech_names()
    finance_names = {company_key(name) for name in config.get("finance_company_names", [])}
    records = [rec for rec in csv.DictReader(download(url).decode("utf-8-sig").splitlines())
               if rec["ats_vendor"] == "greenhouse" and rec["board_slug"].casefold() not in known
               and sector(rec["company_name"], regional_names, finance_names)]
    added = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        checks = {pool.submit(verify, rec, regional_names, finance_names): rec["board_slug"] for rec in records}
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
    write_coverage(config)
    print(f"Verified {added} new direct employer feeds")


if __name__ == "__main__":
    main()
