import copy

import pytest

from cross_web import Response
from cross_web.response import Cookie


def loc(url, params=None, **kwargs):
    return Response.redirect(url, params, **kwargs).headers['Location']


# ---------------- S1 ----------------

def test_s1_appends_after_multiple_existing_params():
    assert loc('https://example.com/cb?a=1&b=2', {'c': '3', 'd': '4'}) == 'https://example.com/cb?a=1&b=2&c=3&d=4'


def test_s1_same_name_is_not_replaced():
    assert loc('https://example.com/cb?code=old', {'code': 'new'}) == 'https://example.com/cb?code=old&code=new'


@pytest.mark.parametrize('url, expected', [
    ('/cb', '/cb?code=xyz'),
    ('cb?a=1', 'cb?a=1&code=xyz'),
])
def test_s1_relative_urls(url, expected):
    assert loc(url, {'code': 'xyz'}) == expected


@pytest.mark.parametrize('url, expected', [
    ('/cb?', '/cb?code=xyz'),
    ('https://example.com/cb?', 'https://example.com/cb?code=xyz'),
])
def test_s1_present_but_empty_query(url, expected):
    assert loc(url, {'code': 'xyz'}) == expected


def test_s1_empty_query_before_fragment():
    assert loc('/cb?#f', {'code': 'xyz'}) == '/cb?code=xyz#f'


def test_s1_many_params_keep_given_order():
    params = {'z': '1', 'a': '2', 'm': '3', 'b': '4', 'y': '5'}
    assert loc('https://example.com/cb?k=0', params) == 'https://example.com/cb?k=0&z=1&a=2&m=3&b=4&y=5'


def test_s1_repeated_calls_give_same_result_and_leave_params_alone():
    params = {'s': ['a', 'b'], 'code': 'xyz'}
    snapshot = copy.deepcopy(params)
    first = loc('/cb?x=1#f', params)
    second = loc('/cb?x=1#f', params)
    assert first == second == '/cb?x=1&s=a&s=b&code=xyz#f'
    assert params == snapshot


def test_s1_keyword_argument():
    response = Response.redirect('https://example.com/cb?a=1', query_params={'code': 'xyz'})
    assert response.headers['Location'] == 'https://example.com/cb?a=1&code=xyz'


# ---------------- S2 ----------------

@pytest.mark.parametrize('url, expected', [
    ('https://example.com/cb#top', 'https://example.com/cb?code=xyz#top'),
    ('/cb?a=1#top', '/cb?a=1&code=xyz#top'),
    ('/cb#', '/cb?code=xyz#'),
    ('https://example.com/cb?a=1#', 'https://example.com/cb?a=1&code=xyz#'),
    ('/cb#x?y=1', '/cb?code=xyz#x?y=1'),
    ('/cb#a#b', '/cb?code=xyz#a#b'),
    ('/cb?a=1?b=2', '/cb?a=1?b=2&code=xyz'),
    ('/cb?a=?#?', '/cb?a=?&code=xyz#?'),
])
def test_s2_fragment_and_later_question_marks(url, expected):
    assert loc(url, {'code': 'xyz'}) == expected


# ---------------- S3 ----------------

def test_s3_list_value_gives_one_pair_per_item():
    assert loc('https://example.com/cb', {'scope': ['a', 'b']}) == 'https://example.com/cb?scope=a&scope=b'


def test_s3_list_mixed_with_strings_and_existing_query():
    params = {'x': '1', 'scope': ['a', 'b', 'c'], 'y': '2'}
    assert loc('/cb?q=0#f', params) == '/cb?q=0&x=1&scope=a&scope=b&scope=c&y=2#f'


def test_s3_empty_list_gives_nothing():
    assert loc('/cb?z=0#f', {'a': [], 'b': '1', 'c': []}) == '/cb?z=0&b=1#f'


def test_s3_empty_string_is_a_value():
    assert loc('/cb', {'a': '', 'b': ['', 'x']}) == '/cb?a=&b=&b=x'


def test_s3_string_value_encoding_as_before():
    assert loc('/cb?a=1', {'q': 'a b&c=d/e?f#g'}) == '/cb?a=1&q=a+b%26c%3Dd%2Fe%3Ff%23g'


def test_s3_name_and_non_ascii_encoding_as_before():
    assert loc('/cb#f', {'my key': '\u00e9'}) == '/cb?my+key=%C3%A9#f'


def test_s3_list_items_are_encoded():
    assert loc('/cb', {'s': ['a b', 'x&y']}) == '/cb?s=a+b&s=x%26y'


# ---------------- S4 ----------------

@pytest.mark.parametrize('url, expected', [
    ('MyApp:///callback', 'MyApp:///callback?code=xyz'),
    ('MyApp:///callback?a=1#f', 'MyApp:///callback?a=1&code=xyz#f'),
    ('https://Example.COM/Path%2fX?A=%7e#Frag%20', 'https://Example.COM/Path%2fX?A=%7e&code=xyz#Frag%20'),
    ('HTTPS://User:Pw@Example.com:8443/a/./b/../c;p=1', 'HTTPS://User:Pw@Example.com:8443/a/./b/../c;p=1?code=xyz'),
    ('https://example.com', 'https://example.com?code=xyz'),
    ('//example.com/cb?q=a+b%20c', '//example.com/cb?q=a+b%20c&code=xyz'),
])
def test_s4_url_preserved_character_for_character(url, expected):
    assert loc(url, {'code': 'xyz'}) == expected


# ---------------- S5 ----------------

@pytest.mark.parametrize('params', [None, {}, {'a': []}, {'a': [], 'b': []}])
def test_s5_nothing_to_add_keeps_url_exactly(params):
    url = 'MyApp:///Call%2fBack?#'
    assert loc(url, params) == url


def test_s5_query_params_omitted():
    url = 'https://Example.com/cb?a=%7e?b#'
    assert Response.redirect(url).headers['Location'] == url


# ---------------- S6 ----------------

def test_s6_status_and_extra_headers_with_query_and_fragment():
    extra = {'X-Test': '1', 'Cache-Control': 'no-store'}
    snapshot = dict(extra)
    response = Response.redirect('/cb?a=1#f', {'code': 'xyz'}, headers=extra)
    assert response.status_code == 302
    assert response.headers['Location'] == '/cb?a=1&code=xyz#f'
    assert response.headers['X-Test'] == '1'
    assert response.headers['Cache-Control'] == 'no-store'
    assert extra == snapshot


def test_s6_cookies_passed_through():
    cookies = [Cookie(name='session', value='abc', secure=True), Cookie(name='b', value='2', secure=False, path='/')]
    response = Response.redirect('https://example.com/cb#top', {'code': 'xyz'}, cookies=cookies)
    assert response.status_code == 302
    assert response.cookies == cookies
    assert response.headers['Location'] == 'https://example.com/cb?code=xyz#top'


def test_s6_defaults_without_headers_or_cookies():
    response = Response.redirect('/cb', {'scope': ['a', 'b']})
    assert response.status_code == 302
    assert response.cookies is None
    assert response.headers['Location'] == '/cb?scope=a&scope=b'
