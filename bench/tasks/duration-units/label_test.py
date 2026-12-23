import pytest
from icecream import ic


@pytest.mark.parametrize("seconds, text", [
    (0.9999996, "1.00s"), (0.99999999, "1.00s"), (0.0009999996, "1.00ms"), (0.00099999999, "1.00ms"),
    (9.99999999e-7, "1.00us"), (9.99999e-7, "1.00us"), (59.999, "1m 0.00s"), (59.9999, "1m 0.00s"),
    (119.996, "2m 0.00s"), (179.999, "3m 0.00s"), (3539.9999, "59m 0.00s"), (3599.999, "1h 0m 0.00s"),
    (3599.9999, "1h 0m 0.00s"), (3659.999, "1h 1m 0.00s"), (7199.999, "2h 0m 0.00s"), (7259.9999, "2h 1m 0.00s"),
    (86399.999, "24h 0m 0.00s"),
])
def test_s1_s2_carry(seconds, text):
    assert ic.timer.format_duration(seconds) == text


@pytest.mark.parametrize("seconds, text", [
    (5e-9, "5.00ns"), (9.98e-7, "998.00ns"), (1e-6, "1.00us"), (2.5e-6, "2.50us"), (9.98e-4, "998.00us"),
    (1e-3, "1.00ms"), (0.5, "500.00ms"), (0.998, "998.00ms"), (1, "1.00s"), (1.5, "1.50s"), (59.5, "59.50s"),
    (59.98, "59.98s"), (60, "1m 0.00s"), (61.25, "1m 1.25s"), (119.5, "1m 59.50s"), (3599.5, "59m 59.50s"),
    (3600, "1h 0m 0.00s"), (3661.5, "1h 1m 1.50s"), (7325.75, "2h 2m 5.75s"), (0, "0.00ns"),
])
def test_s3_unchanged(seconds, text):
    assert ic.timer.format_duration(seconds) == text
