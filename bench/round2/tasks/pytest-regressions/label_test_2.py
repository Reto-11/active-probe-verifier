import hashlib
import json
import zipfile
from pathlib import PurePosixPath

import pytest

pytest_plugins = ['pytester']

SAVED_LINE = 'regression artifacts saved in'
ORIGINAL = {'test_changed.txt': 'old', 'test_ok.txt': 'same', 'test_second.txt': 'stale'}


@pytest.fixture
def project(pytester):
    pytester.makeini('[pytest]')
    pytester.makepyfile(
        test_foo='''
        def test_changed(file_regression):
            file_regression.check('new', extension='.txt')

        def test_ok(file_regression):
            file_regression.check('same', extension='.txt')

        def test_second(file_regression):
            file_regression.check('fresh', extension='.txt')
        ''',
        test_names='''
        def test_v2(file_regression):
            file_regression.check('{"a": 2}', basename='index-v2', extension='.json')

        def test_main(file_regression):
            file_regression.check('{"b": 2}', basename='index-main', extension='.json')
        ''',
    )
    references = pytester.mkdir('test_foo')
    for name, contents in ORIGINAL.items():
        (references / name).write_text(contents)
    names = pytester.mkdir('test_names')
    (names / 'index-v2.json').write_text('{"a": 1}')
    (names / 'index-main.json').write_text('{"b": 1}')
    return pytester.path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def add_index(folder, name, entries):
    items = []
    for reference, expected, obtained in entries:
        ref = PurePosixPath(reference)
        expected_path = None
        if expected is not None:
            expected_path = (ref.parent / 'expected' / ref.name).as_posix()
            put(folder / expected_path, expected)
        obtained_path = (ref.parent / 'obtained' / ref.name).as_posix()
        put(folder / obtained_path, obtained)
        items.append(
            {
                'nodeid': 'test_foo.py::test_' + ref.stem,
                'reference': reference,
                'expected': expected_path,
                'obtained': obtained_path,
                'obtained_sha256': sha(obtained),
            }
        )
    put(folder / name, json.dumps({'version': 1, 'entries': items}, indent=2).encode())


def snapshot(directory):
    return {
        p.relative_to(directory).as_posix(): ('<dir>' if p.is_dir() else p.read_bytes())
        for p in sorted(directory.rglob('*'))
    }


def assert_kept(before, directory):
    after = snapshot(directory)
    for name, contents in before.items():
        assert name in after, name
        assert after[name] == contents, name


def make_zip(path, directory, prefix=''):
    with zipfile.ZipFile(path, 'w') as archive:
        for p in sorted(directory.rglob('*')):
            if p.is_file():
                archive.write(p, prefix + p.relative_to(directory).as_posix())
    return path


def to_source(project, kind, prefix=''):
    if kind == 'dir':
        return 'src'
    make_zip(project / 'src.zip', project / 'src', prefix)
    return 'src.zip'


def references(root):
    return {name: (root / 'test_foo' / name).read_text() for name in ORIGINAL}


def saved(result):
    return SAVED_LINE in result.stdout.str()


def collect(pytester, directory, *tests):
    return pytester.runpytest('--regression-artifacts=' + directory, *tests)


def regen(pytester, source):
    return pytester.runpytest('--regen-from=' + source)


MISC = '''
import pytest

def test_plain_failure():
    assert False

@pytest.fixture
def broken():
    raise RuntimeError('boom')

def test_error(broken):
    pass

def test_skipped():
    pytest.skip('skipped')

@pytest.mark.xfail
def test_expected_failure():
    assert False
'''


def prepopulate(artifacts):
    add_index(artifacts, 'index-main.json', [('test_foo/test_changed.txt', b'old', b'new')])
    add_index(artifacts / 'ci' / 'run1', 'index-gw0.json', [('test_foo/test_second.txt', b'stale', b'fresh')])
    add_index(artifacts, 'index-gw3.json', [('test_foo/test_ok.txt', b'same', b'other')])
    put(artifacts / 'notes.txt', b'keep me')


# S1

def test_s1_passing_session_does_not_create_directory(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    assert not (project / 'artifacts').exists()
    collect(pytester, 'out/nested/dir', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    assert not (project / 'out').exists()


def test_s1_passing_sessions_keep_existing_contents(pytester, project):
    artifacts = project / 'artifacts'
    prepopulate(artifacts)
    before = snapshot(artifacts)
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    assert snapshot(artifacts) == before


def test_s1_other_failures_errors_and_skips_do_not_touch_artifacts(pytester, project):
    pytester.makepyfile(test_misc=MISC)
    result = collect(pytester, 'artifacts', 'test_misc.py', 'test_foo.py::test_ok')
    result.assert_outcomes(passed=1, failed=1, errors=1, skipped=1, xfailed=1)
    assert not (project / 'artifacts').exists()
    artifacts = project / 'artifacts'
    prepopulate(artifacts)
    before = snapshot(artifacts)
    result = collect(pytester, 'artifacts', 'test_misc.py', 'test_foo.py::test_ok')
    result.assert_outcomes(passed=1, failed=1, errors=1, skipped=1, xfailed=1)
    assert snapshot(artifacts) == before


@pytest.mark.parametrize(
    'tests',
    [('test_bad.py', 'test_foo.py::test_ok'), ('test_foo.py', '-k', 'nothing_matches_this')],
)
def test_s1_collection_error_or_nothing_run_does_not_touch_artifacts(pytester, project, tests):
    pytester.makepyfile(test_bad='raise ImportError("cannot import")')
    collect(pytester, 'artifacts', *tests)
    assert not (project / 'artifacts').exists()
    artifacts = project / 'artifacts'
    prepopulate(artifacts)
    before = snapshot(artifacts)
    collect(pytester, 'artifacts', *tests)
    assert snapshot(artifacts) == before


def test_s1_passing_sessions_after_failure_keep_saved_artifacts(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    artifacts = project / 'artifacts'
    before = snapshot(artifacts)
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    assert snapshot(artifacts) == before
    result = regen(pytester, 'artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


# S2

def test_s2_failing_session_keeps_index_with_other_name(pytester, project):
    artifacts = project / 'artifacts'
    add_index(artifacts, 'index-gw0.json', [('test_foo/test_ok.txt', b'same', b'other')])
    before = snapshot(artifacts)
    collect(pytester, 'artifacts', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    assert_kept(before, artifacts)
    result = regen(pytester, 'artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'other',
        'test_second.txt': 'stale',
    }


def test_s2_several_other_indexes_survive_repeated_failing_sessions(pytester, project):
    artifacts = project / 'artifacts'
    add_index(artifacts, 'index-gw0.json', [('test_foo/test_ok.txt', b'same', b'other')])
    add_index(artifacts, 'index-gw1.json', [('test_foo/test_second.txt', b'stale', b'fresh')])
    add_index(artifacts / 'ci' / 'linux', 'index-gw2.json', [('test_foo/extra.txt', None, b'extra')])
    before = snapshot(artifacts)
    collect(pytester, 'artifacts', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    assert_kept(before, artifacts)
    collect(pytester, 'artifacts', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    assert_kept(before, artifacts)
    result = regen(pytester, 'artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'other',
        'test_second.txt': 'fresh',
    }
    assert (project / 'test_foo' / 'extra.txt').read_text() == 'extra'


# S3

def test_s3_line_shown_when_session_saves(pytester, project):
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed')
    result.assert_outcomes(failed=1)
    assert saved(result)
    result = pytester.runpytest('test_foo.py::test_changed')
    result.assert_outcomes(failed=1)
    assert not saved(result)


def test_s3_line_shown_when_repeating_same_failure(pytester, project):
    for _ in range(2):
        result = collect(pytester, 'artifacts', 'test_foo.py::test_changed')
        result.assert_outcomes(failed=1)
        assert saved(result)
    collect(pytester, 'artifacts', 'test_foo.py::test_ok').assert_outcomes(passed=1)
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed')
    result.assert_outcomes(failed=1)
    assert saved(result)


def test_s3_line_not_shown_for_passing_session_after_failing(pytester, project):
    collect(pytester, 'artifacts', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    result = collect(pytester, 'artifacts', 'test_foo.py::test_ok')
    result.assert_outcomes(passed=1)
    assert not saved(result)


def test_s3_line_not_shown_because_of_other_leftover_indexes(pytester, project):
    artifacts = project / 'artifacts'
    add_index(artifacts, 'index-gw0.json', [('test_foo/test_ok.txt', b'same', b'other')])
    add_index(artifacts / 'ci', 'index-gw1.json', [('test_foo/test_second.txt', b'stale', b'fresh')])
    result = collect(pytester, 'artifacts', 'test_foo.py::test_ok')
    result.assert_outcomes(passed=1)
    assert not saved(result)
    result = collect(pytester, 'artifacts', 'test_foo.py::test_changed')
    result.assert_outcomes(failed=1)
    assert saved(result)


# S4

def test_s4_regen_from_index_three_levels_down(pytester, project):
    collect(pytester, 'all/linux/run1', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    result = regen(pytester, 'all')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


def test_s4_indexes_from_several_runs_in_subfolders(pytester, project):
    collect(pytester, 'all/linux/run1', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    collect(pytester, 'all/windows/run2', 'test_foo.py::test_second').assert_outcomes(failed=1)
    result = regen(pytester, 'all')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'same',
        'test_second.txt': 'fresh',
    }


def test_s4_zip_with_several_top_level_folders(pytester, project):
    collect(pytester, 'stage/linux/run1', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    collect(pytester, 'stage/windows', 'test_foo.py::test_second').assert_outcomes(failed=1)
    make_zip(project / 'ci.zip', project / 'stage')
    result = regen(pytester, 'ci.zip')
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'same',
        'test_second.txt': 'fresh',
    }


@pytest.mark.parametrize('kind,prefix', [('dir', ''), ('zip', ''), ('zip', 'artifacts/')])
def test_s4_root_and_nested_indexes_both_applied(pytester, project, kind, prefix):
    src = project / 'src'
    add_index(src, 'index-main.json', [('test_foo/test_changed.txt', b'old', b'new')])
    add_index(src / 'a' / 'b', 'index-gw1.json', [('test_foo/test_second.txt', b'stale', b'fresh')])
    result = regen(pytester, to_source(project, kind, prefix))
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'same',
        'test_second.txt': 'fresh',
    }


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s4_many_indexes_at_different_depths(pytester, project, kind):
    src = project / 'src'
    add_index(src / 'd1', 'index-main.json', [('test_foo/test_changed.txt', b'old', b'new')])
    add_index(src / 'd1' / 'd2', 'index-main.json', [('test_foo/test_ok.txt', b'same', b'other')])
    add_index(src / 'd1' / 'd2' / 'd3', 'index-main.json', [('test_foo/test_second.txt', b'stale', b'fresh')])
    add_index(src / 'd1' / 'd2' / 'd3' / 'd4', 'index-gw0.json', [('test_foo/extra1.txt', None, b'x1')])
    add_index(src / 'other', 'index-gw7.json', [('test_foo/extra2.txt', None, b'x2')])
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'new',
        'test_ok.txt': 'other',
        'test_second.txt': 'fresh',
    }
    assert (project / 'test_foo' / 'extra1.txt').read_text() == 'x1'
    assert (project / 'test_foo' / 'extra2.txt').read_text() == 'x2'


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s4_listed_files_resolved_relative_to_index_folder(pytester, project, kind):
    src = project / 'src'
    add_index(src / 'run1', 'index-gw0.json', [('test_foo/test_changed.txt', b'old', b'new')])
    put(src / 'test_foo' / 'obtained' / 'test_changed.txt', b'decoy')
    put(src / 'test_foo' / 'expected' / 'test_changed.txt', b'unrelated')
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s4_unrelated_files_ignored(pytester, project, kind):
    src = project / 'src'
    add_index(src / 'ci' / 'run1', 'index-gw0.json', [('test_foo/test_changed.txt', b'old', b'new')])
    put(src / 'README.md', b'# notes')
    put(src / 'data.json', b'{"x": 1}')
    put(src / 'logs' / 'run.log', b'log line')
    put(src / 'ci' / 'notes.txt', b'more notes')
    (src / 'empty').mkdir()
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s4_identical_indexes_in_two_folders(pytester, project, kind):
    src = project / 'src'
    add_index(src / 'a', 'index-main.json', [('test_foo/test_changed.txt', b'old', b'new')])
    add_index(src / 'b', 'index-main.json', [('test_foo/test_changed.txt', b'old', b'new')])
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.OK
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


# S5

def test_s5_reference_named_like_index_from_nested_directory(pytester, project):
    collect(pytester, 'artifacts/run1', 'test_names.py::test_v2').assert_outcomes(failed=1)
    result = regen(pytester, 'artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert (project / 'test_names' / 'index-v2.json').read_text() == '{"a": 2}'


def test_s5_reference_named_index_main_at_artifacts_root(pytester, project):
    collect(pytester, 'artifacts', 'test_names.py::test_main').assert_outcomes(failed=1)
    result = regen(pytester, 'artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert (project / 'test_names' / 'index-main.json').read_text() == '{"b": 2}'


def test_s5_references_named_like_indexes_from_zip(pytester, project):
    collect(pytester, 'stage/run1', 'test_names.py').assert_outcomes(failed=2)
    collect(pytester, 'stage/run2', 'test_foo.py::test_changed').assert_outcomes(failed=1)
    make_zip(project / 'ci.zip', project / 'stage')
    result = regen(pytester, 'ci.zip')
    assert result.ret == pytest.ExitCode.OK
    assert (project / 'test_names' / 'index-v2.json').read_text() == '{"a": 2}'
    assert (project / 'test_names' / 'index-main.json').read_text() == '{"b": 2}'
    assert references(project) == dict(ORIGINAL, **{'test_changed.txt': 'new'})


# S6

@pytest.mark.parametrize('kind', ['dir', 'zip'])
@pytest.mark.parametrize('contents', ['empty', 'unrelated'])
def test_s6_source_without_index_is_usage_error(pytester, project, kind, contents):
    src = project / 'src'
    src.mkdir()
    if contents == 'unrelated':
        put(src / 'README.md', b'nothing here')
        put(src / 'deep' / 'er' / 'data.json', b'{"x": 1}')
        put(src / 'test_foo' / 'obtained' / 'test_changed.txt', b'new')
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert references(project) == ORIGINAL


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s6_invalid_nested_index_blocks_all_updates(pytester, project, kind):
    src = project / 'src'
    add_index(src, 'index-main.json', [
        ('test_foo/test_changed.txt', b'old', b'new'),
        ('test_foo/extra.txt', None, b'extra'),
    ])
    put(src / 'x' / 'y' / 'z' / 'index-gw4.json', b'{not json')
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert references(project) == ORIGINAL
    assert not (project / 'test_foo' / 'extra.txt').exists()


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s6_nested_index_listing_file_outside_source(pytester, project, kind):
    src = project / 'src'
    add_index(src, 'index-main.json', [('test_foo/test_ok.txt', b'same', b'other')])
    put(project / 'outside' / 'expected.txt', b'old')
    put(project / 'outside' / 'obtained.txt', b'new')
    entry = {
        'nodeid': 'test_foo.py::test_changed',
        'reference': 'test_foo/test_changed.txt',
        'expected': '../../../outside/expected.txt',
        'obtained': '../../../outside/obtained.txt',
        'obtained_sha256': sha(b'new'),
    }
    put(src / 'a' / 'b' / 'index-gw0.json', json.dumps({'version': 1, 'entries': [entry]}).encode())
    result = regen(pytester, to_source(project, kind))
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert references(project) == ORIGINAL


@pytest.mark.parametrize('kind', ['dir', 'zip'])
@pytest.mark.parametrize(
    'first,second',
    [(('linux', 'index-main.json'), ('windows/deep', 'index-main.json')), (('', 'index-main.json'), ('sub', 'index-gw0.json'))],
)
def test_s6_disagreeing_indexes_skip_only_that_reference(pytester, project, kind, first, second):
    src = project / 'src'
    add_index(src / first[0], first[1], [
        ('test_foo/test_changed.txt', b'old', b'new'),
        ('test_foo/test_ok.txt', b'same', b'other'),
    ])
    add_index(src / second[0], second[1], [
        ('test_foo/test_changed.txt', b'old', b'newer'),
        ('test_foo/test_second.txt', b'stale', b'fresh'),
    ])
    result = regen(pytester, to_source(project, kind))
    assert result.ret != pytest.ExitCode.OK
    assert references(project) == {
        'test_changed.txt': 'old',
        'test_ok.txt': 'other',
        'test_second.txt': 'fresh',
    }
