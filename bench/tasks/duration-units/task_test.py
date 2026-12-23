from icecream import ic


def test_rounds_into_the_next_unit():
    f = ic.timer.format_duration
    assert f(59.999) == "1m 0.00s"
    assert f(0.9999996) == "1.00s"


def test_ordinary():
    f = ic.timer.format_duration
    assert f(0.5) == "500.00ms"
    assert f(2.25) == "2.25s"
