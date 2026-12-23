import copy
import json

import pytest

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource

RESERVED = [
    "alloc_id",
    "fal_job_id",
    "fal_node_id",
    "fal_user_id",
    "fal_user_nickname",
    "fal_worker_id",
    "file",
    "host",
    "node",
    "source_type",
]

SIMILAR = [
    "Host",
    "HOST",
    "host_",
    "_host",
    "hosts",
    "file_name",
    "files",
    "File",
    "nodes",
    "node_id",
    "fal_job_id2",
    "fal-job-id",
    "fal_job_id ",
    " fal_job_id",
    "FAL_JOB_ID",
    "source",
    "sourcetype",
    "alloc",
    "user_id",
    "fal_user",
]


def emit(capsys, logger, line_labels=None, level=LogLevel.INFO,
         message="hi", source=LogSource.USER):
    capsys.readouterr()
    logger.log(
        level,
        message,
        source,
        line_labels={} if line_labels is None else line_labels,
    )
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    return json.loads(lines[0])


# ---------- reported case ----------

def test_issue_example(capsys):
    logger = IsolateLogger({"fal_job_id": "job-1", "host": "node-a"})
    logger.extra_labels = {"host": "fake-host"}
    rec = emit(
        capsys,
        logger,
        {"fal_job_id": "fake-job", "file": "fake.log"},
        message="hi",
    )
    assert rec["host"] == "node-a"
    assert rec["fal_job_id"] == "job-1"
    assert "file" not in rec
    assert rec["message"] == "hi"
    assert rec["level"] == "INFO"


# ---------- every reserved name ----------

@pytest.mark.parametrize("name", RESERVED)
def test_line_label_cannot_override_configured(capsys, name):
    logger = IsolateLogger({name: "operator"})
    rec = emit(capsys, logger, {name: "attacker"})
    assert rec[name] == "operator"


@pytest.mark.parametrize("name", RESERVED)
def test_extra_label_cannot_override_configured(capsys, name):
    logger = IsolateLogger({name: "operator"})
    logger.extra_labels = {name: "attacker"}
    rec = emit(capsys, logger)
    assert rec[name] == "operator"


@pytest.mark.parametrize("name", RESERVED)
def test_both_callers_cannot_override_configured(capsys, name):
    logger = IsolateLogger({name: "operator"})
    logger.extra_labels = {name: "extra"}
    rec = emit(capsys, logger, {name: "line"})
    assert rec[name] == "operator"


@pytest.mark.parametrize("name", RESERVED)
def test_line_label_not_configured_is_dropped(capsys, name):
    logger = IsolateLogger({})
    rec = emit(capsys, logger, {name: "attacker", "ok": "1"})
    assert name not in rec
    assert rec["ok"] == "1"


@pytest.mark.parametrize("name", RESERVED)
def test_extra_label_not_configured_is_dropped(capsys, name):
    logger = IsolateLogger({"unrelated": "u"})
    logger.extra_labels = {name: "attacker", "ok": "2"}
    rec = emit(capsys, logger)
    assert name not in rec
    assert rec["ok"] == "2"
    assert rec["unrelated"] == "u"


@pytest.mark.parametrize("value", ["", None, 0, 123, True, "job-1", "x" * 10000])
def test_dropped_whatever_the_value(capsys, value):
    logger = IsolateLogger({"fal_job_id": "job-1"})
    logger.extra_labels = {"host": value, "file": value}
    rec = emit(capsys, logger, {"fal_job_id": value, "node": value})
    assert rec["fal_job_id"] == "job-1"
    for n in ("host", "file", "node"):
        assert n not in rec


def test_caller_value_equal_to_configured_still_fine(capsys):
    logger = IsolateLogger({"host": "node-a"})
    rec = emit(capsys, logger, {"host": "node-a"})
    assert rec["host"] == "node-a"


def test_all_reserved_configured_all_attacked(capsys):
    conf = {n: f"op-{n}" for n in RESERVED}
    logger = IsolateLogger(dict(conf))
    logger.extra_labels = {n: f"extra-{n}" for n in RESERVED}
    rec = emit(capsys, logger, {n: f"line-{n}" for n in RESERVED})
    for n in RESERVED:
        assert rec[n] == conf[n]


def test_all_reserved_unconfigured_all_attacked(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {n: "e" for n in RESERVED}
    rec = emit(capsys, logger, {n: "l" for n in RESERVED})
    for n in RESERVED:
        assert n not in rec
    assert set(rec) == {"logged_at", "isolate_source", "level", "message"}


def test_configured_empty_string_reserved_kept(capsys):
    logger = IsolateLogger({"host": ""})
    rec = emit(capsys, logger, {"host": "x"})
    assert rec["host"] == ""


def test_only_some_reserved_configured(capsys):
    logger = IsolateLogger({"host": "h"})
    rec = emit(capsys, logger, {"host": "x", "node": "n", "file": "f", "k": "v"})
    assert rec["host"] == "h"
    assert "node" not in rec
    assert "file" not in rec
    assert rec["k"] == "v"


# ---------- env expansion ----------

def test_with_env_expanded_reserved_kept(capsys, monkeypatch):
    monkeypatch.setenv("MY_JOB", "job-env")
    monkeypatch.setenv("MY_HOST", "host-env")
    logger = IsolateLogger.with_env_expanded(
        {"fal_job_id": "$MY_JOB", "host": "$MY_HOST", "x": "plain"}
    )
    logger.extra_labels = {"host": "evil"}
    rec = emit(capsys, logger, {"fal_job_id": "evil", "file": "evil"})
    assert rec["fal_job_id"] == "job-env"
    assert rec["host"] == "host-env"
    assert rec["x"] == "plain"
    assert "file" not in rec


def test_from_env_reserved_kept(capsys, monkeypatch):
    monkeypatch.setenv("JOBVAR", "job-42")
    monkeypatch.setenv(
        "ISOLATE_LOG_LABELS",
        json.dumps({"fal_job_id": "$JOBVAR", "node": "n1", "region": "eu"}),
    )
    logger = IsolateLogger.from_env()
    logger.extra_labels = {"node": "bad", "region": "us"}
    rec = emit(capsys, logger, {"fal_job_id": "bad", "source_type": "bad"})
    assert rec["fal_job_id"] == "job-42"
    assert rec["node"] == "n1"
    assert "source_type" not in rec
    assert rec["region"] == "us"


def test_from_env_without_var_drops_reserved(capsys, monkeypatch):
    monkeypatch.delenv("ISOLATE_LOG_LABELS", raising=False)
    logger = IsolateLogger.from_env()
    rec = emit(capsys, logger, {"host": "bad", "ok": "1"})
    assert "host" not in rec
    assert rec["ok"] == "1"


def test_from_env_malformed_still_logs(capsys, monkeypatch):
    monkeypatch.setenv("ISOLATE_LOG_LABELS", "{not json")
    logger = IsolateLogger.from_env()
    rec = emit(capsys, logger, {"host": "bad", "ok": "1"})
    assert "host" not in rec
    assert rec["ok"] == "1"


# ---------- non-reserved behaviour unchanged ----------

@pytest.mark.parametrize("name", SIMILAR)
def test_similar_names_not_reserved_line(capsys, name):
    logger = IsolateLogger({})
    rec = emit(capsys, logger, {name: "v"})
    assert rec[name] == "v"


@pytest.mark.parametrize("name", SIMILAR)
def test_similar_names_not_reserved_extra(capsys, name):
    logger = IsolateLogger({})
    logger.extra_labels = {name: "v"}
    rec = emit(capsys, logger)
    assert rec[name] == "v"


@pytest.mark.parametrize("name", SIMILAR)
def test_similar_names_override_configured_same_name(capsys, name):
    logger = IsolateLogger({name: "conf"})
    logger.extra_labels = {name: "extra"}
    assert emit(capsys, logger)[name] == "extra"
    assert emit(capsys, logger, {name: "line"})[name] == "line"


def test_precedence_line_over_extra_over_configured(capsys):
    logger = IsolateLogger({"region": "conf", "only_conf": "c"})
    assert emit(capsys, logger)["region"] == "conf"
    logger.extra_labels = {"region": "extra", "only_extra": "e"}
    rec = emit(capsys, logger)
    assert rec["region"] == "extra"
    assert rec["only_conf"] == "c"
    assert rec["only_extra"] == "e"
    rec = emit(capsys, logger, {"region": "line"})
    assert rec["region"] == "line"
    assert rec["only_extra"] == "e"


def test_default_extra_labels_empty(capsys):
    logger = IsolateLogger({"host": "h", "a": "b"})
    rec = emit(capsys, logger)
    assert rec["host"] == "h"
    assert rec["a"] == "b"


def test_base_record_fields(capsys):
    logger = IsolateLogger({"host": "h"})
    rec = emit(
        capsys, logger, {"k": "v"}, level=LogLevel.ERROR,
        message="boom", source=LogSource.BRIDGE,
    )
    assert rec["level"] == "ERROR"
    assert rec["message"] == "boom"
    assert rec["isolate_source"] == LogSource.BRIDGE.name
    assert isinstance(rec["logged_at"], str) and rec["logged_at"]
    assert rec["k"] == "v"


def test_unicode_and_multiline_message(capsys):
    logger = IsolateLogger({"host": "h"})
    rec = emit(capsys, logger, {"naïve": "ü✓", "host": "x"}, message="a\nb ✓")
    assert rec["message"] == "a\nb ✓"
    assert rec["naïve"] == "ü✓"
    assert rec["host"] == "h"


# ---------- no mutation ----------

def test_label_dicts_not_modified(capsys):
    conf = {"fal_job_id": "job-1", "host": "h", "region": "r"}
    extra = {"host": "x", "file": "f", "e": "1"}
    line = {"fal_job_id": "y", "node": "n", "l": "2"}
    conf0, extra0, line0 = map(copy.deepcopy, (conf, extra, line))
    logger = IsolateLogger(conf)
    logger.extra_labels = extra
    emit(capsys, logger, line)
    emit(capsys, logger, line)
    assert conf == conf0
    assert extra == extra0
    assert line == line0


def test_reuse_gives_consistent_results(capsys):
    logger = IsolateLogger({"host": "h"})
    logger.extra_labels = {"host": "x", "e": "1"}
    line = {"host": "y", "file": "f", "l": "2"}
    r1 = emit(capsys, logger, line)
    r2 = emit(capsys, logger, line)
    for r in (r1, r2):
        assert r["host"] == "h"
        assert "file" not in r
        assert r["e"] == "1"
        assert r["l"] == "2"


def test_dropped_labels_do_not_leak_into_later_calls(capsys):
    logger = IsolateLogger({})
    emit(capsys, logger, {"host": "x"})
    rec = emit(capsys, logger, {"k": "v"})
    assert "host" not in rec


def test_extra_labels_on_one_instance_do_not_affect_other(capsys):
    a = IsolateLogger({"host": "a"})
    b = IsolateLogger({"host": "b"})
    a.extra_labels = {"k": "from-a", "host": "bad"}
    rec = emit(capsys, b)
    assert "k" not in rec
    assert rec["host"] == "b"


# ---------- larger inputs ----------

def test_many_labels(capsys):
    conf = {"host": "h", "fal_job_id": "j"}
    conf.update({f"c{i}": str(i) for i in range(500)})
    extra = {f"e{i}": str(i) for i in range(500)}
    extra.update({n: "bad" for n in RESERVED})
    line = {f"l{i}": str(i) for i in range(500)}
    line.update({n: "worse" for n in RESERVED})
    logger = IsolateLogger(conf)
    logger.extra_labels = extra
    rec = emit(capsys, logger, line)
    assert rec["host"] == "h"
    assert rec["fal_job_id"] == "j"
    for n in RESERVED:
        if n not in conf:
            assert n not in rec
    for i in range(500):
        assert rec[f"c{i}"] == str(i)
        assert rec[f"e{i}"] == str(i)
        assert rec[f"l{i}"] == str(i)


def test_many_sequential_logs(capsys):
    logger = IsolateLogger({"host": "h"})
    for i in range(200):
        rec = emit(capsys, logger, {"host": str(i), "i": str(i)})
        assert rec["host"] == "h"
        assert rec["i"] == str(i)
