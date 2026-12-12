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


@pytest.mark.parametrize("field", ("FM Analog", "Analog Capable"))
def test_analog_criteria_matches_either_field(field):
    assert repeaterbook.matches_criteria(rpt("A", 47.6, -122.3, field=field), {"Analog": "Yes"})
    assert not repeaterbook.matches_criteria(
        rpt("D", 47.6, -122.3, analog="No", field=field), {"Analog": "Yes"}
    )
    # an empty criteria column matches anything
    assert repeaterbook.matches_criteria(rpt("D", 47.6, -122.3, analog="No"), {"Analog": ""})
