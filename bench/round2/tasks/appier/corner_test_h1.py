import io

import appier


def test_s1_backslash_before_invalid_byte():
    body = b'{"path": "dir\\\xe9"}'
    error = appier.HTTPError(io.BytesIO(body), code=404, extended=False)
    assert error.read_json() is None
