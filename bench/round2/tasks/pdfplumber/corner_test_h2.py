from pdfplumber.utils.exceptions import PdfminerException


def make_error_class(name):
    class Generated(Exception):
        pass

    Generated.__name__ = name
    return Generated


def test_s1_renamed_class_named():
    cls = make_error_class("DecryptionFailed")
    assert "DecryptionFailed" in str(PdfminerException(cls()))
