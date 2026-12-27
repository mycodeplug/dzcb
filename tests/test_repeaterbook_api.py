"""
RepeaterBook authenticated export API, state_id and exclusive proximity zones.
"""
import json
import logging
import os
import time
from types import SimpleNamespace

import pytest

from dzcb import k7abd
from dzcb import repeaterbook
from dzcb.recipe import CodeplugRecipe


def rpt(callsign, lat, lon, freq="146.94000", analog="Yes", field="FM Analog"):
    return {
        "Callsign": callsign,
        "Nearest City": "City",
        "Landmark": "",
        "Frequency": freq,
        "Input Freq": "146.34000",
        "PL": "103.5",
        "TSQ": "",
        "Lat": str(lat),
        "Long": str(lon),
        "Use": "OPEN",
        "Operational Status": "On-air",
        field: analog,
    }


@pytest.mark.parametrize(
    "state,expected",
    (("Washington", "53"), ("oregon", "41"), ("Idaho", "16"), ("53", "53"), ("6", "06"), ("WA", "53"), ("or", "41")),
)
def test_state_id(state, expected):
    assert repeaterbook.state_id(state) == expected


def test_state_id_unknown():
    with pytest.raises(ValueError):
        repeaterbook.state_id("Atlantis")


@pytest.mark.parametrize("province", ["BC", "British Columbia", "ontario"])
def test_state_id_province_explains(province):
    with pytest.raises(ValueError, match="Canadian province"):
        repeaterbook.state_id(province)


@pytest.fixture
def approved(monkeypatch):
    """Act as if RepeaterBook had approved the dzcb application."""
    monkeypatch.setattr(repeaterbook, "REPEATERBOOK_API_APPROVED", True)


def test_request_headers(monkeypatch, approved):
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, "rbuapp_abc")
    # the User-Agent belongs to the application, so users can't change it
    monkeypatch.setenv("DZCB_REPEATERBOOK_UA", "other/1.0")
    assert repeaterbook.request_headers() == {
        "X-RB-App-Token": "rbuapp_abc",
        "User-Agent": "dzcb/1.0 (https://github.com/mycodeplug/dzcb, kf7hvm@0x26.net)",
    }


def test_request_headers_missing_token(monkeypatch, approved):
    monkeypatch.delenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, raising=False)
    with pytest.raises(repeaterbook.RepeaterbookAuthMissing, match="is not set"):
        repeaterbook.request_headers()


class FakeResponse:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        self.text = json.dumps(body)

    def json(self):
        return self._body


def test_fetch_json_sends_token_without_redirects(monkeypatch):
    calls = []

    def fake_get(url, headers, allow_redirects, timeout):
        calls.append((url, headers, allow_redirects))
        return FakeResponse(200, {"count": 0, "results": []})

    monkeypatch.setattr(repeaterbook, "REPEATERBOOK_API_DELAY", 0)
    monkeypatch.setattr(repeaterbook.requests, "get", fake_get)
    headers = {"X-RB-App-Token": "t", "User-Agent": "ua"}
    assert repeaterbook.fetch_json("https://x/export.php?state_id=53", headers) == {
        "count": 0,
        "results": [],
    }
    assert calls == [("https://x/export.php?state_id=53", headers, False)]


@pytest.mark.parametrize(
    "response,message",
    (
        (FakeResponse(401, {"error": "auth_invalid"}), "auth_invalid"),
        (FakeResponse(302, {}, {"Location": "https://elsewhere"}), "redirected"),
        (FakeResponse(200, {"error": "ua_mismatch"}), "no results"),
    ),
)
def test_fetch_json_errors(monkeypatch, response, message):
    monkeypatch.setattr(repeaterbook, "REPEATERBOOK_API_DELAY", 0)
    monkeypatch.setattr(repeaterbook.requests, "get", lambda *a, **kw: response)
    with pytest.raises(repeaterbook.RepeaterbookError, match=message):
        repeaterbook.fetch_json("https://x", {})


def test_zones_skipped_without_token(monkeypatch, tmp_path, approved):
    monkeypatch.delenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, raising=False)
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)",
        "Here,47.6,-122.3,25,miles,2m",
    ]
    assert repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"]) == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("field", ("FM Analog", "Analog Capable"))
def test_analog_criteria_matches_either_field(field):
    assert repeaterbook.matches_criteria(rpt("A", 47.6, -122.3, field=field), {"Analog": "Yes"})
    assert not repeaterbook.matches_criteria(
        rpt("D", 47.6, -122.3, analog="No", field=field), {"Analog": "Yes"}
    )
    # an empty criteria column matches anything
    assert repeaterbook.matches_criteria(rpt("D", 47.6, -122.3, analog="No"), {"Analog": ""})


def test_exclusive_zones_do_not_overlap(monkeypatch, tmp_path):
    repeaters = [
        rpt("SEA", 47.61, -122.33),  # Seattle
        rpt("BEL", 47.61, -122.20),  # Bellevue, ~6 mi from Seattle
        rpt("TAC", 47.25, -122.44),  # Tacoma
        rpt("FED", 47.32, -122.31),  # Federal Way, between the two centers, nearer Tacoma
        rpt("DMR", 47.60, -122.32, analog="No"),
        rpt("NEW", 47.60, -122.31, field="Analog Capable"),
    ]
    monkeypatch.setattr(repeaterbook, "iter_cached_repeaters", lambda states: iter(repeaters))
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Analog,Exclusive",
        "Seattle,47.61,-122.33,40,miles,2m,Yes,Yes",
        "Tacoma,47.25,-122.44,40,miles,2m,Yes,Yes",
        "Overlap,47.61,-122.33,40,miles,2m,,",
    ]
    assert repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"]) == 3
    seattle = read_zone(tmp_path / "Analog__Seattle.csv")
    tacoma = read_zone(tmp_path / "Analog__Tacoma.csv")
    overlap = read_zone(tmp_path / "Analog__Overlap.csv")
    assert set(seattle) == {"SEA", "BEL", "NEW"}
    assert set(tacoma) == {"TAC", "FED"}
    # non-exclusive zones still include every FM repeater in range
    assert set(overlap) == {"SEA", "BEL", "TAC", "FED", "NEW"}


def test_exclusive_zones_only_compete_when_criteria_match(monkeypatch, tmp_path):
    repeaters = [
        rpt("VHF", 47.61, -122.33, freq="146.960"),
        rpt("UHF", 47.61, -122.33, freq="444.550"),
    ]
    monkeypatch.setattr(repeaterbook, "iter_cached_repeaters", lambda states: iter(repeaters))
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Exclusive",
        "Sea VHF,47.61,-122.33,25,miles,2m,Yes",
        "Sea UHF,47.61,-122.33,25,miles,70cm,Yes",
    ]
    repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"])
    assert read_zone(tmp_path / "Analog__Sea-VHF.csv") == ["VHF"]
    assert read_zone(tmp_path / "Analog__Sea-UHF.csv") == ["UHF"]


def read_zone(path):
    import csv

    with path.open(newline="") as f:
        return [r[k7abd.CHANNEL_NAME].split()[0] for r in csv.DictReader(f)]


# Header of RepeaterBook's website "Custom CSV" export (rows below are made up)
EXPORT_HEADER = (
    'Callsign,"Frequency (MHz)","Input Frequency (MHz)","Offset (MHz)",Tone,City,County,'
    "State,Country,Landmark,Latitude,Longitude,ARES,RACES,SKYWARN,CANWARN,"
    '"FM (analog)",DMR,"DMR Color Code",NXDN,"NXDN RAN","Wide Area","PL Tone",'
    '"Distance (mi)","Bearing (degrees true)","TSQ Tone","AllStar Node","EchoLink Node",'
    '"IRLP Node","WIRES-X Node",WIRES-X'
)


def export_row(call, freq, lat, lon, state="WA", analog="Yes", pl="100.0", tsq="CSQ"):
    return (
        "{call},{freq},{inp},5,{pl},Testville,King,{state},US,Hill,{lat},{lon},"
        ",,,,{analog},,0,,0,,{pl},0.00,0.0,{tsq},,,,,"
    ).format(call=call, freq=freq, inp=float(freq) + 5, pl=pl, state=state,
             lat=lat, lon=lon, analog=analog, tsq=tsq)


def write_export(path, *rows):
    path.write_text("\n".join((EXPORT_HEADER,) + rows) + "\n")
    return path


@pytest.fixture
def no_rb_env(monkeypatch):
    for env in (
        repeaterbook.REPEATERBOOK_TOKEN_ENV,
        repeaterbook.REPEATERBOOK_EXPORTS_ENV,
    ):
        monkeypatch.delenv(env, raising=False)


def test_export_row_maps_to_api_fields(tmp_path, no_rb_env):
    write_export(tmp_path / "a.csv", export_row("XX1AAA", "444.000000", 47.6, -122.3))
    (r,) = repeaterbook.iter_export_repeaters(tmp_path)
    assert r["Frequency"] == "444.000000"
    assert r["Input Freq"] == "449.0"
    assert (r["Lat"], r["Long"]) == ("47.6", "-122.3")
    assert r["Nearest City"] == "Testville"
    assert r["Landmark"] == "Hill"
    assert r["Analog Capable"] == "Yes"
    assert (r["PL"], r["TSQ"]) == ("100.0", "CSQ")
    row = repeaterbook.repeater_to_k7abd_row(r, "Z")
    assert row[k7abd.CHANNEL_NAME] == "XX1AAA Testville Hill"
    assert row[k7abd.CTCSS_DECODE] == k7abd.OFF
    assert row[k7abd.CTCSS_ENCODE] == "100.0"


def test_exports_dedupe_and_filter_states(tmp_path, no_rb_env):
    write_export(
        tmp_path / "r1.csv",
        export_row("XX1AAA", "444.000000", 47.6, -122.3),
        export_row("XX1BBB", "146.900000", 48.4, -123.4, state="BC"),
    )
    write_export(
        tmp_path / "r2.csv",
        export_row("xx1aaa", "444.0", 47.6, -122.3),
        export_row("XX1CCC", "147.000000", 45.5, -122.6, state="OR"),
    )
    (tmp_path / "notes.txt").write_text("ignored")
    calls = [
        r["Callsign"]
        for r in repeaterbook.iter_export_repeaters(tmp_path, states=["Washington", "oregon"])
    ]
    assert calls == ["XX1AAA", "XX1CCC"]


def test_exports_keep_same_frequency_at_two_sites(tmp_path, no_rb_env):
    write_export(
        tmp_path / "all.csv",
        export_row("XX1AAA", "145.390000", 47.58, -117.30),
        export_row("XX1AAA", "145.390000", 46.13, -119.87),
        export_row("XX1AAA", "145.39", 47.5801, -117.2999),
    )
    sites = [(r["Lat"], r["Long"]) for r in repeaterbook.iter_export_repeaters(tmp_path)]
    assert len(sites) == 2


def test_export_without_coordinates_refused(tmp_path, no_rb_env):
    (tmp_path / "chirp.csv").write_text("Location,Name,Frequency\n1,X,146.52\n")
    with pytest.raises(repeaterbook.RepeaterbookError, match="Latitude, Longitude"):
        list(repeaterbook.iter_export_repeaters(tmp_path))


@pytest.mark.parametrize("states", [["53"], ["WA"], ["washington"], [53]])
def test_exports_states_any_form(tmp_path, no_rb_env, states):
    write_export(
        tmp_path / "a.csv",
        export_row("XX1AAA", "444.000000", 47.6, -122.3),
        export_row("XX1CCC", "147.000000", 45.5, -122.6, state="OR"),
    )
    calls = [r["Callsign"] for r in repeaterbook.iter_export_repeaters(tmp_path, states=states)]
    assert calls == ["XX1AAA"]


def test_exports_province_code_matches_state_column(tmp_path, no_rb_env):
    write_export(tmp_path / "a.csv", export_row("VE7AAA", "146.940000", 49.2, -123.1, state="BC"))
    calls = [r["Callsign"] for r in repeaterbook.iter_export_repeaters(tmp_path, states=["BC"])]
    assert calls == ["VE7AAA"]


def test_export_without_analog_column_warns(monkeypatch, tmp_path, no_rb_env, caplog):
    exports = tmp_path / "exports"
    exports.mkdir()
    (exports / "a.csv").write_text(
        EXPORT_HEADER.replace('"FM (analog)"', '"Something Else"') + "\n"
        + export_row("XX1SEA", "444.000000", 47.61, -122.33) + "\n"
    )
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_EXPORTS_ENV, str(exports))
    out = tmp_path / "out"
    out.mkdir()
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Analog",
        "Seattle,47.61,-122.33,10,miles,2m;70cm,Yes",
    ]
    repeaterbook.zones_to_k7abd(prox, out, states=["WA"])
    assert "no FM (analog) column" in caplog.text


def test_zones_from_exports(monkeypatch, tmp_path, no_rb_env, caplog):
    exports = tmp_path / "exports"
    exports.mkdir()
    write_export(
        exports / "seattle.csv",
        export_row("XX1SEA", "444.000000", 47.61, -122.33),
        export_row("XX1DIG", "443.000000", 47.60, -122.32, analog=""),
        export_row("XX1TAC", "146.900000", 47.25, -122.44),
    )
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_EXPORTS_ENV, str(exports))
    out = tmp_path / "out"
    out.mkdir()
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Use,Operational Status,Analog",
        "Seattle,47.61,-122.33,10,miles,2m;70cm,OPEN,On-Air,Yes",
        "Tacoma,47.25,-122.44,10,miles,2m;70cm,OPEN,On-Air,Yes",
    ]
    assert repeaterbook.zones_to_k7abd(prox, out, states=["Washington"]) == 2
    assert read_zone(out / "Analog__Seattle.csv") == ["XX1SEA"]
    assert read_zone(out / "Analog__Tacoma.csv") == ["XX1TAC"]
    assert "Operational Status, Use" in caplog.text


def test_token_wins_over_exports(monkeypatch, tmp_path, no_rb_env, approved):
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, "t")
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_EXPORTS_ENV, str(tmp_path))
    monkeypatch.setattr(
        repeaterbook, "iter_cached_repeaters", lambda states: iter(["api"])
    )
    assert list(repeaterbook.iter_repeaters(["Washington"])) == ["api"]


def test_api_records_without_coordinates_refused(monkeypatch, tmp_path, no_rb_env):
    monkeypatch.setattr(
        repeaterbook,
        "iter_cached_repeaters",
        lambda states: iter([{"Callsign": "XX1AAA", "Frequency": "444.0"}]),
    )
    prox = ["Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)", "Here,47.6,-122.3,25,miles,70cm"]
    with pytest.raises(repeaterbook.RepeaterbookError, match="no Lat/Long"):
        repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"])


def test_zones_from_exports_argument(tmp_path, no_rb_env):
    exports = tmp_path / "exports"
    exports.mkdir()
    write_export(exports / "r1.csv", export_row("XX1SEA", "444.000000", 47.61, -122.33))
    (exports / "README.md").write_text("not an export")
    out = tmp_path / "out"
    out.mkdir()
    prox = ["Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)", "Here,47.6,-122.3,25,miles,70cm"]
    assert repeaterbook.zones_to_k7abd(prox, out, states=["WA"], exports=exports) == 1
    assert read_zone(out / "Analog__Here.csv") == ["XX1SEA"]


@pytest.mark.parametrize("make", [lambda p: p.mkdir(), lambda p: None])
def test_empty_or_missing_exports_skip_zones(tmp_path, no_rb_env, make):
    exports = tmp_path / "exports"
    make(exports)
    out = tmp_path / "out"
    out.mkdir()
    prox = ["Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)", "Here,47.6,-122.3,25,miles,70cm"]
    assert repeaterbook.zones_to_k7abd(prox, out, states=["WA"], exports=exports) == 0
    assert list(out.iterdir()) == []


def test_repeater_score():
    assert repeaterbook.repeater_score({}) == 0
    assert repeaterbook.repeater_score({"Wide Area": "Yes", "ARES": "Yes"}) == 4
    assert repeaterbook.repeater_score({"EchoLink Node": "123", "IRLP Node": "4"}) == 3
    assert repeaterbook.repeater_score({"ARES": "No", "AllStar Node": "0"}) == 0


def lr(call, lat, freq="146.94", **flags):
    return dict({"Callsign": call, "Frequency": freq, "Lat": str(lat), "Long": "-122.3"}, **flags)


def test_lead_order_puts_best_first_then_distance():
    near, mid, far, farther = (
        lr("NEAR", 47.60),
        lr("MID", 47.65, ARES="Yes"),
        lr("FAR", 47.70, **{"Wide Area": "Yes", "EchoLink Node": "1"}),
        lr("FARTHER", 47.75, ARES="Yes"),
    )
    order = [near, mid, far, farther]
    center = (47.60, -122.3)
    assert [r["Callsign"] for r in repeaterbook.lead_order(order, 2, center=center)] == [
        "FAR", "MID", "NEAR", "FARTHER",
    ]
    assert repeaterbook.lead_order(order, 0) == order
    # never promotes repeaters with no score
    assert [r["Callsign"] for r in repeaterbook.lead_order([near, mid], 2)] == ["MID", "NEAR"]


def test_lead_distance_penalty():
    close = lr("CLOSE", 47.61, **{"Wide Area": "Yes", "EchoLink Node": "1"})
    remote = lr("REMOTE", 47.95, **{"Wide Area": "Yes", "EchoLink Node": "1", "ARES": "Yes", "RACES": "Yes"})
    ordered = repeaterbook.lead_order([close, remote], 1, center=(47.60, -122.3))
    assert ordered[0]["Callsign"] == "CLOSE"  # ~24 mi costs REMOTE more than its 2 flags


def test_lead_bands_and_one_per_site():
    wide = {"Wide Area": "Yes"}
    a2m = lr("SITE", 47.6, "146.90", **wide)
    a70 = lr("SITE", 47.6, "443.55", **wide)
    a125 = lr("OTHER", 47.6, "224.10", **{"Wide Area": "Yes", "ARES": "Yes"})
    b70 = lr("NEXT", 47.7, "444.00", **wide)
    bands = repeaterbook._bands("2m;70cm")
    ordered = repeaterbook.lead_order([a125, a2m, a70, b70], 2, center=(47.6, -122.3), bands=bands)
    assert [(r["Callsign"], r["Frequency"]) for r in ordered[:2]] == [("SITE", "146.90"), ("NEXT", "444.00")]


def test_pins_first_from_zone_pool_or_definition(caplog):
    inzone = lr("INZONE", 47.6, "147.00")
    scored = lr("SCORED", 47.6, "146.80", **{"Wide Area": "Yes"})
    faraway = lr("FARAWAY", 49.0, "146.90")
    pins = [
        {"Callsign": "faraway", "Frequency": "146.9"},
        {"Callsign": "INZONE", "Frequency": "147.000"},
        {"Callsign": "XX1DEF", "Frequency": "145.11", "Input Frequency": "144.51", "PL Tone": "103.5", "City": "Here"},
        {"Callsign": "XX1GONE", "Frequency": "145.13"},
    ]
    ordered = repeaterbook.lead_order([scored, inzone], 2, pins=pins, pool=[faraway])
    assert [r["Callsign"] for r in ordered] == ["FARAWAY", "INZONE", "XX1DEF", "SCORED"]
    defined = ordered[2]
    row = repeaterbook.repeater_to_k7abd_row(defined, "Z")
    assert (row[k7abd.TX_FREQ], row[k7abd.CTCSS_ENCODE], row[k7abd.CTCSS_DECODE]) == ("144.51", "103.5", k7abd.OFF)
    assert "XX1GONE" in caplog.text


def test_load_leads():
    leads = repeaterbook.load_leads([
        "Zone Name,Callsign,Frequency,Input Frequency",
        "R6,WX1AAA,146.9,",
        "RT-1,WX1AAA,146.9,",
        "R6,WX1BBB,147.0,147.6",
        ",,,",
    ])
    assert [p["Callsign"] for p in leads["R6"]] == ["WX1AAA", "WX1BBB"]
    assert list(leads) == ["R6", "RT-1"]


def test_lead_column_in_zones(tmp_path, no_rb_env):
    exports = tmp_path / "exports"
    exports.mkdir()
    rows = [
        export_row("XX1NER", "444.000000", 47.61, -122.33),
        export_row("XX1FAR", "443.000000", 47.80, -122.33),
    ]
    rows[1] = rows[1].replace(",Yes,,0,,0,,", ",Yes,,0,,0,Yes,")  # Wide Area = Yes
    write_export(exports / "r.csv", *rows)
    out = tmp_path / "out"
    out.mkdir()
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Lead",
        "Here,47.61,-122.33,30,miles,70cm,1",
    ]
    repeaterbook.zones_to_k7abd(prox, out, states=["WA"], exports=exports)
    assert read_zone(out / "Analog__Here.csv") == ["XX1FAR", "XX1NER"]


def test_route_zones_keep_export_order(tmp_path, no_rb_env):
    exports = tmp_path / "exports"
    (exports / "routes").mkdir(parents=True)
    write_export(
        exports / "routes" / "hwy-wa.csv",
        export_row("XX1NTH", "146.740000", 48.9, -122.4),
        export_row("XX1SIX", "53.330000", 48.0, -122.3),
        export_row("XX1DIG", "440.925000", 47.9, -122.3, analog=""),
        export_row("XX1STH", "145.370000", 45.6, -122.4),
    )
    write_export(
        exports / "routes" / "hwy-or.csv",
        export_row("XX1STH", "145.370000", 45.6, -122.4, state="OR"),
        export_row("XX1ORE", "147.000000", 45.0, -122.9, state="OR"),
    )
    write_export(
        exports / "routes" / "other.csv",
        export_row("XX1PIN", "146.900000", 47.4, -120.5),
    )
    routes = [
        "Zone Name,Export,Band(2m;1.25m;70cm),Analog",
        "Hwy N-S,routes/hwy-wa.csv,2m;1.25m;70cm,Yes",
        "Hwy N-S,routes/hwy-or.csv,2m;1.25m;70cm,Yes",
        "Hwy N-S,routes/hwy-id.csv,2m;1.25m;70cm,Yes",
        "Other,routes/other.csv,2m,Yes",
        "Missing,routes/none.csv,2m,Yes",
    ]
    leads = {"Hwy N-S": [{"Callsign": "XX1PIN", "Frequency": "146.9"}]}
    out = tmp_path / "out"
    out.mkdir()
    assert repeaterbook.route_zones_to_k7abd(
        routes, out, exports, states=["WA", "OR"], leads=leads
    ) == 2
    # pin first (from another route's export), then WA then OR in order, no duplicates
    assert read_zone(out / "Analog__Hwy-N-S.csv") == ["XX1PIN", "XX1NTH", "XX1STH", "XX1ORE"]
    assert not (out / "Analog__Missing.csv").exists()
    # route exports in a subfolder stay out of the proximity pool
    assert list(repeaterbook.iter_export_repeaters(exports)) == []


def test_exclusive_zone_needs_center_and_radius(monkeypatch, tmp_path):
    monkeypatch.setattr(
        repeaterbook, "iter_cached_repeaters", lambda states: iter([rpt("A", 47.6, -122.3)])
    )
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Exclusive",
        "Everything,,,,miles,2m,Yes",
    ]
    with pytest.raises(repeaterbook.RepeaterbookError, match="Everything.*Lat, Long, Distance"):
        repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"])


def test_pinned_lead_without_city(monkeypatch, tmp_path):
    monkeypatch.setattr(
        repeaterbook, "iter_cached_repeaters", lambda states: iter([rpt("A", 47.6, -122.3)])
    )
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)",
        "Here,47.6,-122.3,10,miles,2m",
    ]
    leads = repeaterbook.load_leads(
        ["Zone Name,Callsign,Frequency,Input Frequency", "Here,XX1NEW,146.7,146.1"]
    )
    repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"], leads=leads)
    assert read_zone(tmp_path / "Analog__Here.csv") == ["XX1NEW", "A"]


def test_lead_bands_skip_non_amateur_frequency():
    ham = dict(rpt("HAM", 47.6, -122.3), **{"Wide Area": "Yes"})
    gmrs = dict(rpt("GMRS", 47.6, -122.3, freq="462.550"), **{"Wide Area": "Yes"})
    bands = repeaterbook._bands("2m")
    assert repeaterbook.lead_order([gmrs, ham], lead=1, bands=bands) == [ham, gmrs]


def test_route_zone_keeps_same_frequency_at_two_sites(tmp_path, no_rb_env):
    exports = tmp_path / "exports"
    exports.mkdir()
    north = export_row("XX1TWO", "146.960000", 48.5, -122.3)
    south = export_row("XX1TWO", "146.960000", 46.0, -122.9)
    write_export(exports / "a.csv", north, south)
    write_export(exports / "b.csv", south)
    out = tmp_path / "out"
    out.mkdir()
    routes = ["Zone Name,Export,Band(2m;1.25m;70cm)", "Hwy,a.csv,2m", "Hwy,b.csv,2m"]
    repeaterbook.route_zones_to_k7abd(routes, out, exports)
    assert read_zone(out / "Analog__Hwy.csv") == ["XX1TWO", "XX1TWO"]


def test_recipe_routes_find_exports_in_environment(monkeypatch, tmp_path, no_rb_env, caplog):
    exports = tmp_path / "exports"
    exports.mkdir()
    write_export(exports / "hwy.csv", export_row("XX1HWY", "146.960000", 48.5, -122.3))
    routes = tmp_path / "routes.csv"
    routes.write_text("Zone Name,Export,Band(2m;1.25m;70cm)\nHwy,hwy.csv,2m\n")

    def build(name):
        CodeplugRecipe(
            source_repeaterbook_routes=routes, repeaterbook_states=["WA"]
        ).generate(tmp_path / name)
        return tmp_path / name / "cache" / "Analog__Hwy.csv"

    assert not build("without").exists()
    assert "Skipping RepeaterBook route zones" in caplog.text
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_EXPORTS_ENV, str(exports))
    assert read_zone(build("with")) == ["XX1HWY"]


PROX_HERE = [
    "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)",
    "Here,47.6,-122.3,25,miles,2m",
]


@pytest.fixture
def api_requests(monkeypatch, tmp_path, no_rb_env):
    """Answer API requests with one repeater per state; returns the requests made."""
    calls = []

    def fake_get(url, headers, allow_redirects, timeout):
        calls.append((url, headers))
        return FakeResponse(200, {"results": [rpt("K7{}".format(url[-2:]), 47.6, -122.3)]})

    monkeypatch.setattr(repeaterbook, "REPEATERBOOK_API_DELAY", 0)
    monkeypatch.setattr(repeaterbook.requests, "get", fake_get)
    monkeypatch.setattr(
        repeaterbook, "appdir", SimpleNamespace(user_cache_dir=str(tmp_path / "cache"))
    )
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, "rbuapp_own")
    return calls


def test_no_requests_until_approved(monkeypatch, tmp_path, api_requests, caplog):
    assert repeaterbook.REPEATERBOOK_API_APPROVED is False
    # the repeaterbook package's variable means nothing to dzcb
    monkeypatch.setenv("REPEATERBOOK", "rbuapp_pkg")
    out = tmp_path / "out"
    out.mkdir()
    assert repeaterbook.zones_to_k7abd(PROX_HERE, out, states=["WA"]) == 0
    assert "disabled until RepeaterBook approves dzcb" in caplog.text
    assert "rbuapp" not in caplog.text

    # a token doesn't get in the way of website exports
    write_export(tmp_path / "a.csv", export_row("W7AAA", "146.94", 47.6, -122.3))
    assert repeaterbook.zones_to_k7abd(PROX_HERE, out, states=["WA"], exports=tmp_path) == 1
    assert read_zone(out / "Analog__Here.csv") == ["W7AAA"]
    assert api_requests == []


def test_api_results_reused_for_24_hours(tmp_path, api_requests, approved, caplog):
    out = tmp_path / "out"
    out.mkdir()

    def build():
        assert repeaterbook.zones_to_k7abd(PROX_HERE, out, states=["Washington", "OR"]) == 1
        assert read_zone(out / "Analog__Here.csv") == ["K753", "K741"]

    build()
    assert [url for url, _ in api_requests] == [
        "https://www.repeaterbook.com/api/export.php?state_id=53",
        "https://www.repeaterbook.com/api/export.php?state_id=41",
    ]
    assert "for your own use only" in caplog.text
    cached = sorted((tmp_path / "cache").iterdir())
    assert len(cached) == 2
    if os.name == "posix":
        assert all(path.stat().st_mode & 0o077 == 0 for path in cached)

    def age(path, hours):
        then = time.time() - hours * 3600
        os.utime(path, (then, then))

    for path in cached:
        age(path, 23.9)
    build()
    assert len(api_requests) == 2
    age(cached[0], 24.1)
    build()
    assert len(api_requests) == 3


def test_expired_results_are_deleted(tmp_path):
    old, new, other = (tmp_path / n for n in ("repeaters_a.json", "repeaters_b.json", "x.json"))
    for path in (old, new, other):
        path.write_text("{}")
    os.utime(old, (0, 0))
    os.utime(other, (0, 0))
    repeaterbook.remove_expired(tmp_path, 3600)
    assert sorted(tmp_path.iterdir()) == [new, other]


def test_route_zones_log_attribution(tmp_path, no_rb_env, caplog):
    write_export(tmp_path / "i5.csv", export_row("W7AAA", "146.94", 47.6, -122.3))
    routes = ["Zone Name,Export,Band(2m;1.25m;70cm)", "I-5,i5.csv,"]
    with caplog.at_level(logging.INFO):
        assert repeaterbook.route_zones_to_k7abd(routes, tmp_path, tmp_path) == 1
    assert "Data provided by repeaterbook.com" in caplog.text


@pytest.mark.parametrize("field", ("FM Analog", "Analog Capable"))
def test_digital_only_repeaters_left_out_by_default(field):
    def calls(**criteria):
        zone = {
            "Lat": "47.6",
            "Long": "-122.3",
            "Distance": "25",
            "Unit": "miles",
            "Band(2m;1.25m;70cm)": "2m",
            **criteria,
        }
        return [r["Callsign"] for r in repeaterbook.filter_repeaters(repeaters, zone)]

    unlisted = rpt("UNLISTED", 47.6, -122.3)
    del unlisted["FM Analog"]
    repeaters = [
        rpt("FM", 47.6, -122.3, field=field),
        rpt("DMR", 47.6, -122.3, analog="No", field=field),
        rpt("BLANK", 47.6, -122.3, analog="", field=field),
        unlisted,
    ]
    # without a yes or no, a repeater stays
    assert calls() == ["FM", "BLANK", "UNLISTED"]
    assert calls(Analog="") == ["FM", "BLANK", "UNLISTED"]
    # a zone's own criterion replaces the default
    assert calls(Analog="Yes") == ["FM"]
    assert calls(Analog="No") == ["DMR"]
    assert calls(**{field: "No"}) == ["DMR"]


def _zone(radius_miles, roam="Yes"):
    return {
        "Zone Name": "Big",
        "Lat": "47.1",
        "Long": "-120.4",
        "Distance": str(radius_miles),
        "Unit": "miles",
        "Roam": roam,
    }


def test_zone_roaming_points_small_zone_one_point():
    repeaters = [rpt("A", 47.0, -120.5), rpt("B", 47.2, -120.3)]
    (point,) = repeaterbook.zone_roaming_points("Big", _zone(30), repeaters)
    assert point[:3] == ("Big", 47.1, -120.4)
    assert point[3] == pytest.approx(48280.3, rel=1e-3)


def test_zone_roaming_points_big_zone_splits_on_repeater_clusters():
    # 70 miles is more than the 65535 m a radio can store: two points, one
    # on each cluster of repeaters (west near Cle Elum, east near Moses Lake)
    west = [rpt("W%d" % i, 47.2 + i * 0.01, -121.0 + i * 0.01) for i in range(5)]
    east = [rpt("E%d" % i, 47.1 + i * 0.01, -119.3 + i * 0.01) for i in range(3)]
    points = repeaterbook.zone_roaming_points("Big", _zone(70), east + west)
    assert len(points) == 2
    assert all(p[0] == "Big" and p[3] == repeaterbook.GPS_ROAMING_MAX_RADIUS for p in points)
    centers = sorted((p[1], p[2]) for p in points)
    assert centers[0] == pytest.approx((47.11, -119.29), abs=0.001)
    assert centers[1] == pytest.approx((47.22, -120.98), abs=0.001)
    # the result doesn't depend on repeater order
    assert sorted(repeaterbook.zone_roaming_points("Big", _zone(70), west + east)) == sorted(points)


def test_zone_roaming_points_big_zone_one_repeater():
    (point,) = repeaterbook.zone_roaming_points("Big", _zone(70), [rpt("A", 47.0, -120.5)])
    assert point[:3] == ("Big", 47.1, -120.4)


def test_zones_to_k7abd_collects_roaming_points(tmp_path, no_rb_env):
    write_export(
        tmp_path / "pnw.csv",
        export_row("XX1AAA", "146.900000", 47.2, -121.0),
        export_row("XX1BBB", "147.000000", 47.1, -119.3),
        export_row("XX1CCC", "444.000000", 47.6, -122.3),
    )
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Exclusive,Roam",
        "Central,47.1,-120.4,70,miles,2m;70cm,Yes,Yes",
        "Seattle,47.61,-122.33,20,miles,2m;70cm,Yes,Yes",
        "NoRoam,46.0,-119.0,25,miles,2m;70cm,Yes,",
    ]
    points = []
    repeaterbook.zones_to_k7abd(prox, tmp_path, exports=tmp_path, gps_roaming=points)
    assert [p[0] for p in points] == ["Central", "Central", "Seattle"]
