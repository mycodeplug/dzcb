"""
dzcb.repeaterbook - export JSON from Repeaterbook, convert to K7ABD CSV format
"""
import argparse
import csv
import hashlib
import json
import logging
import math
from pathlib import Path
import os
import time

import geopy.distance
import requests

from . import appdir, AmateurBands
from dzcb import k7abd

logger = logging.getLogger(__name__)

# North America export endpoint, queried one state at a time with ?state_id=<FIPS>
# (amateur repeaters only: GMRS would need stype=gmrs)
#
# RepeaterBook only answers approved applications. dzcb's own application is
# waiting for approval, and until then dzcb makes no RepeaterBook requests at
# all: see REPEATERBOOK_API_APPROVED. Once approved, each user generates their
# own token for the dzcb application. A distributed tool must not embed a token,
# so dzcb reads it from the environment:
#
#   DZCB_REPEATERBOOK_TOKEN  personal dzcb token (sent as X-RB-App-Token)
#
# dzcb can also read RepeaterBook's website "Custom CSV" exports (logged-in
# members, personal non-commercial use): a file or folder given as the recipe's
# repeaterbook_exports (CLI --repeaterbook-exports), or
#
#   DZCB_REPEATERBOOK_EXPORTS  a Custom CSV export file, or a folder of them
#
# The first of these that can be used is used, in the order above. With none,
# proximity zones are skipped with a warning.
# RepeaterBook data may not be redistributed without written permission.
REPEATERBOOK_API = "https://www.repeaterbook.com/api/export.php"
REPEATERBOOK_API_DELAY = 30
REPEATERBOOK_LAST_FETCH = 0
REPEATERBOOK_TOKEN_ENV = "DZCB_REPEATERBOOK_TOKEN"
# Change to True only when RepeaterBook has approved the dzcb application. There
# is deliberately no option or environment variable for this.
REPEATERBOOK_API_APPROVED = False
# The User-Agent RepeaterBook ties the dzcb application to. Requests must send
# exactly this, so it doesn't follow dzcb's version.
REPEATERBOOK_USER_AGENT = "dzcb/1.0 (https://github.com/mycodeplug/dzcb, kf7hvm@0x26.net)"
REPEATERBOOK_TIMEOUT = 60
REPEATERBOOK_EXPORTS_ENV = "DZCB_REPEATERBOOK_EXPORTS"

# RepeaterBook asks for this wherever its data is used
REPEATERBOOK_ATTRIBUTION = "Data provided by repeaterbook.com (https://www.repeaterbook.com/)"
REPEATERBOOK_PERSONAL_USE = (
    "This codeplug contains RepeaterBook data and is for your own use only. Sharing it "
    "or publishing it, including as a CI artifact, needs RepeaterBook's written permission."
)

# Limit default state to avoid unnecessary API hits
# Users will want to pass the state on the command line
REPEATERBOOK_DEFAULT_STATES = ("Washington", "Oregon")
# RepeaterBook asked dzcb to reuse each state's results for 24 hours between builds
REPEATERBOOK_CACHE_MAX_AGE = 24 * 3600
REPEATERBOOK_DEFAULT_NAME_FORMAT = "{Callsign} {Nearest City} {Landmark}"
CSV_ZONE_NAME = "Zone Name"
CSV_LAT = "Lat"
CSV_LONG = "Long"
CSV_DISTANCE = "Distance"
CSV_UNIT = "Unit"
CSV_BAND = "Band(2m;1.25m;70cm)"
# "Analog" matches whichever analog-capable field the API returns
CSV_ANALOG = "Analog"
ANALOG_FIELDS = ("Analog Capable", "FM Analog")
# Optional proximity CSV columns that are not repeater criteria
CSV_EXCLUSIVE = "Exclusive"
CSV_ROAM = "Roam"
# Optional: put this many repeaters first in the zone, ahead of the distance
# order: pinned leads (see load_leads) first, then the highest-scoring ones
# (see lead_score)
CSV_LEAD = "Lead"
# Optional: bands a scored lead may be on (e.g. "2m;70cm"); empty for any
CSV_LEAD_BANDS = "Lead Bands"
NON_CRITERIA = (
    CSV_LAT, CSV_LONG, CSV_DISTANCE, CSV_UNIT, CSV_BAND, CSV_EXCLUSIVE, CSV_ROAM, CSV_LEAD,
    CSV_LEAD_BANDS,
)

# Signals that someone is likely to hear a call, e.g. in the middle of the
# night: wide coverage and links to other systems (more listeners) count
# most; emergency-service use and recorded emergency power a little.
# Each repeater's score is the sum of its weights.
SCORE_FLAGS = (
    ("Wide Area", 3),
    ("ARES", 1),
    ("RACES", 1),
    ("SKYWARN", 1),
    ("CANWARN", 1),
    ("Emergency Power", 1),
)
SCORE_LINK_FIELDS = ("AllStar Node", "EchoLink Node", "IRLP Node", "WIRES Node", "WIRES-X Node")
SCORE_LINKED = 3
# lead_score subtracts 1 point per this many miles from the zone center
SCORE_MILES_PER_POINT = 10

# Pinned leads CSV: Zone Name, Callsign, Frequency, and optionally the channel
# details used when the repeater isn't in any RepeaterBook data
LEADS_ZONE = "Zone Name"
LEADS_FIELDS = {
    "Callsign": "Callsign",
    "Frequency": "Frequency (MHz)",
    "Input Frequency": "Input Frequency (MHz)",
    "PL Tone": "PL Tone",
    "TSQ Tone": "TSQ Tone",
    "City": "City",
    "Landmark": "Landmark",
}

# Route zones CSV: one zone per RepeaterBook highway/route export, kept in
# the export's (direction of travel) order
CSV_ROUTE_EXPORT = "Export"

# US states and territories, by FIPS code (RepeaterBook's state_id). Canadian
# provinces are served by a different endpoint and aren't supported by the API
# path; see state_id.
STATE_FIPS = {
    "alabama": "01", "alaska": "02", "arizona": "04", "arkansas": "05",
    "california": "06", "colorado": "08", "connecticut": "09", "delaware": "10",
    "district of columbia": "11", "florida": "12", "georgia": "13", "hawaii": "15",
    "idaho": "16", "illinois": "17", "indiana": "18", "iowa": "19", "kansas": "20",
    "kentucky": "21", "louisiana": "22", "maine": "23", "maryland": "24",
    "massachusetts": "25", "michigan": "26", "minnesota": "27", "mississippi": "28",
    "missouri": "29", "montana": "30", "nebraska": "31", "nevada": "32",
    "new hampshire": "33", "new jersey": "34", "new mexico": "35", "new york": "36",
    "north carolina": "37", "north dakota": "38", "ohio": "39", "oklahoma": "40",
    "oregon": "41", "pennsylvania": "42", "rhode island": "44",
    "south carolina": "45", "south dakota": "46", "tennessee": "47", "texas": "48",
    "utah": "49", "vermont": "50", "virginia": "51", "washington": "53",
    "west virginia": "54", "wisconsin": "55", "wyoming": "56",
    "puerto rico": "72", "guam": "66", "virgin islands": "78",
}


# Postal codes, for matching the State column of website exports
STATE_POSTAL = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas",
    "CA": "california", "CO": "colorado", "CT": "connecticut", "DE": "delaware",
    "DC": "district of columbia", "FL": "florida", "GA": "georgia", "HI": "hawaii",
    "ID": "idaho", "IL": "illinois", "IN": "indiana", "IA": "iowa", "KS": "kansas",
    "KY": "kentucky", "LA": "louisiana", "ME": "maine", "MD": "maryland",
    "MA": "massachusetts", "MI": "michigan", "MN": "minnesota", "MS": "mississippi",
    "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada",
    "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma",
    "OR": "oregon", "PA": "pennsylvania", "RI": "rhode island",
    "SC": "south carolina", "SD": "south dakota", "TN": "tennessee", "TX": "texas",
    "UT": "utah", "VT": "vermont", "VA": "virginia", "WA": "washington",
    "WV": "west virginia", "WI": "wisconsin", "WY": "wyoming",
    "PR": "puerto rico", "GU": "guam", "VI": "virgin islands",
}

CANADIAN_PROVINCES = {
    "AB": "alberta", "BC": "british columbia", "MB": "manitoba", "NB": "new brunswick",
    "NL": "newfoundland and labrador", "NS": "nova scotia", "NT": "northwest territories",
    "NU": "nunavut", "ON": "ontario", "PE": "prince edward island", "QC": "quebec",
    "SK": "saskatchewan", "YT": "yukon",
}

# Website "Custom CSV" export columns -> API field names used by dzcb.
# Every export column is also kept under its own name, so prox.csv can use
# export-only columns (e.g. DMR) as criteria.
EXPORT_REQUIRED = ("Callsign", "Frequency (MHz)", "Latitude", "Longitude")
EXPORT_FIELDS = {
    "Frequency": ("Frequency (MHz)",),
    "Input Freq": ("Input Frequency (MHz)",),
    "PL": ("PL Tone", "Tone"),
    "TSQ": ("TSQ Tone",),
    "Nearest City": ("City",),
    "Lat": ("Latitude",),
    "Long": ("Longitude",),
    "Analog Capable": ("FM (analog)",),
    "Use": ("Use", "Use/Membership"),
    "Operational Status": ("Operational Status", "Status"),
}
# marks records from website exports, which lack some API fields
EXPORT_MARKER = "_rb_export"


class RepeaterbookError(Exception):
    pass


class RepeaterbookAuthMissing(RepeaterbookError):
    pass


def state_id(state):
    """
    Return the RepeaterBook state_id (FIPS code) for a state name or code.
    """
    state = str(state).strip()
    if state.isdigit():
        return state.zfill(2)
    try:
        return STATE_FIPS[STATE_POSTAL.get(state.upper(), state.lower())]
    except KeyError:
        pass
    if state.upper() in CANADIAN_PROVINCES or state.lower() in CANADIAN_PROVINCES.values():
        raise ValueError(
            "RepeaterBook's state_id export covers US states and territories only; "
            "{!r} is a Canadian province. Use a website export that includes it "
            "instead (rows are matched on their State column).".format(state)
        )
    raise ValueError("Unknown state for RepeaterBook state_id: {!r}".format(state))


def _state_key(state):
    """Comparable form of a state given as a name, postal code or FIPS number."""
    try:
        return state_id(state)
    except ValueError:
        state = str(state).strip()
        return CANADIAN_PROVINCES.get(state.upper(), state.lower())


def request_headers():
    """
    Build RepeaterBook request headers, with the token from the environment.

    :raise RepeaterbookAuthMissing: if dzcb isn't approved or the token is not set
    """
    if not REPEATERBOOK_API_APPROVED:
        raise RepeaterbookAuthMissing(
            "RepeaterBook API requests are disabled until RepeaterBook approves dzcb"
        )
    token = os.environ.get(REPEATERBOOK_TOKEN_ENV, "").strip()
    if not token:
        raise RepeaterbookAuthMissing(
            "{} is not set; RepeaterBook requires a personal API token".format(
                REPEATERBOOK_TOKEN_ENV
            )
        )
    return {"X-RB-App-Token": token, "User-Agent": REPEATERBOOK_USER_AGENT}


def _describe_error(resp):
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:200]
    if isinstance(body, dict):
        parts = [
            str(body[k])
            for k in ("error", "code", "message", "status")
            if body.get(k)
        ]
        if parts:
            return " ".join(parts)
    return str(body)[:200]


def fetch_json(url, headers, retries=3):
    """
    GET a RepeaterBook URL and return the decoded JSON response.

    Redirects are not followed (so the token is never forwarded to another
    origin) and 429 responses back off for Retry-After seconds.
    """
    global REPEATERBOOK_LAST_FETCH
    for attempt in range(retries):
        # don't make requests too often
        since_last = time.time() - REPEATERBOOK_LAST_FETCH
        if since_last < REPEATERBOOK_API_DELAY:
            time.sleep(REPEATERBOOK_API_DELAY - since_last)
        resp = requests.get(
            url,
            headers=headers,
            allow_redirects=False,
            timeout=REPEATERBOOK_TIMEOUT,
        )
        REPEATERBOOK_LAST_FETCH = time.time()
        if resp.status_code == 429 and attempt < retries - 1:
            retry_after = resp.headers.get("Retry-After", "")
            delay = int(retry_after) if retry_after.isdigit() else 60
            logger.warning("RepeaterBook rate limited; retrying in %s s", delay)
            time.sleep(delay)
            continue
        if 300 <= resp.status_code < 400:
            raise RepeaterbookError(
                "RepeaterBook redirected to {!r}; not following with credentials".format(
                    resp.headers.get("Location")
                )
            )
        if resp.status_code != 200:
            raise RepeaterbookError(
                "RepeaterBook HTTP {}: {}".format(resp.status_code, _describe_error(resp))
            )
        body = resp.json()
        if not isinstance(body, dict) or "results" not in body:
            raise RepeaterbookError(
                "RepeaterBook response has no results: {}".format(str(body)[:200])
            )
        return body
    raise RepeaterbookError("RepeaterBook rate limit retries exhausted")


def remove_expired(cachedir, max_age):
    """Delete raw RepeaterBook results that are too old to be reused."""
    for path in cachedir.glob("repeaters_*.json"):
        if path.stat().st_mtime < time.time() - max_age:
            path.unlink()


def write_private(path, text):
    """Write a file that only the current user can read."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(fd, "w") as f:
        f.write(text)


def cached_json(url, max_age=REPEATERBOOK_CACHE_MAX_AGE, headers=None):
    md5urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
    cachedir = Path(appdir.user_cache_dir)
    filepath = cachedir / "repeaters_{}.json".format(md5urlhash)
    remove_expired(cachedir, max_age)
    if not filepath.exists():
        cachedir.mkdir(parents=True, exist_ok=True)
        if headers is None:
            headers = request_headers()
        body = fetch_json(url, headers=headers)
        write_private(filepath, json.dumps(body))
    return filepath


def iter_cached_repeaters(states=None, max_age=REPEATERBOOK_CACHE_MAX_AGE):
    if states is None:
        states = REPEATERBOOK_DEFAULT_STATES
    # cached results also need an approved application and a token
    headers = request_headers()
    for state in states:
        url = "{}?state_id={}".format(REPEATERBOOK_API, state_id(state))
        cached_json_file = cached_json(url, max_age=max_age, headers=headers)
        with open(cached_json_file, "r") as f:
            rb_api_resp = json.load(f)
        if not isinstance(rb_api_resp, dict) or "results" not in rb_api_resp:
            # stale cache from a failed unauthenticated request
            cached_json_file.unlink()
            raise RepeaterbookError(
                "Discarded invalid cached RepeaterBook data for {}".format(state)
            )
        logger.info(
            "Load cached Repeaterbook data for %s: %s records (%s)",
            state,
            len(rb_api_resp["results"]),
            cached_json_file,
        )
        for repeater in rb_api_resp["results"]:
            yield repeater


def export_files(path):
    """
    Return the export CSV files at path: the file itself, or a folder's *.csv.
    A missing path or a folder without CSV files gives an empty list.
    """
    path = Path(path).expanduser()
    if path.is_dir():
        return sorted(p for p in path.iterdir() if p.suffix.lower() == ".csv")
    if path.is_file():
        return [path]
    return []


def export_row_to_repeater(row):
    """Map a website Custom CSV export row to an API-shaped repeater dict."""
    repeater = {k: (v or "").strip() for k, v in row.items() if k}
    for field, columns in EXPORT_FIELDS.items():
        for column in columns:
            if column in repeater:
                repeater[field] = repeater[column]
                break
    repeater.setdefault("Input Freq", "")
    repeater.setdefault("PL", "")
    repeater.setdefault("TSQ", "")
    repeater.setdefault("Landmark", "")
    repeater[EXPORT_MARKER] = True
    return repeater


def state_matches(repeater_state, wanted):
    """True if an export State value (postal code or name) is in wanted, a set of _state_key values."""
    return _state_key(repeater_state) in wanted


def repeater_key(repeater):
    """
    Identify a repeater by callsign, output frequency and site (position to
    about a kilometer).
    """
    return (
        repeater["Callsign"].upper(),
        round(float(repeater["Frequency"]), 4),
        round(float(repeater["Lat"]), 2),
        round(float(repeater["Long"]), 2),
    )


def iter_export_repeaters(path, states=None):
    """
    Yield repeaters from RepeaterBook website "Custom CSV" exports.

    Rows are de-duplicated by callsign, output frequency and site (position
    to about a kilometer), so overlapping proximity searches can share a
    folder while one callsign's same frequency at two sites stays two
    repeaters. With states, rows from other
    states (and other countries) are dropped.
    """
    wanted = None
    if states:
        wanted = {_state_key(s) for s in states}
    seen = set()
    for export in export_files(path):
        with export.open(newline="", encoding="utf-8-sig") as f:
            csvr = csv.DictReader(f)
            missing = [c for c in EXPORT_REQUIRED if c not in (csvr.fieldnames or ())]
            if missing:
                raise RepeaterbookError(
                    "{} is not a RepeaterBook Custom CSV export with coordinates; "
                    "missing columns: {}".format(export.name, ", ".join(missing))
                )
            count = 0
            for row in csvr:
                repeater = export_row_to_repeater(row)
                if wanted is not None and not state_matches(
                    repeater.get("State", ""), wanted
                ):
                    continue
                try:
                    key = repeater_key(repeater)
                except ValueError:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                count += 1
                yield repeater
        logger.info("Load RepeaterBook export %s: %s new records", export.name, count)


def exports_path(exports=None):
    """The given exports path, else DZCB_REPEATERBOOK_EXPORTS, else None."""
    return exports or os.environ.get(REPEATERBOOK_EXPORTS_ENV, "").strip() or None


def iter_repeaters(states=None, exports=None):
    """
    Yield repeaters from the first source that is set up: the API
    (DZCB_REPEATERBOOK_TOKEN, once dzcb is approved), or website exports (the
    exports path, or DZCB_REPEATERBOOK_EXPORTS).

    :raise RepeaterbookAuthMissing: if the API can't be used and there is no export CSV
    """
    token = os.environ.get(REPEATERBOOK_TOKEN_ENV, "").strip()
    if token and not REPEATERBOOK_API_APPROVED:
        logger.warning(
            "Ignoring %s: RepeaterBook API requests are disabled until RepeaterBook "
            "approves dzcb",
            REPEATERBOOK_TOKEN_ENV,
        )
        token = ""
    exports = exports_path(exports)
    if exports and token:
        logger.info("%s is set; ignoring RepeaterBook exports in %s", REPEATERBOOK_TOKEN_ENV, exports)
    elif exports:
        if export_files(exports):
            logger.info("Using RepeaterBook website exports from %s", exports)
            return iter_export_repeaters(exports, states=states)
        logger.info("No RepeaterBook export CSV files in %s", exports)
    return iter_cached_repeaters(states=states)


def check_coordinates(repeaters):
    """Refuse repeater data without coordinates, which would empty every zone."""
    if repeaters and not any("Lat" in r and "Long" in r for r in repeaters):
        raise RepeaterbookError(
            "RepeaterBook records have no Lat/Long fields (keys seen: {}); "
            "proximity zones need coordinates".format(", ".join(sorted(repeaters[0])[:40]))
        )


def warn_missing_criteria(repeaters, zones):
    """Log prox.csv criteria columns that website exports cannot check."""
    exports = [r for r in repeaters if r.get(EXPORT_MARKER)]
    if not exports:
        return
    criteria = set()
    for _, _, zone in zones:
        criteria.update(k for k, v in zone.items() if v and k not in NON_CRITERIA)
    if CSV_ANALOG in criteria:
        criteria.discard(CSV_ANALOG)
        if not any(f in r for r in exports for f in ANALOG_FIELDS):
            logger.warning(
                "RepeaterBook exports have no FM (analog) column, so the prox.csv Analog "
                "criterion matches no repeater and those zones will be empty. Add "
                "FM (analog) to the Custom CSV export."
            )
    missing = sorted(c for c in criteria if not any(c in r for r in exports))
    if missing:
        logger.warning(
            "RepeaterBook exports have no %s column(s); those prox.csv criteria are not "
            "applied. Add them to the Custom CSV export if RepeaterBook offers them.",
            ", ".join(missing),
        )


def is_truthy(value):
    return str(value).strip().lower() in ("yes", "y", "true", "1", "on")


def proximity_zones(proximity_zones_csv):
    csvr = csv.DictReader(
        proximity_zones_csv,
    )
    for zone in csvr:
        name = zone.pop(CSV_ZONE_NAME)
        slug = (
            name.replace(" ", "-").replace(",", "").replace("/", "-").replace("\\", "-")
        )
        yield (name, slug, zone)


def repeater_field(repeater, field):
    if field == CSV_ANALOG:
        for analog_field in ANALOG_FIELDS:
            if analog_field in repeater:
                return repeater[analog_field]
        return ""
    return repeater.get(field, "")


def matches_criteria(repeater, criteria):
    for field, value in criteria.items():
        if value is None or str(value).strip() == "":
            # empty criteria column matches anything
            continue
        if (
            repeater.get(EXPORT_MARKER)
            and field != CSV_ANALOG
            and field not in repeater
        ):
            # website exports lack some API fields; see warn_missing_criteria
            continue
        # XXX: maybe need a regex match here...
        if str(value).lower() != str(repeater_field(repeater, field)).lower():
            return False
    return True


def is_not_analog(repeater):
    """
    True if the data says that a repeater doesn't do FM, e.g. it's DMR only.

    False if it doesn't say, such as a website export without that column.
    """
    value = str(repeater_field(repeater, CSV_ANALOG)).strip().lower()
    return value in ("no", "n", "false", "0", "off")


def check_exclusive_zone(name, zone):
    """Refuse an exclusive zone without a center and radius to compare."""
    missing = [
        field
        for field in (CSV_LAT, CSV_LONG, CSV_DISTANCE)
        if not str(zone.get(field) or "").strip()
    ]
    if missing:
        raise RepeaterbookError(
            "Zone {!r} is marked {}=Yes, which needs a center and radius; "
            "missing: {}".format(name, CSV_EXCLUSIVE, ", ".join(missing))
        )


def zone_center(zone):
    return (float(zone[CSV_LAT]), float(zone[CSV_LONG]))


def zone_radius(zone):
    """Return the zone radius as a geopy distance, or None for unbounded zones."""
    if not zone.get(CSV_DISTANCE):
        return None
    return geopy.distance.Distance(
        **{zone[CSV_UNIT]: float(zone[CSV_DISTANCE])}
    )


def assign_exclusive_zones(candidates):
    """
    Map each repeater to the nearest exclusive zone that would take it.

    :param candidates: sequence of (name, zone, repeaters), where repeaters are
        the ones that zone's radius, bands and criteria already accept. Only
        zones that accept a repeater compete for it, so a 2 m zone and a 70 cm
        zone at the same center both keep their repeaters.
    :return: dict of id(repeater) -> zone name
    """
    best = {}
    for name, zone, repeaters in candidates:
        center = zone_center(zone)
        for r in repeaters:
            distance = geopy.distance.distance(center, (float(r["Lat"]), float(r["Long"])))
            if id(r) not in best or distance < best[id(r)][1]:
                best[id(r)] = (name, distance)
    return {key: name for key, (name, _) in best.items()}


def filter_repeaters(repeaters, zone):
    zone = zone.copy()
    zone.pop(CSV_EXCLUSIVE, None)
    zone.pop(CSV_ROAM, None)
    zone.pop(CSV_LEAD, None)
    zone.pop(CSV_LEAD_BANDS, None)
    radius = zone.pop(CSV_DISTANCE)
    dunit = zone.pop(CSV_UNIT)
    if radius:
        radius = float(radius)
        poi_coords = (float(zone.pop(CSV_LAT)), float(zone.pop(CSV_LONG)))
    else:
        distance = 0
    bands = [
        AmateurBands.get_normalized(b)
        for b in zone.pop(CSV_BAND).strip().split(";")
        if b
    ]
    # Repeaters become FM channels, so leave out the ones that can't do FM,
    # unless the zone has its own analog criterion
    analog_only = not any(
        str(zone.get(field) or "").strip() for field in (CSV_ANALOG, *ANALOG_FIELDS)
    )
    matching = []
    # Find matching repeaters
    for r in repeaters:
        if not r:
            continue
        if radius:
            # repeater must be within radius of poi
            repeater_coords = (r["Lat"], r["Long"])
            try:
                distance = geopy.distance.distance(poi_coords, repeater_coords)
            except ValueError:
                repeater_id = (
                    r.get("State ID", "Unknown state"),
                    r.get("Rptr ID", "Unknown repeater"),
                )
                logger.warning(
                    "Ignore repeater {!r} with bogus coordinates: {!r}".format(
                        repeater_id,
                        repeater_coords,
                    )
                )
                continue
            if getattr(distance, dunit) > radius:
                continue
        if bands:
            # repeater frequency must be in the given bands
            try:
                if AmateurBands.get_normalized(r["Frequency"]) not in bands:
                    continue
            except ValueError as ve:
                repeater_id = (
                    r.get("State ID", "Unknown state"),
                    r.get("Rptr ID", "Unknown repeater"),
                )
                logger.warning(
                    "Ignore repeater {!r} with non-amateur frequency: {!r}".format(
                        repeater_id,
                        r["Frequency"],
                    )
                )
                continue
        if analog_only and is_not_analog(r):
            continue
        # remaining fields in the zone list are criteria to satisfy
        if matches_criteria(r, zone):
            matching.append((distance, r))
    return [r for _, r in sorted(matching, key=lambda x: x[0])]


def repeater_score(repeater):
    """Score how likely a call on this repeater is to be heard (see SCORE_FLAGS)."""
    score = sum(weight for field, weight in SCORE_FLAGS if is_truthy(repeater.get(field, "")))
    if any(
        str(repeater.get(field, "")).strip() not in ("", "0", "No", "no")
        for field in SCORE_LINK_FIELDS
    ):
        score += SCORE_LINKED
    return score


def repeater_miles(repeater, center):
    """Miles from center to the repeater, or None without coordinates."""
    try:
        coords = (float(repeater["Lat"]), float(repeater["Long"]))
    except (KeyError, TypeError, ValueError):
        return None
    return geopy.distance.distance(center, coords).miles


def lead_score(repeater, center=None):
    """repeater_score, less 1 point per SCORE_MILES_PER_POINT miles from center."""
    score = repeater_score(repeater)
    if center is not None:
        miles = repeater_miles(repeater, center)
        if miles is not None:
            score -= miles / SCORE_MILES_PER_POINT
    return score


def same_repeater(repeater, callsign, frequency):
    try:
        return (
            str(repeater.get("Callsign", "")).strip().upper() == str(callsign).strip().upper()
            and abs(float(repeater["Frequency"]) - float(frequency)) < 0.0005
        )
    except (KeyError, TypeError, ValueError):
        return False


def _site(repeater):
    """Callsign and site, so a lead list doesn't repeat one machine's bands."""
    try:
        where = (round(float(repeater["Lat"]), 2), round(float(repeater["Long"]), 2))
    except (KeyError, TypeError, ValueError):
        where = repeater.get("Landmark") or repeater.get("Nearest City")
    return (str(repeater.get("Callsign", "")).upper(), where)


def load_leads(leads_csv):
    """
    Read pinned leads: dict of zone name -> list of pins (dicts), in file order.
    """
    leads = {}
    if not leads_csv:
        return leads
    for row in csv.DictReader(leads_csv):
        zone = (row.get(LEADS_ZONE) or "").strip()
        if not zone or not (row.get("Callsign") or "").strip():
            continue
        leads.setdefault(zone, []).append(
            {k: (v or "").strip() for k, v in row.items() if k}
        )
    return leads


def resolve_pin(pin, zone_repeaters, pool):
    """
    Find a pinned repeater in the zone, else in the wider pool, else build it
    from the pin's own details. Return None (with a warning) if it can't be.
    """
    for candidates in (zone_repeaters, pool):
        for r in candidates:
            if same_repeater(r, pin["Callsign"], pin.get("Frequency", "")):
                return r
    if pin.get("Frequency") and pin.get("Input Frequency"):
        row = {LEADS_FIELDS[k]: v for k, v in pin.items() if k in LEADS_FIELDS}
        repeater = export_row_to_repeater(row)
        repeater.pop(EXPORT_MARKER, None)
        # City is optional in the leads CSV, but the default name format uses it
        repeater.setdefault("Nearest City", "")
        return repeater
    logger.warning(
        "Pinned lead %s %s not found in RepeaterBook data; add Input Frequency "
        "(and tones) to the leads CSV to define it",
        pin.get("Callsign"),
        pin.get("Frequency"),
    )
    return None


def _in_bands(repeater, bands):
    """True if the repeater is on one of bands; non-amateur frequencies aren't."""
    try:
        return AmateurBands.get_normalized(repeater["Frequency"]) in bands
    except ValueError:
        return False


def lead_order(repeaters, lead, center=None, bands=None, pins=(), pool=()):
    """
    Put the zone's leads first, then the rest in their existing order.

    Pinned repeaters come first, in the order given, even if they weren't in
    the zone (they're taken from pool, or built from the pin). Then, up to
    lead in total, the highest lead_score repeaters with a positive score,
    on one of bands if given, at most one per callsign and site. Repeaters
    keep their existing (distance or route) order after the leaders.
    """
    leaders = []
    for pin in pins:
        r = resolve_pin(pin, repeaters, pool)
        if r is not None and all(r is not l for l in leaders):
            leaders.append(r)
    sites = {_site(r) for r in leaders}
    candidates = [
        r for r in repeaters
        if all(r is not l for l in leaders)
        and repeater_score(r) > 0
        and (not bands or _in_bands(r, bands))
    ]
    candidates.sort(key=lambda r: lead_score(r, center), reverse=True)
    for r in candidates:
        if len(leaders) >= lead:
            break
        if _site(r) in sites:
            continue
        leaders.append(r)
        sites.add(_site(r))
    return leaders + [r for r in repeaters if all(r is not l for l in leaders)]


def _bands(value):
    return [AmateurBands.get_normalized(b) for b in (value or "").strip().split(";") if b]


def normalize_tone(tone):
    return tone if tone.upper() not in ("", "CSQ") else k7abd.OFF


def repeater_to_k7abd_row(repeater, zone_name, name_format=None):
    if name_format is None:
        name_format = REPEATERBOOK_DEFAULT_NAME_FORMAT
    return {
        k7abd.ZONE: zone_name,
        k7abd.CHANNEL_NAME: name_format.format(**repeater).strip(),
        k7abd.BANDWIDTH: "25K",
        k7abd.POWER: "High",
        k7abd.RX_FREQ: repeater["Frequency"],
        k7abd.TX_FREQ: repeater["Input Freq"] or repeater["Frequency"],
        k7abd.CTCSS_DECODE: normalize_tone(repeater["TSQ"]),
        k7abd.CTCSS_ENCODE: normalize_tone(repeater["PL"]),
        k7abd.TX_PROHIBIT: k7abd.OFF,
    }


# Anytone radios store a GPS roaming radius in 16 bits
GPS_ROAMING_MAX_RADIUS = 65535


def _cluster(points, k, iterations=20):
    """
    Split (lat, lon) points into k groups (k-means, farthest-point start).
    Returns the group centers.
    """
    centers = [points[0]]
    while len(centers) < k:
        centers.append(
            max(points, key=lambda p: min(geopy.distance.distance(p, c).m for c in centers))
        )
    for _ in range(iterations):
        groups = [[] for _ in centers]
        for p in points:
            nearest = min(range(len(centers)), key=lambda i: geopy.distance.distance(p, centers[i]).m)
            groups[nearest].append(p)
        new = [
            (sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)) if g else c
            for g, c in zip(groups, centers)
        ]
        if new == centers:
            break
        centers = new
    return centers


def zone_roaming_points(name, zone, repeaters, max_radius=GPS_ROAMING_MAX_RADIUS):
    """
    GPS roaming points (zone_name, lat, lon, radius_m) for one Roam=Yes zone.

    A zone within max_radius gets one point at its center. A bigger zone gets
    ceil(radius / max_radius) points of max_radius, centered on clusters of
    the zone's own repeaters, so the circles cover where its repeaters are.
    """
    radius = zone_radius(zone)
    radius_m = radius.meters if radius is not None else 0
    lat, lon = zone_center(zone)
    count = min(math.ceil(radius_m / max_radius), len(repeaters)) if max_radius else 1
    if count <= 1:
        return [(name, lat, lon, radius_m)]
    # farthest-point start from the repeater nearest the center, so the
    # result doesn't depend on the order of the repeaters
    points = sorted(
        ((float(r["Lat"]), float(r["Long"])) for r in repeaters),
        key=lambda p: geopy.distance.distance(p, (lat, lon)).m,
    )
    return [
        (name, round(c_lat, 4), round(c_lon, 4), max_radius)
        for c_lat, c_lon in _cluster(points, count)
    ]


def zones_to_k7abd(
    input_csv,
    output_dir,
    states=None,
    name_format=None,
    exports=None,
    leads=None,
    gps_roaming=None,
    max_roaming_radius=GPS_ROAMING_MAX_RADIUS,
):
    """
    Write one K7ABD analog file per proximity zone.

    Zones marked Exclusive=Yes do not overlap: each repeater goes only to the
    nearest exclusive zone that accepts it (radius, bands and criteria).

    See iter_repeaters for where the repeaters come from.

    leads is a dict of zone name -> pins, from load_leads.

    gps_roaming, if a list, gets the GPS roaming points of the Roam=Yes zones
    (see zone_roaming_points) appended to it.

    :return: number of zones written; 0 when no RepeaterBook source is configured
    """
    leads = leads or {}
    try:
        repeaters = list(iter_repeaters(states=states, exports=exports))
    except RepeaterbookAuthMissing as exc:
        logger.warning(
            "Skipping RepeaterBook proximity zones: %s (or provide website export CSV files)",
            exc,
        )
        return 0
    logger.info(REPEATERBOOK_ATTRIBUTION)
    logger.warning(REPEATERBOOK_PERSONAL_USE)
    check_coordinates(repeaters)
    zones = list(proximity_zones(input_csv))
    warn_missing_criteria(repeaters, zones)
    for name, _, zone in zones:
        if is_truthy(zone.get(CSV_EXCLUSIVE, "")):
            check_exclusive_zone(name, zone)
    matched = {name: filter_repeaters(repeaters, zone) for name, _, zone in zones}
    exclusive = assign_exclusive_zones(
        [
            (name, zone, matched[name])
            for name, _, zone in zones
            if is_truthy(zone.get(CSV_EXCLUSIVE, ""))
        ]
    )
    for name, slug, zone in zones:
        out_file = Path(output_dir) / "Analog__{}.csv".format(slug)
        total_channels = 0
        zone_repeaters = matched[name]
        if is_truthy(zone.get(CSV_EXCLUSIVE, "")):
            zone_repeaters = [r for r in zone_repeaters if exclusive.get(id(r)) == name]
        with open(out_file, "w", newline="") as out:
            csvw = csv.DictWriter(
                out,
                fieldnames=k7abd.ANALOG_CSV_FIELDS,
            )
            csvw.writeheader()
            ordered = lead_order(
                zone_repeaters,
                lead=int(zone.get(CSV_LEAD) or 0),
                center=zone_center(zone) if zone.get(CSV_LAT) else None,
                bands=_bands(zone.get(CSV_LEAD_BANDS)),
                pins=leads.get(name, ()),
                pool=repeaters,
            )
            for repeater in ordered:
                csvw.writerow(
                    repeater_to_k7abd_row(
                        repeater, zone_name=name, name_format=name_format
                    )
                )
                total_channels += 1
        if gps_roaming is not None and is_truthy(zone.get(CSV_ROAM, "")):
            gps_roaming.extend(
                zone_roaming_points(name, zone, zone_repeaters, max_roaming_radius)
            )
        logger.debug(
            "Generate '%s' k7abd zones (%s channels) to '%s'",
            name,
            total_channels,
            out_file,
        )
    return len(zones)


def route_zones_to_k7abd(
    input_csv, output_dir, exports_dir, states=None, name_format=None, leads=None, pool=None
):
    """
    Write one K7ABD analog file per route zone, from RepeaterBook website exports.

    input_csv has the columns Zone Name, Export (a file in exports_dir), the
    band column and optional criteria (e.g. Analog) and Lead, like a
    proximity CSV without coordinates. Several rows may share a Zone Name
    (e.g. one highway export per state); their exports are joined in row
    order, without duplicates. Channels keep the exports' order, which for a
    highway or route export is the direction of travel. Missing export files
    are skipped, and a zone with none is not written.

    Pinned leads (leads, from load_leads) go first; a pin that isn't in the
    route's exports is looked up in pool, then the other route exports.

    :return: number of zones written
    """
    leads = leads or {}
    exports_dir = Path(exports_dir).expanduser()
    zones = {}
    for name, slug, zone in proximity_zones(input_csv):
        export = exports_dir / zone.pop(CSV_ROUTE_EXPORT, "")
        entry = zones.setdefault(name, {"slug": slug, "zone": zone, "exports": []})
        if export.is_file():
            entry["exports"].append(export)
        else:
            logger.info("Route zone %r: no export %s", name, export)
    route_repeaters = {
        name: [r for export in entry["exports"] for r in iter_export_repeaters(export, states=states)]
        for name, entry in zones.items()
    }
    pool = list(pool or ()) + [r for rs in route_repeaters.values() for r in rs]
    written = 0
    for name, entry in zones.items():
        if not entry["exports"]:
            logger.info("Skipping route zone %r: no exports", name)
            continue
        seen = set()
        repeaters = []
        for r in route_repeaters[name]:
            key = repeater_key(r)
            if key not in seen:
                seen.add(key)
                repeaters.append(r)
        zone = dict(entry["zone"], **{CSV_DISTANCE: "", CSV_UNIT: "miles"})
        zone.setdefault(CSV_BAND, "")
        # filter_repeaters keeps input order for zones without a distance
        matching = lead_order(
            filter_repeaters(repeaters, zone),
            lead=int(zone.get(CSV_LEAD) or 0),
            bands=_bands(zone.get(CSV_LEAD_BANDS)),
            pins=leads.get(name, ()),
            pool=pool,
        )
        out_file = Path(output_dir) / "Analog__{}.csv".format(entry["slug"])
        with open(out_file, "w", newline="") as out:
            csvw = csv.DictWriter(out, fieldnames=k7abd.ANALOG_CSV_FIELDS)
            csvw.writeheader()
            for repeater in matching:
                csvw.writerow(
                    repeater_to_k7abd_row(repeater, zone_name=name, name_format=name_format)
                )
        logger.debug("Generate route zone '%s' (%s channels)", name, len(matching))
        written += 1
    if written:
        logger.info(REPEATERBOOK_ATTRIBUTION)
        logger.warning(REPEATERBOOK_PERSONAL_USE)
    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    parser = argparse.ArgumentParser()
    parser.add_argument("proximity_csv_file", type=argparse.FileType("r"))
    parser.add_argument("output_dir")
    args = parser.parse_args()
    if not os.path.exists(args.output_dir):
        os.makedirs(args.output_dir)
    zones_to_k7abd(args.proximity_csv_file, args.output_dir)
