import json

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf

NAMES = [
    (
        '_ZN14NWIOConnection27_startConnection_CompletionEv',
        'NWIOConnection::_startConnection_Completion()',
    ),
    ('_ZN3foo3barEv', 'foo::bar()'),
    ('_Z3addii', 'add(int, int)'),
    ('_ZNK3Foo3getEv', 'Foo::get() const'),
]
MANGLED = [mangled for mangled, _ in NAMES]
DEMANGLED = [demangled for _, demangled in NAMES]
IMAGE_BASE = 0x100000000


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)


def load(metadata, body):
    report = get_crash_report_from_buf(
        json.dumps(metadata) + '\n' + body, filename='a.ips'
    )
    # nothing but the report itself names the frames
    report.device_support_symbols = None
    return report


def text_report(names):
    """A text report, where a name of None is a frame which is not symbolicated."""
    lines = [
        'Incident Identifier: 22222222-2222-2222-2222-222222222222',
        'Hardware Model:      iPhone10,4',
        'Process:             food [123]',
        'Path:                /usr/libexec/food',
        'OS Version:          iPhone OS 14.2 (18B92)',
        'Exception Type:  EXC_CRASH (SIGABRT)',
        'Triggered by Thread:  0',
        '',
        'Thread 0 Crashed:',
    ]
    for i, name in enumerate(names):
        place = '0x100000000' if name is None else name
        lines.append(
            f'{i}   libfoo.dylib                  \t0x{IMAGE_BASE + 16 + i:016x} {place} + {16 + i}'
        )
    lines += ['', 'Thread 1:', '0   libbar.dylib  \t0x0000000200000010 other + 16', '']
    metadata = {
        'bug_type': '109',
        'timestamp': '2021-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 14.2 (18B92)',
        'name': 'food',
    }
    return load(metadata, '\n'.join(lines))


def json_report(threads, faulting=0):
    """A JSON report of threads given as lists of names, None for a frame without one."""
    data_threads = []
    for index, names in enumerate(threads):
        frames = []
        for i, name in enumerate(names):
            frame = {'imageIndex': 0, 'imageOffset': 256 + i}
            if name is not None:
                frame['symbol'] = name
                frame['symbolLocation'] = 8 + i
            frames.append(frame)
        thread = {'id': 100 + index, 'frames': frames}
        if index == faulting:
            thread['triggered'] = True
        data_threads.append(thread)
    data = {
        'modelCode': 'iPhone10,4',
        'osVersion': {'train': 'iPhone OS 15.1', 'build': '19B74'},
        'faultingThread': faulting,
        'usedImages': [
            {
                'path': '/usr/lib/libfoo.dylib',
                'name': 'libfoo.dylib',
                'base': IMAGE_BASE,
                'size': 65536,
                'uuid': '11111111-1111-1111-1111-111111111111',
            }
        ],
        'threads': data_threads,
    }
    metadata = {
        'bug_type': '309',
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 15.1 (19B74)',
        'name': 'food',
    }
    return load(metadata, json.dumps(data))


def stack_line(prefix, name, offset=780):
    named = '???' if name is None else f'{name} + 8'
    return f'{prefix}10  {named} (libfoo.dylib + {offset}) [0x{IMAGE_BASE + offset:x}]'


def spindump_report(tree, heaviest=('main',)):
    metadata = {'bug_type': '145', 'timestamp': '2026-11-17 02:36:22.00 -0800'}
    report = None
    # disk writes reports and full spindumps introduce a process differently
    for header in ('Powerstats for:   food [123]', 'Process:          food [123]'):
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
            *[stack_line('  ', name) for name in heaviest],
            '',
            header,
            'Path:             /usr/libexec/food',
            'Architecture:     arm64e',
            'Num samples:      10 (100%)',
            '',
            *tree,
            '',
            '  Binary Images:',
            '           0x100000000 -        0x10000ffff  libfoo.dylib (1.0) '
            '<11111111-1111-1111-1111-111111111111>  /usr/lib/libfoo.dylib',
            '',
        ]
        report = load(metadata, '\n'.join(lines))
        if report.processes:
            break
    return report


def nested(names):
    return [stack_line('  ' * (i + 1), name) for i, name in enumerate(names)]


def tree_frames(report):
    return [frame for process in report.processes for _, frame in process.walk()]


def symbols(frames):
    return [frame.symbol for frame in frames]


@pytest.mark.parametrize('mangled, demangled', NAMES)
def test_s1_text_name(mangled, demangled):
    assert symbols(text_report([mangled]).frames) == [demangled]


def test_s1_text_every_position():
    names = [MANGLED[0], 'main', *MANGLED[1:]]
    expected = [DEMANGLED[0], 'main', *DEMANGLED[1:]]
    assert symbols(text_report(names).frames) == expected


@pytest.mark.parametrize('mangled, demangled', NAMES)
def test_s2_json_name(mangled, demangled):
    assert symbols(json_report([[mangled]]).frames) == [demangled]


def test_s2_json_every_position():
    names = [MANGLED[0], 'main', *MANGLED[1:]]
    expected = [DEMANGLED[0], 'main', *DEMANGLED[1:]]
    assert symbols(json_report([names]).frames) == expected


@pytest.mark.parametrize('faulting', [0, 1, 2])
def test_s2_json_every_thread(faulting):
    report = json_report(
        [[MANGLED[0]], ['main', MANGLED[1]], [MANGLED[2], MANGLED[3]]], faulting
    )
    expected = [[DEMANGLED[0]], ['main', DEMANGLED[1]], [DEMANGLED[2], DEMANGLED[3]]]
    assert [symbols(thread.frames) for thread in report.threads] == expected
    assert symbols(report.frames) == expected[faulting]


@pytest.mark.parametrize('mangled, demangled', NAMES)
def test_s3_spindump_name(mangled, demangled):
    assert symbols(tree_frames(spindump_report(nested([mangled])))) == [demangled]


def test_s3_spindump_any_depth():
    report = spindump_report(nested(['main', *MANGLED]))
    assert symbols(tree_frames(report)) == ['main', *DEMANGLED]


def test_s3_spindump_sibling_frames():
    tree = [
        stack_line('  ', 'main'),
        stack_line('    ', MANGLED[0]),
        stack_line('    ', MANGLED[1]),
    ]
    assert symbols(tree_frames(spindump_report(tree))) == ['main', *DEMANGLED[:2]]


def test_s3_spindump_kernel_frame():
    tree = [stack_line('  ', 'main'), stack_line('     *', MANGLED[1])]
    frames = tree_frames(spindump_report(tree))
    assert symbols(frames) == ['main', DEMANGLED[1]]
    assert frames[1].kernel


def test_s3_spindump_thread_stack():
    tree = [
        '  Thread 0x1a2b    DispatchQueue "com.apple.main-thread"(1)    10 samples (1-10)',
        *nested(['main', MANGLED[0], MANGLED[1]]),
    ]
    assert symbols(tree_frames(spindump_report(tree))) == ['main', *DEMANGLED[:2]]


def test_s3_spindump_heaviest_stack():
    report = spindump_report(nested(['main']), heaviest=['main', *MANGLED])
    assert symbols(report.heaviest_stack) == ['main', *DEMANGLED]


@pytest.mark.parametrize('name', ['main', 'nanosleep'])
def test_s4_text_plain_name(name):
    assert symbols(text_report([name]).frames) == [name]


@pytest.mark.parametrize('name', ['main', '-[Foo bar]', 'foo::bar(int)'])
def test_s4_json_plain_name(name):
    report = json_report([[name], [name]])
    assert symbols(report.frames) == [name]
    assert symbols(report.threads[1].frames) == [name]


@pytest.mark.parametrize('name', ['main', '-[Foo bar]'])
def test_s4_spindump_plain_name(name):
    report = spindump_report(nested([name]), heaviest=[name])
    assert symbols(tree_frames(report)) == [name]
    assert symbols(report.heaviest_stack) == [name]


def test_s4_text_other_fields_and_unnamed_frame():
    named, unnamed = text_report([MANGLED[1], None]).frames
    assert named.image_name == 'libfoo.dylib'
    assert named.image_base is None
    assert named.image_offset is None
    assert named.symbol_offset == 16
    assert unnamed.symbol is None
    assert unnamed.symbol_offset is None
    assert unnamed.image_base == IMAGE_BASE
    assert unnamed.image_offset == 17


def test_s4_json_other_fields_and_unnamed_frame():
    named, unnamed = json_report([[MANGLED[1], None]]).frames
    assert named.image_name == '/usr/lib/libfoo.dylib'
    assert named.image_base == IMAGE_BASE
    assert named.image_offset == 256
    assert named.symbol_offset == 8
    assert unnamed.symbol is None
    assert unnamed.symbol_offset is None
    assert unnamed.image_offset == 257


def test_s4_spindump_other_fields_and_unnamed_frame():
    named, unnamed = tree_frames(spindump_report(nested([MANGLED[1], None])))
    assert named.count == 10
    assert named.image == 'libfoo.dylib'
    assert named.image_offset == 780
    assert named.address == IMAGE_BASE + 780
    assert named.symbol_offset == 8
    assert unnamed.symbol is None
    assert unnamed.image_offset == 780
    assert unnamed.address == IMAGE_BASE + 780


def test_s5_text_demangling_turned_off(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    assert symbols(text_report(MANGLED).frames) == MANGLED


def test_s5_json_demangling_turned_off(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = json_report([MANGLED, MANGLED])
    assert symbols(report.frames) == MANGLED
    assert [symbols(thread.frames) for thread in report.threads] == [MANGLED, MANGLED]


def test_s5_spindump_demangling_turned_off(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = spindump_report(nested(MANGLED), heaviest=MANGLED)
    assert symbols(tree_frames(report)) == MANGLED
    assert symbols(report.heaviest_stack) == MANGLED
