# Contract: lxml-html-clean

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. With comments=False, a comment containing an end tag for an enclosing noscript, noembed, noframes, iframe, xmp, title, textarea, style or script element is removed.
- S2. The enclosing element may be at any distance above the comment, with other elements (including other listed ones) in between; only offending comments are removed, and surrounding text, elements and other comments stay in place.
- S3. An end tag is '</' directly followed by the element's name and then whitespace, '/' or '>', anywhere in the comment text, with letter case ignored in both the end tag and the element name.
- S4. All other comments are kept unchanged: commented-out markup, end tags of elements that do not enclose the comment, and tags whose name merely starts with an enclosing element's name.
- S5. The rule holds whatever other cleaning options are set and for str, bytes, and parsed HTML or XHTML trees, through clean_html() or by calling the cleaner in place.
- S6. Conditional comments are still removed with comments=False, and comments=True still removes every comment.

Left open (no label may depend on these):
- O1. Whether an offending comment is also removed when its enclosing plain-text element is itself dropped from the output by other options.
- O2. How a comment is treated when its text ends right after the element name, as in <!--</noscript-->.
- O3. Whether comments inside <plaintext>, which browsers never close, get any special treatment.
- O4. How comments inside an SVG <title>, which browsers do not read as plain text, are treated.
- O5. Whether enclosing elements outside the subtree count when the cleaner is called in place on an element inside a larger document.
