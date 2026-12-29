"""Tests for rc_auto_decode() refusing codes that drop part of the signal."""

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
pulse = sys.modules["pulse"]


# Issue #11: an A/C remote sending a 35-bit NEC-like frame, a 20 ms gap and
# 32 more bits. Its start used to decode as nec-ext with the rest dropped.
AC_TWO_PART_RAW = (
    "9011,4498,677,1693,643,587,649,562,673,1692,652,586,644,592,644,564,672,564,"
    "681,558,672,564,670,569,670,1662,677,559,680,585,653,586,642,568,670,596,641,"
    "561,675,590,645,592,646,563,673,562,676,1664,672,591,652,557,673,584,653,562,"
    "677,587,652,1657,674,563,674,1664,674,564,677,558,672,1666,673,570,667,20027,"
    "641,565,680,1657,672,569,667,600,639,590,649,558,672,564,672,564,680,558,672,"
    "564,679,585,649,589,649,586,644,1670,669,569,667,564,673,572,667,562,677,558,"
    "672,565,672,564,672,564,672,566,670,563,678,589,649,559,673,598,639,562,672,"
    "1695,644,565,672,1663,673,1689,652"
)

# Issue #21: an HDMI matrix only reacts to the NEC frame together with the
# NEC repeat code that follows it.
NEC_WITH_REPEAT_CODE_RAW = (
    "9061,4531,578,578,578,578,578,578,578,578,578,578,578,578,578,578,578,578,"
    "578,1676,578,1676,578,1676,578,1676,578,1676,578,1676,578,1676,578,1676,578,"
    "1676,578,578,578,578,578,1676,578,578,578,578,578,578,578,578,578,578,578,"
    "1676,578,1676,578,578,578,1676,578,1676,578,1676,578,1676,578,39559,9061,"
    "2219,578"
)


def parse_raw(s):
    return [int(v) for v in s.split(",")]


def repeat(frame, times, gap=40000):
    values = []
    for _ in range(times):
        if values:
            values.append(gap)
        values += frame
    return values


def test_long_nec_timed_frame_is_kept_raw():
    """Issue #26: a 104-bit A/C frame starts like NEC42 and used to decode as
    nec42-ext, so different A/C commands collapsed into one code."""
    def aux_frame(fan):
        data = [0xC3, 0x07, 0xE0, 0x00, 0x08, fan, 0x00, 0x60, 0x00, 0x20, 0x00, 0x00, 0x13]
        return pulse.distance_encode(data, 9000, 4500, 560, 560, 1690)

    off = aux_frame(0x00)
    fan_high = aux_frame(0x20)

    decoded_off = rc_encoder.rc_auto_decode(off)
    decoded_fan_high = rc_encoder.rc_auto_decode(fan_high)

    assert decoded_off.startswith("raw:")
    assert decoded_fan_high.startswith("raw:")
    assert decoded_off != decoded_fan_high


def test_two_part_ac_frame_with_unknown_checksum_is_kept_raw():
    """A valid frame of this kind is Gree, see test_gree.py."""
    values = parse_raw(AC_TWO_PART_RAW)
    assert values[-2] > 1000
    values[-2] = 560  # flip the last bit, which belongs to the checksum
    assert rc_encoder.rc_auto_decode(values) == "raw:" + ",".join(map(str, values))


def test_nec_frame_followed_by_repeat_code_is_kept_raw():
    values = parse_raw(NEC_WITH_REPEAT_CODE_RAW)
    assert rc_encoder.rc_auto_decode(values) == "raw:" + NEC_WITH_REPEAT_CODE_RAW


@pytest.mark.parametrize("code", [
    "nec:addr=0x12,cmd=0x34",
    "nec-ext:addr=0x1234,cmd=0x5678",
    "nec42-ext:addr=0x123456,cmd=0x1234",
    "rc5:addr=0x05,cmd=0x0C",
    "rc6:addr=0x00,cmd=0x0C",
    "samsung32:addr=0x07,cmd=0x02",
    "rca:addr=0x0F,cmd=0x54",
    "midea:a=0xBF,b=0xD0",
])
@pytest.mark.parametrize("times", [1, 2, 3])
def test_repeated_frames_still_decode(code, times):
    frame = rc_encoder.rc_auto_encode(code)
    assert rc_encoder.rc_auto_decode(repeat(frame, times)) == code


def test_rc5_frames_with_different_toggle_lengths_still_decode():
    frame_0 = rc_encoder.rc5_encode(0x10, 0x00, toggle=0)
    frame_1 = rc_encoder.rc5_encode(0x10, 0x00, toggle=1)
    assert len(frame_0) != len(frame_1)

    for first, second in ((frame_0, frame_1), (frame_1, frame_0)):
        assert rc_encoder.rc_auto_decode(first + [90000] + second) == "rc5:addr=0x10,cmd=0x00"


@pytest.mark.parametrize("toggle", [0, 1])
def test_rc5_encode_round_trips_every_command(toggle):
    for cmd in range(0x80):
        frame = rc_encoder.rc5_encode(0x05, cmd, toggle=toggle)
        assert rc_encoder.rc5_decode(frame) == f"addr=0x05,cmd=0x{cmd:02X}"


def test_pioneer_decode_reads_the_command_byte():
    frame = rc_encoder.pioneer_encode(0xAA, 0x1C)
    assert rc_encoder.pioneer_decode(frame) == "addr=0xAA,cmd=0x1C"


def test_repeated_ac_frame_decodes_as_double():
    frame = rc_encoder.rc_auto_encode("ac:addr=0x12,cmd=0x1234")

    assert rc_encoder.rc_auto_decode(frame) == "ac:addr=0x12,cmd=0x1234"
    assert rc_encoder.rc_auto_decode(repeat(frame, 2, gap=560)) == "ac:addr=0x12,cmd=0x1234,double=1"
    assert rc_encoder.rc_auto_decode(repeat(frame, 3, gap=560)) == "ac:addr=0x12,cmd=0x1234,double=1"


def test_sirc_repeats_are_counted_not_dropped():
    frames = rc_encoder.rc_auto_encode("sirc20:addr=0x1B5A,cmd=0x15,rep=8")
    assert rc_encoder.rc_auto_decode(frames) == "sirc20:addr=0x1B5A,cmd=0x15,rep=8"


def test_short_trailing_glitch_is_ignored():
    frame = rc_encoder.rc_auto_encode("nec:addr=0x12,cmd=0x34")
    assert rc_encoder.rc_auto_decode(frame + [20000, 300]) == "nec:addr=0x12,cmd=0x34"


def test_decoding_does_not_advance_the_toggle():
    before = rc_encoder.global_toggle
    rc_encoder.rc_auto_decode(rc_encoder.rc5_encode(0x05, 0x0C, toggle=1))
    assert rc_encoder.global_toggle == before
