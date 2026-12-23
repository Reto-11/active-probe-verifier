import json

import pytest

from isolate.logger import IsolateLogger
from isolate.logs import LogLevel, LogSource


RESERVED = [
    'alloc_id',
    'fal_job_id',
    'fal_node_id',
    'fal_user_id',
    'fal_user_nickname',
    'fal_worker_id',
    'file',
    'host',
    'node',
    'source_type',
]

SIMILAR = [
    'Host',
    'HOST',
    'hostname',
    'host_',
    'fal_job',
    'fal_job_id_2',
    'files',
    'source',
    'source_types',
    'node_name',
]


def _log(logger, line=None, msg='hi'):
    logger.log(
        LogLevel.INFO,
        msg,
        LogSource.USER,
        line_labels=line if line is not None else {},
    )


def _records(capsys):
    out = capsys.readouterr().out
    return [json.loads(l) for l in out.splitlines() if l.strip()]


def _one(capsys):
    recs = _records(capsys)
    assert len(recs) == 1
    return recs[0]


def _apply(logger, channel, labels_extra, labels_line):
    if channel in ('extra', 'both'):
        logger.extra_labels = dict(labels_extra)
    else:
        logger.extra_labels = {}
    line = dict(labels_line) if channel in ('line', 'both') else {}
    return line


@pytest.mark.parametrize('channel', ['extra', 'line', 'both'])
def test_s1_all_reserved_configured_not_replaced(capsys, channel):
    config = {name: 'cfg-' + name for name in RESERVED}
    logger = IsolateLogger(dict(config))
    line = _apply(
        logger,
        channel,
        {name: 'extra-' + name for name in RESERVED},
        {name: 'line-' + name for name in RESERVED},
    )
    _log(logger, line)
    record = _one(capsys)
    for name in RESERVED:
        assert record[name] == 'cfg-' + name


@pytest.mark.parametrize('name', RESERVED)
def test_s1_each_reserved_name_kept_against_line_and_extra(capsys, name):
    logger = IsolateLogger({name: 'configured', 'team': 'core'})
    logger.extra_labels = {name: 'from-extra', 'x': '1'}
    _log(logger, {name: 'from-line', 'y': '2'})
    record = _one(capsys)
    assert record[name] == 'configured'
    assert record['team'] == 'core'
    assert record['x'] == '1'
    assert record['y'] == '2'


@pytest.mark.parametrize('value', [0, None, ''])
def test_s1_non_string_or_empty_caller_value_ignored(capsys, value):
    logger = IsolateLogger({'host': 'node-a', 'fal_job_id': 'job-1'})
    logger.extra_labels = {'host': value}
    _log(logger, {'fal_job_id': value})
    record = _one(capsys)
    assert record['host'] == 'node-a'
    assert record['fal_job_id'] == 'job-1'


@pytest.mark.parametrize('channel', ['extra', 'line', 'both'])
def test_s2_unconfigured_reserved_dropped(capsys, channel):
    logger = IsolateLogger({})
    extra = {name: 'e' for name in RESERVED}
    extra['request'] = 'r-e'
    line_src = {name: 'l' for name in RESERVED}
    line_src['trace'] = 't-1'
    line = _apply(logger, channel, extra, line_src)
    _log(logger, line, msg='still here')
    record = _one(capsys)
    for name in RESERVED:
        assert name not in record
    assert record['message'] == 'still here'
    assert record['level'] == 'INFO'
    assert record['isolate_source'] == 'USER'
    if channel in ('extra', 'both'):
        assert record['request'] == 'r-e'
    if channel in ('line', 'both'):
        assert record['trace'] == 't-1'


def test_s2_each_unconfigured_name_dropped_with_odd_values(capsys):
    logger = IsolateLogger({'team': 'core'})
    for name in RESERVED:
        for value in ['x', '', None, 5]:
            logger.extra_labels = {name: value}
            _log(logger, {name: value, 'k': 'v'})
            record = _one(capsys)
            assert name not in record
            assert record['team'] == 'core'
            assert record['k'] == 'v'


def test_s2_partial_configuration(capsys):
    logger = IsolateLogger({'host': 'node-a'})
    logger.extra_labels = {'file': 'fake.log'}
    _log(logger, {'host': 'fake-host', 'fal_job_id': 'fake-job', 'request': 'r-1'})
    record = _one(capsys)
    assert record['host'] == 'node-a'
    assert 'file' not in record
    assert 'fal_job_id' not in record
    assert record['request'] == 'r-1'


def test_s2_from_env_without_labels(capsys, monkeypatch):
    monkeypatch.delenv('ISOLATE_LOG_LABELS', raising=False)
    logger = IsolateLogger.from_env()
    logger.extra_labels = {'node': 'fake-node'}
    _log(logger, {'fal_job_id': 'fake-job', 'request': 'r-1'})
    record = _one(capsys)
    assert 'node' not in record
    assert 'fal_job_id' not in record
    assert record['request'] == 'r-1'
    assert record['message'] == 'hi'


def test_s3_from_env_reserved_kept(capsys, monkeypatch):
    monkeypatch.setenv(
        'ISOLATE_LOG_LABELS',
        json.dumps({'fal_job_id': 'job-9', 'node': 'n1', 'team': 'core'}),
    )
    logger = IsolateLogger.from_env()
    logger.extra_labels = {'node': 'fake'}
    _log(logger, {'fal_job_id': 'fake', 'file': 'fake.log'})
    record = _one(capsys)
    assert record['fal_job_id'] == 'job-9'
    assert record['node'] == 'n1'
    assert record['team'] == 'core'
    assert 'file' not in record


def test_s3_with_env_expanded_reserved_kept(capsys, monkeypatch):
    monkeypatch.setenv('S3_TEST_HOST_VAR', 'node-z')
    logger = IsolateLogger.with_env_expanded(
        {'host': '$S3_TEST_HOST_VAR', 'fal_worker_id': 'w-1'}
    )
    logger.extra_labels = {'host': 'fake-host'}
    _log(logger, {'host': 'fake2', 'fal_worker_id': 'fake-w'})
    record = _one(capsys)
    assert record['host'] == 'node-z'
    assert record['fal_worker_id'] == 'w-1'


def test_s3_from_env_with_expansion(capsys, monkeypatch):
    monkeypatch.setenv('S3_TEST_ALLOC_VAR', 'alloc-7')
    monkeypatch.setenv(
        'ISOLATE_LOG_LABELS',
        json.dumps({'alloc_id': '$S3_TEST_ALLOC_VAR', 'source_type': 'gpu'}),
    )
    logger = IsolateLogger.from_env()
    logger.extra_labels = {'alloc_id': 'fake', 'source_type': 'fake'}
    _log(logger, {'alloc_id': 'fake2'})
    record = _one(capsys)
    assert record['alloc_id'] == 'alloc-7'
    assert record['source_type'] == 'gpu'


def test_s3_configured_reserved_appear_without_caller_labels(capsys):
    config = {name: 'v-' + name for name in RESERVED}
    logger = IsolateLogger(dict(config))
    logger.extra_labels = {}
    _log(logger, {})
    record = _one(capsys)
    for name in RESERVED:
        assert record[name] == 'v-' + name


def test_s3_empty_configured_value_kept(capsys):
    logger = IsolateLogger({'fal_user_nickname': '', 'fal_user_id': 'u-1'})
    logger.extra_labels = {'fal_user_nickname': 'mallory'}
    _log(logger, {'fal_user_nickname': 'eve', 'fal_user_id': 'u-2'})
    record = _one(capsys)
    assert record['fal_user_nickname'] == ''
    assert record['fal_user_id'] == 'u-1'


def test_s4_similar_names_appear_when_unconfigured(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {name: 'e-' + name for name in SIMILAR[:5]}
    _log(logger, {name: 'l-' + name for name in SIMILAR[5:]})
    record = _one(capsys)
    for name in SIMILAR[:5]:
        assert record[name] == 'e-' + name
    for name in SIMILAR[5:]:
        assert record[name] == 'l-' + name


def test_s4_line_beats_extra_for_similar_names(capsys):
    logger = IsolateLogger({})
    logger.extra_labels = {name: 'extra' for name in SIMILAR}
    _log(logger, {name: 'line' for name in SIMILAR})
    record = _one(capsys)
    for name in SIMILAR:
        assert record[name] == 'line'


def test_s4_extra_beats_configured_for_non_reserved(capsys):
    config = {name: 'cfg' for name in SIMILAR}
    config['team'] = 'cfg'
    logger = IsolateLogger(config)
    logger.extra_labels = {name: 'extra' for name in config}
    _log(logger, {})
    record = _one(capsys)
    for name in config:
        assert record[name] == 'extra'


def test_s4_line_beats_configured_and_extra_for_non_reserved(capsys):
    config = {name: 'cfg' for name in SIMILAR}
    config['team'] = 'cfg'
    logger = IsolateLogger(config)
    logger.extra_labels = {'team': 'extra', 'Host': 'extra'}
    _log(logger, {name: 'line' for name in config})
    record = _one(capsys)
    for name in config:
        assert record[name] == 'line'


def test_s4_mixed_reserved_and_similar_in_same_call(capsys):
    logger = IsolateLogger({'host': 'node-a', 'hostname': 'cfg-hn'})
    logger.extra_labels = {'host': 'fake', 'hostname': 'extra-hn', 'file': 'x'}
    _log(logger, {'host': 'fake2', 'files': 'many', 'file': 'y'})
    record = _one(capsys)
    assert record['host'] == 'node-a'
    assert record['hostname'] == 'extra-hn'
    assert record['files'] == 'many'
    assert 'file' not in record


def test_s5_dicts_not_modified(capsys):
    config = {'host': 'node-a', 'team': 'core'}
    extra = {'host': 'fake', 'file': 'f', 'team': 'extra', 'a': '1'}
    line = {'fal_job_id': 'fake', 'host': 'fake2', 'team': 'line', 'b': '2'}
    config_copy, extra_copy, line_copy = dict(config), dict(extra), dict(line)
    logger = IsolateLogger(config)
    logger.extra_labels = extra
    _log(logger, line)
    _one(capsys)
    assert config == config_copy
    assert extra == extra_copy
    assert line == line_copy


def test_s5_reuse_gives_same_labels(capsys):
    config = {'host': 'node-a', 'fal_job_id': 'job-1', 'team': 'core'}
    extra = {'host': 'fake', 'node': 'fake-node', 'x': '1'}
    line = {'fal_job_id': 'fake', 'file': 'f.log', 'y': '2'}
    logger = IsolateLogger(config)
    logger.extra_labels = extra
    _log(logger, line)
    _log(logger, line)
    _log(logger, line)
    recs = _records(capsys)
    assert len(recs) == 3
    stripped = [{k: v for k, v in r.items() if k != 'logged_at'} for r in recs]
    assert stripped[0] == stripped[1] == stripped[2]
    first = recs[0]
    assert first['host'] == 'node-a'
    assert first['fal_job_id'] == 'job-1'
    assert 'node' not in first
    assert 'file' not in first
    assert first['x'] == '1'
    assert first['y'] == '2'


def test_s5_shared_line_labels_across_loggers(capsys):
    line = {'host': 'fake', 'fal_job_id': 'fake', 'r': 'r-1'}
    line_copy = dict(line)
    a = IsolateLogger({'host': 'node-a'})
    a.extra_labels = {}
    b = IsolateLogger({'fal_job_id': 'job-b'})
    b.extra_labels = {}
    _log(a, line)
    _log(b, line)
    _log(a, line)
    recs = _records(capsys)
    assert len(recs) == 3
    assert recs[0]['host'] == 'node-a'
    assert 'fal_job_id' not in recs[0]
    assert recs[1]['fal_job_id'] == 'job-b'
    assert 'host' not in recs[1]
    assert recs[2]['host'] == 'node-a'
    assert 'fal_job_id' not in recs[2]
    for r in recs:
        assert r['r'] == 'r-1'
    assert line == line_copy


def test_s5_alternating_extra_labels_no_leftover_state(capsys):
    config = {'host': 'node-a'}
    logger = IsolateLogger(config)
    logger.extra_labels = {'file': 'f', 'k': 'one'}
    _log(logger, {'node': 'n'})
    logger.extra_labels = {}
    _log(logger, {})
    recs = _records(capsys)
    assert len(recs) == 2
    assert recs[0]['k'] == 'one'
    assert 'k' not in recs[1]
    for r in recs:
        assert r['host'] == 'node-a'
        assert 'file' not in r
        assert 'node' not in r
    assert config == {'host': 'node-a'}
