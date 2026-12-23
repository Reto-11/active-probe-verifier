from liquid import Liquid


def test_s4_allowed_attribute_of_mapping_returned():
    tpl = Liquid(
        "{{ (d | attr('keys')) is none }}",
        from_file=False,
        mode="standard",
        sandboxed=True,
    )
    assert tpl.render(d={"a": 1}) == "False"
