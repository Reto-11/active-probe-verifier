import asyncio  # noqa: F401  (documents the area under test)
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import pytest

import looptime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(looptime.__file__)))
HAVE_PA = importlib.util.find_spec("pytest_asyncio") is not None
OLD = sys.version_info[:2] in ((3, 12), (3, 13))
ERR = ("-W", "error::DeprecationWarning")

needs_pa = pytest.mark.skipif(not HAVE_PA, reason="real pytest-asyncio is required")


def _pa_has_loop_scope_option():
    if not HAVE_PA:
        return False
    try:
        from importlib.metadata import version
        parts = version("pytest-asyncio").split(".")[:2]
        nums = tuple(int(p) for p in parts if p.isdigit())
        return nums >= (0, 24)
    except Exception:
        return False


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

HELPERS = '''
import asyncio, json, sys, warnings

OLD = sys.version_info[:2] in ((3, 12), (3, 13))

def need_loop():
    if OLD:
        assert asyncio.get_event_loop() is not None

def snap(name):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        policy = asyncio.get_event_loop_policy()
    local = getattr(policy, "_local", None)
    state = {
        "loop": getattr(local, "_loop", None) is not None,
        "set_called": bool(getattr(local, "_set_called", False)),
    }
    print("SNAP:%s:%s" % (name, json.dumps(state)))
'''

PROBE = '''
import asyncio, json, warnings

def test_probe():
    err = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            asyncio.get_event_loop()
        except RuntimeError:
            err = "RuntimeError"
    warned = any("current event loop" in str(w.message) for w in caught)
    print("PROBE:" + json.dumps({"err": err, "warned": warned}))
'''


class Res:
    def __init__(self, outcomes, out, rc, snaps, probe):
        self.outcomes = outcomes
        self.out = out
        self.rc = rc
        self.snaps = snaps
        self.probe = probe


_lock = threading.Lock()
_cache = {}


def _execute(files, args, ini, plugin, mode, conftest):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [env.get("PYTHONPATH", ""), ROOT]))
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    for k in ("PYTEST_PLUGINS", "PYTEST_ADDOPTS", "PYTHONWARNINGS"):
        env.pop(k, None)
    with tempfile.TemporaryDirectory() as d:
        allfiles = {"helpers.py": HELPERS}
        allfiles.update(files)
        for name, text in allfiles.items():
            with open(os.path.join(d, name), "w") as f:
                f.write(textwrap.dedent(text))
        conf = conftest or ""
        if plugin and not HAVE_PA:
            with open(os.path.join(d, "bench_asyncio.py"), "w") as f:
                f.write(STANDIN)
            conf = STANDIN_CONFTEST + "\n" + textwrap.dedent(conf)
        elif conf:
            conf = textwrap.dedent(conf)
        if conf:
            with open(os.path.join(d, "conftest.py"), "w") as f:
                f.write(conf)
        with open(os.path.join(d, "pytest.ini"), "w") as f:
            f.write("[pytest]\n" + ini)
        cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
               "--color=no", "-s", "-v", "--junitxml=report.xml",
               "-o", "console_output_style=classic"]
        if plugin:
            cmd += ["-p", "looptime._internal.plugin"]
        if HAVE_PA:
            cmd += ["-p", "asyncio"]
            if mode:
                cmd += ["-o", "asyncio_mode=%s" % mode]
            if _pa_has_loop_scope_option():
                cmd += ["-o", "asyncio_default_fixture_loop_scope=function"]
        cmd += list(args)
        proc = subprocess.run(cmd, cwd=d, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=120)
        out = proc.stdout
        outcomes = {}
        try:
            tree = ET.parse(os.path.join(d, "report.xml"))
            for case in tree.iter("testcase"):
                status = "passed"
                for child in case:
                    if child.tag == "failure":
                        status = "failed"
                    elif child.tag == "error":
                        status = "error"
                    elif child.tag == "skipped":
                        status = "skipped"
                outcomes[case.get("name")] = status
        except Exception:
            pass
        snaps = {m.group(1): json.loads(m.group(2))
                 for m in re.finditer(r"SNAP:(\w+):(\{[^}]*\})", out)}
        pm = re.search(r"PROBE:(\{[^}]*\})", out)
        probe = json.loads(pm.group(1)) if pm else None
        return Res(outcomes, out, proc.returncode, snaps, probe)


def run(files, args=(), ini="", plugin=True, mode=None, conftest=None):
    key = (tuple(sorted(files.items())), tuple(args), ini, plugin, mode, conftest)
    with _lock:
        entry = _cache.get(key)
        owner = entry is None
        if owner:
            entry = _cache[key] = [threading.Event(), None]
    if owner:
        try:
            entry[1] = _execute(files, args, ini, plugin, mode, conftest)
        except BaseException as e:  # noqa
            entry[1] = e
        finally:
            entry[0].set()
    else:
        entry[0].wait()
    if isinstance(entry[1], BaseException):
        raise entry[1]
    return entry[1]


def passed(res, *names):
    bad = {n: res.outcomes.get(n) for n in names if res.outcomes.get(n) != "passed"}
    assert not bad, "%s\n%s" % (bad, res.out[-4000:])


# ---------------------------------------------------------------- scenarios

SYNC_MAIN = '''
import pytest
from helpers import need_loop

def test_plain():
    pass

@pytest.mark.looptime
def test_marked():
    need_loop()

@pytest.mark.looptime(True)
def test_marked_true():
    need_loop()

@pytest.mark.looptime(start=5)
def test_marked_start():
    need_loop()

@pytest.mark.looptime(False)
def test_off():
    pass

@pytest.mark.looptime
class TestK:
    def test_method(self):
        need_loop()

    @pytest.mark.looptime(False)
    def test_method_off(self):
        pass

@pytest.mark.parametrize("n", range(60))
@pytest.mark.looptime
def test_many(n):
    need_loop()
    assert n >= 0
'''

SYNC_MOD = '''
import pytest
from helpers import need_loop

pytestmark = pytest.mark.looptime

def test_mod_one():
    need_loop()

def test_mod_two():
    need_loop()
'''


def scn_sync_error():
    return run({"test_sync.py": SYNC_MAIN, "test_modmark.py": SYNC_MOD},
               ERR, mode="strict")


SIMPLE = '''
import pytest
from helpers import need_loop

def test_plain():
    pass

@pytest.mark.looptime
def test_marked():
    need_loop()

@pytest.mark.looptime
class TestK:
    def test_method(self):
        need_loop()
'''


def scn_ini_error():
    return run({"test_simple.py": SIMPLE}, (), ini="filterwarnings =\n    error\n",
               mode="strict")


def scn_auto():
    return run({"test_simple.py": SIMPLE}, ERR, mode="auto")


CLI_ON = '''
import pytest
from helpers import need_loop

def test_plain():
    need_loop()

def test_cli_on():
    need_loop()

@pytest.mark.looptime(False)
def test_cli_off_marker():
    pass
'''


def scn_cli():
    return run({"test_cli.py": CLI_ON}, ERR + ("--looptime",), mode="strict")


FILTER_CONFTEST = '''
import asyncio, warnings, pytest

def pytest_configure(config):
    config.addinivalue_line("filterwarnings", "error::DeprecationWarning")

@pytest.fixture(scope="session")
def event_loop_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return asyncio.get_event_loop_policy()
'''

FILTERS_A = '''
import pytest
from helpers import need_loop

@pytest.mark.looptime
def test_conftest_filter():
    need_loop()

@pytest.mark.looptime
@pytest.mark.filterwarnings("error")
def test_marker_filter():
    need_loop()
'''

FILTERS_B = '''
import pytest
from helpers import need_loop

pytestmark = [pytest.mark.looptime, pytest.mark.filterwarnings("error")]

def test_module_filter():
    need_loop()

class TestF:
    def test_class_filter(self):
        need_loop()
'''


def scn_filters():
    return run({"test_fa.py": FILTERS_A, "test_fb.py": FILTERS_B}, (),
               mode="strict", conftest=FILTER_CONFTEST)


def off_files(func_mark, mod_mark):
    marks = "\n".join([
        "import pytest", "from helpers import snap", "",
        func_mark, "def test_func():", "    snap('func')", "",
        func_mark, "class TestK:", "    def test_method(self):",
        "        snap('method')", ""])
    mod = "\n".join([
        "import pytest", "from helpers import snap", mod_mark, "",
        "def test_mod():", "    snap('mod')", ""])
    never = "from helpers import snap\n\ndef test_never():\n    snap('never')\n"
    return {"test_marks.py": marks, "test_modmark.py": mod,
            "test_never.py": never, "test_zz_probe.py": PROBE}


OFF_NAMES = {"never", "func", "method", "mod"}
OFF_TESTS = ["test_never", "test_func", "test_method", "test_mod", "test_probe"]
CUSTOM_CONFTEST = '''
import asyncio, warnings, pytest

@pytest.fixture(scope="session")
def event_loop_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return asyncio.get_event_loop_policy()
'''


def off_pair(scenario):
    mode = {"strict": "strict", "auto": "auto", "custom": "strict"}[scenario]
    conf = CUSTOM_CONFTEST if scenario == "custom" else None
    plug = run(off_files("@pytest.mark.looptime(False)",
                         "pytestmark = pytest.mark.looptime(False)"),
               ERR, mode=mode, conftest=conf)
    base = run(off_files("", ""), ERR, plugin=False, mode=mode, conftest=conf)
    return plug, base


def cli_off_pair():
    plug = run(off_files("@pytest.mark.looptime(start=3)",
                         "pytestmark = pytest.mark.looptime"),
               ERR + ("--no-looptime",), mode="strict")
    base = run(off_files("", ""), ERR, plugin=False, mode="strict")
    return plug, base


PRELOOP_CONFTEST = '''
import asyncio, warnings, pytest

@pytest.fixture(autouse=True)
def preloop():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    yield loop
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        asyncio.set_event_loop(None)
    loop.close()
'''

PRELOOP = '''
import asyncio
import pytest

def test_unmarked(preloop):
    assert asyncio.get_event_loop() is preloop

@pytest.mark.looptime
def test_marked(preloop):
    assert asyncio.get_event_loop() is preloop

@pytest.mark.looptime(False)
def test_off(preloop):
    assert asyncio.get_event_loop() is preloop
'''


def scn_preloop(flag):
    args = ERR + (("--looptime",) if flag else ())
    return run({"test_pre.py": PRELOOP}, args, mode="strict",
               conftest=PRELOOP_CONFTEST)


USERWARN = '''
import warnings
import pytest

def test_user_plain():
    warnings.warn("user-deprecation-plain", DeprecationWarning)

@pytest.mark.looptime
def test_user_marked():
    warnings.warn("user-deprecation-marked", DeprecationWarning)

@pytest.mark.looptime
def test_empty_marked():
    pass

@pytest.mark.looptime
def test_expected_warning():
    with pytest.warns(DeprecationWarning, match="expected-one"):
        warnings.warn("expected-one", DeprecationWarning)

@pytest.mark.looptime
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_ignored_by_user():
    warnings.warn("ignored-one", DeprecationWarning)
'''


def scn_warn_default():
    return run({"test_w.py": USERWARN}, (), mode="strict")


def scn_warn_error():
    return run({"test_w.py": USERWARN}, ERR, mode="strict")


ASYNC_MAIN = '''
import asyncio, time
import pytest

@pytest.mark.looptime
@pytest.mark.asyncio
async def test_fast():
    t0 = time.monotonic()
    loop = asyncio.get_running_loop()
    s = loop.time()
    await asyncio.sleep(1000)
    assert loop.time() - s >= 999.9
    assert time.monotonic() - t0 < 20

@pytest.mark.looptime(start=100)
@pytest.mark.asyncio
async def test_start():
    t0 = time.monotonic()
    loop = asyncio.get_running_loop()
    assert 100 <= loop.time() < 101
    await asyncio.sleep(50)
    assert 150 <= loop.time() < 160
    assert time.monotonic() - t0 < 20

@pytest.mark.asyncio
async def test_real():
    t0 = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - t0 >= 0.15

@pytest.mark.looptime(False)
@pytest.mark.asyncio
async def test_off_real():
    t0 = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - t0 >= 0.15
'''

ASYNC_CLI = '''
import asyncio, time
import pytest

@pytest.mark.asyncio
async def test_cli_fast():
    t0 = time.monotonic()
    loop = asyncio.get_running_loop()
    s = loop.time()
    await asyncio.sleep(1000)
    assert loop.time() - s >= 999.9
    assert time.monotonic() - t0 < 20

@pytest.mark.looptime(False)
@pytest.mark.asyncio
async def test_cli_off_real():
    t0 = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - t0 >= 0.15

@pytest.mark.looptime(start=100)
@pytest.mark.asyncio
async def test_cli_start():
    loop = asyncio.get_running_loop()
    assert 100 <= loop.time() < 101
    await asyncio.sleep(10)
    assert 110 <= loop.time() < 120
'''

ASYNC_NOCLI = '''
import asyncio, time
import pytest

@pytest.mark.looptime
@pytest.mark.asyncio
async def test_marked_but_cli_off():
    t0 = time.monotonic()
    await asyncio.sleep(0.2)
    assert time.monotonic() - t0 >= 0.15
'''


def scn_async():
    return run({"test_async.py": ASYNC_MAIN}, (), mode="strict")


def scn_async_cli():
    return run({"test_async_cli.py": ASYNC_CLI}, ("--looptime",), mode="strict")


def scn_async_nocli():
    return run({"test_async_nocli.py": ASYNC_NOCLI}, ("--no-looptime",), mode="strict")


@pytest.fixture(scope="module", autouse=True)
def _prefetch():
    jobs = [scn_sync_error, scn_ini_error, scn_cli, scn_filters,
            lambda: scn_preloop(False), lambda: scn_preloop(True),
            scn_warn_default, scn_warn_error,
            lambda: off_pair("strict"), lambda: off_pair("custom"), cli_off_pair]
    if HAVE_PA:
        jobs += [scn_auto, lambda: off_pair("auto"), scn_async,
                 scn_async_cli, scn_async_nocli]

    def safe(job):
        try:
            job()
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(safe, jobs))


# -------------------------------------------------------------------- tests

@pytest.mark.parametrize("name", [
    "test_plain", "test_marked", "test_marked_true", "test_marked_start",
    "test_off", "test_method", "test_mod_one"])
def test_sync_under_error_filter_passes(name):
    passed(scn_sync_error(), name)


def test_sync_under_error_filter_many_marked_tests():
    res = scn_sync_error()
    names = ["test_many[%d]" % i for i in range(60)]
    passed(res, *names)


def test_sync_under_error_filter_whole_run_green():
    res = scn_sync_error()
    assert res.rc == 0, res.out[-4000:]
    passed(res, "test_method_off", "test_mod_two")


def test_sync_under_error_filter_no_loop_warning_in_report():
    assert "no current event loop" not in scn_sync_error().out.lower()


@pytest.mark.parametrize("name", ["test_plain", "test_marked"])
def test_ini_filterwarnings_error(name):
    res = scn_ini_error()
    passed(res, name)


@needs_pa
@pytest.mark.parametrize("name", ["test_plain", "test_marked", "test_method"])
def test_auto_mode_sync(name):
    passed(scn_auto(), name)


@pytest.mark.parametrize("name", ["test_plain", "test_cli_on", "test_cli_off_marker"])
def test_cli_looptime_flag_sync(name):
    passed(scn_cli(), name)


@pytest.mark.parametrize("name", [
    "test_conftest_filter", "test_marker_filter", "test_module_filter",
    "test_class_filter"])
def test_filters_configured_elsewhere_with_custom_policy_fixture(name):
    passed(scn_filters(), name)


@pytest.mark.parametrize("scenario", [
    "strict",
    pytest.param("auto", marks=needs_pa),
    "custom"])
def test_off_tests_pass(scenario):
    plug, base = off_pair(scenario)
    passed(base, *OFF_TESTS)
    passed(plug, *OFF_TESTS)


@pytest.mark.parametrize("scenario", [
    "strict",
    pytest.param("auto", marks=needs_pa),
    "custom"])
def test_off_leaves_event_loop_state_untouched(scenario):
    plug, base = off_pair(scenario)
    assert set(base.snaps) == OFF_NAMES
    assert plug.snaps == base.snaps


@pytest.mark.parametrize("scenario", [
    "strict",
    pytest.param("auto", marks=needs_pa),
    "custom"])
def test_off_get_event_loop_behaves_as_without_looptime(scenario):
    plug, base = off_pair(scenario)
    assert base.probe is not None, base.out[-2000:]
    assert plug.probe == base.probe


def test_cli_no_looptime_passes():
    plug, base = cli_off_pair()
    passed(plug, *OFF_TESTS)


def test_cli_no_looptime_leaves_loop_state_untouched():
    plug, base = cli_off_pair()
    assert plug.snaps == base.snaps
    assert set(plug.snaps) == OFF_NAMES


def test_cli_no_looptime_get_event_loop_as_baseline():
    plug, base = cli_off_pair()
    assert plug.probe == base.probe


@pytest.mark.parametrize("flag", [False, True])
@pytest.mark.parametrize("name", ["test_unmarked", "test_marked", "test_off"])
def test_preexisting_loop_is_kept(flag, name):
    passed(scn_preloop(flag), name)


def test_user_deprecation_warnings_reported_by_default():
    res = scn_warn_default()
    passed(res, "test_user_plain", "test_user_marked", "test_empty_marked",
           "test_expected_warning", "test_ignored_by_user")
    assert "user-deprecation-plain" in res.out
    assert "user-deprecation-marked" in res.out


def test_looptime_warning_not_shown_with_default_filters():
    res = scn_warn_default()
    assert "no current event loop" not in res.out.lower()
    assert "ignored-one" not in res.out


def test_user_deprecation_warnings_still_fail_under_error():
    res = scn_warn_error()
    assert res.outcomes.get("test_user_plain") == "failed", res.out[-3000:]
    assert res.outcomes.get("test_user_marked") == "failed", res.out[-3000:]


def test_other_tests_unaffected_under_error_filter():
    res = scn_warn_error()
    passed(res, "test_empty_marked", "test_expected_warning", "test_ignored_by_user")
    assert "no current event loop" not in res.out.lower()


@needs_pa
@pytest.mark.parametrize("name", ["test_fast", "test_start", "test_real", "test_off_real"])
def test_async_time_behaviour_unchanged(name):
    passed(scn_async(), name)


@needs_pa
@pytest.mark.parametrize("name", ["test_cli_fast", "test_cli_off_real", "test_cli_start"])
def test_async_with_looptime_flag(name):
    passed(scn_async_cli(), name)


@needs_pa
def test_async_marked_but_disabled_on_command_line_uses_real_time():
    passed(scn_async_nocli(), "test_marked_but_cli_off")
