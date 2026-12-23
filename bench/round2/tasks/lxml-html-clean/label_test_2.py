import pytest
import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


LISTED = ['noscript', 'noembed', 'noframes', 'iframe', 'xmp', 'title',
          'textarea', 'style', 'script']


def keep_all():
    # A cleaner that keeps every enclosing element in place, so that only
    # the comment rule decides what happens to the comments.
    return Cleaner(comments=False, scripts=False, javascript=False,
                   style=False, inline_style=False, links=False, meta=False,
                   page_structure=False, processing_instructions=False,
                   embedded=False, frames=False, forms=False,
                   annoying_tags=False, remove_unknown_tags=False,
                   safe_attrs_only=False)


def build(markup, texts):
    root = lxml.html.fromstring(markup)
    for el in list(root.iter(etree.Element)):
        new = el.get('data-as')
        if new is not None:
            del el.attrib['data-as']
            el.tag = new
    for c in list(root.iter(etree.Comment)):
        if c.text in texts:
            c.text = texts[c.text]
    return root


def comment_texts(root):
    return [c.text for c in root.iter(etree.Comment)]


def test_s1_issue_example_default_options():
    html = ('<div><noscript><!--</noscript>'
            '<img src=x onerror=alert(1)>--></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript></noscript></div>')


@pytest.mark.parametrize('name', LISTED)
def test_s1_each_listed_element(name):
    root = build('<div><span data-as="%s"><!--A--><!--B--></span><!--C--></div>' % name,
                 {'A': '</%s><img src=x onerror=alert(1)>' % name,
                  'B': ' plain ',
                  'C': '</%s>' % name})
    keep_all()(root)
    assert root[0].tag == name
    assert comment_texts(root) == [' plain ', '</%s>' % name]


def test_s1_style_with_default_other_options():
    root = build('<div><div data-as="style"><!--A--><!--B--></div></div>',
                 {'A': '</style><img src=x onerror=alert(1)>', 'B': ' ok '})
    Cleaner(comments=False)(root)
    assert root.find('.//style') is not None
    assert comment_texts(root) == [' ok ']


def test_s2_deep_nesting():
    html = ('<div><noscript><div><p><span><!--</noscript><img src=x>-->'
            '</span></p></div></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript><div><p><span></span></p></div></noscript></div>')


def test_s2_other_listed_element_in_between():
    root = build('<div><div data-as="noscript"><div><div data-as="textarea">'
                 '<b><!--A--><!--B--><!--C--><!--D--></b></div></div></div></div>',
                 {'A': '</noscript><img src=x onerror=alert(1)>',
                  'B': '</textarea><img src=x>',
                  'C': '</title>',
                  'D': ' keep '})
    keep_all()(root)
    assert root.find('.//textarea') is not None
    assert comment_texts(root) == ['</title>', ' keep ']


def test_s2_surrounding_text_elements_and_comments_stay():
    html = ('<div><noscript>a<!--</noscript>-->b<!-- keep -->c<b>d</b>'
            '<!--</NOSCRIPT >-->e</noscript>f</div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript>ab<!-- keep -->c<b>d</b>e</noscript>f</div>')


def test_s2_repeated_offending_comments_all_removed():
    html = ('<div><noscript><!--</noscript>--><!--</noscript/>--></noscript>'
            '<p>x</p><noscript><!--</noscript>-->y</noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript></noscript><p>x</p><noscript>y</noscript></div>')


@pytest.mark.parametrize('term', [' ', '\t', '\n', '/', '>'])
def test_s3_terminators(term):
    root = build('<div><div data-as="noscript"><!--A--><!--B--></div></div>',
                 {'A': 'x</noscript' + term + 'y', 'B': ' ok '})
    keep_all()(root)
    assert comment_texts(root) == [' ok ']


def test_s3_case_of_end_tag_and_position_in_text():
    html = ('<div><noscript><!--</NoScRiPt><img src=x>-->'
            '<!-- see <b>x</b> then </noscript> later --><!-- k --></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript><!-- k --></noscript></div>')


def test_s3_case_of_element_name():
    root = build('<div><div data-as="NOSCRIPT"><!--A--><!--B--></div>'
                 '<div data-as="TiTle"><!--C--><!--D--></div></div>',
                 {'A': '</noscript><img src=x>', 'B': ' fine ',
                  'C': '</TITLE\ty', 'D': ' ok '})
    keep_all()(root)
    assert comment_texts(root) == [' fine ', ' ok ']


def test_s4_issue_harmless_comment_unchanged():
    html = '<div><!--</noscript><img src=x>--></div>'
    assert Cleaner(comments=False).clean_html(html) == html


@pytest.mark.parametrize('text', ['</noscripts>', '</noscript-x>',
                                  '</noscriptx y>', '</ noscript>',
                                  '<noscript>'])
def test_s4_not_an_end_tag_of_enclosing(text):
    html = '<div><noscript><!--%s--></noscript></div>' % text
    assert Cleaner(comments=False).clean_html(html) == html


def test_s4_end_tags_of_non_enclosing_elements_kept():
    html = ('<div><noscript><!--</title></textarea></script></style>'
            '</iframe>--></noscript><!--</noscript>--></div>')
    assert Cleaner(comments=False).clean_html(html) == html


@pytest.mark.parametrize('kw', [
    {},
    {'safe_attrs_only': False, 'javascript': False},
    {'allow_tags': ['div', 'noscript'], 'remove_unknown_tags': False},
    {'scripts': False, 'style': True, 'page_structure': False,
     'embedded': False, 'frames': False, 'forms': False,
     'kill_tags': ['b'], 'remove_tags': ['span'], 'add_nofollow': True},
])
def test_s5_other_options(kw):
    html = ('<div><noscript><!--</noscript><img src=x onerror=alert(1)>-->'
            '<!-- keep --></noscript></div>')
    assert Cleaner(comments=False, **kw).clean_html(html) == (
        '<div><noscript><!-- keep --></noscript></div>')


def test_s5_bytes_input():
    html = (b'<div><noscript><!--</noscript><img src=x onerror=alert(1)>-->'
            b'<!-- keep --></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        b'<div><noscript><!-- keep --></noscript></div>')


def test_s5_parsed_trees_clean_html_and_in_place():
    src = ('<div><noscript><!--</noscript><img src=x>--><!-- keep -->'
           '</noscript></div>')
    cleaner = Cleaner(comments=False)
    doc = lxml.html.fromstring(src)
    out = cleaner.clean_html(doc)
    assert comment_texts(out) == [' keep ']
    cleaner(doc)
    assert comment_texts(doc) == [' keep ']
    assert doc.find('.//noscript') is not None
    full = lxml.html.document_fromstring('<html><body>' + src + '</body></html>')
    cleaner(full.getroottree())
    assert comment_texts(full) == [' keep ']
    harmless = '<div><!--</noscript><img src=x>--></div>'
    assert cleaner.clean_html(harmless) == harmless


def test_s5_xhtml_tree():
    src = ('<html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title>'
           '</head><body><div><noscript><!--</NOSCRIPT><img src="x"/>-->'
           '<!-- keep --></noscript><!--</noscript>--></div></body></html>')
    root = etree.fromstring(src, lxml.html.xhtml_parser)
    out = Cleaner(comments=False).clean_html(root)
    assert comment_texts(out) == [' keep ', '</noscript>']
    root2 = etree.fromstring(src, lxml.html.xhtml_parser)
    Cleaner(comments=False)(root2)
    assert comment_texts(root2) == [' keep ', '</noscript>']


def test_s6_conditional_comments_still_removed():
    html = ('<div><!--[if IE]><b>x</b><![endif]--><noscript>'
            '<!--[if gte IE 9]>y<![endif]--><!-- keep --></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript><!-- keep --></noscript></div>')


def test_s6_comments_true_removes_every_comment():
    html = ('<div><!-- a --><noscript><!-- b --><!--</noscript>-->'
            '</noscript><!--</p>--></div>')
    expected = '<div><noscript></noscript></div>'
    assert Cleaner(comments=True).clean_html(html) == expected
    assert Cleaner().clean_html(html) == expected
