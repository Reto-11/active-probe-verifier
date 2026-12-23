import random
import re

import pytest

from icecream import ic

f = ic.timer.format_duration


def old_format(seconds):
    if seconds < 1e-6:
        return f"{seconds * 1e9:.2f}ns"
    if seconds < 1e-3:
        return f"{seconds * 1e6:.2f}us"
    if seconds < 1:
        return f"{seconds * 1e3:.2f}ms"
    if seconds < 60:
        return f"{seconds:.2f}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m {seconds % 60:.2f}s"
    return f"{int(seconds // 3600)}h {int((seconds % 3600) // 60)}m {seconds % 60:.2f}s"


SMALL = re.compile(r"^(\d+\.\d\d)(ns|us|ms)$")
SEC = re.compile(r"^(\d+\.\d\d)s$")
MIN = re.compile(r"^(\d+)m (\d+\.\d\d)s$")
HOUR = re.compile(r"^(\d+)h (\d+)m (\d+\.\d\d)s$")

UNIT_SCALE = {"ns": 1e-9, "us": 1e-6, "ms": 1e-3}


def check_invariant(seconds, out):
    m = SMALL.match(out)
    if m:
        assert float(m.group(1)) < 1000
        assert float(m.group(1)) * UNIT_SCALE[m.group(2)] == pytest.approx(
            seconds, rel=1e-2, abs=1e-12
        )
        return
    m = SEC.match(out)
    if m:
        assert 1 <= float(m.group(1)) < 60
        assert float(m.group(1)) == pytest.approx(seconds, abs=0.006)
        return
    m = MIN.match(out)
    if m:
        mins, secs = int(m.group(1)), float(m.group(2))
        assert 1 <= mins < 60
        assert 0 <= secs < 60
        assert mins * 60 + secs == pytest.approx(seconds, abs=0.006)
        return
    m = HOUR.match(out)
    assert m, f"unrecognised format: {out!r}"
    h, mi, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    assert h >= 1
    assert 0 <= mi < 60
    assert 0 <= s < 60
    assert h * 3600 + mi * 60 + s == pytest.approx(seconds, abs=0.006)


# ---- reported cases ----

def test_reported_seconds_to_minute():
    assert f(59.999) == "1m 0.00s"


def test_reported_ms_to_s():
    assert f(0.9999996) == "1.00s"


# ---- each unit step rolls over ----

def test_ns_to_us():
    assert f(9.999999e-7) == "1.00us"


def test_ns_to_us_closer():
    assert f(9.9999951e-7) == "1.00us"


def test_us_to_ms():
    assert f(0.0009999996) == "1.00ms"


def test_us_to_ms_other():
    assert f(0.00099999) == "1.00ms"


def test_ms_to_s_other():
    assert f(0.99999) == "1.00s"


def test_s_to_min():
    assert f(59.9951) == "1m 0.00s"


def test_s_to_min_close():
    assert f(59.99999) == "1m 0.00s"


def test_min_to_next_min():
    assert f(119.999) == "2m 0.00s"


def test_min_to_next_min_mid():
    assert f(299.9999) == "5m 0.00s"


def test_min_to_hour():
    assert f(3599.999) == "1h 0m 0.00s"


def test_min_to_hour_close():
    assert f(3599.99999) == "1h 0m 0.00s"


def test_hour_seconds_carry_to_minute():
    assert f(3659.999) == "1h 1m 0.00s"


def test_hour_carry_to_next_hour():
    assert f(7199.999) == "2h 0m 0.00s"


def test_large_hours_carry():
    assert f(359999.999) == "100h 0m 0.00s"


def test_hour_mid_carry():
    assert f(3600 + 29 * 60 + 59.9996) == "1h 30m 0.00s"


# ---- just below the rounding threshold stays in unit ----

def test_ns_stays():
    assert f(9.994e-7) == "999.40ns"


def test_us_stays():
    assert f(0.0009994) == "999.40us"


def test_ms_stays():
    assert f(0.9994) == "999.40ms"


def test_s_stays():
    assert f(59.994) == "59.99s"
    assert f(59.99) == "59.99s"


def test_min_stays():
    assert f(119.99) == "1m 59.99s"


def test_hour_stays():
    assert f(3599.99) == "59m 59.99s"
    assert f(7199.99) == "1h 59m 59.99s"


# ---- unchanged ordinary values ----

def test_ordinary_values():
    assert f(0.5) == "500.00ms"
    assert f(2.25) == "2.25s"
    assert f(5e-5) == "50.00us"
    assert f(1.25e-8) == "12.50ns"
    assert f(61.5) == "1m 1.50s"
    assert f(3725.25) == "1h 2m 5.25s"
    assert f(100000.0) == "27h 46m 40.00s"


def test_exact_boundaries():
    assert f(0) == "0.00ns"
    assert f(1e-6) == "1.00us"
    assert f(1e-3) == "1.00ms"
    assert f(1) == "1.00s"
    assert f(60) == "1m 0.00s"
    assert f(3600) == "1h 0m 0.00s"
    assert f(86400) == "24h 0m 0.00s"


def test_zero_and_tiny():
    assert f(0.0) == "0.00ns"
    assert f(1e-12) == "0.00ns"


def test_returns_str():
    assert isinstance(f(59.999), str)
    assert isinstance(f(1), str)


def test_int_input():
    assert f(5) == "5.00s"
    assert f(120) == "2m 0.00s"


# ---- sweeps ----

@pytest.mark.parametrize("exp", range(-9, 4))
def test_invariant_near_powers_of_ten(exp):
    base = 10.0 ** exp
    for eps in (1e-3, 1e-5, 1e-6, 1e-7, 1e-8, 1e-9):
        v = base * (1 - eps)
        check_invariant(v, f(v))


@pytest.mark.parametrize("limit", [1e-6, 1e-3, 1.0, 60.0, 120.0, 600.0, 3600.0, 7200.0, 86400.0])
def test_invariant_just_below_limit(limit):
    for eps in (1e-4, 1e-5, 1e-6, 1e-7, 1e-8, 1e-9, 1e-10):
        v = limit * (1 - eps)
        check_invariant(v, f(v))


def test_random_values_invariant():
    rnd = random.Random(1234)
    for _ in range(3000):
        v = 10 ** rnd.uniform(-10, 6)
        check_invariant(v, f(v))


def test_random_boundaryish_values_invariant():
    rnd = random.Random(99)
    for _ in range(3000):
        unit = rnd.choice([1e-6, 1e-3, 1, 60, 3600])
        k = rnd.choice([1, 1, 2, 5, 17, 59])
        v = unit * k - rnd.uniform(0, 1) * 10 ** rnd.uniform(-9, -3) * unit
        if v <= 0:
            continue
        check_invariant(v, f(v))


def test_unchanged_for_non_boundary_values():
    rnd = random.Random(7)
    checked = 0
    for _ in range(4000):
        v = 10 ** rnd.uniform(-10, 6)
        old = old_format(v)
        if re.search(r"(^|\s)(1000\.00|60\.00)", old):
            continue
        assert f(v) == old, v
        checked += 1
    assert checked > 3000


# ---- via the public timer usage ----

def test_context_manager_output_is_well_formed():
    out = []
    ic.configureOutput(outputFunction=out.append)
    try:
        with ic.timer:
            pass
    finally:
        ic.configureOutput(outputFunction=ic._pairDelimiter and None or None) if False else None
        ic.configureOutput(outputFunction=print)
    assert len(out) == 1
    assert re.match(r"^\d+\.\d\d(ns|us|ms|s)$", out[0])
    check_invariant(0.0, "0.00ns")
