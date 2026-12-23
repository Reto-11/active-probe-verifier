import re
from html import unescape

from telegramify_markdown.rich import richify, split_rich


def _visible(fragment):
    return unescape(re.sub(r'<[^>]+>', '', fragment))


def test_s6_space_between_inline_code_before_split_block_is_kept():
    code = '\n'.join('print(%d)' % n for n in range(200))
    message = richify('$$x$$ `alpha` `beta`\n\n```python\n' + code + '\n```')
    assert 'alpha beta' in _visible(message.html)
    parts = split_rich(message, byte_limit=400)
    assert len(parts) > 1
    assert all(len(part.html.encode('utf-8')) <= 400 for part in parts)
    joined = ''.join(_visible(part.html) for part in parts)
    assert 'alpha beta' in joined
