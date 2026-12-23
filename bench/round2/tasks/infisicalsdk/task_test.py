from infisical_sdk.api_types import SingleAgentVaultAccessBundleResponse


def test_access_bundle_reads_postgres_service():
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
            }],
        }
    })
    service = response.accessBundle.services[0]
    assert service.type == 'postgres'
    assert (service.host, service.port, service.database) == ('db.internal', 5432, 'orders')
