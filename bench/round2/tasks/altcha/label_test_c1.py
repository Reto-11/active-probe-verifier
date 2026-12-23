import base64
import hashlib
import hmac
import json
import time

from altcha.v1 import verify_server_signature

KEY = 'test-key'


def _encode(data):
    digest = hashlib.sha256(data.encode()).digest()
    signature = hmac.new(KEY.encode(), digest, hashlib.sha256).hexdigest()
    payload = {
        'algorithm': 'SHA-256',
        'verificationData': data,
        'signature': signature,
        'verified': True,
    }
    return base64.b64encode(json.dumps(payload).encode()).decode()


def test_s3_approval_with_many_custom_fields_is_accepted():
    expire = int(time.time()) + 600
    custom = {f'c{i}': f'v{i}' for i in range(1, 16)}
    custom_part = '&'.join(f'{k}={v}' for k, v in custom.items())
    data_str = f'expire={expire}&verified=true&{custom_part}'
    ok, data, error = verify_server_signature(_encode(data_str), KEY)
    assert ok is True
    assert error is None
    assert data is not None
    assert data.verified is True
    assert data.expire == expire
    for k, v in custom.items():
        assert getattr(data, k) == v
