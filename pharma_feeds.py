"""Public employer postings and the BioSpace publication feed."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree


def read(url):
    with urlopen(Request(url, headers={"User-Agent": "ceosterrabio-jobscanner/2.0"}), timeout=15) as response:
        return response.read()


def employer_jobs(company):
    root = "https://api.smartrecruiters.com/v1/companies/" + quote(company, safe="") + "/postings"
    since = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    offset = 0
    rows = []
    while True:
        params = urlencode(dict(country="us", limit=100, offset=offset, releasedAfter=since))
        page = json.loads(read(root + "?" + params))
        for post in page["content"]:
            loc = post["location"]
            experience = post.get("experienceLevel") or {}
            key = post["id"]
            content = experience.get("label") or ""
            if experience.get("id") in ("entry_level", "entry-level"):
                content += " entry level"
            rows.append({"id": key, "title": post["name"], "first_published": post.get("releasedDate"),
                         "absolute_url": f"https://jobs.smartrecruiters.com/{quote(company)}/{quote(key)}",
                         "location": {"name": loc.get("fullLocation") or ", ".join(filter(None, (loc.get("city"), loc.get("region"))))},
                         "content": content, "departments": [{"name": (post.get("department") or {}).get("label") or ""}]})
        offset += len(page["content"])
        if offset >= page["totalFound"]:
            return rows
        if not page["content"]:
            raise ValueError("Incomplete employer posting list")


def biospace():
    cutoff = datetime.now(timezone.utc) - timedelta(hours=2)
    rows, errors = [], []
    deadline = time.monotonic() + 120
    # RSS is date-ordered. Confirm publication time and location on the job itself.
    for page_no in range(1, 21):
        feed = ElementTree.fromstring(read(f"https://jobs.biospace.com/jobsrss/?page={page_no}"))
        items = feed.findall("./channel/item")
        recent = [item for item in items if parsedate_to_datetime(item.findtext("pubDate")) >= cutoff]
        for item in recent:
            if time.monotonic() >= deadline:
                return rows, errors + ["BioSpace search time budget reached"]
            url = item.findtext("link", "").split("?")[0]
            if urlsplit(url).hostname != "jobs.biospace.com":
                continue
            try:
                detail = read(url).decode()
                blocks = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', detail, re.S)
                job = next(j for raw in blocks if isinstance(j := json.loads(raw), dict) and j.get("@type") == "JobPosting")
                locations = job.get("jobLocation") or []
                places = []
                for loc in locations if isinstance(locations, list) else [locations]:
                    addr = loc.get("address") or {}
                    if isinstance(addr, dict):
                        places.append(", ".join(filter(None, (addr.get("addressLocality"), addr.get("addressRegion")))))
                rows.append({"id": urlsplit(url).path, "title": job["title"], "company": job["hiringOrganization"]["name"],
                             "first_published": job.get("datePosted"), "location": {"name": "; ".join(places)},
                             "absolute_url": url, "content": job.get("description", ""), "biotech": True})
            except (ValueError, KeyError, StopIteration, OSError) as exc:
                errors.append(f"{url}: {exc or 'posting data unavailable'}")
        if len(recent) < len(items) or feed.find("./channel/{http://www.w3.org/2005/Atom}link[@rel='next']") is None:
            return rows, errors
    return rows, errors + ["More pages remain in the two-hour window"]
