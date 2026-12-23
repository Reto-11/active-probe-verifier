import pytest
from urllib.parse import urlencode

from cross_web import Response
from cross_web.response import Cookie


def loc(url, params=None, **kw):
    if params is None:
        return Response.redirect(url, **kw).headers["Location"]
    return Response.redirect(url, params, **kw).headers["Location"]


# ---------- reported cases ----------

def test_plain_url():
    assert loc("https://example.com/cb", {"code": "xyz"}) == "https://example.com/cb?code=xyz"


def test_existing_query():
    assert loc("https://example.com/cb?a=1", {"code": "xyz"}) == "https://example.com/cb?a=1&code=xyz"


def test_existing_fragment():
    assert loc("https://example.com/cb#top", {"code": "xyz"}) == "https://example.com/cb?code=xyz#top"


def test_query_and_fragment():
    assert loc("https://example.com/cb?a=1#top", {"code": "xyz"}) == "https://example.com/cb?a=1&code=xyz#top"


def test_list_values():
    assert loc("https://example.com/cb", {"scope": ["a", "b"]}) == "https://example.com/cb?scope=a&scope=b"


def test_list_values_with_existing_query():
    assert loc("/cb?x=1", {"scope": ["a", "b"]}) == "/cb?x=1&scope=a&scope=b"


# ---------- relative URLs ----------

def test_relative_path():
    assert loc("/cb", {"a": "1"}) == "/cb?a=1"


def test_relative_with_query():
    assert loc("/cb?x=1", {"a": "1"}) == "/cb?x=1&a=1"


def test_relative_with_fragment():
    assert loc("/cb#f", {"a": "1"}) == "/cb?a=1#f"


def test_relative_no_slash():
    assert loc("cb/page", {"a": "1"}) == "cb/page?a=1"


def test_query_only_relative():
    assert loc("?x=1", {"a": "2"}) == "?x=1&a=2"


def test_fragment_only_relative():
    assert loc("#frag", {"a": "2"}) == "?a=2#frag"


def test_empty_url():
    assert loc("", {"a": "2"}) == "?a=2"


# ---------- empty query / fragment ----------

def test_empty_query_present():
    assert loc("/cb?", {"code": "xyz"}) == "/cb?code=xyz"


def test_empty_query_with_fragment():
    assert loc("/cb?#f", {"code": "xyz"}) == "/cb?code=xyz#f"


def test_empty_fragment_kept():
    assert loc("/cb#", {"code": "xyz"}) == "/cb?code=xyz#"


def test_empty_fragment_kept_with_query():
    assert loc("/cb?a=1#", {"code": "xyz"}) == "/cb?a=1&code=xyz#"


def test_empty_query_and_empty_fragment():
    assert loc("/cb?#", {"code": "xyz"}) == "/cb?code=xyz#"


def test_existing_query_trailing_ampersand():
    # Existing query is kept verbatim; only a separator is needed
    result = loc("/cb?a=1&", {"code": "xyz"})
    assert result in ("/cb?a=1&code=xyz",)


# ---------- later ? and # handling ----------

def test_question_mark_in_fragment_is_text():
    assert loc("/cb#a?b", {"c": "d"}) == "/cb?c=d#a?b"


def test_question_mark_in_query_is_text():
    assert loc("/cb?a=b?c", {"d": "e"}) == "/cb?a=b?c&d=e"


def test_second_hash_part_of_fragment():
    assert loc("/cb?a=1#x#y", {"d": "e"}) == "/cb?a=1&d=e#x#y"


def test_fragment_with_question_and_query():
    assert loc("/cb?a=1#f?z=1", {"d": "e"}) == "/cb?a=1&d=e#f?z=1"


def test_question_after_fragment_only():
    assert loc("/cb#f?", {"d": "e"}) == "/cb?d=e#f?"


# ---------- ordering / duplicates ----------

def test_same_name_not_replaced():
    assert loc("/cb?code=old", {"code": "new"}) == "/cb?code=old&code=new"


def test_order_preserved():
    params = {"z": "1", "a": "2", "m": "3"}
    assert loc("/cb", params) == "/cb?z=1&a=2&m=3"


def test_mixed_list_and_scalar_order():
    params = {"a": "1", "b": ["x", "y"], "c": "3"}
    assert loc("/cb", params) == "/cb?a=1&b=x&b=y&c=3"


def test_list_order_preserved():
    assert loc("/cb", {"s": ["z", "a", "m"]}) == "/cb?s=z&s=a&s=m"


def test_single_item_list():
    assert loc("/cb", {"s": ["a"]}) == "/cb?s=a"


def test_empty_list_gives_nothing_among_others():
    assert loc("/cb", {"a": "1", "s": [], "b": "2"}) == "/cb?a=1&b=2"


# ---------- values / encoding ----------

def test_empty_string_value():
    assert loc("/cb", {"a": ""}) == "/cb?a="


def test_empty_string_in_list():
    assert loc("/cb", {"a": ["", "x"]}) == "/cb?a=&a=x"


def test_space_becomes_plus():
    assert loc("/cb", {"a": "b c"}) == "/cb?a=b+c"


def test_special_chars_encoded_like_urlencode():
    params = {"a b": "c&d=e", "r": "http://x/y?z#w", "u": "é/~"}
    assert loc("/cb", params) == "/cb?" + urlencode(params)


def test_special_chars_with_existing_query_and_fragment():
    params = {"k": "v&w#x?y"}
    assert loc("/cb?a=1#f", params) == "/cb?a=1&" + urlencode(params) + "#f"


def test_list_values_encoded():
    assert loc("/cb", {"a": ["b c", "d&e"]}) == "/cb?a=b+c&a=d%26e"


# ---------- URL preserved verbatim ----------

@pytest.mark.parametrize(
    "url",
    [
        "HTTPS://Example.COM/Path/../CB",
        "https://example.com/a%2fb%2F%zz",
        "https://user:pass@Example.com:8080/cb",
        "https://example.com/a b/ü",
        "https://example.com:/cb",
        "https://example.com/cb;p=1",
        "https://example.com//double//slash",
        "https://[::1]:80/cb",
    ],
)
def test_url_preserved_with_params(url):
    assert loc(url, {"code": "xyz"}) == url + "?code=xyz"


@pytest.mark.parametrize(
    "url",
    [
        "HTTPS://Example.COM/Path?A=B%2f#Frag%2F",
        "https://example.com/cb?a=%zz&b=%41#%",
        "https://example.com/cb?a=1+2&b=c%20d#x y",
        "https://example.com/cb?a=1;b=2",
    ],
)
def test_query_and_fragment_preserved_verbatim(url):
    base, frag = url.split("#", 1) if "#" in url else (url, None)
    expected = base + "&code=xyz" + ("#" + frag if frag is not None else "")
    assert loc(url, {"code": "xyz"}) == expected


@pytest.mark.parametrize(
    "url",
    [
        "MyApp:///callback",
        "MyApp://Host/Path",
        "myapp:callback",
        "com.Example.App:/oauth2Redirect",
        "mailto:User@Example.com",
        "urn:isbn:123",
    ],
)
def test_custom_scheme_preserved(url):
    assert loc(url, {"code": "xyz"}) == url + "?code=xyz"


def test_custom_scheme_with_query_and_fragment():
    assert loc("MyApp:///Callback?A=1#Frag", {"c": "d"}) == "MyApp:///Callback?A=1&c=d#Frag"


def test_scheme_relative_url():
    assert loc("//example.com/cb?a=1", {"c": "d"}) == "//example.com/cb?a=1&c=d"


# ---------- nothing to add ----------

@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/cb",
        "https://example.com/cb?",
        "https://example.com/cb#",
        "https://example.com/cb?#",
        "https://example.com/cb?a=1#f",
        "MyApp:///callback",
        "HTTPS://Example.COM/A%2f?X=%zz#F",
        "",
        "/cb?a=1&",
    ],
)
@pytest.mark.parametrize("params", ["none", "empty", "empty_lists"])
def test_nothing_to_add_unchanged(url, params):
    if params == "none":
        assert loc(url) == url
    elif params == "empty":
        assert loc(url, {}) == url
    else:
        assert loc(url, {"a": [], "b": []}) == url


def test_explicit_none_params():
    assert Response.redirect("/cb?a=1", None).headers["Location"] == "/cb?a=1"


# ---------- larger inputs ----------

def test_many_params():
    params = {f"k{i}": str(i) for i in range(500)}
    assert loc("/cb?z=0#f", params) == "/cb?z=0&" + urlencode(params) + "#f"


def test_large_list():
    values = [str(i) for i in range(1000)]
    expected = "&".join(f"s={v}" for v in values)
    assert loc("/cb?x=1", {"s": values}) == "/cb?x=1&" + expected


def test_long_url():
    path = "/" + "a" * 20000
    q = "q=" + "b" * 20000
    assert loc(path + "?" + q + "#" + "f" * 100, {"c": "d"}) == path + "?" + q + "&c=d#" + "f" * 100


# ---------- unchanged behaviour ----------

def test_status_code():
    assert Response.redirect("/cb", {"a": "1"}).status_code == 302
    assert Response.redirect("/cb").status_code == 302


def test_extra_headers_kept():
    r = Response.redirect("/cb?a=1", {"b": "2"}, headers={"X-Test": "yes"})
    assert r.headers["Location"] == "/cb?a=1&b=2"
    assert r.headers["X-Test"] == "yes"


def test_extra_headers_without_params():
    r = Response.redirect("/cb", headers={"X-Test": "yes"})
    assert r.headers == {"Location": "/cb", "X-Test": "yes"}


def test_headers_argument_not_mutated():
    h = {"X-Test": "yes"}
    Response.redirect("/cb", {"a": "1"}, headers=h)
    assert h == {"X-Test": "yes"}


def test_cookies_kept():
    c = Cookie(name="n", value="v", secure=True)
    r = Response.redirect("/cb#f", {"a": "1"}, cookies=[c])
    assert r.cookies == [c]
    assert r.headers["Location"] == "/cb?a=1#f"


def test_no_cookies_default():
    assert Response.redirect("/cb").cookies is None


def test_body_is_none():
    assert Response.redirect("/cb", {"a": "1"}).body is None


def test_keyword_arguments():
    r = Response.redirect(url="/cb?a=1", query_params={"b": "2"})
    assert r.headers["Location"] == "/cb?a=1&b=2"


def test_does_not_mutate_params():
    params = {"a": ["1", "2"], "b": "3"}
    Response.redirect("/cb", params)
    assert params == {"a": ["1", "2"], "b": "3"}
