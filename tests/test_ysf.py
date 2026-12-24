"""YSF (System Fusion) channels, from the input file to each output"""
import csv
import json
import logging

import pytest

from dzcb.anytone import Codeplug_to_anytone_csv
from dzcb.farnsworth import Codeplug_to_json
from dzcb.gb3gf import Codeplug_to_gb3gf_opengd77_csv
from dzcb.k7abd import Codeplug_from_k7abd, YSF_from_csv
from dzcb.model import Ordering, Power, YSFChannel, YSFVoice
from dzcb.output.dmrconfig import Dmrconfig_Codeplug
from dzcb.output.radiofoundry import Codeplug_to_radiofoundry_yaml

YSF_CSV = """\
Zone,Channel Name,Power,RX Freq,TX Freq,TX DG-ID,RX DG-ID,Voice,TX Prohibit
Local,YSF Rptr,Low,443.1250,448.1250,12,34,vw,
YSF Only,YSF Listen,,146.5200,146.5200,,,,On
"""
ANALOG_CSV = """\
Zone,Channel Name,Bandwidth,Power,RX Freq,TX Freq,CTCSS Decode,CTCSS Encode,TX Prohibit
Local,FM Rptr,25K,High,443.1250,448.1250,Off,100.0,Off
"""


@pytest.fixture
def codeplug(tmp_path):
    (tmp_path / "Analog__Local.csv").write_text(ANALOG_CSV)
    (tmp_path / "YSF__Local.csv").write_text(YSF_CSV)
    return Codeplug_from_k7abd(tmp_path, merge_zones=True)


def test_ysf_from_csv():
    zones = YSF_from_csv(YSF_CSV.splitlines())
    (repeater,) = zones["Local"]
    assert repeater == YSFChannel(
        name="YSF Rptr",
        frequency=443.125,
        offset=5.0,
        power=Power.LOW,
        tx_dgid=12,
        rx_dgid=34,
        voice=YSFVoice.VW,
    )
    (listen,) = zones["YSF Only"]
    assert listen.rx_only
    assert listen.power is Power.HIGH
    assert (listen.tx_dgid, listen.rx_dgid, listen.voice) == (0, 0, YSFVoice.DN)


def test_ysf_required_columns_only():
    lines = ["Zone,Channel Name,RX Freq,TX Freq", "Z,Odd Split,145.0125,147.5375"]
    (channel,) = YSF_from_csv(lines)["Z"]
    assert channel.transmit_frequency == 147.5375
    assert not channel.rx_only


@pytest.mark.parametrize(
    "row",
    ["Z,Bad,,146.52,,", "Z,Bad,146.52,146.52,100,", "Z,Bad,146.52,146.52,0,FM"],
    ids=["frequency", "dgid", "voice"],
)
def test_ysf_bad_row_is_skipped(row, caplog):
    lines = ["Zone,Channel Name,RX Freq,TX Freq,TX DG-ID,Voice", row]
    assert YSF_from_csv(lines) == {}
    assert "Skipping YSF channel Z / Bad" in caplog.text


def test_ysf_survives_filter_and_expand(codeplug):
    filtered = codeplug.expand_static_talkgroups().filter(
        order=Ordering(channels=["YSF Rptr"])
    )
    assert [ch.name for ch in filtered.channels] == ["YSF Rptr", "FM Rptr", "YSF Listen"]
    assert {zn.name: [ch.name for ch in zn.unique_channels] for zn in filtered.zones} == {
        "Local": ["YSF Rptr", "FM Rptr"],
        "YSF Only": ["YSF Listen"],
    }


def test_ysf_radiofoundry(codeplug, caplog):
    text = Codeplug_to_radiofoundry_yaml(codeplug)
    assert """\
  - dmr:
      id: ch2
      name: "YSF Rptr"
      rxFrequency: 443.125 MHz
      txFrequency: 448.125 MHz
      power: Low
      rxOnly: true
      colorCode: 0
      timeSlot: TS1
      radioFoundry: {mode: YSF, transmit: true, settings: {txDgid: 12, rxDgid: 34, txVw: true}}
""" in text
    assert (
        "radioFoundry: {mode: YSF, transmit: false, "
        "settings: {txDgid: 0, rxDgid: 0, txVw: false}}"
    ) in text
    assert 'name: "Local", A: [ch1, ch2]' in text
    assert "no YSF callsign" in caplog.text


@pytest.mark.parametrize(
    "callsign, warns", [("N0CALL", False), ('"N0CALL"', False), ('""', True)]
)
def test_ysf_callsign_in_template(codeplug, caplog, callsign, warns):
    template = "radioFoundry:\n  modeSettings:\n    YSF: {callsign: %s}\n" % callsign
    Codeplug_to_radiofoundry_yaml(codeplug, template=template)
    assert ("no YSF callsign" in caplog.text) is warns


def test_other_outputs_leave_ysf_out(codeplug, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    Codeplug_to_anytone_csv(codeplug, tmp_path, models=["878_1_21"])
    with (tmp_path / "878_1_21" / "Channel.CSV").open() as f:
        assert [r["Channel Name"] for r in csv.DictReader(f)] == ["FM Rptr"]

    Codeplug_to_gb3gf_opengd77_csv(codeplug, tmp_path)
    with (tmp_path / "Channels.csv").open() as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert [r["Channel Name"] for r in rows] == ["FM Rptr"]

    editcp = json.loads(Codeplug_to_json(codeplug))
    assert [ch["Name"] for ch in editcp["Channels"]] == ["FM Rptr"]
    assert [zn["Name"] for zn in editcp["Zones"]] == ["Local"]

    dmrconfig = "\n".join(Dmrconfig_Codeplug.from_codeplug(codeplug).render())
    assert "FM_Rptr" in dmrconfig
    assert "YSF" not in dmrconfig

    assert "YSF Rptr, YSF Listen" in caplog.text
