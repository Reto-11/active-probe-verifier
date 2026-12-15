"""Behavioural verifier for pytest issue 9877 (caplog.get_records vs caplog.clear).

Only public caplog behaviour is used: records, get_records, clear, text,
messages, record_tuples, set_level, at_level.  Lists are always re-fetched
after every operation; nothing is assumed about list identity.
"""
import logging
import random

import pytest

pytest_plugins = ["pytester"]

BASE = "bv9877"
LOGGERS = [BASE, BASE + ".alpha", BASE + ".alpha.deep", BASE + ".beta"]
LEVELS = [logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL]


def _msgs(records):
    return [r.getMessage() for r in records]


def _check(caplog, expected):
    """expected: list of (logger_name, levelno, message) since the last clear."""
    call = caplog.get_records("call")
    recs = caplog.records
    assert len(call) == len(recs) == len(expected)
    assert list(call) == list(recs)  # same record objects, same order
    assert _msgs(call) == [e[2] for e in expected]
    assert [(r.name, r.levelno, r.getMessage()) for r in call] == expected
    assert caplog.record_tuples == expected
    assert caplog.messages == [e[2] for e in expected]
    text = caplog.text
    for e in expected:
        assert e[2] in text


def _run(caplog, ops, check_each):
    """ops: 'C' for clear, or (logger_index, level_index, message)."""
    caplog.set_level(logging.DEBUG, logger=BASE)
    expected = []
    gone = []
    if check_each:
        _check(caplog, expected)
    for op in ops:
        if op == "C":
            caplog.clear()
            gone.extend(expected)
            expected = []
        else:
            li, lv, msg = op
            name = LOGGERS[li % len(LOGGERS)]
            level = LEVELS[lv % len(LEVELS)]
            logging.getLogger(name).log(level, "%s", msg)
            expected.append((name, level, msg))
        if check_each:
            _check(caplog, expected)
    _check(caplog, expected)
    text = caplog.text
    live = [e[2] for e in expected]
    for e in gone:
        if e[2] in live:
            continue
        assert e[2] not in text
        assert e[2] not in _msgs(caplog.get_records("call"))


def L(i, tag):
    return (i, i + 1, "<m_%s_%d>" % (tag, i))


SCRIPTS = {
    "log_clear": [L(0, "a"), "C"],
    "log_clear_log": [L(0, "a"), "C", L(1, "b")],
    "clear_first": ["C", L(2, "a")],
    "clear_only": ["C"],
    "double_clear": [L(0, "a"), "C", "C", L(1, "b")],
    "clear_first_twice": ["C", "C", L(0, "a"), L(1, "b")],
    "two_cycles": [L(0, "a"), "C", L(1, "b"), "C", L(2, "c")],
    "three_cycles": [L(0, "a"), "C", L(1, "b"), "C", L(2, "c"), "C", L(3, "d")],
    "many_before": [L(0, "a"), L(1, "a"), L(2, "a"), L(3, "a"), "C", L(4, "b")],
    "many_after": [L(0, "a"), "C", L(1, "b"), L(2, "b"), L(3, "b"), L(4, "b"), L(5, "b")],
    "many_both": [L(i, "a") for i in range(6)] + ["C"] + [L(i, "b") for i in range(7)],
    "end_with_clear": [L(0, "a"), "C", L(1, "b"), L(2, "b"), "C"],
    "same_msg": [(0, 1, "same"), "C", (0, 1, "same"), (0, 1, "same")],
    "five_cycles": sum(([L(i, "x"), L(i + 1, "y"), "C"] for i in range(5)), []) + [L(9, "z")],
    "no_clear": [L(0, "a"), L(1, "a"), L(2, "a")],
}


@pytest.mark.parametrize("each", [True, False], ids=["each", "final"])
@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_script(caplog, name, each):
    _run(caplog, SCRIPTS[name], each)


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_seeded_sequence(caplog, seed):
    rng = random.Random(9877 + seed)
    ops = []
    for i in range(40):
        if rng.random() < 0.25:
            ops.append("C")
        else:
            ops.append((rng.randrange(4), rng.randrange(5), "<r%d_%d>" % (seed, i)))
    _run(caplog, ops, check_each=(seed % 2 == 0))


def test_issue_scenario(caplog):
    """The reproducer from the issue, with different messages."""

    def verify():
        assert caplog.get_records("call") == caplog.records

    caplog.set_level(logging.WARNING)
    verify()
    logging.warning("issue_one")
    verify()
    assert _msgs(caplog.get_records("call")) == ["issue_one"]
    caplog.clear()
    verify()
    assert caplog.get_records("call") == []
    logging.warning("issue_two")
    verify()
    assert _msgs(caplog.get_records("call")) == ["issue_two"]


def test_root_logger_module_functions(caplog):
    caplog.set_level(logging.INFO)
    logging.info("root_a")
    logging.error("root_b")
    caplog.clear()
    assert caplog.get_records("call") == []
    logging.critical("root_c")
    logging.info("root_d")
    assert _msgs(caplog.get_records("call")) == ["root_c", "root_d"]
    assert caplog.get_records("call") == caplog.records


def test_never_read_before_clear(caplog):
    """get_records is called for the first time only after clear + new logs."""
    lg = logging.getLogger(BASE + ".alpha")
    caplog.set_level(logging.DEBUG, logger=BASE)
    lg.debug("old1")
    lg.debug("old2")
    caplog.clear()
    lg.debug("new1")
    lg.error("new2")
    lg.info("new3")
    assert _msgs(caplog.get_records("call")) == ["new1", "new2", "new3"]
    assert caplog.get_records("call") == caplog.records


def test_only_records_read_between(caplog):
    lg = logging.getLogger(BASE)
    caplog.set_level(logging.DEBUG, logger=BASE)
    lg.info("p")
    assert len(caplog.records) == 1
    caplog.clear()
    assert caplog.records == []
    lg.info("q")
    assert len(caplog.records) == 1
    lg.info("r")
    assert _msgs(caplog.get_records("call")) == ["q", "r"]


def test_at_level_around_clear(caplog):
    lg = logging.getLogger(BASE + ".beta")
    with caplog.at_level(logging.DEBUG, logger=BASE + ".beta"):
        lg.debug("in1")
        assert _msgs(caplog.get_records("call")) == ["in1"]
        caplog.clear()
        assert caplog.get_records("call") == []
        lg.debug("in2")
        assert _msgs(caplog.get_records("call")) == ["in2"]
    with caplog.at_level(logging.INFO, logger=BASE + ".beta"):
        lg.debug("filtered")
        lg.info("in3")
    assert _msgs(caplog.get_records("call")) == ["in2", "in3"]
    assert caplog.get_records("call") == caplog.records
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger=BASE + ".beta"):
        lg.warning("filtered2")
        lg.error("in4")
    assert _msgs(caplog.get_records("call")) == ["in4"]
    assert caplog.get_records("call") == caplog.records


def test_clear_inside_nested_at_level(caplog):
    lg = logging.getLogger(BASE)
    with caplog.at_level(logging.INFO, logger=BASE):
        lg.info("o1")
        with caplog.at_level(logging.DEBUG, logger=BASE):
            lg.debug("o2")
            caplog.clear()
            lg.debug("o3")
        lg.debug("dropped")
        lg.info("o4")
    assert _msgs(caplog.get_records("call")) == ["o3", "o4"]
    assert caplog.record_tuples == [(BASE, logging.DEBUG, "o3"), (BASE, logging.INFO, "o4")]


def test_set_level_filtering_after_clear(caplog):
    lg = logging.getLogger(BASE + ".alpha")
    caplog.set_level(logging.WARNING, logger=BASE + ".alpha")
    lg.info("lo1")
    lg.warning("hi1")
    assert _msgs(caplog.get_records("call")) == ["hi1"]
    caplog.clear()
    lg.info("lo2")
    assert caplog.get_records("call") == []
    assert caplog.records == []
    lg.error("hi2")
    caplog.set_level(logging.DEBUG, logger=BASE + ".alpha")
    lg.debug("lo3")
    assert _msgs(caplog.get_records("call")) == ["hi2", "lo3"]
    assert caplog.get_records("call") == caplog.records


def test_text_and_messages_follow_clear(caplog):
    lg = logging.getLogger(BASE)
    caplog.set_level(logging.DEBUG, logger=BASE)
    lg.info("txt_before %d", 1)
    assert "txt_before 1" in caplog.text
    caplog.clear()
    assert caplog.text == ""
    assert caplog.messages == []
    assert caplog.record_tuples == []
    assert caplog.get_records("call") == []
    lg.warning("txt_after %s", "x")
    assert "txt_after x" in caplog.text
    assert "txt_before" not in caplog.text
    assert caplog.messages == ["txt_after x"]
    assert _msgs(caplog.get_records("call")) == ["txt_after x"]
    assert caplog.get_records("call")[0].levelname == "WARNING"


def test_exception_record_after_clear(caplog):
    lg = logging.getLogger(BASE)
    caplog.set_level(logging.DEBUG, logger=BASE)
    lg.info("pre")
    caplog.clear()
    try:
        raise ValueError("boom9877")
    except ValueError:
        lg.exception("oops")
    recs = caplog.get_records("call")
    assert _msgs(recs) == ["oops"]
    assert recs[0].exc_info is not None
    assert recs == caplog.records
    assert "boom9877" in caplog.text


def test_get_records_setup_untouched_without_fixture(caplog):
    lg = logging.getLogger(BASE)
    caplog.set_level(logging.DEBUG, logger=BASE)
    assert caplog.get_records("setup") == []
    lg.info("c1")
    caplog.clear()
    lg.info("c2")
    assert caplog.get_records("setup") == []
    assert _msgs(caplog.get_records("call")) == ["c2"]


# ---------------------------------------------------------------- inner runs

PRELUDE = """
import logging
import pytest

lg = logging.getLogger("bvinner")
lg.setLevel(logging.DEBUG)
other = logging.getLogger("bvinner.other")

def M(records):
    return [r.getMessage() for r in records]
"""


def _inner(pytester, body, **outcomes):
    pytester.makepyfile(PRELUDE + body)
    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(**outcomes)
    return result


def test_inner_phases_clear_in_call(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    other.warning("s2")
    yield
    lg.info("t1")
    assert M(caplog.get_records("setup")) == ["s1", "s2"]
    assert M(caplog.get_records("call")) == ["c3", "c4"]
    assert M(caplog.get_records("teardown")) == ["t1"]
    assert caplog.get_records("teardown") == caplog.records

def test_it(caplog, fx):
    assert caplog.get_records("call") == caplog.records == []
    lg.info("c1")
    other.error("c2")
    assert M(caplog.get_records("call")) == ["c1", "c2"]
    caplog.clear()
    assert caplog.get_records("call") == []
    assert M(caplog.get_records("setup")) == ["s1", "s2"]
    lg.debug("c3")
    other.critical("c4")
    assert M(caplog.get_records("call")) == ["c3", "c4"]
    assert caplog.get_records("call") == caplog.records
    assert M(caplog.get_records("setup")) == ["s1", "s2"]
""",
        passed=1,
    )


def test_inner_call_records_seen_in_teardown_after_trailing_clear(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    yield
    assert caplog.get_records("call") == []
    assert M(caplog.get_records("setup")) == ["s1"]
    lg.info("t1")
    lg.info("t2")
    assert M(caplog.get_records("teardown")) == ["t1", "t2"]
    assert caplog.get_records("call") == []

def test_it(caplog, fx):
    lg.info("c1")
    lg.info("c2")
    caplog.clear()
    assert caplog.get_records("call") == []
""",
        passed=1,
    )


def test_inner_clear_in_setup(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    lg.info("s2")
    assert M(caplog.get_records("setup")) == ["s1", "s2"]
    caplog.clear()
    assert caplog.get_records("setup") == caplog.records == []
    lg.warning("s3")
    assert M(caplog.get_records("setup")) == ["s3"]
    assert caplog.get_records("setup") == caplog.records
    yield
    assert M(caplog.get_records("setup")) == ["s3"]
    assert M(caplog.get_records("call")) == ["c2"]

def test_it(caplog, fx):
    assert M(caplog.get_records("setup")) == ["s3"]
    assert caplog.get_records("call") == caplog.records == []
    lg.info("c1")
    caplog.clear()
    lg.info("c2")
    assert M(caplog.get_records("call")) == ["c2"]
    assert caplog.get_records("call") == caplog.records
    assert M(caplog.get_records("setup")) == ["s3"]
""",
        passed=1,
    )


def test_inner_clear_in_teardown(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    yield
    lg.info("t1")
    assert M(caplog.get_records("teardown")) == ["t1"]
    caplog.clear()
    assert caplog.get_records("teardown") == caplog.records == []
    assert M(caplog.get_records("call")) == ["c1", "c2"]
    assert M(caplog.get_records("setup")) == ["s1"]
    lg.error("t2")
    lg.error("t3")
    assert M(caplog.get_records("teardown")) == ["t2", "t3"]
    assert caplog.get_records("teardown") == caplog.records
    assert M(caplog.get_records("call")) == ["c1", "c2"]
    assert M(caplog.get_records("setup")) == ["s1"]

def test_it(caplog, fx):
    lg.info("c1")
    lg.info("c2")
    assert M(caplog.get_records("call")) == ["c1", "c2"]
""",
        passed=1,
    )


def test_inner_clear_in_every_phase(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    caplog.clear()
    caplog.clear()
    lg.info("s2")
    yield
    lg.info("t1")
    caplog.clear()
    lg.info("t2")
    caplog.clear()
    lg.info("t3")
    assert M(caplog.get_records("setup")) == ["s2"]
    assert M(caplog.get_records("call")) == ["c3", "c4"]
    assert M(caplog.get_records("teardown")) == ["t3"]
    assert caplog.get_records("teardown") == caplog.records

def test_it(caplog, fx):
    lg.info("c1")
    caplog.clear()
    lg.info("c2")
    caplog.clear()
    lg.info("c3")
    lg.info("c4")
    assert M(caplog.get_records("setup")) == ["s2"]
    assert M(caplog.get_records("call")) == ["c3", "c4"]
    assert caplog.get_records("call") == caplog.records
""",
        passed=1,
    )


def test_inner_two_fixtures_share_caplog(pytester):
    _inner(
        pytester,
        """
@pytest.fixture
def first(caplog):
    lg.info("f1")
    caplog.clear()
    yield
    assert M(caplog.get_records("call")) == ["c2"]
    lg.info("f_td")
    assert M(caplog.get_records("teardown")) == ["g_td", "f_td"]

@pytest.fixture
def second(caplog, first):
    assert caplog.get_records("setup") == []
    lg.info("g1")
    assert M(caplog.get_records("setup")) == ["g1"]
    yield
    lg.info("g_td")

def test_it(second, caplog):
    assert M(caplog.get_records("setup")) == ["g1"]
    lg.info("c1")
    caplog.clear()
    lg.info("c2")
    assert M(caplog.get_records("call")) == ["c2"]
    assert caplog.get_records("call") == caplog.records
""",
        passed=1,
    )


def test_inner_several_tests_one_session(pytester):
    _inner(
        pytester,
        """
@pytest.fixture(autouse=True)
def fx(caplog, request):
    lg.info("setup_" + request.node.name)
    yield
    assert M(caplog.get_records("setup")) == ["setup_" + request.node.name]
    assert M(caplog.get_records("call")) == request.node.expected_call

def test_a(caplog, request):
    lg.info("a1")
    caplog.clear()
    lg.info("a2")
    assert M(caplog.get_records("call")) == ["a2"]
    request.node.expected_call = ["a2"]

def test_b(caplog, request):
    assert caplog.get_records("call") == caplog.records == []
    lg.info("b1")
    lg.info("b2")
    assert M(caplog.get_records("call")) == ["b1", "b2"]
    request.node.expected_call = ["b1", "b2"]

def test_c(caplog, request):
    caplog.clear()
    lg.info("c1")
    caplog.clear()
    lg.info("c2")
    lg.info("c3")
    assert M(caplog.get_records("call")) == ["c2", "c3"]
    assert caplog.get_records("call") == caplog.records
    request.node.expected_call = ["c2", "c3"]

@pytest.mark.parametrize("n", [0, 1, 4])
def test_d(caplog, request, n):
    for i in range(n):
        lg.info("pre%d", i)
    caplog.clear()
    assert caplog.get_records("call") == []
    for i in range(n):
        lg.info("post%d", i)
    want = ["post%d" % i for i in range(n)]
    assert M(caplog.get_records("call")) == want
    request.node.expected_call = want

def test_e(caplog, request):
    lg.info("e1")
    assert M(caplog.get_records("call")) == ["e1"]
    request.node.expected_call = ["e1"]
""",
        passed=7,
    )


def test_inner_report_shows_post_clear_log(pytester):
    result = _inner(
        pytester,
        """
def test_fails(caplog):
    lg.warning("before_clear_msg")
    caplog.clear()
    lg.warning("after_clear_msg")
    assert M(caplog.get_records("call")) == ["after_clear_msg"]
    assert 0, "intended"
""",
        failed=1,
    )
    result.stdout.fnmatch_lines(["*Captured log call*", "*after_clear_msg*"])
    result.stdout.fnmatch_lines(["*intended*"])


def test_inner_regression_no_clear(pytester):
    """Works before the fix and must keep working."""
    _inner(
        pytester,
        """
@pytest.fixture
def fx(caplog):
    lg.info("s1")
    assert caplog.get_records("setup") == caplog.records
    yield
    lg.info("t1")
    assert M(caplog.get_records("setup")) == ["s1"]
    assert M(caplog.get_records("call")) == ["c1", "c2"]
    assert M(caplog.get_records("teardown")) == ["t1"]
    assert caplog.get_records("teardown") == caplog.records

def test_it(caplog, fx):
    lg.info("c1")
    other.error("c2")
    assert M(caplog.get_records("setup")) == ["s1"]
    assert M(caplog.get_records("call")) == ["c1", "c2"]
    assert caplog.get_records("call") == caplog.records
    assert caplog.record_tuples == [("bvinner", 20, "c1"), ("bvinner.other", 40, "c2")]
    assert "c1" in caplog.text and "c2" in caplog.text

def test_levels_restored(caplog):
    assert other.level == 0
    caplog.set_level(logging.ERROR, logger="bvinner.other")
    other.warning("no")
    other.error("yes")
    assert M(caplog.get_records("call")) == ["yes"]

def test_levels_restored_2(caplog):
    assert other.level == 0
    other.warning("w")
    assert M(caplog.get_records("call")) == ["w"]
""",
        passed=3,
    )
