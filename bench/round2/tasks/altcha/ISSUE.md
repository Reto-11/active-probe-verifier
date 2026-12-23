# verify_server_signature accepts a signed rejection

I use `verify_server_signature` from `altcha.v1` to check payloads that the browser forwards from our verification server. A payload whose signed data says the check was *not* passed is still reported as valid.

```python
import hashlib, hmac, time
from altcha.v1 import verify_server_signature

key = "secret"
data = f"classification=BAD&expire={int(time.time()) + 600}&verified=false"
sig = hmac.new(key.encode(), hashlib.sha256(data.encode()).digest(), hashlib.sha256).hexdigest()

print(verify_server_signature({
    "algorithm": "SHA-256",
    "verificationData": data,
    "signature": sig,
    "verified": True,
}, key))
# (True, <ServerSignatureVerificationData ...>, None)
```

I expected `(False, None, None)`, the same result I get for a wrong signature.

A payload should be accepted only if the signature matches, it has not expired, the payload's own `verified` is true, **and** the `verified` field inside the signed `verificationData` is exactly `true` or `1` (case-sensitive). Any other signed value, an empty one, or no such field at all means the server did not approve the request, and the result should be `(False, None, None)`. Only the field named `verified` counts; other fields, such as `classification`, `score` or custom ones, have no influence on the decision.

This should hold for every way of passing the payload (base64 string, dict, `ServerSignaturePayload`) and every supported algorithm.

What works today should stay as it is: approved payloads return `(True, data, None)` with the parsed fields, including custom ones, and `data.verified` is the boolean `True`. A payload whose own `verified` is false is still rejected even if the signed data says `true`. Wrong signatures are still rejected, and expired payloads are still rejected with an error.
