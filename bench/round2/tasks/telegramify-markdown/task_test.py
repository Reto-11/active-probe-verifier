import re
from html import unescape

from telegramify_markdown.rich import telegramify_rich


def test_long_python_block_does_not_leak_closing_tag():
    code = '\n'.join(f'x_{n} = {n}' for n in range(4000))
    result = telegramify_rich(f'```python\n{code}\n```')

    assert len(result) > 1
    visible = ''.join(
        unescape(re.sub(r'<[^>]+>', '', item.to_dict()['html'])) for item in result
    )
    assert visible == code
