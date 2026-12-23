from icecream import ic


def test_s3_sixty_of_a_small_unit():
    f = ic.timer.format_duration
    assert [f(0.06), f(6e-5), f(6e-8)] == ["60.00ms", "60.00us", "60.00ns"]
