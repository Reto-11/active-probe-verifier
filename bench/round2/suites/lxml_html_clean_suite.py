import io
import time

import pytest
from lxml import etree, html

from lxml_html_clean import Cleaner

NAMES = ['noscript', 'noembed', 'noframes', 'iframe', 'xmp',
         'title', 'textarea', 'style', 'script']

_OFF = dict(scripts=False, javascript=False, style=False, inline_style=False,
            links=False, meta=False, page_structure=False,
            processing_instructions=False, embedded=False, frames=False,
            forms=False, annoying_tags=False, remove_unknown_tags=False,
            safe_attrs_only=False, add_nofollow=False)


def perm(**kw):
    """Cleaner with comments=False and every other feature switched off."""
    opts = dict(_OFF)
    opts.update(kw)
    return Cleaner(comments=False, **opts)


def build(names, text):
    """<div> with nested elements `names` (outer to inner) around one comment."""
    n = len(names)
    src = '<div>' + '<span>' * n + '<!--x-->' + '</span>' * n + '</div>'
    root = html.fromstring(src)
    for el, name in zip(list(root.iter('span')), names):
        el.tag = name
    next(root.iter(etree.Comment)).text = text
    return root


def comments_of(root):
    return [c.text for c in root.iter(etree.Comment)]


def cleaned_comments(names, text, cleaner=None):
    root = build(names, text)
    (cleaner or perm())(root)
    return comments_of(root)


# ---------------------------------------------------------------- reported case

def test_reported_case_exact():
    h = ('<div><noscript><!--</noscript>'
         '<img src=x onerror=alert(1)>--></noscript></div>')
    assert Cleaner(comments=False).clean_html(h) == '<div><noscript></noscript></div>'


def test_reported_case_bytes():
    h = (b'<div><noscript><!--</noscript>'
         b'<img src=x onerror=alert(1)>--></noscript></div>')
    out = Cleaner(comments=False).clean_html(h)
    assert isinstance(out, bytes)
    assert out == b'<div><noscript></noscript></div>'


def test_reported_case_uppercase_string():
    h = '<div><NOSCRIPT><!--</NoScript ><img src=x>--></NOSCRIPT></div>'
    out = Cleaner(comments=False).clean_html(h)
    assert '<!--' not in out
    assert 'img' not in out


def test_reported_case_tail_text_preserved():
    h = '<div><noscript>a<!--</noscript>-->b</noscript></div>'
    assert Cleaner(comments=False).clean_html(h) == '<div><noscript>ab</noscript></div>'


def test_only_offending_comment_removed_string():
    h = ('<div><noscript><!-- keep --><b>t</b><!--</noscript>--><i>u</i>'
         '<!-- keep2 --></noscript></div>')
    assert Cleaner(comments=False).clean_html(h) == (
        '<div><noscript><!-- keep --><b>t</b><i>u</i><!-- keep2 --></noscript></div>')


def test_in_html_document_string():
    h = ('<html><body><noscript><!--</noscript><img src=x onerror=alert(1)>-->'
         '</noscript><p>hi</p></body></html>')
    out = Cleaner(comments=False).clean_html(h)
    assert '<!--' not in out
    assert 'onerror' not in out
    assert '<p>hi</p>' in out


# ------------------------------------------------------------ every element name

@pytest.mark.parametrize('name', NAMES)
def test_direct_parent_removed(name):
    assert cleaned_comments([name], '</%s>' % name) == []


@pytest.mark.parametrize('name', NAMES)
def test_end_tag_embedded_in_longer_text(name):
    text = ' before </%s> <img src=x onerror=alert(1)> after ' % name
    assert cleaned_comments([name], text) == []


def test_distant_ancestor_all_names():
    for name in NAMES:
        names = [name, 'div', 'p', 'span', 'b']
        assert cleaned_comments(names, '</%s>' % name) == [], name


def test_other_listed_elements_in_between():
    for name in NAMES:
        mid = 'xmp' if name != 'xmp' else 'title'
        mid2 = 'iframe' if name != 'iframe' else 'noembed'
        assert cleaned_comments([name, mid, 'div', mid2], '</%s>' % name) == [], name


def test_outermost_of_several_listed_enclosers():
    # comment contains end tag of the outer listed element only
    assert cleaned_comments(['noscript', 'div', 'textarea'], '</noscript>') == []
    # and of the inner one only
    assert cleaned_comments(['noscript', 'div', 'textarea'], '</textarea>') == []


def test_uppercase_element_names_in_tree():
    for name in NAMES:
        assert cleaned_comments([name.upper()], '</%s>' % name) == [], name
        assert cleaned_comments(['div', name.capitalize()], '</%s>' % name) == [], name


def test_uppercase_comment_text():
    for name in NAMES:
        assert cleaned_comments([name], '</%s>' % name.upper()) == [], name
        assert cleaned_comments([name], '</%s>' % name.capitalize()) == [], name
        assert cleaned_comments([name.upper()], '</%s>' % name.swapcase()) == [], name


# ------------------------------------------------------------ end tag variations

REMOVED_FORMS = [
    '</{n}>',
    '</{n} >',
    '</{n}/>',
    '</{n}/',
    '</{n}\t>',
    '</{n}\n>',
    '</{n} foo=bar',
    '</{n} \"><img src=x onerror=alert(1)>',
    'a </{n}> b',
    'x</{n}x></{n}>',
    '</{n}\tjunk',
    '</{n}\nmore',
]


@pytest.mark.parametrize('form', REMOVED_FORMS)
def test_end_tag_forms_removed(form):
    for name in NAMES:
        assert cleaned_comments([name], form.format(n=name)) == [], (name, form)


KEPT_FORMS = [
    '</{n}x>',
    '</{n}s>',
    '</{n}-x>',
    '</{n}1>',
    '</{n}_>',
    '</{n}:x>',
    '</ {n}>',
    '<{n}>',
    '<{n} >',
    '<{n}/>',
    '{n}>',
    '/{n}>',
    '<!/{n}>',
    '</x{n}>',
    '<b>old</b>',
    '</{n}',
]


@pytest.mark.parametrize('form', KEPT_FORMS)
def test_non_end_tag_forms_kept(form):
    for name in NAMES:
        text = form.format(n=name)
        assert cleaned_comments([name], text) == [text], (name, form)


# ------------------------------------------------------------ must stay unchanged

def test_ordinary_comment_kept_exact():
    h = '<div><!-- <b>old</b> --></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_harmless_example_from_issue():
    h = '<div><!--</noscript><img src=x>--></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_harmless_example_bytes():
    h = b'<div><!--</noscript><img src=x>--></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_commented_out_markup_inside_noscript_kept():
    h = '<div><noscript><!-- <b>old</b> <img src=x> --></noscript></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_end_tag_of_non_enclosing_sibling_kept():
    h = '<div><noscript></noscript><!--</noscript>--></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_end_tag_of_element_that_follows_kept():
    h = '<div><!--</noscript>--><noscript></noscript></div>'
    assert Cleaner(comments=False).clean_html(h) == h


def test_end_tag_in_other_branch_kept_tree():
    root = html.fromstring(
        '<div><noscript><b>x</b></noscript><p><!--c--></p></div>')
    next(root.iter(etree.Comment)).text = '</noscript>'
    perm()(root)
    assert comments_of(root) == ['</noscript>']


def test_different_listed_element_not_enclosing_kept():
    for name in NAMES:
        other = 'iframe' if name != 'iframe' else 'title'
        assert cleaned_comments([name], '</%s>' % other) == ['</%s>' % other], name


def test_unlisted_enclosing_elements_kept():
    for enc in ['div', 'p', 'span', 'b', 'body', 'li']:
        text = '</%s>' % enc
        assert cleaned_comments([enc], text) == [text], enc


def test_descendant_end_tag_not_enclosing_kept():
    # the listed element is a child of the comment's parent, not an ancestor
    root = html.fromstring('<div><!--c--><noscript></noscript></div>')
    next(root.iter(etree.Comment)).text = '</noscript>'
    perm()(root)
    assert comments_of(root) == ['</noscript>']


def test_surrounding_content_untouched_tree():
    root = html.fromstring(
        '<div>t0<noscript>t1<!--c-->t2<b>bold</b></noscript>t3<!-- other -->t4</div>')
    next(root.iter(etree.Comment)).text = ' </noscript> '
    perm()(root)
    assert comments_of(root) == [' other ']
    assert html.tostring(root, encoding='unicode') == (
        '<div>t0<noscript>t1t2<b>bold</b></noscript>t3<!-- other -->t4</div>')


def test_other_comments_in_same_element_kept():
    root = html.fromstring(
        '<div><noscript><!--a--><!--b--><!--c--></noscript></div>')
    cs = list(root.iter(etree.Comment))
    cs[0].text = ' one '
    cs[1].text = '</NOSCRIPT >'
    cs[2].text = ' three '
    perm()(root)
    assert comments_of(root) == [' one ', ' three ']


# ------------------------------------------------------------ conditional / True

def test_conditional_comment_still_removed():
    h = '<div><!--[if IE]><p>x</p><![endif]--></div>'
    assert Cleaner(comments=False).clean_html(h) == '<div></div>'


def test_conditional_comment_inside_noscript_removed_other_kept():
    h = '<div><noscript><!--[if IE]>x<![endif]--><!-- ok --></noscript></div>'
    assert Cleaner(comments=False).clean_html(h) == (
        '<div><noscript><!-- ok --></noscript></div>')


def test_comments_true_removes_everything():
    h = '<div><!-- a --><noscript><!-- b --><!--</noscript>--></noscript></div>'
    assert Cleaner(comments=True).clean_html(h) == '<div><noscript></noscript></div>'


def test_comments_true_removes_tree_comments():
    for name in NAMES:
        for text in ('</%s>' % name, ' plain '):
            root = build([name], text)
            Cleaner(comments=True, **_OFF)(root)
            assert comments_of(root) == []


# ------------------------------------------------------------ other options / inputs

OPTION_SETS = [
    {},
    {'javascript': False},
    {'scripts': False},
    {'style': True},
    {'safe_attrs_only': False},
    {'page_structure': False},
    {'embedded': False, 'frames': False},
    {'forms': False},
    {'remove_unknown_tags': False},
    {'allow_tags': {'div', 'noscript', 'img'}, 'remove_unknown_tags': False},
    {'add_nofollow': True},
    {'kill_tags': ['b']},
    {'processing_instructions': False, 'meta': False, 'links': False},
]


@pytest.mark.parametrize('opts', OPTION_SETS)
def test_removal_independent_of_other_options(opts):
    h = ('<div><noscript><!--</noscript>'
         '<img src=x onerror=alert(1)>--></noscript></div>')
    out = Cleaner(comments=False, **opts).clean_html(h)
    assert '<!--' not in out
    assert Cleaner(comments=False, **opts).clean_html(h.encode()).find(b'<!--') == -1


@pytest.mark.parametrize('opts', OPTION_SETS)
def test_ordinary_comment_kept_with_other_options(opts):
    h = '<div><!-- x --></div>'
    assert Cleaner(comments=False, **opts).clean_html(h) == h


@pytest.mark.parametrize('opts', OPTION_SETS)
def test_tree_removal_with_other_options(opts):
    root = html.fromstring(
        '<div><noscript><p><!--c--></p></noscript></div>')
    next(root.iter(etree.Comment)).text = '</noscript><img src=x onerror=alert(1)>'
    Cleaner(comments=False, **opts)(root)
    assert comments_of(root) == []


def test_clean_html_on_element_returns_cleaned():
    root = build(['noscript', 'div'], '</noscript>')
    out = perm().clean_html(root)
    assert comments_of(out) == []


def test_clean_html_on_element_keeps_harmless():
    root = build(['div'], '</noscript>')
    out = perm().clean_html(root)
    assert comments_of(out) == ['</noscript>']


def test_elementtree_input_in_place():
    h = ('<html><body><div><noscript><!--</noscript><img src=x onerror=1>-->'
         '</noscript><!-- ok --></div></body></html>')
    tree = html.parse(io.StringIO(h))
    Cleaner(comments=False)(tree)
    assert comments_of(tree.getroot()) == [' ok ']


def test_elementtree_input_clean_html():
    h = ('<html><body><div><noscript><!--</noscript><img src=x onerror=1>-->'
         '</noscript></div></body></html>')
    tree = html.parse(io.StringIO(h))
    out = Cleaner(comments=False).clean_html(tree)
    root = out.getroot() if hasattr(out, 'getroot') else out
    assert comments_of(root) == []


def test_document_fromstring_input():
    h = ('<html><body><noscript><!--</noscript><img src=x onerror=1>-->'
         '</noscript></body></html>')
    doc = html.document_fromstring(h)
    Cleaner(comments=False)(doc)
    assert comments_of(doc) == []


XHTML_NS = 'xmlns="http://www.w3.org/1999/xhtml"'


def test_xhtml_tree_removed():
    x = ('<div %s><noscript><!--</noscript><img src="x" onerror="alert(1)"/>-->'
         '</noscript><!-- ok --></div>' % XHTML_NS)
    root = etree.fromstring(x, html.XHTMLParser())
    Cleaner(comments=False)(root)
    assert comments_of(root) == [' ok ']


def test_xhtml_tree_harmless_kept_and_clean_html():
    x = ('<div %s><!--</noscript>--><noscript><!--</NoScript >--></noscript></div>'
         % XHTML_NS)
    root = etree.fromstring(x, html.XHTMLParser())
    out = Cleaner(comments=False).clean_html(root)
    assert comments_of(out) == ['</noscript>']


# ------------------------------------------------------------ larger inputs

def test_many_comments_string():
    n = 2000
    h = '<div><noscript>' + ('<!--</noscript>-->' + '<!-- ok -->') * n + '</noscript></div>'
    out = Cleaner(comments=False).clean_html(h)
    assert out.count('<!-- ok -->') == n
    assert '<!--</noscript' not in out


def test_deep_nesting_removed():
    names = ['noscript'] + ['div'] * 150
    assert cleaned_comments(names, '</noscript>') == []


def test_deep_nesting_harmless_kept():
    names = ['div'] * 150
    assert cleaned_comments(names, '</noscript>') == ['</noscript>']


def test_long_comment_with_end_tag_at_end():
    text = 'a ' * 100000 + '</noscript>'
    assert cleaned_comments(['noscript'], text) == []


def test_long_comment_with_end_tag_at_start():
    text = '</textarea>' + 'a ' * 100000
    assert cleaned_comments(['div', 'textarea'], text) == []


def test_long_harmless_comment_kept_and_fast():
    text = '</noscript' * 20000
    t0 = time.time()
    assert cleaned_comments(['noscript'], text) == [text]
    assert time.time() - t0 < 10


def test_long_repeated_prefix_then_terminator_removed_fast():
    text = '</noscript' * 20000 + '>'
    t0 = time.time()
    assert cleaned_comments(['noscript'], text) == []
    assert time.time() - t0 < 10


def test_many_lt_slash_fast():
    text = '</' * 100000
    t0 = time.time()
    assert cleaned_comments(['noscript', 'div'], text) == [text]
    assert time.time() - t0 < 10


def test_many_comments_tree_mixed():
    root = html.fromstring('<div><noscript>' + '<!--x-->' * 1000 + '</noscript></div>')
    for i, c in enumerate(list(root.iter(etree.Comment))):
        c.text = ' </noscript> ' if i % 2 else ' keep %d ' % i
    perm()(root)
    left = comments_of(root)
    assert len(left) == 500
    assert all(t.startswith(' keep ') for t in left)
