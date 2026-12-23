import xmltodict


def test_forced_list_text_round_trip():
    xml = '<item id="1">Tea &amp; coffee</item>'
    d = xmltodict.parse(xml, force_list=True)
    assert xmltodict.unparse(d, full_document=False) == xml


def test_plain_text():
    assert xmltodict.unparse({"a": {"@x": "1", "#text": "t"}}, full_document=False) == '<a x="1">t</a>'
