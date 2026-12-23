import pytest

pytest_plugins = ['pytester']


def test_s3_no_closing_line_when_old_artifacts_are_cleaned(pytester):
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

    args = '--regression-artifacts=artifacts'
    first = pytester.runpytest(args, 'test_foo.py::test_changed')
    first.assert_outcomes(failed=1)
    assert 'regression artifacts saved in' in first.stdout.str()

    # The project cleans up what earlier sessions left when a session starts.
    pytester.makeconftest(
        '''
        import pathlib
        import shutil

        def pytest_sessionstart(session):
            shutil.rmtree(
                pathlib.Path(__file__).parent / 'artifacts', ignore_errors=True
            )
        '''
    )
    second = pytester.runpytest(args, 'test_foo.py::test_ok')
    second.assert_outcomes(passed=1)
    assert not (pytester.path / 'artifacts').exists()
    assert 'regression artifacts saved in' not in second.stdout.str()
