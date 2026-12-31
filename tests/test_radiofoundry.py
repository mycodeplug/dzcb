import logging
import re

import pytest

from dzcb.model import (
    AnalogChannel,
    Bandwidth,
    Codeplug,
    ContactType,
    DigitalChannel,
    GroupList,
    Ordering,
    Power,
    ScanList,
    Talkgroup,
    Zone,
)
from dzcb.output.radiofoundry import (
    GROUPLISTS_MAX,
    ZONES_MAX,
    Codeplug_to_radiofoundry_yaml,
)
from dzcb.recipe import CodeplugRecipe
import dzcb.tone


def section(text, name):
    """The lines of one top-level key, without the key itself"""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(name + ":"))
    out = []
    for line in lines[start + 1 :]:
        if not line.startswith(" "):
            break
        out.append(line)
    return out


def channel_dicts(text):
    """The channels as dicts of the text after each key"""
    channels = []
    for line in section(text, "channels"):
        if line.startswith("  - "):
            channels.append({"type": line[4:].rstrip(":")})
        else:
            key, _, value = line.strip().partition(": ")
            channels[-1][key] = value
    return channels


def repeater(name, talkgroups, frequency=440.0, **kwargs):
    grouplist = GroupList(name="{} TGS".format(name), contacts=talkgroups)
    channel = DigitalChannel(
        name=name,
        frequency=frequency,
        offset=5.0,
        static_talkgroups=list(talkgroups),
        grouplist=grouplist,
        **kwargs,
    )
    return channel, grouplist


def codeplug(channels, grouplists=(), zones=None, scanlists=()):
    contacts = {}
    for ch in channels:
        if isinstance(ch, DigitalChannel):
            for tg in ch.static_talkgroups + ([ch.talkgroup] if ch.talkgroup else []):
                contacts.setdefault(tg, tg)
    if zones is None:
        zones = [Zone("All", channels, channels)]
    return Codeplug(
        contacts=list(contacts),
        channels=channels,
        grouplists=grouplists,
        scanlists=scanlists,
        zones=zones,
    )


def talkgroups(count, start=1000):
    return tuple(Talkgroup("TG{}".format(n), n) for n in range(start, start + count))


def test_repeater_is_one_channel():
    tgs = (Talkgroup("Local", 2, timeslot=2), Talkgroup("Wide", 1, timeslot=1))
    channel, grouplist = repeater("Hill", tgs, color_code="7", power="Low")
    text = Codeplug_to_radiofoundry_yaml(codeplug([channel], [grouplist]))
    assert section(text, "contacts") == [
        '  - dmr: {id: cont1, name: "Local 2", ring: false, type: GroupCall, '
        "number: 2, openGD77: {timeSlotOverride: TS2}}",
        '  - dmr: {id: cont2, name: "Wide 1", ring: false, type: GroupCall, '
        "number: 1, openGD77: {timeSlotOverride: TS1}}",
    ]
    assert section(text, "groupLists") == [
        '  - {id: grp1, name: "Hill TGS", contacts: [cont1, cont2]}'
    ]
    assert channel_dicts(text) == [
        {
            "type": "dmr",
            "id": "ch1",
            "name": '"Hill"',
            "rxFrequency": "440 MHz",
            "txFrequency": "445 MHz",
            "power": "Low",
            "rxOnly": "false",
            "colorCode": "7",
            "timeSlot": "TS2",
            "contact": "cont1",
            "groupList": "grp1",
        }
    ]
    assert section(text, "zones") == ['  - {id: zone1, name: "All", A: [ch1], B: []}']


def test_digital_simplex_channel():
    tg = Talkgroup("Parrot", 9998, kind=ContactType.PRIVATE, timeslot=2)
    channel = DigitalChannel("Simplex", 441.0, talkgroup=tg)
    text = Codeplug_to_radiofoundry_yaml(codeplug([channel]))
    assert "type: PrivateCall, number: 9998" in section(text, "contacts")[0]
    (ch,) = channel_dicts(text)
    # no offset means simplex
    assert ch["rxFrequency"] == ch["txFrequency"] == "441 MHz"
    assert ch["timeSlot"] == "TS2"
    assert ch["contact"] == "cont1"
    assert "groupList" not in ch


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({}, {"bandwidth": "Wide", "rxTone": "~", "txTone": "~", "power": "High"}),
        ({"bandwidth": Bandwidth._20}, {"bandwidth": "Wide"}),
        ({"bandwidth": Bandwidth._125}, {"bandwidth": "Narrow"}),
        (
            {"tone_encode": "88.5", "tone_decode": "D023"},
            {"txTone": "{ctcss: 88.5 Hz}", "rxTone": "{dcs: 23}"},
        ),
        ({"rx_only": True}, {"rxOnly": "true"}),
        ({"power": Power.MED}, {"power": "Mid"}),
        ({"power": Power.TURBO}, {"power": "Max"}),
        ({"offset": -0.6}, {"rxFrequency": "146.96 MHz", "txFrequency": "146.36 MHz"}),
    ],
)
def test_analog_channel(kwargs, expected):
    text = Codeplug_to_radiofoundry_yaml(
        codeplug([AnalogChannel("FM", 146.96, **kwargs)])
    )
    (ch,) = channel_dicts(text)
    assert ch["type"] == "fm"
    assert {key: ch[key] for key in expected} == expected


def test_tones_that_dzcb_does_not_validate(monkeypatch, caplog):
    monkeypatch.setattr(dzcb.tone, "REQUIRE_VALID_TONE", False)
    channel = AnalogChannel("FM", 146.96, tone_encode="D754I", tone_decode="CSQ")
    caplog.clear()
    (ch,) = channel_dicts(Codeplug_to_radiofoundry_yaml(codeplug([channel])))
    assert ch["txTone"] == "{dcs: -754}"
    assert ch["rxTone"] == "~"
    assert "leaving out unknown tone 'CSQ'" in caplog.text


def test_names_are_quoted_and_shortened():
    tgs = (
        Talkgroup("Southwest Washington", 1, timeslot=2),
        Talkgroup('Say "Hi": #1', 2, timeslot=1),
    )
    channel, grouplist = repeater("201", tgs)
    text = Codeplug_to_radiofoundry_yaml(codeplug([channel], [grouplist]))
    contacts = section(text, "contacts")
    # the timeslot stays at the end of a shortened name
    assert 'name: "Southwest Wash 2"' in contacts[0]
    assert 'name: "Say \\"Hi\\": #1"' in contacts[1]
    # not a number
    assert channel_dicts(text)[0]["name"] == '"201"'


def test_zone_names_stay_unique_when_shortened():
    channels = [AnalogChannel("FM", 146.52)]
    zones = [Zone("Portland OR UHF 30mi", channels), Zone("Portland OR UHF 50mi", channels)]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, zones=zones))
    assert [line.split('"')[1] for line in section(text, "zones")] == [
        "Portland OR UHF",
        "Portland OR UH 2",
    ]


def test_same_rf_channels_stay_in_their_own_zones():
    # these compare equal, because Channel equality ignores the name
    north, south = AnalogChannel("North", 146.52), AnalogChannel("South", 146.52)
    zones = [Zone("N", [north], [north]), Zone("S", [south], [south])]
    text = Codeplug_to_radiofoundry_yaml(codeplug([north, south], zones=zones))
    assert section(text, "zones") == [
        '  - {id: zone1, name: "N", A: [ch1], B: []}',
        '  - {id: zone2, name: "S", A: [ch2], B: []}',
    ]


def test_scanlists_become_zones():
    channels = [AnalogChannel("A", 146.52), AnalogChannel("B", 146.54)]
    scanlists = [ScanList("All", channels), ScanList("Scan", channels[1:])]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, scanlists=scanlists))
    assert section(text, "zones") == [
        '  - {id: zone1, name: "All", A: [ch1, ch2], B: []}',
        '  - {id: zone2, name: "Scan", A: [ch2], B: []}',
    ]


def test_out_of_band_channels_are_left_out():
    channels = [AnalogChannel("220", 223.5), AnalogChannel("2m", 146.52)]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels))
    assert [ch["name"] for ch in channel_dicts(text)] == ['"2m"']


def test_long_grouplist_is_trimmed(caplog):
    caplog.set_level(logging.INFO)
    # a talkgroup from the overflow list goes first, then the end of the list
    tgs = (Talkgroup("PS1-DNU", 91111),) + talkgroups(33)
    channel, grouplist = repeater("Hill", tgs)
    text = Codeplug_to_radiofoundry_yaml(codeplug([channel], [grouplist]))
    members = section(text, "groupLists")[0].split("contacts: ")[1]
    assert members == "[{}]}}".format(
        ", ".join("cont{}".format(n) for n in range(2, 34))
    )
    assert "leaving out: PS1-DNU, TG1032" in caplog.text
    # the default talkgroup is one that the group list still has
    assert channel_dicts(text)[0]["contact"] == "cont2"
    # and the ones left out are still contacts
    assert len(section(text, "contacts")) == 34


def test_grouplists_are_shared_only_over_the_limit(caplog):
    tgs = talkgroups(2)

    def build(count):
        pairs = [
            repeater("R{}".format(n), tgs, frequency=440 + n / 80) for n in range(count)
        ]
        return Codeplug_to_radiofoundry_yaml(
            codeplug([ch for ch, _ in pairs], [gl for _, gl in pairs])
        )

    assert len(section(build(GROUPLISTS_MAX), "groupLists")) == GROUPLISTS_MAX
    text = build(GROUPLISTS_MAX + 1)
    assert len(section(text, "groupLists")) == 1
    assert {ch["groupList"] for ch in channel_dicts(text)} == {"grp1"}
    assert "group lists is over the limit" not in caplog.text


def test_too_many_grouplists(caplog):
    pairs = [
        repeater("R{}".format(n), talkgroups(1, start=n + 1), frequency=440 + n / 80)
        for n in range(GROUPLISTS_MAX + 1)
    ]
    text = Codeplug_to_radiofoundry_yaml(
        codeplug([ch for ch, _ in pairs], [gl for _, gl in pairs])
    )
    assert len(section(text, "groupLists")) == GROUPLISTS_MAX
    last = channel_dicts(text)[-1]
    # still usable on its default talkgroup
    assert "groupList" not in last
    assert last["contact"] == "cont{}".format(GROUPLISTS_MAX + 1)
    assert "leaving out: R76 TGS" in caplog.text


def zone_lists(text):
    """(name, channel ids) for each zone"""
    return [
        (line.split('"')[1], re.search(r"A: \[(.*?)\]", line).group(1).split(", "))
        for line in section(text, "zones")
    ]


def fm_channels(count):
    return [AnalogChannel("C{}".format(n), 146 + n / 200) for n in range(count)]


def ids(first, last):
    return ["ch{}".format(n) for n in range(first, last + 1)]


def test_full_zone_overflows_into_the_next(caplog):
    caplog.set_level(logging.INFO)
    channels = fm_channels(161)
    zones = [
        Zone("PNWDigital", channels),
        Zone("Exact", channels[:80]),
        Zone("Simplex", channels[:1]),
    ]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, zones=zones))
    assert zone_lists(text) == [
        ("PNWDigital", ids(1, 80)),
        ("PNWDigital-2", ids(81, 160)),
        ("PNWDigital-3", ids(161, 161)),
        ("Exact", ids(1, 80)),
        ("Simplex", ["ch1"]),
    ]
    assert "continuing in 'PNWDigital-2'" in caplog.text
    assert "leaving out" not in caplog.text


def test_overflow_zone_names_are_short_and_unique():
    channels = fm_channels(81)
    zones = [
        Zone("Seattle WA UHF 45mi", channels),
        Zone("Seattle WA UHF 60mi", channels),
        Zone("PNW", channels),
        Zone("PNW-2", channels[:1]),
    ]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, zones=zones))
    assert [name for name, _ in zone_lists(text)] == [
        "Seattle WA UHF 4",
        "Seattle WA UHF-2",
        "Seattle WA UHF 6",
        "Seattle WA UHF-3",
        "PNW",
        "PNW-3",
        "PNW-2",
    ]


def test_too_many_zones(caplog):
    channels = fm_channels(81)
    zones = [Zone("Big", channels)] + [
        Zone("Z{}".format(n), channels[:1]) for n in range(ZONES_MAX - 1)
    ]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, zones=zones))
    written = zone_lists(text)
    assert len(written) == ZONES_MAX
    assert written[1] == ("Big-2", ["ch81"])
    # the overflow zone counts toward the limit
    assert "Zones: 69 is over the limit of 68, leaving out: Z66" in caplog.text


def test_too_many_channels(caplog):
    channels = [
        AnalogChannel("C{}".format(n), 401.0 + n / 80, dedup_key=n) for n in range(1025)
    ]
    zones = [Zone("End", channels[-2:])]
    text = Codeplug_to_radiofoundry_yaml(codeplug(channels, zones=zones))
    assert len(channel_dicts(text)) == 1024
    # no reference to the channel that was left out
    assert "A: [ch1024]" in section(text, "zones")[0]
    assert "leaving out: C1024" in caplog.text


def test_talkgroup_on_both_timeslots_warns(caplog):
    one, gl_one = repeater("Hill", (Talkgroup("USA", 3100, timeslot=1),))
    two, gl_two = repeater(
        "Valley", (Talkgroup("USA", 3100, timeslot=2),), frequency=441.0
    )
    text = Codeplug_to_radiofoundry_yaml(codeplug([one, two], [gl_one, gl_two]))
    # each repeater's default talkgroup is right
    assert [(ch["contact"], ch["timeSlot"]) for ch in channel_dicts(text)] == [
        ("cont1", "TS1"),
        ("cont2", "TS2"),
    ]
    assert "Talkgroup 'USA' (3100) is on both timeslots" in caplog.text
    assert "it's on timeslot 2 at: Valley" in caplog.text


def test_most_used_timeslot_comes_first(caplog):
    # by name and timeslot, the slot 1 contact would come first
    pairs = [
        repeater("Odd", (Talkgroup("USA", 3100, timeslot=1),)),
        repeater("Hill", (Talkgroup("USA", 3100, timeslot=2),), frequency=441.0),
        repeater("Valley", (Talkgroup("USA", 3100, timeslot=2),), frequency=442.0),
    ]
    # channels with one talkgroup don't count: they use their own contact
    simplex = [
        DigitalChannel(
            "S{}".format(n), 443.0 + n, talkgroup=Talkgroup("USA", 3100, timeslot=1)
        )
        for n in range(3)
    ]
    text = Codeplug_to_radiofoundry_yaml(
        codeplug([ch for ch, _ in pairs] + simplex, [gl for _, gl in pairs])
    )
    assert "id: cont1" in section(text, "contacts")[0]
    assert "TS2" in section(text, "contacts")[0]
    assert "it's on timeslot 1 at: Odd" in caplog.text
    # every channel still starts on the right timeslot
    assert [(ch["contact"], ch["timeSlot"]) for ch in channel_dicts(text)] == [
        ("cont2", "TS1"),
        ("cont1", "TS2"),
        ("cont1", "TS2"),
        ("cont2", "TS1"),
        ("cont2", "TS1"),
        ("cont2", "TS1"),
    ]


def test_same_talkgroup_and_timeslot_does_not_warn(caplog):
    tgs = (Talkgroup("USA", 3100, timeslot=2),)
    one, gl_one = repeater("Hill", tgs)
    two, gl_two = repeater("Valley", tgs, frequency=441.0)
    Codeplug_to_radiofoundry_yaml(codeplug([one, two], [gl_one, gl_two]))
    assert "both timeslots" not in caplog.text


def test_excluded_grouplist():
    hill, gl_hill = repeater("Hill", talkgroups(2))
    valley, gl_valley = repeater("Valley", talkgroups(2), frequency=441.0)
    cp = codeplug([hill, valley], [gl_hill, gl_valley]).filter(
        exclude=Ordering(grouplists=["Hill"])
    )
    ch_hill, ch_valley = channel_dicts(Codeplug_to_radiofoundry_yaml(cp))
    assert ch_hill["contact"] == "cont1"
    assert "groupList" not in ch_hill
    assert ch_valley["groupList"] == "grp1"


def test_empty_codeplug():
    text = Codeplug_to_radiofoundry_yaml(Codeplug())
    for key in ("contacts", "groupLists", "channels", "zones"):
        assert "\n{}: []\n".format(key) in text


def test_complex_codeplug(complex_codeplug):
    text = Codeplug_to_radiofoundry_yaml(complex_codeplug)
    assert len(channel_dicts(text)) == 9


TEMPLATE = """\
# my radio
---
version: 0.14.0
settings:
  defaultID: id1
  boot:
    message1: N0CALL # call

    message2: "Name: Me"
radioIDs:
  - dmr: {id: id1, name: N0CALL, number: 1234567}
channels:
  - fm:
      id: ch1
      name: Old channel
positioning:
  - aprs: {id: aprs1, revert: ch1}
radioFoundry:
  modeSettings:
    YSF: {callsign: N0CALL}
...
"""


def test_template_settings_are_copied(caplog):
    cp = codeplug([AnalogChannel("FM", 146.52)])
    plain = Codeplug_to_radiofoundry_yaml(cp)
    text = Codeplug_to_radiofoundry_yaml(cp, template=TEMPLATE)
    assert text.splitlines()[:14] == [
        "# RadioFoundry codeplug generated by dzcb",
        "---",
        "version: 0.15.1",
        "settings:",
        "  defaultID: id1",
        "  boot:",
        "    message1: N0CALL # call",
        '    message2: "Name: Me"',
        "radioIDs:",
        "  - dmr: {id: id1, name: N0CALL, number: 1234567}",
        "radioFoundry:",
        "  modeSettings:",
        "    YSF: {callsign: N0CALL}",
        "contacts: []",
    ]
    # the rest is what dzcb writes without a template
    assert text.partition("contacts:")[2] == plain.partition("contacts:")[2]
    assert "Old channel" not in text
    assert "ignoring positioning" in caplog.text


def test_template_date():
    template = 'settings:\n  boot: {message1: "$DATE"}\n'
    text = Codeplug_to_radiofoundry_yaml(Codeplug(), template=template)
    assert re.search(r'message1: "\d{4}-\d\d-\d\d"', text)


def test_template_without_settings():
    with pytest.raises(ValueError, match="none of these sections"):
        Codeplug_to_radiofoundry_yaml(Codeplug(), template="channels: []\n")


def test_template_fallback_channel_warns(caplog):
    template = "radioFoundry:\n  systems:\n    - {id: sys1, fallback: ch3}\n"
    Codeplug_to_radiofoundry_yaml(Codeplug(), template=template)
    assert "fallback names a channel" in caplog.text


def test_recipe_templates(tmp_path):
    k7abd_dir = tmp_path / "k7abd"
    k7abd_dir.mkdir()
    (k7abd_dir / "Analog__Simplex.csv").write_text(
        "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,"
        "CTCSS Encode,TX Prohibit\n"
        "Simplex,FM,25K,High,146.52,146.52,Off,Off,Off\n"
    )
    templates = [tmp_path / "one.yaml", tmp_path / "two.yaml"]
    for path in templates:
        path.write_text(TEMPLATE)
    CodeplugRecipe(source_k7abd=[k7abd_dir], output_radiofoundry=templates).generate(
        tmp_path / "out"
    )
    outputs = sorted((tmp_path / "out" / "radiofoundry").iterdir())
    assert [p.name for p in outputs] == ["one.yaml", "two.yaml"]
    assert "number: 1234567" in outputs[0].read_text()
