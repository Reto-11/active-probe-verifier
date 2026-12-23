import os
import time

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


def test_s3_leftover_index_with_later_mtime_does_not_trigger_line(pytester, project):
    args = '--regression-artifacts=artifacts'
    pytester.runpytest(args, 'test_foo.py::test_changed').assert_outcomes(failed=1)
    index = pytester.path / 'artifacts' / 'index-main.json'
    assert index.is_file()
    future = time.time() + 3600
    os.utime(index, (future, future))
    result = pytester.runpytest(args, 'test_foo.py::test_ok')
    result.assert_outcomes(passed=1)
    assert 'regression artifacts saved in' not in result.stdout.str()
