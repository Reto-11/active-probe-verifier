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


def test_s1_signed_verified_numeric_lookalikes_rejected():
    expire = int(time.time()) + 600
    for raw in ['1.0', '%201', '1e0', '01', '1%20', '1.00']:
        data = f'expire={expire}&verified={raw}'
        result = verify_server_signature(encode(data), KEY)
        assert result == (False, None, None), raw
