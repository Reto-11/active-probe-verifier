import json

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf


def test_s2_long_mangled_json_symbol_is_demangled(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)
    first = 'a' * 150
    second = 'b' * 150
    mangled = '_ZN150' + first + '150' + second + '3barEv'
    assert len(mangled) > 256
    expected = first + '::' + second + '::bar()'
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
                        'imageOffset': 256,
                        'symbol': mangled,
                        'symbolLocation': 8,
                    }
                ],
            },
            {
                'id': 2,
                'frames': [
                    {
                        'imageIndex': 0,
                        'imageOffset': 512,
                        'symbol': mangled,
                        'symbolLocation': 4,
                    }
                ],
            },
        ],
    }
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + json.dumps(data), filename='a.ips'
    )
    report.device_support_symbols = None
    assert [frame.symbol for frame in report.frames] == [expected]
    assert [frame.symbol for frame in report.threads[1].frames] == [expected]
