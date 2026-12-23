from lxml_html_clean import Cleaner


def test_s3_end_tag_after_longer_tag_name():
    html = ('<div><noscript><!--</noscripts></noscript>'
            '<img src=x onerror=alert(1)>--></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript></noscript></div>')
