import json

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf


def _all_frames(frames):
    for frame in frames or []:
        yield frame
        yield from _all_frames(getattr(frame, 'children', None))


def test_s4_unnamed_spindump_frame_keeps_no_symbol_offset(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)
    metadata = {
        'bug_type': '145',
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 15.1 (19B74)',
        'name': 'food',
    }
    body = '\n'.join([
        'Date/Time:        2022-01-01 10:00:00.000 +0000',
        'End time:         2022-01-01 10:05:00.000 +0000',
        'OS Version:       iPhone OS 15.1 (Build 19B74)',
        'Architecture:     arm64e',
        'Report Version:   35',
        '',
        'Command:          food',
        'Path:             /usr/libexec/food',
        'Event:            disk writes',
        'Action taken:     none',
        'Duration:         300.00s',
        'Steps:            100',
        '',
        'Hardware model:   iPhone10,4',
        '',
        'Process:          food [123]',
        'Path:             /usr/libexec/food',
        'Architecture:     arm64',
        '',
        '  Thread 0x1234    100 samples (1-100)    priority 31 (base 31)',
        '  100  start + 4 (libdyld.dylib + 5480) [0x1a2b3c158]',
        '    100  main + 32 (food + 1234) [0x1000044d2]',
        '     *12  ??? (kernel + 1234) [0xffffff8000101234]',
        '',
    ])
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + body, filename='a.ips'
    )
    report.device_support_symbols = None

    found = []
    for process in report.processes:
        frames = list(_all_frames(getattr(process, 'frames', None)))
        for thread in getattr(process, 'threads', None) or []:
            frames.extend(_all_frames(thread.frames))
        for frame in frames:
            if getattr(frame, 'address', None) == 0xffffff8000101234:
                found.append(frame)

    assert len(found) == 1
    frame = found[0]
    assert frame.image == 'kernel'
    assert frame.image_offset == 1234
    assert frame.count == 12
    assert frame.symbol is None
    assert frame.symbol_offset is None
