import json
import os
import shutil

from pycrashreport.crash_report import get_crash_report_from_buf


def test_s4_unmangled_double_underscore_z_name_is_unchanged(monkeypatch, tmp_path):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)
    if shutil.which('c++filt') is None:
        # Behave as on a machine with binutils: c++filt echoes names it cannot demangle.
        tool = tmp_path / 'c++filt'
        tool.write_text(
            '#!/bin/sh\n'
            'if [ $# -gt 0 ]; then printf "%s\\n" "$@"; else cat; fi\n'
        )
        tool.chmod(0o755)
        monkeypatch.setenv(
            'PATH', str(tmp_path) + os.pathsep + os.environ.get('PATH', os.defpath)
        )

    metadata = {
        'bug_type': '309',
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 15.1 (19B74)',
        'name': 'food',
    }
    names = ['__Zebra_run', 'main']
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
                        'imageOffset': 256 * (i + 1),
                        'symbol': name,
                        'symbolLocation': 8,
                    }
                    for i, name in enumerate(names)
                ],
            }
        ],
    }
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + json.dumps(data), filename='a.ips'
    )
    report.device_support_symbols = None
    assert [frame.symbol for frame in report.frames] == names
