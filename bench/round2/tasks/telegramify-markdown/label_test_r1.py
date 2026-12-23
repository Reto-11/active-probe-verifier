import re
from html import unescape

from telegramify_markdown.rich import richify, split_rich


def test_s3_code_block_after_display_math_line_stays_within_limit():
    code = "\n".join(f"print({n})" for n in range(60))
    markdown = f"$$x = 1$$\nwhere x is one\n\n```python\n{code}\n```"
    limit = 200

    message = richify(markdown)
    open_tag = '<pre><code class="language-python">'
    assert open_tag in message.html

    parts = split_rich(message, byte_limit=limit)

    assert len(parts) > 1
    for part in parts:
        assert len(part.html.encode("utf-8")) <= limit

    pieces = []
    for part in parts:
        pieces.extend(
            re.findall(
                re.escape(open_tag) + r"(.*?)</code></pre>", part.html, re.DOTALL
            )
        )
    assert "".join(unescape(piece) for piece in pieces) == code
