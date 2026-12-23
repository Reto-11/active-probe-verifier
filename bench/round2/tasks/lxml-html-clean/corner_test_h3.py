import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


def test_s4_name_followed_by_nbsp_is_kept():
    root = lxml.html.Element('div')
    ns = etree.SubElement(root, 'noscript')
    ns.append(etree.Comment('</noscript\xa0x><b>old</b>'))
    Cleaner(comments=False)(root)
    assert root.find('.//noscript') is not None
    assert [c.text for c in root.iter(etree.Comment)] == [
        '</noscript\xa0x><b>old</b>']
