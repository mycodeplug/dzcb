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


GPS_ROAMING_HEADER = (
    '"OnOff","Zone","Latitude Degree","North or South","Longtitude Degree",'
    '"East or West","Latitude Minute","Latitude Minute1","Longtitude Minute",'
    '"Longtitude Minute1","Radius(Meter)"'
)


def test_gps_roaming(complex_codeplug, tmp_path):
    points = [
        ("Z_A", 47.6062, -122.3321, 40000),
        ("not a zone", 46.0, -119.0, 1000),
    ]
    dzcb.anytone.Codeplug_to_anytone_csv(
        complex_codeplug, tmp_path, models=["578_1_21", "878_1_21"], gps_roaming=points
    )
    path = tmp_path / "578_1_21" / "GPSRoaming.CSV"
    assert first_line(path) == GPS_ROAMING_HEADER
    rows = read_rows(path)
    assert len(rows) == dzcb.anytone.GPS_ROAMING_ROWS
    zone_names = [z.name for z in complex_codeplug.zones]
    assert rows[0]["OnOff"] == "1"
    assert rows[0]["Zone"] == str(zone_names.index("Z_A"))
    assert rows[0]["Latitude Degree"] == "47"
    assert rows[0]["North or South"] == "0"
    assert rows[0]["Longtitude Degree"] == "122"
    assert rows[0]["East or West"] == "1"
    assert rows[0]["Latitude Minute"] == "36.00"
    assert rows[0]["Latitude Minute1"] == "37.00"
    assert rows[0]["Radius(Meter)"] == "40000"
    assert all(r["OnOff"] == "0" for r in rows[1:])
    # legacy formats don't get a GPS roaming file
    assert not (tmp_path / "878_1_21" / "GPSRoaming.CSV").exists()


@pytest.mark.parametrize(
    "lat,lon,expected",
    (
        # entered in CPS 1.06 as 47 36.50 N, 122 19.75 W and exported
        (47 + 36.5 / 60, -(122 + 19.75 / 60), ("47", "0", "36.00", "50.00", "122", "1", "19.00", "75.00")),
        # 47.61 N = 47 deg 36.60 min; 122.25 W = 122 deg 15.00 min
        (47.61, -122.25, ("47", "0", "36.00", "60.00", "122", "1", "15.00", "00.00")),
        # 47.6062 N = 47 deg 36.372 min, rounded to hundredths
        (47.6062, -122.3321, ("47", "0", "36.00", "37.00", "122", "1", "19.00", "93.00")),
        # just under a whole degree rounds up to it, never to 60 minutes
        (47.9999999, -121.9999999, ("48", "0", "00.00", "00.00", "122", "1", "00.00", "00.00")),
    ),
)
def test_gps_roaming_minutes(lat, lon, expected):
    row = dzcb.anytone.GPSRoaming_to_dict(0, lat, lon, 1000)
    assert (
        row["Latitude Degree"],
        row["North or South"],
        row["Latitude Minute"],
        row["Latitude Minute1"],
        row["Longtitude Degree"],
        row["East or West"],
        row["Longtitude Minute"],
        row["Longtitude Minute1"],
    ) == expected


@pytest.mark.parametrize(
    "model_id,slots,empty_zone",
    # as exported by 578 CPS 1.22, 878 CPS 4.00 and 890 CPS 1.05
    (("578_1_22", 16, "0"), ("878_4_00", 32, "255"), ("890_1_05", 16, "0")),
)
def test_gps_roaming_slots(complex_codeplug, tmp_path, model_id, slots, empty_zone):
    dzcb.anytone.Codeplug_to_anytone_csv(
        complex_codeplug,
        tmp_path,
        models=[model_id],
        gps_roaming=[("Z_A", 47.6, -122.3, 1000)],
    )
    rows = read_rows(tmp_path / model_id / "GPSRoaming.CSV")
    assert len(rows) == 32
    assert rows[0]["OnOff"] == "1"
    assert all(r["OnOff"] == "0" and r["Zone"] == empty_zone for r in rows[1:slots])
    filler = rows[slots:]
    assert all(set(r.values()) <= {"255", "255.00", "33488895"} for r in filler)
    assert len(filler) == 32 - slots


def test_gps_roaming_truncates_to_slots(complex_codeplug, tmp_path):
    points = [("Z_A", 47.0, -122.0, 1000)] * 20
    dzcb.anytone.Codeplug_to_anytone_csv(
        complex_codeplug, tmp_path, models=["578_1_22"], gps_roaming=points
    )
    rows = read_rows(tmp_path / "578_1_22" / "GPSRoaming.CSV")
    assert sum(r["OnOff"] == "1" for r in rows) == 16


def test_gps_roaming_caps_radius(complex_codeplug, tmp_path, caplog):
    # 50 miles wraps to 14931 m in the radio's 16 bit field
    dzcb.anytone.Codeplug_to_anytone_csv(
        complex_codeplug,
        tmp_path,
        models=["890_1_05"],
        gps_roaming=[("Z_A", 48.42, -122.33, 80467), ("Z_A", 47.6, -122.3, 48280)],
    )
    rows = read_rows(tmp_path / "890_1_05" / "GPSRoaming.CSV")
    assert [r["Radius(Meter)"] for r in rows[:2]] == ["65535", "48280"]
    assert "exceeds the radio limit" in caplog.text
