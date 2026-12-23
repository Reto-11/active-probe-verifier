# Contract: wks-range

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Text with any service above 65535, in any position, raises dns.exception.SyntaxError, without building the bitmap.
- S2. The constructor raises ValueError for a bitmap over 8,192 bytes, and reading such a record from wire raises a DNSException.
- S3. Services 0 to 65535 and bitmaps up to 8,192 bytes work as before.

Left open (no label may depend on these):
- O1. Error wording.
- O2. Unknown service or protocol names.
