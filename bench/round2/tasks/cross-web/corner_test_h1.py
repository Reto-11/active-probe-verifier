from cross_web import Response


def test_s4_doubled_ampersand_in_query_is_preserved():
    response = Response.redirect('/cb?x=1&&y=2', {'a': '1'})
    assert response.headers['Location'] == '/cb?x=1&&y=2&a=1'
