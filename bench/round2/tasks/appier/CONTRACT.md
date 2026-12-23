# Contract: appier

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. read_json() returns None for any bytes body that is not JSON in strict UTF-8, with no character replacement or dropping and no guessing of other encodings, for the held response or one passed as error=, and with extended on or off
- S2. read_json() returns None when fetching the body raises any Exception, whatever its type, or when there is no underlying response, for the held response or one passed as error=
- S3. read_json() still returns valid JSON of any type as parsed, for bytes and text bodies, and None for empty or non-JSON bodies
- S4. read() still returns the body exactly as received and still raises the original exception when fetching fails, also after read_json() has returned None
- S5. A successfully fetched body is fetched only once across read() and read_json() calls, even if unusable as JSON, while a failed fetch is not remembered and the next call tries again
- S6. KeyboardInterrupt and SystemExit raised while fetching the body still propagate from read_json()

Left open (no label may depend on these):
- O1. Whether creating an HTTPError with extended=True should itself survive a failure to fetch the body
- O2. How a UTF-8 body that starts with a byte order mark is treated
- O3. What happens when a different response is passed as error= after a body has already been fetched
- O4. Which exception read() raises when there is no underlying response
- O5. Whether body types other than bytes and text, such as bytearray, are supported
