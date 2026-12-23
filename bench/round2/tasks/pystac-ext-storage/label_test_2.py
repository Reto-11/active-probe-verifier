import copy
import warnings

import pytest

import pystac
from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = "https://stac-extensions.github.io/storage/v1.0.0/schema.json"
V2 = "https://stac-extensions.github.io/storage/v2.0.0/schema.json"

ENDPOINTS = [
    ("s3.us-west-2.amazonaws.com", "us-west-2"),
    ("s3-eu-west-1.amazonaws.com", "eu-west-1"),
    ("s3.amazonaws.com", None),
]


def aws(href, **fields):
    asset = {"href": href, "storage:platform": "AWS"}
    for name, value in fields.items():
        asset["storage:" + name] = value
    return asset


def virtual(bucket, key, endpoint):
    return f"https://{bucket}.{endpoint}/{key}"


def path(bucket, key, endpoint):
    return f"https://{endpoint}/{bucket}/{key}"


def make_item(assets, props=None):
    properties = {"datetime": "2024-01-01T00:00:00Z"}
    properties.update(props or {})
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "id": "scene",
        "stac_extensions": [V1],
        "geometry": {"type": "Point", "coordinates": [0, 0]},
        "bbox": [0, 0, 0, 0],
        "properties": properties,
        "links": [],
        "assets": copy.deepcopy(assets),
    }


def make_collection(assets, props=None):
    data = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "id": "coll",
        "description": "a collection",
        "license": "proprietary",
        "extent": {
            "spatial": {"bbox": [[0, 0, 0, 0]]},
            "temporal": {"interval": [["2024-01-01T00:00:00Z", None]]},
        },
        "links": [],
        "stac_extensions": [V1],
        "assets": copy.deepcopy(assets),
    }
    data.update(props or {})
    return data


def run(data):
    data = copy.deepcopy(data)
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter("always")
        info = identify_stac_object(data)
        STORAGE_EXTENSION_HOOKS.migrate(
            data, info.version_range.latest_valid_version(), info
        )
    return data, [w for w in rec if issubclass(w.category, UserWarning)]


def props_of(data):
    return data.get("properties", data)


def assert_same_as_s3(
    https_assets, s3_assets, builder=make_item, props=None, check_warnings=True
):
    got, got_w = run(builder(https_assets, props))
    exp, exp_w = run(builder(s3_assets, props))
    assert not exp_w
    for key, asset in https_assets.items():
        assert got["assets"][key]["href"] == asset["href"]
        assert "storage:refs" in got["assets"][key]
        got["assets"][key]["href"] = s3_assets[key]["href"]
    assert got == exp
    if check_warnings:
        assert not got_w, [str(w.message) for w in got_w]
    return got


def bucket_of(data, asset_key):
    ref = data["assets"][asset_key]["storage:refs"][0]
    return props_of(data)["storage:schemes"][ref]["bucket"]


def _fields(region):
    fields = {"requester_pays": True}
    if region is not None:
        fields["region"] = region
    return fields


@pytest.mark.parametrize("endpoint,region", ENDPOINTS)
def test_s1_virtual_hosted_endpoints(endpoint, region):
    fields = _fields(region)
    bucket, key = "my-bucket", "path/to/data.tif"
    got = assert_same_as_s3(
        {"data": aws(virtual(bucket, key, endpoint), **fields)},
        {"data": aws(f"s3://{bucket}/{key}", **fields)},
    )
    assert bucket_of(got, "data") == bucket


@pytest.mark.parametrize("endpoint,region", ENDPOINTS)
def test_s2_path_style_endpoints(endpoint, region):
    fields = _fields(region)
    bucket, key = "my-bucket", "path/to/data.tif"
    got = assert_same_as_s3(
        {"data": aws(path(bucket, key, endpoint), **fields)},
        {"data": aws(f"s3://{bucket}/{key}", **fields)},
    )
    assert bucket_of(got, "data") == bucket


@pytest.mark.parametrize(
    "bucket,form,endpoint",
    [
        ("my.dotted.bucket", virtual, "s3.us-west-2.amazonaws.com"),
        ("data.s3.archive", virtual, "s3.us-west-2.amazonaws.com"),
        ("logs.s3-backup", virtual, "s3.amazonaws.com"),
        ("a.b-c.1", virtual, "s3-eu-west-1.amazonaws.com"),
        ("x" * 63, virtual, "s3.us-west-2.amazonaws.com"),
        ("my.dotted.bucket", path, "s3.us-west-2.amazonaws.com"),
        ("123", path, "s3.amazonaws.com"),
    ],
)
def test_s3_complete_bucket_name(bucket, form, endpoint):
    fields = {"region": "us-west-2"}
    got = assert_same_as_s3(
        {"data": aws(form(bucket, "k/data.tif", endpoint), **fields)},
        {"data": aws(f"s3://{bucket}/k/data.tif", **fields)},
    )
    assert bucket_of(got, "data") == bucket


KEYS = [
    "data.tif",
    "dir/sub dir/file name.tif",
    "other-bucket.s3.amazonaws.com/x.tif",
    "s3.us-west-2.amazonaws.com/other-bucket/y.tif",
]


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("form", [virtual, path])
def test_s3_any_object_key(key, form):
    bucket = "key-test-bucket"
    fields = {"region": "us-west-2"}
    got = assert_same_as_s3(
        {"data": aws(form(bucket, key, "s3.us-west-2.amazonaws.com"), **fields)},
        {"data": aws(f"s3://{bucket}/{key}", **fields)},
    )
    assert bucket_of(got, "data") == bucket


def test_s4_collection_assets():
    fields = {"region": "us-west-2", "requester_pays": True}
    https = {
        "a": aws(virtual("coll.bucket", "a.tif", "s3.us-west-2.amazonaws.com"), **fields),
        "b": aws(path("coll.bucket", "b.tif", "s3-us-west-2.amazonaws.com"), **fields),
    }
    s3 = {k: aws(f"s3://coll.bucket/{k}.tif", **fields) for k in https}
    got = assert_same_as_s3(https, s3, builder=make_collection)
    assert len(got["storage:schemes"]) == 1
    assert bucket_of(got, "a") == "coll.bucket"


def test_s4_region_comes_from_field_not_url():
    fields = {"region": "eu-central-1"}
    got = assert_same_as_s3(
        {"data": aws(virtual("my-bucket", "d.tif", "s3.us-west-2.amazonaws.com"), **fields)},
        {"data": aws("s3://my-bucket/d.tif", **fields)},
        check_warnings=False,
    )
    ref = got["assets"]["data"]["storage:refs"][0]
    assert got["properties"]["storage:schemes"][ref]["region"] == "eu-central-1"


def test_s4_url_region_without_field_gives_no_region():
    got = assert_same_as_s3(
        {"data": aws(path("my-bucket", "d.tif", "s3.us-west-2.amazonaws.com"))},
        {"data": aws("s3://my-bucket/d.tif")},
    )
    ref = got["assets"]["data"]["storage:refs"][0]
    assert "region" not in got["properties"]["storage:schemes"][ref]


def test_s4_requester_pays_false_from_field():
    fields = {"region": "us-west-2", "requester_pays": False}
    got = assert_same_as_s3(
        {"data": aws(virtual("my-bucket", "d.tif", "s3.amazonaws.com"), **fields)},
        {"data": aws("s3://my-bucket/d.tif", **fields)},
    )
    ref = got["assets"]["data"]["storage:refs"][0]
    assert got["properties"]["storage:schemes"][ref]["requester_pays"] is False


def test_s4_equal_schemes_shared_across_forms():
    fields = {"region": "us-west-2", "requester_pays": False}
    b = "shared.bucket"
    https = {
        "a": aws(virtual(b, "a.tif", "s3.us-west-2.amazonaws.com"), **fields),
        "b": aws(path(b, "b.tif", "s3.us-west-2.amazonaws.com"), **fields),
        "c": aws(f"s3://{b}/c.tif", **fields),
        "d": aws(virtual(b, "d.tif", "s3-us-west-2.amazonaws.com"), **fields),
        "e": aws(path(b, "e.tif", "s3.amazonaws.com"), **fields),
    }
    s3 = {k: aws(f"s3://{b}/{k}.tif", **fields) for k in https}
    got = assert_same_as_s3(https, s3)
    assert len(got["properties"]["storage:schemes"]) == 1
    refs = {tuple(a["storage:refs"]) for a in got["assets"].values()}
    assert len(refs) == 1


def test_s4_distinct_buckets_get_distinct_schemes():
    fields = {"region": "us-west-2"}
    https = {
        "a": aws(virtual("bucket-one", "a.tif", "s3.us-west-2.amazonaws.com"), **fields),
        "b": aws(path("bucket-two", "b.tif", "s3.us-west-2.amazonaws.com"), **fields),
        "c": aws(path("bucket-one", "c.tif", "s3-us-west-2.amazonaws.com"), **fields),
    }
    s3 = {
        "a": aws("s3://bucket-one/a.tif", **fields),
        "b": aws("s3://bucket-two/b.tif", **fields),
        "c": aws("s3://bucket-one/c.tif", **fields),
    }
    got = assert_same_as_s3(https, s3)
    assert len(got["properties"]["storage:schemes"]) == 2
    assert bucket_of(got, "a") == "bucket-one"
    assert bucket_of(got, "b") == "bucket-two"
    assert got["assets"]["a"]["storage:refs"] == got["assets"]["c"]["storage:refs"]


def test_s4_item_level_v1_fields():
    props = {
        "storage:platform": "AWS",
        "storage:region": "us-west-2",
        "storage:requester_pays": True,
    }
    https = {
        "a": {"href": virtual("item.bucket", "a.tif", "s3.us-west-2.amazonaws.com")},
        "b": {"href": path("item.bucket", "b.tif", "s3.amazonaws.com")},
    }
    s3 = {k: {"href": f"s3://item.bucket/{k}.tif"} for k in https}
    got = assert_same_as_s3(https, s3, props=props)
    assert "storage:platform" not in got["properties"]
    assert bucket_of(got, "b") == "item.bucket"


def test_s4_lowercase_platform():
    https = {
        "data": {
            "href": virtual("my-bucket", "d.tif", "s3.us-west-2.amazonaws.com"),
            "storage:platform": "aws",
            "storage:region": "us-west-2",
        }
    }
    s3 = {
        "data": {
            "href": "s3://my-bucket/d.tif",
            "storage:platform": "aws",
            "storage:region": "us-west-2",
        }
    }
    got = assert_same_as_s3(https, s3)
    assert bucket_of(got, "data") == "my-bucket"




@pytest.mark.parametrize(
    "bad_href",
    [
        "https://example.com/data.tif",
        "https://s3.us-west-2.amazonaws.com.evil.example/my-bucket/data.tif",
        "https://example.com/my-bucket.s3.amazonaws.com/data.tif",
        "https://acct.blob.core.windows.net/container/data.tif",
        "relative/data.tif",
    ],
)
def test_s5_non_s3_href_left_unmigrated(bad_href):
    assets = {
        "bad": aws(bad_href, region="us-west-2"),
        "good": aws(
            "https://good-bucket.s3.us-west-2.amazonaws.com/x.tif", region="us-west-2"
        ),
    }
    got, ws = run(make_item(assets))
    assert ws
    bad = got["assets"]["bad"]
    assert "storage:refs" not in bad
    assert bad["href"] == bad_href
    assert bad["storage:platform"] == "AWS"
    assert bucket_of(got, "good") == "good-bucket"
    assert len(got["properties"]["storage:schemes"]) == 1


def test_s6_s3_href_migration_unchanged():
    assets = {
        "a": aws("s3://my-bucket/a.tif", region="us-west-2", requester_pays=True)
    }
    got, ws = run(make_item(assets))
    assert not ws
    assert got["assets"]["a"] == {
        "href": "s3://my-bucket/a.tif",
        "storage:refs": ["aws-us-west-2"],
    }
    assert got["properties"]["storage:schemes"] == {
        "aws-us-west-2": {
            "type": "aws-s3",
            "platform": "https://{bucket}.s3.{region}.amazonaws.com",
            "region": "us-west-2",
            "requester_pays": True,
            "bucket": "my-bucket",
        }
    }
    assert V2 in got["stac_extensions"]
    assert V1 not in got["stac_extensions"]


def test_s6_azure_migration_unchanged():
    assets = {
        "a": {
            "href": "https://acct.blob.core.windows.net/c/x.tif",
            "storage:platform": "Azure",
        }
    }
    got, ws = run(make_item(assets))
    assert not ws
    assert got["assets"]["a"]["storage:refs"] == ["azure"]
    assert got["properties"]["storage:schemes"] == {
        "azure": {
            "type": "ms-azure",
            "platform": "https://{account}.blob.core.windows.net",
            "account": "acct",
        }
    }


def test_s6_unsupported_platform_unchanged():
    assets = {"a": {"href": "gs://bucket/x.tif", "storage:platform": "GCP"}}
    got, ws = run(make_item(assets))
    assert ws
    assert "storage:refs" not in got["assets"]["a"]
    assert got["assets"]["a"]["storage:platform"] == "GCP"
    assert "storage:schemes" not in got["properties"]


def test_s6_azure_with_s3_https_href_not_migrated():
    assets = {
        "a": {
            "href": "https://my-bucket.s3.us-west-2.amazonaws.com/x.tif",
            "storage:platform": "AZURE",
        }
    }
    got, ws = run(make_item(assets))
    assert ws
    assert "storage:refs" not in got["assets"]["a"]
    assert got["assets"]["a"]["storage:platform"] == "AZURE"
    assert "storage:schemes" not in got["properties"]
