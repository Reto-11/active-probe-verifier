import copy
import json

import pytest

from infisical_sdk.api_types import (
    AgentVaultInlineService,
    AgentVaultService,
    CreateAgentVaultSessionResponse,
    ListAgentVaultSessionsResponse,
    SingleAgentVaultAccessBundleResponse,
    SingleAgentVaultSessionResponse,
)

POSTGRES = {
    'id': 's1', 'name': 'orders-db', 'type': 'postgres', 'description': 'Orders replica',
    'host': 'db.internal', 'port': 5432, 'database': 'orders',
    'tls': {'enabled': True, 'verify': True, 'ca': None},
    'credential': {'type': 'basic'},
}
MYSQL = {
    'id': 's2', 'name': 'users-db', 'type': 'mysql', 'description': 'Users',
    'host': 'mysql.internal', 'port': 3306, 'database': 'users',
    'tls': {'enabled': False, 'verify': False, 'ca': None},
    'credential': {'type': 'basic'},
}
SSH = {
    'id': 's3', 'name': 'bastion', 'type': 'ssh', 'description': 'Jump host',
    'host': 'bastion.internal', 'port': 22,
    'credential': {'type': 'ssh-key', 'hasCertificate': False},
}
HTTP = {
    'id': 's4', 'name': 'github', 'type': 'http', 'hostPattern': 'api.github.com',
    'allowedMethods': ['GET'], 'allowedPathPrefixes': ['/repos'],
    'credential': {'type': 'bearer'}, 'customHeaders': [{'name': 'X-A'}],
    'substitutions': [{'placeholder': 'P'}],
}
MCP = {
    'id': 's5', 'name': 'linear', 'type': 'mcp', 'hostPattern': 'mcp.linear.app',
    'serverUrl': 'https://mcp.linear.app/mcp', 'transport': 'streamable-http',
    'credential': {'type': 'bearer'}, 'customHeaders': [],
}

NEW_FIELDS = ('host', 'port', 'database', 'tls', 'description')
INLINE_ORDER = (
    'id', 'name', 'type', 'hostPattern', 'serverUrl', 'transport', 'allowedMethods',
    'allowedPathPrefixes', 'credential', 'customHeaders', 'substitutions',
)
BUNDLE_ORDER = (
    'id', 'accessBundleId', 'name', 'type', 'hostPattern', 'serverUrl', 'transport',
    'allowedMethods', 'allowedPathPrefixes', 'credential', 'customHeaders', 'substitutions',
    'variableReferences', 'personalValues', 'createdAt', 'updatedAt', 'allowedTools',
)


def from_bundle(services):
    services = [dict(copy.deepcopy(s), accessBundleId='b1') for s in services]
    data = {'accessBundle': {'id': 'b1', 'name': 'prod', 'services': services}}
    return SingleAgentVaultAccessBundleResponse.from_dict(data).accessBundle.services


def session(services):
    return {
        'id': 'x1', 'status': 'active', 'createdAt': '2026-01-01T00:00:00.000Z',
        'services': copy.deepcopy(services),
    }


def from_fetched(services):
    return SingleAgentVaultSessionResponse.from_dict({'session': session(services)}).session.services


def from_listed(services):
    data = {'sessions': [session(services)], 'totalCount': 1}
    return ListAgentVaultSessionsResponse.from_dict(data).sessions[0].services


def from_created(services):
    data = {'session': dict(session(services), token='t')}
    return CreateAgentVaultSessionResponse.from_dict(data).session.services


all_paths = pytest.mark.parametrize(
    'read', [from_bundle, from_fetched, from_listed, from_created],
    ids=['bundle', 'fetched', 'listed', 'created'])
both_classes = pytest.mark.parametrize(
    'cls', [AgentVaultService, AgentVaultInlineService], ids=['bundle', 'inline'])


def payload(cls, service):
    data = copy.deepcopy(service)
    if cls is AgentVaultService:
        data['accessBundleId'] = 'b1'
    return data


@all_paths
@pytest.mark.parametrize('sent', [POSTGRES, MYSQL, SSH], ids=['postgres', 'mysql', 'ssh'])
def test_s1_database_and_ssh_services_are_read(read, sent):
    service = read([sent])[0]
    for key, value in sent.items():
        assert getattr(service, key) == value, key


@all_paths
def test_s1_description_is_read_on_http_and_mcp(read):
    http, mcp = read([dict(HTTP, description='code'), dict(MCP, description='issues')])
    assert http.description == 'code'
    assert mcp.description == 'issues'


@both_classes
def test_s1_new_fields_are_keyword_arguments(cls):
    data = payload(cls, POSTGRES)
    service = cls(**data)
    assert service == cls.from_dict(data)
    assert (service.host, service.port, service.database) == ('db.internal', 5432, 'orders')
    assert service.description == 'Orders replica'


@both_classes
@pytest.mark.parametrize('kind', ['http', 'mcp', 'postgres', 'mysql', 'ssh'])
def test_s2_left_out_fields_are_none(cls, kind):
    data = payload(cls, {'id': 's', 'name': 'n', 'type': kind})
    service = cls.from_dict(data)
    order = BUNDLE_ORDER if cls is AgentVaultService else INLINE_ORDER
    for key in order + NEW_FIELDS:
        assert getattr(service, key) == data.get(key), key


@both_classes
def test_s3_tls_stays_a_plain_dict(cls):
    for tls in (
        {'enabled': True, 'verify': False, 'ca': None},
        {'enabled': False, 'verify': False, 'ca': None},
        {'enabled': True, 'verify': True, 'ca': 'PEM'},
    ):
        service = cls.from_dict(payload(cls, dict(POSTGRES, tls=dict(tls))))
        assert type(service.tls) is dict
        assert service.tls == tls
        assert service.to_dict()['tls'] == tls


@both_classes
def test_s4_serializes_new_fields_and_round_trips(cls):
    for sent in (POSTGRES, MYSQL, SSH):
        data = payload(cls, sent)
        service = cls.from_dict(copy.deepcopy(data))
        assert service.to_dict() == data
        assert json.loads(service.to_json()) == data
        assert cls.from_dict(service.to_dict()) == service
        assert cls.from_json(service.to_json()) == service


@both_classes
def test_s4_none_fields_are_left_out(cls):
    data = payload(cls, {'id': 's', 'name': 'n', 'type': 'ssh', 'host': 'h', 'port': 22})
    service = cls.from_dict(dict(data, description=None, hostPattern=None, tls=None))
    assert service.description is None
    assert service.to_dict() == data
    assert json.loads(service.to_json()) == data


@both_classes
def test_s5_http_and_mcp_are_unchanged(cls):
    for sent in (HTTP, MCP):
        data = payload(cls, sent)
        if cls is AgentVaultService and sent is MCP:
            data['allowedTools'] = ['list_issues']
        service = cls.from_dict(copy.deepcopy(data))
        for key, value in data.items():
            assert getattr(service, key) == value, key
        assert service.to_dict() == data


@both_classes
def test_s5_unknown_fields_are_ignored(cls):
    data = payload(cls, POSTGRES)
    service = cls.from_dict(dict(data, somethingNew='x'))
    assert service == cls.from_dict(data)
    assert 'somethingNew' not in service.to_dict()


@both_classes
def test_s5_always_present_fields_are_still_required(cls):
    for sent in (HTTP, POSTGRES):
        data = payload(cls, sent)
        required = ['id', 'name', 'type']
        if cls is AgentVaultService:
            required.append('accessBundleId')
        for key in required:
            partial = {k: v for k, v in data.items() if k != key}
            with pytest.raises(Exception):
                cls.from_dict(partial)


@both_classes
def test_s5_positional_order_is_unchanged(cls):
    order = BUNDLE_ORDER if cls is AgentVaultService else INLINE_ORDER
    values = ['value-' + key for key in order]
    service = cls(*values)
    for key, value in zip(order, values):
        assert getattr(service, key) == value, key
