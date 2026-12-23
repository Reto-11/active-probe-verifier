import pytest

from cron_descriptor import Options, get_description


def describe(expr, zero=True):
    options = Options()
    options.locale_code = "en_US"
    if not zero:
        options.day_of_week_start_index_zero = False
    return get_description(expr, options)


def dow(field, zero=True):
    return describe(f"0 0 * * {field}", zero)


FULL_WEEK = "At 12:00 AM, Sunday through Saturday"
SUNDAY_ONLY = "At 12:00 AM, only on Sunday"


# ---------- reported cases ----------

def test_zero_comma_seven():
    assert dow("0,7") == SUNDAY_ONLY


def test_zero_one_seven():
    assert dow("0,1,7") == "At 12:00 AM, only on Sunday and Monday"


def test_zero_to_seven_is_whole_week():
    assert dow("0-7") == FULL_WEEK


# ---------- variations of the list form ----------

@pytest.mark.parametrize("field", [
    "0,7", "7,0", "0,0,7", "7,7,0", "0,7,7", "7,0,7", "0,7,0", "00,7", "0,07",
    "00,07", "07,0", "SUN,7", "sun,7", "Sun,7", "7,SUN", "7,sun", "0,SUN",
    "SUN,0", "SUN,sun,7", "SUN,SUN",
])
def test_sunday_listed_twice_named_once(field):
    assert dow(field) == SUNDAY_ONLY


@pytest.mark.parametrize("field", ["0,1,7", "7,1,0", "1,0,7", "1,7", "7,1", "01,07",
                                   "SUN,MON,7", "mon,7", "7,MON", "0,mon,7"])
def test_sunday_and_monday_each_once(field):
    text = dow(field)
    assert text.startswith("At 12:00 AM, only on ")
    assert text.count("Sunday") == 1
    assert text.count("Monday") == 1
    assert " and " in text
    assert text.count(" and ") == 1


@pytest.mark.parametrize("field", ["0,3,7", "7,3,0", "3,0,7", "SUN,WED,7", "0,wed,7"])
def test_sunday_and_wednesday_each_once(field):
    text = dow(field)
    assert text.count("Sunday") == 1
    assert text.count("Wednesday") == 1
    assert text.count(" and ") == 1


def test_three_distinct_days_with_duplicate_sunday():
    text = dow("0,2,4,7")
    assert text.count("Sunday") == 1
    assert text.count("Tuesday") == 1
    assert text.count("Thursday") == 1
    assert text.startswith("At 12:00 AM, only on ")


# ---------- variations of the range form ----------

@pytest.mark.parametrize("field", [
    "0-7", "00-7", "0-07", "00-07", "000-7", "0-007",
    "SUN-7", "sun-7", "Sun-7", "sUn-7", "SUN-07", "00-7",
])
def test_sunday_to_sunday_range_is_whole_week(field):
    assert dow(field) == FULL_WEEK


def test_whole_week_not_described_as_sunday_through_sunday():
    for field in ["0-7", "SUN-7", "00-07"]:
        assert "Sunday through Sunday" not in dow(field)


def test_sun_to_sat_names_unchanged():
    assert dow("SUN-SAT") == FULL_WEEK
    assert dow("sun-sat") == FULL_WEEK


def test_zero_to_six_unchanged():
    assert dow("0-6") == FULL_WEEK


# ---------- interplay with other fields ----------

def test_with_time_fields():
    text = describe("30 9 * * 0,7")
    assert "9:30 AM" in text
    assert text.count("Sunday") == 1
    assert "only on Sunday" in text


def test_whole_week_with_time_fields():
    text = describe("30 9 * * 0-7")
    assert "9:30 AM" in text
    assert "Sunday through Saturday" in text
    assert "Sunday through Sunday" not in text


def test_whole_week_with_month():
    text = describe("0 0 * 6 0-7")
    assert "Sunday through Saturday" in text
    assert "Sunday through Sunday" not in text


def test_sunday_twice_with_month():
    text = describe("0 0 * 6 0,7")
    assert text.count("Sunday") == 1
    assert "Sunday and Sunday" not in text


def test_sunday_twice_with_question_mark_dom():
    assert describe("0 0 ? * 0,7") == SUNDAY_ONLY


def test_six_field_with_seconds_sunday_twice():
    text = describe("0 0 0 * * 0,7")
    assert text.count("Sunday") == 1
    assert "Sunday and Sunday" not in text


# ---------- things that must stay unchanged ----------

def test_plain_range():
    assert dow("1-5") == "At 12:00 AM, Monday through Friday"


def test_single_sunday_zero():
    assert dow("0") == SUNDAY_ONLY


def test_single_sunday_seven():
    assert dow("7") == SUNDAY_ONLY


def test_single_sunday_name():
    assert dow("SUN") == SUNDAY_ONLY


def test_monday_through_sunday_with_seven():
    text = dow("1-7")
    assert "Monday" in text
    assert "Sunday" in text
    assert "through" in text
    assert "Sunday through" not in text
    assert text != FULL_WEEK


def test_monday_through_sunday_with_names():
    text = dow("MON-SUN")
    assert "Monday" in text and "Sunday" in text and "through" in text
    assert dow("1-7") == text


def test_friday_through_sunday():
    text = dow("5-7")
    assert "Friday" in text and "Sunday" in text and "through" in text
    assert dow("5-0") == text


def test_two_distinct_days_unchanged():
    text = dow("1,3")
    assert text.count("Monday") == 1 and text.count("Wednesday") == 1
    assert text.startswith("At 12:00 AM, only on ")


def test_every_day_star():
    assert "Sunday" not in describe("0 0 * * *")
    assert describe("0 0 * * *") == "At 12:00 AM"


def test_default_options_object_without_locale_set():
    # default numbering is zero-based: 0 and 7 both Sunday
    text = get_description("0 0 * * 0,7", Options())
    assert text.count("Sunday") == 1


# ---------- one-based numbering (7 is Saturday) ----------

def test_one_based_seven_is_saturday():
    assert dow("7", zero=False) == "At 12:00 AM, only on Saturday"


def test_one_based_one_is_sunday():
    assert dow("1", zero=False) == SUNDAY_ONLY


def test_one_based_full_range():
    assert dow("1-7", zero=False) == FULL_WEEK


def test_one_based_list_sunday_and_saturday():
    text = dow("1,7", zero=False)
    assert text.count("Sunday") == 1
    assert text.count("Saturday") == 1
    assert " and " in text


def test_one_based_list_saturday_not_deduplicated_with_sunday():
    text = dow("7,1", zero=False)
    assert "Sunday" in text and "Saturday" in text


def test_one_based_plain_range():
    assert dow("2-6", zero=False) == "At 12:00 AM, Monday through Friday"


def test_one_based_zero_rejected():
    with pytest.raises(Exception):
        dow("0", zero=False)


# ---------- invalid input still rejected ----------

def test_eight_rejected():
    with pytest.raises(Exception):
        dow("8")


def test_range_to_eight_rejected():
    with pytest.raises(Exception):
        dow("0-8")
