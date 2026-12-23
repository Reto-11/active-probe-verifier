from cron_descriptor import Options, get_description

options = Options()
options.locale_code = "en_US"


def test_sunday_twice():
    assert get_description("0 0 * * 0,7", options) == "At 12:00 AM, only on Sunday"
    assert get_description("0 0 * * 0-7", options) == "At 12:00 AM, Sunday through Saturday"


def test_plain():
    assert get_description("0 0 * * 1-5", options) == "At 12:00 AM, Monday through Friday"
