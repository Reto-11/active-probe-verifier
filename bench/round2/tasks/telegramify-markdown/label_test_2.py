import re
from html import unescape

import pytest

from telegramify_markdown.rich import richify, split_rich, telegramify_rich

DEFAULT_LIMIT = 32768

SEG_ANY = re.compile(
    r'<pre><code class="([^"]*)">(.*?)</code></pre>|<pre>(.*?)</pre>', re.S
)
OPEN_RE = re.compile(r'<pre><code class="[^"]*">')
QUOTE_TAG = re.compile(r'<(/?)blockquote>')


def fence(lang, code):
    return f"```{lang}\n{code}\n```"


def quote(md, depth=1):
    prefix = '> ' * depth
    return '\n'.join((prefix + line) if line else prefix.rstrip() for line in md.split('\n'))


def segments(h):
    out = []
    for m in SEG_ANY.finditer(h):
        if m.group(1) is not None:
            lang, body = m.group(1), m.group(2)
        else:
            lang, body = None, m.group(3)
        assert '<' not in body, h
        out.append((lang, unescape(body), m.start()))
    assert h.count('<pre') == len(out) == h.count('</pre>'), h
    n_lang = sum(1 for s in out if s[0] is not None)
    assert h.count('<code') == n_lang == h.count('</code>'), h
    return out


def quote_depth_ok(h):
    depth = 0
    for m in QUOTE_TAG.finditer(h):
        depth += -1 if m.group(1) else 1
        assert depth >= 0, h
    assert depth == 0, h


def depth_at(h, pos):
    depth = 0
    for m in QUOTE_TAG.finditer(h, 0, pos):
        depth += -1 if m.group(1) else 1
    return depth


def nbytes(s):
    return len(s.encode('utf-8'))


def open_tag_of(h):
    m = OPEN_RE.search(h)
    assert m is not None, h
    return m.group(0)


def lines(n, fmt='print({i})  # line {i}'):
    return '\n'.join(fmt.format(i=i) for i in range(n))


def tg_htmls(md):
    return [item.to_dict()['html'] for item in telegramify_rich(md)]


def check_top_level_lang_parts(htmls, open_tag, code, limit):
    assert len(htmls) > 1
    joined = []
    for h in htmls:
        assert nbytes(h) <= limit
        assert h.startswith(open_tag), h
        assert h.endswith('</code></pre>'), h
        segs = segments(h)
        assert len(segs) == 1
        assert segs[0][0] == open_tag[len('<pre><code class="'):-2]
        joined.append(segs[0][1])
    assert ''.join(joined) == code


def test_s1_issue_example_every_part_is_complete_block():
    code = 'print(1)\n' * 19 + 'print(1)'
    msg = richify('```python\n' + 'print(1)\n' * 20 + '```')
    parts = split_rich(msg, byte_limit=120)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, 120)


@pytest.mark.parametrize('lang', ['c++', 'objective-c', 'x<y>', 'a&b', 'q"uote', 'python,ignore', '\u65e5\u672c\u8a9e', 'x' * 40])
def test_s1_language_strings_with_punctuation(lang):
    code = lines(60)
    msg = richify(fence(lang, code))
    open_tag = open_tag_of(msg.html)
    parts = split_rich(msg, byte_limit=300)
    check_top_level_lang_parts([p.html for p in parts], open_tag, code, 300)


def test_s1_escaped_language_through_telegramify_rich():
    lang = 'a&b<c>"d'
    code = lines(3000, 'value_{i} = {i}')
    md = fence(lang, code)
    open_tag = open_tag_of(richify(md).html)
    check_top_level_lang_parts(tg_htmls(md), open_tag, code, DEFAULT_LIMIT)


def test_s1_single_long_line_without_newlines():
    code = 'a' * 1000
    msg = richify(fence('python', code))
    parts = split_rich(msg, byte_limit=120)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, 120)


def test_s2_code_with_html_tags_entities_and_blank_lines():
    chunk = '<b>bold</b> &amp; &lt; </code></pre> <pre><code class="x">\n\n\n  indented &nbsp; &#65;'
    code = '\n'.join([chunk] * 15)
    msg = richify(fence('html', code))
    parts = split_rich(msg, byte_limit=150)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-html">', code, 150)


def test_s2_escape_heavy_code():
    code = '&<>"\'' * 300
    msg = richify(fence('js', code))
    parts = split_rich(msg, byte_limit=100)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-js">', code, 100)


def test_s2_multibyte_code():
    code = lines(80, '\u4e2d\u6587 {i} \U0001f642 \u00e9 = "\u00fc"')
    msg = richify(fence('python', code))
    parts = split_rich(msg, byte_limit=100)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, 100)


def test_s3_exact_limit_boundary():
    code = lines(30)
    msg = richify(fence('python', code))
    n = nbytes(msg.html)
    same = split_rich(msg, byte_limit=n)
    assert len(same) == 1 and same[0].html == msg.html
    parts = split_rich(msg, byte_limit=n - 1)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, n - 1)


def test_s3_default_limit_in_split_rich():
    code = lines(3000, "value_{i} = '<{i}>' & \u00e9")
    msg = richify(fence('python', code))
    assert nbytes(msg.html) > DEFAULT_LIMIT
    parts = split_rich(msg)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, DEFAULT_LIMIT)


@pytest.mark.parametrize('limit', [60, 61, 64, 97, 128, 1000])
def test_s3_various_limits(limit):
    code = lines(40, 'x&{i} = "\U0001f600<\u00e9>"')
    msg = richify(fence('python', code))
    parts = split_rich(msg, byte_limit=limit)
    check_top_level_lang_parts([p.html for p in parts], '<pre><code class="language-python">', code, limit)


def test_s4_telegramify_rich_escape_expansion():
    code = lines(1500, '<<<<<<{i}>>>>>> &&')
    md = fence('python', code)
    htmls = tg_htmls(md)
    check_top_level_lang_parts(htmls, '<pre><code class="language-python">', code, DEFAULT_LIMIT)


def check_quoted(htmls, code, limit, depth, cls='language-python'):
    assert len(htmls) > 1
    joined = []
    for h in htmls:
        assert nbytes(h) <= limit
        quote_depth_ok(h)
        for lang, body, pos in segments(h):
            assert lang == cls
            assert depth_at(h, pos) == depth
            joined.append(body)
    assert ''.join(joined) == code


def test_s4_quote_split_rich():
    code = lines(60)
    msg = richify(quote(fence('python', code)))
    parts = split_rich(msg, byte_limit=200)
    check_quoted([p.html for p in parts], code, 200, 1)


def test_s4_quote_telegramify_rich():
    code = lines(3000, 'value_{i} = {i}')
    check_quoted(tg_htmls(quote(fence('python', code))), code, DEFAULT_LIMIT, 1)


def test_s4_nested_quote_split_rich():
    code = lines(60, 'y<{i}> = &{i}')
    msg = richify(quote(fence('c++', code), depth=2))
    parts = split_rich(msg, byte_limit=260)
    check_quoted([p.html for p in parts], code, 260, 2, cls='language-c++')


def test_s4_nested_quote_telegramify_rich():
    code = lines(3000, 'value_{i} = {i}')
    check_quoted(tg_htmls(quote(fence('python', code), depth=2)), code, DEFAULT_LIMIT, 2)


def test_s4_quote_with_surrounding_text_keeps_order():
    code = lines(50)
    md = quote('intro text\n\n' + fence('python', code) + '\n\noutro text')
    msg = richify(md)
    parts = split_rich(msg, byte_limit=200)
    htmls = [p.html for p in parts]
    check_quoted(htmls, code, 200, 1)
    all_html = ''.join(htmls)
    assert all_html.count('intro text') == 1 and all_html.count('outro text') == 1
    assert all_html.index('intro text') < all_html.index('<pre')
    assert all_html.index('outro text') > all_html.rindex('</pre>')
    for h in htmls:
        for marker in ('intro text', 'outro text'):
            if marker in h:
                assert depth_at(h, h.index(marker)) == 1


def check_plain(htmls, code, limit, depth=0):
    assert len(htmls) > 1
    joined = []
    for h in htmls:
        assert nbytes(h) <= limit
        assert '<code' not in h
        quote_depth_ok(h)
        for lang, body, pos in segments(h):
            assert lang is None
            assert depth_at(h, pos) == depth
            joined.append(body)
    assert ''.join(joined) == code


def test_s5_no_language_split_rich():
    code = lines(60, '<code>{i}</code> &amp;')
    msg = richify(fence('', code))
    assert msg.html.startswith('<pre>') and '<code' not in msg.html
    parts = split_rich(msg, byte_limit=120)
    for p in parts:
        assert p.html.startswith('<pre>') and p.html.endswith('</pre>')
    check_plain([p.html for p in parts], code, 120)


def test_s5_indented_code_block():
    code = lines(60, 'z = <{i}>')
    md = '\n'.join('    ' + line for line in code.split('\n'))
    msg = richify(md)
    parts = split_rich(msg, byte_limit=100)
    check_plain([p.html for p in parts], code, 100)


def test_s5_no_language_telegramify_rich():
    code = lines(3000, 'value_{i} = {i}')
    check_plain(tg_htmls(fence('', code)), code, DEFAULT_LIMIT)


def test_s5_no_language_in_quote():
    code = lines(60)
    msg = richify(quote(fence('', code)))
    parts = split_rich(msg, byte_limit=150)
    check_plain([p.html for p in parts], code, 150, depth=1)


def test_s6_short_message_unchanged():
    md = 'intro\n\n' + fence('a&b"c', '<b>x</b> &amp;\n\ny') + '\n\n> quoted\n\n' + fence('', 'plain')
    msg = richify(md)
    parts = split_rich(msg)
    assert len(parts) == 1 and parts[0].html == msg.html
    parts = split_rich(msg, byte_limit=nbytes(msg.html))
    assert len(parts) == 1 and parts[0].html == msg.html


def test_s6_short_message_telegramify_rich():
    md = 'intro\n\n' + fence('python', lines(20)) + '\n\n> outro'
    htmls = tg_htmls(md)
    assert htmls == [richify(md).html]


def test_s6_surrounding_content_in_order():
    code = lines(60)
    md = '# Title\n\nintro para\n\n' + fence('python', code) + '\n\noutro para\n\n- item one'
    msg = richify(md)
    parts = split_rich(msg, byte_limit=150)
    htmls = [p.html for p in parts]
    joined = []
    for h in htmls:
        assert nbytes(h) <= 150
        for lang, body, _ in segments(h):
            assert lang == 'language-python'
            joined.append(body)
    assert ''.join(joined) == code
    all_html = ''.join(htmls)
    positions = [all_html.index(m) for m in ('Title', 'intro para')]
    positions += [all_html.index('<pre'), all_html.rindex('</pre>')]
    positions += [all_html.index(m) for m in ('outro para', 'item one')]
    assert positions == sorted(positions)


def test_s6_several_blocks_keep_kind_and_order():
    c1, c2, c3 = lines(40, 'py{i}'), lines(40, 'plain{i}'), lines(40, 'rs<{i}>')
    md = fence('python', c1) + '\n\nmiddle\n\n' + fence('', c2) + '\n\n' + fence('rust', c3)
    parts = split_rich(richify(md), byte_limit=130)
    seen = []
    for p in parts:
        assert nbytes(p.html) <= 130
        seen.extend((lang, body) for lang, body, _ in segments(p.html))
    kinds = [lang for lang, _ in seen]
    order = {'language-python': 0, None: 1, 'language-rust': 2}
    assert set(kinds) == set(order)
    assert [order[k] for k in kinds] == sorted(order[k] for k in kinds)
    assert ''.join(b for l, b in seen if l == 'language-python') == c1
    assert ''.join(b for l, b in seen if l is None) == c2
    assert ''.join(b for l, b in seen if l == 'language-rust') == c3


def test_s6_repeated_splits_and_resplit_parts():
    code = lines(50, 'q<{i}>&')
    msg = richify(fence('python', code))
    original = msg.html
    first = [p.html for p in split_rich(msg, byte_limit=150)]
    second = [p.html for p in split_rich(msg, byte_limit=150)]
    assert msg.html == original
    assert first == second
    check_top_level_lang_parts(first, '<pre><code class="language-python">', code, 150)
    for p in split_rich(msg, byte_limit=150):
        again = split_rich(p, byte_limit=150)
        assert len(again) == 1 and again[0].html == p.html
