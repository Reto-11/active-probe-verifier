from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = 'https://stac-extensions.github.io/storage/v1.0.0/schema.json'


def test_s6_s3_href_bucket_unchanged():
    data = {
        'type': 'Feature',
        'stac_version': '1.1.0',
        'id': 'scene',
        'stac_extensions': [V1],
        'geometry': {'type': 'Point', 'coordinates': [0, 0]},
        'bbox': [0, 0, 0, 0],
        'properties': {'datetime': '2024-01-01T00:00:00Z'},
        'links': [],
        'assets': {
            'data': {
                'href': 's3://MyLegacyBucket/data.tif',
                'storage:platform': 'AWS',
            }
        },
    }
    info = identify_stac_object(data)
    STORAGE_EXTENSION_HOOKS.migrate(
        data, info.version_range.latest_valid_version(), info
    )
    ref = data['assets']['data']['storage:refs'][0]
    assert data['properties']['storage:schemes'][ref]['bucket'] == 'MyLegacyBucket'
