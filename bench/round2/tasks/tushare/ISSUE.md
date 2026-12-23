# Pro API calls return an empty DataFrame when the server answers with an HTTP error

When the Pro data server rejects or fails a request with an HTTP error, my code never finds out. The call returns an empty `DataFrame`, which looks the same as "no data for this query". A nightly job of mine stored nothing for several days before I noticed that the server had been refusing the requests.

```python
import tushare as ts

pro = ts.pro_api('my-token')

# the server answers: HTTP 403, body "token is not allowed to use this api"
df = pro.query('daily', ts_code='000001.SZ')
print(df)
# Empty DataFrame
# Columns: []
# Index: []
```

`pro.daily(ts_code='000001.SZ')` does the same.

## Expected behaviour

A call that the server answers with an HTTP error status (any 4xx or 5xx) must raise an exception and never return a DataFrame. The status alone decides this, whatever the response body contains and even if there is no body at all.

The exception's message (`str(e)`) must include the text of the response body, complete and as the server sent it, so that I can see what the server said. This holds whatever kind of text it is; a JSON body, for example, should appear as the raw text that was received.

This applies to both ways of calling an endpoint, `pro.query('name', ...)` and `pro.name(...)`.

## What should stay the same

- An HTTP 200 answer with `code` 0 still gives a DataFrame with the returned fields as columns and the returned items as rows. If the server returns no items, that is still a normal, empty result with those columns.
- An HTTP 200 answer with a non-zero `code` still raises an exception carrying the server's `msg`.
- If no answer arrives at all (connection failure, timeout), the `requests` exception still reaches the caller as it does today.
