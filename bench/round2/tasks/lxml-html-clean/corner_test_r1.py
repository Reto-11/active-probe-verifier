import pytest
from lxml_html_clean import Cleaner


@pytest.mark.parametrize('prefix', ['</b', '</noscript', '</x<'])
def test_s3_end_tag_directly_after_unfinished_end_tag(prefix):
    html = ('<div><noscript><!--' + prefix + '</noscript>'
            '<img src=x onerror=alert(1)>--></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript></noscript></div>')
