import pytest

import dzcb.brandmeister
import dzcb.model


@pytest.mark.parametrize(
    "dmrid,expected",
    (
        (3153, ("WA", "United States")),
        (31531, ("WA", "United States")),
        (3141, ("OR", "United States")),
        (3100, ("", "United States")),
        (3027, ("", "Canada")),
        (91, ("", "")),
        (312488, ("", "United States")),
        (9998, ("", "")),
    ),
)
def test_decode_location(dmrid, expected):
    assert dzcb.brandmeister.decode_location(dmrid) == expected


def test_talkgroup_metadata_remarks():
    meta = dzcb.brandmeister.TalkgroupMetadata(
        names={3153: "Washington - 10 Minute Limit", 3100: "USA Bridge"}
    )
    wa = dzcb.model.Talkgroup("Washington 1", 3153, dzcb.model.ContactType.GROUP, timeslot=1)
    assert meta(wa) == {
        "State": "WA",
        "Country": "United States",
        "Remarks": "BM: Washington - 10 Minute Limit",
    }
    same = dzcb.model.Talkgroup("USA Bridge", 3100, dzcb.model.ContactType.GROUP, timeslot=1)
    assert meta(same)["Remarks"] == ""
    unknown = dzcb.model.Talkgroup("Local 1", 3181, dzcb.model.ContactType.GROUP, timeslot=1)
    assert meta(unknown)["Remarks"] == ""


@pytest.mark.parametrize(
    "name,bm_name,expected",
    (
        ("WA 1", "Washington - 10 Minute Limit", True),
        ("OR Central 2", "Central Oregon", True),
        ("PNW Rgnl 2", "PNWR", True),
        ("Local 1", "POTA", False),
        ("Metro 2", "DVSwitch", False),
        ("Puget Sound", "Washington TAC", False),
        # from review: abbreviations and generic words must not cause matches
        ("WA 1", "Walla Walla", False),
        ("CA 1", "Cascades", False),
        ("Local 1", "Local Bellevue", False),
        ("Local 9", "Local", False),
        ("OR 1", "Oregon Statewide", True),
        ("BC 1", "British Columbia", True),
        ("TAC 311", "TAC 311 USA NO NETS!!!", True),
        ("Net 2", "Net Talkgroup 2", True),
        ("TAC 310", "TAC 312", False),
    ),
)
def test_same_talkgroup(name, bm_name, expected):
    assert dzcb.brandmeister.same_talkgroup(name, bm_name) is expected


def test_collision_left_blank():
    meta = dzcb.brandmeister.TalkgroupMetadata(names={3181: "POTA"})
    local = dzcb.model.Talkgroup("Local 1", 3181, dzcb.model.ContactType.GROUP, timeslot=1)
    assert meta(local) == {"State": "", "Country": "", "Remarks": ""}


def test_offline_lookup_returns_empty(monkeypatch, tmp_path):
    import requests

    def fail(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(dzcb.brandmeister.requests, "get", fail)
    assert dzcb.brandmeister.cached_talkgroup_names(cache_dir=tmp_path) == {}
