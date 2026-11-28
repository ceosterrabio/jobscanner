import html
import json
import math
import re
from pathlib import Path

CITIES = json.loads(Path(__file__).with_name("cities.json").read_text())
HUBS = {"NYC": (40.7128, -74.0060, 20), "Boston": (42.3601, -71.0589, 50)}
STATES = {"massachusetts": "MA", "new hampshire": "NH", "rhode island": "RI",
          "new york": "NY", "new jersey": "NJ", "connecticut": "CT"}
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


def region(location):
    matches = []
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
            coords = CITIES.get(state, {}).get(city)
            if coords is None:
                continue
            for hub, (lat, lon, limit) in HUBS.items():
                # A city-only listing for the hub itself uses its reference point.
                d = 0 if (city,state) == ALIASES["new york" if hub=="NYC" else "boston"] else distance(coords,(lat,lon))
                if d <= limit:
                    matches.append((d, hub))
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
