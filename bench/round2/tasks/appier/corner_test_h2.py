import io

import appier


def test_s3_deeply_nested_non_json_body_gives_none():
    body = io.BytesIO(b"[" * 1000000)
    error = appier.HTTPError(body, code=502, extended=False)
    assert error.read_json() is None
