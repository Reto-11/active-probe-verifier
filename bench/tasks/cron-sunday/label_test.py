import pytest
from cron_descriptor import Options, get_description


def desc(dow, zero=True):
    o = Options()
    o.locale_code = "en_US"
    o.day_of_week_start_index_zero = zero
    return get_description("0 0 * * " + dow, o)


@pytest.mark.parametrize("dow, days", [
    ("0,7", "Sunday"), ("7,0", "Sunday"), ("SUN,7", "Sunday"), ("sun,7", "Sunday"), ("7,SUN", "Sunday"),
    ("0,1,7", "Sunday and Monday"), ("0,3,7", "Sunday and Wednesday"), ("SUN,MON,7", "Sunday and Monday"),
    ("0,1,2,7", "Sunday, Monday, and Tuesday"),
])
def test_s1_named_once(dow, days):
    assert desc(dow) == "At 12:00 AM, only on " + days


@pytest.mark.parametrize("dow", ["0-7", "SUN-7", "sun-7", "Sun-7", "00-7", "0-07", "00-07", "sun-07"])
def test_s2_whole_week(dow):
    assert desc(dow) == "At 12:00 AM, Sunday through Saturday"


@pytest.mark.parametrize("dow, tail", [
    ("1-7", "Monday through Sunday"), ("1-5", "Monday through Friday"), ("0-6", "Sunday through Saturday"),
    ("0-3", "Sunday through Wednesday"), ("7", "only on Sunday"), ("0", "only on Sunday"), ("1,2", "only on Monday and Tuesday"),
    ("5-7", "Friday through Sunday"), ("6,7", "only on Saturday and Sunday"), ("MON-FRI", "Monday through Friday"),
    ("1,3,5", "only on Monday, Wednesday, and Friday"), ("FRI,SAT", "only on Friday and Saturday"),
])
def test_s3_default_numbering_unchanged(dow, tail):
    assert desc(dow) == "At 12:00 AM, " + tail


@pytest.mark.parametrize("dow, tail", [
    ("1-7", "Sunday through Saturday"), ("1,7", "only on Sunday and Saturday"), ("7", "only on Saturday"), ("1", "only on Sunday"),
    ("2-7", "Monday through Saturday"), ("2-6", "Monday through Friday"), ("SUN-7", "Sunday through Saturday"), ("SUN,7", "only on Sunday and Saturday"),
])
def test_s3_other_numbering_unchanged(dow, tail):
    assert desc(dow, zero=False) == "At 12:00 AM, " + tail
