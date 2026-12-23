from pdfplumber.utils.exceptions import PdfminerException


class ParseFailure(Exception):
    def __init__(self, offset=0):
        super().__init__()
        self.offset = offset

    def __repr__(self):
        return f"<parse failure at offset {self.offset}>"


def test_s1_custom_repr_error_named():
    err = ParseFailure(7)
    assert str(err).strip() == ""
    assert "ParseFailure" in str(PdfminerException(err))
