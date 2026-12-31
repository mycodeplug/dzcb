"""
dzcb.repeaterbook_digital - DMR, P25, NXDN and YSF channels for proximity zones

Written after every other K7ABD file, so that repeaters which are already in a
Digital-Repeaters or YSF file, such as PNWDigital's, can be left out.
"""
import csv
import logging
from pathlib import Path
import re
import statistics

import attr
import geopy.distance

from . import AmateurBands
from dzcb import k7abd
from dzcb import repeaterbook as rb

logger = logging.getLogger(__name__)

DMR, P25, NXDN, YSF = k7abd.DIGITAL_MODES
# API field for each mode. Website exports may use the mode's own name
MODE_FIELDS = {
    DMR: ("DMR",),
    P25: ("APCO P-25", "P-25", "P25"),
    NXDN: ("NXDN",),
    YSF: ("System Fusion", "YSF"),
}
NAC_FIELDS = ("P-25 NAC", "P25 NAC")
RAN_FIELDS = ("NXDN RAN",)
TX_DGID_FIELDS = ("YSF DG ID Uplink",)
# the API has spelled this both ways
RX_DGID_FIELDS = ("YSF DG ID Downlink", "YSF DG IS Downlink")

FREQUENCY_TOLERANCE = 0.0005
# A repeater this close to a known one's city is taken to be the same one, if
# the frequencies are also the same
SAME_PLACE_MILES = 10
# Repeaters whose place names don't match, as the other file's code -> callsign.
# The frequencies still have to match.
SAME_REPEATER = {
    "KEC": "N3EG",  # PNWDigital's Kelso/Columbia is listed in Longview
}
# Words that are in too many place names to identify one
COMMON_WORDS = frozenset(
    "north south east west northeast northwest southeast southwest central upper lower "
    "mount mtn mountain hill hills butte ridge rdg peak summit lookout lkout rock "
    "city town downtown county metro valley lake river creek falls bay beach island "
    "point port fort camp park springs harbor new old san saint the and near "
    "hospital tower building site repeater digital static wide uhf vhf dmr ysf".split()
)


@attr.s(frozen=True)
class KnownRepeater:
    """A repeater from another K7ABD file, which has no callsign or location field"""

    mode = attr.ib()
    frequency = attr.ib()
    transmit_frequency = attr.ib()
    description = attr.ib()
    code = attr.ib(default="")


def known_repeaters(k7abd_dir):
    """Read the digital repeaters in a folder of K7ABD files."""
    known = []
    for pattern, mode, name_fields in (
        ("Digital-Repeaters__*.csv", DMR, ("Zone Name", "Comment")),
        ("YSF__*.csv", YSF, (k7abd.CHANNEL_NAME,)),
    ):
        for path in sorted(Path(k7abd_dir).glob(pattern)):
            for row in csv.DictReader(path.read_text().splitlines()):
                try:
                    rx, tx = float(row[k7abd.RX_FREQ]), float(row[k7abd.TX_FREQ])
                except (KeyError, TypeError, ValueError):
                    continue
                # such as "Salem/Popcorn;SLP"
                name, _, code = (row.get(name_fields[0]) or "").partition(";")
                names = [name] + [row.get(f) or "" for f in name_fields[1:]]
                known.append(KnownRepeater(mode, rx, tx, " ".join(names), code.strip()))
    return known


def _words(text):
    """Lower case words of a place name that can identify it. Splits MtScott2 too."""
    text = re.sub(r"([a-z])([A-Z0-9])", r"\1 \2", str(text))
    return {
        w
        for w in re.findall(r"[a-z0-9]+", text.lower())
        if len(w) >= 3 and w not in COMMON_WORDS
    }


def _abbreviates(short, word):
    """True if short is word, or the start of it, or it with letters left out (Bordmn)."""
    if word.startswith(short):
        return True
    if len(short) < 4 or short[0] != word[0]:
        return False
    if len(short) * 2 < len(word) and re.search("[aeiou]", short):
        return False  # more likely another word, such as Pine and Providence
    letters = iter(word)
    return all(letter in letters for letter in short)


def _share_word(known_words, words):
    return any(_abbreviates(k, w) for k in known_words for w in words)


def city_locations(repeaters):
    """Map each city to the middle of the repeaters listed there."""
    cities = {}
    for r in repeaters:
        try:
            coords = (float(r["Lat"]), float(r["Long"]))
        except (KeyError, TypeError, ValueError):
            continue
        if any(coords):
            cities.setdefault(r.get("Nearest City") or "", []).append(coords)
    return {
        city: tuple(statistics.median(c) for c in zip(*coords))
        for city, coords in cities.items()
    }


def _same_frequencies(known, repeater):
    try:
        rx = float(repeater["Frequency"])
        tx = float(repeater["Input Freq"] or rx)
    except ValueError:
        return False
    return (
        abs(known.frequency - rx) < FREQUENCY_TOLERANCE
        and abs(known.transmit_frequency - tx) < FREQUENCY_TOLERANCE
    )


def is_known(repeater, mode, known, cities):
    """
    True if the repeater is already in another K7ABD file.

    Distant repeaters share frequencies, so the frequencies have to match and
    also the place: the callsign, a word of the city or landmark, the landmark's
    initials, or a city within SAME_PLACE_MILES. RepeaterBook's notes may also
    give the other file's code for the repeater.
    """
    callsign = str(repeater.get("Callsign", "")).lower()
    landmark = str(repeater.get("Landmark", ""))
    initials = "".join(w[0] for w in re.findall(r"\w+", landmark)).lower()
    notes = str(repeater.get("Notes") or "")
    place = _words(repeater.get("Nearest City", "")) | _words(repeater.get("Landmark", ""))
    for k in known:
        if k.mode != mode or not _same_frequencies(k, repeater):
            continue
        words = _words(k.description)
        if callsign and callsign in re.findall(r"\w+", k.description.lower()):
            return True
        if callsign and SAME_REPEATER.get(k.code, "").lower() == callsign:
            return True
        if len(k.code) >= 3 and re.search(r"\b{}\b".format(re.escape(k.code)), notes):
            return True
        if len(initials) >= 3 and initials in words:
            return True
        if _share_word(words, place):
            return True
        for city, coords in cities.items():
            if _share_word(words, _words(city)):
                miles = rb.repeater_miles(repeater, coords)
                if miles is not None and miles <= SAME_PLACE_MILES:
                    return True
    return False


def _first(repeater, fields):
    for field in fields:
        value = str(repeater.get(field, "")).strip()
        if value:
            return value
    return ""


def repeater_modes(repeater):
    """The digital modes from k7abd.DIGITAL_MODES that a repeater has"""
    return [m for m in k7abd.DIGITAL_MODES if rb.is_truthy(_first(repeater, MODE_FIELDS[m]))]


_SLOT = r"(?:TS|time\s?slot|slot)\s?([12])\b"
_TG = r"(?:TGs?|talk\s?groups?)"
_TALKGROUPS_AT_SLOT = re.compile(
    r"\b(?:{tg}\s?(?:in|on)?\s?{slot}|{slot}[:\s]*{tg}\b)[:\s]*".format(tg=_TG, slot=_SLOT),
    re.IGNORECASE,
)
_TALKGROUP = re.compile(r"(?:([A-Za-z][\w /-]*?)\s+)?(\d{1,8})(?![\w.])\s*(?:,|;|$)?\s*")


def talkgroups_from_notes(notes):
    """
    Find talkgroups in RepeaterBook's notes, which is the only place that has
    them, as free text. Only understands a list that gives the timeslot, such as
    "TS2 TG 31531" or "TG in TS1 Emcom US 9911, Olympic 31531".

    :return: list of (timeslot, number, name or "")
    """
    found = []
    notes = str(notes or "")
    starts = list(_TALKGROUPS_AT_SLOT.finditer(notes))
    for ix, start in enumerate(starts):
        end = starts[ix + 1].start() if ix + 1 < len(starts) else len(notes)
        position = start.end()
        while position < end:
            tg = _TALKGROUP.match(notes, position, end)
            if not tg:
                break
            found.append((int(start.group(1) or start.group(2)), int(tg.group(2)), tg.group(1) or ""))
            position = tg.end()
            if not tg.group(0).rstrip().endswith((",", ";")):
                break
    return found


def _same_band(repeater):
    """A digital repeater has its input and output on one amateur band."""
    try:
        band = AmateurBands.get_normalized(repeater["Frequency"])
        return band == AmateurBands.get_normalized(
            repeater["Input Freq"] or repeater["Frequency"]
        )
    except ValueError:
        return False


def channel_name(repeater, mode, name_format=None):
    """
    Name a channel with its mode after the callsign, because one repeater can
    have a channel for each mode.
    """
    if name_format is None:
        name_format = rb.REPEATERBOOK_DEFAULT_NAME_FORMAT
    if "{Callsign}" in name_format:
        name_format = name_format.replace("{Callsign}", "{Callsign} " + mode, 1)
    else:
        name_format = mode + " " + name_format
    return name_format.format(**repeater).strip()


def repeater_to_row(repeater, mode, zone_name, position, name_format=None):
    row = {
        k7abd.POSITION: position,
        k7abd.ZONE: zone_name,
        k7abd.CHANNEL_NAME: channel_name(repeater, mode, name_format),
        k7abd.MODE: mode,
        k7abd.POWER: "High",
        k7abd.RX_FREQ: repeater["Frequency"],
        k7abd.TX_FREQ: repeater["Input Freq"] or repeater["Frequency"],
    }
    if mode == DMR:
        row[k7abd.COLOR_CODE] = _first(repeater, ("DMR Color Code",))
        row[k7abd.TALKGROUPS] = ";".join(
            "{}:{}:{}".format(*tg) for tg in talkgroups_from_notes(repeater.get("Notes"))
        )
    elif mode == P25:
        row[k7abd.NAC] = _first(repeater, NAC_FIELDS)
    elif mode == NXDN:
        row[k7abd.RAN] = _first(repeater, RAN_FIELDS)
    elif mode == YSF:
        row[k7abd.TX_DGID] = _first(repeater, TX_DGID_FIELDS)
        row[k7abd.RX_DGID] = _first(repeater, RX_DGID_FIELDS)
    return row


def _has_fm_channel(repeater, zone_name):
    """False for one that's skipped when the zone is loaded, e.g. for its tone"""
    try:
        k7abd.AnalogChannel_from_row(rb.repeater_to_k7abd_row(repeater, zone_name))
    except ValueError:
        return False
    return True


def _position(repeater, zone, fm_repeaters, n_leads):
    """
    How many of the zone's FM repeaters go before this one: the leads, and
    the ones that aren't farther away.
    """
    if not str(zone.get(rb.CSV_DISTANCE) or "").strip():
        return len(fm_repeaters)
    center = rb.zone_center(zone)
    miles = rb.repeater_miles(repeater, center)
    position = min(n_leads, len(fm_repeaters))
    for ix, r in enumerate(fm_repeaters[position:], start=position + 1):
        if r is repeater or rb.repeater_miles(r, center) <= miles:
            position = ix
    return position


def digital_zones_to_k7abd(
    input_csv, output_dir, states=None, name_format=None, exports=None, leads=None
):
    """
    Write the digital channels of each proximity zone to a RepeaterBook-Digital
    file. They're added to the zone of the same name, in order of distance.

    The other K7ABD files must be in output_dir already. A repeater in one of
    them is left out here. So is every repeater of a zone with Analog=Yes.

    :param leads: the same as for zones_to_k7abd
    :return: number of digital channels written
    """
    leads = leads or {}
    try:
        repeaters = list(rb.iter_repeaters(states=states, exports=exports))
    except rb.RepeaterbookAuthMissing:
        return 0  # zones_to_k7abd has logged it
    known = known_repeaters(output_dir)
    cities = city_locations(repeaters)
    modes = {}
    skipped = set()
    for r in repeaters:
        r_modes = repeater_modes(r)
        if r_modes and not _same_band(r):
            skipped.add("{} {}".format(r.get("Callsign"), r["Frequency"]))
            continue
        modes[id(r)] = [m for m in r_modes if not is_known(r, m, known, cities)]
    if skipped:
        logger.info(
            "Leaving out digital repeaters with a wrong input frequency: %s",
            ", ".join(sorted(skipped)),
        )

    zones = list(rb.proximity_zones(input_csv))
    fm_matched = rb.match_zones(repeaters, zones)
    matched = rb.match_zones(repeaters, zones, accept=lambda r: modes.get(id(r)))
    total = 0
    for name, slug, zone in zones:
        fm_only = any(
            rb.is_truthy(zone.get(f) or "") for f in (rb.CSV_ANALOG, *rb.ANALOG_FIELDS)
        )
        fm_repeaters = rb.fm_order(name, zone, fm_matched[name], leads, repeaters)
        fm_repeaters = [r for r in fm_repeaters if _has_fm_channel(r, name)]
        n_leads = max(int(zone.get(rb.CSV_LEAD) or 0), len(leads.get(name, ())))
        out_file = Path(output_dir) / "RepeaterBook-Digital__{}.csv".format(slug)
        with open(out_file, "w", newline="") as out:
            csvw = csv.DictWriter(out, fieldnames=k7abd.DIGITAL_MODES_CSV_FIELDS)
            csvw.writeheader()
            for r in () if fm_only else matched[name]:
                position = _position(r, zone, fm_repeaters, n_leads)
                for mode in modes[id(r)]:
                    csvw.writerow(repeater_to_row(r, mode, name, position, name_format))
                    total += 1
    logger.info("Add %s digital channels to RepeaterBook proximity zones", total)
    return total
