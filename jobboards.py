"""Read public search pages. Sign-in walls and rate limits are reported to the caller."""
import hashlib
import html
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, parse_qsl
from urllib.request import Request, urlopen

SOURCES = ("Handshake", "Indeed", "LinkedIn")
MARKETS = (("new-york-ny", "New York, NY", 100), ("boston-ma", "Boston, MA", 100),
           ("taunton-ma", "East Taunton, MA", 100), ("portsmouth-nh", "Portsmouth, NH", 100))


def page(url):
    request = Request(url, headers={"User-Agent": "NYC-Boston-jobscanner/2.0"})
    with urlopen(request, timeout=15) as response:
        return response.read(5_000_000).decode("utf-8", errors="replace")


def row(key, title, company, place, url, posted, bio, content=""):
    return {"id": str(key), "title": html.unescape(title), "company": company,
            "location": {"name": place}, "absolute_url": url,
            "first_published": posted, "biotech": bio, "content": content}


def handshake(slug, bio):
    category = "biology-life-sciences" if bio else "finance"
    doc = page(f"https://joinhandshake.com/find-jobs/{slug}/{category}/")
    data = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', doc, re.S)
    if not data:
        raise ValueError("public results unavailable")
    for job in json.loads(data[1])["props"]["pageProps"]["jobs"]:
        url = job["publicUrl"]
        if not re.fullmatch(r"https://app\.joinhandshake\.com/public/jobs/\d+/?", url):
            continue
        loc = "; ".join(", ".join(filter(None, [p.get("city"), p.get("state")])) for p in job.get("parsedLocations", []))
        yield row(url.rstrip("/").split("/")[-1], job["jobTitle"], job["employerName"], loc, url, job.get("firstActiveAt"), bio)


def indeed(city, radius, query, bio):
    params = urlencode(dict(q=query, l=city, radius=radius, fromage=1, sort="date"))
    doc = page("https://www.indeed.com/jobs?" + params)
    pattern = r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]\s*=\s*'
    match = re.search(pattern, doc)
    if not match:
        raise ValueError("public results unavailable")
    data, _ = json.JSONDecoder().raw_decode(doc[match.end():])
    for job in data["metaData"]["mosaicProviderJobCardsModel"]["results"]:
        stamp = job.get("pubDate")
        key = job.get("jobkey", "")
        if job.get("expired") or not isinstance(stamp, (float, int)) or not re.fullmatch("[a-zA-Z0-9]+", key):
            continue
        loc = ", ".join(filter(None, (job.get("jobLocationCity"), job.get("jobLocationState")))) or job["formattedLocation"]
        yield row(key, job["title"], job["company"], loc, f"https://www.indeed.com/viewjob?jk={key}",
                  datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(), bio, job.get("snippet", ""))


def linkedin(city, radius, query, bio, deadline):
    params = urlencode(dict(keywords=query, location=city, distance=radius, f_TPR="r7200", sortBy="DD"))
    doc = page("https://www.linkedin.com/jobs/search/?" + params)
    ids = list(dict.fromkeys(re.findall(r'https://www\.linkedin\.com/jobs/view/(?:[\w%-]+-)?(\d+)(?=[/?"#])', doc)))
    if not ids and "no-results" not in doc and "No matching jobs" not in doc:
        raise ValueError("public results unavailable")
    for key in ids[:10]:
        if time.monotonic() >= deadline:
            raise TimeoutError("public detail check time limit reached")
        url = f"https://www.linkedin.com/jobs/view/{key}"
        detail = page(url)
        scripts = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', detail, re.S)
        for script in scripts:
            data = json.loads(script)
            if not isinstance(data, dict) or data.get("@type") != "JobPosting":
                continue
            locations = data.get("jobLocation", [])
            parts = []
            for location in locations if isinstance(locations, list) else [locations]:
                address = location.get("address", {})
                parts.append(", ".join(filter(None, (address.get("addressLocality"), address.get("addressRegion")))))
            yield row(key, data["title"], data["hiringOrganization"]["name"], "; ".join(parts), url,
                      data.get("datePosted"), bio, data.get("description", ""))
            break


def search(source):
    if source == "BioSpace":
        from pharma_feeds import biospace
        return biospace()
    rows, failures = [], []
    deadline = time.monotonic() + 100
    for slug, city, radius in MARKETS:
        if source == "Handshake" and slug not in {"boston-ma", "new-york-ny"}:
            continue  # Only these markets have public category pages.
        for bio, query in [(False, "finance analyst"), (True, "biotech")]:
            if time.monotonic() >= deadline:
                return rows, failures + ["search time budget reached"]
            try:
                if source == "Handshake":
                    rows.extend(handshake(slug, bio))
                elif source == "Indeed":
                    rows.extend(indeed(city, radius, query, bio))
                else:
                    rows.extend(linkedin(city, radius, query, bio, deadline))
            except Exception as err:
                failures.append(f"{city} {query}: {err}")
                if getattr(err, "code", None) in (401, 403, 429):
                    return rows, failures
    return rows, failures


def norm(value):
    value = re.sub(r"\bsr\b", "senior", value.casefold())
    value = re.sub(r"\bjr\b", "junior", value)
    return " ".join(re.findall(r"[a-z0-9]+", value))


def identity(company, job):
    company = re.sub(r"\b(incorporated|inc|llc|corp|corporation|ltd|plc)\b", "", norm(company)).strip()
    title = norm(job["title"])
    # Use the listed city, not the radius hub: Cambridge and Boston may have distinct positions.
    place = norm(job["location"]["name"].split(";")[0].split(",")[0])
    place = {"nyc": "new york", "new york city": "new york"}.get(place, place)
    url = urlsplit(job["absolute_url"])
    identifier = urlencode(sorted((k,v) for k,v in parse_qsl(url.query) if not k.startswith("utm_") and k not in {"trk", "trackingId", "refId", "gh_src", "from"}))
    keys = [f"url:{url.hostname}{url.path.rstrip('/')}:{identifier}"]
    if company and title and place:
        keys.append(f"job:{company}|{title}|{place}")
    return {hashlib.sha256(k.encode()).hexdigest()[:32] for k in keys}
