from pdfplumber.utils.exceptions import PdfminerException


def test_s2_long_whitespace_message_names_class():
    err = ValueError(' ' * 20)
    exc = PdfminerException(err)
    assert 'ValueError' in str(exc)
    assert exc.args[0] is err
