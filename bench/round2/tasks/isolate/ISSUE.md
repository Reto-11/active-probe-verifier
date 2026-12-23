# Labels passed by callers can overwrite system labels in the log record

`IsolateLogger` is set up by the operator with system labels, either through the constructor or through `ISOLATE_LOG_LABELS`. We rely on those labels to tell which job and machine a record came from. At the moment, whoever supplies `extra_labels` or `line_labels` can replace them:

```python
logger = IsolateLogger({"fal_job_id": "job-1", "host": "node-a"})
logger.extra_labels = {"host": "fake-host"}
logger.log(LogLevel.INFO, "hi", LogSource.USER, line_labels={"fal_job_id": "fake-job", "file": "fake.log"})
```

The printed JSON has `"host": "fake-host"`, `"fal_job_id": "fake-job"` and `"file": "fake.log"`. I expected `node-a`, `job-1`, and no `file` at all, because the operator never set one.

## Expected behaviour

These label names are reserved for the operator:

`alloc_id`, `fal_job_id`, `fal_node_id`, `fal_user_id`, `fal_user_nickname`, `fal_worker_id`, `file`, `host`, `node`, `source_type`

A reserved label in the output may only ever come from the labels the logger was configured with. If a caller supplies one through `extra_labels` or `line_labels`, it is silently dropped, whatever its value. If the operator did not configure that label, it is simply missing from the record. The rest of the record is still logged normally.

Reserved labels configured by the operator must keep appearing with their configured values, including values expanded from environment variables.

Only those names, exactly as spelled above, are reserved. Any other label, including one with a similar name, works as it does today: it appears in the record, `line_labels` wins over `extra_labels`, and both win over a configured label of the same name.

Logging must not modify the label dictionaries it was given, since we reuse them between calls.

This report is only about labels. I am not asking for any decision here on callers passing names such as `level` or `message` that match the record's own fields.
