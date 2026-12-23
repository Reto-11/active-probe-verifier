# Contract: altcha

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. With a matching signature, an unexpired payload and an outer verified of True, a signed verified field that is missing, empty or anything other than exactly `true` or `1` (case-sensitive) gives (False, None, None).
- S2. That rejection holds for base64 string, dict and ServerSignaturePayload inputs and for SHA-1, SHA-256 and SHA-512.
- S3. Payloads whose signed verified is `true` or `1` and whose outer verified is True are accepted for every input form and algorithm, returning (True, data, None) with parsed and custom fields intact and data.verified being the boolean True.
- S4. An outer verified of False is still rejected even when the signed data says true.
- S5. Wrong signatures, including signed data altered after signing, are still rejected, and expired payloads are still rejected with an error.
- S6. Only the signed field named `verified` counts: other fields, including similarly named custom ones, classification and score, do not influence the decision.

Left open (no label may depend on these):
- O1. What happens when the signed data contains the verified field more than once.
- O2. How outer verified values that are not booleans, such as 1 or the string "false", are treated.
- O3. Whether an error is reported for a payload that is both expired and a signed rejection.
- O4. Whether signatures are compared in constant time, and how non-string signatures are handled.
