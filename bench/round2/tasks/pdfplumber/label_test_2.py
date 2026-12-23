import io
import traceback

import pytest

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from pdfminer.pdfdocument import (
    PDFEncryptionError,
    PDFNoOutlines,
    PDFPasswordIncorrect,
)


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


class ZqvParentFailure(Exception):
    pass


class ZqvLeafFailure(ZqvParentFailure):
    pass


class ZqvBaseFailure(BaseException):
    pass


class ZqvSilentFailure(Exception):
    def __str__(self):
        return ""


class ZqvSpacesFailure(Exception):
    def __str__(self):
        return "  \t "


class ZqvLoudFailure(Exception):
    def __str__(self):
        return " custom text "


def test_s1_open_missing_password_names_class():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_s1_open_wrong_password_names_class():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()), password="wrong")
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_s1_open_from_path_names_class(tmp_path):
    path = tmp_path / "protected.pdf"
    path.write_bytes(protected_pdf())
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(str(path))
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_s1_open_repeated_is_stable():
    messages = []
    for _ in range(3):
        with pytest.raises(PdfminerException) as exc:
            pdfplumber.open(io.BytesIO(protected_pdf()))
        first = str(exc.value)
        assert str(exc.value) == first
        assert "PDFPasswordIncorrect" in first
        messages.append(first)
    assert messages[0] == messages[1] == messages[2]


@pytest.mark.parametrize(
    "cls",
    [ValueError, RuntimeError, KeyError, OSError, TypeError, Exception, ZeroDivisionError],
)
def test_s1_direct_builtin_without_message(cls):
    err = cls()
    assert str(err).strip() == ""
    assert cls.__name__ in str(PdfminerException(err))


@pytest.mark.parametrize("cls", [PDFPasswordIncorrect, PDFEncryptionError, PDFNoOutlines])
def test_s1_direct_pdfminer_errors_without_message(cls):
    assert cls.__name__ in str(PdfminerException(cls()))


def test_s1_own_class_not_parent():
    assert "ZqvLeafFailure" in str(PdfminerException(ZqvLeafFailure()))
    assert "ZqvParentFailure" in str(PdfminerException(ZqvParentFailure()))


def test_s1_base_exception_subclass():
    assert "ZqvBaseFailure" in str(PdfminerException(ZqvBaseFailure()))


def test_s1_traceback_last_line_names_class():
    try:
        raise PdfminerException(ZqvLeafFailure())
    except PdfminerException as e:
        line = traceback.format_exception_only(type(e), e)[-1]
    assert "ZqvLeafFailure" in line


def test_s2_empty_message():
    assert "ValueError" in str(PdfminerException(ValueError("")))
    assert "ZqvLeafFailure" in str(PdfminerException(ZqvLeafFailure("")))


@pytest.mark.parametrize("text", [" ", "   ", "\n", "\t \r\n", "\u00a0\u2003"])
def test_s2_whitespace_message(text):
    assert "ZqvLeafFailure" in str(PdfminerException(ZqvLeafFailure(text)))


def test_s2_custom_str_empty():
    assert "ZqvSilentFailure" in str(PdfminerException(ZqvSilentFailure("hidden")))
    assert "ZqvSilentFailure" in str(PdfminerException(ZqvSilentFailure()))


def test_s2_custom_str_whitespace():
    assert "ZqvSpacesFailure" in str(PdfminerException(ZqvSpacesFailure("hidden")))


@pytest.mark.parametrize(
    "text",
    ["hello", "x", "  padded  ", "line1\nline2", "\nlead", "trail\n", "\u00fcn\u00efcode \u2713"],
)
def test_s3_exact_text(text):
    assert str(PdfminerException(ValueError(text))) == text
    assert str(PdfminerException(ZqvLeafFailure(text))) == text


def test_s3_non_string_args():
    assert str(PdfminerException(ValueError(0))) == "0"
    assert str(PdfminerException(KeyError("k"))) == str(KeyError("k"))
    assert str(PdfminerException(ValueError("a", "b"))) == str(ValueError("a", "b"))


def test_s3_custom_str_nonblank():
    assert str(PdfminerException(ZqvLoudFailure())) == " custom text "


def test_s3_nested_wrapping():
    inner = PdfminerException(ZqvLeafFailure())
    inner_text = str(inner)
    assert "ZqvLeafFailure" in inner_text
    assert str(PdfminerException(inner)) == inner_text


def test_s3_open_garbage_keeps_text():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(b"this is not a pdf at all"))
    wrapped = exc.value.args[0]
    assert isinstance(wrapped, BaseException)
    if str(wrapped).strip():
        assert str(exc.value) == str(wrapped)
    else:
        assert type(wrapped).__name__ in str(exc.value)


def test_s3_blank_then_nonblank_no_leftover_state():
    assert "ZqvLeafFailure" in str(PdfminerException(ZqvLeafFailure()))
    assert str(PdfminerException(ZqvLeafFailure("real"))) == "real"
    assert "ZqvLeafFailure" in str(PdfminerException(ZqvLeafFailure()))


@pytest.mark.parametrize(
    "args",
    [(), ("msg",), ("",), ("   ",), ("a", "b"), ("", ""), ("ValueError",)],
)
def test_s4_plain_prints_as_before(args):
    assert str(PdfminerException(*args)) == str(Exception(*args))


def test_s4_plain_after_wrapped():
    str(PdfminerException(ZqvLeafFailure()))
    assert str(PdfminerException()) == ""
    assert str(PdfminerException("msg")) == "msg"


def test_s5_open_raises_with_original_error():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert isinstance(exc.value.args[0], PDFPasswordIncorrect)


def test_s5_open_wrong_password_original_error():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()), password="wrong")
    assert isinstance(exc.value.args[0], PDFPasswordIncorrect)


def test_s5_direct_args_identity():
    err = ZqvLeafFailure()
    e = PdfminerException(err)
    assert e.args[0] is err
    str(e)
    assert e.args[0] is err
    loud = ZqvLoudFailure()
    assert PdfminerException(loud).args[0] is loud


def test_s5_catchable():
    assert issubclass(PdfminerException, Exception)
    try:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    except Exception as e:
        assert isinstance(e, PdfminerException)
    else:
        pytest.fail("no exception raised")
