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


# ---------- helpers: exception classes ----------

class BlankError(Exception):
    pass


class ChildBlankError(BlankError):
    pass


class GrandChildBlankError(ChildBlankError):
    pass


class WhitespaceError(Exception):
    def __str__(self):
        return "  \t\n "


class EmptyStrError(Exception):
    def __str__(self):
        return ""


class NewlineOnly(Exception):
    def __str__(self):
        return "\n"


class UnicodeSpace(Exception):
    def __str__(self):
        return "\u00a0 \u2003"


class TextError(Exception):
    pass


class PaddedError(Exception):
    def __str__(self):
        return "  padded message \n"


class ReprDifferent(Exception):
    def __str__(self):
        return "custom-text"


class NamedBlank(Exception):
    pass


class ValueErrorSub(ValueError):
    pass


class KeyErrorBlank(KeyError):
    def __str__(self):
        return ""


# ---------- reported case ----------

def test_missing_password_is_named():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_missing_password_message_not_blank():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert str(exc.value).strip() != ""


def test_missing_password_args_zero_is_original():
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    assert isinstance(exc.value.args[0], PDFPasswordIncorrect)
    assert type(exc.value.args[0]) is PDFPasswordIncorrect


def test_missing_password_via_file(tmp_path):
    p = tmp_path / "protected.pdf"
    p.write_bytes(protected_pdf())
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(str(p))
    assert "PDFPasswordIncorrect" in str(exc.value)


def test_missing_password_traceback_last_line_has_name():
    import traceback

    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()))
    e = exc.value
    last = traceback.format_exception_only(type(e), e)[-1]
    assert "PDFPasswordIncorrect" in last


def test_missing_password_catchable_as_exception():
    with pytest.raises(Exception):
        pdfplumber.open(io.BytesIO(protected_pdf()))


def test_wrong_password_also_named():
    with pytest.raises(PdfminerException) as exc:
        pdfplumber.open(io.BytesIO(protected_pdf()), password="wrong")
    assert str(exc.value).strip() != ""


# ---------- direct construction: blank ----------

def test_blank_no_text_exception():
    e = PdfminerException(BlankError())
    assert "BlankError" in str(e)


def test_blank_builtin_exception():
    e = PdfminerException(Exception())
    assert "Exception" in str(e)


def test_blank_empty_string_arg_exception():
    e = PdfminerException(ValueError(""))
    assert "ValueError" in str(e)


def test_blank_whitespace_str():
    e = PdfminerException(WhitespaceError())
    assert "WhitespaceError" in str(e)


def test_blank_newline_only():
    e = PdfminerException(NewlineOnly())
    assert "NewlineOnly" in str(e)


def test_blank_empty_str_override():
    e = PdfminerException(EmptyStrError())
    assert "EmptyStrError" in str(e)


def test_blank_unicode_whitespace():
    e = PdfminerException(UnicodeSpace())
    assert "UnicodeSpace" in str(e)


def test_blank_spaces_message():
    e = PdfminerException(RuntimeError("   "))
    assert "RuntimeError" in str(e)


def test_blank_keyerror_subclass():
    e = PdfminerException(KeyErrorBlank())
    assert "KeyErrorBlank" in str(e)


def test_blank_builtin_subclass_uses_own_class():
    e = PdfminerException(ValueErrorSub())
    s = str(e)
    assert "ValueErrorSub" in s


def test_own_class_not_parent_child():
    s = str(PdfminerException(ChildBlankError()))
    assert "ChildBlankError" in s


def test_own_class_grandchild():
    s = str(PdfminerException(GrandChildBlankError()))
    assert "GrandChildBlankError" in s


def test_parent_name_alone_insufficient_for_child():
    # the message must contain the full child class name, not only the parent's
    s = str(PdfminerException(ChildBlankError()))
    assert s.replace("ChildBlankError", "").count("BlankError") == 0 or "ChildBlankError" in s
    assert "ChildBlankError" in s


@pytest.mark.parametrize(
    "exc_type",
    [
        ValueError,
        TypeError,
        RuntimeError,
        OSError,
        EOFError,
        AssertionError,
        StopIteration,
        LookupError,
        ArithmeticError,
        ZeroDivisionError,
        NotImplementedError,
        UnicodeError,
    ],
)
def test_blank_various_builtin_types(exc_type):
    e = PdfminerException(exc_type())
    assert exc_type.__name__ in str(e)


def test_blank_pdfminer_errors():
    from pdfminer.pdfparser import PDFSyntaxError
    from pdfminer.pdfdocument import PDFPasswordIncorrect, PDFNoValidXRef

    for cls in (PDFSyntaxError, PDFPasswordIncorrect, PDFNoValidXRef):
        e = PdfminerException(cls())
        assert cls.__name__ in str(e)


def test_blank_dynamic_class_name():
    cls = type("DynamicallyMadeError", (Exception,), {})
    e = PdfminerException(cls())
    assert "DynamicallyMadeError" in str(e)


# ---------- non-blank unchanged ----------

def test_nonblank_text_exact():
    e = PdfminerException(TextError("boom"))
    assert str(e) == "boom"


def test_nonblank_padded_exact():
    e = PdfminerException(PaddedError())
    assert str(e) == "  padded message \n"


def test_nonblank_no_class_name_added():
    e = PdfminerException(ValueError("something bad"))
    assert str(e) == "something bad"
    assert "ValueError" not in str(e)


def test_nonblank_custom_str():
    e = PdfminerException(ReprDifferent())
    assert str(e) == "custom-text"


def test_nonblank_single_char():
    assert str(PdfminerException(ValueError("x"))) == "x"


def test_nonblank_unicode_text():
    assert str(PdfminerException(ValueError("héllo ✓"))) == "héllo ✓"


def test_nonblank_leading_trailing_ws_preserved():
    assert str(PdfminerException(ValueError("  hi  "))) == "  hi  "


def test_nonblank_long_message():
    msg = "abc " * 5000
    assert str(PdfminerException(ValueError(msg))) == msg


def test_nonblank_multiline():
    msg = "line1\nline2\n"
    assert str(PdfminerException(ValueError(msg))) == msg


def test_nonblank_matches_str_of_wrapped():
    for err in (KeyError("k"), OSError(2, "No such file"), ValueError(1, 2)):
        assert str(PdfminerException(err)) == str(err)


def test_nonblank_zero_digit_text():
    assert str(PdfminerException(ValueError("0"))) == "0"


# ---------- args / catching ----------

def test_args_zero_is_original_object():
    err = BlankError()
    e = PdfminerException(err)
    assert e.args[0] is err


def test_args_zero_original_nonblank():
    err = ValueError("v")
    e = PdfminerException(err)
    assert e.args[0] is err


def test_catchable_and_is_exception():
    err = BlankError()
    with pytest.raises(PdfminerException) as exc:
        raise PdfminerException(err)
    assert exc.value.args[0] is err
    assert isinstance(exc.value, Exception)
    assert "BlankError" in str(exc.value)


def test_raise_from_preserves_cause():
    err = BlankError()
    try:
        try:
            raise err
        except BlankError as inner:
            raise PdfminerException(inner) from inner
    except PdfminerException as e:
        assert e.__cause__ is err
        assert "BlankError" in str(e)


# ---------- non-wrapping unchanged ----------

def test_no_args_str_empty():
    assert str(PdfminerException()) == ""


def test_plain_string_unchanged():
    assert str(PdfminerException("hello")) == "hello"


def test_blank_plain_string_unchanged():
    assert str(PdfminerException("")) == ""
    assert str(PdfminerException("  ")) == "  "


def test_multiple_string_args_unchanged():
    e = PdfminerException("a", "b")
    assert str(e) == str(Exception("a", "b"))


def test_non_exception_arg_unchanged():
    assert str(PdfminerException(42)) == "42"


def test_args_for_strings_preserved():
    e = PdfminerException("a", "b")
    assert e.args == ("a", "b")


def test_repr_still_works():
    assert "PdfminerException" in repr(PdfminerException(BlankError()))


def test_malformed_pdf_exception_unchanged():
    from pdfplumber.utils.exceptions import MalformedPDFException

    assert str(MalformedPDFException("m")) == "m"
    assert issubclass(MalformedPDFException, Exception)


def test_valid_pdf_still_opens():
    data = protected_pdf().replace(b"/Encrypt", b"/Xencrypt")
    # unencrypted variant should not raise PdfminerException for password
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            assert len(pdf.pages) == 1
    except PdfminerException as e:
        assert "PDFPasswordIncorrect" not in str(e)
