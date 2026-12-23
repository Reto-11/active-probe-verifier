# Contract: cross-web

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. S1: Parameters are added to the URL's query after its existing content, in the order given, for absolute and relative URLs, with one `?` introducing the query and `&` only between parameters; existing parameters are never replaced, and a present but empty query gets no stray `&`.
- S2. S2: The fragment is everything from the first `#` and stays at the end, after the query, including an empty fragment; a `?` inside the fragment or later in the query is ordinary text.
- S3. S3: A list value gives one pair per item in list order, an empty list gives nothing, an empty string gives `name=`, and names and values are encoded as before.
- S4. S4: Apart from the added parameters, the URL is preserved character for character, including existing escapes, letter case and custom schemes with an empty authority.
- S5. S5: When there is nothing to add (no query_params, an empty mapping, or only empty lists), Location is exactly the URL passed in.
- S6. S6: The 302 status, extra headers and cookies behave as before.

Left open (no label may depend on these):
- O1. What separator is used when the existing query already ends with `&`.
- O2. How values outside the declared types, such as None, numbers, tuples or other iterables, are handled.
- O3. What happens to URLs containing whitespace or control characters, or that are otherwise invalid.
- O4. Which value wins when the caller also passes a Location entry in headers.
