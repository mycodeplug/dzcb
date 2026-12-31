import json

import pytest

import dzcb.model
import dzcb.farnsworth


@pytest.fixture
def supported_admit_criteria_codeplug():
    """
    Minimal code plug channels for each admit criteria supported
    by Farnsworth codeplugs.
    """

    ct = dzcb.model.Contact(
        name="CT",
        dmrid=1,
    )
    tg_1 = dzcb.model.Talkgroup.from_contact(ct, timeslot=dzcb.model.Timeslot.ONE)

    chs = [
        dzcb.model.DigitalChannel(
            name=ac.value, frequency="444.444", static_talkgroups=[tg_1],
            admit_criteria=ac,
        )
        for ac in dzcb.farnsworth.AdmitCriteria_map
    ]

    zn = dzcb.model.Zone(
        name="ZN",
        channels_a=chs,
        channels_b=chs,
    )

    return dzcb.model.Codeplug(
        contacts=[tg_1],
        channels=chs,
        zones=[zn],
    )


def test_farnsworth_admit_criteria(supported_admit_criteria_codeplug):
    """
    Verify that a codeplug using all admit criteria supported by
    Farnsworth codeplugs can be converted without error.
    """

    cp = supported_admit_criteria_codeplug
    assert len(cp.channels) > 0

    exp_cp = cp.expand_static_talkgroups()
    dzcb.farnsworth.Codeplug_to_json(exp_cp)


@pytest.fixture
def unsupported_admit_criteria_codeplug():
    """
    Minimal code plug with a channel with admit criteria that is not supported by editcp.
    """

    ct = dzcb.model.Contact(
        name="CT",
        dmrid=1,
    )
    tg_1 = dzcb.model.Talkgroup.from_contact(ct, timeslot=dzcb.model.Timeslot.ONE)

    ch = dzcb.model.DigitalChannel(
        name="RP", frequency="444.444", static_talkgroups=[tg_1],
        admit_criteria=dzcb.model.AdmitCriteria.DIFFERENT_COLOR,
    )

    zn = dzcb.model.Zone(
        name="ZN",
        channels_a=[ch],
        channels_b=[ch],
    )

    return dzcb.model.Codeplug(
        contacts=[tg_1],
        channels=[ch],
        zones=[zn],
    )


def test_farnsworth_unsupported_admit_criteria(
    unsupported_admit_criteria_codeplug, caplog
):
    cp = unsupported_admit_criteria_codeplug
    assert len(cp.channels) == 1

    exp_cp = cp.expand_static_talkgroups()

    fw_cp = json.loads(dzcb.farnsworth.Codeplug_to_json(exp_cp))
    assert [ch["AdmitCriteria"] for ch in fw_cp["Channels"]] == ["Color code"]
    assert "Different Color Code" in caplog.text


def test_farnsworth_numbers_are_not_on_or_off():
    """0 and 1 equal False and True in Python, but aren't Off and On here."""
    channels = [
        dzcb.model.AnalogChannel(name="Plus", frequency=146.5, offset=1.0),
        dzcb.model.AnalogChannel(name="Simplex", frequency=146.52, offset=0.0, rx_only=True),
        dzcb.model.DigitalChannel(name="Digital", frequency=440.1, offset=5.0, color_code=1),
    ]
    cp = dzcb.model.Codeplug(channels=channels)
    plus, simplex, digital = json.loads(dzcb.farnsworth.Codeplug_to_json(cp))["Channels"]
    assert plus["TxFrequencyOffset"] == "1.0"
    assert plus["RepeaterSlot"] == "1"
    assert plus["PrivacyNumber"] == "1"
    assert plus["Squelch"] == "1"
    assert plus["TotRekeyDelay"] == "0"
    assert plus["RxOnly"] == "Off"
    assert plus["ScanList"] == "None"
    assert simplex["TxFrequencyOffset"] == "0.0"
    assert simplex["RxOnly"] == "On"
    assert digital["ColorCode"] == "1"
