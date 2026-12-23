# Response.redirect builds a broken Location when the URL already has a query or a fragment

I use `Response.redirect(url, query_params=...)` to send users back to a callback URL that I don't control. It works for a bare URL, but many callback URLs already carry a query string or a fragment, and then the `Location` header is wrong:

```python
from cross_web import Response

Response.redirect("https://example.com/cb?a=1", {"code": "xyz"}).headers["Location"]
# got:      https://example.com/cb?a=1?code=xyz
# expected: https://example.com/cb?a=1&code=xyz

Response.redirect("https://example.com/cb#top", {"code": "xyz"}).headers["Location"]
# got:      https://example.com/cb#top?code=xyz
# expected: https://example.com/cb?code=xyz#top
```

List values, which the signature accepts, are also wrong: `{"scope": ["a", "b"]}` sends the text of the Python list instead of `scope=a&scope=b`.

## Expected behaviour

The parameters should become part of the URL's query, for absolute and relative URLs alike. They go after whatever the query already contains, in the order given, and never replace an existing parameter, even one of the same name. The result has a single `?` introducing the query, and a `&` only between parameters, so a URL whose query is present but empty (`/cb?`) gives `/cb?code=xyz`.

As usual in URLs, the fragment is everything from the first `#`, and the query is everything between the first `?` before that and the fragment. Any later `?` is ordinary text. The fragment stays at the end of the URL, and an empty one (a bare trailing `#`) is kept too, because browsers treat it differently from no fragment.

A list value gives one `name=value` pair per item, in list order, and an empty list gives nothing. An empty string is still a value (`a=`). Names and values keep being encoded as they are today (a space becomes `+`, for example).

Apart from the added parameters, the URL I pass in must come out character for character as I wrote it: no re-encoding, no change of case, nothing dropped. This applies to custom app schemes such as `MyApp:///callback` as well. If there is nothing to add (no `query_params`, an empty mapping, or only empty lists), `Location` is exactly the URL I passed.

The 302 status, extra headers and cookies should work as they do now.
