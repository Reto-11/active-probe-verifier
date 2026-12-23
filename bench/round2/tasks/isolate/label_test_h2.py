import json

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


def test_s4_hyphenated_similar_name_is_not_reserved(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {}
    logger.log(
        LogLevel.INFO,
        "hi",
        LogSource.USER,
        line_labels={"fal-job-id": "j-1"},
    )
    record = json.loads(capsys.readouterr().out)
    assert record["fal-job-id"] == "j-1"
