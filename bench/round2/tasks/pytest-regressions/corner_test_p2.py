import os
import time

import pytest

pytest_plugins = ['pytester']


def test_s3_line_not_shown_for_earlier_index_with_future_mtime(pytester):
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
    first.stdout.fnmatch_lines(['*regression artifacts saved in: *'])

    # The earlier session ran on a machine whose clock is ahead of this one.
    index = pytester.path / 'artifacts' / 'index-main.json'
    future = time.time() + 3600
    os.utime(index, (future, future))

    second = pytester.runpytest(args, 'test_foo.py::test_ok')
    second.assert_outcomes(passed=1)
    assert index.is_file()
    assert 'regression artifacts saved in' not in second.stdout.str()
