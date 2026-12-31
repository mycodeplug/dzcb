"""
dzcb.k7abd - read k7abd anytone-codeplug-builder CSV files

These files are provided by PNWDigital and generated from repeaterbook CSV,
and fully describe how to build a complex code plug.

A k7abd is given as a directory or a .zip file and contains files of the
following format.

  * Analog__name-%Y-%m-%d.csv
    * Analog simplex and repeater frequencies. The "name" in the filename is
      not used. Only the Zone in the CSV makes it to the codeplug.
  * Digital-Others__name-%Y-%m-%d.csv
    * Digital simplex channels with 1:1 talkgroup mapping
  * Digital-Repeaters__name-%Y-%m-%d.csv
    * Digital repeater network provides talkgroup matrix
    * 1 channel is created per talkgroup per repeater. In this configuration
      the Zone name is the repeater name/code
  * Talkgroups__name-%Y-%m-%d.csv
    * Provides talkgroup name/number mapping
    * "name" in the filename should match with an associated Digital-Repeaters CSV
  * YSF__name-%Y-%m-%d.csv
    * System Fusion (C4FM) simplex and repeater frequencies. This is a dzcb
      extension to the format. Like Analog, the "name" is not used.
  * RepeaterBook-Digital__name.csv
    * DMR, P25, NXDN and YSF channels that dzcb.repeaterbook_digital writes for
      proximity zones. They're added to the zone of the same name.
"""
import csv
import logging
from pathlib import Path

import attr

from dzcb.model import (
    AdmitCriteria,
    AnalogChannel,
    Codeplug,
    Contact,
    ContactType,
    DigitalChannel,
    GroupList,
    NXDNChannel,
    P25Channel,
    ScanList,
    Talkgroup,
    YSFChannel,
    YSFVoice,
    Zone,
)
import dzcb.tone
from dzcb.util import unique_name


logger = logging.getLogger(__name__)

OFF = "Off"

ZONE = "Zone"
CHANNEL_NAME = "Channel Name"
BANDWIDTH = "Bandwidth"
POWER = "Power"
RX_FREQ = "RX Freq"
TX_FREQ = "TX Freq"
CTCSS_DECODE = "CTCSS Decode"
CTCSS_ENCODE = "CTCSS Encode"
TX_PROHIBIT = "TX Prohibit"
TX_PERMIT = "TX Permit"
TX_DGID = "TX DG-ID"
RX_DGID = "RX DG-ID"
VOICE = "Voice"
MODE = "Mode"
POSITION = "Position"
COLOR_CODE = "Color Code"
NAC = "NAC"
RAN = "RAN"
TALKGROUPS = "Talkgroups"
DIGITAL_MODES = ("DMR", "P25", "NXDN", "YSF")
DIGITAL_MODES_CSV_FIELDS = [
    ZONE,
    CHANNEL_NAME,
    MODE,
    POWER,
    RX_FREQ,
    TX_FREQ,
    COLOR_CODE,
    TALKGROUPS,
    NAC,
    RAN,
    TX_DGID,
    RX_DGID,
    POSITION,
]
ANALOG_CSV_FIELDS = [
    ZONE,
    CHANNEL_NAME,
    BANDWIDTH,
    POWER,
    RX_FREQ,
    TX_FREQ,
    CTCSS_DECODE,
    CTCSS_ENCODE,
    TX_PROHIBIT,
]


def Talkgroups_map_from_csv(talkgroups_csv):
    talkgroups_by_name = {}
    for row in csv.reader(talkgroups_csv):
        if not any(cell.strip() for cell in row):
            continue  # blank line
        tg_name, tg_id = row[:2]
        ct_type = ContactType.GROUP
        if tg_id.endswith(("P", "p")):
            tg_id = tg_id[:-1]
            ct_type = ContactType.PRIVATE
        talkgroups_by_name.setdefault(
            tg_name,
            Contact(
                name=tg_name,
                dmrid=tg_id,
                kind=ct_type,
            ),
        )
    return talkgroups_by_name


def Codeplug_from_zone_dicts(zone_dicts):
    """
    :param zone_dicts: dict of ZoneName -> [DigitalChannel, AnalogChannel, etc... ]
    """
    contacts = set()
    channels = list()
    grouplists = list()
    scanlists = list()
    zones = list()

    grouplist_contacts = {}
    # a repeater that's in several zones has to be the same channel in each, so
    # give it the same group list
    shared_grouplists = {}

    def update_static_talkgroups(ch):
        contacts.update(ch.static_talkgroups)
        name = "{} TGS".format(ch.code or ch.name[:5])
        members = tuple(ch.static_talkgroups)
        key = (name, members)
        if key in shared_grouplists:
            return attr.evolve(ch, grouplist=shared_grouplists[key])
        # Outputs refer to a group list by name, so two repeaters with
        # different talkgroups can't share one
        if grouplist_contacts.get(name, members) != members:
            name = unique_name(
                name,
                {n for n, m in grouplist_contacts.items() if m != members},
            )
        grouplist_contacts[name] = members
        grouplist = GroupList(
            name=name,
            contacts=ch.static_talkgroups,
        )
        grouplists.append(grouplist)
        shared_grouplists[key] = grouplist
        return attr.evolve(ch, grouplist=grouplist)

    all_channels = {}
    for zname, zchannels in zone_dicts.items():
        updated_channels = []
        zscanlist = ScanList(
            name=zname,
            channels=updated_channels,
        )
        for ch in zchannels:
            if isinstance(ch, DigitalChannel):
                if ch.static_talkgroups:
                    ch = update_static_talkgroups(ch)
                if ch.talkgroup:
                    contacts.add(ch.talkgroup)
            if ch.scanlist is None:
                ch = attr.evolve(ch, scanlist=zscanlist)
            # if the existing channel with this short name doesn't hash to
            # the current channel, then append a number until it does.
            # This will ensure all same short named channels get the same
            # unique suffix
            while all_channels.get(ch.short_name) not in (ch, None):
                ch = attr.evolve(ch, dedup_key=ch._dedup_key + 1)
            stored_ch = all_channels.get(ch.short_name)
            if stored_ch is not None:
                # the same channel in another zone: only one copy is kept in
                # Codeplug.channels, so share its identity with the others
                ch = attr.evolve(ch, uid=stored_ch._uid)
            all_channels[ch.short_name] = ch
            updated_channels.append(ch)
        scanlists.append(attr.evolve(zscanlist, channels=updated_channels))
        zones.append(
            Zone(
                name=zname,
                channels_a=updated_channels,
                channels_b=updated_channels,
            )
        )
    channels.extend(all_channels.values())
    return Codeplug(
        # `contacts` is a set, so sort by everything that can differ. Otherwise a
        # talkgroup on both timeslots changes places from one run to the next.
        contacts=sorted(
            contacts, key=lambda c: (c.name, c.timeslot.value, c.dmrid, c.kind.value)
        ),
        channels=channels,
        grouplists=grouplists,
        scanlists=sorted(list(scanlists), key=lambda s: s.name),
        zones=sorted(zones, key=lambda z: z.name),
    )


def _is_on(value):
    return (value or "").strip().lower() in ("on", "yes", "true", "1")


def Analog_from_csv(analog_repeaters_csv):
    zones = {}
    csvr = csv.DictReader(analog_repeaters_csv)
    for r in csvr:
        try:
            zname = r[ZONE]
            zname, found, code = zname.partition(";")
            name = r[CHANNEL_NAME]
            frequency = float(r[RX_FREQ])
            # the model rounds this to 10 Hz, which keeps odd splits such as 5.05 MHz
            offset = float(r[TX_FREQ]) - frequency
            power = r[POWER]
            bandwidth = r[BANDWIDTH].rstrip("K")
            tone_encode = (
                r[CTCSS_ENCODE] if r[CTCSS_ENCODE].lower() not in ("off", "") else None
            )
            tone_decode = (
                r[CTCSS_DECODE] if r[CTCSS_DECODE].lower() not in ("off", "") else None
            )
            rx_only = _is_on(r.get(TX_PROHIBIT))
            zones.setdefault(zname, []).append(
                AnalogChannel(
                    name=name,
                    code=code or None,
                    frequency=frequency,
                    offset=offset,
                    tone_encode=tone_encode,
                    tone_decode=tone_decode,
                    power=power,
                    bandwidth=bandwidth,
                    rx_only=rx_only,
                )
            )
        except ValueError as ve:
            logger.info("Skipping channel {} / {}: {}".format(zname, name, ve))
    return zones


def YSF_from_csv(ysf_csv):
    """
    Read a YSF file. Zone, Channel Name, RX Freq and TX Freq are required; the
    other columns may be blank or missing.

    :param ysf_csv: iterable of CSV lines
    :return: dict of zone_name -> list of YSFChannel
    """
    zones = {}
    for r in csv.DictReader(ysf_csv):
        zname, _, code = r[ZONE].partition(";")
        name = r[CHANNEL_NAME]
        try:
            frequency = float(r[RX_FREQ])
            channel = YSFChannel(
                name=name,
                code=code or None,
                frequency=frequency,
                offset=float(r[TX_FREQ]) - frequency,
                power=(r.get(POWER) or "").strip() or "High",
                rx_only=_is_on(r.get(TX_PROHIBIT)),
                tx_dgid=(r.get(TX_DGID) or "").strip() or 0,
                rx_dgid=(r.get(RX_DGID) or "").strip() or 0,
                voice=(r.get(VOICE) or "").strip().upper() or YSFVoice.DN,
            )
        except ValueError as ve:
            logger.warning("Skipping YSF channel %s / %s: %s", zname, name, ve)
            continue
        zones.setdefault(zname, []).append(channel)
    return zones


class TalkgroupResolver:
    """
    Turn talkgroups from RepeaterBook into Talkgroup objects that agree with
    the contacts from the other files.
    """

    def __init__(self, contacts):
        self.by_id = {}
        self.names = set()
        for ct in contacts:
            self.names.add(ct.name)
            if ct.kind is ContactType.GROUP:
                self.by_id.setdefault(int(ct.dmrid), ct)

    def resolve(self, number, timeslot, name):
        """
        :return: Talkgroup, with the name that its number already has. None if
            the number is new but another contact has the name.
        """
        contact = self.by_id.get(number)
        if contact is None:
            contact = Contact(name=name or "TG {}".format(number), dmrid=number)
            if contact.name in self.names:
                logger.info(
                    "Leaving out RepeaterBook talkgroup %r (%s): another contact has that name",
                    name,
                    number,
                )
                return None
            self.names.add(contact.name)
            self.by_id[number] = contact
        return Talkgroup(name=contact.name, dmrid=number, timeslot=timeslot)


def _dmr_talkgroups(cell, resolver):
    """Read "timeslot:number:name;..." """
    talkgroups = []
    for item in (cell or "").split(";"):
        if not item:
            continue
        timeslot, number, name = item.split(":", 2)
        tg = resolver.resolve(int(number), timeslot, name)
        if tg and tg not in talkgroups:
            talkgroups.append(tg)
    return sorted(talkgroups, key=lambda tg: tg.name)


def RepeaterBookDigital_from_csv(digital_csv, resolver):
    """
    Read a RepeaterBook-Digital file

    :param digital_csv: iterable of CSV lines
    :param resolver: TalkgroupResolver, the same one for every file
    :return: dict of zone_name -> list of (position, channel). The position is
        how many of the zone's FM channels go before this one
    """
    zones = {}
    for r in csv.DictReader(digital_csv):
        zname = r[ZONE].partition(";")[0]
        try:
            frequency = float(r[RX_FREQ])
            common = dict(
                name=r[CHANNEL_NAME],
                frequency=frequency,
                offset=float(r[TX_FREQ]) - frequency,
                power=r[POWER],
            )
            position = int(r[POSITION])
            mode = r[MODE]
            if mode == "DMR":
                color_code = int(r[COLOR_CODE])
                if not 0 <= color_code <= 15:
                    raise ValueError("invalid color code {}".format(color_code))
                talkgroups = _dmr_talkgroups(r[TALKGROUPS], resolver)
                channel = DigitalChannel(
                    color_code=str(color_code),  # like the other files
                    static_talkgroups=talkgroups,
                    unknown_talkgroups=not talkgroups,
                    **common,
                )
            elif mode == "P25":
                channel = P25Channel(nac=int(r[NAC] or "293", 16), **common)
            elif mode == "NXDN":
                channel = NXDNChannel(ran=r[RAN] or 0, **common)
            elif mode == "YSF":
                channel = YSFChannel(
                    tx_dgid=r[TX_DGID] or 0, rx_dgid=r[RX_DGID] or 0, **common
                )
            else:
                raise ValueError("unknown mode {!r}".format(mode))
        except ValueError as ve:
            logger.info("Skipping channel %s / %s: %s", zname, r[CHANNEL_NAME], ve)
            continue
        zones.setdefault(zname, []).append((position, channel))
    return zones


def insert_channels(zones_dict, in_zones):
    """
    Put channels from RepeaterBookDigital_from_csv in their zones

    :param in_zones: dict of zone_name -> list of (position, channel)
    """
    for zname, positioned in in_zones.items():
        channels = list(zones_dict.get(zname, ()))
        # from the end, so that the earlier positions stay right
        for position, ch in reversed(sorted(positioned, key=lambda p: p[0])):
            channels.insert(position, ch)
        zones_dict[zname] = channels


def DigitalRepeaters_from_k7abd_csv(digital_repeaters_csv, talkgroups_by_name):
    """
    read a talkgroup matrix and yield DigitalChannel

    :param digital_repeaters_csv: iterable of CSV lines: ... see code ;]
    :param talkgroups_by_name: map of tg_name -> Talkgroup
    :return: iterable of DigitalChannel with static_talkgroups ready to be expanded
        and converted into group/scan lists.
    """
    csvr = csv.DictReader(digital_repeaters_csv)
    for r in csvr:
        _ = r.pop("Comment", None)
        zname, found, code = r.pop("Zone Name").partition(";")
        frequency = float(r.pop("RX Freq"))
        if not frequency:
            logger.info(
                "%s: Excluding repeater, %s with no frequency",
                digital_repeaters_csv,
                zname,
            )
            continue
        offset = float(r.pop("TX Freq")) - frequency
        color_code = r.pop("Color Code")
        power = r.pop("Power")
        talkgroups = []
        for tg_name, timeslot in r.items():
            if timeslot.strip() == "-":
                continue
            try:
                talkgroups.append(
                    Talkgroup.from_contact(
                        talkgroups_by_name[tg_name],
                        timeslot,
                    )
                )
            except KeyError:
                logger.warning(
                    "'%s' references unknown talkgroup '%s'. Ignored.",
                    zname,
                    tg_name,
                )
            except ValueError:
                logger.info(
                    "%s: Ignoring ValueError from %s:%s",
                    digital_repeaters_csv,
                    tg_name,
                    timeslot,
                )
        repeater = DigitalChannel(
            name=zname,
            code=code or None,
            frequency=frequency,
            offset=offset,
            color_code=color_code,
            power=power,
            static_talkgroups=sorted(talkgroups, key=lambda tg: tg.name),
        )
        yield repeater


def _admit_criteria(tx_permit, channel_name):
    """
    Convert a "TX Permit" cell to AdmitCriteria, ignoring case and extra spaces.

    A missing column or blank cell means "Same Color Code". So does an unknown
    value, with a warning.
    """
    value = (tx_permit or "").strip()
    if not value:
        return AdmitCriteria.SAME_COLOR
    for criteria in AdmitCriteria:
        if criteria.value.lower() == value.lower():
            return criteria
    logger.warning(
        "%r has unknown TX Permit %r. Using %r.",
        channel_name,
        tx_permit,
        AdmitCriteria.SAME_COLOR.value,
    )
    return AdmitCriteria.SAME_COLOR


def DigitalChannels_from_k7abd_csv(digital_others_csv, talkgroups_by_name):
    """
    read a Digital-Others files and yield DigitalChannel

    :param digital_others_csv: iterable of CSV lines: ... see code ;]
    :param talkgroups_by_name: map of tg_name -> Talkgroup
    :return: dict of zone_name -> tuple of DigitalChannel (with talkgroup set)
    """
    zones = {}
    csvr = csv.DictReader(digital_others_csv)
    for r in csvr:
        _ = r.pop("Comment", None)
        zname = r.pop("Zone Name", None)
        if zname is None:
            zname = r.pop("Zone")
        else:
            r.pop("Zone", None)
        zname, found, code = zname.partition(";")
        name = r.pop("Channel Name")
        frequency = float(r.pop("RX Freq"))
        offset = float(r.pop("TX Freq")) - frequency
        color_code = r.pop("Color Code")
        power = r.pop("Power")
        tg_name = r.pop("Talk Group")
        admit_criteria = _admit_criteria(r.pop(TX_PERMIT, None), name)
        try:
            talkgroup = Talkgroup.from_contact(
                talkgroups_by_name[tg_name],
                r.pop("TimeSlot"),
            )
        except KeyError:
            logger.warning(
                "'%s/%s' references unknown talkgroup '%s'. Ignored.",
                zname,
                name,
                tg_name,
            )
            continue
        zones.setdefault(zname, []).append(
            DigitalChannel(
                name=name,
                code=code or None,
                frequency=frequency,
                offset=offset,
                color_code=color_code,
                power=power,
                talkgroup=talkgroup,
                admit_criteria=admit_criteria,
            )
        )
    return zones


def _log_zones_channels(in_zones, log_filename=None, level=logging.DEBUG):
    filename_str = ""
    if log_filename:
        filename_str = " from {}".format(log_filename)
    total_channels = sum(len(z) for z in in_zones.values())
    logger.log(
        level,
        "Load %s zones (%s channels)%s",
        len(in_zones),
        total_channels,
        filename_str,
    )


def update_zones_channels(zones_dict, in_zones, log_filename=None, merge=False):
    """
    Update `zones_dict` with the contents of `in_zones`

    :param log_filename: used for logging only
    :param merge: append channels to an existing zone of the same name
        instead of adding a renamed copy (e.g. an analog and a digital file
        contributing to one mixed zone), skipping channels it already has
    """
    _log_zones_channels(in_zones, log_filename)
    for zname, zchannels in in_zones.items():
        if merge and zname in zones_dict:
            # Channel equality ignores the name, so compare that too
            merged = list(zones_dict[zname])
            seen = {(ch.name, ch) for ch in merged}
            for ch in zchannels:
                if (ch.name, ch) not in seen:
                    seen.add((ch.name, ch))
                    merged.append(ch)
            zones_dict[zname] = tuple(merged)
            continue
        zones_dict[unique_name(zname, zones_dict)] = zchannels


def Codeplug_from_k7abd(input_dir, merge_zones=False):
    """
    :param input_dir: directory on the filesystem containing K7ABD ACB files
    :param merge_zones: combine zones of the same name from different files into
        one zone, in load order (Analog, Digital-Others, Digital-Repeaters, YSF
        files, each sorted by name); otherwise later ones get a numbered name
    :return: Codeplug
    """
    d = Path(input_dir)
    zones = {}
    talkgroups = {}
    all_talkgroups_by_name = {}
    total_files = 0
    if not dzcb.tone.REQUIRE_VALID_TONE:
        logger.warning(
            "REQUIRE_VALID_TONE=0: resulting codeplug files may contain invalid entries"
        )
    for p in sorted(d.glob("Analog__*.csv")):
        update_zones_channels(
            zones,
            Analog_from_csv(p.read_text().splitlines()),
            log_filename=p,
            merge=merge_zones,
        )
        total_files += 1
    for p in sorted(d.glob("Talkgroups__*.csv")):
        name = p.name.replace("Talkgroups__", "").replace(".csv", "")
        talkgroups[name] = Talkgroups_map_from_csv(p.read_text().splitlines())
        logger.debug("Load %s talkgroups from %s", len(talkgroups[name]), p)
        # XXX: potential bug here if talkgroup definitions differ between files
        all_talkgroups_by_name.update(talkgroups[name])
    for p in sorted(d.glob("Digital-Others__*.csv")):
        update_zones_channels(
            zones,
            DigitalChannels_from_k7abd_csv(
                p.read_text().splitlines(), all_talkgroups_by_name
            ),
            log_filename=p,
            merge=merge_zones,
        )
        total_files += 1
    for p in sorted(d.glob("Digital-Repeaters__*.csv")):
        zname = p.name.replace("Digital-Repeaters__", "").replace(".csv", "")
        # merge Talkgroup files, but prefer talkgroup names from this zone
        tg_csv = all_talkgroups_by_name.copy()
        try:
            tg_csv.update(talkgroups[zname])
        except KeyError:
            logger.debug("Talkgroups__%s.csv was not found. Ignored.", zname)
        update_zones_channels(
            zones,
            {
                zname: tuple(
                    DigitalRepeaters_from_k7abd_csv(p.read_text().splitlines(), tg_csv)
                )
            },
            log_filename=p,
            merge=merge_zones,
        )
        total_files += 1
    for p in sorted(d.glob("YSF__*.csv")):
        update_zones_channels(
            zones,
            YSF_from_csv(p.read_text().splitlines()),
            log_filename=p,
            merge=merge_zones,
        )
        total_files += 1
    # the talkgroups that the other files' channels use, then the rest by name
    contacts = [
        tg
        for zchannels in zones.values()
        for ch in zchannels
        if isinstance(ch, DigitalChannel)
        for tg in (*ch.static_talkgroups, *([ch.talkgroup] if ch.talkgroup else ()))
    ] + list(all_talkgroups_by_name.values())
    resolver = TalkgroupResolver(contacts)
    for p in sorted(d.glob("RepeaterBook-Digital__*.csv")):
        in_zones = RepeaterBookDigital_from_csv(p.read_text().splitlines(), resolver)
        _log_zones_channels(in_zones, log_filename=p)
        insert_channels(zones, in_zones)
        total_files += 1
    _log_zones_channels(
        in_zones=zones,
        log_filename="{} total files".format(total_files),
        level=logging.INFO,
    )
    return Codeplug_from_zone_dicts(zones)
