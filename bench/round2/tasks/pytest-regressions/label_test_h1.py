import pytest

pytest_plugins = ['pytester']


def test_s2_other_index_sharing_copies_still_applies(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(test_foo='''
def test_changed(file_regression):
    file_regression.check('new', extension='.txt')

def test_second(file_regression):
    file_regression.check('fresh', extension='.txt')
''')
    refs = pytester.mkdir('test_foo')
    (refs / 'test_changed.txt').write_text('old')
    (refs / 'test_second.txt').write_text('stale')
    args = '--regression-artifacts=artifacts'
    pytester.runpytest(args, 'test_foo.py::test_second').assert_outcomes(failed=1)
    art = pytester.path / 'artifacts'
    (art / 'index-main.json').rename(art / 'index-gw0.json')
    pytester.runpytest(args, 'test_foo.py::test_second').assert_outcomes(failed=1)
    gw0 = (art / 'index-gw0.json').read_bytes()
    pytester.runpytest(args, 'test_foo.py::test_changed').assert_outcomes(failed=1)
    assert (art / 'index-gw0.json').read_bytes() == gw0
    result = pytester.runpytest('--regen-from=artifacts')
    assert result.ret == pytest.ExitCode.OK
    assert (refs / 'test_second.txt').read_text() == 'fresh'
    assert (refs / 'test_changed.txt').read_text() == 'new'
