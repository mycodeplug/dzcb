"""
RepeaterBook authenticated export API, state_id and exclusive proximity zones.
"""
import json

import pytest

from dzcb import k7abd
from dzcb import repeaterbook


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
    (("Washington", "53"), ("oregon", "41"), ("Idaho", "16"), ("53", "53"), ("6", "06")),
)
def test_state_id(state, expected):
    assert repeaterbook.state_id(state) == expected


def test_state_id_unknown():
    with pytest.raises(ValueError):
        repeaterbook.state_id("Atlantis")


def test_request_headers(monkeypatch):
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, "rbuapp_abc")
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_UA_ENV, "dzcb-test/1.0 (+https://example.org; a@example.org)")
    assert repeaterbook.request_headers() == {
        "X-RB-App-Token": "rbuapp_abc",
        "User-Agent": "dzcb-test/1.0 (+https://example.org; a@example.org)",
    }


@pytest.mark.parametrize("missing", ("token", "ua"))
def test_request_headers_missing(monkeypatch, missing):
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, "rbuapp_abc")
    monkeypatch.setenv(repeaterbook.REPEATERBOOK_UA_ENV, "ua")
    env = repeaterbook.REPEATERBOOK_TOKEN_ENV if missing == "token" else repeaterbook.REPEATERBOOK_UA_ENV
    monkeypatch.delenv(env)
    with pytest.raises(repeaterbook.RepeaterbookAuthMissing):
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


def test_zones_skipped_without_token(monkeypatch, tmp_path):
    monkeypatch.delenv(repeaterbook.REPEATERBOOK_TOKEN_ENV, raising=False)
    monkeypatch.setattr(
        repeaterbook, "cached_json", lambda url, max_age, headers: repeaterbook.request_headers()
    )
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm)",
        "Here,47.6,-122.3,25,miles,2m",
    ]
    assert repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"]) == 0
    assert list(tmp_path.iterdir()) == []


def read_zone(path):
    import csv

    with path.open(newline="") as f:
        return [r[k7abd.CHANNEL_NAME].split()[0] for r in csv.DictReader(f)]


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
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Analog,Exclusive,Roam",
        "Seattle,47.61,-122.33,40,miles,2m,Yes,Yes,Yes",
        "Tacoma,47.25,-122.44,40,miles,2m,Yes,Yes,Yes",
        "Overlap,47.61,-122.33,40,miles,2m,,,",
    ]
    assert repeaterbook.zones_to_k7abd(prox, tmp_path, states=["Washington"]) == 3
    seattle = read_zone(tmp_path / "Analog__Seattle.csv")
    tacoma = read_zone(tmp_path / "Analog__Tacoma.csv")
    overlap = read_zone(tmp_path / "Analog__Overlap.csv")
    assert set(seattle) == {"SEA", "BEL", "NEW"}
    assert set(tacoma) == {"TAC", "FED"}
    assert not set(seattle) & set(tacoma)
    # non-exclusive zones still include everything in range, any mode
    assert set(overlap) == {"SEA", "BEL", "TAC", "FED", "DMR", "NEW"}


def test_gps_roaming_points():
    prox = [
        "Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Exclusive,Roam",
        "Seattle,47.61,-122.33,25,miles,2m,Yes,Yes",
        "NoRoam,46.0,-119.0,25,miles,2m,Yes,",
    ]
    points = repeaterbook.gps_roaming_points(prox)
    assert len(points) == 1
    name, lat, lon, radius_m = points[0]
    assert (name, lat, lon) == ("Seattle", 47.61, -122.33)
    assert radius_m == pytest.approx(40233.6, rel=1e-3)
