"""
dzcb.repeaterbook - export JSON from Repeaterbook, convert to K7ABD CSV format
"""
import argparse
import csv
import hashlib
import json
import logging
from pathlib import Path
import os
import time

import geopy.distance
import requests

from . import appdir, AmateurBands
from dzcb import k7abd

logger = logging.getLogger(__name__)

# North America export endpoint, queried one state at a time with ?state_id=<FIPS>
#
# Since 2026-03-31 RepeaterBook only answers approved clients. Each user must
# request access and generate their own token (https://www.repeaterbook.com/wiki/doku.php?id=api);
# a distributed tool must not embed one. dzcb reads it from the environment:
#
#   DZCB_REPEATERBOOK_TOKEN  personal API token (sent as X-RB-App-Token)
#   DZCB_REPEATERBOOK_UA     User-Agent: app name/version or URL and a contact email
#
# Without a token, dzcb can read RepeaterBook's website "Custom CSV" exports
# instead (logged-in members, personal non-commercial use): a file or folder
# given as the recipe's repeaterbook_exports (CLI --repeaterbook-exports), or
#
#   DZCB_REPEATERBOOK_EXPORTS  a Custom CSV export file, or a folder of them
#
# With neither, proximity zones are skipped with a warning.
# RepeaterBook data may not be redistributed without written permission.
REPEATERBOOK_API = "https://www.repeaterbook.com/api/export.php"
REPEATERBOOK_API_DELAY = 30
REPEATERBOOK_LAST_FETCH = 0
REPEATERBOOK_TOKEN_ENV = "DZCB_REPEATERBOOK_TOKEN"
REPEATERBOOK_UA_ENV = "DZCB_REPEATERBOOK_UA"
REPEATERBOOK_TIMEOUT = 60
REPEATERBOOK_EXPORTS_ENV = "DZCB_REPEATERBOOK_EXPORTS"

# Limit default state to avoid unnecessary API hits
# Users will want to pass the state on the command line
REPEATERBOOK_DEFAULT_STATES = ("Washington", "Oregon")
# RepeaterBook terms limit retention to the immediate workflow
REPEATERBOOK_CACHE_MAX_AGE = 3600
REPEATERBOOK_DEFAULT_NAME_FORMAT = "{Callsign} {Nearest City} {Landmark}"
CSV_ZONE_NAME = "Zone Name"
CSV_LAT = "Lat"
CSV_LONG = "Long"
CSV_DISTANCE = "Distance"
CSV_UNIT = "Unit"
CSV_BAND = "Band(2m;1.25m;70cm)"
# Optional proximity CSV columns that are not repeater criteria
CSV_EXCLUSIVE = "Exclusive"
CSV_ROAM = "Roam"
# "Analog" matches whichever analog-capable field the API returns
CSV_ANALOG = "Analog"
ANALOG_FIELDS = ("Analog Capable", "FM Analog")
# Optional: put this many of the highest-scoring repeaters (see repeater_score)
# first in the zone, ahead of the distance order
CSV_LEAD = "Lead"
NON_CRITERIA = (
    CSV_LAT, CSV_LONG, CSV_DISTANCE, CSV_UNIT, CSV_BAND, CSV_EXCLUSIVE, CSV_ROAM, CSV_LEAD,
)

# Signals that someone is likely to hear a call, e.g. in the middle of the
# night: wide coverage, emergency-service use, links to other systems, and
# recorded emergency power. Each repeater's score is the sum of its weights.
SCORE_FLAGS = (
    ("Wide Area", 3),
    ("ARES", 2),
    ("RACES", 2),
    ("SKYWARN", 1),
    ("CANWARN", 1),
    ("Emergency Power", 1),
)
SCORE_LINK_FIELDS = ("AllStar Node", "EchoLink Node", "IRLP Node", "WIRES Node", "WIRES-X Node")
SCORE_LINKED = 2

# Route zones CSV: one zone per RepeaterBook highway/route export, kept in
# the export's (direction of travel) order
CSV_ROUTE_EXPORT = "Export"

# US states and territories, plus Canadian provinces as RepeaterBook numbers them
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
        raise ValueError("Unknown state for RepeaterBook state_id: {!r}".format(state))


def request_headers():
    """
    Build RepeaterBook request headers from the environment.

    :raise RepeaterbookAuthMissing: if the token or User-Agent is not set
    """
    token = os.environ.get(REPEATERBOOK_TOKEN_ENV, "").strip()
    user_agent = os.environ.get(REPEATERBOOK_UA_ENV, "").strip()
    if not token:
        raise RepeaterbookAuthMissing(
            "{} is not set; RepeaterBook requires a personal API token".format(
                REPEATERBOOK_TOKEN_ENV
            )
        )
    if not user_agent:
        raise RepeaterbookAuthMissing(
            "{} is not set; RepeaterBook requires a User-Agent with an app "
            "identifier and contact email".format(REPEATERBOOK_UA_ENV)
        )
    return {"X-RB-App-Token": token, "User-Agent": user_agent}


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


def cached_json(url, max_age=REPEATERBOOK_CACHE_MAX_AGE, headers=None):
    md5urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
    cachedir = Path(appdir.user_cache_dir)
    filepath = cachedir / "repeaters_{}.json".format(md5urlhash)
    if not filepath.exists() or filepath.stat().st_mtime < time.time() - max_age:
        # cache is expired, need to refetch
        cachedir.mkdir(parents=True, exist_ok=True)
        if headers is None:
            headers = request_headers()
        body = fetch_json(url, headers=headers)
        filepath.write_text(json.dumps(body))
    return filepath


def iter_cached_repeaters(states=None, max_age=REPEATERBOOK_CACHE_MAX_AGE):
    if states is None:
        states = REPEATERBOOK_DEFAULT_STATES
    headers = None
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
    """True if an export State value (postal code or name) is in wanted names."""
    state = str(repeater_state).strip()
    name = STATE_POSTAL.get(state.upper(), state.lower())
    return name in wanted


def iter_export_repeaters(path, states=None):
    """
    Yield repeaters from RepeaterBook website "Custom CSV" exports.

    Rows are de-duplicated by callsign and output frequency, so overlapping
    proximity searches can share a folder. With states, rows from other
    states (and other countries) are dropped.
    """
    wanted = None
    if states:
        wanted = {
            STATE_POSTAL.get(str(s).strip().upper(), str(s).strip().lower())
            for s in states
        }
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
                    key = (repeater["Callsign"].upper(), round(float(repeater["Frequency"]), 4))
                except ValueError:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                count += 1
                yield repeater
        logger.info("Load RepeaterBook export %s: %s new records", export.name, count)


def iter_repeaters(states=None, exports=None):
    """
    Yield repeaters from the API when a token is set, otherwise from website
    exports: the exports path, or DZCB_REPEATERBOOK_EXPORTS.

    :raise RepeaterbookAuthMissing: if there is no token and no export CSV
    """
    token = os.environ.get(REPEATERBOOK_TOKEN_ENV, "").strip()
    exports = exports or os.environ.get(REPEATERBOOK_EXPORTS_ENV, "").strip() or None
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
    criteria.discard(CSV_ANALOG)
    missing = sorted(c for c in criteria if not any(c in r for r in exports))
    if missing:
        logger.warning(
            "RepeaterBook exports have no %s column(s); those prox.csv criteria are not "
            "applied. Add them to the Custom CSV export if RepeaterBook offers them.",
            ", ".join(missing),
        )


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


def is_truthy(value):
    return str(value).strip().lower() in ("yes", "y", "true", "1", "on")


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


def zone_center(zone):
    return (float(zone[CSV_LAT]), float(zone[CSV_LONG]))


def zone_radius(zone):
    """Return the zone radius as a geopy distance, or None for unbounded zones."""
    if not zone.get(CSV_DISTANCE):
        return None
    return geopy.distance.Distance(
        **{zone[CSV_UNIT]: float(zone[CSV_DISTANCE])}
    )


def assign_exclusive_zones(repeaters, zones):
    """
    Map each repeater to the nearest exclusive zone that contains it.

    :param zones: sequence of (name, zone) for zones with Exclusive=Yes
    :return: dict of id(repeater) -> zone name
    """
    assigned = {}
    if not zones:
        return assigned
    centers = [(name, zone_center(zone), zone_radius(zone)) for name, zone in zones]
    for r in repeaters:
        try:
            coords = (float(r["Lat"]), float(r["Long"]))
        except (KeyError, TypeError, ValueError):
            continue
        best = None
        for name, center, radius in centers:
            distance = geopy.distance.distance(center, coords)
            if radius is not None and distance > radius:
                continue
            if best is None or distance < best[1]:
                best = (name, distance)
        if best is not None:
            assigned[id(r)] = best[0]
    return assigned


def filter_repeaters(repeaters, zone):
    zone = zone.copy()
    zone.pop(CSV_EXCLUSIVE, None)
    zone.pop(CSV_ROAM, None)
    zone.pop(CSV_LEAD, None)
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


def lead_order(repeaters, lead):
    """
    Move up to lead of the highest-scoring repeaters (score > 0) to the front.

    repeaters is in distance order; ties keep that order, and the rest of the
    list stays in distance order after the leaders.
    """
    if not lead:
        return repeaters
    ranked = sorted(
        (r for r in repeaters if repeater_score(r) > 0),
        key=repeater_score,
        reverse=True,
    )
    leaders = ranked[:lead]
    leader_ids = {id(r) for r in leaders}
    return leaders + [r for r in repeaters if id(r) not in leader_ids]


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


def gps_roaming_points(input_csv):
    """
    Return (zone_name, latitude, longitude, radius_m) for zones with Roam=Yes.
    """
    points = []
    for name, _, zone in proximity_zones(input_csv):
        if not is_truthy(zone.get(CSV_ROAM, "")):
            continue
        radius = zone_radius(zone)
        lat, lon = zone_center(zone)
        points.append((name, lat, lon, radius.meters if radius is not None else 0))
    return points


def zones_to_k7abd(input_csv, output_dir, states=None, name_format=None, exports=None):
    """
    Write one K7ABD analog file per proximity zone.

    Zones marked Exclusive=Yes do not overlap: each repeater goes only to the
    nearest exclusive zone that contains it.

    Repeaters come from the API when DZCB_REPEATERBOOK_TOKEN is set, otherwise
    from website export CSV files in exports (or DZCB_REPEATERBOOK_EXPORTS).

    :return: number of zones written; 0 when no RepeaterBook source is configured
    """
    try:
        repeaters = list(iter_repeaters(states=states, exports=exports))
    except RepeaterbookAuthMissing as exc:
        logger.warning(
            "Skipping RepeaterBook proximity zones: %s (or provide website export CSV files)",
            exc,
        )
        return 0
    check_coordinates(repeaters)
    zones = list(proximity_zones(input_csv))
    warn_missing_criteria(repeaters, zones)
    exclusive = assign_exclusive_zones(
        repeaters,
        [(name, zone) for name, _, zone in zones if is_truthy(zone.get(CSV_EXCLUSIVE, ""))],
    )
    for name, slug, zone in zones:
        out_file = Path(output_dir) / "Analog__{}.csv".format(slug)
        total_channels = 0
        if is_truthy(zone.get(CSV_EXCLUSIVE, "")):
            zone_repeaters = [r for r in repeaters if exclusive.get(id(r)) == name]
        else:
            zone_repeaters = repeaters
        with open(out_file, "w", newline="") as out:
            csvw = csv.DictWriter(
                out,
                fieldnames=k7abd.ANALOG_CSV_FIELDS,
            )
            csvw.writeheader()
            lead = int(zone.get(CSV_LEAD) or 0)
            for repeater in lead_order(filter_repeaters(zone_repeaters, zone), lead):
                csvw.writerow(
                    repeater_to_k7abd_row(
                        repeater, zone_name=name, name_format=name_format
                    )
                )
                total_channels += 1
        logger.debug(
            "Generate '%s' k7abd zones (%s channels) to '%s'",
            name,
            total_channels,
            out_file,
        )
    return len(zones)


def route_zones_to_k7abd(input_csv, output_dir, exports_dir, states=None, name_format=None):
    """
    Write one K7ABD analog file per route zone, from RepeaterBook website exports.

    input_csv has the columns Zone Name, Export (a file in exports_dir), the
    band column and optional criteria (e.g. Analog), like a proximity CSV
    without coordinates. Channels keep the export's order, which for a
    highway or route export is the direction of travel. A zone whose export
    file is missing is skipped.

    :return: number of zones written
    """
    written = 0
    for name, slug, zone in proximity_zones(input_csv):
        export = Path(exports_dir).expanduser() / zone.pop(CSV_ROUTE_EXPORT, "")
        if not export.is_file():
            logger.info("Skipping route zone %r: no export %s", name, export)
            continue
        repeaters = list(iter_export_repeaters(export, states=states))
        zone.update({CSV_DISTANCE: "", CSV_UNIT: "miles"})
        zone.setdefault(CSV_BAND, "")
        # filter_repeaters keeps input order for zones without a distance
        matching = filter_repeaters(repeaters, zone)
        out_file = Path(output_dir) / "Analog__{}.csv".format(slug)
        with open(out_file, "w", newline="") as out:
            csvw = csv.DictWriter(out, fieldnames=k7abd.ANALOG_CSV_FIELDS)
            csvw.writeheader()
            for repeater in matching:
                csvw.writerow(
                    repeater_to_k7abd_row(repeater, zone_name=name, name_format=name_format)
                )
        logger.debug("Generate route zone '%s' (%s channels)", name, len(matching))
        written += 1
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
