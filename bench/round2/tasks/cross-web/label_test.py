import pytest

from cross_web import Response
from cross_web.response import Cookie


def location(url, params=None):
    return Response.redirect(url, params).headers['Location']


@pytest.mark.parametrize(
    'url, params, expected',
    [
        ('https://example.com', {'a': '1', 'b': '2'}, 'https://example.com?a=1&b=2'),
        ('https://example.com/cb?a=1', {'code': 'xyz'}, 'https://example.com/cb?a=1&code=xyz'),
        ('/next?tab=1&x=2', {'z': '1', 'b': '2'}, '/next?tab=1&x=2&z=1&b=2'),
        ('/next', {'a': '1'}, '/next?a=1'),
        ('/cb?a=1', {'a': '2'}, '/cb?a=1&a=2'),
        ('/cb?', {'code': 'xyz'}, '/cb?code=xyz'),
        ('?tab=1', {'a': '1'}, '?tab=1&a=1'),
    ],
)
def test_s1_params_join_the_query(url, params, expected):
    assert location(url, params) == expected


@pytest.mark.parametrize(
    'url, expected',
    [
        ('https://example.com/cb#top', 'https://example.com/cb?a=1#top'),
        ('https://example.com/cb?x=1#top', 'https://example.com/cb?x=1&a=1#top'),
        ('/cb#', '/cb?a=1#'),
        ('/cb?x=1#', '/cb?x=1&a=1#'),
        ('/cb?#top', '/cb?a=1#top'),
        ('/app#/route?tab=1', '/app?a=1#/route?tab=1'),
        ('/app?x=1#/route?tab=1', '/app?x=1&a=1#/route?tab=1'),
        ('/cb#one#two', '/cb?a=1#one#two'),
        ('/cb#top#', '/cb?a=1#top#'),
        ('/cb?q=what?', '/cb?q=what?&a=1'),
        ('/cb?next=/x?y=1', '/cb?next=/x?y=1&a=1'),
    ],
)
def test_s2_fragment_and_later_question_marks(url, expected):
    assert location(url, {'a': '1'}) == expected


@pytest.mark.parametrize(
    'url, params, expected',
    [
        ('/cb', {'scope': ['b', 'a']}, '/cb?scope=b&scope=a'),
        ('/cb?x=1#top', {'scope': ['a', 'b'], 'c': '3'}, '/cb?x=1&scope=a&scope=b&c=3#top'),
        ('/cb', {'scope': ['only']}, '/cb?scope=only'),
        ('/cb', {'e': [], 'a': '1'}, '/cb?a=1'),
        ('/cb', {'a': ''}, '/cb?a='),
        ('/cb', {'error': 'access denied'}, '/cb?error=access+denied'),
        ('/cb', {'a b': ['x&y', '#1?']}, '/cb?a+b=x%26y&a+b=%231%3F'),
        ('/cb', {'n': '\u00e9'}, '/cb?n=%C3%A9'),
    ],
)
def test_s3_values(url, params, expected):
    assert location(url, params) == expected


@pytest.mark.parametrize(
    'url, expected',
    [
        ('/a%20b?q=x%20y+z&e=&flag#s%20t', '/a%20b?q=x%20y+z&e=&flag&a=1#s%20t'),
        ('HTTPS://Example.COM/Cb?X=%2f', 'HTTPS://Example.COM/Cb?X=%2f&a=1'),
        ('MyApp:///callback', 'MyApp:///callback?a=1'),
        ('myapp://callback?x=1#top', 'myapp://callback?x=1&a=1#top'),
    ],
)
def test_s4_rest_of_url_is_preserved(url, expected):
    assert location(url, {'a': '1'}) == expected


@pytest.mark.parametrize('params', [None, {}, {'b': []}])
@pytest.mark.parametrize('url', ['https://example.com/cb?a=1#top', '/cb?#'])
def test_s5_nothing_to_add_leaves_url_alone(url, params):
    assert location(url, params) == url


def test_s6_status_headers_and_cookies():
    cookie = Cookie(name='sid', value='1', secure=True)
    response = Response.redirect(
        '/cb?x=1',
        {'a': '1'},
        headers={'X-Test': 'test'},
        cookies=[cookie],
    )
    assert response.status_code == 302
    assert response.headers['Location'] == '/cb?x=1&a=1'
    assert response.headers['X-Test'] == 'test'
    assert response.cookies == [cookie]
