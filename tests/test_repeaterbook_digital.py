"""Digital repeaters from RepeaterBook, from its records to each output"""
import csv
import json

import pytest

from dzcb import repeaterbook
from dzcb import repeaterbook_digital as rbd
from dzcb.anytone import Codeplug_to_anytone_csv
from dzcb.farnsworth import Codeplug_to_json
from dzcb.gb3gf import Codeplug_to_gb3gf_opengd77_csv
from dzcb.k7abd import Codeplug_from_k7abd
from dzcb.model import (
    AnalogChannel,
    Codeplug,
    DigitalChannel,
    NXDNChannel,
    P25Channel,
    YSFChannel,
    Zone,
)
from dzcb.output.dmrconfig import CodeplugIndexLookup, Dmrconfig_Codeplug
from dzcb.output.radiofoundry import Codeplug_to_radiofoundry_yaml
from dzcb.recipe import CodeplugRecipe

SEATTLE = (47.61, -122.33)
SPOKANE = (47.66, -117.43)


def rpt(call, city="Seattle", at=SEATTLE, freq="440.1000", landmark="", **fields):
    """A made up record with the API's fields and types"""
    return {
        "Callsign": call,
        "Frequency": freq,
        "Input Freq": "{:.4f}".format(float(freq) + 5),
        "PL": "100.0",
        "TSQ": "",
        "Nearest City": city,
        "Landmark": landmark,
        "Lat": str(at[0]),
        "Long": str(at[1]),
        "FM Analog": "No",
        "DMR": "No",
        "DMR Color Code": "",
        "APCO P-25": "No",
        "P-25 NAC": "",
        "NXDN": "No",
        "System Fusion": "No",
        "Notes": "",
        **{k.replace("_", " "): v for k, v in fields.items()},
    }


def dmr(call, *args, cc=1, **kwargs):
    return rpt(call, *args, DMR="Yes", DMR_Color_Code=cc, **kwargs)


PROX = """\
Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm){extra}
Seattle,47.61,-122.33,30,miles,70cm{value}
"""


@pytest.fixture
def build(monkeypatch, tmp_path):
    """Build a codeplug from repeaters and K7ABD files, through the recipe"""

    def _build(repeaters, files=(), extra="", value=""):
        monkeypatch.setattr(repeaterbook, "iter_cached_repeaters", lambda states: iter(repeaters))
        k7abd_dir = tmp_path / "k7abd"
        k7abd_dir.mkdir()
        for name, text in dict(files).items():
            (k7abd_dir / name).write_text(text)
        prox = tmp_path / "prox.csv"
        prox.write_text(PROX.format(extra=extra, value=value))
        recipe = CodeplugRecipe(source_k7abd=[k7abd_dir], source_repeaterbook_proximity=[prox])
        recipe.initialize(tmp_path / "out")
        recipe.source()
        recipe.codeplug()
        recipe.deinitialize()
        return recipe

    return _build


ALL_MODES = [
    rpt("W7FM", freq="441.1000", FM_Analog="Yes", System_Fusion="Yes"),
    dmr("W7DMR", freq="441.2000", cc=3),
    rpt("W7PTF", freq="441.3000", APCO_P_25="Yes"),
    rpt("W7NX", freq="441.4000", NXDN="Yes", **{"NXDN RAN": "5"}),
    rpt("W7DST", freq="441.5000", **{"D-Star": "Yes"}),
]
ALL_MODES[2].update({"APCO P-25": "Yes", "P-25 NAC": "D60"})


def test_modes_join_the_fm_zone(build):
    cp = build(ALL_MODES)._codeplug
    (zone,) = cp.zones
    assert [(type(ch), ch.name) for ch in zone.unique_channels] == [
        (AnalogChannel, "W7FM Seattle"),
        (YSFChannel, "W7FM YSF Seattle"),
        (DigitalChannel, "W7DMR DMR Seattle"),
        (P25Channel, "W7PTF P25 Seattle"),
        (NXDNChannel, "W7NX NXDN Seattle"),
    ]
    _, ysf, dmr_ch, p25, nxdn = zone.unique_channels
    assert (ysf.tx_dgid, ysf.rx_dgid) == (0, 0)
    assert dmr_ch.color_code == "3"
    assert dmr_ch.transmit_frequency == 446.2
    assert p25.nac == 0xD60
    assert nxdn.ran == 5


def test_radiofoundry_modes(build):
    text = Codeplug_to_radiofoundry_yaml(build(ALL_MODES)._codeplug)
    assert (
        "radioFoundry: {mode: P25, transmit: true, settings: {rxNac: 0xD60, txNac: 0xD60}}"
        in text
    )
    assert (
        "radioFoundry: {mode: NXDN, transmit: true, "
        "settings: {rate9600: false, rxRan: 5, txRan: 5}}"
    ) in text
    assert "mode: YSF" in text


def test_other_outputs_only_get_dmr(build, tmp_path):
    cp = build(ALL_MODES)._codeplug_expanded
    names = ["W7FM Seattle", "W7DMR DMR Seattl"]
    Codeplug_to_anytone_csv(cp, tmp_path, models=["878_1_21"])
    with (tmp_path / "878_1_21" / "Channel.CSV").open() as f:
        assert [r["Channel Name"] for r in csv.DictReader(f)] == names
    Codeplug_to_gb3gf_opengd77_csv(cp, tmp_path)
    with (tmp_path / "Channels.csv").open() as f:
        assert [r["Channel Name"] for r in csv.DictReader(f, delimiter=";")] == names
    channels = json.loads(Codeplug_to_json(cp))["Channels"]
    assert [ch["Name"] for ch in channels] == names
    assert channels[1]["ContactName"] == "None"
    dmrconfig = "\n".join(Dmrconfig_Codeplug.from_codeplug(cp).render())
    assert "W7DMR" in dmrconfig
    assert "P25" not in dmrconfig and "NXDN" not in dmrconfig


def test_analog_zone_has_no_digital(build):
    cp = build(ALL_MODES, extra=",Analog", value=",Yes")._codeplug
    assert [ch.name for ch in cp.channels] == ["W7FM Seattle"]


def test_unusable_records_are_left_out(build):
    cp = build(
        [
            dmr("GOOD"),
            dmr("NOCC", cc="", freq="440.2000"),
            dmr("SPLIT", freq="440.3000", **{"Input Freq": "146.5000"}),
        ]
    )._codeplug
    assert [ch.name for ch in cp.channels] == ["GOOD DMR Seattle"]


REPEATERS_CSV = """\
Zone Name,Comment,Power,RX Freq,TX Freq,Color Code,Washington 1,Local
Seattle/Cap Hill;SEC,,High,440.1000,445.1000,1,1,2
"""
TALKGROUPS_CSV = "Washington 1,3153\nLocal,3181\n"
FILES = {
    "Digital-Repeaters__Net.csv": REPEATERS_CSV,
    "Talkgroups__Net.csv": TALKGROUPS_CSV,
}


def test_repeater_in_k7abd_file_is_left_out(build):
    cp = build([dmr("SAME"), dmr("OTHER", freq="440.2000")], FILES)._codeplug
    assert [ch.name for ch in cp.channels] == ["Seattle/Cap Hill", "OTHER DMR Seattle"]


@pytest.mark.parametrize(
    "description, repeater, same",
    [
        ("Salem/Popcorn", dmr("K7A", "Salem", landmark="Popcorn Hill"), True),
        ("Hillsboro/Saddle", dmr("K7A", "Forest Grove", landmark="South Saddle Mtn"), True),
        ("Bordmn/GolG", dmr("K7A", "Boardman", at=SPOKANE), True),
        ("Portland/MtScott", dmr("K7A", "Seattle"), False),
        ("BM Port Townsend", dmr("K7A", "Portland", at=SPOKANE), False),
        ("Krell Hill", dmr("K7A", "Seattle", landmark="Capitol Hill"), False),
        # by the city's location, when no word matches
        ("Kelso/Columbia", dmr("K7A", "Longview", at=(46.14, -122.94)), True),
        ("Kelso/Columbia", dmr("K7A", "Seattle"), False),
        ("Sea W Tiger2 V", dmr("K7A", "Issaquah", landmark="West Tiger Mountain 2"), True),
        ("Portland/PPMC", dmr("K7A", "Pine Hollow"), False),
        ("Pine Hollow", dmr("K7A", "Portland", at=SPOKANE, landmark="Providence"), False),
        # by the landmark's initials, the code in the notes, or the callsign
        ("Tri-Citi/JOJ UHF", dmr("K7A", "Kennewick", landmark="Jump Off Joe"), True),
        ("Palouse/Kamiak", dmr("K7A", "Pullman", at=SPOKANE, Notes="PNWDigital PAV"), True),
        ("Somewhere K7A", dmr("K7A", "Seattle"), True),
        # frequencies or mode differ
        ("Seattle", dmr("K7A", freq="440.2000"), False),
        ("Seattle", dmr("K7A", **{"Input Freq": "435.1000"}), False),
    ],
)
def test_is_known(description, repeater, same):
    known = [rbd.KnownRepeater("DMR", 440.1, 445.1, description, "PAV")]
    cities = {"Kelso": (46.147, -122.908), "Seattle": SEATTLE}
    assert rbd.is_known(repeater, "DMR", known, cities) is same
    assert not rbd.is_known(repeater, "YSF", known, cities)


@pytest.mark.parametrize(
    "notes, talkgroups",
    [
        ("TS2 TG 31531", [(2, 31531, "")]),
        (
            "On a hill. DMR Static TG in TS1 Emcom US 9911, Olympic 31531 TG in TS2 Washington 3153",
            [(1, 9911, "Emcom US"), (1, 31531, "Olympic"), (2, 3153, "Washington")],
        ),
        ("Primary Talkgroup: Washington 1", []),
        ("TS1 is linked since 2019", []),
        ("TG in TS1 see 443.100", []),
        ("", []),
        (None, []),
    ],
)
def test_talkgroups_from_notes(notes, talkgroups):
    assert rbd.talkgroups_from_notes(notes) == talkgroups


def test_talkgroups_agree_with_other_contacts(build):
    notes = "TG in TS2 WA 3153, Local 9, New One 1234"
    repeaters = [
        dmr("AAA", freq="440.2000", Notes=notes),
        # names another number "New One", so it's a conflict too
        dmr("BBB", freq="440.3000", Notes="TG in TS1 New One 777, Other 888"),
    ]
    cp = build(repeaters, FILES)._codeplug
    talkgroups = {
        ch.name.split()[0]: [(tg.name, tg.dmrid, tg.timeslot.value) for tg in ch.static_talkgroups]
        for ch in cp.channels
    }
    # 3153 keeps its name, and "Local" stays 3181
    assert talkgroups["AAA"] == [("New One", 1234, 2), ("Washington 1", 3153, 2)]
    assert talkgroups["BBB"] == [("Other", 888, 1)]


def fm(call, miles, freq):
    return rpt(call, at=(SEATTLE[0] + miles / 69, SEATTLE[1]), freq=freq, FM_Analog="Yes")


def test_channels_are_in_order_of_distance(build):
    repeaters = [
        fm("FAR", 20, "440.2000"),
        fm("NEAR", 2, "440.3000"),
        # not loaded, so it doesn't count
        dict(fm("NOTONE", 1, "440.8000"), PL="Restricted"),
        fm("LEAD", 25, "440.4000"),
        dmr("MID", at=(SEATTLE[0] + 10 / 69, SEATTLE[1]), freq="440.5000"),
        dmr("FIRST", freq="440.6000"),
        dmr("LAST", at=(SEATTLE[0] + 28 / 69, SEATTLE[1]), freq="440.7000"),
    ]
    repeaters[3]["Wide Area"] = "Yes"
    repeaters[1]["System Fusion"] = "Yes"
    (zone,) = build(repeaters, extra=",Lead", value=",1")._codeplug.zones
    assert [ch.name for ch in zone.unique_channels] == [
        "LEAD Seattle",
        "FIRST DMR Seattle",
        "NEAR Seattle",
        "NEAR YSF Seattle",
        "MID DMR Seattle",
        "FAR Seattle",
        "LAST DMR Seattle",
    ]


def test_dmrconfig_drops_channels_without_talkgroups_first():
    unknown = DigitalChannel(name="NOTG", frequency=440.5, unknown_talkgroups=True)
    channels = [unknown] + [
        AnalogChannel(name="FM{}".format(ix), frequency=440 + ix / 1000) for ix in range(4000)
    ]
    cp = Codeplug(channels=channels, zones=[Zone("All", channels, channels)])
    table = Dmrconfig_Codeplug.from_codeplug(cp).table
    limit = table.radio.value.nchan
    assert limit <= 4000
    filtered = CodeplugIndexLookup(codeplug=cp, radio=table.radio)._channels_filtered
    assert [ch.name for ch in filtered[:limit]] == ["FM{}".format(ix) for ix in range(limit)]
    assert filtered[-1] is unknown


@pytest.mark.parametrize(
    "callsign, freq, same",
    [("N3EG", "444.7125", True), ("N3EG", "441.7000", False), ("K7A", "444.7125", False)],
)
def test_same_repeater_with_another_place_name(callsign, freq, same):
    known = [rbd.KnownRepeater("DMR", 444.7125, 449.7125, "Kelso/Columbia", "KEC")]
    assert rbd.is_known(dmr(callsign, "Longview", freq=freq), "DMR", known, {}) is same
