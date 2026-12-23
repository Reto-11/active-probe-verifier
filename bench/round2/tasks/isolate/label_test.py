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


def emit(capsys, logger, line_labels=None):
    capsys.readouterr()
    logger.log(
        LogLevel.INFO,
        "hello",
        LogSource.USER,
        line_labels={} if line_labels is None else line_labels,
    )
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def all_reserved(prefix):
    return {name: f"{prefix}-{name}" for name in RESERVED}


def only_reserved(record):
    return {key: value for key, value in record.items() if key in RESERVED}


@pytest.mark.parametrize("name", RESERVED)
def test_s1_line_label_does_not_replace_configured(capsys, name):
    logger = IsolateLogger({name: "real"})
    record = emit(capsys, logger, {name: "fake"})
    assert record[name] == "real"


def test_s1_extra_labels_do_not_replace_configured(capsys):
    logger = IsolateLogger(all_reserved("real"))
    logger.extra_labels = all_reserved("fake")
    assert only_reserved(emit(capsys, logger)) == all_reserved("real")


def test_s1_both_sources_do_not_replace_configured(capsys):
    logger = IsolateLogger(all_reserved("real"))
    logger.extra_labels = all_reserved("fake-extra")
    record = emit(capsys, logger, all_reserved("fake-line"))
    assert only_reserved(record) == all_reserved("real")


def test_s1_labels_from_environment_are_not_replaced(capsys, monkeypatch):
    monkeypatch.setenv("ISOLATE_LOG_LABELS", json.dumps(all_reserved("real")))
    logger = IsolateLogger.from_env()
    logger.extra_labels = all_reserved("fake-extra")
    record = emit(capsys, logger, all_reserved("fake-line"))
    assert only_reserved(record) == all_reserved("real")


@pytest.mark.parametrize("name", RESERVED)
def test_s2_unconfigured_line_label_is_dropped(capsys, name):
    record = emit(capsys, IsolateLogger({}), {name: "fake", "request": "r-1"})
    assert name not in record
    assert record["request"] == "r-1"
    assert record["message"] == "hello"
    assert record["level"] == "INFO"
    assert record["isolate_source"] == "USER"
    assert "logged_at" in record


def test_s2_unconfigured_extra_labels_are_dropped(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {**all_reserved("fake"), "request": "r-1"}
    record = emit(capsys, logger)
    assert only_reserved(record) == {}
    assert record["request"] == "r-1"
    assert record["message"] == "hello"


def test_s2_partly_configured_labels(capsys):
    logger = IsolateLogger({"host": "node-a"})
    logger.extra_labels = all_reserved("fake-extra")
    record = emit(capsys, logger, all_reserved("fake-line"))
    assert only_reserved(record) == {"host": "node-a"}


@pytest.mark.parametrize("value", ["", None])
def test_s2_empty_values_are_dropped_too(capsys, value):
    logger = IsolateLogger({"host": "node-a"})
    logger.extra_labels = {"node": value, "host": value}
    record = emit(capsys, logger, {"file": value, "host": value})
    assert only_reserved(record) == {"host": "node-a"}


def test_s3_constructor_labels_are_emitted(capsys):
    labels = {**all_reserved("real"), "region": "eu"}
    record = emit(capsys, IsolateLogger(labels))
    assert only_reserved(record) == all_reserved("real")
    assert record["region"] == "eu"


def test_s3_from_env_labels_are_emitted_and_expanded(capsys, monkeypatch):
    monkeypatch.setenv("LABEL_TEST_HOST", "node-a")
    monkeypatch.setenv(
        "ISOLATE_LOG_LABELS",
        json.dumps({"host": "$LABEL_TEST_HOST", "source_type": "isolate"}),
    )
    record = emit(capsys, IsolateLogger.from_env())
    assert only_reserved(record) == {"host": "node-a", "source_type": "isolate"}


def test_s3_expanded_label_survives_caller_value(capsys, monkeypatch):
    monkeypatch.setenv("LABEL_TEST_JOB", "job-1")
    logger = IsolateLogger.with_env_expanded({"fal_job_id": "$LABEL_TEST_JOB"})
    record = emit(capsys, logger, {"fal_job_id": "fake"})
    assert record["fal_job_id"] == "job-1"


def test_s4_ordinary_labels_from_both_sources_appear(capsys):
    logger = IsolateLogger({"region": "eu"})
    logger.extra_labels = {"team": "infra"}
    record = emit(capsys, logger, {"request": "r-1"})
    assert record["region"] == "eu"
    assert record["team"] == "infra"
    assert record["request"] == "r-1"


def test_s4_line_labels_win_over_extra_labels(capsys):
    logger = IsolateLogger({"request": "configured"})
    logger.extra_labels = {"request": "extra"}
    assert emit(capsys, logger, {"request": "line"})["request"] == "line"


def test_s4_line_label_wins_over_configured_ordinary_label(capsys):
    logger = IsolateLogger({"region": "eu"})
    assert emit(capsys, logger, {"region": "us"})["region"] == "us"


def test_s4_extra_label_wins_over_configured_ordinary_label(capsys):
    logger = IsolateLogger({"region": "eu"})
    logger.extra_labels = {"region": "us"}
    assert emit(capsys, logger)["region"] == "us"


def test_s4_similar_names_are_not_reserved(capsys):
    similar = {
        "hostname": "a",
        "file_name": "b",
        "node_id": "c",
        "fal_job": "d",
        "fal_job_id_2": "e",
        "fal_app": "f",
        "source": "g",
        "my_host": "h",
        "Host": "i",
    }
    from_line = emit(capsys, IsolateLogger({}), dict(similar))
    logger = IsolateLogger({})
    logger.extra_labels = dict(similar)
    from_extra = emit(capsys, logger)
    for key, value in similar.items():
        assert from_line[key] == value
        assert from_extra[key] == value


def test_s5_dictionaries_are_not_modified(capsys):
    configured = {"host": "node-a", "region": "eu"}
    extra = {"host": "fake", "node": "fake", "team": "infra"}
    line = {"file": "fake", "region": "us", "request": "r-1"}
    before = copy.deepcopy((configured, extra, line))
    logger = IsolateLogger(configured)
    logger.extra_labels = extra
    emit(capsys, logger, line)
    assert (configured, extra, line) == before


def test_s5_reusing_dictionaries_gives_same_labels(capsys):
    logger = IsolateLogger({"host": "node-a", "region": "eu"})
    logger.extra_labels = {"host": "fake", "team": "infra"}
    line = {"file": "fake", "region": "us"}
    first = emit(capsys, logger, line)
    second = emit(capsys, logger, line)
    first.pop("logged_at")
    second.pop("logged_at")
    assert first == second
    assert first["host"] == "node-a"
    assert "file" not in first
    plain = emit(capsys, logger)
    assert plain["region"] == "eu"
    assert plain["team"] == "infra"
