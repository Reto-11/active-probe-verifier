# Sync client: error message is `None` when the server's error response has no `message`

When a call made with the synchronous client fails and the server's reply is not the usual `{"message": ...}` JSON, the exception I get says nothing useful. This happens a lot with proxies and load balancers that answer with plain text or HTML.

```python
auth = taskcluster.Auth({"rootUrl": root_url})
try:
    auth.ping()          # a proxy answers 406 with the text body: Not Acceptable
except taskcluster.exceptions.TaskclusterRestFailure as e:
    print(str(e))        # prints: None
```

I expected:

```
Unknown Server Error 406
Not Acceptable
```

The text of the exception raised for a 4xx or 5xx response should follow one rule:

- If the response body is a JSON object with a top-level `message`, the exception text is that message, complete and unaltered, whatever the status.
- For every other body, the text depends on the status. This covers bodies that are not valid JSON, empty bodies, JSON objects without a top-level `message`, and JSON values that are not objects.
  - 401 gives `Authentication Error`.
  - 500 gives `Internal Server Error`.
  - Any other status gives `Unknown Server Error <status>`, a newline, then the body text exactly as the server sent it (not a re-rendered version of the parsed data), limited to its first 1024 characters. With an empty body, nothing follows the newline.

Everything else should stay as it is today:

- 401 raises `TaskclusterAuthFailure` and other error statuses raise `TaskclusterRestFailure`.
- `status_code` is the response status.
- `body` on `TaskclusterRestFailure` is the parsed JSON, or `{}` when the response is not JSON.
- 5xx responses are retried up to `maxRetries` before the exception for the last response is raised.
- Successful calls return what they return now.

This report is only about the synchronous client.
