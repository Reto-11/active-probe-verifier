import json

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf


def _report(symbols):
    metadata = {
        'bug_type': '309',
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 15.1 (19B74)',
        'name': 'food',
    }
    data = {
        'modelCode': 'iPhone10,4',
        'osVersion': {'train': 'iPhone OS 15.1', 'build': '19B74'},
        'faultingThread': 0,
        'usedImages': [
            {
                'path': '/usr/lib/libfoo.dylib',
                'name': 'libfoo.dylib',
                'base': 4294967296,
                'size': 65536,
                'uuid': '11111111-1111-1111-1111-111111111111',
            }
        ],
        'threads': [
            {
                'id': 1,
                'triggered': True,
                'frames': [
                    {
                        'imageIndex': 0,
                        'imageOffset': 256 + i,
                        'symbol': s,
                        'symbolLocation': 8,
                    }
                    for i, s in enumerate(symbols)
                ],
            }
        ],
    }
    return get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + json.dumps(data), filename='a.ips'
    )


def test_s4_unmangled_double_underscore_z_name_kept_exactly(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)
    report = _report(['__Z_bad', 'main'])
    report.device_support_symbols = None
    assert [frame.symbol for frame in report.frames] == ['__Z_bad', 'main']
