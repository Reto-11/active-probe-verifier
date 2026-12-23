import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


def test_s4_nbsp_after_name_is_not_an_end_tag():
    root = lxml.html.Element('div')
    ns = etree.SubElement(root, 'noscript')
    ns.append(etree.Comment('</noscript\xa0><b>x</b>'))
    Cleaner(comments=False)(root)
    assert root.find('.//noscript') is not None
    assert [c.text for c in root.iter(etree.Comment)] == ['</noscript\xa0><b>x</b>']
