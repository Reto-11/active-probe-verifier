import json

from pycrashreport.crash_report import get_crash_report_from_buf


def test_s3_heaviest_stack_without_process_section(monkeypatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)
    metadata = {'bug_type': '145', 'timestamp': '2026-11-17 02:36:22.00 -0800'}
    lines = [
        'Date/Time:        2026-11-17 02:30:00.000 -0800',
        'End time:         2026-11-17 02:36:22.000 -0800',
        'OS Version:       iPhone OS 26.0 (Build 23A341)',
        'Architecture:     arm64e',
        'Report Version:   60',
        'Data Source:      Microstackshots',
        '',
        'Command:          food',
        'Path:             /usr/libexec/food',
        'PID:              123',
        'Event:            disk writes',
        'Hardware model:   iPhone17,1',
        '',
        'Heaviest stack for the target process:',
        '  10  main + 8 (libfoo.dylib + 780) [0x10000030c]',
        '  10  _ZN3foo3barEv + 8 (libfoo.dylib + 790) [0x100000316]',
        '',
    ]
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + '\n'.join(lines), filename='a.ips'
    )
    report.device_support_symbols = None
    assert [frame.symbol for frame in report.heaviest_stack] == ['main', 'foo::bar()']
