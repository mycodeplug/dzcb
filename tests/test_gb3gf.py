import csv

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
