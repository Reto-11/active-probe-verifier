# Cleaner(comments=False) keeps comments that let markup escape from <noscript> and similar elements

I run untrusted HTML through `Cleaner(comments=False)` because I want ordinary comments to survive. Some of the comments it keeps turn into live markup when the result is opened in a browser:

```python
from lxml_html_clean import Cleaner

html = '<div><noscript><!--</noscript><img src=x onerror=alert(1)>--></noscript></div>'
print(Cleaner(comments=False).clean_html(html))
# the comment, including the onerror handler, is still there
```

With scripting enabled, a browser reads the content of `<noscript>` as plain text, so `<!--` means nothing there. The element ends at the first `</noscript>`, and the `<img onerror>` after it runs.

The same applies to every element whose content browsers read as plain text: `noscript`, `noembed`, `noframes`, `iframe`, `xmp`, `title`, `textarea`, `style` and `script`.

## Expected behaviour

With `comments=False`, a comment must be removed if it contains, anywhere in its text, an end tag for any of the listed elements that encloses it. The enclosing element may be at any distance above the comment, and other elements, including other listed ones, may lie in between.

An end tag here is what a browser would accept as one: `</` directly followed by the element's name, then whitespace, `/` or `>`. Anything may follow that. Letter case never matters, neither in the end tag nor in the name of the element.

This must hold whatever other cleaning options are set, and for every kind of input the cleaner accepts: strings, bytes, and parsed HTML or XHTML trees, whether cleaned through `clean_html()` or in place by calling the cleaner.

Only the offending comment should go. Text and elements around it, and other comments, stay where they are.

All other comments must be kept unchanged, as they are today. That includes commented-out markup, end tags of elements that do not enclose the comment, and tags whose name merely starts with the name of an enclosing element. `<div><!--</noscript><img src=x>--></div>` is harmless and must stay as it is.

Conditional comments (`<!--[if IE]>...<![endif]-->`) must still be removed with `comments=False`, and `comments=True` must still remove every comment.
