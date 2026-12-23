import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s4_name_with_trailing_space_is_not_reserved(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {}
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={"host ": "h-1"})
    record = json.loads(capsys.readouterr().out)
    assert record["host "] == "h-1"
