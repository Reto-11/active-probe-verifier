from cross_web import Response


def test_redirect_merges_params_into_existing_query():
    response = Response.redirect('https://example.com/cb?a=1', {'code': 'xyz'})
    assert response.status_code == 302
    assert response.headers['Location'] == 'https://example.com/cb?a=1&code=xyz'


def test_redirect_adds_params_to_plain_url():
    response = Response.redirect('https://example.com/cb', {'code': 'xyz'})
    assert response.headers['Location'] == 'https://example.com/cb?code=xyz'
