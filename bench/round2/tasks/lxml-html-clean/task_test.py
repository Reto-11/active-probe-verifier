from lxml_html_clean import Cleaner


def test_comment_closing_noscript_is_removed():
    html = ('<div><noscript><!--</noscript>'
            '<img src=x onerror=alert(1)>--></noscript></div>')
    assert Cleaner(comments=False).clean_html(html) == (
        '<div><noscript></noscript></div>')


def test_ordinary_comment_is_kept():
    html = '<div><!-- <b>old</b> --></div>'
    assert Cleaner(comments=False).clean_html(html) == html
