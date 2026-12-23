import warnings

from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = 'https://stac-extensions.github.io/storage/v1.0.0/schema.json'


def test_s3_virtual_hosted_bucket_starting_with_s3():
    href = 'https://s3-backups.s3.us-west-2.amazonaws.com/2024/data.tif'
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
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        STORAGE_EXTENSION_HOOKS.migrate(
            data, info.version_range.latest_valid_version(), info
        )
    assert not [w for w in rec if issubclass(w.category, UserWarning)]
    ref = data['assets']['data']['storage:refs'][0]
    assert data['properties']['storage:schemes'][ref]['bucket'] == 's3-backups'
