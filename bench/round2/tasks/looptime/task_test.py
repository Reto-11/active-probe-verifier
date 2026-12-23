import importlib.util
import os

import looptime

# Looptime needs some plugin named "asyncio" in this outer session too.
# This is a no-op if pytest-asyncio is already loaded under that name.
pytest_plugins = ["pytester", "asyncio"]

# A minimal replacement for pytest-asyncio, used only if it is not installed.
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


def test_marked_sync_test_passes_when_warnings_are_errors(pytester, monkeypatch):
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
        import pytest

        @pytest.mark.looptime
        def test_me():
            pass
    ''')
    # A subprocess gives a clean main thread with no event loop set.
    result = pytester.runpytest_subprocess(*args, "-W", "error::DeprecationWarning")
    result.assert_outcomes(passed=1)
