from liquid import Liquid


def test_s4_allowed_str_format_attribute_returned():
    tpl = Liquid(
        "{{ (s | attr('format')) is none }}",
        from_file=False,
        mode="standard",
        sandboxed=True,
    )
    assert tpl.render(s="abc") == "False"
