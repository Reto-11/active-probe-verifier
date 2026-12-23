import warnings

from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = 'https://stac-extensions.github.io/storage/v1.0.0/schema.json'


def test_s5_dualstack_elb_host_not_migrated():
    bad = 'https://dualstack.s3-gw-123456789.us-west-2.elb.amazonaws.com/data.tif'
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
            'bad': {'href': bad, 'storage:platform': 'AWS'},
            'good': {
                'href': 'https://good-bucket.s3.us-west-2.amazonaws.com/x.tif',
                'storage:platform': 'AWS',
            },
        },
    }
    info = identify_stac_object(data)
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter('always')
        STORAGE_EXTENSION_HOOKS.migrate(
            data, info.version_range.latest_valid_version(), info
        )
    assert [w for w in rec if issubclass(w.category, UserWarning)]
    assert 'storage:refs' not in data['assets']['bad']
    assert data['assets']['bad']['storage:platform'] == 'AWS'
    assert data['assets']['bad']['href'] == bad
    ref = data['assets']['good']['storage:refs'][0]
    assert data['properties']['storage:schemes'][ref]['bucket'] == 'good-bucket'
