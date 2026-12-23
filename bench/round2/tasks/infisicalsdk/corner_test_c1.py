from infisical_sdk.api_types import SingleAgentVaultAccessBundleResponse


def test_s3_access_bundle_service_keeps_deeply_nested_tls_as_returned():
    tls = {
        'enabled': True,
        'verify': False,
        'ca': None,
        'client': {'cert': {'pem': 'x', 'chain': None, 'trusted': False}},
    }
    response = SingleAgentVaultAccessBundleResponse.from_dict({
        'accessBundle': {
            'id': 'b1',
            'name': 'prod',
            'services': [{
                'id': 's1',
                'accessBundleId': 'b1',
                'name': 'orders-db',
                'type': 'postgres',
                'host': 'db.internal',
                'port': 5432,
                'database': 'orders',
                'tls': {
                    'enabled': True,
                    'verify': False,
                    'ca': None,
                    'client': {'cert': {'pem': 'x', 'chain': None, 'trusted': False}},
                },
            }],
        }
    })
    service = response.accessBundle.services[0]
    assert isinstance(service.tls, dict)
    assert service.tls == tls
