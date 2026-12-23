from pdfplumber.utils.exceptions import PdfminerException


class CodedError(Exception):
    def __init__(self, code=0):
        super().__init__()
        self.code = code

    def __repr__(self):
        return f"<error code={self.code}>"


def test_s1_custom_repr_error_named():
    assert "CodedError" in str(PdfminerException(CodedError(7)))
