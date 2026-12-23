import types
import xmltodict


def test_s1_below_a_tuple():
    got = xmltodict.unparse({"r": {"i": ({"@n": "1", "#text": ["a"]}, {"@n": "2", "#text": ["b"]})}}, full_document=False)
    assert got == '<r><i n="1">a</i><i n="2">b</i></r>'


def test_s1_below_a_mapping_that_is_no_dict():
    assert xmltodict.unparse({"r": types.MappingProxyType({"#text": ["a"]})}, full_document=False) == "<r>a</r>"
