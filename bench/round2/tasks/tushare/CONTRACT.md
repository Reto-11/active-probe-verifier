# Contract: tushare

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Any 4xx or 5xx response makes the call raise an exception instead of returning a DataFrame, through both pro.query('name', ...) and pro.name(...).
- S2. For a 4xx or 5xx response, str(exception) includes the complete response body text as the server sent it, whatever kind of text it is (plain, HTML, raw JSON, multi-line, non-ASCII, long).
- S3. The HTTP error status alone decides: the call raises even if the body is empty or looks like a successful payload.
- S4. An HTTP 200 response with code 0 still returns a DataFrame with the returned fields as columns and items as rows, including a zero-row result that keeps its columns.
- S5. An HTTP 200 response with a non-zero code still raises an exception carrying the server's msg.
- S6. Connection failures and timeouts still reach the caller as the requests exceptions they are today.

Left open (no label may depend on these):
- O1. Which exception class is raised for an HTTP error status.
- O2. Whether the message also contains the status code, URL or other details, and what it says when the body is empty.
- O3. How responses with a status other than 200 that is not 4xx or 5xx (such as 204 or an unfollowed 3xx) are handled.
- O4. How the body is decoded when the server declares no charset or a wrong one.
- O5. Whether higher-level helpers that call the Pro API and handle exceptions themselves should change their behaviour.
