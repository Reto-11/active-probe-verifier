import re
from html import unescape
from html.parser import HTMLParser

import pytest

from telegramify_markdown.rich import richify, split_rich, telegramify_rich

DEFAULT_LIMIT = 32768
BIG = 10_000_000

PRE_RE = re.compile(r'<pre>(<code class="[^"]*">)?(.*?)(</code>)?</pre>', re.DOTALL)
VOID = {"br", "hr", "img", "wbr", "input", "meta", "link"}


def html_of(item):
    if hasattr(item, "to_dict"):
        return item.to_dict()["html"]
    return item.html


def nbytes(s):
    return len(s.encode("utf-8"))


class _Balance(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}> with stack {self.stack}")
        else:
            self.stack.pop()


def assert_balanced(h):
    p = _Balance()
    p.feed(h)
    p.close()
    assert not p.errors, (p.errors, h[:200])
    assert not p.stack, (p.stack, h[:200])


def pres(h):
    return PRE_RE.findall(h)


def fence(code, lang="python", prefix=""):
    lines = ("```" + lang + "\n" + code + "\n```").split("\n")
    return "\n".join(prefix + ln for ln in lines)


def make_code(n=200):
    return "\n".join(f"print({i})" for i in range(n))


def original(md):
    h = html_of(richify(md))
    found = pres(h)
    assert len(found) == 1, h[:300]
    open_tag, code, _ = found[0]
    return h, open_tag, unescape(code)


def check_parts(parts_html, open_tag, code, limit):
    assert len(parts_html) > 1
    joined = []
    for h in parts_html:
        assert nbytes(h) <= limit, (nbytes(h), limit)
        assert_balanced(h)
        assert "&lt;/code&gt;" not in h.replace(escaped_marker, "") if (escaped_marker := "") else True
        found = pres(h)
        for o, c, cl in found:
            assert o == open_tag
            if open_tag:
                assert cl == "</code>"
            else:
                assert cl == ""
        if open_tag == "":
            assert "<code" not in h
        joined.extend(unescape(c) for _, c, _ in found)
    assert "".join(joined) == code


def split_parts(md, limit):
    return [html_of(p) for p in split_rich(richify(md), byte_limit=limit)]


# ---------- reported case ----------

def test_issue_example_every_part_complete():
    md = "```python\n" + "print(1)\n" * 20 + "```"
    h, open_tag, code = original(md)
    assert open_tag == '<code class="language-python">'
    parts = split_parts(md, 120)
    check_parts(parts, open_tag, code, 120)
    for p in parts:
        assert p.startswith('<pre><code class="language-python">')
        assert p.endswith("</code></pre>")


def test_issue_example_last_part_no_stray_code_text():
    parts = split_parts("```python\n" + "print(1)\n" * 20 + "```", 120)
    for p in parts:
        assert "&lt;/code&gt;" not in p
        assert "&lt;code" not in p


@pytest.mark.parametrize("limit", [100, 120, 200, 333, 1000])
def test_various_limits(limit):
    md = fence(make_code(300))
    _, o, code = original(md)
    check_parts(split_parts(md, limit), o, code, limit)


def test_telegramify_rich_default_limit():
    code = "\n".join(f"x_{n} = {n}" for n in range(8000))
    md = f"```python\n{code}\n```"
    result = telegramify_rich(md)
    htmls = [html_of(r) for r in result]
    _, o, orig = original(md)
    assert orig == code
    check_parts(htmls, o, code, DEFAULT_LIMIT)
    assert o == '<code class="language-python">'


def test_telegramify_rich_no_language_default_limit():
    code = "\n".join(f"line {n}" for n in range(8000))
    md = f"```\n{code}\n```"
    htmls = [html_of(r) for r in telegramify_rich(md)]
    _, o, orig = original(md)
    assert o == ""
    check_parts(htmls, o, code, DEFAULT_LIMIT)


def test_telegramify_rich_multibyte_default_limit():
    code = "\n".join("日本語のテキスト😀 " * 5 for _ in range(1500))
    md = f"```js\n{code}\n```"
    htmls = [html_of(r) for r in telegramify_rich(md)]
    _, o, orig = original(md)
    check_parts(htmls, o, orig, DEFAULT_LIMIT)


# ---------- languages ----------

@pytest.mark.parametrize(
    "lang",
    ["python", "c++", "c#", "objective-c", "js.x", "a&b", "a<b>c", "a'b", 'a"b', "x-y_z", "f#m", "sh;ls"],
)
def test_language_strings(lang):
    md = fence(make_code(150), lang)
    _, o, code = original(md)
    assert o.startswith("<code")
    check_parts(split_parts(md, 300), o, code, 300)


def test_language_with_escaped_chars_open_tag_identical():
    md = fence(make_code(150), 'a<b>&"c')
    _, o, code = original(md)
    parts = split_parts(md, 400)
    check_parts(parts, o, code, 400)
    for p in parts:
        assert p.startswith("<pre>" + o)


def test_long_language_name():
    lang = "lang" * 10
    md = fence(make_code(200), lang)
    _, o, code = original(md)
    check_parts(split_parts(md, 300), o, code, 300)


# ---------- code content ----------

def test_code_containing_html_tags_and_entities():
    code = "\n".join(f'<div class="a">&amp; &lt;{i}&gt; </code></pre></div>' for i in range(80))
    md = fence(code, "html")
    _, o, orig = original(md)
    assert orig == code
    check_parts(split_parts(md, 300), o, orig, 300)


def test_code_with_blank_lines():
    code = "a = 1\n\n\n\nb = 2\n\n" + "\n\n".join(f"c{i} = {i}" for i in range(100)) + "\n\nz"
    md = fence(code)
    _, o, orig = original(md)
    check_parts(split_parts(md, 200), o, orig, 200)


def test_code_with_leading_whitespace_and_indentation():
    code = "\n".join("    " * (i % 4) + f"v{i} = {i}" for i in range(150))
    md = fence(code)
    _, o, orig = original(md)
    check_parts(split_parts(md, 250), o, orig, 250)


def test_single_very_long_line():
    code = "x" * 6000
    md = fence(code)
    _, o, orig = original(md)
    check_parts(split_parts(md, 400), o, orig, 400)


def test_single_long_line_of_escaped_chars():
    code = "<&>" * 1500
    md = fence(code)
    _, o, orig = original(md)
    assert orig == code
    check_parts(split_parts(md, 400), o, orig, 400)


def test_multibyte_code_respects_byte_limit():
    code = "\n".join(f"s{i} = '日本語😀é'" for i in range(200))
    md = fence(code)
    _, o, orig = original(md)
    check_parts(split_parts(md, 250), o, orig, 250)


def test_code_literal_backticks_tilde():
    code = "\n".join(f"echo `date` ~ {i}" for i in range(100))
    md = "~~~bash\n" + code + "\n~~~"
    _, o, orig = original(md)
    check_parts(split_parts(md, 250), o, orig, 250)


# ---------- no language ----------

def test_no_language_split_plain_pre():
    md = fence(make_code(200), "")
    _, o, code = original(md)
    assert o == ""
    parts = split_parts(md, 150)
    check_parts(parts, o, code, 150)
    for p in parts:
        assert p.startswith("<pre>") and p.endswith("</pre>")
        assert "<code" not in p


def test_no_language_html_chars():
    code = "\n".join(f"<{i}> & </{i}>" for i in range(150))
    md = fence(code, "")
    _, o, orig = original(md)
    check_parts(split_parts(md, 200), o, orig, 200)


# ---------- unchanged behaviour ----------

def test_fitting_message_unchanged():
    md = "```python\nprint(1)\n```"
    msg = richify(md)
    out = split_rich(msg, byte_limit=BIG)
    assert len(out) == 1
    assert out[0].html == msg.html


def test_fitting_message_with_text_unchanged():
    msg = richify("hello\n\n```python\nprint(1)\n```\n\nbye")
    out = split_rich(msg)
    assert len(out) == 1
    assert out[0].html == msg.html


def test_exactly_at_limit_not_split():
    msg = richify(fence("a = 1"))
    n = nbytes(msg.html)
    out = split_rich(msg, byte_limit=n)
    assert len(out) == 1
    assert out[0].html == msg.html


def test_short_telegramify_rich_single_message():
    res = telegramify_rich("```python\nprint(1)\n```")
    assert len(res) == 1
    assert html_of(res[0]) == html_of(richify("```python\nprint(1)\n```"))


def test_plain_paragraph_split_still_works():
    md = "\n\n".join(f"paragraph number {i}" for i in range(100))
    parts = split_parts(md, 300)
    assert len(parts) > 1
    for p in parts:
        assert nbytes(p) <= 300
        assert_balanced(p)
    text = "".join(re.sub(r"<[^>]+>", " ", p) for p in parts)
    for i in range(100):
        assert f"paragraph number {i}" in text


# ---------- surrounding content ----------

def test_surrounding_content_in_order():
    code = make_code(200)
    md = "BEFOREMARK\n\n" + fence(code) + "\n\nAFTERMARK"
    _, o, orig = original(fence(code))
    parts = split_parts(md, 250)
    assert len(parts) > 2
    for p in parts:
        assert nbytes(p) <= 250
        assert_balanced(p)
    whole = "".join(parts)
    assert whole.index("BEFOREMARK") < whole.index("<pre>") < whole.index("AFTERMARK")
    assert "BEFOREMARK" in parts[0]
    assert "AFTERMARK" in parts[-1]
    found = [x for p in parts for x in pres(p)]
    assert all(f[0] == o and f[2] == "</code>" for f in found)
    assert "".join(unescape(f[1]) for f in found) == orig


def test_multiple_blocks_each_split():
    c1 = "\n".join(f"a{i}" for i in range(150))
    c2 = "\n".join(f"b{i}" for i in range(150))
    md = fence(c1, "python") + "\n\ntext between\n\n" + fence(c2, "rust")
    parts = split_parts(md, 250)
    for p in parts:
        assert nbytes(p) <= 250
        assert_balanced(p)
    py = "".join(unescape(c) for p in parts for o, c, _ in pres(p) if o == '<code class="language-python">')
    rs = "".join(unescape(c) for p in parts for o, c, _ in pres(p) if o == '<code class="language-rust">')
    assert py == c1
    assert rs == c2
    assert "text between" in "".join(parts)


def test_mixed_language_and_plain_blocks():
    c1 = "\n".join(f"a{i}" for i in range(120))
    c2 = "\n".join(f"b{i}" for i in range(120))
    md = fence(c1, "python") + "\n\n" + fence(c2, "")
    parts = split_parts(md, 250)
    plain = "".join(unescape(c) for p in parts for o, c, _ in pres(p) if o is None or o == "")
    lang = "".join(unescape(c) for p in parts for o, c, _ in pres(p) if o)
    assert plain == c2
    assert lang == c1
    for p in parts:
        assert nbytes(p) <= 250
        assert_balanced(p)


def test_telegramify_rich_surrounding_content():
    code = "\n".join(f"x_{n} = {n}" for n in range(6000))
    md = "INTRO\n\n" + f"```python\n{code}\n```" + "\n\nOUTRO"
    htmls = [html_of(r) for r in telegramify_rich(md)]
    assert len(htmls) > 1
    assert "INTRO" in htmls[0]
    assert "OUTRO" in htmls[-1]
    for h in htmls:
        assert nbytes(h) <= DEFAULT_LIMIT
        assert_balanced(h)
    found = [x for h in htmls for x in pres(h)]
    assert all(f[0] == '<code class="language-python">' for f in found)
    assert "".join(unescape(f[1]) for f in found) == code


# ---------- block quotes ----------

def check_quote_parts(parts, open_tag, code, limit):
    for p in parts:
        assert p.count("<blockquote") == p.count("</blockquote>")
        assert p.count("<blockquote") >= 1
    check_parts(parts, open_tag, code, limit)


def test_quote_with_language_block():
    code = make_code(200)
    md = fence(code, "python", prefix="> ")
    _, o, orig = original(md)
    assert orig == code
    parts = split_parts(md, 300)
    check_quote_parts(parts, o, orig, 300)


def test_quote_with_plain_block():
    code = make_code(200)
    md = fence(code, "", prefix="> ")
    _, o, orig = original(md)
    parts = split_parts(md, 300)
    check_quote_parts(parts, o, orig, 300)


def test_nested_quote_with_language_block():
    code = make_code(200)
    md = fence(code, "python", prefix="> > ")
    _, o, orig = original(md)
    assert orig == code
    parts = split_parts(md, 400)
    check_quote_parts(parts, o, orig, 400)


def test_triple_nested_quote():
    code = make_code(150)
    md = fence(code, "go", prefix="> > > ")
    _, o, orig = original(md)
    parts = split_parts(md, 500)
    check_quote_parts(parts, o, orig, 500)


def test_quote_with_text_and_code():
    code = make_code(200)
    md = "> QUOTEHEAD\n>\n" + fence(code, "python", prefix="> ") + "\n\nTAIL"
    _, o, orig = original(fence(code, "python"))
    parts = split_parts(md, 350)
    assert len(parts) > 2
    for p in parts:
        assert nbytes(p) <= 350
        assert_balanced(p)
    assert "QUOTEHEAD" in parts[0]
    assert "TAIL" in parts[-1]
    found = [x for p in parts for x in pres(p)]
    assert all(f[0] == o for f in found)
    assert "".join(unescape(f[1]) for f in found) == orig


def test_telegramify_rich_quote_default_limit():
    code = "\n".join(f"x_{n} = {n}" for n in range(6000))
    md = fence(code, "python", prefix="> ")
    htmls = [html_of(r) for r in telegramify_rich(md)]
    assert len(htmls) > 1
    for h in htmls:
        assert nbytes(h) <= DEFAULT_LIMIT
        assert h.count("<blockquote") == h.count("</blockquote>")
        assert_balanced(h)
    found = [x for h in htmls for x in pres(h)]
    assert all(f[0] == '<code class="language-python">' and f[2] == "</code>" for f in found)
    assert "".join(unescape(f[1]) for f in found) == code


def test_quote_code_escaped_content():
    code = "\n".join(f"<b>{i}</b> & </code>" for i in range(100))
    md = fence(code, "html", prefix="> ")
    _, o, orig = original(md)
    parts = split_parts(md, 400)
    check_quote_parts(parts, o, orig, 400)


# ---------- idempotence / re-splitting ----------

def test_resplitting_parts_keeps_validity():
    md = fence(make_code(300))
    _, o, code = original(md)
    first = split_rich(richify(md), byte_limit=400)
    again = []
    for part in first:
        again.extend(split_rich(part, byte_limit=200))
    htmls = [html_of(p) for p in again]
    check_parts(htmls, o, code, 200)


def test_split_rich_default_limit_on_large_block():
    code = "\n".join(f"x_{n} = {n}" for n in range(8000))
    md = fence(code)
    _, o, orig = original(md)
    parts = [html_of(p) for p in split_rich(richify(md))]
    check_parts(parts, o, orig, DEFAULT_LIMIT)
