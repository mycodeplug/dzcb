import io
import zipfile

import pytest
import requests

from dzcb import pnwdigital

LIVE, MIRROR = pnwdigital.PNWDIGITAL_REPEATERS


def response(url, status_code=200):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Digital-Repeaters__PNW-all.csv", "repeaters from " + url)
        zf.writestr("Talkgroups__PNW-all.csv", "talkgroups from " + url)
    resp = requests.Response()
    resp.status_code = status_code
    resp.url = url
    resp._content = buf.getvalue()
    return resp


@pytest.fixture
def fake_get(monkeypatch):
    """Map url to an exception or status code. Other urls return 200."""
    results = {}

    def get(url, **kwargs):
        result = results.get(url, 200)
        if isinstance(result, Exception):
            raise result
        return response(url, result)

    monkeypatch.setattr(pnwdigital.requests, "get", get)
    return results


def cached(path):
    return (
        (path / pnwdigital.REPEATER_FILENAME).read_text(),
        (path / pnwdigital.TALKGROUPS_FILENAME).read_text(),
    )


def test_live_site_first(fake_get, tmp_path):
    pnwdigital.cache_repeaters(tmp_path)
    assert cached(tmp_path) == ("repeaters from " + LIVE, "talkgroups from " + LIVE)


@pytest.mark.parametrize(
    "failure",
    [
        requests.ConnectionError("unreachable"),
        requests.ReadTimeout("too slow"),
        404,
        503,
    ],
)
def test_falls_back_to_mirror(fake_get, tmp_path, failure):
    fake_get[LIVE] = failure
    pnwdigital.cache_repeaters(tmp_path)
    assert cached(tmp_path) == (
        "repeaters from " + MIRROR,
        "talkgroups from " + MIRROR,
    )


def test_raises_when_all_fail(fake_get, tmp_path):
    fake_get[LIVE] = requests.ConnectionError("live is down")
    fake_get[MIRROR] = 404
    with pytest.raises(requests.HTTPError):
        pnwdigital.cache_repeaters(tmp_path)
