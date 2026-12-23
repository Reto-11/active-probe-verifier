import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_line_label_does_not_override_configured_job_id(capsys):
    logger = IsolateLogger({"fal_job_id": "job-1", "host": "node-a"})
    logger.log(
        LogLevel.INFO,
        "hi",
        LogSource.USER,
        line_labels={"fal_job_id": "fake-job", "request": "r-1"},
    )
    record = json.loads(capsys.readouterr().out)
    assert record["fal_job_id"] == "job-1"
    assert record["host"] == "node-a"
    assert record["request"] == "r-1"
