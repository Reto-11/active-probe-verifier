# Contract: modelscope-hub

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: If either lookup step is refused, dropped, times out or returns a 5xx response, the request goes ahead without the region header and the same client does the whole lookup again the next time it needs the region.
- S2. s2: After two failed lookups, whichever step failed in each, the client makes no further lookups and sends no region header, even if the network recovers.
- S3. s3: A lookup succeeds the first time when either or both steps are slow but answer within half a second.
- S4. s4: A step that never answers holds up one lookup for 5 seconds at most.
- S5. s5: A completed lookup is final for the client, whether it yields a region or the endpoint gives no query address, also after an earlier failure and when several threads need the region at once.
- S6. s6: An explicitly configured region is sent without a lookup, disabled acceleration means no lookup and no header, and each client keeps its own lookup state.

Left open (no label may depend on these):
- O1. How a 4xx response from either lookup step is classified.
- O2. How a 200 response with a malformed body, or an empty region name from the query address, is classified.
- O3. The exact timeout per step between half a second and the 5 second limit, and whether it is configurable.
- O4. Whether threads that wait on the same failing lookup share its result or start another lookup.
- O5. Whether a failed lookup is logged or otherwise reported to the user.
