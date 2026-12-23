import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


def test_s3_carriage_return_terminator():
    root = lxml.html.Element('div')
    ns = etree.SubElement(root, 'noscript')
    ns.append(etree.Comment('x</noscript\r><img src=x onerror=alert(1)>'))
    Cleaner(comments=False)(root)
    assert root.find('.//noscript') is not None
    assert [c.text for c in root.iter(etree.Comment)] == []
