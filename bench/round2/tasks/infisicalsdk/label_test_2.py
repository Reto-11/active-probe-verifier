import json

import pytest

from infisical_sdk.api_types import (
    AgentVaultAccessBundle,
    AgentVaultInlineService,
    AgentVaultService,
    AgentVaultSession,
    CreateAgentVaultSessionResponse,
    CreatedAgentVaultSession,
    ListAgentVaultAccessBundlesResponse,
    ListAgentVaultSessionsResponse,
    SingleAgentVaultAccessBundleResponse,
    SingleAgentVaultSessionResponse,
)

TYPES = ['http', 'mcp', 'postgres', 'mysql', 'ssh']
NEW_FIELDS = ['host', 'port', 'database', 'tls', 'description']
INLINE_OPTIONAL = ['hostPattern', 'serverUrl', 'transport', 'allowedMethods', 'allowedPathPrefixes',
                   'credential', 'customHeaders', 'substitutions'] + NEW_FIELDS
BUNDLE_OPTIONAL = INLINE_OPTIONAL + ['variableReferences', 'personalValues', 'createdAt', 'updatedAt', 'allowedTools']
CREATED = '2026-01-01T00:00:00Z'


def pg():
    return {'id': 's1', 'name': 'orders-db', 'type': 'postgres', 'description': 'Orders replica',
            'host': 'db.internal', 'port': 5432, 'database': 'orders',
            'tls': {'enabled': True, 'verify': False, 'ca': None}}


def mysql():
    return {'id': 's2', 'name': 'users-db', 'type': 'mysql', 'host': 'mysql.internal', 'port': 3306,
            'database': 'users', 'tls': {'enabled': False, 'verify': False, 'ca': None}}


def ssh():
    return {'id': 's3', 'name': 'bastion', 'type': 'ssh', 'description': 'Jump host',
            'host': 'bastion.internal', 'port': 22}


def in_bundle(raw, bundle_id='b1'):
    out = dict(raw)
    out['accessBundleId'] = bundle_id
    return out


def bundle_services(services):
    return SingleAgentVaultAccessBundleResponse.from_dict(
        {'accessBundle': {'id': 'b1', 'name': 'prod', 'services': services}}).accessBundle.services


def get_session_services(services):
    return SingleAgentVaultSessionResponse.from_dict(
        {'session': {'id': 'x1', 'status': 'active', 'createdAt': CREATED, 'services': services}}).session.services


def list_session_services(services):
    resp = ListAgentVaultSessionsResponse.from_dict({'sessions': [
        {'id': 'x1', 'status': 'active', 'createdAt': CREATED, 'services': services}], 'totalCount': 1})
    return resp.sessions[0].services


def created_session_services(services):
    return CreateAgentVaultSessionResponse.from_dict(
        {'session': {'id': 'x1', 'token': 'tok', 'createdAt': CREATED, 'services': services}}).session.services


SESSION_ENTRIES = [get_session_services, list_session_services, created_session_services]
SESSION_IDS = ['get', 'list', 'create']


def check_values(service, raw):
    for name in ['id', 'name', 'type'] + NEW_FIELDS:
        assert getattr(service, name) == raw.get(name), name


def test_s1_bundle_reads_postgres_mysql_ssh_in_order():
    raws = [in_bundle(pg()), in_bundle(mysql()), in_bundle(ssh())]
    services = bundle_services([dict(r) for r in raws])
    assert len(services) == 3
    for service, raw in zip(services, raws):
        assert isinstance(service, AgentVaultService)
        assert service.accessBundleId == 'b1'
        check_values(service, raw)


def test_s1_list_bundles_reads_db_services():
    resp = ListAgentVaultAccessBundlesResponse.from_dict({'accessBundles': [
        {'id': 'b1', 'name': 'one', 'services': [in_bundle(pg(), 'b1')]},
        {'id': 'b2', 'name': 'two', 'services': [in_bundle(ssh(), 'b2'), in_bundle(mysql(), 'b2')]},
    ], 'totalCount': 2})
    check_values(resp.accessBundles[0].services[0], pg())
    check_values(resp.accessBundles[1].services[0], ssh())
    check_values(resp.accessBundles[1].services[1], mysql())
    assert resp.accessBundles[1].services[1].accessBundleId == 'b2'


@pytest.mark.parametrize('entry', SESSION_ENTRIES, ids=SESSION_IDS)
def test_s1_sessions_read_db_and_ssh_services(entry):
    services = entry([pg(), mysql(), ssh()])
    assert len(services) == 3
    for service, raw in zip(services, [pg(), mysql(), ssh()]):
        assert isinstance(service, AgentVaultInlineService)
        check_values(service, raw)


def test_s1_list_sessions_with_several_sessions():
    resp = ListAgentVaultSessionsResponse.from_dict({'sessions': [
        {'id': 'x1', 'status': 'active', 'createdAt': CREATED, 'services': [ssh()]},
        {'id': 'x2', 'status': 'revoked', 'createdAt': CREATED, 'services': [mysql(), pg()]},
    ], 'totalCount': 2})
    check_values(resp.sessions[0].services[0], ssh())
    check_values(resp.sessions[1].services[0], mysql())
    check_values(resp.sessions[1].services[1], pg())


def test_s1_created_session_class_directly():
    session = CreatedAgentVaultSession.from_dict(
        {'id': 'x1', 'token': 'tok', 'createdAt': CREATED, 'services': [mysql()]})
    check_values(session.services[0], mysql())


def test_s1_description_on_http_and_mcp_services():
    http = {'id': 'h1', 'name': 'api', 'type': 'http', 'hostPattern': 'api.example.com', 'description': 'Public API'}
    mcp = {'id': 'm1', 'name': 'tools', 'type': 'mcp', 'hostPattern': 'mcp.example.com',
           'serverUrl': 'https://mcp.example.com/mcp', 'description': 'Tool server'}
    b = bundle_services([in_bundle(http), in_bundle(mcp)])
    assert b[0].description == 'Public API'
    assert b[0].hostPattern == 'api.example.com'
    assert b[1].description == 'Tool server'
    assert b[1].serverUrl == 'https://mcp.example.com/mcp'
    for entry in SESSION_ENTRIES:
        s = entry([dict(http), dict(mcp)])
        assert s[0].description == 'Public API'
        assert s[1].description == 'Tool server'
        assert s[1].hostPattern == 'mcp.example.com'


def test_s1_keyword_arguments_bundle_service():
    svc = AgentVaultService(id='s1', accessBundleId='b1', name='orders-db', type='postgres', hostPattern=None,
                            host='db.internal', port=5432, database='orders',
                            tls={'enabled': True, 'ca': None}, description='Orders')
    assert svc.host == 'db.internal'
    assert svc.port == 5432
    assert svc.database == 'orders'
    assert svc.tls == {'enabled': True, 'ca': None}
    assert svc.description == 'Orders'
    assert svc.accessBundleId == 'b1'


def test_s1_keyword_arguments_inline_service():
    svc = AgentVaultInlineService(id='s3', name='bastion', type='ssh', hostPattern=None,
                                  host='bastion.internal', port=22, description='Jump')
    assert (svc.host, svc.port, svc.description) == ('bastion.internal', 22, 'Jump')
    assert svc.database is None
    assert svc.tls is None


def test_s1_positional_today_fields_with_new_keywords():
    svc = AgentVaultInlineService('s1', 'orders-db', 'postgres', None, host='db.internal', port=5432,
                                  database='orders')
    assert (svc.id, svc.name, svc.type, svc.hostPattern) == ('s1', 'orders-db', 'postgres', None)
    assert (svc.host, svc.port, svc.database) == ('db.internal', 5432, 'orders')
    assert svc.serverUrl is None
    b = AgentVaultService('s1', 'b1', 'orders-db', 'mysql', None, description='x', port=3306)
    assert (b.id, b.accessBundleId, b.name, b.type) == ('s1', 'b1', 'orders-db', 'mysql')
    assert (b.description, b.port, b.host) == ('x', 3306, None)


def test_s2_bundle_minimal_services_every_type():
    raws = [{'id': 's%d' % i, 'accessBundleId': 'b1', 'name': 'n%d' % i, 'type': t} for i, t in enumerate(TYPES)]
    services = bundle_services(raws)
    assert len(services) == len(TYPES)
    for service, raw in zip(services, raws):
        assert (service.id, service.accessBundleId, service.name, service.type) == (
            raw['id'], 'b1', raw['name'], raw['type'])
        for name in BUNDLE_OPTIONAL:
            assert getattr(service, name) is None, (raw['type'], name)


@pytest.mark.parametrize('entry', SESSION_ENTRIES, ids=SESSION_IDS)
def test_s2_inline_minimal_services_every_type(entry):
    raws = [{'id': 's%d' % i, 'name': 'n%d' % i, 'type': t} for i, t in enumerate(TYPES)]
    services = entry([dict(r) for r in raws])
    assert len(services) == len(TYPES)
    for service, raw in zip(services, raws):
        assert (service.id, service.name, service.type) == (raw['id'], raw['name'], raw['type'])
        for name in INLINE_OPTIONAL:
            assert getattr(service, name) is None, (raw['type'], name)


def test_s2_http_without_hostpattern_reads_none():
    raw = {'id': 'h1', 'name': 'api', 'type': 'http', 'allowedMethods': ['GET'], 'description': 'd'}
    b = AgentVaultService.from_dict(in_bundle(raw))
    i = AgentVaultInlineService.from_dict(dict(raw))
    for svc in (b, i):
        assert svc.hostPattern is None
        assert svc.allowedMethods == ['GET']
        assert svc.description == 'd'
        assert svc.host is None


def test_s2_partial_connection_fields():
    raw = in_bundle({'id': 's1', 'name': 'db', 'type': 'postgres', 'host': 'db.internal'})
    svc = bundle_services([raw])[0]
    assert svc.host == 'db.internal'
    assert svc.port is None
    assert svc.database is None
    assert svc.tls is None
    assert svc.description is None


def test_s3_tls_kept_as_plain_dict_in_bundle():
    tls = {'enabled': True, 'verify': False, 'ca': None, 'serverName': 'db.internal', 'extra': {'x': False}}
    raw = in_bundle(pg())
    raw['tls'] = json.loads(json.dumps(tls))
    svc = bundle_services([raw])[0]
    assert isinstance(svc.tls, dict)
    assert svc.tls == tls
    assert 'ca' in svc.tls and svc.tls['ca'] is None
    assert svc.tls['verify'] is False


@pytest.mark.parametrize('entry', SESSION_ENTRIES, ids=SESSION_IDS)
def test_s3_tls_kept_as_plain_dict_in_sessions(entry):
    tls = {'enabled': False, 'verify': False, 'ca': None}
    svc = entry([mysql()])[0]
    assert isinstance(svc.tls, dict)
    assert svc.tls == tls
    assert svc.tls['enabled'] is False
    assert 'ca' in svc.tls


def test_s3_tls_false_and_null_entries_survive_to_dict():
    svc = AgentVaultInlineService.from_dict(pg())
    out = svc.to_dict()
    assert out['tls'] == {'enabled': True, 'verify': False, 'ca': None}
    assert 'ca' in out['tls']
    back = json.loads(svc.to_json())
    assert back['tls'] == {'enabled': True, 'verify': False, 'ca': None}


def test_s4_bundle_service_to_dict_exact():
    for raw in (in_bundle(pg()), in_bundle(mysql()), in_bundle(ssh())):
        svc = AgentVaultService.from_dict(dict(raw))
        assert svc.to_dict() == raw


def test_s4_inline_service_to_dict_exact():
    for raw in (pg(), mysql(), ssh()):
        svc = AgentVaultInlineService.from_dict(dict(raw))
        assert svc.to_dict() == raw


def test_s4_minimal_services_to_dict_omit_none():
    for t in TYPES:
        b = AgentVaultService.from_dict({'id': 's1', 'accessBundleId': 'b1', 'name': 'n', 'type': t})
        assert b.to_dict() == {'id': 's1', 'accessBundleId': 'b1', 'name': 'n', 'type': t}
        i = AgentVaultInlineService.from_dict({'id': 's1', 'name': 'n', 'type': t})
        assert i.to_dict() == {'id': 's1', 'name': 'n', 'type': t}
        assert json.loads(i.to_json()) == {'id': 's1', 'name': 'n', 'type': t}


def test_s4_from_dict_roundtrip_gives_equal_service():
    for raw in (pg(), mysql(), ssh(), {'id': 'm', 'name': 'n', 'type': 'mcp'}):
        i = AgentVaultInlineService.from_dict(dict(raw))
        assert AgentVaultInlineService.from_dict(i.to_dict()) == i
        b = AgentVaultService.from_dict(in_bundle(raw))
        assert AgentVaultService.from_dict(b.to_dict()) == b


def test_s4_to_json_roundtrip_gives_equal_service():
    for raw in (pg(), mysql(), ssh()):
        i = AgentVaultInlineService.from_dict(dict(raw))
        assert json.loads(i.to_json()) == i.to_dict()
        assert AgentVaultInlineService.from_json(i.to_json()) == i
        b = AgentVaultService.from_dict(in_bundle(raw))
        assert json.loads(b.to_json()) == b.to_dict()
        assert AgentVaultService.from_json(b.to_json()) == b


def test_s4_keyword_built_service_serializes_and_roundtrips():
    svc = AgentVaultService(id='s1', accessBundleId='b1', name='orders-db', type='postgres', hostPattern=None,
                            host='db.internal', port=5432, database='orders',
                            tls={'enabled': True, 'ca': None}, description='Orders')
    assert svc.to_dict() == {'id': 's1', 'accessBundleId': 'b1', 'name': 'orders-db', 'type': 'postgres',
                             'host': 'db.internal', 'port': 5432, 'database': 'orders',
                             'tls': {'enabled': True, 'ca': None}, 'description': 'Orders'}
    assert AgentVaultService.from_dict(svc.to_dict()) == svc
    inline = AgentVaultInlineService(id='s3', name='bastion', type='ssh', hostPattern=None, host='h', port=22)
    assert inline.to_dict() == {'id': 's3', 'name': 'bastion', 'type': 'ssh', 'host': 'h', 'port': 22}
    assert AgentVaultInlineService.from_json(inline.to_json()) == inline


def test_s4_empty_but_not_none_values_are_kept():
    raw = {'id': 's1', 'name': 'n', 'type': 'mysql', 'description': '', 'database': '', 'tls': {}}
    i = AgentVaultInlineService.from_dict(dict(raw))
    assert i.description == ''
    assert i.tls == {}
    assert i.to_dict() == raw
    b = AgentVaultService.from_dict(in_bundle(raw))
    assert b.to_dict() == in_bundle(raw)
    assert AgentVaultService.from_dict(b.to_dict()) == b


def test_s4_nested_bundle_and_session_roundtrip():
    bundle = AgentVaultAccessBundle.from_dict(
        {'id': 'b1', 'name': 'prod', 'services': [in_bundle(pg()), in_bundle(ssh())]})
    out = bundle.to_dict()
    assert out['services'][0] == in_bundle(pg())
    assert AgentVaultAccessBundle.from_dict(out) == bundle
    session = AgentVaultSession.from_dict(
        {'id': 'x1', 'status': 'active', 'createdAt': CREATED, 'services': [mysql(), ssh()]})
    sout = session.to_dict()
    assert sout['services'] == [mysql(), ssh()]
    assert AgentVaultSession.from_dict(json.loads(session.to_json())) == session
    created = CreatedAgentVaultSession.from_dict(
        {'id': 'x1', 'token': 'tok', 'createdAt': CREATED, 'services': [pg()]})
    assert created.to_dict()['services'] == [pg()]
    assert CreatedAgentVaultSession.from_dict(created.to_dict()) == created


def http_bundle_raw():
    return {'id': 's1', 'accessBundleId': 'b1', 'name': 'api', 'type': 'http',
            'hostPattern': 'api.example.com', 'allowedMethods': ['GET', 'POST'],
            'allowedPathPrefixes': ['/v1'], 'credential': {'type': 'bearer', 'enabled': False, 'extra': None},
            'customHeaders': [{'name': 'X-A', 'value': '1'}], 'substitutions': [],
            'variableReferences': [{'name': 'V'}], 'personalValues': {'a': None},
            'createdAt': '2026-01-01', 'updatedAt': '2026-01-02'}


def test_s5_http_bundle_service_reads_and_serializes_as_before():
    raw = http_bundle_raw()
    svc = bundle_services([json.loads(json.dumps(raw))])[0]
    for key, value in raw.items():
        assert getattr(svc, key) == value, key
    assert svc.serverUrl is None
    assert svc.allowedTools is None
    for name in NEW_FIELDS:
        assert getattr(svc, name) is None
    assert svc.to_dict() == raw
    assert json.loads(svc.to_json()) == raw


@pytest.mark.parametrize('entry', SESSION_ENTRIES, ids=SESSION_IDS)
def test_s5_mcp_inline_service_reads_and_serializes_as_before(entry):
    raw = {'id': 'm1', 'name': 'tools', 'type': 'mcp', 'hostPattern': 'mcp.example.com',
           'serverUrl': 'https://mcp.example.com/mcp', 'transport': 'streamable-http',
           'credential': {'type': 'oauth', 'refresh': None}}
    svc = entry([dict(raw)])[0]
    for key, value in raw.items():
        assert getattr(svc, key) == value, key
    for name in NEW_FIELDS:
        assert getattr(svc, name) is None
    assert svc.to_dict() == raw


def test_s5_unknown_fields_ignored():
    raw = dict(pg())
    raw['futureField'] = {'a': 1}
    raw['password'] = 'nope'
    i = AgentVaultInlineService.from_dict(dict(raw))
    b = bundle_services([in_bundle(raw)])[0]
    for svc in (i, b):
        assert not hasattr(svc, 'futureField')
        assert 'futureField' not in svc.to_dict()
        assert 'password' not in svc.to_dict()
        assert svc.host == 'db.internal'
    assert i.to_dict() == pg()


def test_s5_bundle_service_missing_always_present_field_is_error():
    for t in ('http', 'postgres', 'ssh'):
        for missing in ('id', 'accessBundleId', 'name', 'type'):
            raw = {'id': 's1', 'accessBundleId': 'b1', 'name': 'n', 'type': t, 'hostPattern': 'h',
                   'host': 'db.internal'}
            del raw[missing]
            with pytest.raises(Exception):
                AgentVaultService.from_dict(dict(raw))
            with pytest.raises(Exception):
                bundle_services([dict(raw)])


def test_s5_inline_service_missing_always_present_field_is_error():
    for t in ('mcp', 'mysql'):
        for missing in ('id', 'name', 'type'):
            raw = {'id': 's1', 'name': 'n', 'type': t, 'hostPattern': 'h', 'host': 'db.internal'}
            del raw[missing]
            with pytest.raises(Exception):
                AgentVaultInlineService.from_dict(dict(raw))
            for entry in SESSION_ENTRIES:
                with pytest.raises(Exception):
                    entry([dict(raw)])


def test_s5_bundle_service_positional_arguments_keep_meaning():
    svc = AgentVaultService('s1', 'b1', 'api', 'http', 'api.example.com', 'https://api.example.com',
                            'streamable-http', ['GET'], ['/v1'], {'type': 'bearer'}, [{'name': 'X'}],
                            [{'from': 'a'}], [{'ref': 1}], {'k': 'v'}, 'c-at', 'u-at', ['tool'])
    assert svc.id == 's1'
    assert svc.accessBundleId == 'b1'
    assert svc.name == 'api'
    assert svc.type == 'http'
    assert svc.hostPattern == 'api.example.com'
    assert svc.serverUrl == 'https://api.example.com'
    assert svc.transport == 'streamable-http'
    assert svc.allowedMethods == ['GET']
    assert svc.allowedPathPrefixes == ['/v1']
    assert svc.credential == {'type': 'bearer'}
    assert svc.customHeaders == [{'name': 'X'}]
    assert svc.substitutions == [{'from': 'a'}]
    assert svc.variableReferences == [{'ref': 1}]
    assert svc.personalValues == {'k': 'v'}
    assert svc.createdAt == 'c-at'
    assert svc.updatedAt == 'u-at'
    assert svc.allowedTools == ['tool']
    for name in NEW_FIELDS:
        assert getattr(svc, name) is None


def test_s5_inline_service_positional_arguments_keep_meaning():
    svc = AgentVaultInlineService('s1', 'api', 'mcp', 'mcp.example.com', 'https://mcp.example.com',
                                  'sse', ['POST'], ['/mcp'], {'type': 'oauth'}, [{'name': 'H'}],
                                  [{'from': 'b'}])
    assert svc.id == 's1'
    assert svc.name == 'api'
    assert svc.type == 'mcp'
    assert svc.hostPattern == 'mcp.example.com'
    assert svc.serverUrl == 'https://mcp.example.com'
    assert svc.transport == 'sse'
    assert svc.allowedMethods == ['POST']
    assert svc.allowedPathPrefixes == ['/mcp']
    assert svc.credential == {'type': 'oauth'}
    assert svc.customHeaders == [{'name': 'H'}]
    assert svc.substitutions == [{'from': 'b'}]
    for name in NEW_FIELDS:
        assert getattr(svc, name) is None
    short = AgentVaultInlineService('s2', 'web', 'http', 'web.example.com')
    assert (short.id, short.name, short.type, short.hostPattern) == ('s2', 'web', 'http', 'web.example.com')
    assert short.to_dict() == {'id': 's2', 'name': 'web', 'type': 'http', 'hostPattern': 'web.example.com'}


def test_s5_sessions_without_services_unchanged():
    s = SingleAgentVaultSessionResponse.from_dict(
        {'session': {'id': 'x1', 'status': 'active', 'createdAt': CREATED}}).session
    assert s.services is None
    c = CreateAgentVaultSessionResponse.from_dict(
        {'session': {'id': 'x1', 'token': 'tok', 'createdAt': CREATED}}).session
    assert c.services == []
    b = SingleAgentVaultAccessBundleResponse.from_dict({'accessBundle': {'id': 'b1', 'name': 'prod'}}).accessBundle
    assert b.services is None
