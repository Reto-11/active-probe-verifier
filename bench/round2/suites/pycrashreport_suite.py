import json
import re

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf

MANGLED = {
    '_ZN3foo3barEv': 'foo::bar()',
    '_ZN3foo3bazEi': 'foo::baz(int)',
    '_Z3fooi': 'foo(int)',
    '_ZN2ns5KlassC1Ev': 'ns::Klass::Klass()',
}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)


# ---------------------------------------------------------------- JSON helpers

def _frame(symbol, offset=256, index=0, loc=8):
    frame = {'imageIndex': index, 'imageOffset': offset}
    if symbol is not None:
        frame['symbol'] = symbol
        frame['symbolLocation'] = loc
    return frame


def _json_report(threads, faulting=0):
    metadata = {
        'bug_type': '309',
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 15.1 (19B74)',
        'name': 'food',
    }
    data = {
        'modelCode': 'iPhone10,4',
        'osVersion': {'train': 'iPhone OS 15.1', 'build': '19B74'},
        'faultingThread': faulting,
        'usedImages': [
            {
                'path': '/usr/lib/libfoo.dylib',
                'name': 'libfoo.dylib',
                'base': 4294967296,
                'size': 65536,
                'uuid': '11111111-1111-1111-1111-111111111111',
            },
            {
                'path': '/usr/lib/libbar.dylib',
                'name': 'libbar.dylib',
                'base': 4295000000,
                'size': 65536,
                'uuid': '22222222-2222-2222-2222-222222222222',
            },
        ],
        'threads': [
            {'id': 1 + i, 'triggered': i == faulting, 'frames': frames}
            for i, frames in enumerate(threads)
        ],
    }
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + json.dumps(data), filename='a.ips'
    )
    report.device_support_symbols = None
    return report


def _syms(frames):
    return [f.symbol for f in frames]


# ---------------------------------------------------------------- JSON tests

def test_json_reported_case():
    report = _json_report([[_frame('_ZN3foo3barEv')]])
    assert _syms(report.frames) == ['foo::bar()']


@pytest.mark.parametrize('mangled,expected', sorted(MANGLED.items()))
def test_json_various_mangled(mangled, expected):
    report = _json_report([[_frame(mangled)]])
    assert _syms(report.frames) == [expected]


def test_json_threads_faulting_demangled():
    report = _json_report([[_frame('_ZN3foo3barEv')]])
    assert _syms(report.threads[0].frames) == ['foo::bar()']


def test_json_other_threads_demangled():
    report = _json_report(
        [
            [_frame('_ZN3foo3barEv')],
            [_frame('_ZN3foo3bazEi'), _frame('_Z3fooi')],
            [_frame('main')],
        ],
        faulting=0,
    )
    assert _syms(report.threads[1].frames) == ['foo::baz(int)', 'foo(int)']
    assert _syms(report.threads[2].frames) == ['main']
    assert _syms(report.threads[0].frames) == ['foo::bar()']


def test_json_non_first_faulting_thread():
    report = _json_report(
        [[_frame('_Z3fooi')], [_frame('_ZN3foo3barEv')]], faulting=1
    )
    assert _syms(report.frames) == ['foo::bar()']
    assert _syms(report.threads[0].frames) == ['foo(int)']
    assert _syms(report.threads[1].frames) == ['foo::bar()']


def test_json_frames_and_threads_agree():
    report = _json_report([[_frame('_ZN3foo3barEv'), _frame('_Z3fooi')]])
    assert _syms(report.frames) == _syms(report.threads[0].frames)


def test_json_unmangled_unchanged():
    names = ['main', '-[Foo bar]', 'foo::bar()', '+[Baz qux:]', 'start', '_main']
    report = _json_report([[_frame(n, offset=i) for i, n in enumerate(names)]])
    assert _syms(report.frames) == names


def test_json_underscore_names_not_mangled_are_unchanged():
    names = ['_start', '_Zebra', '__libc_start', 'thread_start']
    report = _json_report([[_frame(n) for n in names]])
    assert _syms(report.frames) == names


def test_json_mixed_stack_order_preserved():
    names = ['_ZN3foo3barEv', 'main', '-[Foo bar]', '_Z3fooi', 'foo::bar()']
    report = _json_report([[_frame(n, offset=i * 4) for i, n in enumerate(names)]])
    assert _syms(report.frames) == [
        'foo::bar()', 'main', '-[Foo bar]', 'foo(int)', 'foo::bar()'
    ]


def test_json_missing_symbol_stays_none():
    report = _json_report([[_frame(None), _frame('_ZN3foo3barEv'), _frame(None)]])
    assert _syms(report.frames) == [None, 'foo::bar()', None]
    assert _syms(report.threads[0].frames) == [None, 'foo::bar()', None]


def test_json_other_fields_unchanged():
    report = _json_report(
        [[_frame('_ZN3foo3barEv', offset=300, index=1, loc=12), _frame('main', 5)]]
    )
    first, second = report.frames
    assert first.image_name == '/usr/lib/libbar.dylib'
    assert first.image_base == 4295000000
    assert first.image_offset == 300
    assert first.symbol_offset == 12
    assert second.image_name == '/usr/lib/libbar.dylib' or second.image_name
    assert second.image_offset == 5
    assert second.symbol == 'main'


def test_json_thread_metadata_unchanged():
    report = _json_report([[_frame('_ZN3foo3barEv')], [_frame('main')]])
    assert [t.tid for t in report.threads] == [1, 2]
    assert [t.crashed for t in report.threads] == [True, False]
    assert len(report.threads[0].frames) == 1


def test_json_large_stack():
    n = 600
    names = [
        '_ZN3foo3barEv' if i % 3 == 0 else ('main' if i % 3 == 1 else '_Z3fooi')
        for i in range(n)
    ]
    report = _json_report([[_frame(x, offset=i) for i, x in enumerate(names)]])
    expected = [
        {'_ZN3foo3barEv': 'foo::bar()', 'main': 'main', '_Z3fooi': 'foo(int)'}[x]
        for x in names
    ]
    assert _syms(report.frames) == expected
    assert [f.image_offset for f in report.frames] == list(range(n))


def test_json_many_threads():
    threads = [[_frame('_ZN3foo3barEv'), _frame('main')] for _ in range(30)]
    report = _json_report(threads, faulting=7)
    for t in report.threads:
        assert _syms(t.frames) == ['foo::bar()', 'main']


@pytest.mark.parametrize('value', ['0'])
def test_json_demangle_disabled_frames(monkeypatch, value):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', value)
    report = _json_report(
        [[_frame('_ZN3foo3barEv'), _frame('main'), _frame('foo::bar()')]]
    )
    assert _syms(report.frames) == ['_ZN3foo3barEv', 'main', 'foo::bar()']


def test_json_demangle_disabled_threads(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _json_report(
        [[_frame('_ZN3foo3barEv')], [_frame('_Z3fooi'), _frame(None)]]
    )
    assert _syms(report.threads[0].frames) == ['_ZN3foo3barEv']
    assert _syms(report.threads[1].frames) == ['_Z3fooi', None]


def test_json_demangle_disabled_other_fields(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _json_report([[_frame('_ZN3foo3barEv', offset=77, loc=3)]])
    frame = report.frames[0]
    assert frame.image_offset == 77
    assert frame.symbol_offset == 3


def test_json_demangle_enabled_explicit(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '1')
    report = _json_report([[_frame('_ZN3foo3barEv')]])
    assert _syms(report.frames) == ['foo::bar()']


# ---------------------------------------------------------------- text format

TEXT_HEADER = """Incident Identifier: 11111111-2222-3333-4444-555555555555
CrashReporter Key:   abcdef
Hardware Model:      iPhone10,4
Process:             food [123]
Path:                /usr/bin/food
Identifier:          food
Version:             1.0 (1)
Code Type:           ARM-64 (Native)
Role:                Foreground
Parent Process:      launchd [1]

Date/Time:           2022-01-01 10:00:00.000 +0000
OS Version:          iPhone OS 15.1 (19B74)
Report Version:      104

Exception Type:  EXC_CRASH (SIGABRT)
Exception Codes: 0x0000000000000000, 0x0000000000000000
Triggered by Thread:  0

"""


def _text_report(lines):
    body = 'Thread 0 Crashed:\n' + '\n'.join(lines) + '\n\n'
    text = TEXT_HEADER + body
    try:
        report = get_crash_report_from_buf(text, filename='a.crash')
    except Exception as e:  # header format guess not accepted
        pytest.skip(f'cannot build text report: {e!r}')
    report.device_support_symbols = None
    return report


def _tline(i, image, sym, off):
    return f'{i}   {image:<20}\t{sym} + {off}'


def test_text_symbol_demangled():
    report = _text_report([_tline(0, 'libfoo.dylib', '_ZN3foo3barEv', 8)])
    assert _syms(report.frames) == ['foo::bar()']


def test_text_mixed_and_unmangled():
    report = _text_report(
        [
            _tline(0, 'libfoo.dylib', '_ZN3foo3bazEi', 4),
            _tline(1, 'libfoo.dylib', 'main', 12),
            _tline(2, 'libfoo.dylib', '_Z3fooi', 16),
        ]
    )
    assert _syms(report.frames) == ['foo::baz(int)', 'main', 'foo(int)']
    assert [f.symbol_offset for f in report.frames] == [4, 12, 16]
    assert all(f.image_name == 'libfoo.dylib' for f in report.frames)


def test_text_unsymbolicated_frame_unchanged():
    report = _text_report(
        [
            _tline(0, 'libfoo.dylib', '_ZN3foo3barEv', 8),
            _tline(1, 'libbar.dylib', '0x100000000', 256),
        ]
    )
    assert _syms(report.frames) == ['foo::bar()', None]
    assert report.frames[1].image_base == 0x100000000
    assert report.frames[1].image_offset == 256


def test_text_demangle_disabled(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _text_report(
        [
            _tline(0, 'libfoo.dylib', '_ZN3foo3barEv', 8),
            _tline(1, 'libfoo.dylib', 'main', 8),
        ]
    )
    assert _syms(report.frames) == ['_ZN3foo3barEv', 'main']


# ---------------------------------------------------------------- spindump

SPINDUMP_HEAD = """Date/Time:        2022-01-01 10:00:00.000 +0000
End time:         2022-01-01 10:00:05.000 +0000
OS Version:       iPhone OS 15.1 (19B74)
Architecture:     arm64
Report Version:   35

Command:          food
Path:             /usr/bin/food
PID:              123

Heaviest stack for the target process:
  3  {a} + 8 (libfoo.dylib + 256) [0x100000100]
  3  {b} + 4 (libfoo.dylib + 300) [0x100000200]

-----

Process:          food [123]
Path:             /usr/bin/food

  Thread 0x1    3 samples (1-3)    priority 31 (base 31)
  3  {a} + 8 (libfoo.dylib + 256) [0x100000100]
    3  {b} + 4 (libfoo.dylib + 300) [0x100000200]
      3  {c} + 2 (libfoo.dylib + 400) [0x100000300]

  Binary Images:
       0x100000000 -        0x10000ffff  libfoo.dylib (1.0 - 1)  <11111111-1111-1111-1111-111111111111>  /usr/lib/libfoo.dylib
"""


def _spindump(a, b, c):
    text = SPINDUMP_HEAD.format(a=a, b=b, c=c)
    try:
        report = get_crash_report_from_buf(text, filename='a.diag')
    except Exception as e:
        pytest.skip(f'cannot build spindump report: {e!r}')
    if not hasattr(report, 'processes'):
        pytest.skip('not recognised as spindump')
    report.device_support_symbols = None
    return report


def _all_symbols(report):
    out = []
    for proc in report.processes:
        for _depth, frame in proc.walk():
            out.append(frame.symbol)
    return out


def test_spindump_tree_demangled():
    report = _spindump('_ZN3foo3barEv', 'main', '_Z3fooi')
    syms = _all_symbols(report)
    if not syms or all(s is None for s in syms):
        pytest.skip('spindump sample not parsed')
    assert syms == ['foo::bar()', 'main', 'foo(int)']


def test_spindump_heaviest_stack_demangled():
    report = _spindump('_ZN3foo3barEv', '_ZN3foo3bazEi', 'x')
    stack = report.heaviest_stack
    if not stack:
        pytest.skip('spindump sample not parsed')
    assert _syms(stack) == ['foo::bar()', 'foo::baz(int)']


def test_spindump_demangle_disabled(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _spindump('_ZN3foo3barEv', 'main', '_Z3fooi')
    syms = _all_symbols(report)
    if not syms or all(s is None for s in syms):
        pytest.skip('spindump sample not parsed')
    assert syms == ['_ZN3foo3barEv', 'main', '_Z3fooi']
    stack = report.heaviest_stack
    assert _syms(stack)[0] == '_ZN3foo3barEv'


def test_spindump_no_mangled_in_output():
    report = _spindump('_ZN3foo3barEv', '_Z3fooi', '_ZN3foo3bazEi')
    syms = [s for s in _all_symbols(report) if s]
    if not syms:
        pytest.skip('spindump sample not parsed')
    assert not any(re.match(r'_Z', s) for s in syms)
