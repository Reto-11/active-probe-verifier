import base64
import hashlib
import hmac
import json
import time

from altcha.v1 import verify_server_signature

KEY = 'test-key'


def encode(data):
    digest = hashlib.sha256(data.encode()).digest()
    signature = hmac.new(KEY.encode(), digest, hashlib.sha256).hexdigest()
    payload = {
        'algorithm': 'SHA-256',
        'verificationData': data,
        'signature': signature,
        'verified': True,
    }
    return base64.b64encode(json.dumps(payload).encode()).decode()


def test_signed_rejection_is_not_accepted():
    expire = int(time.time()) + 600
    result = verify_server_signature(encode(f'expire={expire}&verified=false'), KEY)
    assert result == (False, None, None)


def test_signed_approval_is_accepted():
    expire = int(time.time()) + 600
    ok, data, error = verify_server_signature(
        encode(f'expire={expire}&verified=true'), KEY
    )
    assert ok is True
    assert data is not None
    assert error is None
