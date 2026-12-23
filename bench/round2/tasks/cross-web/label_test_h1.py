from cross_web import Response


def test_s1_valueless_existing_param_is_kept():
    response = Response.redirect('/cb?flag', {'a': '1'})
    assert response.headers['Location'] == '/cb?flag&a=1'
