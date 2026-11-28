import html
import json
import math
import re
import time
from functools import lru_cache
from urllib.request import Request, urlopen
from pathlib import Path

CITIES = json.loads(Path(__file__).with_name("cities.json").read_text())
# The Census reference point for Portland falls offshore near Peaks Island.
CITIES["ME"]["portland"] = [43.6591, -70.2568]
HUBS = {"NYC": (40.7128, -74.0060), "Boston": (42.3601, -71.0589),
        "East Taunton": (41.8736, -71.0192), "Portsmouth": (43.0718, -70.7626)}
ORIGINS = {("new york", "NY"): "NYC", ("boston", "MA"): "Boston",
           ("east taunton", "MA"): "East Taunton", ("portsmouth", "NH"): "Portsmouth"}
MAX_MILES = 91
STATES = {"massachusetts": "MA", "new hampshire": "NH", "rhode island": "RI",
          "new york": "NY", "new jersey": "NJ", "connecticut": "CT",
          "maine": "ME", "pennsylvania": "PA", "vermont": "VT", "delaware": "DE"}
STATE_PATTERN = "|".join([*STATES, *[s.lower() for s in STATES.values()]])
PLACE_STATE = re.compile(r"(?:,\s*|\s+)(" + STATE_PATTERN + r")\b")
ALIASES = {"nyc": ("new york", "NY"), "new york city": ("new york", "NY"),
           "new york": ("new york", "NY"), "boston": ("boston", "MA")}
for borough in ("bronx", "brooklyn", "manhattan", "queens", "staten island"):
    ALIASES[borough] = (borough, "NY")


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 3958.76 * 2 * math.asin(math.sqrt(h))


_next_request = 0.0


@lru_cache(maxsize=4096)
def road_miles(origin, destination):
    global _next_request
    time.sleep(max(0, _next_request - time.monotonic()))
    _next_request = time.monotonic() + 1.1
    coords = ";".join(f"{lon},{lat}" for lat, lon in (origin, destination))
    url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=false&steps=true"
    request = Request(url, headers={"User-Agent": "ceosterrabio-jobscanner (github.com/ceosterrabio/jobscanner)"})
    with urlopen(request, timeout=8) as response:
        result = json.load(response)
    if result.get("code") == "NoRoute":
        return math.inf
    if result.get("code") != "Ok":
        raise ValueError("driving directions unavailable")
    route = result["routes"][0]
    if any(step["mode"] == "ferry" for leg in route["legs"] for step in leg["steps"]):
        return math.inf
    return route["distance"] / 1609.344


def municipalities(location):
    for part in re.split(r"[;|/\n]", location.lower()):
        part = re.sub(r"\b(?:hybrid|on[- ]site)\b", "", part).strip(" ,()-")
        part = re.sub(r",?\s+(?:usa|united states(?: of america)?)$", "", part)
        candidates = []
        if part in ALIASES:
            candidates.append(ALIASES[part])
        for m in PLACE_STATE.finditer(part):
            city = part[:m.start()].split(",")[-1].strip(" ()-")
            state = STATES.get(m[1], m[1].upper())
            candidates.append((ALIASES.get(city, (city,))[0], state))
        for city, state in candidates:
            yield city, state


def possible_commute(location):
    for city, state in municipalities(location):
        if (city, state) in ORIGINS:
            return True
        coords = CITIES.get(state, {}).get(city)
        if coords and any(distance(start, coords) < MAX_MILES for start in HUBS.values()):
            return True
    return False


def region(location):
    matches = []
    for city, state in municipalities(location):
        origin = ORIGINS.get((city, state))
        if origin:
            return (0.0, origin)
        coords = CITIES.get(state, {}).get(city)
        if coords is None:
            continue
        dest = tuple(coords)
        closest = sorted((distance(start, dest), name) for name, start in HUBS.items())
        for lower_bound, hub in closest:
            limit = min(MAX_MILES, min(matches)[0]) if matches else MAX_MILES
            if lower_bound >= limit:
                break
            miles = road_miles(HUBS[hub], dest)
            if miles < limit:
                matches.append((miles, hub))
    return min(matches) if matches else None


FINANCE = re.compile(r"\b(financ\w*|bank(?:ing|er)?|investments?|equity|equities|credit|treasury|portfolio|trading|trader|underwrit\w*|wealth|account(?:ant|ing)|audit\w*|valuation|capital markets|securities|brokerage|actuari\w*|funds?|fp&a|quantitative research\w*|market risk|asset management)\b", re.I)
BIO = re.compile(r"\b(research|scientist|scien(?:ce|tific)|laboratory|lab|clinical|manufacturing|production|bioprocess\w*|cell therapy|gmp|quality|qc|qa|validation|regulatory|sample|field applications?|technical (?:support|sales)|sales|account (?:manager|executive)|business development|biolog\w*|assay|bioinformatics)\b", re.I)
LEADERSHIP = re.compile(r"\b(?:director|head of|vp|vice president|chief|principal|executive director)\b", re.I)
SENIOR = re.compile(r"\b(?:senior|sr|lead|staff|manager|experienced|ii|iii|iv|avp)\b", re.I)
JUNIOR = re.compile(r"\b(?:entry[- ]level|junior|jr|new grad\w*|recent grad\w*|graduates?|early career|intern(?:ship)?|trainee|summer analyst|campus|rotational|analyst i)\b", re.I)
YEARS = re.compile(r"\b(\d+)(?:\s*[-–—]\s*\d+)?\s*\+?\s*years?\s+(?:of\s+)?(?:[\w-]+\s+){0,5}experience", re.I)


def track(row, biotech):
    title = row["title"]
    if LEADERSHIP.search(title):
        return None
    departments = " ".join(d["name"] for d in row.get("departments", []) if d.get("name"))
    text = html.unescape(html.unescape(row.get("content") or ""))
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
    financial = FINANCE.search(title) or (not biotech and FINANCE.search(departments))
    if financial:
        if SENIOR.search(title) or re.search(r"\b(?:engineer|developer|attorney|counsel|recruiter)\b", title, re.I):
            return None
        years = [int(m[1]) for m in YEARS.finditer(text)]
        if any(y >= 3 for y in years):
            return None
        if JUNIOR.search(title) or (re.search(r"\b(?:analyst|associate|banker|accountant|trader)\b",title,re.I)
                                  and (JUNIOR.search(text) or any(y <= 2 for y in years))):
            return "Entry-level finance"
    elif biotech and BIO.search(title):
        return "Biotech"
    return None
