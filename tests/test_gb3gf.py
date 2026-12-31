import csv

import pytest

from dzcb import gb3gf, k7abd
from dzcb.model import AnalogChannel, Codeplug, Zone


def test_opengd77_tg_list_over_the_limit(tmp_path, caplog):
    """
    A repeater with more than 32 talkgroups, none of them on the list of
    talkgroups to give up first, loses the ones at the end.
    """
    names = ["TG {:02}x".format(n) for n in range(40)]
    talkgroups = k7abd.Talkgroups_map_from_csv(
        "{},{}".format(name, 1000 + ix) for ix, name in enumerate(names)
    )
    (repeater,) = k7abd.DigitalRepeaters_from_k7abd_csv(
        [
            "Zone Name,Comment,Power,RX Freq,TX Freq,Color Code," + ",".join(names),
            "Big Repeater;BIG,,High,442.0,447.0,1," + ",".join(["1"] * len(names)),
        ],
        talkgroups,
    )
    cp = k7abd.Codeplug_from_zone_dicts({"Big": [repeater]})
    gb3gf.Codeplug_to_gb3gf_opengd77_csv(cp, tmp_path)
    with (tmp_path / "TG_Lists.csv").open(newline="") as f:
        (tg_list,) = csv.DictReader(f, delimiter=";")
    members = [v for k, v in tg_list.items() if k.startswith("Contact ") and v]
    assert members == ["{} 1".format(name) for name in names[:32]]
    assert "leaving out: TG 32x" in caplog.text


@pytest.mark.parametrize(
    "talkgroups_csv, contacts",
    (
        pytest.param(
            ["Worldwide,91", "Worldwide 2,3161"],
            {"Worldwide 2": ("91", "2"), "Worldwide 2 0": ("3161", "2")},
            id="same-name-with-timeslot",
        ),
        # the "-2" is removed from TAC names, so this is one talkgroup on both timeslots
        pytest.param(
            ["TAC 310,310", "TAC 310-2,310"],
            {"TAC 310 1": ("310", "1"), "TAC 310 2": ("310", "2")},
            id="both-timeslots",
        ),
    ),
)
def test_opengd77_unique_contact_names(tmp_path, talkgroups_csv, contacts):
    """
    regression test for #121

    The files refer to a contact by name, so each talkgroup needs its own.
    """
    names = [row.partition(",")[0] for row in talkgroups_csv]
    timeslots = [timeslot for _, timeslot in contacts.values()]
    (repeater,) = k7abd.DigitalRepeaters_from_k7abd_csv(
        [
            "Zone Name,Comment,Power,RX Freq,TX Freq,Color Code," + ",".join(names),
            "Rep;REP,,High,442.0,447.0,1," + ",".join(timeslots),
        ],
        k7abd.Talkgroups_map_from_csv(talkgroups_csv),
    )
    cp = k7abd.Codeplug_from_zone_dicts({"Rep": [repeater]})
    gb3gf.Codeplug_to_gb3gf_opengd77_csv(cp.expand_static_talkgroups(), tmp_path)

    def read(filename):
        with (tmp_path / filename).open(newline="") as f:
            return list(csv.DictReader(f, delimiter=";"))

    assert [
        (r["Contact Name"], (r["ID"], r["TS Override"])) for r in read("Contacts.csv")
    ] == list(contacts.items())
    (tg_list,) = read("TG_Lists.csv")
    members = [v for k, v in tg_list.items() if k.startswith("Contact ") and v]
    assert members == list(contacts)
    assert [r["Contact"] for r in read("Channels.csv")] == list(contacts)


def written_zones(tmp_path, zones):
    """(name, channel names) for each row of Zones.csv"""
    channels = max((zone.channels_a for zone in zones), key=len)
    cp = Codeplug(channels=channels, zones=zones)
    gb3gf.Codeplug_to_gb3gf_opengd77_csv(cp, tmp_path)
    with (tmp_path / "Zones.csv").open(newline="") as f:
        header, *rows = csv.reader(f, delimiter=";")
    assert len(header) == 81
    assert all(len(row) == len(header) for row in rows)
    return [(row[0], [name for name in row[1:] if name]) for row in rows]


def fm_channels(count):
    return [
        AnalogChannel("CH {}".format(n), 146 + n / 200, offset=0) for n in range(count)
    ]


@pytest.mark.parametrize(
    "count, sizes",
    (
        (80, {"Big": 80}),
        (81, {"Big": 80, "Big-2": 1}),
        (160, {"Big": 80, "Big-2": 80}),
        (161, {"Big": 80, "Big-2": 80, "Big-3": 1}),
        (330, {"Big": 80, "Big-2": 80, "Big-3": 80, "Big-4": 80, "Big-5": 10}),
    ),
)
def test_opengd77_full_zone_overflows_into_the_next(tmp_path, caplog, count, sizes):
    """regression test for #123"""
    caplog.set_level("INFO")
    channels = fm_channels(count)
    zones = [Zone("Big", channels), Zone("Simplex", channels[:1])]
    *big, simplex = written_zones(tmp_path, zones)
    assert [(name, len(names)) for name, names in big] == list(sizes.items())
    assert [n for _, names in big for n in names] == [ch.name for ch in channels]
    assert simplex == ("Simplex", ["CH 0"])
    assert caplog.text.count("continuing in") == len(sizes) - 1
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


def test_opengd77_overflow_zone_names_are_short_and_unique(tmp_path):
    channels = fm_channels(161)
    zones = [
        Zone("Seattle WA UHF 45mi", channels[:81]),
        Zone("Seattle WA UHF 60mi", channels[:81]),
        Zone("PNW", channels),
        Zone("PNW-2", channels[:1]),
    ]
    assert [name for name, _ in written_zones(tmp_path, zones)] == [
        "Seattle WA UHF 45mi",
        "Seattle WA UHF-2",
        "Seattle WA UHF 60mi",
        "Seattle WA UHF-3",
        "PNW",
        "PNW-3",
        "PNW-4",
        "PNW-2",
    ]
