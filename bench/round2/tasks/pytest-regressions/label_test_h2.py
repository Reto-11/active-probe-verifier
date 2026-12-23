import pytest

pytest_plugins = ['pytester']


def test_s4_index_in_hidden_subfolder_is_applied(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(test_foo='''
def test_changed(file_regression):
    file_regression.check('new', extension='.txt')
''')
    references = pytester.mkdir('test_foo')
    (references / 'test_changed.txt').write_text('old')
    pytester.runpytest(
        '--regression-artifacts=downloads/.ci/run1', 'test_foo.py::test_changed'
    ).assert_outcomes(failed=1)
    result = pytester.runpytest('--regen-from=downloads')
    assert result.ret == pytest.ExitCode.OK
    assert (references / 'test_changed.txt').read_text() == 'new'
