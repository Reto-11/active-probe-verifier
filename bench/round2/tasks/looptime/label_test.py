import importlib.util
import os
import sys
import textwrap

import pytest

import looptime

# Looptime needs some plugin named "asyncio" in this outer session too, or it breaks all fixtures.
# This is a no-op if pytest-asyncio is already loaded under that name.
pytest_plugins = ["pytester", "asyncio"]

HAS_PYTEST_ASYNCIO = importlib.util.find_spec("pytest_asyncio") is not None

# Only these versions both auto-create a loop and warn about it.
auto_creating_python = pytest.mark.skipif(
    not ((3, 12) <= sys.version_info[:2] <= (3, 13)),
    reason="relies on the event loop auto-creation of Python 3.12-3.13",
)

# A minimal replacement for pytest-asyncio, used only if it is not installed:
# the same policy fixture for all tests, and a runner fixture for the async tests.
STANDIN = '''
import asyncio
import inspect
import warnings

import pytest


def get_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return asyncio.get_event_loop_policy()


def set_policy(policy):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        asyncio.set_event_loop_policy(policy)


@pytest.fixture(scope="session", autouse=True)
def event_loop_policy():
    return get_policy()


@pytest.fixture
def _function_scoped_runner(event_loop_policy):
    old_policy = get_policy()
    set_policy(event_loop_policy)
    try:
        with asyncio.Runner() as runner:
            yield runner
    finally:
        set_policy(old_policy)


def pytest_collection_modifyitems(items):
    for item in items:
        if inspect.iscoroutinefunction(item.obj):
            item.fixturenames.append("_function_scoped_runner")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if not inspect.iscoroutinefunction(pyfuncitem.obj):
        return None
    pyfuncitem.funcargs["_function_scoped_runner"].run(pyfuncitem.obj())
    return True
'''

STANDIN_CONFTEST = '''
import bench_asyncio


def pytest_addoption(parser):
    parser.addini("asyncio_mode", "accepted for compatibility")
    parser.addini("asyncio_default_fixture_loop_scope", "accepted for compatibility")


def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: run the test in an event loop")
    config.pluginmanager.register(bench_asyncio, "asyncio")
'''

HEADER = '''
import asyncio
import time
import warnings

import pytest


def has_loop():
    # Never creates a loop: the warning is raised before the creation.
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        try:
            asyncio.get_event_loop()
        except (DeprecationWarning, RuntimeError):
            return False
    return True

'''

ERROR_INI = 'filterwarnings = ["error"]\n'


@pytest.fixture
def run_fresh(pytester, monkeypatch):
    """Run a test file in a subprocess: a clean main thread with no event loop set."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(looptime.__file__)))
    paths = [os.environ.get("PYTHONPATH", ""), root]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, paths)))

    # Load exactly the plugins we need, regardless of how the outer session is configured.
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_PLUGINS", raising=False)
    plugins = ["-p", "looptime._internal.plugin"]
    if HAS_PYTEST_ASYNCIO:
        plugins += ["-p", "asyncio"]
    else:
        pytester.makepyfile(bench_asyncio=STANDIN)
        pytester.makeconftest(STANDIN_CONFTEST)

    def run(body, *args, ini=""):
        pytester.makepyprojecttoml(
            '[tool.pytest.ini_options]\n'
            'asyncio_default_fixture_loop_scope = "function"\n' + ini
        )
        pytester.makepyfile(HEADER + textwrap.dedent(body))
        return pytester.runpytest_subprocess(*plugins, *args)

    return run


# ---- S1: looptime is off, so no loop is created ----

UNMARKED = '''
def test_a():
    assert not has_loop()

def test_b():
    assert not has_loop()
'''

MARKED_FALSE = '''
@pytest.mark.looptime(False)
def test_a():
    assert not has_loop()

@pytest.mark.looptime(False, start=5)
def test_b():
    assert not has_loop()
'''

MARKED_ON = '''
@pytest.mark.looptime
def test_a():
    assert not has_loop()

@pytest.mark.looptime(start=5)
def test_b():
    assert not has_loop()
'''

CLASS_OVERRIDDEN = '''
@pytest.mark.looptime
class TestIt:
    @pytest.mark.looptime(False)
    def test_a(self):
        assert not has_loop()

    @pytest.mark.looptime(False)
    def test_b(self):
        assert not has_loop()
'''


@auto_creating_python
@pytest.mark.parametrize("body, args, ini", [
    pytest.param(UNMARKED, [], "", id="unmarked"),
    pytest.param(UNMARKED, [], 'asyncio_mode = "auto"\n', id="unmarked-auto-mode"),
    pytest.param(MARKED_FALSE, [], ERROR_INI, id="marked-false-with-errors"),
    pytest.param(MARKED_FALSE, ["--looptime"], "", id="marked-false-over-cli"),
    pytest.param(MARKED_ON, ["--no-looptime"], "", id="disabled-by-cli"),
    pytest.param(CLASS_OVERRIDDEN, [], "", id="class-overridden"),
])
def test_s1_no_loop_is_created_when_off(run_fresh, body, args, ini):
    result = run_fresh(body, *args, ini=ini)
    result.assert_outcomes(passed=2)


@auto_creating_python
def test_s1_no_loop_is_created_with_custom_policy(run_fresh):
    result = run_fresh('''
        created = []

        class Policy(asyncio.DefaultEventLoopPolicy):
            def new_event_loop(self):
                created.append(1)
                return super().new_event_loop()

        @pytest.fixture(scope="session")
        def event_loop_policy():
            return Policy()

        def test_a():
            assert not created

        @pytest.mark.looptime(False)
        def test_b():
            assert not created
    ''')
    result.assert_outcomes(passed=2)


# ---- S2: looptime is on, and warnings are errors ----

FUNCTION_LEVEL = '''
@pytest.mark.looptime
def test_me():
    pass
'''

CLASS_LEVEL = '''
@pytest.mark.looptime(start=5)
class TestIt:
    def test_me(self):
        pass
'''

MODULE_LEVEL = '''
pytestmark = pytest.mark.looptime(True)

def test_me():
    pass
'''

NO_MARK = '''
def test_me():
    pass
'''

FILTER_MARK = '''
@pytest.mark.filterwarnings("error")
@pytest.mark.looptime
def test_me():
    pass
'''


@pytest.mark.parametrize("body, args, ini", [
    pytest.param(FUNCTION_LEVEL, [], ERROR_INI, id="function-mark"),
    pytest.param(CLASS_LEVEL, [], ERROR_INI, id="class-mark"),
    pytest.param(MODULE_LEVEL, [], ERROR_INI, id="module-mark"),
    pytest.param(NO_MARK, ["--looptime"], ERROR_INI, id="cli-flag"),
    pytest.param(FUNCTION_LEVEL, ["-W", "error::DeprecationWarning"], "", id="cli-filter"),
    pytest.param(FILTER_MARK, [], "", id="marker-filter"),
])
def test_s2_enabled_sync_test_passes_with_errors(run_fresh, body, args, ini):
    result = run_fresh(body, *args, ini=ini)
    result.assert_outcomes(passed=1)


# ---- S3: looptime is on, so a loop is available ----

@auto_creating_python
@pytest.mark.parametrize("ini", [
    pytest.param("", id="default-filters"),
    pytest.param(ERROR_INI, id="errors"),
])
def test_s3_enabled_sync_test_has_a_loop(run_fresh, ini):
    result = run_fresh('''
        @pytest.mark.looptime
        def test_me():
            assert has_loop()
    ''', ini=ini)
    result.assert_outcomes(passed=1)


# ---- S4: the warning is not shown ----

@pytest.mark.parametrize("body", [
    pytest.param(FUNCTION_LEVEL, id="enabled"),
    pytest.param(NO_MARK, id="disabled"),
])
def test_s4_no_loop_warning_in_the_report(run_fresh, body):
    result = run_fresh(body, "-W", "always")
    result.assert_outcomes(passed=1)
    output = result.stdout.str() + result.stderr.str()
    assert "no current event loop" not in output


# ---- S5: the user's own warnings still obey the filters ----

OWN_WARNINGS = '''
@pytest.mark.looptime
def test_enabled():
    warnings.warn("own-warning-" + "enabled", DeprecationWarning)

def test_disabled():
    warnings.warn("own-warning-" + "disabled", DeprecationWarning)
'''


def test_s5_own_warnings_still_fail_as_errors(run_fresh):
    result = run_fresh(OWN_WARNINGS, ini=ERROR_INI)
    result.assert_outcomes(failed=2)
    output = result.stdout.str()
    assert "own-warning-enabled" in output
    assert "own-warning-disabled" in output


def test_s5_own_warnings_are_still_reported(run_fresh):
    result = run_fresh(OWN_WARNINGS, "-W", "always")
    result.assert_outcomes(passed=2)
    output = result.stdout.str()
    assert "own-warning-enabled" in output
    assert "own-warning-disabled" in output


# ---- S6: everything else is unchanged ----

def test_s6_existing_loop_is_kept(run_fresh):
    result = run_fresh('''
        @pytest.fixture
        def my_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            yield loop
            asyncio.set_event_loop(None)
            loop.close()

        def test_disabled(my_loop):
            assert asyncio.get_event_loop() is my_loop

        @pytest.mark.looptime
        def test_enabled(my_loop):
            assert asyncio.get_event_loop() is my_loop
    ''')
    result.assert_outcomes(passed=2)


def test_s6_async_marked_time_is_fast_forwarded(run_fresh):
    result = run_fresh('''
        @pytest.mark.asyncio
        @pytest.mark.looptime(start=100)
        async def test_me():
            loop = asyncio.get_running_loop()
            real = time.monotonic()
            assert 99.9 <= loop.time() <= 101
            await asyncio.sleep(50)
            assert 149.9 <= loop.time() <= 152
            assert time.monotonic() - real < 10
    ''')
    result.assert_outcomes(passed=1)


def test_s6_async_time_is_fast_forwarded_by_cli(run_fresh):
    result = run_fresh('''
        @pytest.mark.asyncio
        async def test_me():
            loop = asyncio.get_running_loop()
            real, fake = time.monotonic(), loop.time()
            await asyncio.sleep(50)
            assert loop.time() - fake >= 49.9
            assert time.monotonic() - real < 10
    ''', "--looptime")
    result.assert_outcomes(passed=1)


@pytest.mark.parametrize("mark, args", [
    pytest.param("", [], id="unmarked"),
    pytest.param("@pytest.mark.looptime(False)", [], id="marked-false"),
    pytest.param("@pytest.mark.looptime", ["--no-looptime"], id="disabled-by-cli"),
])
def test_s6_async_time_is_real_when_off(run_fresh, mark, args):
    result = run_fresh(mark + '''
@pytest.mark.asyncio
async def test_me():
    real = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - real >= 0.15
''', *args)
    result.assert_outcomes(passed=1)
