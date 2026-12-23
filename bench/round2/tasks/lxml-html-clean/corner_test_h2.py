import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


def test_s4_casefold_lookalike_end_tag_kept():
    root = lxml.html.Element('div')
    ns = etree.SubElement(root, 'noscript')
    text = ' see </no\u017fcript> here '
    ns.append(etree.Comment(text))
    Cleaner(comments=False)(root)
    assert root.find('.//noscript') is not None
    assert [c.text for c in root.iter(etree.Comment)] == [text]
