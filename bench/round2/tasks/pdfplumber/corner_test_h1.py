from pdfplumber.utils.exceptions import PdfminerException


class VaultLockedError(Exception):
    def __repr__(self):
        return "<vault locked>"


def test_s1_custom_repr_error_named():
    assert "VaultLockedError" in str(PdfminerException(VaultLockedError()))
