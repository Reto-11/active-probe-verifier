# Contract: django-recurrence

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: A JavaScriptCatalog view (or subclass, or one wrapped in a decorator such as cache_page) whose packages include recurrence, or which has no packages, is found, and its URL is the first script in the widget media, before the usual scripts; packages may come from as_view() or a subclass attribute.
- S2. s2: The view is found at the top level or at any depth of include(), with or without namespaces and with or without a URL name, and the URL is the one at which that very view is reachable, including the script prefix, even if another pattern has the same name.
- S3. s3: Catalogs limited to other packages (with the as_view() value winning over the class attribute), JSONCatalog views, unrelated views and catalogs whose URL needs arguments are passed over without an error, and the search continues after them.
- S4. s4: When the URL depends on the active language, each rendering of the media uses the URL for the language active at that moment.
- S5. s5: Without a suitable view the media keeps the same scripts in the same order, with nothing added.

Left open (no label may depend on these):
- O1. Which catalog is used when several suitable views are in the URLconf.
- O2. Whether packages given through URL keyword arguments or the extra dict of path() are taken into account.
- O3. How an explicitly empty packages list is treated.
- O4. Whether a URLconf that is changed at runtime, or set per request through request.urlconf, is noticed.
- O5. Whether and how the result of the search is cached.
