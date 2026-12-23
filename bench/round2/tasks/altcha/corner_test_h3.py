import hashlib
import hmac
import time

from altcha.v1 import verify_server_signature

KEY = 'witness-key'


def test_s1_signed_value_with_whitespace_is_rejected():
    data = f'classification=GOOD&expire={int(time.time()) + 600}&verified=true%20'
    sig = hmac.new(KEY.encode(), hashlib.sha256(data.encode()).digest(), hashlib.sha256).hexdigest()
    payload = {
        'algorithm': 'SHA-256',
        'verificationData': data,
        'signature': sig,
        'verified': True,
    }
    assert verify_server_signature(payload, KEY) == (False, None, None)
