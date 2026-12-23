from cross_web import Response


def test_s5_only_empty_lists_on_url_without_query():
    url = 'https://example.com/cb'
    assert Response.redirect(url, {'scope': []}).headers['Location'] == url
