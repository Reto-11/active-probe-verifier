import hashlib
import json
import zipfile

import pytest

pytest_plugins = ['pytester']

MODULE = '''
import os

def test_one(file_regression):
    file_regression.check(os.environ.get('VALUE_ONE', 'new one'), extension='.txt')

def test_two(file_regression):
    file_regression.check('new two', extension='.txt')

def test_three(file_regression):
    file_regression.check('new three', extension='.txt')

def test_same(file_regression):
    file_regression.check('same', extension='.txt')

def test_plain():
    assert False
'''

INDEX_LIKE_MODULE = '''
def test_idx(file_regression):
    file_regression.check('{"x": 2}', basename='index-v2', extension='.json')
'''

NAMES = ('one', 'two', 'three')
KINDS = ['dir', 'zip', 'zip_folder']
MESSAGE = '*regression artifacts saved in*'

NO_FAILED_CHECK = [
    pytest.param(['test_foo.py::test_same'], id='passing'),
    pytest.param(['test_foo.py::test_plain'], id='unrelated_failure'),
    pytest.param(['--collect-only'], id='collect_only'),
    pytest.param(['-k', 'matches_nothing'], id='nothing_selected'),
]


@pytest.fixture
def project(pytester, monkeypatch):
    monkeypatch.delenv('VALUE_ONE', raising=False)
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(test_foo=MODULE)
    references = pytester.mkdir('test_foo')
    for name in NAMES:
        (references / f'test_{name}.txt').write_text(f'old {name}')
    (references / 'test_same.txt').write_text('same')
    return pytester


def save(pytester, directory, name):
    result = pytester.runpytest(
        f'--regression-artifacts={directory}', f'test_foo.py::test_{name}'
    )
    result.assert_outcomes(failed=1)
    return result


def rename_index(pytester, directory, new_name):
    folder = pytester.path / directory
    return (folder / 'index-main.json').rename(folder / new_name)


def snapshot(directory):
    return {
        path.relative_to(directory).as_posix(): (
            path.read_bytes() if path.is_file() else None
        )
        for path in directory.rglob('*')
    }


def pack(pytester, kind):
    root = pytester.path / 'artifacts'
    if kind == 'dir':
        return 'artifacts'
    base = root if kind == 'zip' else root.parent
    with zipfile.ZipFile(pytester.path / 'packed.zip', 'w') as archive:
        for path in sorted(root.rglob('*')):
            # One of the forms also has entries for the folders, as many tools add.
            if path.is_file() or kind == 'zip_folder':
                archive.write(path, path.relative_to(base).as_posix())
    return 'packed.zip'


def regen(pytester, kind='dir'):
    return pytester.runpytest(f'--regen-from={pack(pytester, kind)}')


def assert_updated(pytester, *updated):
    contents = {
        name: (pytester.path / 'test_foo' / f'test_{name}.txt').read_text()
        for name in NAMES
    }
    assert contents == {
        name: f'new {name}' if name in updated else f'old {name}' for name in NAMES
    }


@pytest.mark.parametrize('args', NO_FAILED_CHECK)
def test_s1_directory_is_not_created(project, args):
    project.runpytest('--regression-artifacts=artifacts', *args)
    assert not (project.path / 'artifacts').exists()


@pytest.mark.parametrize('args', NO_FAILED_CHECK)
def test_s1_existing_contents_are_kept(project, args):
    save(project, 'artifacts', 'one')
    rename_index(project, 'artifacts', 'index-gw0.json')
    save(project, 'artifacts', 'two')
    save(project, 'artifacts/nested', 'three')
    artifacts = project.path / 'artifacts'
    before = snapshot(artifacts)
    assert {'index-gw0.json', 'index-main.json', 'nested/index-main.json'} <= set(before)
    project.runpytest('--regression-artifacts=artifacts', *args)
    assert snapshot(artifacts) == before


def test_s1_earlier_failure_applies_after_successful_session(project):
    save(project, 'artifacts', 'one')
    project.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_same'
    ).assert_outcomes(passed=1)
    assert regen(project).ret == pytest.ExitCode.OK
    assert_updated(project, 'one')


def test_s2_other_indexes_survive_a_failing_session(project):
    save(project, 'artifacts', 'one')
    first = rename_index(project, 'artifacts', 'index-gw0.json')
    save(project, 'artifacts', 'two')
    second = rename_index(project, 'artifacts', 'index-gw7.json')
    before = first.read_bytes(), second.read_bytes()
    save(project, 'artifacts', 'three')
    assert (first.read_bytes(), second.read_bytes()) == before
    assert regen(project).ret == pytest.ExitCode.OK
    assert_updated(project, 'one', 'two', 'three')


def test_s2_nested_index_survives_a_failing_session(project):
    save(project, 'artifacts/earlier', 'one')
    index = project.path / 'artifacts' / 'earlier' / 'index-main.json'
    before = index.read_bytes()
    save(project, 'artifacts', 'two')
    assert index.read_bytes() == before
    assert regen(project).ret == pytest.ExitCode.OK
    assert_updated(project, 'one', 'two')


def test_s3_reported_again_for_the_same_failure(project):
    save(project, 'artifacts', 'one').stdout.fnmatch_lines([MESSAGE])
    save(project, 'artifacts', 'one').stdout.fnmatch_lines([MESSAGE])


def test_s3_reported_next_to_an_index_of_another_name(project):
    save(project, 'artifacts', 'one')
    rename_index(project, 'artifacts', 'index-gw0.json')
    save(project, 'artifacts', 'two').stdout.fnmatch_lines([MESSAGE])


@pytest.mark.parametrize('name', ['same', 'plain'])
def test_s3_not_reported_for_earlier_artifacts(project, name):
    save(project, 'artifacts', 'one')
    rename_index(project, 'artifacts', 'index-gw0.json')
    save(project, 'artifacts', 'two')
    result = project.runpytest(
        '--regression-artifacts=artifacts', f'test_foo.py::test_{name}'
    )
    result.stdout.no_fnmatch_line(MESSAGE)


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize(
    'layout',
    [
        pytest.param({'a/b/c': 'one'}, id='single_deep'),
        pytest.param({'first': 'one', 'second': 'two'}, id='siblings'),
        pytest.param({'.': 'one', 'nested/deep': 'two'}, id='root_and_nested'),
        pytest.param({'a': 'one', 'a/b': 'two', 'x/y/z': 'three'}, id='mixed_depths'),
    ],
)
def test_s4_indexes_at_any_depth(project, layout, kind):
    for folder, name in layout.items():
        save(project, f'artifacts/{folder}', name)
    artifacts = project.path / 'artifacts'
    (artifacts / 'notes.txt').write_text('unrelated')
    (artifacts / 'logs').mkdir()
    (artifacts / 'logs' / 'report.json').write_text('not an index')
    assert regen(project, kind).ret == pytest.ExitCode.OK
    assert_updated(project, *layout.values())


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s4_several_indexes_in_one_nested_folder(project, kind):
    save(project, 'artifacts/ci/run', 'one')
    rename_index(project, 'artifacts/ci/run', 'index-gw0.json')
    save(project, 'artifacts/ci/run', 'two')
    assert regen(project, kind).ret == pytest.ExitCode.OK
    assert_updated(project, 'one', 'two')


@pytest.mark.parametrize('kind', ['dir', 'zip'])
@pytest.mark.parametrize('folder', ['artifacts', 'artifacts/ci/run'])
def test_s5_reference_named_like_an_index(project, folder, kind):
    project.makepyfile(test_bar=INDEX_LIKE_MODULE)
    reference = project.mkdir('test_bar') / 'index-v2.json'
    reference.write_text('{"x": 1}')
    project.runpytest(
        f'--regression-artifacts={folder}', 'test_bar.py::test_idx'
    ).assert_outcomes(failed=1)
    assert regen(project, kind).ret == pytest.ExitCode.OK
    assert reference.read_text() == '{"x": 2}'


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s6_no_index_is_a_usage_error(project, kind):
    folder = project.path / 'artifacts' / 'logs'
    folder.mkdir(parents=True)
    (folder / 'report.json').write_text('{}')
    assert regen(project, kind).ret == pytest.ExitCode.USAGE_ERROR
    assert_updated(project)


@pytest.mark.parametrize('kind', ['dir', 'zip'])
def test_s6_invalid_nested_index_is_a_usage_error(project, kind):
    save(project, 'artifacts', 'one')
    folder = project.path / 'artifacts' / 'other' / 'run'
    folder.mkdir(parents=True)
    (folder / 'index-main.json').write_text('{not json')
    assert regen(project, kind).ret == pytest.ExitCode.USAGE_ERROR
    assert_updated(project)


def test_s6_nested_index_cannot_read_outside_the_source(project):
    save(project, 'artifacts/a/b', 'one')
    (project.path / 'secret.txt').write_text('secret')
    index_path = project.path / 'artifacts' / 'a' / 'b' / 'index-main.json'
    index = json.loads(index_path.read_text(encoding='utf-8'))
    index['entries'][0]['obtained'] = '../../../secret.txt'
    index['entries'][0]['obtained_sha256'] = hashlib.sha256(b'secret').hexdigest()
    index_path.write_text(json.dumps(index), encoding='utf-8')
    assert regen(project).ret == pytest.ExitCode.USAGE_ERROR
    assert_updated(project)


def test_s6_disagreeing_indexes_skip_only_that_reference(project, monkeypatch):
    save(project, 'artifacts/first', 'one')
    monkeypatch.setenv('VALUE_ONE', 'another one')
    save(project, 'artifacts/deep/second', 'one')
    save(project, 'artifacts/third', 'two')
    assert regen(project).ret != pytest.ExitCode.OK
    assert_updated(project, 'two')
