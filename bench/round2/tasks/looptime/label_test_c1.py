import asyncio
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
    sys.version_info[:2] not in ((3, 12), (3, 13)),
    reason="the implicit current event loop only matters on Python 3.12 and 3.13",
)
def test_s3_module_marker_gives_class_sync_test_a_current_loop(pytester, monkeypatch):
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
        import pytest

        pytestmark = pytest.mark.looptime

        class TestX:
            def test_it(self):
                loop = asyncio.get_event_loop()
                assert loop is not None
    ''')
    result = pytester.runpytest_subprocess(*args, "-W", "error::DeprecationWarning")
    result.assert_outcomes(passed=1)
