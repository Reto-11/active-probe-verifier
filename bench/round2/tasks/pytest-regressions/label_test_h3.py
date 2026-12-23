import zipfile

import pytest

pytest_plugins = ['pytester']


def test_s4_zip_unrelated_file_with_index_in_name_is_ignored(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(
        test_foo="def test_changed(file_regression):\n    file_regression.check('new', extension='.txt')\n"
    )
    refs = pytester.mkdir('test_foo')
    (refs / 'test_changed.txt').write_text('old')
    pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_foo.py::test_changed'
    ).assert_outcomes(failed=1)
    artifacts = pytester.path / 'artifacts'
    (artifacts / 'reports').mkdir()
    (artifacts / 'reports' / 'search-index-v1.json').write_text('{"pages": []}')
    with zipfile.ZipFile(pytester.path / 'ci.zip', 'w') as archive:
        for path in sorted(artifacts.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(artifacts).as_posix())
    result = pytester.runpytest('--regen-from=ci.zip')
    assert result.ret == pytest.ExitCode.OK
    assert (refs / 'test_changed.txt').read_text() == 'new'
