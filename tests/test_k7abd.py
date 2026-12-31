import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from dzcb import farnsworth, k7abd
from dzcb.model import (
    AdmitCriteria,
    AnalogChannel,
    Contact,
    ContactType,
    Ordering,
    Power,
    Timeslot,
)


def codeplug_from_relative_dir(dname):
    input_dir = Path(os.path.dirname(__file__)) / dname
    return k7abd.Codeplug_from_k7abd(input_dir)


def test_multiple_repeaters_one_talkgroups():
    """
    a Digital-Repeaters__ZoneName.csv files does NOT require a Talkgroups__ZoneName.csv
    file, as long as all of the talkgroups are defined in at least one
    existing Talkgroups.csv
    """

    cp = codeplug_from_relative_dir("multiple-repeaters-one-talkgroups")
    assert len(cp.zones) == 2
    assert len(cp.contacts) == 6
    assert len(cp.channels) == 2

    expanded_cp = cp.expand_static_talkgroups()
    assert len(expanded_cp.zones) == 2
    assert len(expanded_cp.contacts) == 6
    assert len(expanded_cp.channels) == 6

    expect_channels = [
        ("Simplex 99 2 BAR", "Simplex 99", Timeslot.TWO),
        ("TG 2 BAR", "TG 2", Timeslot.TWO),
        ("TG 9 2 BAR", "TG 9", Timeslot.TWO),
        ("Simplex 99 1 FOO", "Simplex 99", Timeslot.ONE),
        ("TG 2 1 FOO", "TG 2", Timeslot.ONE),
        ("TG 9 1 FOO", "TG 9", Timeslot.ONE),
    ]

    print("EXPECT CHANNELS:\n{}".format("\n".join(str(ch) for ch in expect_channels)))
    print(
        "ACTUAL CHANNELS:\n{}".format("\n".join(str(ch) for ch in expanded_cp.channels))
    )

    for ch, exp_ch in zip(expanded_cp.channels, expect_channels):
        assert ch.name == exp_ch[0]
        assert ch.talkgroup.name == exp_ch[1]
        assert ch.talkgroup.timeslot == exp_ch[2]


def test_digital_repeaters_missing_talkgroup():
    """
    Unknown talkgroup names in Digital-Repeaters__ZoneName.csv
    will be ignored in the generated codeplug.
    """

    cp = codeplug_from_relative_dir("digital-repeaters-missing-talkgroup")
    assert len(cp.zones) == 1
    assert len(cp.contacts) == 1
    assert len(cp.channels) == 1

    assert cp.channels[0].name == "Foo"
    stg0 = cp.channels[0].static_talkgroups[0]
    assert stg0.name == "TG 2"
    assert stg0.dmrid == 2
    assert stg0.timeslot == Timeslot.ONE


def test_digital_channels_missing_talkgroup():
    """
    Unknown talkgroup names in Digital-Others__ZoneName.csv
    will be ignored in the generated codeplug.
    """

    cp = codeplug_from_relative_dir("digital-channels-missing-talkgroup")
    assert len(cp.zones) == 1
    assert len(cp.contacts) == 1
    assert len(cp.channels) == 1

    assert cp.channels[0].name == "Bar TG 2"
    ch0tg = cp.channels[0].talkgroup
    assert ch0tg.name == "TG 2"
    assert ch0tg.dmrid == 2
    assert ch0tg.timeslot == Timeslot.ONE


@pytest.fixture(params=[True, False])
def require_valid_tone(request, monkeypatch):
    import dzcb.tone

    monkeypatch.setattr(dzcb.tone, "REQUIRE_VALID_TONE", request.param)
    return request.param


def test_analog_weird_values(require_valid_tone):
    """
    test validation of fields in the csv file
    """

    cp = codeplug_from_relative_dir("analog-weird-values").filter()

    assert len(cp.zones) == 6 if require_valid_tone else 9
    assert len(cp.channels) == 6 if require_valid_tone else 9

    for ch in cp.channels:
        if ch.name in ("off", "blank"):
            assert ch.tone_decode is None
            assert ch.tone_encode is None
        elif ch.name == "lowerd023":
            assert ch.tone_decode == "D023"
            assert ch.tone_encode == "D023"
        elif ch.name == "sixty-seven":
            assert ch.tone_decode == "67.0"
            assert ch.tone_encode == "67.0"
        elif ch.name == "sixty-seven-decimal":
            assert ch.tone_decode == "67.0"
            assert ch.tone_encode == "67.0"
        elif ch.name == "split-tone":
            assert ch.tone_decode == "74.4"
            assert ch.tone_encode == "254.1"
        if require_valid_tone:
            assert ch.name != "restricted-in"
            assert ch.name != "restricted-out"
            assert ch.name != "sixty-nine"
        else:
            if ch.name == "restricted-in":
                assert ch.tone_decode == "restricted"
                assert ch.tone_encode is None
            elif ch.name == "restricted-out":
                assert ch.tone_decode is None
                assert ch.tone_encode == "restricted"
            elif ch.name == "sixty-nine":
                assert ch.tone_decode == "69.0"
                assert ch.tone_encode == "69.0"


def test_digital_repeaters_private_contacts():
    """
    Private contacts in Digital-Repeaters__ZoneName.csv
    """

    cp = codeplug_from_relative_dir("talkgroups-private")
    assert len(cp.zones) == 1
    assert len(cp.contacts) == 4
    assert len(cp.channels) == 1

    assert cp.channels[0].name == "Foo"
    assert [
        (st.name, st.dmrid, st.timeslot, st.kind)
        for st in cp.channels[0].static_talkgroups
    ] == [
        ("BM Parrot", 9990, Timeslot.ONE, ContactType.PRIVATE),
        ("Disconnect", 4000, Timeslot.ONE, ContactType.PRIVATE),
        ("Parrot", 9998, Timeslot.ONE, ContactType.GROUP),
        ("Private Parrot", 9998, Timeslot.ONE, ContactType.PRIVATE),
    ]


def test_digital_repeaters_same_tg_different_ts():
    """
    A talkgroup may be carried on either timeslot.
    """

    cp = codeplug_from_relative_dir("digital-repeaters-same-tg-different-ts")
    assert len(cp.zones) == 2
    assert len(cp.contacts) == 2
    assert len(cp.channels) == 3

    expanded_cp = cp.expand_static_talkgroups()
    assert len(expanded_cp.zones) == 3
    assert len(expanded_cp.contacts) == 2
    assert len(expanded_cp.channels) == 3

    expect_channels = [
        ("PNW Rgnl 2 DHS", "PNW Rgnl", Timeslot.TWO),
        ("PNW Rgnl 2 1 MMB", "PNW Rgnl 2", Timeslot.ONE),
        ("PNW Rgnl 2 MOF", "PNW Rgnl 2", Timeslot.TWO),
    ]

    print("EXPECT CHANNELS:\n{}".format("\n".join(str(ch) for ch in expect_channels)))
    print(
        "ACTUAL CHANNELS:\n{}".format("\n".join(str(ch) for ch in expanded_cp.channels))
    )

    for ch, exp_ch in zip(expanded_cp.channels, expect_channels):
        assert ch.name == exp_ch[0]
        assert ch.talkgroup.name == exp_ch[1]
        assert ch.talkgroup.timeslot == exp_ch[2]

    # farnsworth output collapses talkgroups by ID, so only 1 FW contact should be generated
    # for the 2 contacts in the codeplug
    fw_cp = json.loads(farnsworth.Codeplug_to_json(expanded_cp))
    assert len(fw_cp["Contacts"]) == 1
    tg_name = fw_cp["Contacts"][0]["Name"]
    assert len(fw_cp["Channels"]) == 3
    for channel in fw_cp["Channels"]:
        assert channel["ContactName"] == tg_name

    assert len(fw_cp["GroupLists"]) == 3
    for grouplist in fw_cp["GroupLists"]:
        assert grouplist["Contact"] == [tg_name]


def test_analog_tx_prohibit_sets_rx_only():
    csv_lines = [
        "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode,TX Prohibit",
        "RX,GMRS-01,25K,High,462.5625,462.5625,Off,Off,On",
        "RX,Ham,25K,High,146.52,146.52,Off,Off,Off",
        "RX,NoColumn,25K,High,146.54,146.54,Off,Off,",
    ]
    zones = k7abd.Analog_from_csv(csv_lines)
    assert [(ch.name, ch.rx_only) for ch in zones["RX"]] == [
        ("GMRS-01", True),
        ("Ham", False),
        ("NoColumn", False),
    ]


@pytest.mark.parametrize("power", ("Mid", "mid", "Medium"))
def test_medium_power_spellings(power):
    analog = k7abd.Analog_from_csv(
        [
            "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode,TX Prohibit",
            f"Z,One,25K,{power},146.52,146.52,Off,Off,Off",
        ]
    )
    digital = k7abd.DigitalChannels_from_k7abd_csv(
        [
            "Zone,Channel Name,Power,RX Freq,TX Freq,Color Code,Talk Group,TimeSlot,Call Type",
            f"Z,One,{power},444.1,449.1,1,TG,1,Group Call",
        ],
        {"TG": Contact("TG", 3100)},
    )
    assert [ch.power for ch in analog["Z"]] == [Power.MED]
    assert [ch.power for ch in digital["Z"]] == [Power.MED]


def test_digital_channels_tx_permit():
    """
    Verify that the "TX Permit" column will be parsed correctly in
    Digital-Others__*.csv.
    """

    cp = codeplug_from_relative_dir("digital-channels-tx-permit")
    assert len(cp.zones) == 1
    assert len(cp.contacts) == 1
    assert len(cp.channels) == 4

    assert cp.channels[0].name == "Always"
    assert cp.channels[0].admit_criteria == AdmitCriteria.ALWAYS

    assert cp.channels[1].name == "ChannelFree"
    assert cp.channels[1].admit_criteria == AdmitCriteria.CHANNEL_FREE

    assert cp.channels[2].name == "SameColor"
    assert cp.channels[2].admit_criteria == AdmitCriteria.SAME_COLOR

    assert cp.channels[3].name == "DifferentColor"
    assert cp.channels[3].admit_criteria == AdmitCriteria.DIFFERENT_COLOR


def _mixed_zone_dir(tmp_path):
    (tmp_path / "Analog__Hwy.csv").write_text(
        "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode\n"
        "Hwy,FM One,25K,High,146.9400,146.3400,Off,103.5\n"
    )
    (tmp_path / "Talkgroups__Hwy.csv").write_text("Hwy TG,3100\n")
    (tmp_path / "Digital-Others__Hwy.csv").write_text(
        "Zone,Channel Name,Power,RX Freq,TX Freq,Color Code,Talk Group,TimeSlot,Call Type,TX Permit\n"
        "Hwy,DMR One,High,444.1000,449.1000,1,Hwy TG,1,Group Call,Same Color Code\n"
    )
    return tmp_path


def test_same_name_zones_numbered_by_default(tmp_path):
    cp = k7abd.Codeplug_from_k7abd(_mixed_zone_dir(tmp_path))
    assert sorted(z.name for z in cp.zones) == ["Hwy", "Hwy 0"]


def test_merge_zones_combines_analog_then_digital(tmp_path):
    cp = k7abd.Codeplug_from_k7abd(_mixed_zone_dir(tmp_path), merge_zones=True)
    (zone,) = cp.zones
    assert zone.name == "Hwy"
    assert [ch.name for ch in zone.unique_channels] == ["FM One", "DMR One"]


@pytest.mark.parametrize(
    "header,cell,expected",
    (
        ("", "", AdmitCriteria.SAME_COLOR),
        (",TX Permit", ",", AdmitCriteria.SAME_COLOR),
        (",TX Permit", ",always ", AdmitCriteria.ALWAYS),
        (",TX Permit", ",Sometimes", AdmitCriteria.SAME_COLOR),
    ),
    ids=("no column", "blank", "case and spaces", "unknown"),
)
def test_digital_channels_tx_permit_lenient(header, cell, expected, caplog):
    csv_lines = [
        "Zone,Channel Name,Power,RX Freq,TX Freq,Color Code,Talk Group,TimeSlot,Call Type"
        + header,
        "Z,One,High,444.1,449.1,1,TG,1,Group Call" + cell,
    ]
    zones = k7abd.DigitalChannels_from_k7abd_csv(csv_lines, {"TG": Contact("TG", 3100)})
    assert [ch.admit_criteria for ch in zones["Z"]] == [expected]
    assert ("Sometimes" in caplog.text) == ("Sometimes" in cell)


def test_merge_zones_adds_shared_channel_once(tmp_path):
    header = "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode\n"
    one = "Hwy,FM One,25K,High,146.9400,146.3400,Off,103.5\n"
    # same RF settings as FM One, but another repeater
    twin = "Hwy,FM Twin,25K,High,146.9400,146.3400,Off,103.5\n"
    (tmp_path / "Analog__A.csv").write_text(header + one)
    (tmp_path / "Analog__B.csv").write_text(header + one + twin)
    (zone,) = k7abd.Codeplug_from_k7abd(tmp_path, merge_zones=True).zones
    assert [ch.name for ch in zone.channels_a] == ["FM One", "FM Twin"]


def test_channel_in_two_zones_is_not_replaced_by_same_rf_twin():
    def channel(name):
        return AnalogChannel(name=name, frequency=147.38, offset=0.6, tone_decode="100.0")

    cp = k7abd.Codeplug_from_zone_dicts(
        {
            "Near": [channel("Portland")],
            "Wide": [channel("Portland")],
            "East": [channel("Spokane")],
        }
    )

    def members(codeplug):
        return {z.name: [ch.name for ch in z.channels_a] for z in codeplug.zones}

    assert members(cp.filter()) == {
        "Near": ["Portland"],
        "Wide": ["Portland"],
        "East": ["Spokane"],
    }
    # excluding a channel drops it from every zone that had it
    assert members(cp.filter(exclude=Ordering(channels=["Portland"]))) == {
        "East": ["Spokane"]
    }


def test_contact_order_is_the_same_every_run():
    """a set's order depends on the hash seed, so build in separate processes"""
    script = """
from dzcb.k7abd import Codeplug_from_zone_dicts
from dzcb.model import DigitalChannel, Talkgroup

tgs = [
    Talkgroup("TG{}".format(n), n, timeslot=ts) for n in range(1, 9) for ts in (2, 1)
]
channel = DigitalChannel("Hill", 440.0, static_talkgroups=tgs)
cp = Codeplug_from_zone_dicts({"Zone": [channel]})
print([(ct.name, ct.timeslot.value) for ct in cp.contacts])
"""
    outputs = {
        subprocess.run(
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": str(seed)},
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
        for seed in range(1, 5)
    }
    expected = [("TG{}".format(n), ts) for n in range(1, 9) for ts in (1, 2)]
    assert [out.decode().strip() for out in outputs] == [str(expected)]


@pytest.mark.parametrize(
    "rx, tx, expected_tx",
    [
        ("442.125", "447.175", 447.175),  # 5.05 MHz split
        ("147.435", "146.400", 146.4),  # 1.035 MHz split
        ("147.000", "146.400", 146.4),
        ("146.520", "146.520", 146.52),
    ],
)
def test_odd_repeater_splits_keep_their_transmit_frequency(rx, tx, expected_tx):
    analog = k7abd.Analog_from_csv(
        [
            "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode,TX Prohibit",
            "Z,Odd,25K,High,{},{},Off,Off,Off".format(rx, tx),
        ]
    )
    assert analog["Z"][0].transmit_frequency == expected_tx

    talkgroups = k7abd.Talkgroups_map_from_csv(["TG,99"])
    others = k7abd.DigitalChannels_from_k7abd_csv(
        [
            "Zone,Channel Name,Power,RX Freq,TX Freq,Color Code,Talk Group,TimeSlot,Call Type,TX Permit",
            "Z,Odd,High,{},{},1,TG,1,Group Call,Always".format(rx, tx),
        ],
        talkgroups,
    )
    assert others["Z"][0].transmit_frequency == expected_tx

    (repeater,) = k7abd.DigitalRepeaters_from_k7abd_csv(
        [
            "Zone Name,Comment,Power,RX Freq,TX Freq,Color Code,TG",
            "Rep;REP,,High,{},{},1,1".format(rx, tx),
        ],
        talkgroups,
    )
    assert repeater.transmit_frequency == expected_tx


def test_repeaters_without_a_code_get_their_own_grouplist_name():
    """
    The group list is named after the repeater's code, or the start of its
    name. Outputs refer to group lists by name, so the names can't collide.
    """
    talkgroups = k7abd.Talkgroups_map_from_csv(["North TG,1", "", "South TG,2"])
    repeaters = tuple(
        k7abd.DigitalRepeaters_from_k7abd_csv(
            [
                "Zone Name,Comment,Power,RX Freq,TX Freq,Color Code,North TG,South TG",
                "Seattle North,,High,442.0,447.0,1,1,-",
                "Seattle South,,High,443.0,448.0,1,-,1",
                "Seattle South East,,High,444.0,449.0,1,-,1",
            ],
            talkgroups,
        )
    )
    cp = k7abd.Codeplug_from_zone_dicts({"Seattle": repeaters})
    assert [
        (ch.name, ch.grouplist_name(cp), [tg.name for tg in cp.lookup(ch.grouplist).contacts])
        for ch in cp.channels
    ] == [
        ("Seattle North", "Seatt TGS", ["North TG"]),
        ("Seattle South", "Seatt TGS 0", ["South TG"]),
        # the same talkgroups as Seattle South, so the same name is fine
        ("Seattle South East", "Seatt TGS 0", ["South TG"]),
    ]


def test_digital_others_zone_name_header():
    """Digital-Others accepts "Zone Name", like Digital-Repeaters, or "Zone"."""
    talkgroups = k7abd.Talkgroups_map_from_csv(["TG,99"])
    for header in ("Zone", "Zone Name"):
        zones = k7abd.DigitalChannels_from_k7abd_csv(
            [
                header + ",Channel Name,Power,RX Freq,TX Freq,Color Code,Talk Group,TimeSlot",
                "Hotspot,HS,Low,433.45,433.45,1,TG,2",
            ],
            talkgroups,
        )
        assert [ch.name for ch in zones["Hotspot"]] == ["HS"]
