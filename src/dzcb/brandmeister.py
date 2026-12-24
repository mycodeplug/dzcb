"""
dzcb.brandmeister - talkgroup names from the Brandmeister API

Brandmeister publishes talkgroup ID -> name at /v2/talkgroup. It has no
location fields, so State and Country are decoded from the talkgroup ID:
the leading digits are an MCC (310-316 = US, 302 = Canada, ...) and US
state talkgroups follow the 31 + FIPS convention (3153 = Washington).
"""
import json
import logging
from pathlib import Path
import re
import time

import requests

from . import appdir

logger = logging.getLogger(__name__)

BRANDMEISTER_TALKGROUPS_URL = "https://api.brandmeister.network/v2/talkgroup"
BRANDMEISTER_CACHE_MAX_AGE = 3600 * 24 * 7
BRANDMEISTER_TIMEOUT = 30

# Mobile country codes, as used for the leading 3 digits of DMR talkgroup IDs
MCC_COUNTRY = {
    "302": "Canada",
    "310": "United States",
    "311": "United States",
    "312": "United States",
    "313": "United States",
    "314": "United States",
    "315": "United States",
    "316": "United States",
    "334": "Mexico",
    "234": "United Kingdom",
    "235": "United Kingdom",
    "262": "Germany",
    "505": "Australia",
    "530": "New Zealand",
}

# US state FIPS code -> postal abbreviation
FIPS_STATE = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO",
    "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
    "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
    "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
    "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY",
}


def cached_talkgroup_names(max_age=BRANDMEISTER_CACHE_MAX_AGE, cache_dir=None):
    """
    Return {talkgroup id (int): name} from Brandmeister, cached on disk.

    Falls back to a stale cache, then to an empty dict, if the API is unreachable.
    """
    cachedir = Path(cache_dir or appdir.user_cache_dir)
    filepath = cachedir / "brandmeister_talkgroups.json"
    fresh = filepath.exists() and filepath.stat().st_mtime > time.time() - max_age
    if not fresh:
        try:
            resp = requests.get(BRANDMEISTER_TALKGROUPS_URL, timeout=BRANDMEISTER_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                raise ValueError("unexpected response type {}".format(type(data).__name__))
            cachedir.mkdir(parents=True, exist_ok=True)
            filepath.write_text(json.dumps(data))
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Brandmeister talkgroup lookup unavailable: %s", exc)
            if not filepath.exists():
                return {}
    try:
        data = json.loads(filepath.read_text())
    except ValueError:
        return {}
    names = {}
    for tgid, name in data.items():
        try:
            names[int(tgid)] = str(name).strip()
        except ValueError:
            continue
    logger.info("Loaded %d Brandmeister talkgroup names", len(names))
    return names


def decode_location(dmrid):
    """
    Return (state, country) implied by a talkgroup ID, or empty strings.
    """
    tgid = str(int(dmrid))
    state = ""
    country = MCC_COUNTRY.get(tgid[:3], "") if len(tgid) >= 4 else ""
    if country == "United States" and tgid.startswith("31") and len(tgid) in (4, 5):
        # 31SS (statewide) and 31SSx (regional within a state)
        state = FIPS_STATE.get(tgid[2:4], "")
    return state, country


# US state and Canadian province abbreviations, expanded before matching so
# "WA" is compared as "washington" (not as a prefix of "Walla")
_ABBREVIATIONS = {
    "al": "alabama", "ak": "alaska", "az": "arizona", "ar": "arkansas",
    "ca": "california", "co": "colorado", "ct": "connecticut", "de": "delaware",
    "fl": "florida", "ga": "georgia", "hi": "hawaii", "id": "idaho",
    "il": "illinois", "in": "indiana", "ia": "iowa", "ks": "kansas",
    "ky": "kentucky", "la": "louisiana", "me": "maine", "md": "maryland",
    "ma": "massachusetts", "mi": "michigan", "mn": "minnesota", "ms": "mississippi",
    "mo": "missouri", "mt": "montana", "ne": "nebraska", "nv": "nevada",
    "nh": "hampshire", "nj": "jersey", "nm": "mexico", "ny": "york",
    "nc": "carolina", "nd": "dakota", "oh": "ohio", "ok": "oklahoma",
    "or": "oregon", "pa": "pennsylvania", "ri": "rhode", "sc": "carolina",
    "sd": "dakota", "tn": "tennessee", "tx": "texas", "ut": "utah",
    "vt": "vermont", "va": "virginia", "wa": "washington", "wv": "virginia",
    "wi": "wisconsin", "wy": "wyoming",
    "ab": "alberta", "bc": "columbia", "mb": "manitoba", "on": "ontario",
    "qc": "quebec", "sk": "saskatchewan",
}

# words that say nothing about which talkgroup it is
_IGNORED_WORDS = {
    "minute", "limit", "local", "tac", "talk", "group", "chat", "net", "call",
    "wide", "area", "all", "the", "and", "of", "new", "north", "south", "east",
    "west", "united", "states", "usa", "us",
}

# a prefix match ("Rgnl" in "PNW Rgnl", "PNW" in "PNWR") needs at least this many letters
_MIN_PREFIX = 3


def _tokens(name):
    """Every word and number in a name, abbreviations expanded."""
    return [_ABBREVIATIONS.get(w, w) for w in re.findall(r"[a-z0-9]+", name.lower())]


def _words(name):
    words = set()
    for w in re.findall(r"[a-z0-9]+", name.lower()):
        w = _ABBREVIATIONS.get(w, w)
        if len(w) >= 2 and not w.isdigit() and w not in _IGNORED_WORDS:
            words.add(w)
    return words


def same_talkgroup(codeplug_name, bm_name):
    """
    Guess whether a codeplug talkgroup and the Brandmeister talkgroup with the same
    ID are the same thing.

    Other networks (c-Bridge, TGIF...) reuse IDs for unrelated talkgroups, e.g.
    PNWDigital "Local 1" is 3181, which Brandmeister uses for POTA. State and
    province abbreviations are expanded first ("WA 1" matches "Washington",
    not "Walla Walla"), generic words such as "local" are ignored, and then
    the names match when they share a word, or a word of at least 3 letters
    begins the other ("PNW" and "PNWR"). Names made only of generic words and
    numbers ("TAC 311", "Net 2") match when every one of their words and
    numbers is in the Brandmeister name ("TAC 311 USA NO NETS!!!"), so
    "Local 9" still doesn't match "Local". A wrong match is worse than none,
    because it fills in the wrong State and Country.
    """
    tokens = _tokens(codeplug_name)
    if tokens and set(tokens) <= set(_tokens(bm_name)):
        return True
    for a in _words(codeplug_name):
        for b in _words(bm_name):
            if a == b:
                return True
            short, long_ = sorted((a, b), key=len)
            if len(short) >= _MIN_PREFIX and long_.startswith(short):
                return True
    return False


class TalkgroupMetadata:
    """
    Callable producing extra Anytone talkgroup columns for a Talkgroup.

    Columns are only filled when the Brandmeister talkgroup with the same ID
    appears to be the same talkgroup (see same_talkgroup). Remarks gets the
    Brandmeister name when it differs from the codeplug name.
    """

    def __init__(self, names=None):
        self._names = names

    @property
    def names(self):
        if self._names is None:
            self._names = cached_talkgroup_names()
        return self._names

    def __call__(self, talkgroup):
        bm_name = self.names.get(int(talkgroup.dmrid), "")
        if not bm_name or not same_talkgroup(talkgroup.name, bm_name):
            return {"State": "", "Country": "", "Remarks": ""}
        state, country = decode_location(talkgroup.dmrid)
        remarks = ""
        if bm_name.lower() != talkgroup.name.lower():
            remarks = "BM: {}".format(bm_name)
        return {
            "State": state,
            "Country": country,
            "Remarks": remarks,
        }
