import pytest

pytest_plugins = ['pytester']


@pytest.fixture
def project(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(
        test_foo='''
        def test_changed(file_regression):
            file_regression.check('new', extension='.txt')

        def test_ok(file_regression):
            file_regression.check('same', extension='.txt')
        '''
    )
    references = pytester.mkdir('test_foo')
    (references / 'test_changed.txt').write_text('old')
    (references / 'test_ok.txt').write_text('same')
    return references


def test_successful_session_keeps_index(pytester, project):
    args = '--regression-artifacts=artifacts'
    pytester.runpytest(args, 'test_foo.py::test_changed').assert_outcomes(failed=1)
    pytester.runpytest(args, 'test_foo.py::test_ok').assert_outcomes(passed=1)
    assert (pytester.path / 'artifacts' / 'index-main.json').is_file()


def test_regen_from_nested_directory(pytester, project):
    pytester.runpytest(
        '--regression-artifacts=artifacts/run1', 'test_foo.py::test_changed'
    ).assert_outcomes(failed=1)
    result = pytester.runpytest('--regen-from=artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert (project / 'test_changed.txt').read_text() == 'new'
