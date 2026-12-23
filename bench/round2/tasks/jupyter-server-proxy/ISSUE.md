# Percent-encoded characters in the proxied host get past `host_allowlist`

I use a callable `host_allowlist` to decide which hosts may be reached through `/proxy/<host>:<port>/...`. A request whose host part contains percent-encoded characters can end up somewhere that is not a plain host at all:

```python
# jupyter_server_config.py
c.ServerProxy.host_allowlist = lambda handler, host: host.startswith("127.0.0.1")
```

```
GET /proxy/127.0.0.1%3A9000%2Fadmin:80/
```

My callable is given `127.0.0.1:9000/admin` as the "host", and the request is sent to port 9000, path `/admin...`, although the URL asked for port 80. Encoded `@` can be used in the same way to redirect the request.

## Expected behaviour

The host, taken after percent-decoding, may consist only of letters and digits (of any script, so internationalised names count), underscores, hyphens and dots. If any other character occurs anywhere in it, whether visible, whitespace or a control character, the host is not allowed:

- An HTTP request gets a 403 and nothing is sent to any backend.
- A WebSocket connection is refused or closed without contacting any backend, as already happens for a host that is not on the allowlist.

This holds whatever `host_allowlist` says, be it a callable that returns `True` or a list that literally contains the odd string. It holds for every HTTP method, for event-stream requests, and for both `/proxy/<host>:<port>/...` and `/proxy/absolute/<host>:<port>/...`.

Only the characters matter. I am not asking for checks on how they are arranged, or on whether the name is a valid DNS name.

## What should stay the same

Hosts made only of the permitted characters keep working as today, including when some of those characters are written percent-encoded in the URL (`%6Cocalhost` is `localhost`). The allowlist still decides about them, and a callable still receives the decoded host. `/proxy/<port>/...` is unaffected, and so are the path and query after `<host>:<port>`, which may contain any characters they can contain now.
