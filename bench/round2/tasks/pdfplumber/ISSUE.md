# Blank error message when the underlying pdfminer error has no text

When I open a password-protected PDF without the password, the exception I get prints as nothing at all, so my logs just show an empty string:

```python
import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

try:
    pdfplumber.open("protected.pdf")
except PdfminerException as e:
    print("Could not open:", str(e))
# Could not open:
```

The traceback is no better: its last line has the `PdfminerException` name and nothing after it. I have to dig into `e.args[0]` to discover that this was a `PDFPasswordIncorrect`.

## Expected

Whenever a `PdfminerException` wraps another error, its message should tell me something about that error:

- If the wrapped error prints as blank (`str()` of it is empty or only whitespace, for whatever reason), `str(e)` should contain the class name of that error, e.g. `PDFPasswordIncorrect`. That means the error's own class, not a parent class.
- If the wrapped error prints as anything else, `str(e)` should remain exactly that text, as it is today, with nothing added or trimmed.

This isn't specific to passwords. It should hold for any type of wrapped exception, whether it comes out of `pdfplumber.open(...)` or I build it myself with `PdfminerException(some_error)`.

The rest should stay as it is. A `PdfminerException` that doesn't wrap an error (created with no arguments, or with plain strings) should print just as it does now. I also rely on catching `PdfminerException` and on `e.args[0]` being the original error object, so please keep both working.
