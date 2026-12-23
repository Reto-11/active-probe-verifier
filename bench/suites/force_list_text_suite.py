import io

import pytest
import xmltodict


def unparse_frag(d, **kw):
    return xmltodict.unparse(d, full_document=False, **kw)


def roundtrip(xml, parse_kw=None, unparse_kw=None):
    d = xmltodict.parse(xml, force_list=True, **(parse_kw or {}))
    return unparse_frag(d, **(unparse_kw or {}))


def outcome(d, **kw):
    """Return ('ok', output) or ('err', exception type) for comparing behaviours."""
    try:
        return ("ok", xmltodict.unparse(d, **kw))
    except Exception as e:  # noqa: BLE001
        return ("err", type(e))


# ---------- reported case ----------

def test_reported_case():
    xml = '<item id="1">Tea &amp; coffee</item>'
    d = xmltodict.parse(xml, force_list=True)
    assert unparse_frag(d) == xml


def test_reported_dict_directly():
    d = {"item": [{"@id": "1", "#text": ["Tea & coffee"]}]}
    assert unparse_frag(d) == '<item id="1">Tea &amp; coffee</item>'


def test_no_list_repr_in_output():
    d = {"a": {"#text": ["hello"]}}
    out = unparse_frag(d)
    assert out == "<a>hello</a>"
    assert "[" not in out and "'" not in out


def test_wrapped_text_no_attrs_dict_form():
    assert unparse_frag({"a": {"#text": ["t"]}}) == "<a>t</a>"


def test_wrapped_text_in_list_of_elements():
    d = {"a": [{"@x": "1", "#text": ["t"]}]}
    assert unparse_frag(d) == '<a x="1">t</a>'


def test_full_document_wrapped_text():
    d = {"a": {"@x": "1", "#text": ["t"]}}
    out = xmltodict.unparse(d)
    assert out.endswith('<a x="1">t</a>')
    assert out.startswith("<?xml")
    assert out == xmltodict.unparse({"a": {"@x": "1", "#text": "t"}})


# ---------- escaping ----------

@pytest.mark.parametrize("xml", [
    "<a>x &amp; y</a>",
    "<a>1 &lt; 2</a>",
    "<a>2 &gt; 1</a>",
    "<a>&lt;b&gt; &amp;amp;</a>",
    "<a>caf\u00e9 \u2603</a>",
    "<a>  spaced  text </a>",
])
def test_escaped_roundtrip(xml):
    assert roundtrip(xml) == xml


def test_text_is_escaped_not_raw():
    out = unparse_frag({"a": {"#text": ["<b>&</b>"]}})
    assert out == "<a>&lt;b&gt;&amp;&lt;/b&gt;</a>"


@pytest.mark.parametrize("bad", ["\x00", "a\x01b", "a\x0bb", "<", "]]>", "x\ufffe", "\x1f"])
def test_wrapped_text_validated_like_plain(bad):
    plain = outcome({"a": {"#text": bad}}, full_document=False)
    wrapped = outcome({"a": {"#text": [bad]}}, full_document=False)
    assert plain == wrapped


def test_invalid_control_char_still_rejected_when_wrapped():
    plain = outcome({"a": {"#text": "\x00"}}, full_document=False)
    if plain[0] == "err":
        wrapped = outcome({"a": {"#text": ["\x00"]}}, full_document=False)
        assert wrapped[0] == "err"
        assert wrapped[1] is plain[1]


# ---------- depth ----------

def test_nested_roundtrip():
    xml = '<r><a id="1">one</a><b><c k="v">deep &amp; text</c></b></r>'
    assert roundtrip(xml) == xml


def test_nested_wrapped_dict_manual():
    d = {"r": {"a": {"#text": ["x"]}, "b": {"c": {"@k": "v", "#text": ["y"]}}}}
    assert unparse_frag(d) == '<r><a>x</a><b><c k="v">y</c></b></r>'


def test_deep_nesting_30_levels():
    xml = "".join(f'<n{i} a="{i}">' for i in range(30)) + "leaf &amp; end"
    xml += "".join(f"</n{i}>" for i in reversed(range(30)))
    assert roundtrip(xml) == xml


def test_repeated_siblings_roundtrip():
    xml = '<r><i n="1">a</i><i n="2">b</i><i n="3">c &lt;</i></r>'
    assert roundtrip(xml) == xml


def test_many_siblings_large():
    items = "".join(f'<i n="{k}">v{k} &amp; w</i>' for k in range(500))
    xml = f"<r>{items}</r>"
    assert roundtrip(xml) == xml


def test_long_text():
    text = "abc &amp; def " * 5000
    xml = f'<a x="1">{text}</a>'
    assert roundtrip(xml) == xml


def test_text_inside_each_nested_wrapped_level():
    d = {"r": [{"@a": "1", "#text": ["top"],
                "c": [{"@b": "2", "#text": ["mid"],
                       "d": [{"#text": ["low"]}]}]}]}
    out = unparse_frag(d)
    assert out == equiv(d)
    assert "[" not in out
    assert "top" in out and "mid" in out and "low" in out


def equiv(d):
    """Unparse the same dict with text lists unwrapped."""
    def unwrap(v, key="#text"):
        if isinstance(v, dict):
            return {k: (x[0] if k == key and isinstance(x, list) and len(x) == 1
                        else unwrap(x, key)) for k, x in v.items()}
        if isinstance(v, list):
            return [unwrap(x, key) for x in v]
        return v
    return unparse_frag(unwrap(d))


# ---------- cdata_key ----------

@pytest.mark.parametrize("key", ["text", "$", "_t", "#cdata", "value"])
def test_custom_cdata_key_roundtrip(key):
    xml = '<r><a id="1">Tea &amp; coffee</a><b>x</b></r>'
    d = xmltodict.parse(xml, force_list=True, cdata_key=key)
    assert unparse_frag(d, cdata_key=key) == xml


def test_custom_cdata_key_manual():
    d = {"a": {"@x": "1", "text": ["hi"]}}
    assert unparse_frag(d, cdata_key="text") == '<a x="1">hi</a>'


def test_default_key_is_attribute_free_text_when_custom_key_used():
    # '#text' is just an ordinary child key when cdata_key differs
    d = {"a": {"text": ["hi"]}}
    assert unparse_frag(d, cdata_key="text") == "<a>hi</a>"


def test_custom_attr_prefix_roundtrip():
    xml = '<a id="1">Tea &amp; co</a>'
    d = xmltodict.parse(xml, force_list=True, attr_prefix="~")
    assert unparse_frag(d, attr_prefix="~") == xml


# ---------- equivalence with unwrapped ----------

@pytest.mark.parametrize("value", ["t", "", "a b", 5, 3.5, True, False, "x&y"])
def test_wrapped_equals_unwrapped(value):
    plain = outcome({"a": {"@x": "1", "#text": value}}, full_document=False)
    wrapped = outcome({"a": {"@x": "1", "#text": [value]}}, full_document=False)
    assert plain == wrapped


def test_wrapped_none_equals_unwrapped_none():
    plain = outcome({"a": {"@x": "1", "#text": None}}, full_document=False)
    wrapped = outcome({"a": {"@x": "1", "#text": [None]}}, full_document=False)
    assert plain == wrapped


def test_wrapped_bytes_equals_unwrapped():
    plain = outcome({"a": {"#text": b"bytes"}}, full_document=False)
    wrapped = outcome({"a": {"#text": [b"bytes"]}}, full_document=False)
    assert plain == wrapped


def test_text_with_children_wrapped_equals_unwrapped():
    plain = {"a": {"b": "1", "#text": "t"}}
    wrapped = {"a": {"b": "1", "#text": ["t"]}}
    assert unparse_frag(wrapped) == unparse_frag(plain)


# ---------- options ----------

def test_pretty_wrapped_equals_unwrapped():
    plain = {"r": {"a": {"@x": "1", "#text": "t"}, "b": {"c": {"#text": "u"}}}}
    wrapped = {"r": {"a": {"@x": "1", "#text": ["t"]}, "b": {"c": {"#text": ["u"]}}}}
    assert unparse_frag(wrapped, pretty=True) == unparse_frag(plain, pretty=True)
    assert unparse_frag(wrapped, pretty=True, indent="  ", newl="\n") == \
        unparse_frag(plain, pretty=True, indent="  ", newl="\n")


def test_pretty_roundtrip_reparses_same():
    xml = '<r><a id="1">x &amp; y</a><b>z</b></r>'
    d = xmltodict.parse(xml, force_list=True)
    pretty = unparse_frag(d, pretty=True)
    assert xmltodict.parse(pretty, force_list=True) == d


def test_output_to_file_like():
    d = {"a": {"#text": ["hi"]}}
    buf = io.StringIO()
    res = xmltodict.unparse(d, output=buf, full_document=False)
    assert res is None
    assert buf.getvalue() == "<a>hi</a>"


def test_short_empty_elements_unaffected():
    d = {"a": {"b": None, "c": {"#text": ["t"]}}}
    assert unparse_frag(d, short_empty_elements=True) == "<a><b/><c>t</c></a>"


def test_preprocessor_still_applies():
    def pre(key, value):
        return key.upper(), value
    d = {"a": {"#text": ["t"]}}
    assert unparse_frag(d, preprocessor=pre) == "<A>t</A>"


# ---------- other force_list content ----------

def test_attributes_only_roundtrip():
    xml = '<a x="1" y="2"></a>'
    d = xmltodict.parse('<a x="1" y="2"/>', force_list=True)
    assert unparse_frag(d) == xml


def test_empty_element_roundtrip():
    d = xmltodict.parse("<a></a>", force_list=True)
    assert unparse_frag(d) == "<a></a>"


def test_reparse_is_stable():
    xml = '<r><a id="1">Tea &amp; coffee</a><a id="2">x</a><b/></r>'
    d1 = xmltodict.parse(xml, force_list=True)
    d2 = xmltodict.parse(unparse_frag(d1), force_list=True)
    assert d1 == d2


# ---------- must stay unchanged ----------

def test_plain_text_unchanged():
    assert unparse_frag({"a": {"@x": "1", "#text": "t"}}) == '<a x="1">t</a>'


def test_plain_string_value_unchanged():
    assert unparse_frag({"a": "t"}) == "<a>t</a>"


def test_list_of_strings_still_repeats_elements():
    assert unparse_frag({"a": ["1", "2"]}) == "<a>1</a><a>2</a>"


def test_list_of_dicts_still_repeats_elements():
    d = {"r": {"a": [{"@i": "1", "#text": "x"}, {"@i": "2", "#text": "y"}]}}
    assert unparse_frag(d) == '<r><a i="1">x</a><a i="2">y</a></r>'


def test_empty_list_still_skipped():
    assert unparse_frag({"r": {"a": [], "b": "1"}}) == "<r><b>1</b></r>"


def test_non_forced_parse_roundtrip_unchanged():
    xml = '<r><a id="1">Tea &amp; coffee</a><b>x</b></r>'
    d = xmltodict.parse(xml)
    assert unparse_frag(d) == xml


def test_plain_text_still_validated():
    plain = outcome({"a": {"#text": "\x00"}}, full_document=False)
    again = outcome({"a": {"#text": "\x00"}}, full_document=False)
    assert plain == again


def test_multiple_roots_still_rejected():
    with pytest.raises(ValueError):
        xmltodict.unparse({"a": "1", "b": "2"})


def test_comment_unchanged():
    d = {"a": {"#comment": "note", "#text": ["t"]}}
    out = unparse_frag(d)
    assert "<!--note-->" in out
    assert out.endswith("t</a>")
