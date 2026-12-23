import io

import appier


def test_read_json_valid_body():
    error = appier.HTTPError(
        io.BytesIO(b'{"code": 404}'), code=404, extended=False
    )
    assert error.read_json() == {"code": 404}


def test_read_json_non_utf8_html_body():
    error = appier.HTTPError(
        io.BytesIO(b"<html><body>caf\xe9</body></html>"), code=404, extended=False
    )
    assert error.read_json() is None
