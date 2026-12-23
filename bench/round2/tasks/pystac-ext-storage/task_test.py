import pytest

from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = 'https://stac-extensions.github.io/storage/v1.0.0/schema.json'


@pytest.mark.parametrize(
    'href',
    [
        'https://my-bucket.s3.us-west-2.amazonaws.com/data.tif',
        'https://s3.us-west-2.amazonaws.com/my-bucket/data.tif',
    ],
)
def test_migrate_aws_https_href(href):
    data = {
        'type': 'Feature',
        'stac_version': '1.1.0',
        'id': 'scene',
        'stac_extensions': [V1],
        'geometry': {'type': 'Point', 'coordinates': [0, 0]},
        'bbox': [0, 0, 0, 0],
        'properties': {'datetime': '2024-01-01T00:00:00Z'},
        'links': [],
        'assets': {'data': {'href': href, 'storage:platform': 'AWS'}},
    }
    info = identify_stac_object(data)
    STORAGE_EXTENSION_HOOKS.migrate(
        data, info.version_range.latest_valid_version(), info
    )
    refs = data['assets']['data'].get('storage:refs')
    assert refs
    assert data['properties']['storage:schemes'][refs[0]]['bucket'] == 'my-bucket'
