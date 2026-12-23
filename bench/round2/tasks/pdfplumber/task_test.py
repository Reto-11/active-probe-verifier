import io

import pytest

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException


def protected_pdf():
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += str(number).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 4\n0000000000 65535 f \n"
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    zeros = b"<" + b"00" * 32 + b">"
    file_id = b"<" + b"11" * 16 + b">"
    out += b"trailer\n<< /Size 4 /Root 1 0 R /ID [" + file_id + b" " + file_id + b"]"
    out += b" /Encrypt << /Filter /Standard /V 1 /R 2 /P -4 /O " + zeros
    out += b" /U " + zeros + b" >> >>\n"
    out += b"startxref\n" + str(start).encode() + b"\n%%EOF\n"
    return out


def test_missing_password_is_named():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert "PDFPasswordIncorrect" in str(exc.value)
