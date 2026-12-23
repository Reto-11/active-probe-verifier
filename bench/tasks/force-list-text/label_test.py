import pytest
from xmltodict import parse, unparse

DOCS = [
    '<item id="1">Tea &amp; coffee</item>',
    '<a x="1">t<b y="2">u</b></a>',
    '<a><b k="1">one</b><b k="2">two</b><c><d e="f">deep &lt;text&gt;</d></c></a>',
    '<a x="1">[1, 2]</a>',
    "<a x=\"1\">['quoted']</a>",
    '<a x="1">caf\u00e9 \u20ac</a>',
    '<a x="1">it\'s "quoted"</a>',
    '<a x="1">a, b, c</a>',
    '<a x="1">line one\nline two \\n \\ end</a>',
]


@pytest.mark.parametrize("key", ["#text", "_text", "value"])
@pytest.mark.parametrize("xml", DOCS)
def test_s1_round_trip(xml, key):
    d = parse(xml, force_list=True, cdata_key=key)
    out = unparse(d, full_document=False, cdata_key=key)
    assert parse(out) == parse(xml)
    if xml.count("<b") == 0:
        assert out == xml


def test_s1_input_is_not_changed():
    d = parse(DOCS[0], force_list=True)
    unparse(d)
    assert d == {"item": [{"@id": "1", "#text": ["Tea & coffee"]}]}


@pytest.mark.parametrize("bad", ["bad\x00text", "\x0b", "a\ud800b"])
def test_s2_still_checked(bad):
    with pytest.raises(ValueError):
        unparse({"item": {"#text": [bad]}})
    with pytest.raises(ValueError):
        unparse({"item": {"#text": bad}})


@pytest.mark.parametrize("value, text", [("t", "t"), (5, "5"), (1.5, "1.5"), (True, "true"), (False, "false"), (0, "0"), (0.0, "0.0"), ("", ""), (None, ""), ("['x']", "['x']"), ("[a]", "[a]")])
def test_s3_plain(value, text):
    assert unparse({"a": {"@x": "1", "#text": value}}, full_document=False) == f'<a x="1">{text}</a>'


def test_s3_repeated_elements():
    assert unparse({"r": {"a": ["one", "two"], "b": ["three"]}}, full_document=False) == "<r><a>one</a><a>two</a><b>three</b></r>"
