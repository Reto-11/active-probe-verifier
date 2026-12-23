from infisical_sdk.api_types import SingleAgentVaultSessionResponse


def test_s3_session_tls_keeps_every_entry():
    tls = {'enabled': True, 'verify': True, 'ca': None, 'serverName': 'db.internal'}
    data = {'session': {'id': 'x1', 'status': 'active', 'createdAt': '2026-01-01T00:00:00Z', 'services': [{
        'id': 's1', 'name': 'orders-db', 'type': 'postgres', 'host': 'db.internal', 'port': 5432,
        'database': 'orders', 'tls': dict(tls),
    }]}}
    service = SingleAgentVaultSessionResponse.from_dict(data).session.services[0]
    assert type(service.tls) is dict
    assert service.tls == tls
    assert service.to_dict()['tls'] == tls
