import io
import traceback

import pytest
from pdfminer.pdfdocument import PDFNoValidXRef, PDFPasswordIncorrect

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException


def protected_pdf(security_filter=b"/Standard"):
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
    out += b" /Encrypt << /Filter " + security_filter
    out += b" /V 1 /R 2 /P -4 /O " + zeros
    out += b" /U " + zeros + b" >> >>\n"
    out += b"startxref\n" + str(start).encode() + b"\n%%EOF\n"
    return out


class QuietPasswordProblem(PDFPasswordIncorrect):
    pass


class CustomProblem(Exception):
    pass


class BlankDespiteArgs(Exception):
    def __str__(self):
        return ""


class SpacesDespiteArgs(Exception):
    def __str__(self):
        return "  \n"


class TextWithoutArgs(Exception):
    def __str__(self):
        return "text from the class"


# s1: wrapped error without a message


@pytest.mark.parametrize("password", [None, "wrong"])
def test_s1_open_stream(password):
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()), password=password)
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_s1_open_path(tmp_path):
    path = tmp_path / "protected.pdf"
    path.write_bytes(protected_pdf())
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(str(path))
    assert "PDFPasswordIncorrect" in str(exc.value)


@pytest.mark.parametrize(
    "cls",
    [
        PDFPasswordIncorrect,
        PDFNoValidXRef,
        QuietPasswordProblem,
        CustomProblem,
        ValueError,
        KeyError,
        AssertionError,
        OSError,
    ],
)
def test_s1_direct_no_message(cls):
    assert cls.__name__ in str(PdfminerException(cls()))


def test_s1_traceback_line():
    err = PdfminerException(PDFPasswordIncorrect())
    text = "".join(traceback.format_exception_only(type(err), err))
    assert "PDFPasswordIncorrect" in text


# s2: wrapped error that prints as blank for another reason


@pytest.mark.parametrize("message", ["", " ", "\n", " \t\r\n "])
@pytest.mark.parametrize("cls", [PDFPasswordIncorrect, ValueError])
def test_s2_blank_message(cls, message):
    assert cls.__name__ in str(PdfminerException(cls(message)))


@pytest.mark.parametrize("cls", [BlankDespiteArgs, SpacesDespiteArgs])
def test_s2_blank_string_conversion(cls):
    assert cls.__name__ in str(PdfminerException(cls("detail", 3)))


# s3: wrapped error with text


@pytest.mark.parametrize(
    "error",
    [
        PDFPasswordIncorrect("password needed"),
        ValueError("bad value"),
        ValueError(0),
        ValueError("two", "parts"),
        ValueError("  padded \n"),
        ValueError("line one\nline two"),
        KeyError("Root"),
        KeyError(""),
        OSError(2, "No such file"),
        TextWithoutArgs(),
    ],
    ids=lambda e: repr(e),
)
def test_s3_text_unchanged(error):
    assert str(PdfminerException(error)) == str(error)


@pytest.mark.parametrize(
    "data",
    [b"this is not a pdf", protected_pdf(b"/Unheard")],
    ids=["garbage", "unknown-filter"],
)
def test_s3_open_text_unchanged(data):
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(data))
    original = exc.value.args[0]
    assert str(original).strip()
    assert str(exc.value) == str(original)


# s4: nothing wrapped


@pytest.mark.parametrize(
    "args", [(), ("",), ("  ",), ("plain text",), ("one", "two")]
)
def test_s4_not_wrapping(args):
    assert str(PdfminerException(*args)) == str(Exception(*args))


# s5: type and original error


def test_s5_open_keeps_original_error():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert isinstance(exc.value.args[0], PDFPasswordIncorrect)


@pytest.mark.parametrize(
    "error", [PDFPasswordIncorrect(), ValueError(" "), ValueError("text")],
    ids=["none", "blank", "text"],
)
def test_s5_direct_keeps_original_error(error):
    wrapped = PdfminerException(error)
    str(wrapped)
    assert wrapped.args[0] is error
