# Widget media does not include the translation catalog served by JavaScriptCatalog

With django-recurrence 1.15 the recurrence widget always shows up in English, although my project serves the JavaScript translations as the Django docs describe:

```python
# urls.py
from django.urls import path
from django.views.i18n import JavaScriptCatalog

urlpatterns = [
    path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), name='javascript-catalog'),
]
```

```python
>>> print(RecurrenceWidget().media)   # no script tag for /jsi18n/
```

I expected `/jsi18n/` to be the first script in the media, followed by the usual ones. It is also missing when the catalog sits in an included, namespaced URLconf.

## Expected behaviour

If the project's root URLconf contains a `JavaScriptCatalog` view that serves the `recurrence` translations, the widget media starts with the URL of that view, before all the other scripts.

- A view serves `recurrence` if its `packages` include `recurrence`, alone or with others, or if it has no `packages` at all, since Django then serves every installed app. `packages` can be passed to `as_view()` or set on a subclass of `JavaScriptCatalog`; as usual, the `as_view()` value wins. Wrapping the view in a decorator such as `cache_page` makes no difference.
- It does not matter where the view sits: at the top level or at any depth of `include()`, with or without namespaces, and with or without a URL name. The URL must be the one at which that very view is reachable, including the script prefix if the project is mounted under one, even if another pattern has the same name.
- Anything else is passed over, and the search goes on: catalogs limited to other packages, `JSONCatalog` views (their output is not a script), unrelated views, and catalogs whose URL cannot be built without arguments. None of these may make the rendering fail.
- If the URL depends on the active language, as with `i18n_patterns`, each rendering uses the URL for the language active at that moment.
- If there is no suitable view, the media stays exactly as it is today: the same scripts in the same order, and nothing added.
