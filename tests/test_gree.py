"""Tests for the Gree AC protocol decoder/encoder."""

import importlib.util
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "custom_components" / "localtuya_rc"

for name in ("pulse", "manchester"):
    spec = importlib.util.spec_from_file_location(name, PKG_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules[name] = mod

spec = importlib.util.spec_from_file_location("rc_encoder", PKG_DIR / "rc_encoder.py")
rc_encoder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc_encoder)


# Captures from issue #11.
ON_RAW = (
    "9011,4498,677,1693,643,587,649,562,673,1692,652,586,644,592,644,564,672,564,681,"
    "558,672,564,670,569,670,1662,677,559,680,585,653,586,642,568,670,596,641,561,675"
    ",590,645,592,646,563,673,562,676,1664,672,591,652,557,673,584,653,562,677,587,65"
    "2,1657,674,563,674,1664,674,564,677,558,672,1666,673,570,667,20027,641,565,680,1"
    "657,672,569,667,600,639,590,649,558,672,564,672,564,680,558,672,564,679,585,649,"
    "589,649,586,644,1670,669,569,667,564,673,572,667,562,677,558,672,565,672,564,672"
    ",564,672,566,670,563,678,589,649,559,673,598,639,562,672,1695,644,565,672,1663,6"
    "73,1689,652"
)
OFF_RAW = (
    "9019,4491,677,1665,674,562,672,564,680,590,641,592,645,595,649,558,672,593,644,5"
    "92,644,592,649,558,680,1685,650,595,642,596,639,598,639,563,673,571,670,566,668,"
    "561,677,561,675,591,646,562,673,599,639,563,674,563,675,562,672,565,672,592,645,"
    "1689,651,558,680,1696,648,557,680,558,672,1702,639,559,680,19997,679,616,621,166"
    "5,671,1662,681,562,677,586,645,592,645,564,680,575,662,558,671,564,673,561,677,5"
    "60,679,558,679,558,680,558,681,1693,645,559,672,568,670,568,668,563,676,559,680,"
    "558,680,586,653,558,671,565,672,562,683,558,670,569,670,1664,681,1657,676,568,67"
    "0,1692,653,40020,9044,4465,678,1667,675,558,681,558,675,561,679,618,618,562,677,"
    "617,622,574,657,563,679,585,650,556,678,1662,681,558,681,558,672,620,616,560,678"
    ",592,643,563,680,616,615,563,680,558,680,558,680,615,615,564,672,565,680,557,672"
    ",564,675,619,617,592,645,1689,649,1664,680,558,672,624,613,1669,671,564,680,1999"
    "4,678,561,677,561,677,560,679,558,679,599,634,589,651,558,680,558,681,558,672,59"
    "2,653,558,671,565,672,564,671,563,675,562,677,561,677,558,680,558,672,622,617,56"
    "0,680,558,680,556,676,568,670,605,636,586,653,558,672,564,681,558,672,1661,679,1"
    "701,639,559,680,558,680,40015,9046,4468,677,589,649,588,648,569,670,560,677,560,"
    "676,567,670,596,641,562,676,560,677,621,615,560,674,570,667,564,677,586,651,561,"
    "677,590,650,558,672,593,645,592,645,591,645,562,677,586,653,556,675,561,677,591,"
    "649,587,646,594,642,568,670,560,676,1661,679,599,639,1696,640,598,641,1665,673,5"
    "92,644,20002,677,590,649,589,649,590,649,578,654,590,652,586,645,593,644,566,670"
    ",596,643,596,640,591,645,576,663,595,647,586,644,593,643,564,680,586,643,596,642"
    ",595,642,596,640,595,645,596,639,591,645,589,649,622,616,592,644,595,641,564,679"
    ",557,675,1663,680,590,649,1685,649"
)

ON_CODE = "gree:b1=0x09084050022000D0"
OFF_CODE = "gree:b1=0x01080050068000B0,b2=0x0108006000000030,b3=0x000000A0000000A0"


def parse_raw(s):
    return [int(v) for v in s.split(",")]


@pytest.mark.parametrize("raw, code", [(ON_RAW, ON_CODE), (OFF_RAW, OFF_CODE)])
def test_captures_decode_and_re_encode(raw, code):
    values = parse_raw(raw)
    assert rc_encoder.rc_auto_decode(values) == code

    encoded = rc_encoder.rc_auto_encode(code)
    assert len(encoded) == len(values)
    assert rc_encoder.rc_auto_decode(encoded) == code
    for sent, captured in zip(encoded, values):
        assert abs(sent - captured) <= max(120, captured * 0.05)


def test_every_data_bit_round_trips():
    for bit in range(64):
        if 4 <= bit < 8:
            continue  # checksum nibble
        frame = rc_encoder.gree_encode(b1=1 << bit)
        assert int(rc_encoder.gree_decode(frame)[3:], 16) & ~0xF0 == 1 << bit


def test_encode_recalculates_the_checksum():
    assert rc_encoder.gree_encode(b1=0x0908405002200000) == rc_encoder.rc_auto_encode(ON_CODE)


def test_trailing_gap_and_glitch_are_ignored():
    values = parse_raw(ON_RAW)
    assert rc_encoder.rc_auto_decode(values + [40000]) == ON_CODE
    assert rc_encoder.rc_auto_decode(values + [40000, 300]) == ON_CODE


@pytest.mark.parametrize("length", [143, 200, 278, 285, 418])
def test_capture_cut_inside_a_later_block_is_kept_raw(length):
    """A dropped partial block would make the learned command incomplete."""
    assert rc_encoder.rc_auto_decode(parse_raw(OFF_RAW)[:length]).startswith("raw:")


def test_corrupted_bit_is_kept_raw():
    values = parse_raw(ON_RAW)
    values[3] = 560 if values[3] > 1000 else 1690
    assert rc_encoder.rc_auto_decode(values).startswith("raw:")


@pytest.mark.parametrize("code", [
    "gree:b2=0x09084050022000D0",
    "gree:b1=0x09084050022000D0,b3=0x09084050022000D0",
    "gree:b1=0x109084050022000D0",
    "gree:b1=-1",
    "gree:b1=cool",
    "gree:mode=1",
])
def test_invalid_parameters_are_rejected(code):
    with pytest.raises(ValueError):
        rc_encoder.rc_auto_encode(code)
