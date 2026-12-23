import pytest

pytest_plugins = ['pytester']


def test_s6_only_copies_named_like_index_is_usage_error(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(test_bar='''
def test_idx(file_regression):
    file_regression.check('{"x": 2}', basename='index-v2', extension='.json')
''')
    reference = pytester.mkdir('test_bar') / 'index-v2.json'
    reference.write_text('{"x": 1}')
    pytester.runpytest(
        '--regression-artifacts=artifacts', 'test_bar.py::test_idx'
    ).assert_outcomes(failed=1)
    (pytester.path / 'artifacts' / 'index-main.json').unlink()
    result = pytester.runpytest('--regen-from=artifacts')
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert reference.read_text() == '{"x": 1}'
