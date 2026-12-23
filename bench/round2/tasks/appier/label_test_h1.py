import io

import appier


def test_s3_valid_json_containing_replacement_character():
    raw = u'{"msg": "bad \ufffd char"}'.encode("utf-8")
    error = appier.HTTPError(io.BytesIO(raw), code=404, extended=False)
    assert error.read_json() == {"msg": u"bad \ufffd char"}
