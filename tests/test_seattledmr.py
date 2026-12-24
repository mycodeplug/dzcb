import pytest
import requests

from dzcb import seattledmr

LIVE_REPEATERS, MIRROR_REPEATERS = seattledmr.SEATTLE_DMR_REPEATERS
LIVE_TALKGROUPS, MIRROR_TALKGROUPS = seattledmr.SEATTLE_DMR_TALKGROUPS


def response(url, status_code=200):
    resp = requests.Response()
    resp.status_code = status_code
    resp.url = url
    resp.encoding = "utf-8"
    # the last line has no newline at its end
    resp._content = "Link1,{}\r\nfrom {}".format(status_code, url).encode()
    return resp


@pytest.fixture
def fake_get(monkeypatch):
    """Map url to an exception or status code. Other urls return 200."""
    results = {}

    def get(url, **kwargs):
        assert kwargs.get("timeout"), "a request without a timeout can hang"
        result = results.get(url, 200)
        if isinstance(result, Exception):
            raise result
        return response(url, result)

    monkeypatch.setattr(seattledmr.requests, "get", get)
    return results


def cached(path):
    return (
        (path / seattledmr.REPEATER_FILENAME).read_text(),
        (path / seattledmr.TALKGROUPS_FILENAME).read_text(),
    )


def test_live_site(fake_get, tmp_path):
    seattledmr.cache_repeaters(tmp_path)
    repeaters, talkgroups = cached(tmp_path)
    assert LIVE_REPEATERS in repeaters
    # the added talkgroup goes on a line of its own
    assert talkgroups.splitlines() == [
        "Link 1,200",
        "from " + LIVE_TALKGROUPS,
        "TAC 8-2,8958",
    ]


@pytest.mark.parametrize(
    "failure",
    [404, 503, requests.ConnectionError("down"), requests.Timeout("slow")],
    ids=str,
)
def test_mirror_when_the_site_fails(fake_get, tmp_path, failure):
    fake_get[LIVE_REPEATERS] = failure
    fake_get[LIVE_TALKGROUPS] = failure
    seattledmr.cache_repeaters(tmp_path)
    repeaters, talkgroups = cached(tmp_path)
    assert MIRROR_REPEATERS in repeaters
    assert MIRROR_TALKGROUPS in talkgroups


def test_error_when_site_and_mirror_fail(fake_get, tmp_path):
    fake_get[LIVE_REPEATERS] = requests.ConnectionError("down")
    fake_get[MIRROR_REPEATERS] = requests.ConnectionError("also down")
    with pytest.raises(requests.ConnectionError, match="also down"):
        seattledmr.cache_repeaters(tmp_path)
