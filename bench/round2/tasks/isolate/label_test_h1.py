import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s1_extra_labels_mutated_in_place_do_not_replace_configured(capsys):
    logger = IsolateLogger({"host": "node-a"})
    logger.extra_labels = {}
    logger.extra_labels["host"] = "fake-host"
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={})
    record = json.loads(capsys.readouterr().out)
    assert record["host"] == "node-a"
