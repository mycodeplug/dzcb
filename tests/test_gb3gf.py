import csv

import pytest

from dzcb import gb3gf, k7abd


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


def test_opengd77_zone_over_the_limit(tmp_path, caplog):
    """
    regression test for #123

    A zone holds 80 channels, the ones left out are named in a warning.
    """
    names = ["CH {:02}".format(n) for n in range(82)]
    zone = k7abd.Analog_from_csv(
        [
            "Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,"
            "CTCSS Decode,CTCSS Encode,TX Prohibit"
        ]
        + ["Big,{},25K,High,146.52,146.52,Off,Off,Off".format(name) for name in names]
    )
    cp = k7abd.Codeplug_from_zone_dicts(zone)
    with caplog.at_level("WARNING"):
        gb3gf.Codeplug_to_gb3gf_opengd77_csv(cp, tmp_path)
    with (tmp_path / "Zones.csv").open(newline="") as f:
        zones = {row.pop("Zone Name"): row for row in csv.DictReader(f, delimiter=";")}
    assert list(zones["Big"].values()) == names[:80]
    assert "leaving out: CH 80, CH 81" in caplog.text
