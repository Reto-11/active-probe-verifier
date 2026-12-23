import importlib.util
import os
import sys

import pytest

import looptime

pytest_plugins = ["pytester", "asyncio"]

HAS_PYTEST_ASYNCIO = importlib.util.find_spec("pytest_asyncio") is not None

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
    reason="relies on the event loop auto-creation of Python 3.12-3.13",
)
def test_s1_class_disabled_marker_with_function_options_creates_no_loop(pytester, monkeypatch):
    root = os.path.dirname(os.path.dirname(os.path.abspath(looptime.__file__)))
    paths = [os.environ.get("PYTHONPATH", ""), root]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, paths)))
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_PLUGINS", raising=False)
    monkeypatch.delenv("PYTHONWARNINGS", raising=False)

    args = ["-p", "looptime._internal.plugin"]
    if HAS_PYTEST_ASYNCIO:
        args += ["-p", "asyncio"]
        pytester.makeini("[pytest]\nasyncio_default_fixture_loop_scope = function\n")
    else:
        pytester.makepyfile(bench_asyncio=STANDIN)
        pytester.makeconftest(CONFTEST)

    pytester.makepyfile('''
import asyncio
import warnings

import pytest


def has_loop():
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        try:
            asyncio.get_event_loop()
        except (DeprecationWarning, RuntimeError):
            return False
    return True


@pytest.mark.looptime(False)
class TestOff:
    @pytest.mark.looptime(start=5)
    def test_me(self):
        assert not has_loop()
''')
    result = pytester.runpytest_subprocess(*args)
    result.assert_outcomes(passed=1)
