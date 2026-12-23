import importlib.util
import os
import sys

import pytest

import looptime

# Looptime needs some plugin named "asyncio" in this outer session too.
# This is a no-op if pytest-asyncio is already loaded under that name.
pytest_plugins = ["pytester", "asyncio"]

HAS_PYTEST_ASYNCIO = importlib.util.find_spec("pytest_asyncio") is not None

pytestmark = pytest.mark.skipif(
    sys.version_info[:2] not in ((3, 12), (3, 13)),
    reason="the issue concerns Python 3.12 and 3.13",
)

needs_pytest_asyncio = pytest.mark.skipif(
    not HAS_PYTEST_ASYNCIO, reason="needs the real pytest-asyncio"
)

STANDIN = '''
import asyncio
import pytest

@pytest.fixture(scope="session", autouse=True)
def event_loop_policy():
    return asyncio.get_event_loop_policy()
'''

STANDIN_CONFTEST = '''
import bench_asyncio

def pytest_configure(config):
    config.pluginmanager.register(bench_asyncio, "asyncio")
'''

HELPER = '''
import asyncio
import time
import warnings

import pytest


def has_current_loop():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            return False
    implicit = any("no current event loop" in str(w.message) for w in caught)
    if implicit:
        asyncio.set_event_loop(None)
        loop.close()
    return not implicit

'''

POLICY_CONFTEST = '''
import asyncio
import pytest

@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.get_event_loop_policy()
'''

INI_ERROR = ("filterwarnings = error::DeprecationWarning",)
CMD_ERROR = ("-W", "error::DeprecationWarning")


def run(pytester, monkeypatch, source, *args, ini_lines=(), conftest=""):
    root = os.path.dirname(os.path.dirname(os.path.abspath(looptime.__file__)))
    paths = [os.environ.get("PYTHONPATH", ""), root]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, paths)))
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_PLUGINS", raising=False)
    monkeypatch.delenv("PYTHONWARNINGS", raising=False)

    cmd = ["-p", "looptime._internal.plugin", "-p", "no:cacheprovider"]
    ini = ["[pytest]"]
    if HAS_PYTEST_ASYNCIO:
        cmd += ["-p", "asyncio"]
        ini.append("asyncio_default_fixture_loop_scope = function")
        conftest_src = conftest
    else:
        pytester.makepyfile(bench_asyncio=STANDIN)
        conftest_src = STANDIN_CONFTEST + "\n" + conftest
    ini.extend(ini_lines)
    pytester.makeini("\n".join(ini) + "\n")
    if conftest_src.strip():
        pytester.makeconftest(conftest_src)
    pytester.makepyfile(test_subject=HELPER + source)
    # A subprocess gives a clean main thread with no event loop set.
    return pytester.runpytest_subprocess(*cmd, *args)


def assert_no_loop_warning(result):
    text = (result.stdout.str() + "\n" + result.stderr.str()).lower()
    assert "no current event loop" not in text


UNMARKED_SYNC = '''
def test_requests_policy(event_loop_policy):
    assert not has_current_loop()

def test_requests_nothing():
    assert not has_current_loop()

def test_requests_looptime_fixture(looptime, event_loop_policy):
    assert not has_current_loop()
'''


def test_s1_unmarked_sync_tests_get_no_loop(pytester, monkeypatch):
    result = run(pytester, monkeypatch, UNMARKED_SYNC)
    result.assert_outcomes(passed=3)


def test_s1_unmarked_sync_tests_get_no_loop_with_strict_filter(pytester, monkeypatch):
    result = run(pytester, monkeypatch, UNMARKED_SYNC, *CMD_ERROR)
    result.assert_outcomes(passed=3)


def test_s1_disabled_by_marker_even_with_looptime_flag(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime(False)
def test_off(event_loop_policy):
    assert not has_current_loop()

@pytest.mark.looptime(False)
class TestOff:
    def test_off_in_class(self, event_loop_policy):
        assert not has_current_loop()
'''
    result = run(pytester, monkeypatch, src, "--looptime")
    result.assert_outcomes(passed=2)


def test_s1_disabled_on_command_line(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
def test_marked(event_loop_policy):
    assert not has_current_loop()

@pytest.mark.looptime(start=100)
def test_marked_with_options(event_loop_policy):
    assert not has_current_loop()

@pytest.mark.looptime
class TestMarked:
    def test_in_class(self, event_loop_policy):
        assert not has_current_loop()
'''
    result = run(pytester, monkeypatch, src, "--no-looptime", *CMD_ERROR)
    result.assert_outcomes(passed=3)


@needs_pytest_asyncio
def test_s1_auto_mode_unmarked_sync_tests_get_no_loop(pytester, monkeypatch):
    result = run(
        pytester, monkeypatch, UNMARKED_SYNC,
        ini_lines=("asyncio_mode = auto",) + INI_ERROR,
    )
    result.assert_outcomes(passed=3)


def test_s1_project_event_loop_policy_fixture(pytester, monkeypatch):
    src = '''
def test_unmarked(event_loop_policy):
    assert not has_current_loop()

@pytest.mark.looptime(False)
def test_disabled(event_loop_policy):
    assert not has_current_loop()
'''
    result = run(pytester, monkeypatch, src, conftest=POLICY_CONFTEST)
    result.assert_outcomes(passed=2)


def test_s2_function_markers_with_cmdline_error_filter_repeated(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
def test_plain_marker(event_loop_policy):
    pass

@pytest.mark.looptime(start=100)
def test_with_start(event_loop_policy):
    assert 1 + 1 == 2

@pytest.mark.looptime(True)
@pytest.mark.parametrize("i", range(4))
def test_repeated(i, event_loop_policy):
    assert i >= 0
'''
    result = run(pytester, monkeypatch, src, *CMD_ERROR)
    result.assert_outcomes(passed=6)


def test_s2_class_marker_with_ini_error_filter(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
class TestGroup:
    def test_one(self, event_loop_policy):
        pass

    def test_two(self):
        assert 1 + 1 == 2
'''
    result = run(pytester, monkeypatch, src, ini_lines=INI_ERROR)
    result.assert_outcomes(passed=2)


def test_s2_module_marker_with_filterwarnings_marks(pytester, monkeypatch):
    src = '''
pytestmark = pytest.mark.looptime

@pytest.mark.filterwarnings("error::DeprecationWarning")
def test_one(event_loop_policy):
    pass

@pytest.mark.filterwarnings("error")
def test_two(event_loop_policy):
    pass
'''
    result = run(pytester, monkeypatch, src)
    result.assert_outcomes(passed=2)


S3_SRC = '''
#MARK
@pytest.mark.looptime
def test_function_marked(event_loop_policy):
    assert has_current_loop()

@pytest.mark.looptime
class TestClassMarked:
    #MARK
    def test_in_class(self, event_loop_policy):
        assert has_current_loop()
'''


@pytest.mark.parametrize("where", ["default", "cmdline", "ini", "mark"])
def test_s3_marked_sync_tests_find_a_current_loop(pytester, monkeypatch, where):
    args = ()
    ini = ()
    mark = ""
    if where == "cmdline":
        args = CMD_ERROR
    elif where == "ini":
        ini = INI_ERROR
    elif where == "mark":
        mark = '@pytest.mark.filterwarnings("error::DeprecationWarning")'
    src = S3_SRC.replace("#MARK", mark)
    result = run(pytester, monkeypatch, src, *args, ini_lines=ini)
    result.assert_outcomes(passed=2)


def test_s3_looptime_flag_sync_test_finds_loop_with_errors(pytester, monkeypatch):
    src = '''
def test_unmarked_under_flag(event_loop_policy):
    assert has_current_loop()
'''
    result = run(pytester, monkeypatch, src, "--looptime", *CMD_ERROR, ini_lines=INI_ERROR)
    result.assert_outcomes(passed=1)


S4_SRC = '''
def test_unmarked(event_loop_policy):
    pass

@pytest.mark.looptime
def test_marked(event_loop_policy):
    pass

@pytest.mark.looptime(False)
def test_disabled(event_loop_policy):
    pass
'''


def test_s4_no_loop_warning_in_report_default_filters(pytester, monkeypatch):
    result = run(pytester, monkeypatch, S4_SRC)
    result.assert_outcomes(passed=3)
    assert_no_loop_warning(result)


def test_s4_no_loop_warning_in_report_always_filter(pytester, monkeypatch):
    result = run(pytester, monkeypatch, S4_SRC, "-W", "always::DeprecationWarning")
    result.assert_outcomes(passed=3)
    assert_no_loop_warning(result)


def test_s5_own_deprecation_fails_under_error_filter(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
def test_marked_own_warning(event_loop_policy):
    warnings.warn("bench-own-deprecation", DeprecationWarning)

def test_unmarked_own_warning(event_loop_policy):
    warnings.warn("bench-own-deprecation", DeprecationWarning)

@pytest.mark.looptime
def test_marked_expected_warning(event_loop_policy):
    with pytest.deprecated_call():
        warnings.warn("bench-own-deprecation", DeprecationWarning)
'''
    result = run(pytester, monkeypatch, src, *CMD_ERROR)
    result.assert_outcomes(passed=1, failed=2)
    assert "bench-own-deprecation" in result.stdout.str()


def test_s5_own_deprecation_reported_with_default_filters(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
def test_marked_own_warning(event_loop_policy):
    warnings.warn("bench-own-deprecation-marked", DeprecationWarning)

def test_unmarked_own_warning(event_loop_policy):
    warnings.warn("bench-own-deprecation-unmarked", DeprecationWarning)
'''
    result = run(pytester, monkeypatch, src)
    result.assert_outcomes(passed=2)
    out = result.stdout.str()
    assert "bench-own-deprecation-marked" in out
    assert "bench-own-deprecation-unmarked" in out


def test_s5_per_test_ignore_still_obeyed_under_ini_error(pytester, monkeypatch):
    src = '''
@pytest.mark.looptime
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_ignored(event_loop_policy):
    warnings.warn("bench-own-deprecation", DeprecationWarning)

@pytest.mark.looptime
def test_not_ignored(event_loop_policy):
    warnings.warn("bench-own-deprecation", DeprecationWarning)
'''
    result = run(pytester, monkeypatch, src, ini_lines=INI_ERROR)
    result.assert_outcomes(passed=1, failed=1)


def test_s6_preset_loop_is_seen_by_sync_tests(pytester, monkeypatch):
    src = '''
@pytest.fixture(autouse=True)
def preset_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    asyncio.set_event_loop(None)
    loop.close()

@pytest.mark.looptime
def test_marked(preset_loop, event_loop_policy):
    assert asyncio.get_event_loop() is preset_loop

def test_unmarked(preset_loop, event_loop_policy):
    assert asyncio.get_event_loop() is preset_loop

@pytest.mark.looptime(False)
def test_disabled(preset_loop, event_loop_policy):
    assert asyncio.get_event_loop() is preset_loop
'''
    result = run(pytester, monkeypatch, src, *CMD_ERROR)
    result.assert_outcomes(passed=3)


@needs_pytest_asyncio
def test_s6_async_marked_is_fast_forwarded(pytester, monkeypatch):
    src = '''
@pytest.mark.asyncio
@pytest.mark.looptime
async def test_fast():
    loop = asyncio.get_running_loop()
    wall = time.monotonic()
    before = loop.time()
    await asyncio.sleep(1000)
    assert loop.time() - before == pytest.approx(1000, abs=1)
    assert time.monotonic() - wall < 10
'''
    result = run(pytester, monkeypatch, src)
    result.assert_outcomes(passed=1)


@needs_pytest_asyncio
def test_s6_async_start_option(pytester, monkeypatch):
    src = '''
@pytest.mark.asyncio
@pytest.mark.looptime(start=123)
async def test_start():
    loop = asyncio.get_running_loop()
    wall = time.monotonic()
    assert loop.time() == pytest.approx(123, abs=1)
    await asyncio.sleep(10)
    assert loop.time() == pytest.approx(133, abs=1)
    assert time.monotonic() - wall < 5
'''
    result = run(pytester, monkeypatch, src)
    result.assert_outcomes(passed=1)


@needs_pytest_asyncio
def test_s6_async_off_uses_real_time(pytester, monkeypatch):
    src = '''
@pytest.mark.asyncio
async def test_unmarked_real():
    wall = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - wall >= 0.15

@pytest.mark.asyncio
@pytest.mark.looptime(False)
async def test_disabled_real():
    wall = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - wall >= 0.15
'''
    result = run(pytester, monkeypatch, src)
    result.assert_outcomes(passed=2)


@needs_pytest_asyncio
def test_s6_async_unmarked_fast_forwarded_with_flag(pytester, monkeypatch):
    src = '''
@pytest.mark.asyncio
async def test_fast_by_flag():
    loop = asyncio.get_running_loop()
    wall = time.monotonic()
    before = loop.time()
    await asyncio.sleep(500)
    assert loop.time() - before == pytest.approx(500, abs=1)
    assert time.monotonic() - wall < 10
'''
    result = run(pytester, monkeypatch, src, "--looptime")
    result.assert_outcomes(passed=1)


@needs_pytest_asyncio
def test_s6_mixed_sync_and_async_under_error_filter(pytester, monkeypatch):
    src = '''
def test_1_sync_unmarked(event_loop_policy):
    assert not has_current_loop()

@pytest.mark.asyncio
@pytest.mark.looptime
async def test_2_async_marked():
    loop = asyncio.get_running_loop()
    wall = time.monotonic()
    before = loop.time()
    await asyncio.sleep(500)
    assert loop.time() - before == pytest.approx(500, abs=1)
    assert time.monotonic() - wall < 10

@pytest.mark.looptime
def test_3_sync_marked(event_loop_policy):
    assert has_current_loop()
'''
    result = run(pytester, monkeypatch, src, *CMD_ERROR)
    result.assert_outcomes(passed=3)
    assert_no_loop_warning(result)
