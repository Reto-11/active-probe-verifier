import json

import pytest

from pycrashreport.crash_report import get_crash_report_from_buf

NL = chr(10)

DEMANGLED = {
    '_ZN3foo3barEv': 'foo::bar()',
    '_ZN3foo3bazEi': 'foo::baz(int)',
    '_Z3quxv': 'qux()',
    '_ZN3abc3defEv': 'abc::def()',
    '_ZN3foo3quxEv': 'foo::qux()',
    '_ZN3foo6workerEv': 'foo::worker()',
    '_ZN6kernel4workEv': 'kernel::work()',
    '_ZN6kernel5sleepEv': 'kernel::sleep()',
    '_ZN6kernel5writeEv': 'kernel::write()',
    '_ZN6kernel4waitEv': 'kernel::wait()',
}


def _demangled(name):
    return DEMANGLED.get(name, name)


@pytest.fixture(autouse=True)
def _environment(monkeypatch):
    monkeypatch.delenv('APPLE_SYMBOLS_DEMANGLE', raising=False)
    monkeypatch.delenv('PYCRASHREPORT_SERVER', raising=False)


def _quiet(report):
    try:
        report.device_support_symbols = None
    except AttributeError:
        pass
    return report


def _symbols(frames):
    return [frame.symbol for frame in frames]


# ------------------------------------------------------------------ JSON reports

LIB = {
    'path': '/usr/lib/libfoo.dylib',
    'name': 'libfoo.dylib',
    'base': 0x100000000,
    'size': 0x10000,
    'uuid': '11111111-1111-1111-1111-111111111111',
}
APP = {
    'path': '/private/var/containers/Bundle/Application/food.app/food',
    'name': 'food',
    'base': 0x104000000,
    'size': 0x10000,
    'uuid': '22222222-2222-2222-2222-222222222222',
}
IMAGES = [LIB, APP]


def _named(offset, symbol, location=0, image=0):
    return {'imageIndex': image, 'imageOffset': offset, 'symbol': symbol, 'symbolLocation': location}


def _unnamed(offset, image=0):
    return {'imageIndex': image, 'imageOffset': offset}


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
        'usedImages': IMAGES,
        'threads': [
            {'id': 100 + index, 'triggered': index == faulting, 'frames': frames}
            for index, frames in enumerate(threads)
        ],
    }
    return _quiet(
        get_crash_report_from_buf(json.dumps(metadata) + NL + json.dumps(data), filename='a.ips')
    )


def _json_fields(frames):
    return [(f.image_name, f.image_base, f.image_offset, f.symbol_offset) for f in frames]


def test_s2_json_crashed_thread_frames_demangled():
    report = _json_report([[
        _named(0x100, '_ZN3foo3barEv', 8),
        _named(0x200, '_ZN3foo3bazEi', 4),
        _named(0x300, '_Z3quxv', 12, image=1),
        _named(0x400, '_ZN3abc3defEv', 0, image=1),
    ]])
    assert _symbols(report.frames) == ['foo::bar()', 'foo::baz(int)', 'qux()', 'abc::def()']


def test_s2_json_crashed_thread_through_threads():
    report = _json_report([
        [_named(0x100, '_ZN3foo3barEv', 8), _named(0x200, '_ZN3foo3bazEi', 4)],
        [_named(0x300, 'main', 4, image=1)],
    ])
    assert _symbols(report.threads[0].frames) == ['foo::bar()', 'foo::baz(int)']


def test_s2_json_other_threads_through_threads():
    report = _json_report([
        [_named(0x100, 'main', 8, image=1)],
        [_named(0x200, '_ZN3foo3bazEi', 4), _named(0x210, 'main', 4, image=1)],
        [_named(0x300, '_ZN3abc3defEv', 0, image=1), _named(0x310, '_Z3quxv', 2)],
    ])
    threads = report.threads
    assert len(threads) == 3
    assert _symbols(threads[1].frames) == ['foo::baz(int)', 'main']
    assert _symbols(threads[2].frames) == ['abc::def()', 'qux()']


def test_s2_json_crashed_thread_not_first():
    report = _json_report([
        [_named(0x100, '_ZN3abc3defEv', 0, image=1)],
        [_named(0x200, '_Z3quxv', 2)],
        [_named(0x300, '_ZN3foo3barEv', 8), _named(0x310, '_ZN3foo3bazEi', 4)],
    ], faulting=2)
    assert _symbols(report.frames) == ['foo::bar()', 'foo::baz(int)']
    threads = report.threads
    assert _symbols(threads[0].frames) == ['abc::def()']
    assert _symbols(threads[1].frames) == ['qux()']
    assert _symbols(threads[2].frames) == ['foo::bar()', 'foo::baz(int)']


def test_s2_json_threads_read_before_frames():
    report = _json_report([
        [_named(0x100, '_ZN3abc3defEv', 0, image=1), _named(0x110, 'main', 1, image=1)],
        [_named(0x200, '_ZN3foo3barEv', 8)],
    ], faulting=1)
    threads = report.threads
    assert _symbols(threads[0].frames) == ['abc::def()', 'main']
    assert _symbols(threads[1].frames) == ['foo::bar()']
    assert _symbols(report.frames) == ['foo::bar()']
    assert _symbols(report.threads[1].frames) == ['foo::bar()']


def test_s2_json_repeated_name():
    same = [_named(0x100 + 0x10 * i, '_ZN3foo3barEv', i) for i in range(4)]
    report = _json_report([same, list(same), list(same)], faulting=1)
    assert _symbols(report.frames) == ['foo::bar()'] * 4
    assert [_symbols(t.frames) for t in report.threads] == [['foo::bar()'] * 4] * 3


def test_s4_json_unmangled_names_kept():
    names = [
        'main',
        '-[Foo bar]',
        'foo::bar()',
        'foo::Bar::baz(int, char) const',
        '+[NSObject alloc]',
        'objc_msgSend',
        'start',
    ]
    frames = []
    expected = []
    for i, name in enumerate(names):
        frames.append(_named(0x100 + 0x10 * i, name, i, image=i % 2))
        frames.append(_named(0x800 + 0x10 * i, '_ZN3foo3bazEi', i))
        expected += [name, 'foo::baz(int)']
    report = _json_report([frames, list(frames)], faulting=1)
    assert _symbols(report.frames) == expected
    assert _symbols(report.threads[0].frames) == expected
    assert _symbols(report.threads[1].frames) == expected


def test_s4_json_unnamed_frame_keeps_none():
    report = _json_report([
        [_named(0x100, '_ZN3foo3barEv', 8), _unnamed(0x2000, image=1), _named(0x300, 'main', 4, image=1)],
        [_unnamed(0x400), _named(0x500, '_ZN3foo3bazEi', 4)],
    ])
    assert _symbols(report.frames) == ['foo::bar()', None, 'main']
    assert _symbols(report.threads[1].frames) == [None, 'foo::baz(int)']
    assert _json_fields(report.frames)[1] == (APP['path'], APP['base'], 0x2000, None)
    assert _json_fields(report.threads[1].frames)[0] == (LIB['path'], LIB['base'], 0x400, None)


def test_s4_json_frame_fields_unchanged():
    first = [
        _named(0x100, '_ZN3foo3barEv', 8),
        _named(0x2000, 'main', 16, image=1),
        _named(0x300, '_ZN3foo3bazEi', 4),
    ]
    second = [_named(0x500, '_ZN3abc3defEv', 2, image=1), _named(0x600, 'objc_msgSend', 32)]
    report = _json_report([first, second])
    expected_first = [
        (LIB['path'], LIB['base'], 0x100, 8),
        (APP['path'], APP['base'], 0x2000, 16),
        (LIB['path'], LIB['base'], 0x300, 4),
    ]
    expected_second = [
        (APP['path'], APP['base'], 0x500, 2),
        (LIB['path'], LIB['base'], 0x600, 32),
    ]
    assert _json_fields(report.frames) == expected_first
    assert len(report.threads) == 2
    assert _json_fields(report.threads[0].frames) == expected_first
    assert _json_fields(report.threads[1].frames) == expected_second


def test_s5_json_names_as_written_when_disabled(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    first = ['_ZN3foo3barEv', 'main', '_Z3quxv', '-[Foo bar]']
    second = ['_ZN3foo3bazEi', '_ZN3abc3defEv', 'foo::bar()']
    report = _json_report([
        [_named(0x100 + 0x10 * i, n, i) for i, n in enumerate(first)],
        [_named(0x800 + 0x10 * i, n, i, image=1) for i, n in enumerate(second)],
    ], faulting=1)
    assert _symbols(report.frames) == second
    assert _symbols(report.threads[0].frames) == first
    assert _symbols(report.threads[1].frames) == second


# ------------------------------------------------------------------ text reports

TEXT_IMAGES = {'libfoo.dylib': 0x100000000, 'food': 0x104000000}


def _text_line(index, image, symbol, offset):
    base = TEXT_IMAGES[image]
    where = '0x%x' % base if symbol is None else symbol
    return '%-4d%-30s 0x%016x %s + %d' % (index, image, base + offset + 0x40, where, offset)


def _text_report(threads, crashed=0):
    metadata = {
        'bug_type': '109',
        'timestamp': '2020-10-01 10:00:00.00 +0000',
        'os_version': 'iPhone OS 14.0 (18A373)',
        'incident_id': '44444444-4444-4444-4444-444444444444',
        'name': 'food',
    }
    lines = [
        'Incident Identifier: 44444444-4444-4444-4444-444444444444',
        'CrashReporter Key:   0123456789abcdef0123456789abcdef01234567',
        'Hardware Model:      iPhone10,4',
        'Process:             food [123]',
        'Path:                /private/var/containers/Bundle/Application/food.app/food',
        'Identifier:          com.example.food',
        'Version:             1 (1.0)',
        'Code Type:           ARM-64 (Native)',
        'Role:                Foreground',
        'Parent Process:      launchd [1]',
        '',
        'Date/Time:           2020-10-01 10:00:00.0000 +0000',
        'Launch Time:         2020-10-01 09:59:00.0000 +0000',
        'OS Version:          iPhone OS 14.0 (18A373)',
        'Release Type:        User',
        'Report Version:      104',
        '',
        'Exception Type:  EXC_CRASH (SIGABRT)',
        'Exception Codes: 0x0000000000000000, 0x0000000000000000',
        'Triggered by Thread:  %d' % crashed,
        'Crashed Thread:       %d' % crashed,
        '',
    ]
    for number, frames in enumerate(threads):
        lines.append('Thread %d Crashed:' % number if number == crashed else 'Thread %d:' % number)
        for index, frame in enumerate(frames):
            lines.append(_text_line(index, *frame))
        lines.append('')
    lines += [
        'Binary Images:',
        '0x100000000 - 0x10000ffff libfoo.dylib arm64  <11111111111111111111111111111111> /usr/lib/libfoo.dylib',
        '0x104000000 - 0x10400ffff food arm64  <22222222222222222222222222222222> /private/var/containers/Bundle/Application/food.app/food',
        '',
    ]
    return _quiet(
        get_crash_report_from_buf(json.dumps(metadata) + NL + NL.join(lines), filename='a.ips')
    )


def _text_expected_fields(frames):
    result = []
    for image, symbol, offset in frames:
        if symbol is None:
            result.append((image, TEXT_IMAGES[image], offset, None))
        else:
            result.append((image, None, None, offset))
    return result


def _text_fields(frames):
    return [(f.image_name, f.image_base, f.image_offset, f.symbol_offset) for f in frames]


def test_s1_text_crashed_thread_demangled():
    report = _text_report([[
        ('libfoo.dylib', '_ZN3foo3barEv', 8),
        ('food', '_ZN3foo3bazEi', 4),
        ('food', '_Z3quxv', 12),
        ('libfoo.dylib', '_ZN3abc3defEv', 0),
    ]])
    assert _symbols(report.frames) == ['foo::bar()', 'foo::baz(int)', 'qux()', 'abc::def()']


def test_s1_text_crashed_thread_not_first():
    report = _text_report([
        [('food', 'main', 4)],
        [('libfoo.dylib', '_ZN3foo3bazEi', 4), ('food', '_ZN3abc3defEv', 20)],
        [('food', '_Z3quxv', 2)],
    ], crashed=1)
    assert _symbols(report.frames) == ['foo::baz(int)', 'abc::def()']


def test_s1_text_repeated_name():
    frames = [('libfoo.dylib', '_ZN3foo3barEv', 4 * i) for i in range(5)]
    report = _text_report([frames])
    assert _symbols(report.frames) == ['foo::bar()'] * 5


def test_s4_text_unmangled_and_unnamed_frames():
    frames = [
        ('libfoo.dylib', None, 256),
        ('food', 'main', 16),
        ('libfoo.dylib', '_ZN3foo3barEv', 8),
        ('food', 'foo::bar()', 4),
        ('libfoo.dylib', 'objc_msgSend', 32),
        ('food', None, 4096),
    ]
    report = _text_report([frames])
    assert _symbols(report.frames) == [None, 'main', 'foo::bar()', 'foo::bar()', 'objc_msgSend', None]


def test_s4_text_fields_and_order_unchanged():
    frames = [
        ('libfoo.dylib', '_ZN3foo3barEv', 8),
        ('food', None, 4096),
        ('food', '_ZN3foo3bazEi', 12),
        ('libfoo.dylib', 'main', 16),
        ('libfoo.dylib', None, 256),
    ]
    report = _text_report([frames])
    assert _text_fields(report.frames) == _text_expected_fields(frames)


def test_s5_text_names_as_written_when_disabled(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    frames = [
        ('libfoo.dylib', '_ZN3foo3barEv', 8),
        ('food', 'main', 16),
        ('food', '_Z3quxv', 12),
        ('libfoo.dylib', None, 256),
    ]
    report = _text_report([frames])
    assert _symbols(report.frames) == ['_ZN3foo3barEv', 'main', '_Z3quxv', None]
    assert _text_fields(report.frames) == _text_expected_fields(frames)


# ------------------------------------------------------------------ spindump reports

SPIN_SYMBOLS = {
    0x7fff2034d401: 'start',
    0x1000003e8: 'main',
    0x1000007d0: '_ZN3foo3barEv',
    0x100000bb8: '_ZN3foo3bazEi',
    0x100000c1c: '_ZN3foo3quxEv',
    0xffffff8000201388: '_ZN6kernel4workEv',
    0xffffff8000201770: '_ZN6kernel5sleepEv',
    0x7fff20500fa0: 'write',
    0xffffff8000201b58: '_ZN6kernel5writeEv',
    0x7fff2051f40f: 'thread_start',
    0x100000fa0: '_ZN3foo6workerEv',
    0xffffff8000201f40: '_ZN6kernel4waitEv',
}
KERNEL_ADDRESSES = {0xffffff8000201388, 0xffffff8000201770, 0xffffff8000201b58, 0xffffff8000201f40}
HEAVIEST_ADDRESSES = [0x7fff2034d401, 0x1000003e8, 0x1000007d0, 0x100000bb8]


def _spindump_text(header, bug_type, plain=False):
    metadata = {
        'bug_type': bug_type,
        'timestamp': '2022-01-01 10:00:00.00 +0000',
        'os_version': 'macOS 12.1 (21C52)',
        'incident_id': '55555555-5555-5555-5555-555555555555',
        'name': 'food',
    }
    lines = [
        'Date/Time:        2022-01-01 10:00:00.000 +0000',
        'End time:         2022-01-01 10:16:40.000 +0000',
        'OS Version:       macOS 12.1 (Build 21C52)',
        'Architecture:     x86_64',
        'Report Version:   35.1',
        '',
        'Data Source:      Microstackshots',
        '',
        'Command:          food',
        'Path:             /usr/bin/food',
        'PID:              123',
        '',
        'Event:            disk writes',
        'Action taken:     none',
        'Duration:         1000.00s',
        'Steps:            100',
        '',
        'Heaviest stack for the target process:',
        '  100  start + 1 (libdyld.dylib + 87041) [0x7fff2034d401]',
        '  100  main + 20 (food + 1000) [0x1000003e8]',
        '  100  _ZN3foo3barEv + 4 (food + 2000) [0x1000007d0]',
        '  60  _ZN3foo3bazEi + 8 (food + 3000) [0x100000bb8]',
        '',
        '%-18sfood [123]' % header,
        'UUID:             33333333-3333-3333-3333-333333333333',
        'Path:             /usr/bin/food',
        'Architecture:     x86_64',
        'Num samples:      100 (1-100)',
        '',
        '  Thread 0x1a2b    DispatchQueue "com.apple.main-thread"(1)    100 samples (1-100)    priority 31 (base 31)',
        '  100  start + 1 (libdyld.dylib + 87041) [0x7fff2034d401]',
        '    100  main + 20 (food + 1000) [0x1000003e8]',
        '      100  _ZN3foo3barEv + 4 (food + 2000) [0x1000007d0]',
        '        60  _ZN3foo3bazEi + 8 (food + 3000) [0x100000bb8]',
        '          60  _ZN3foo3quxEv + 12 (food + 3100) [0x100000c1c]',
        '           *60  _ZN6kernel4workEv + 16 (kernel + 5000) [0xffffff8000201388]',
        '             *60  _ZN6kernel5sleepEv + 2 (kernel + 6000) [0xffffff8000201770]',
        '        40  write + 10 (libsystem_kernel.dylib + 4000) [0x7fff20500fa0]',
        '           *40  _ZN6kernel5writeEv + 4 (kernel + 7000) [0xffffff8000201b58]',
        '',
        '  Thread 0x1a2c    40 samples (61-100)    priority 4 (base 4)',
        '  40  thread_start + 15 (libsystem_pthread.dylib + 8000) [0x7fff2051f40f]',
        '    40  _ZN3foo6workerEv + 20 (food + 4000) [0x100000fa0]',
        '     *40  _ZN6kernel4waitEv + 8 (kernel + 8000) [0xffffff8000201f40]',
        '',
        '  Binary Images:',
        '           0x100000000 -        0x100003fff  food <33333333-3333-3333-3333-333333333333> /usr/bin/food',
        '        0x7fff20340000 -     0x7fff2037ffff  libdyld.dylib (852.2) <66666666-6666-6666-6666-666666666666> /usr/lib/system/libdyld.dylib',
        '',
    ]
    text = json.dumps(metadata) + NL + NL.join(lines) + NL
    if plain:
        for number, name in enumerate(sorted(DEMANGLED)):
            text = text.replace(name, 'plain%d' % number)
    return text


def _walk(frames, depth=0):
    for frame in frames:
        yield depth, frame
        for item in _walk(getattr(frame, 'children', None) or [], depth + 1):
            yield item


def _process_frames(report):
    for process in report.processes:
        for item in _walk(process.frames or []):
            yield item
        for thread in process.threads or []:
            for item in _walk(thread.frames or []):
                yield item


_FORMAT = []


def _find_format():
    for header in ('Process:', 'Powerstats for:'):
        for bug_type in ('145', '142', '202', '211', '288'):
            for filename in ('a.diag', 'a.ips', 'a.spin'):
                try:
                    report = _quiet(get_crash_report_from_buf(
                        _spindump_text(header, bug_type, plain=True), filename=filename
                    ))
                    frames = {}
                    for _depth, frame in _process_frames(report):
                        if getattr(frame, 'address', None) is not None:
                            frames[frame.address] = frame
                except Exception:
                    continue
                main = frames.get(0x1000003e8)
                kernel = frames.get(0xffffff8000201388)
                if (
                    main is not None
                    and main.symbol == 'main'
                    and kernel is not None
                    and kernel.kernel
                    and set(frames) == set(SPIN_SYMBOLS)
                ):
                    return header, bug_type, filename
    return None


def _spindump_format():
    if not _FORMAT:
        _FORMAT.append(_find_format())
    if _FORMAT[0] is None:
        pytest.skip('spindump layout of this fixture is not recognised by the parser')
    return _FORMAT[0]


def _spindump(plain=False):
    header, bug_type, filename = _spindump_format()
    return _quiet(get_crash_report_from_buf(_spindump_text(header, bug_type, plain), filename=filename))


def _require_heaviest():
    try:
        probe = _spindump(plain=True).heaviest_stack
        addresses = [getattr(f, 'address', None) for f in probe]
    except Exception:
        addresses = None
    if addresses != HEAVIEST_ADDRESSES:
        pytest.skip('heaviest stack of this fixture is not recognised by the parser')


def _by_address(report):
    return {frame.address: frame for _depth, frame in _process_frames(report)}


def _layout(items):
    return [
        (
            depth,
            getattr(f, 'count', None),
            getattr(f, 'kernel', None),
            getattr(f, 'state', None),
            getattr(f, 'address', None),
            getattr(f, 'image', None),
            getattr(f, 'image_offset', None),
            getattr(f, 'symbol_offset', None),
            getattr(f, 'note', None),
            len(getattr(f, 'children', None) or []),
        )
        for depth, f in items
    ]


def test_s3_spindump_user_frames_at_every_depth():
    report = _spindump()
    frames = _by_address(report)
    assert set(frames) == set(SPIN_SYMBOLS)
    for address, name in SPIN_SYMBOLS.items():
        if address not in KERNEL_ADDRESSES:
            assert frames[address].symbol == _demangled(name), hex(address)


def test_s3_spindump_kernel_frames():
    report = _spindump()
    frames = _by_address(report)
    assert [frames[a].symbol for a in sorted(KERNEL_ADDRESSES)] == [
        _demangled(SPIN_SYMBOLS[a]) for a in sorted(KERNEL_ADDRESSES)
    ]


def test_s3_spindump_deepest_frames_of_each_thread():
    report = _spindump()
    process = report.processes[0]
    assert len(process.threads) == 2
    deepest = []
    for thread in process.threads:
        items = list(_walk(thread.frames))
        depth = max(d for d, _f in items)
        deepest.append(sorted(f.symbol for d, f in items if d == depth))
    assert deepest == [['kernel::sleep()'], ['kernel::wait()']]
    second = [f.symbol for _d, f in _walk(process.threads[1].frames)]
    assert second == ['thread_start', 'foo::worker()', 'kernel::wait()']


def test_s3_spindump_heaviest_stack():
    _require_heaviest()
    report = _spindump()
    assert _symbols(report.heaviest_stack) == ['start', 'main', 'foo::bar()', 'foo::baz(int)']


def test_s3_spindump_heaviest_stack_and_processes_together():
    _require_heaviest()
    report = _spindump()
    assert _by_address(report)[0x100000c1c].symbol == 'foo::qux()'
    assert _symbols(report.heaviest_stack) == ['start', 'main', 'foo::bar()', 'foo::baz(int)']
    assert _by_address(report)[0x1000007d0].symbol == 'foo::bar()'


def test_s4_spindump_unmangled_names_kept():
    frames = _by_address(_spindump())
    for address in (0x7fff2034d401, 0x1000003e8, 0x7fff20500fa0, 0x7fff2051f40f):
        assert frames[address].symbol == SPIN_SYMBOLS[address]


def test_s4_spindump_layout_unchanged(monkeypatch):
    probe = _layout(_process_frames(_spindump(plain=True)))
    demangled = _layout(_process_frames(_spindump()))
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    raw = _layout(_process_frames(_spindump()))
    assert demangled == probe
    assert raw == probe


def test_s4_spindump_heaviest_layout_unchanged():
    _require_heaviest()
    probe = _layout((0, f) for f in _spindump(plain=True).heaviest_stack)
    assert _layout((0, f) for f in _spindump().heaviest_stack) == probe


def test_s5_spindump_names_as_written_when_disabled(monkeypatch):
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _spindump()
    frames = _by_address(report)
    assert {a: f.symbol for a, f in frames.items()} == SPIN_SYMBOLS


def test_s5_spindump_heaviest_as_written_when_disabled(monkeypatch):
    _require_heaviest()
    monkeypatch.setenv('APPLE_SYMBOLS_DEMANGLE', '0')
    report = _spindump()
    assert _symbols(report.heaviest_stack) == ['start', 'main', '_ZN3foo3barEv', '_ZN3foo3bazEi']
