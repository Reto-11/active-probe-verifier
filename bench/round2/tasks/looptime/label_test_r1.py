import importlib.util
import os
import sys

import pytest

import looptime

pytest_plugins = ["pytester", "asyncio"]

STANDIN = '''
import asyncio
import pytest

@pytest.fixture(scope="session", autouse=True)
def event_loop_policy():
    return asyncio.get_event_loop_policy()
'''

CONFTEST = '''
import bench_asyncio

def pytest_configure(config):
    config.pluginmanager.register(bench_asyncio, "asyncio")
'''


@pytest.mark.skipif(
    not ((3, 12) <= sys.version_info[:2] <= (3, 13)),
    reason="the implicit loop creation with a warning is specific to Python 3.12 and 3.13",
)
def test_s1_no_stray_loop_after_an_enabled_sync_test(pytester, monkeypatch):
    root = os.path.dirname(os.path.dirname(os.path.abspath(looptime.__file__)))
    paths = [os.environ.get("PYTHONPATH", ""), root]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, paths)))
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_PLUGINS", raising=False)

    args = ["-p", "looptime._internal.plugin"]
    if importlib.util.find_spec("pytest_asyncio") is not None:
        args += ["-p", "asyncio"]
    else:
        pytester.makepyfile(bench_asyncio=STANDIN)
        pytester.makeconftest(CONFTEST)

    pytester.makepyfile('''
        import asyncio
        import warnings

        import pytest

        def check_no_current_loop():
            # Without a current loop, Python warns (an error here) or raises RuntimeError.
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                with pytest.raises((DeprecationWarning, RuntimeError)):
                    asyncio.get_event_loop()

        def test_plain_before():
            check_no_current_loop()

        @pytest.mark.looptime
        def test_marked():
            pass

        def test_plain_after():
            check_no_current_loop()
    ''')
    result = pytester.runpytest_subprocess(*args)
    result.assert_outcomes(passed=3)
