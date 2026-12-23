from cron_descriptor import Options, get_description


def test_s3_repeated_other_day():
    o = Options()
    o.locale_code = "en_US"
    for dow in ("1,1", "MON,1"):
        assert get_description(f"0 0 * * {dow}", o) == "At 12:00 AM, only on Monday and Monday"
