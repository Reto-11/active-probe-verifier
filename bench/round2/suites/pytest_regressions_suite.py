import hashlib
import json
import zipfile
from pathlib import Path
from pathlib import PurePosixPath

import pytest

pytest_plugins = ['pytester']

SAVED = 'regression artifacts saved in:'
KINDS = ['dir', 'zip-root', 'zip-folder']


# --------------------------------------------------------------------------- helpers


@pytest.fixture
def project(pytester, monkeypatch):
    monkeypatch.delenv('CHANGED_CONTENT', raising=False)
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(
        test_foo='''
        import os

        def test_changed(file_regression):
            file_regression.check(
                os.environ.get('CHANGED_CONTENT', 'new'), extension='.txt'
            )

        def test_other(file_regression):
            file_regression.check('new2', extension='.txt')

        def test_ok(file_regression):
            file_regression.check('same', extension='.txt')

        def test_index_named(file_regression):
            file_regression.check(
                '{"a": 2}', extension='.json', basename='index-v2'
            )

        def test_plain_fail():
            assert False
        ''',
        test_bar='''
        def test_changed(file_regression):
            file_regression.check('bar-new', extension='.txt')
        ''',
    )
    foo = pytester.mkdir('test_foo')
    (foo / 'test_changed.txt').write_text('old')
    (foo / 'test_other.txt').write_text('old2')
    (foo / 'test_ok.txt').write_text('same')
    (foo / 'index-v2.json').write_text('{"a": 1}')
    bar = pytester.mkdir('test_bar')
    (bar / 'test_changed.txt').write_text('bar-old')
    return pytester.path


def collect(pytester, dest, *tests, failed=None):
    result = pytester.runpytest(f'--regression-artifacts={dest}', *tests)
    if failed is not None:
        result.assert_outcomes(failed=failed)
    return result


def regen(pytester, *sources):
    return pytester.runpytest(*[f'--regen-from={s}' for s in sources])


def read(root, rel):
    return (root / rel).read_text()


def snapshot(root):
    snap = {}
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root).as_posix()
        snap[rel] = (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else 'dir'
    return snap


def build_index(folder, entries, name='index-main.json'):
    """entries: (reference, expected bytes or None, obtained bytes)."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = []
    for ref, expected, obtained in entries:
        rel = PurePosixPath(ref)
        exp = None
        if expected is not None:
            exp = (rel.parent / 'expected' / rel.name).as_posix()
            p = folder / exp
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(expected)
        obt = (rel.parent / 'obtained' / rel.name).as_posix()
        p = folder / obt
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(obtained)
        listed.append(
            {
                'nodeid': f'synthetic::{ref}',
                'reference': ref,
                'expected': exp,
                'obtained': obt,
                'obtained_sha256': hashlib.sha256(obtained).hexdigest(),
            }
        )
    (folder / name).write_text(
        json.dumps({'version': 1, 'entries': listed}, indent=2) + '\n'
    )


def write_refs(pytester, mapping):
    for ref, content in mapping.items():
        p = pytester.path / ref
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)


def make_source(pytester, art, kind):
    """Return the --regen-from argument for the tree `art` in the given form."""
    if kind == 'dir':
        return art.relative_to(pytester.path).as_posix()
    zpath = pytester.path / f'{art.name}-{kind}.zip'
    prefix = '' if kind == 'zip-root' else art.name + '/'
    with zipfile.ZipFile(zpath, 'w') as zf:
        if kind == 'zip-folder':
            zf.write(art, art.name)
        for p in sorted(art.rglob('*')):
            arc = prefix + p.relative_to(art).as_posix()
            if p.is_dir():
                if kind == 'zip-folder':
                    zf.write(p, arc)
            else:
                zf.write(p, arc)
    return zpath.name


# --------------------------------------------------------------------------- saving


def test_successful_session_keeps_index(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    before = (pytester.path / 'artifacts' / 'index-main.json').read_bytes()
    pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_ok'
    ).assert_outcomes(passed=1)
    assert (pytester.path / 'artifacts' / 'index-main.json').read_bytes() == before


def test_kept_index_can_still_be_applied(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_ok'
    ).assert_outcomes(passed=1)
    assert regen(pytester, 'artifacts').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'


PASSING_ARGS = {
    'passing': ['test_foo.py::test_ok'],
    'plain-failure': ['test_foo.py::test_plain_fail'],
    'collect-only': ['--collect-only', 'test_foo.py'],
    'nothing-selected': ['-k', 'nomatch', 'test_foo.py'],
    'bad-node': ['test_foo.py::test_missing'],
}


@pytest.mark.parametrize('args', PASSING_ARGS.values(), ids=PASSING_ARGS.keys())
def test_session_without_failed_check_leaves_directory_untouched(
    pytester, project, args
):
    collect(pytester, 'art', 'test_foo.py::test_changed', failed=1)
    art = pytester.path / 'art'
    build_index(art / 'ci', [('refs/g.txt', b'a', b'b')], name='index-gw0.json')
    (art / 'notes.txt').write_text('keep me')
    before = snapshot(art)
    pytester.runpytest('--regression-artifacts=art', *args)
    assert snapshot(art) == before


@pytest.mark.parametrize('args', PASSING_ARGS.values(), ids=PASSING_ARGS.keys())
def test_session_without_failed_check_does_not_create_directory(
    pytester, project, args
):
    pytester.runpytest('--regression-artifacts=never/made', *args)
    assert not (pytester.path / 'never').exists()


def test_passing_session_does_not_create_nested_directory(pytester, project):
    pytester.runpytest(
        '--regression-artifacts=a/b/c', 'test_foo.py::test_ok'
    ).assert_outcomes(passed=1)
    assert not (pytester.path / 'a').exists()


def test_other_named_indexes_survive_saving_session(pytester, project):
    art = pytester.path / 'art'
    build_index(art, [('refs/g.txt', b'old', b'new')], name='index-gw0.json')
    build_index(art, [('refs/h.txt', b'old', b'new')], name='index-gw1.json')
    (art / 'notes.txt').write_text('keep me')
    before = snapshot(art)
    collect(pytester, 'art', 'test_foo.py::test_changed', failed=1)
    after = snapshot(art)
    for rel, value in before.items():
        assert after.get(rel) == value, rel
    assert (art / 'index-main.json').is_file()


def test_other_named_indexes_still_applicable(pytester, project):
    art = pytester.path / 'art'
    build_index(art, [('refs/g.txt', b'old', b'new')], name='index-gw0.json')
    write_refs(pytester, {'refs/g.txt': b'old'})
    collect(pytester, 'art', 'test_foo.py::test_changed', failed=1)
    assert regen(pytester, 'art').ret == pytest.ExitCode.OK
    assert read(project, 'refs/g.txt') == 'new'
    assert read(project, 'test_foo/test_changed.txt') == 'new'


def test_two_failing_sessions_keep_gw_index_and_apply_all(pytester, project):
    collect(pytester, 'art', 'test_foo.py::test_changed', failed=1)
    art = pytester.path / 'art'
    (art / 'index-main.json').rename(art / 'index-gw0.json')
    collect(pytester, 'art', 'test_foo.py::test_other', failed=1)
    assert (art / 'index-gw0.json').is_file()
    assert regen(pytester, 'art').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'
    assert read(project, 'test_foo/test_other.txt') == 'new2'


def test_failing_session_with_nested_destination_keeps_siblings(pytester, project):
    collect(pytester, 'all/linux/run1', 'test_foo.py::test_changed', failed=1)
    before = snapshot(pytester.path / 'all/linux/run1')
    collect(pytester, 'all/win/run2', 'test_bar.py::test_changed', failed=1)
    assert snapshot(pytester.path / 'all/linux/run1') == before


def test_index_format_unchanged(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    art = pytester.path / 'artifacts'
    index = json.loads((art / 'index-main.json').read_text())
    assert index['version'] == 1
    (entry,) = index['entries']
    assert set(entry) == {
        'nodeid',
        'reference',
        'expected',
        'obtained',
        'obtained_sha256',
    }
    assert entry['nodeid'].endswith('test_foo.py::test_changed')
    assert entry['reference'] == 'test_foo/test_changed.txt'
    assert entry['expected'] == 'test_foo/expected/test_changed.txt'
    assert entry['obtained'] == 'test_foo/obtained/test_changed.txt'
    assert read(art, entry['expected']) == 'old'
    assert read(art, entry['obtained']) == 'new'
    assert entry['obtained_sha256'] == hashlib.sha256(b'new').hexdigest()


def test_later_failing_session_still_usable(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    collect(pytester, 'artifacts', 'test_foo.py::test_other', failed=1)
    assert regen(pytester, 'artifacts').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_other.txt') == 'new2'


# --------------------------------------------------------------------------- closing line


def test_line_shown_when_session_saved(pytester, project):
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    assert SAVED in result.stdout.str()


def test_line_shown_for_same_failure_saved_again(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    assert SAVED in result.stdout.str()


def test_line_shown_when_other_indexes_exist(pytester, project):
    art = pytester.path / 'artifacts'
    build_index(art, [('refs/g.txt', b'a', b'b')], name='index-gw0.json')
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    assert SAVED in result.stdout.str()


def test_line_not_shown_for_passing_session_after_earlier_save(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    result = pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_ok'
    )
    result.assert_outcomes(passed=1)
    assert SAVED not in result.stdout.str()


def test_line_not_shown_for_plain_failure_after_earlier_save(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed', failed=1)
    result = pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_plain_fail'
    )
    result.assert_outcomes(failed=1)
    assert SAVED not in result.stdout.str()


def test_line_not_shown_with_only_foreign_indexes(pytester, project):
    art = pytester.path / 'artifacts'
    build_index(art, [('refs/g.txt', b'a', b'b')], name='index-gw0.json')
    build_index(art / 'sub', [('refs/h.txt', b'a', b'b')])
    result = pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_ok'
    )
    assert SAVED not in result.stdout.str()


def test_line_not_shown_without_option(pytester, project):
    result = pytester.runpytest('test_foo.py::test_changed')
    result.assert_outcomes(failed=1)
    assert SAVED not in result.stdout.str()
    assert not (pytester.path / 'artifacts').exists()


# --------------------------------------------------------------------------- applying: real runs


def test_regen_from_nested_directory(pytester, project):
    collect(pytester, 'artifacts/run1', 'test_foo.py::test_changed', failed=1)
    assert regen(pytester, 'artifacts').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'


@pytest.mark.parametrize('kind', KINDS)
def test_regen_from_several_nested_runs(pytester, project, kind):
    collect(pytester, 'all/linux/run1', 'test_foo.py::test_changed', failed=1)
    collect(pytester, 'all/win/run2', 'test_bar.py::test_changed', failed=1)
    source = make_source(pytester, pytester.path / 'all', kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'
    assert read(project, 'test_bar/test_changed.txt') == 'bar-new'


@pytest.mark.parametrize('kind', KINDS)
def test_regen_from_top_level_and_nested_indexes(pytester, project, kind):
    collect(pytester, 'all', 'test_foo.py::test_changed', failed=1)
    collect(pytester, 'all/sub/deep', 'test_foo.py::test_other', failed=1)
    source = make_source(pytester, pytester.path / 'all', kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'
    assert read(project, 'test_foo/test_other.txt') == 'new2'


@pytest.mark.parametrize('kind', KINDS)
def test_regen_applies_gw_style_indexes_beside_main(pytester, project, kind):
    collect(pytester, 'art', 'test_foo.py::test_changed', failed=1)
    art = pytester.path / 'art'
    (art / 'index-main.json').rename(art / 'index-gw0.json')
    collect(pytester, 'art', 'test_bar.py::test_changed', failed=1)
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'
    assert read(project, 'test_bar/test_changed.txt') == 'bar-new'


@pytest.mark.parametrize('kind', KINDS)
def test_reference_named_like_index_is_updated(pytester, project, kind):
    collect(
        pytester,
        'all/run1',
        'test_foo.py::test_index_named',
        'test_foo.py::test_changed',
        failed=2,
    )
    art = pytester.path / 'all'
    assert (art / 'run1/test_foo/expected/index-v2.json').is_file()
    assert (art / 'run1/test_foo/obtained/index-v2.json').is_file()
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/index-v2.json') == '{"a": 2}'
    assert read(project, 'test_foo/test_changed.txt') == 'new'


def test_reference_named_like_index_at_top_of_artifacts(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_index_named', failed=1)
    assert regen(pytester, 'artifacts').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/index-v2.json') == '{"a": 2}'


def test_regen_twice_is_stable(pytester, project):
    collect(pytester, 'all/run1', 'test_foo.py::test_changed', failed=1)
    assert regen(pytester, 'all').ret == pytest.ExitCode.OK
    assert regen(pytester, 'all').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'


def test_same_failure_in_two_folders_agrees(pytester, project):
    collect(pytester, 'all/a', 'test_foo.py::test_changed', failed=1)
    collect(pytester, 'all/b', 'test_foo.py::test_changed', failed=1)
    assert regen(pytester, 'all').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'


def test_disagreeing_real_runs_skip_only_that_reference(
    pytester, project, monkeypatch
):
    collect(pytester, 'all/a', 'test_foo.py::test_changed', 'test_foo.py::test_other')
    monkeypatch.setenv('CHANGED_CONTENT', 'newer')
    collect(pytester, 'all/b', 'test_foo.py::test_changed', failed=1)
    result = regen(pytester, 'all')
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    assert read(project, 'test_foo/test_changed.txt') == 'old'
    assert read(project, 'test_foo/test_other.txt') == 'new2'


def test_regen_from_two_sources(pytester, project):
    collect(pytester, 'one/x', 'test_foo.py::test_changed', failed=1)
    collect(pytester, 'two/y', 'test_bar.py::test_changed', failed=1)
    assert regen(pytester, 'one', 'two').ret == pytest.ExitCode.OK
    assert read(project, 'test_foo/test_changed.txt') == 'new'
    assert read(project, 'test_bar/test_changed.txt') == 'bar-new'


# --------------------------------------------------------------------------- applying: synthetic


@pytest.mark.parametrize('kind', KINDS)
def test_many_indexes_at_many_depths(pytester, project, kind):
    art = pytester.path / 'art'
    count = 30
    refs = {}
    for i in range(count):
        folder = art
        for level in range(i % 4):
            folder = folder / f'd{i}_{level}'
        name = 'index-main.json' if i % 2 else f'index-gw{i}.json'
        ref = f'refs/f{i}/file{i}.txt'
        refs[ref] = b'old'
        build_index(folder, [(ref, b'old', f'new{i}'.encode())], name=name)
    write_refs(pytester, refs)
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    for i in range(count):
        assert read(project, f'refs/f{i}/file{i}.txt') == f'new{i}'


@pytest.mark.parametrize('kind', KINDS)
def test_many_entries_in_one_index(pytester, project, kind):
    art = pytester.path / 'art'
    entries = [(f'refs/e{i}.txt', b'old', f'n{i}'.encode()) for i in range(100)]
    build_index(art / 'x' / 'y', entries)
    write_refs(pytester, {ref: b'old' for ref, _, _ in entries})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert all(read(project, f'refs/e{i}.txt') == f'n{i}' for i in range(100))


@pytest.mark.parametrize('kind', KINDS)
def test_files_are_relative_to_their_index(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(art / 'a', [('refs/f.txt', b'old', b'new')])
    build_index(art / 'b' / 'c', [('refs/g.txt', b'old', b'newg')])
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'refs/f.txt') == 'new'
    assert read(project, 'refs/g.txt') == 'newg'


@pytest.mark.parametrize('kind', KINDS)
def test_unrelated_files_are_ignored(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(art / 'run', [('refs/f.txt', b'old', b'new')])
    (art / 'index.json').write_text('garbage')
    (art / 'notes.txt').write_text('garbage')
    (art / 'other-index-main.json').write_text('garbage')
    (art / 'index-main.json.tmp').write_text('garbage')
    (art / 'run' / 'readme.md').write_text('garbage')
    (art / 'sub').mkdir()
    (art / 'sub' / 'data.json').write_text('{"nope": 1}')
    write_refs(pytester, {'refs/f.txt': b'old'})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'refs/f.txt') == 'new'


@pytest.mark.parametrize('kind', KINDS)
def test_synthetic_reference_named_like_index(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(
        art / 'run1',
        [
            ('refs/index-v2.json', b'{"a":1}', b'{"a":2}'),
            ('index-top.json', b'1', b'2'),
            ('refs/plain.txt', b'o', b'n'),
        ],
    )
    write_refs(
        pytester,
        {
            'refs/index-v2.json': b'{"a":1}',
            'index-top.json': b'1',
            'refs/plain.txt': b'o',
        },
    )
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'refs/index-v2.json') == '{"a":2}'
    assert read(project, 'index-top.json') == '2'
    assert read(project, 'refs/plain.txt') == 'n'


@pytest.mark.parametrize('kind', KINDS)
def test_missing_reference_is_created(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(art / 'run', [('newdir/sub/created.txt', None, b'fresh')])
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'newdir/sub/created.txt') == 'fresh'


@pytest.mark.parametrize('kind', KINDS)
def test_reference_changed_locally_is_skipped(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(art / 'a', [('refs/f.txt', b'old', b'new')])
    build_index(art / 'b', [('refs/g.txt', b'old', b'newg')])
    write_refs(pytester, {'refs/f.txt': b'edited', 'refs/g.txt': b'old'})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.TESTS_FAILED
    assert read(project, 'refs/f.txt') == 'edited'
    assert read(project, 'refs/g.txt') == 'newg'


@pytest.mark.parametrize('kind', KINDS)
def test_disagreeing_indexes_skip_reference_and_update_others(
    pytester, project, kind
):
    art = pytester.path / 'art'
    build_index(art / 'a', [('refs/f.txt', b'old', b'A')])
    build_index(
        art / 'b' / 'deep',
        [('refs/f.txt', b'old', b'B'), ('refs/g.txt', b'old', b'G')],
    )
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    source = make_source(pytester, art, kind)
    result = regen(pytester, source)
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    assert read(project, 'refs/f.txt') == 'old'
    assert read(project, 'refs/g.txt') == 'G'


@pytest.mark.parametrize('kind', KINDS)
def test_agreeing_indexes_apply_once(pytester, project, kind):
    art = pytester.path / 'art'
    build_index(art / 'a', [('refs/f.txt', b'old', b'same')])
    build_index(art / 'b', [('refs/f.txt', b'old', b'same')], name='index-gw3.json')
    write_refs(pytester, {'refs/f.txt': b'old'})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'refs/f.txt') == 'same'


def test_checksum_mismatch_skips_reference(pytester, project):
    art = pytester.path / 'art'
    build_index(art / 'a', [('refs/f.txt', b'old', b'new')])
    build_index(art / 'b', [('refs/g.txt', b'old', b'newg')])
    index = art / 'a' / 'index-main.json'
    data = json.loads(index.read_text())
    data['entries'][0]['obtained_sha256'] = '0' * 64
    index.write_text(json.dumps(data))
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    assert regen(pytester, 'art').ret == pytest.ExitCode.TESTS_FAILED
    assert read(project, 'refs/f.txt') == 'old'
    assert read(project, 'refs/g.txt') == 'newg'


# --------------------------------------------------------------------------- safeguards


@pytest.mark.parametrize('kind', KINDS)
def test_no_index_is_usage_error(pytester, project, kind):
    art = pytester.path / 'art'
    (art / 'sub').mkdir(parents=True)
    (art / 'readme.txt').write_text('hello')
    (art / 'index.json').write_text('{}')
    (art / 'sub' / 'data.json').write_text('{}')
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.USAGE_ERROR


@pytest.mark.parametrize('kind', KINDS)
def test_reference_copies_alone_are_not_indexes(pytester, project, kind):
    art = pytester.path / 'art'
    for folder in ('expected', 'obtained', 'run/test_foo/expected', 'run/x/obtained'):
        (art / folder).mkdir(parents=True)
        (art / folder / 'index-v2.json').write_text('{"a": 1}')
    source = make_source(pytester, art, kind)
    before = read(project, 'test_foo/index-v2.json')
    assert regen(pytester, source).ret == pytest.ExitCode.USAGE_ERROR
    assert read(project, 'test_foo/index-v2.json') == before


def test_missing_source_is_usage_error(pytester, project):
    assert regen(pytester, 'does-not-exist').ret == pytest.ExitCode.USAGE_ERROR


def test_source_not_zip_is_usage_error(pytester, project):
    (pytester.path / 'file.txt').write_text('plain')
    assert regen(pytester, 'file.txt').ret == pytest.ExitCode.USAGE_ERROR


def _break_index(index: Path, how: str):
    if how == 'not-json':
        index.write_text('not json at all')
    elif how == 'no-entries':
        index.write_text(json.dumps({'version': 1}))
    elif how == 'missing-file':
        data = json.loads(index.read_text())
        data['entries'][0]['obtained'] = 'nowhere/obtained/ghost.txt'
        index.write_text(json.dumps(data))
    elif how == 'bad-entry':
        index.write_text(json.dumps({'version': 1, 'entries': [{'reference': 'x'}]}))
    else:  # pragma: no cover
        raise AssertionError(how)


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('how', ['not-json', 'no-entries', 'missing-file', 'bad-entry'])
@pytest.mark.parametrize('where', ['top', 'deep'])
def test_any_invalid_index_is_usage_error(pytester, project, kind, how, where):
    art = pytester.path / 'art'
    build_index(art / 'ok', [('refs/f.txt', b'old', b'new')])
    bad_folder = art / 'bad' / 'deeper' if where == 'deep' else art
    build_index(bad_folder, [('refs/g.txt', b'old', b'newg')], name='index-gw0.json')
    _break_index(bad_folder / 'index-gw0.json', how)
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    source = make_source(pytester, art, kind)
    assert regen(pytester, source).ret == pytest.ExitCode.USAGE_ERROR
    assert read(project, 'refs/f.txt') == 'old'
    assert read(project, 'refs/g.txt') == 'old'


@pytest.mark.parametrize('field', ['obtained', 'expected'])
@pytest.mark.parametrize('style', ['relative', 'absolute'])
@pytest.mark.parametrize('where', ['top', 'deep'])
def test_index_listing_file_outside_source_is_usage_error(
    pytester, project, field, style, where
):
    art = pytester.path / 'sub' / 'art'
    build_index(art / 'ok', [('refs/f.txt', b'old', b'new')])
    folder = art / 'bad' / 'deeper' if where == 'deep' else art
    build_index(folder, [('refs/g.txt', b'old', b'newg')], name='index-gw0.json')
    outside = pytester.path / 'outside.txt'
    outside.write_bytes(b'newg' if field == 'obtained' else b'old')
    if style == 'absolute':
        target = str(outside)
    else:
        ups = len(folder.relative_to(pytester.path).parts)
        target = '../' * ups + 'outside.txt'
    index = folder / 'index-gw0.json'
    data = json.loads(index.read_text())
    data['entries'][0][field] = target
    index.write_text(json.dumps(data))
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    assert regen(pytester, 'sub/art').ret == pytest.ExitCode.USAGE_ERROR
    assert read(project, 'refs/f.txt') == 'old'
    assert read(project, 'refs/g.txt') == 'old'


def test_zip_without_any_index_even_with_nested_folders(pytester, project):
    zpath = pytester.path / 'bad.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        zf.writestr('a/readme.txt', 'x')
        zf.writestr('b/c/data.json', '{}')
        zf.writestr('a/expected/index-v2.json', '{}')
    assert regen(pytester, 'bad.zip').ret == pytest.ExitCode.USAGE_ERROR


def test_zip_with_mixed_root_and_nested_indexes(pytester, project):
    art = pytester.path / 'art'
    build_index(art, [('refs/f.txt', b'old', b'new')])
    build_index(art / 'n1' / 'n2', [('refs/g.txt', b'old', b'newg')])
    build_index(art / 'other', [('refs/h.txt', None, b'newh')], name='index-gw2.json')
    write_refs(pytester, {'refs/f.txt': b'old', 'refs/g.txt': b'old'})
    source = make_source(pytester, art, 'zip-root')
    assert regen(pytester, source).ret == pytest.ExitCode.OK
    assert read(project, 'refs/f.txt') == 'new'
    assert read(project, 'refs/g.txt') == 'newg'
    assert read(project, 'refs/h.txt') == 'newh'
