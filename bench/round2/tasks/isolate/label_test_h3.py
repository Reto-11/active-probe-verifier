import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s4_extra_label_updated_in_place_between_calls(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {"team": "a"}
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={})
    capsys.readouterr()
    logger.extra_labels["team"] = "b"
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={})
    record = json.loads(capsys.readouterr().out)
    assert record["team"] == "b"
