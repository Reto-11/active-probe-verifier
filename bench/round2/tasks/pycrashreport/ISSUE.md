# C++ names already present in a crash report are returned mangled

When pycrashreport names a frame from symbol files, C++ functions come back readable, e.g. `foo::bar()`. When the crash report itself already carries the name of the function, I get the raw mangled name instead, so one call stack can mix both styles.

Example, with a report in the JSON format whose crashed thread has a frame with `"symbol": "_ZN3foo3barEv"`:

```python
from pycrashreport.crash_report import get_crash_report_from_buf

report = get_crash_report_from_buf(text, filename="a.ips")
print(report.frames[0].symbol)
# actual:   _ZN3foo3barEv
# expected: foo::bar()
```

I see the same with older crash reports in the text format (`report.frames`) and with spindump reports, such as disk writes reports.

## Expected behaviour

The `symbol` of a frame should be demangled in the same way whether the name was written in the report or came from symbol files. For mangled C++ names this holds for:

- the frames of the crashed thread of a text report;
- the frames of every thread of a JSON report, through both `frames` and `threads`;
- every frame of a spindump report, at any depth of the call trees in `processes`, user or kernel, and in `heaviest_stack`.

Only the spelling of mangled names should change. Names which are not mangled, such as `main`, `-[Foo bar]` or an already readable C++ name in a JSON report, stay exactly as the report has them. A frame the report does not name still has `None` as its symbol when there are no symbols to name it with. Images, offsets, addresses, sample counts and the order of the frames stay as they are today.

Setting `APPLE_SYMBOLS_DEMANGLE=0` in the environment already keeps the names from symbol files mangled. It should do the same for names from the report, in all three formats: they are then returned exactly as written.
