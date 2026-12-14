"""
Anytone CSV output for the newer CPS versions.

Header strings below are copied from files exported by each CPS version.
"""
import csv

import pytest

import dzcb.anytone
import dzcb.model

CHANNEL_HEADER_578_1_21 = (
    "No.,Channel Name,Receive Frequency,Transmit Frequency,Channel Type,Transmit Power,"
    "Band Width,CTCSS/DCS Decode,CTCSS/DCS Encode,Contact,Contact Call Type,"
    "Contact TG/DMR ID,Radio ID,Busy Lock/TX Permit,Squelch Mode,Optional Signal,DTMF ID,"
    "2Tone ID,5Tone ID,PTT ID,Color Code,Slot,Scan List,Receive Group List,PTT Prohibit,"
    "Reverse,TDMA,TDMA Adaptive,AES Digital Encryption,Digital Encryption,"
    "Call Confirmation,Talk Around(Simplex),Work Alone,Custom CTCSS,2TONE Decode,Ranging,"
    "Simplex,APRS RX,Analog APRS PTT Mode,Digital APRS PTT Mode,APRS Report Type,"
    "Digital APRS Report Channel,Correct Frequency[Hz],SMS Confirmation,"
    "Exclude Channel From Roaming,DMR MODE,DataACK Disable,R5toneBot,R5ToneEot,Auto Scan,"
    "Send Talker Alias,ARC4,ex_emg_kind"
)
CHANNEL_HEADER_578_1_22 = (
    "No.,Channel Name,Receive Frequency,Transmit Frequency,Channel Type,Transmit Power,"
    "Band Width,CTCSS/DCS Decode,CTCSS/DCS Encode,Contact/TG,Contact/TG Call Type,"
    "Contact/TG TG/DMR ID,Radio ID,Busy Lock/TX Permit,Squelch Mode,Optional Signal,DTMF ID,"
    "2Tone ID,5Tone ID,PTT ID,Rx Color Code,Slot,Scan List,Receive Group List,PTT Prohibit,"
    "Reverse,TDMA,TDMA Adaptive,AES Digital Encryption,Digital Encryption,"
    "Call Confirmation,Talk Around(Simplex),Work Alone,Custom CTCSS,2TONE Decode,Ranging,"
    "Simplex,APRS RX,Analog APRS PTT Mode,Digital APRS PTT Mode,APRS Report Type,"
    "Digital APRS Report Channel,Correct Frequency[Hz],SMS Confirmation,"
    "Exclude Channel From Roaming,DMR MODE,DataACK Disable,R5toneBot,R5ToneEot,Auto Scan,"
    "Send Talker Alias,ARC4,ex_emg_kind,AnaAprsTxPath,TXCC"
)
CHANNEL_HEADER_878_4_00 = (
    "No.,Channel Name,Receive Frequency,Transmit Frequency,Channel Type,Transmit Power,"
    "Band Width,CTCSS/DCS Decode,CTCSS/DCS Encode,Contact,Contact Call Type,"
    "Contact TG/DMR ID,Radio ID,Busy Lock/TX Permit,Squelch Mode,Optional Signal,DTMF ID,"
    "2Tone ID,5Tone ID,PTT ID,RX Color Code,Slot,Scan List,Receive Group List,"
    "PTT Prohibit,Reverse,Simplex TDMA,Slot Suit,AES Digital Encryption,"
    "Digital Encryption,Call Confirmation,Talk Around(Simplex),Work Alone,Custom CTCSS,"
    "2TONE Decode,Ranging,Through Mode,APRS RX,Analog APRS PTT Mode,"
    "Digital APRS PTT Mode,APRS Report Type,Digital APRS Report Channel,"
    "Correct Frequency[Hz],SMS Confirmation,Exclude channel from roaming,DMR MODE,"
    "DataACK Disable,R5toneBot,R5ToneEot,Auto Scan,Ana Aprs Mute,Send Talker Alias,"
    "AnaAprsTxPath,ARC4,ex_emg_kind,TxCC"
)
CHANNEL_HEADER_890_1_05 = (
    "No.,Channel Name,Receive Frequency,Transmit Frequency,Channel Type,Transmit Power,"
    "Band Width,CTCSS/DCS Decode,CTCSS/DCS Encode,Contact/Talk Group,"
    "Contact/Talk Group Call Type,Contact/Talk Group TG/DMR ID,Radio ID,"
    "Busy Lock/TX Permit,Squelch Mode,Optional Signal,DTMF ID,2Tone ID,5Tone ID,PTT ID,"
    "RX Color Code,Slot,Scan List,Receive Group List,PTT Prohibit,Reverse,Digital Duplex,"
    "Slot Suit,AES Digital Encryption,Digital Encryption,Call Confirmation,"
    "Talk Around(Simplex),Work Alone,Custom CTCSS,2TONE Decode,Ranging,Idle TX,APRS RX,"
    "Analog APRS PTT Mode,Digital APRS PTT Mode,APRS Report Type,"
    "Digital APRS Report Channel,Correct Frequency[Hz],SMS Confirmation,"
    "Exclude channel from roaming,DMR MODE,DataACK Disable,R5toneBot,R5ToneEot,Auto Scan,"
    "Ana APRS Mute,Send Talker Alias DMR/NX,AnaAprsTxPath,ARC4,ex_emg_kind,Rpga_Mdc,"
    "DisturEn,DisturFreq,dmr_crc_ignore,compand,tx_talkalaes,dup_call,tx_int,BtRxState,"
    "idle_tx,nxdn_wn,NxdnRpga,nxdnSqCon,NxdnTxBusy,NxDnPttId,EnRan,DeRan,NxdnEncry,"
    "NxdnGroupId,NxdnIdNum,NxdnStateNum,txcc"
)
TALKGROUP_HEADER_578_1_21 = "No.,Radio ID,Name,City,State,Remarks,Call Type,Call Alert"
TALKGROUP_HEADER_878_890 = (
    "No.,Radio ID,Callsign,Name,City,State,Country,Remarks,Call Type,Call Alert"
)
ZONE_HEADER = (
    "No.,Zone Name,Zone Channel Member,Zone Channel Member RX Frequency,"
    "Zone Channel Member TX Frequency,A Channel,A Channel RX Frequency,"
    "A Channel TX Frequency,B Channel,B Channel RX Frequency,B Channel TX Frequency,"
    "Zone Hide "
)
def first_line(path):
    return path.read_text().splitlines()[0]


def read_rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize(
    "model_id,channel_header,talkgroup_file,talkgroup_header,zone_file",
    (
        ("578_1_21", CHANNEL_HEADER_578_1_21, "ContactTalkGroups.CSV", TALKGROUP_HEADER_578_1_21, "Zone.CSV"),
        ("578_1_22", CHANNEL_HEADER_578_1_22, "ContactTalkGroups.CSV", TALKGROUP_HEADER_878_890, "Zone.CSV"),
        ("878_4_00", CHANNEL_HEADER_878_4_00, "TalkGroups.CSV", TALKGROUP_HEADER_878_890, "Zone.CSV"),
        ("890_1_05", CHANNEL_HEADER_890_1_05, "DMRTalkGroups.CSV", TALKGROUP_HEADER_878_890, "DMRZone.CSV"),
    ),
)
def test_headers_match_cps_export(
    complex_codeplug, tmp_path, model_id, channel_header, talkgroup_file, talkgroup_header, zone_file
):
    dzcb.anytone.Codeplug_to_anytone_csv(complex_codeplug, tmp_path, models=[model_id])
    radio_dir = tmp_path / model_id
    assert first_line(radio_dir / "Channel.CSV") == channel_header
    assert first_line(radio_dir / talkgroup_file) == talkgroup_header
    assert first_line(radio_dir / zone_file) == ZONE_HEADER
    for row in read_rows(radio_dir / zone_file):
        assert row["Zone Hide "] == "0"


@pytest.mark.parametrize(
    "model_id,rx_cc,tx_cc",
    (
        ("578_1_22", "Rx Color Code", "TXCC"),
        ("878_4_00", "RX Color Code", "TxCC"),
        ("890_1_05", "RX Color Code", "txcc"),
    ),
)
def test_tx_color_code_follows_channel(complex_codeplug, tmp_path, model_id, rx_cc, tx_cc):
    dzcb.anytone.Codeplug_to_anytone_csv(complex_codeplug, tmp_path, models=[model_id])
    rows = read_rows(tmp_path / model_id / "Channel.CSV")
    digital = [r for r in rows if r["Channel Type"] == "D-Digital"]
    assert digital
    for row in digital:
        assert row[rx_cc] == row[tx_cc] == "1"


def test_890_excludes_220(tmp_path):
    channels = (
        dzcb.model.AnalogChannel("V", "146.520", "0"),
        dzcb.model.AnalogChannel("T", "223.500", "0"),
        dzcb.model.AnalogChannel("U", "446.000", "0"),
    )
    cp = dzcb.model.Codeplug(
        channels=channels, zones=(dzcb.model.Zone("Z", channels, channels),)
    )
    dzcb.anytone.Codeplug_to_anytone_csv(cp, tmp_path, models=["890_1_05", "578_1_21"])
    names_890 = {r["Channel Name"] for r in read_rows(tmp_path / "890_1_05" / "Channel.CSV")}
    names_578 = {r["Channel Name"] for r in read_rows(tmp_path / "578_1_21" / "Channel.CSV")}
    assert names_890 == {"V", "U"}
    assert names_578 == {"V", "T", "U"}


def test_890_1_03_alias():
    assert dzcb.anytone.SUPPORTED_RADIOS["890_1_03"] is dzcb.anytone.SUPPORTED_RADIOS["890_1_05"]


def test_talkgroup_metadata(complex_codeplug, tmp_path):
    def metadata(tg):
        return {"State": "WA", "Country": "United States", "Remarks": "r-" + tg.name}

    dzcb.anytone.Codeplug_to_anytone_csv(
        complex_codeplug,
        tmp_path,
        models=["578_1_21", "878_4_00", "878_1_21"],
        talkgroup_metadata=metadata,
    )
    rows_878 = read_rows(tmp_path / "878_4_00" / "TalkGroups.CSV")
    assert rows_878 and all(r["State"] == "WA" for r in rows_878)
    assert all(r["Country"] == "United States" for r in rows_878)
    assert all(r["Remarks"] == "r-" + r["Name"] for r in rows_878)
    rows_578 = read_rows(tmp_path / "578_1_21" / "ContactTalkGroups.CSV")
    assert "Country" not in rows_578[0]
    assert all(r["State"] == "WA" for r in rows_578)
    # legacy formats keep the 5 column layout
    assert first_line(tmp_path / "878_1_21" / "TalkGroups.CSV") == (
        "No.,Radio ID,Name,Call Type,Call Alert"
    )
