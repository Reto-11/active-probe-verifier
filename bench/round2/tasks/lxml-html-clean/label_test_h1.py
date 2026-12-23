import lxml.html
from lxml import etree

from lxml_html_clean import Cleaner


def test_s3_end_tag_after_other_listed_end_tag():
    root = lxml.html.Element('div')
    ns = etree.SubElement(root, 'noscript')
    ns.append(etree.Comment('</title></noscript><img src=x onerror=alert(1)>'))
    Cleaner(comments=False)(root)
    assert root.find('.//noscript') is not None
    assert [c.text for c in root.iter(etree.Comment)] == []
