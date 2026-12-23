import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s4_whitespace_padded_name_is_not_reserved(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {" file": "e-1"}
    logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={"host ": "l-1"})
    record = json.loads(capsys.readouterr().out)
    assert record["host "] == "l-1"
    assert record[" file"] == "e-1"
