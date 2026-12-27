from importlib_resources import files

import pytest

import dzcb.model
import dzcb.output.dmrconfig
import dzcb.data


default_dmrconfig_path = files(dzcb.data) / "dmrconfig"


@pytest.mark.parametrize(
    "template",
    (
        pytest.param(tf.read_text(), id=tf.name)
        for tf in default_dmrconfig_path.glob("*.conf")
    ),
)
def test_dmrconfig_templates(complex_codeplug, template):
    assert dzcb.output.dmrconfig.Dmrconfig_Codeplug.from_codeplug(complex_codeplug, template=template).render_template()


@pytest.fixture
def same_contact_both_timeslots_codeplug():
    """
    regression test for #65

    1 contact used on 2 different timeslots will result in arbitrary missing channels
    """

    ct = dzcb.model.Contact(
        name="CT",
        dmrid=1,
    )
    tg_1 = dzcb.model.Talkgroup.from_contact(ct, timeslot=dzcb.model.Timeslot.ONE)
    tg_2 = dzcb.model.Talkgroup.from_contact(ct, timeslot=dzcb.model.Timeslot.TWO)

    ch = dzcb.model.DigitalChannel(
        name="RP", frequency="444.444", static_talkgroups=[tg_1, tg_2]
    )

    zn = dzcb.model.Zone(
        name="ZN",
        channels_a=[ch],
        channels_b=[ch],
    )

    return dzcb.model.Codeplug(
        contacts=[tg_1, tg_2],
        channels=[ch],
        zones=[zn],
    )


@pytest.fixture(
    params=(
        pytest.param(True, id="filter"),
        pytest.param(False, id="raw"),
    )
)
def template_filter(request):
    if request.param:
        return dzcb.output.dmrconfig.DmrConfigTemplate(
            ranges=((0.0, 6000.0),),
        )


def test_dmrconfig_contact_integrity(same_contact_both_timeslots_codeplug, template_filter):
    cp = same_contact_both_timeslots_codeplug
    assert len(cp.channels) == 1

    exp_cp = cp.expand_static_talkgroups()
    exp_channel_names = ("CT 1 RP", "CT 2 RP")
    assert tuple(ch.name for ch in exp_cp.channels) == exp_channel_names

    dmrconfig_cp = dzcb.output.dmrconfig.Dmrconfig_Codeplug.from_codeplug(
        codeplug=exp_cp,
        template=template_filter,
    )

    digital_channels = "\n".join(dmrconfig_cp.digital.render())
    for ch_name in exp_channel_names:
        assert ch_name.replace(" ", "_") in digital_channels

@pytest.fixture
def all_admit_criteria_codeplug():
    """
    Minimal code plug channels for each value of admit criteria.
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
        for ac in dzcb.model.AdmitCriteria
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


def test_dmrconfig_admit_criteria(all_admit_criteria_codeplug):
    """
    Verify that a codeplug using all admit criteria can be converted without error.
    """

    cp = all_admit_criteria_codeplug
    assert len(cp.channels) > 0

    exp_cp = cp.expand_static_talkgroups()
    dmrconfig_cp = dzcb.output.dmrconfig.Dmrconfig_Codeplug.from_codeplug(
        codeplug=exp_cp,
    )


@pytest.mark.parametrize("flag, expect_docs", [("-", False), ("+", True), (None, True)])
def test_dmrconfig_include_docs(complex_codeplug, flag, expect_docs):
    template = "# Radio: TYT MD-UV380\n"
    if flag:
        template += "# !dzcb.include_docs: {}\n".format(flag)
    conf = dzcb.output.dmrconfig.Dmrconfig_Codeplug.from_codeplug(
        complex_codeplug.expand_static_talkgroups(), template=template + "\nID: 1234\n"
    ).render_template()
    assert ("# Table of analog channels" in conf) is expect_docs


def same_rf_codeplug(n_filler):
    """
    regression test for #120

    "National Call" and "Race Net" have the same RF settings, so they compare equal
    """

    def channel(name, frequency):
        return dzcb.model.AnalogChannel(name=name, frequency=frequency)

    national = channel("National Call", 146.52)
    race = channel("Race Net", 146.52)
    assert national == race
    filler = [
        channel("Other {}".format(ix), 440 + ix * 0.005) for ix in range(n_filler)
    ]
    members = {"Event": [race], "Simplex": [national] + filler[:1]}
    return dzcb.model.Codeplug(
        channels=[national] + filler + [race],
        scanlists=[
            dzcb.model.ScanList(name=name, channels=chs) for name, chs in members.items()
        ],
        zones=[
            dzcb.model.Zone(name=name, channels_a=chs, channels_b=chs)
            for name, chs in members.items()
        ],
    )


@pytest.mark.parametrize(
    "n_filler, channels, event, simplex",
    (
        pytest.param(
            1, ["National_Call", "Other_0", "Race_Net"], "3", "1,2", id="all-fit"
        ),
        # over the limit of 1000, channels in zones go first, in zone order
        pytest.param(
            1000, ["Race_Net", "National_Call", "Other_0"], "1", "2,3", id="truncated"
        ),
    ),
)
def test_dmrconfig_same_rf_settings(n_filler, channels, event, simplex):
    dmrconfig_cp = dzcb.output.dmrconfig.Dmrconfig_Codeplug.from_codeplug(
        same_rf_codeplug(n_filler), template="# Radio: TYT MD-380"
    )

    rows = [row.split() for row in dmrconfig_cp.analog]
    assert [row[1] for row in rows[:3]] == channels
    for table in (dmrconfig_cp.zone, dmrconfig_cp.scanlist):
        rows = [row.split() for row in table]
        assert {row[1]: row[-1] for row in rows} == {"Event": event, "Simplex": simplex}
