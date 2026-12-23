import lxml.html
import pytest
from lxml import etree

from lxml_html_clean import Cleaner


PAYLOAD = '<img src=x onerror=alert(1)>'
BAD_HTML = ('<div><noscript><!--</noscript>' + PAYLOAD +
            '--></noscript></div>')
CLEAN_HTML = '<div><noscript></noscript></div>'

RAW_TEXT_TAGS = ['noscript', 'noembed', 'noframes', 'iframe', 'xmp',
                 'title', 'textarea', 'style', 'script']


def permissive_cleaner():
    """A cleaner that leaves all the listed elements in the output."""
    return Cleaner(comments=False, scripts=False, embedded=False,
                   frames=False, forms=False, page_structure=False,
                   remove_unknown_tags=False)


def build(tags, comment_text):
    """Nest `tags` in a <div>, with a comment in the innermost one.

    Trees are built by hand because parser versions differ in whether they
    create comment nodes inside some of these elements.
    """
    root = lxml.html.Element('div')
    el = root
    for tag in tags:
        el = etree.SubElement(el, tag)
    el.append(etree.Comment(comment_text))
    return root


def comments(el):
    return [c.text for c in el.iter(etree.Comment)]


# 1: every listed element

@pytest.mark.parametrize('tag', RAW_TEXT_TAGS)
def test_s1_listed_element(tag):
    doc = build([tag], '</%s>%s' % (tag, PAYLOAD))
    out = permissive_cleaner().clean_html(doc)
    assert out.find('.//' + tag) is not None
    assert comments(out) == []


def test_s1_whitelisted_iframe():
    doc = build(['iframe'], '</iframe>' + PAYLOAD)
    doc.find('.//iframe').set('src', 'https://example.com/x')
    cleaner = Cleaner(comments=False, host_whitelist=['example.com'])
    out = cleaner.clean_html(doc)
    assert out.find('.//iframe') is not None
    assert comments(out) == []


# 2: depth, and what surrounds the comment

def test_s2_deeply_nested():
    html = ('<div><noscript><p><span><!--</noscript>' + PAYLOAD +
            '--></span></p></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript><p><span></span></p></noscript></div>')


@pytest.mark.parametrize('closed', ['noscript', 'textarea'])
def test_s2_nested_listed_elements(closed):
    doc = build(['noscript', 'textarea'], '</%s>%s' % (closed, PAYLOAD))
    out = permissive_cleaner().clean_html(doc)
    assert out.find('.//noscript/textarea') is not None
    assert comments(out) == []


def test_s2_surroundings_stay():
    html = ('<div>a<noscript>b<!-- keep --><!--</noscript><i>-->c<b>d</b>'
            '<!--</noscript>' + PAYLOAD + '-->e</noscript>f</div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div>a<noscript>b<!-- keep -->c<b>d</b>e</noscript>f</div>')


# 3: forms of the end tag

@pytest.mark.parametrize('end_tag', [
    '</NoScript>',
    '</noscript >',
    '</noscript\n>',
    '</noscript/>',
    '</noscript class="x">',
    'some text <b>x</b></p></noscript>',
])
def test_s3_end_tag_forms(end_tag):
    html = '<div><noscript><!--%s%s--></noscript></div>' % (end_tag, PAYLOAD)
    assert Cleaner(comments=False).clean_html(html) == CLEAN_HTML


def test_s3_upper_case_element_name():
    doc = build(['NOSCRIPT'], '</noscript>' + PAYLOAD)
    assert comments(permissive_cleaner().clean_html(doc)) == []


# 4: comments that must be kept

@pytest.mark.parametrize('text', [
    ' note: 1 < 2 ',
    ' <b>old</b> ',
    ' a noscript note ',
    '<noscript>',
    '</noscripts>',
    '</noscript-x>',
    '</textarea>',
])
def test_s4_harmless_comment_in_noscript_is_kept(text):
    html = '<div><noscript><!--%s--></noscript></div>' % text
    assert Cleaner(comments=False).clean_html(html) == html


@pytest.mark.parametrize('html', [
    '<div><!--</noscript><img src=x onerror=alert(1)>--></div>',
    '<div><noscript>a</noscript><!--</noscript><b>--></div>',
    '<div><!-- old: </div> leftover --></div>',
])
def test_s4_comment_outside_listed_element_is_kept(html):
    assert Cleaner(comments=False).clean_html(html) == html


# 5: options and input types

@pytest.mark.parametrize('options', [
    {'javascript': False, 'scripts': False, 'safe_attrs_only': False},
    {'allow_tags': ['div', 'noscript']},
    {'style': True, 'processing_instructions': False},
])
def test_s5_other_options(options):
    cleaner = Cleaner(comments=False, **options)
    assert cleaner.clean_html(BAD_HTML) == CLEAN_HTML


def test_s5_bytes():
    out = Cleaner(comments=False).clean_html(BAD_HTML.encode('ascii'))
    assert isinstance(out, bytes)
    assert b'<noscript>' in out
    assert b'<!--' not in out
    assert b'onerror' not in out


@pytest.mark.parametrize('wrap', [lambda el: el, etree.ElementTree],
                         ids=['element', 'elementtree'])
def test_s5_in_place(wrap):
    doc = lxml.html.fromstring(BAD_HTML)
    Cleaner(comments=False)(wrap(doc))
    assert doc.find('.//noscript') is not None
    assert comments(doc) == []


def test_s5_xhtml_tree():
    doc = etree.fromstring(
        '<div xmlns="http://www.w3.org/1999/xhtml"><noscript>'
        '<!-- keep --><!--</noscript><img src="x"/>--></noscript></div>',
        lxml.html.xhtml_parser)
    out = Cleaner(comments=False).clean_html(doc)
    assert comments(out) == [' keep ']


# 6: existing comment handling

def test_s6_conditional_comment_still_removed():
    html = '<div><!--[if IE]><b>x</b><![endif]--></div>'
    assert Cleaner(comments=False).clean_html(html) == '<div></div>'


def test_s6_comments_true_removes_everything():
    html = ('<div><!-- a --><noscript><!-- b --><!--</noscript>' + PAYLOAD +
            '--></noscript></div>')
    assert Cleaner(comments=True).clean_html(html) == CLEAN_HTML
