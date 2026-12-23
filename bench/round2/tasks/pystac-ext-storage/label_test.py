import copy
import warnings

import pytest

import pystac
from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = 'https://stac-extensions.github.io/storage/v1.0.0/schema.json'
AWS_PLATFORM = 'https://{bucket}.s3.{region}.amazonaws.com'


def item_dict(assets, **props):
    return {
        'type': 'Feature',
        'stac_version': '1.1.0',
        'id': 'scene',
        'stac_extensions': [V1],
        'geometry': {'type': 'Point', 'coordinates': [0, 0]},
        'bbox': [0, 0, 0, 0],
        'properties': {'datetime': '2024-01-01T00:00:00Z', **props},
        'links': [],
        'assets': assets,
    }


def aws(href, **extra):
    return {'href': href, 'storage:platform': 'AWS', **extra}


def load(data, cls=pystac.Item):
    # Migrates a copy with the extension's own hooks, so that the result does not
    # depend on which hooks are registered globally. Returns the migrated object
    # and the UserWarnings raised by the migration.
    data = copy.deepcopy(data)
    info = identify_stac_object(data)
    version = info.version_range.latest_valid_version()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        STORAGE_EXTENSION_HOOKS.migrate(data, version, info)
    obj = cls.from_dict(data, migrate=False)
    return obj, [w for w in caught if issubclass(w.category, UserWarning)]


def scheme_of(item, key='data'):
    refs = item.assets[key].extra_fields.get('storage:refs')
    assert refs is not None, 'asset was not migrated'
    assert len(refs) == 1
    return item.properties['storage:schemes'][refs[0]]


def check_bucket(href, bucket):
    item, caught = load(item_dict({'data': aws(href)}))
    assert caught == []
    assert scheme_of(item) == {
        'type': 'aws-s3',
        'platform': AWS_PLATFORM,
        'bucket': bucket,
    }
    assert item.assets['data'].href == href
    assert 'storage:platform' not in item.assets['data'].extra_fields


ENDPOINTS = [
    's3.us-west-2.amazonaws.com',
    's3.us-gov-west-1.amazonaws.com',
    's3-eu-west-1.amazonaws.com',
    's3.amazonaws.com',
]


@pytest.mark.parametrize('endpoint', ENDPOINTS)
def test_s1_virtual_hosted(endpoint):
    check_bucket(f'https://my-bucket.{endpoint}/data.tif', 'my-bucket')


@pytest.mark.parametrize('endpoint', ENDPOINTS)
def test_s2_path_style(endpoint):
    check_bucket(f'https://{endpoint}/my-bucket/data.tif', 'my-bucket')


@pytest.mark.parametrize('bucket', ['data.example.org', 'tiles.s3.archive-01'])
@pytest.mark.parametrize(
    'template',
    [
        'https://{}.s3.us-west-2.amazonaws.com/data.tif',
        'https://{}.s3-us-west-2.amazonaws.com/data.tif',
        'https://{}.s3.amazonaws.com/data.tif',
        'https://s3.us-west-2.amazonaws.com/{}/data.tif',
    ],
)
def test_s3_complete_bucket_name(template, bucket):
    check_bucket(template.format(bucket), bucket)


@pytest.mark.parametrize(
    'href',
    [
        'https://my-bucket.s3.us-west-2.amazonaws.com/a/b.c/d/data.tif',
        'https://s3.us-west-2.amazonaws.com/my-bucket/a/b.c/d/data.tif',
        'https://s3.amazonaws.com/my-bucket/other.s3.us-west-2.amazonaws.com/x.tif',
        'https://my-bucket.s3.amazonaws.com/other.s3.us-west-2.amazonaws.com/x.tif',
    ],
)
def test_s3_any_object_key(href):
    check_bucket(href, 'my-bucket')


HTTPS_FORMS = [
    'https://my-bucket.s3.eu-west-1.amazonaws.com/data.tif',
    'https://s3.eu-west-1.amazonaws.com/my-bucket/data.tif',
]


@pytest.mark.parametrize('href', HTTPS_FORMS)
def test_s4_item_same_as_s3_scheme(href):
    results = []
    for h in ('s3://my-bucket/data.tif', href):
        data = item_dict(
            {'data': {'href': h, 'title': 'Data'}},
            **{
                'storage:platform': 'AWS',
                'storage:region': 'us-west-2',
                'storage:requester_pays': True,
            },
        )
        item, caught = load(data)
        assert caught == []
        out = item.to_dict(include_self_link=False, transform_hrefs=False)
        assert out['assets']['data'].pop('href') == h
        results.append(out)
    assert results[0] == results[1]
    scheme = results[1]['properties']['storage:schemes']['aws-us-west-2']
    assert scheme['bucket'] == 'my-bucket'
    assert scheme['region'] == 'us-west-2'
    assert scheme['requester_pays'] is True


def test_s4_region_not_taken_from_url():
    for href in HTTPS_FORMS:
        item, _ = load(item_dict({'data': aws(href)}))
        assert 'region' not in scheme_of(item)


def test_s4_equal_schemes_are_shared():
    region = {'storage:region': 'eu-west-1'}
    item, caught = load(
        item_dict(
            {
                'a': aws('s3://my-bucket/data.tif', **region),
                'b': aws(HTTPS_FORMS[0], **region),
                'c': aws(HTTPS_FORMS[1], **region),
                'd': aws('https://other.s3.amazonaws.com/data.tif', **region),
            }
        )
    )
    assert caught == []
    assert len(item.properties['storage:schemes']) == 2
    refs = [item.assets[k].extra_fields['storage:refs'] for k in 'abcd']
    assert refs[0] == refs[1] == refs[2]
    assert refs[3] != refs[0]
    assert scheme_of(item, 'd')['bucket'] == 'other'


@pytest.mark.parametrize('href', HTTPS_FORMS)
def test_s4_collection_assets(href):
    data = {
        'type': 'Collection',
        'stac_version': '1.1.0',
        'id': 'scenes',
        'description': 'Scenes',
        'license': 'other',
        'stac_extensions': [V1],
        'extent': {
            'spatial': {'bbox': [[-180, -90, 180, 90]]},
            'temporal': {'interval': [['2024-01-01T00:00:00Z', None]]},
        },
        'links': [],
        'assets': {'data': aws(href)},
    }
    collection, caught = load(data, pystac.Collection)
    assert caught == []
    ref = collection.assets['data'].extra_fields['storage:refs'][0]
    scheme = collection.extra_fields['storage:schemes'][ref]
    assert scheme['bucket'] == 'my-bucket'


@pytest.mark.parametrize(
    'href',
    [
        'https://example.com/my-bucket/data.tif',
        'https://my-bucket.s3.us-west-2.amazonaws.com.example.com/data.tif',
        'https://example.com/my-bucket.s3.us-west-2.amazonaws.com/data.tif',
        'https://example.com/s3.amazonaws.com/my-bucket/data.tif',
    ],
)
def test_s5_non_s3_href_not_migrated(href):
    item, caught = load(item_dict({'data': aws(href)}))
    assert caught
    asset = item.assets['data']
    assert asset.href == href
    assert 'storage:refs' not in asset.extra_fields
    assert asset.extra_fields['storage:platform'] == 'AWS'
    assert 'storage:schemes' not in item.properties


def test_s5_other_assets_still_migrate():
    item, caught = load(
        item_dict(
            {
                'bad': aws('https://example.com/my-bucket/data.tif'),
                'virtual': aws(HTTPS_FORMS[0]),
                'path': aws(HTTPS_FORMS[1]),
            }
        )
    )
    assert caught
    assert 'storage:refs' not in item.assets['bad'].extra_fields
    assert scheme_of(item, 'virtual')['bucket'] == 'my-bucket'
    assert scheme_of(item, 'path')['bucket'] == 'my-bucket'


@pytest.mark.parametrize('bucket', ['my-bucket', 'data.example.org'])
def test_s6_s3_scheme_unchanged(bucket):
    check_bucket(f's3://{bucket}/a/data.tif', bucket)


def test_s6_azure_unchanged():
    href = 'https://myaccount.blob.core.windows.net/container/data.tif'
    item, caught = load(
        item_dict({'data': {'href': href, 'storage:platform': 'AZURE'}})
    )
    assert caught == []
    scheme = scheme_of(item)
    assert scheme['type'] == 'ms-azure'
    assert scheme['account'] == 'myaccount'
    assert 'bucket' not in scheme


@pytest.mark.parametrize('platform', ['AZURE', 'GCP'])
def test_s6_other_platform_with_s3_url_not_migrated(platform):
    item, caught = load(
        item_dict({'data': {'href': HTTPS_FORMS[0], 'storage:platform': platform}})
    )
    assert caught
    extra = item.assets['data'].extra_fields
    assert 'storage:refs' not in extra
    assert extra['storage:platform'] == platform
    assert 'storage:schemes' not in item.properties
