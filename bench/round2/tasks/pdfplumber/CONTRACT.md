# Contract: pdfplumber

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When a PdfminerException wraps an error that carries no message, str() of it contains the class name of that error's own class, for any exception type, whether raised by pdfplumber.open or built directly.
- S2. The same holds when the wrapped error prints as blank for any other reason: an empty message, a whitespace-only message, or a string conversion that yields blank text.
- S3. When the wrapped error prints as non-blank text, str() of the PdfminerException is exactly that text, with nothing added or trimmed.
- S4. A PdfminerException that does not wrap an error (no arguments, or plain strings) prints exactly as before.
- S5. Failures in pdfplumber.open are still raised as PdfminerException, and args[0] is still the original error object.

Left open (no label may depend on these):
- O1. Whether the message for a blank error is only the class name or also includes a module path or extra explanatory wording.
- O2. Whether MalformedPDFException should get the same treatment.
- O3. What is printed when a PdfminerException is built with an error plus further arguments.
- O4. Whether repr() of the exception should change.
- O5. Whether the original error should also be set as __cause__.
