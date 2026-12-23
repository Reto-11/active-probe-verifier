from pdfplumber.utils.exceptions import PdfminerException


def test_s3_text_added_after_wrapping():
    err = ValueError()
    wrapped = PdfminerException(err)
    err.args = ("filled in later",)
    assert str(wrapped) == "filled in later"
