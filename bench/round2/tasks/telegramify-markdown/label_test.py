import re
from html import unescape
from html.parser import HTMLParser

import pytest

from telegramify_markdown.rich import richify, split_rich, telegramify_rich

DEFAULT_LIMIT = 32768
PY_OPEN = '<pre><code class="language-python">'
LANG_CLOSE = '</code></pre>'
PRE_RE = re.compile(r'<pre>(<code class="([^"]+)">)?([^<]*)(</code>)?</pre>')

TRICKY_CODES = [
    '</code>' * 40,
    'a</code></pre>\n' * 20 + 'end</code></pre>',
    '&lt;/code&gt; &amp; & &quot;\n' * 20 + 'end',
    '<pre><code class="language-python">x</code></pre>\n' * 10 + 'end',
    'start\n\n    indented\n\ttab \u6f22\u5b57 \U0001f600\n\n' * 10,
    'if a < b and c > d:\n    pass\n' * 15 + '</code>\n\n',
]


def fence(code, info=''):
    return f'```{info}\n{code}\n```'


def quote(md):
    return '\n'.join('> ' + line for line in md.split('\n'))


def split_md(md, limit):
    return [part.html for part in split_rich(richify(md), byte_limit=limit)]


def rich_htmls(md):
    return [item.to_dict()['html'] for item in telegramify_rich(md)]


def size(text):
    return len(text.encode('utf-8'))


def pre_parts(htmls):
    """(class or None, code) of each code block; fails on malformed ones."""
    found = []
    for text in htmls:
        for match in PRE_RE.finditer(text):
            assert bool(match.group(1)) == bool(match.group(4)), text[-80:]
            found.append((match.group(2), unescape(match.group(3))))
        rest = PRE_RE.sub('', text)
        for leftover in ('<pre', '</pre', '<code', '</code'):
            assert leftover not in rest
    return found


def joined_code(parts, cls):
    assert parts
    assert {part[0] for part in parts} == {cls}
    return ''.join(part[1] for part in parts)


class BalanceChecker(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag not in ('br', 'hr', 'img'):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag not in ('br', 'hr', 'img'):
            assert self.stack and self.stack[-1] == tag
            self.stack.pop()


def assert_balanced(text):
    checker = BalanceChecker()
    checker.feed(text)
    checker.close()
    assert checker.stack == []


@pytest.mark.parametrize(
    'info',
    [
        'python',
        'c++',
        'c#',
        'objective-c',
        'a"b',
        "x'y",
        'a<b>&c',
        'rust,no_run',
        'python title=x',
    ],
)
def test_s1_parts_keep_wrapper_for_any_language(info):
    small = richify(fence('x', info)).html
    assert small.endswith('x' + LANG_CLOSE)
    open_tag = small[: -len('x' + LANG_CLOSE)]
    code = '\n'.join(f'v{n} = {n}' for n in range(60))
    htmls = split_md(fence(code, info), 150)
    assert len(htmls) > 1
    recovered = []
    for text in htmls:
        assert text.startswith(open_tag)
        assert text.endswith(LANG_CLOSE)
        body = text[len(open_tag) : -len(LANG_CLOSE)]
        assert '<' not in body
        recovered.append(unescape(body))
    assert ''.join(recovered) == code


def test_s1_every_part_is_balanced():
    htmls = split_md(fence('print(1)\n' * 40, 'python'), 120)
    assert len(htmls) > 2
    for text in htmls:
        assert text.startswith(PY_OPEN)
        assert text.endswith(LANG_CLOSE)
        assert_balanced(text)


@pytest.mark.parametrize('code', TRICKY_CODES)
def test_s2_code_text_is_preserved(code):
    for limit in range(90, 111):
        htmls = split_md(fence(code, 'python'), limit)
        assert len(htmls) > 1
        assert joined_code(pre_parts(htmls), 'language-python') == code


@pytest.mark.parametrize(
    'code', ['x' * 500, '<&>' * 150, '\u00e9\u6f22\U0001f600' * 60]
)
def test_s3_parts_fit_custom_limit(code):
    for limit in range(80, 121):
        htmls = split_md(fence(code, 'python'), limit)
        assert len(htmls) > 1
        assert max(size(text) for text in htmls) <= limit
        assert joined_code(pre_parts(htmls), 'language-python') == code


def test_s3_one_byte_over_the_limit():
    code = 'y' * 300
    message = richify(fence(code, 'python'))
    limit = size(message.html) - 1
    htmls = [part.html for part in split_rich(message, byte_limit=limit)]
    assert len(htmls) > 1
    assert all(size(text) <= limit for text in htmls)
    assert joined_code(pre_parts(htmls), 'language-python') == code


@pytest.mark.parametrize('unit', ['x', '<&>', '\u6f22'])
def test_s3_parts_fit_default_limit(unit):
    code = unit * (70000 // size(unit))
    htmls = rich_htmls(fence(code, 'python'))
    assert len(htmls) > 1
    assert all(size(text) <= DEFAULT_LIMIT for text in htmls)
    assert joined_code(pre_parts(htmls), 'language-python') == code


@pytest.mark.parametrize('convert', [rich_htmls, lambda md: split_md(md, DEFAULT_LIMIT)])
def test_s4_both_entry_points_at_default_limit(convert):
    code = '\n'.join(f'x_{n} = {n}' for n in range(4000))
    htmls = convert(fence(code, 'python'))
    assert len(htmls) > 1
    for text in htmls:
        assert text.startswith(PY_OPEN)
        assert text.endswith(LANG_CLOSE)
        assert size(text) <= DEFAULT_LIMIT
    assert joined_code(pre_parts(htmls), 'language-python') == code


@pytest.mark.parametrize('depth', [1, 2])
@pytest.mark.parametrize('intro', ['', 'intro\n\n'])
def test_s4_code_inside_block_quotes(depth, intro):
    code = '\n'.join(f'v{n} = "</code>"' for n in range(60))
    md = intro + fence(code, 'python')
    for _ in range(depth):
        md = quote(md)
    htmls = split_md(md, 220)
    assert len(htmls) > 1
    for text in htmls:
        assert text.startswith('<blockquote>' * depth)
        assert text.endswith('</blockquote>' * depth)
        assert_balanced(text)
        assert size(text) <= 220
    assert joined_code(pre_parts(htmls), 'language-python') == code


def test_s4_quoted_code_through_telegramify_rich():
    code = '\n'.join(f'x_{n} = {n}' for n in range(4000))
    htmls = rich_htmls(quote(fence(code, 'python')))
    assert len(htmls) > 1
    for text in htmls:
        assert_balanced(text)
        assert size(text) <= DEFAULT_LIMIT
    assert joined_code(pre_parts(htmls), 'language-python') == code


@pytest.mark.parametrize('code', TRICKY_CODES[:4])
def test_s5_plain_block_keeps_pre_only(code):
    for limit in range(60, 81):
        htmls = split_md(fence(code), limit)
        assert len(htmls) > 1
        for text in htmls:
            assert text.startswith('<pre>')
            assert text.endswith('</pre>')
            assert size(text) <= limit
        assert joined_code(pre_parts(htmls), None) == code


def test_s5_plain_block_at_default_limit():
    code = '<&>' * 12000
    htmls = rich_htmls(fence(code))
    assert len(htmls) > 1
    assert all(size(text) <= DEFAULT_LIMIT for text in htmls)
    assert joined_code(pre_parts(htmls), None) == code


def test_s6_message_that_fits_is_unchanged():
    message = richify('hello\n\n' + fence('a </code> b', 'python') + '\n\n' + fence('c'))
    for limit in (size(message.html), DEFAULT_LIMIT):
        parts = split_rich(message, byte_limit=limit)
        assert [part.html for part in parts] == [message.html]


def test_s6_surrounding_content_and_mixed_blocks_stay_in_order():
    first = '\n'.join(f'a{n}' for n in range(80))
    second = '\n'.join(f'b{n}' for n in range(80))
    third = '\n'.join(f'c{n}' for n in range(80))
    md = '\n\n'.join(
        ['before', fence(first, 'python'), fence(second), fence(third, 'js'), 'after']
    )
    htmls = split_md(md, 150)
    assert htmls[0].startswith('<p>before</p>')
    assert htmls[-1].endswith('<p>after</p>')
    assert all(size(text) <= 150 for text in htmls)
    merged = []
    for cls, text in pre_parts(htmls):
        if merged and merged[-1][0] == cls:
            merged[-1][1] += text
        else:
            merged.append([cls, text])
    assert merged == [
        ['language-python', first],
        [None, second],
        ['language-js', third],
    ]
