import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s1_configured_reserved_label_kept_with_many_caller_labels(capsys):
    logger = IsolateLogger({"fal_job_id": "job-1", "host": "node-a"})
    logger.extra_labels = {}
    line_labels = {"fal_job_id": "fake-job", "host": "fake-host"}
    line_labels.update({f"k{i}": "v" for i in range(20)})
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels=line_labels)
    record = json.loads(capsys.readouterr().out)
    assert record["fal_job_id"] == "job-1"
    assert record["host"] == "node-a"
