# Contract: taskcluster

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. For any 4xx/5xx response whose body is a JSON object with a top-level message, the exception text is that message, complete and unaltered, including for 401, 500 and long messages.
- S2. A 401 response with any other body (non-JSON, empty, JSON object without message, non-object JSON) gives the text 'Authentication Error' on a TaskclusterAuthFailure.
- S3. A 500 response with any other body gives the text 'Internal Server Error' on a TaskclusterRestFailure.
- S4. Any other error status with any other body gives 'Unknown Server Error <status>', a newline and the body text exactly as sent, with nothing after the newline when the body is empty.
- S5. The body text in the 'Unknown Server Error' message is limited to its first 1024 characters.
- S6. Exception types, status_code, the body attribute of TaskclusterRestFailure (parsed JSON, or {} when not JSON), 5xx retries up to maxRetries and the results of successful calls are unchanged.

Left open (no label may depend on these):
- O1. What the text is when the top-level message is null, an empty string or not a string.
- O2. How the body is decoded when the response declares no charset, declares a wrong one, or contains undecodable bytes.
- O3. Whether a body that is valid JSON but served with a non-JSON content type counts as JSON.
- O4. Whether the asynchronous client should produce the same texts.
