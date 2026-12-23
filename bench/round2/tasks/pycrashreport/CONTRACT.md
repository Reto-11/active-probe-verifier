# Contract: pycrashreport

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Mangled C++ names written in the frames of the crashed thread of a text report are returned demangled in `frames`.
- S2. Mangled C++ names written in a JSON report are returned demangled for every thread, through both `frames` and `threads`.
- S3. Mangled C++ names written in a spindump report are returned demangled at any depth of the call trees of `processes`, for user and kernel frames, and in `heaviest_stack`.
- S4. Names which are not mangled stay exactly as written, frames without a name keep `None` when no symbols are available, and images, offsets, addresses, counts and order do not change.
- S5. With `APPLE_SYMBOLS_DEMANGLE=0` in the environment, names from text, JSON and spindump reports are returned exactly as written.

Left open (no label may depend on these):
- O1. Whether names in other mangling schemes, such as Swift or Rust, are demangled.
- O2. How names containing spaces are read from the frames of a text report.
- O3. Whether mangled names outside of call stack frames, such as in exception messages or application-specific information, are demangled.
- O4. Whether changing `APPLE_SYMBOLS_DEMANGLE` after the frames of a report were read affects that report.
