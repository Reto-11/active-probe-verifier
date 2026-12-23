import copy
import warnings

import pytest

from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object

V1 = "https://stac-extensions.github.io/storage/v1.0.0/schema.json"

ENDPOINTS = [
    "s3.us-west-2.amazonaws.com",
    "s3-us-west-2.amazonaws.com",
    "s3.amazonaws.com",
    "s3.eu-central-1.amazonaws.com",
    "s3-eu-west-1.amazonaws.com",
    "s3.us-gov-west-1.amazonaws.com",
]

BUCKETS = [
    "my-bucket",
    "a",
    "abc",
    "bucket123",
    "my.bucket",
    "a.b.c.d",
    "s3-data",
    "data.s3.logs",
    "my.s3.us-west-2.bucket",
    "x" * 63,
    "1-2-3",
]

KEYS = [
    "data.tif",
    "a/b/c.tif",
    "dir/with space.tif",
    "x%20y.tif",
    "a//b",
    "s3.amazonaws.com/x",
    "nested/bucket.s3.amazonaws.com/y",
    "data.tif?versionId=abc",
    "key#frag",
    "ünï.tif",
    "a.b.c",
    "https://example.com/inner",
]


def virtual(bucket, key, endpoint="s3.us-west-2.amazonaws.com"):
    return f"https://{bucket}.{endpoint}/{key}"


def path(bucket, key, endpoint="s3.us-west-2.amazonaws.com"):
    return f"https://{endpoint}/{bucket}/{key}"


def make_item(assets, props=None):
    p = {"datetime": "2024-01-01T00:00:00Z"}
    if props:
        p.update(props)
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "id": "scene",
        "stac_extensions": [V1],
        "geometry": {"type": "Point", "coordinates": [0, 0]},
        "bbox": [0, 0, 0, 0],
        "properties": p,
        "links": [],
        "assets": assets,
    }


def make_collection(assets, extra=None):
    d = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "id": "coll",
        "description": "d",
        "license": "proprietary",
        "extent": {
            "spatial": {"bbox": [[0, 0, 0, 0]]},
            "temporal": {"interval": [["2024-01-01T00:00:00Z", None]]},
        },
        "links": [],
        "stac_extensions": [V1],
        "assets": assets,
    }
    if extra:
        d.update(extra)
    return d


def migrate(data):
    """Migrate in place; return list of warnings raised."""
    info = identify_stac_object(data)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        STORAGE_EXTENSION_HOOKS.migrate(
            data, info.version_range.latest_valid_version(), info
        )
    return list(w)


def migrate_item_asset(href, **fields):
    asset = {"href": href, "storage:platform": "AWS"}
    asset.update(fields)
    data = make_item({"data": asset})
    w = migrate(data)
    return data, w


def parse_warnings(w):
    return [x for x in w if issubclass(x.category, UserWarning)]


def scheme_of(data, asset="data", container=None):
    container = data["properties"] if container is None else container
    refs = data["assets"][asset].get("storage:refs")
    assert refs, f"asset {asset} not migrated: {data['assets'][asset]}"
    assert len(refs) == 1
    return container["storage:schemes"][refs[0]]


# ---------- reported case ----------


def test_reported_example():
    href = "https://my-bucket.s3.us-west-2.amazonaws.com/data.tif"
    data, w = migrate_item_asset(href, **{"storage:region": "us-west-2"})
    assert not parse_warnings(w)
    s = scheme_of(data)
    assert s["bucket"] == "my-bucket"
    assert s["region"] == "us-west-2"
    assert data["assets"]["data"]["href"] == href
    assert "storage:platform" not in data["assets"]["data"]
    assert "storage:region" not in data["assets"]["data"]


def test_reported_example_equals_s3_version():
    https = make_item(
        {
            "data": {
                "href": "https://my-bucket.s3.us-west-2.amazonaws.com/data.tif",
                "storage:platform": "AWS",
                "storage:region": "us-west-2",
            }
        }
    )
    s3 = copy.deepcopy(https)
    s3["assets"]["data"]["href"] = "s3://my-bucket/data.tif"
    migrate(https)
    migrate(s3)
    https["assets"]["data"]["href"] = "s3://my-bucket/data.tif"
    assert https == s3


# ---------- all styles, endpoints, buckets ----------


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("style", [virtual, path], ids=["virtual", "path"])
def test_endpoint_and_style_basic(style, endpoint):
    data, w = migrate_item_asset(style("my-bucket", "data.tif", endpoint))
    assert not parse_warnings(w)
    assert scheme_of(data)["bucket"] == "my-bucket"


@pytest.mark.parametrize("bucket", BUCKETS)
def test_bucket_names_complete_all_forms(bucket):
    hrefs = [f"s3://{bucket}/k.tif"]
    for ep in ENDPOINTS:
        hrefs.append(virtual(bucket, "k.tif", ep))
        hrefs.append(path(bucket, "k.tif", ep))
    for href in hrefs:
        data, w = migrate_item_asset(href)
        assert not parse_warnings(w), href
        assert scheme_of(data)["bucket"] == bucket, href


@pytest.mark.parametrize("key", KEYS)
def test_object_keys_all_forms(key):
    hrefs = [
        f"s3://my-bucket/{key}",
        virtual("my-bucket", key),
        path("my-bucket", key),
        virtual("my.dotted-bucket", key, "s3.amazonaws.com"),
        path("my.dotted-bucket", key, "s3-eu-west-1.amazonaws.com"),
    ]
    for href in hrefs:
        data, w = migrate_item_asset(href)
        assert not parse_warnings(w), href
        expected = "my.dotted-bucket" if "dotted" in href else "my-bucket"
        assert scheme_of(data)["bucket"] == expected, href
        assert data["assets"]["data"]["href"] == href


def test_dotted_bucket_virtual_hosted_not_truncated():
    data, _ = migrate_item_asset("https://my.data.bucket.s3.amazonaws.com/x.tif")
    assert scheme_of(data)["bucket"] == "my.data.bucket"


def test_bucket_containing_s3_label_virtual_hosted():
    data, _ = migrate_item_asset(
        "https://data.s3.logs.s3.us-west-2.amazonaws.com/x.tif"
    )
    assert scheme_of(data)["bucket"] == "data.s3.logs"


def test_path_style_key_looks_like_host_or_bucket():
    data, _ = migrate_item_asset(
        "https://s3.us-west-2.amazonaws.com/real-bucket/other.s3.amazonaws.com/k"
    )
    assert scheme_of(data)["bucket"] == "real-bucket"


def test_virtual_style_key_looks_like_path():
    data, _ = migrate_item_asset(
        "https://real-bucket.s3.amazonaws.com/other-bucket/k.tif"
    )
    assert scheme_of(data)["bucket"] == "real-bucket"


# ---------- equivalence with s3:// ----------


def _equiv(href_https, bucket, key, **fields):
    a = {"href": href_https, "storage:platform": "AWS"}
    a.update(fields)
    b = dict(a, href=f"s3://{bucket}/{key}")
    d1, d2 = make_item({"data": a}), make_item({"data": b})
    w1, w2 = migrate(d1), migrate(d2)
    assert not parse_warnings(w1)
    assert not parse_warnings(w2)
    assert d1["assets"]["data"]["href"] == href_https
    d1["assets"]["data"]["href"] = d2["assets"]["data"]["href"]
    assert d1 == d2


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("style", [virtual, path], ids=["virtual", "path"])
@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"storage:region": "us-west-2"},
        {"storage:region": "EU-Central-1", "storage:requester_pays": True},
        {"storage:requester_pays": False},
        {"storage:tier": "Standard", "storage:region": "us-east-1"},
    ],
)
def test_equivalent_to_s3_scheme(style, endpoint, fields):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _equiv(style("b.k-1", "dir/file.tif", endpoint), "b.k-1", "dir/file.tif", **fields)


def test_region_not_taken_from_url():
    data, _ = migrate_item_asset("https://my-bucket.s3.us-west-2.amazonaws.com/d.tif")
    s = scheme_of(data)
    assert "region" not in s
    assert "requester_pays" not in s


def test_url_region_differs_from_field_region():
    data, _ = migrate_item_asset(
        "https://my-bucket.s3.us-west-2.amazonaws.com/d.tif",
        **{"storage:region": "eu-west-1"},
    )
    assert scheme_of(data)["region"] == "eu-west-1"
    assert data["assets"]["data"]["storage:refs"] == ["aws-eu-west-1"]


def test_requester_pays_only_from_field():
    data, _ = migrate_item_asset(
        "https://s3.amazonaws.com/my-bucket/d.tif", **{"storage:requester_pays": True}
    )
    assert scheme_of(data)["requester_pays"] is True


def test_item_level_fields_used_with_https_hrefs():
    data = make_item(
        {
            "a": {"href": virtual("b1", "x.tif")},
            "b": {"href": path("b2", "y.tif")},
        },
        props={
            "storage:platform": "AWS",
            "storage:region": "us-west-2",
            "storage:requester_pays": True,
        },
    )
    ref = copy.deepcopy(data)
    ref["assets"]["a"]["href"] = "s3://b1/x.tif"
    ref["assets"]["b"]["href"] = "s3://b2/y.tif"
    w = migrate(data)
    migrate(ref)
    assert not parse_warnings(w)
    data["assets"]["a"]["href"] = "s3://b1/x.tif"
    data["assets"]["b"]["href"] = "s3://b2/y.tif"
    assert data == ref
    assert "storage:platform" not in data["properties"]


def test_lowercase_platform_value():
    data = make_item(
        {"data": {"href": virtual("bk", "k"), "storage:platform": "aws"}}
    )
    migrate(data)
    assert scheme_of(data)["bucket"] == "bk"


# ---------- sharing of schemes ----------


def test_same_bucket_different_styles_share_scheme():
    hrefs = ["s3://bk/a.tif"]
    for ep in ENDPOINTS:
        hrefs += [virtual("bk", "b.tif", ep), path("bk", "c/d.tif", ep)]
    assets = {
        f"a{i}": {"href": h, "storage:platform": "AWS", "storage:region": "us-west-2"}
        for i, h in enumerate(hrefs)
    }
    data = make_item(assets)
    w = migrate(data)
    assert not parse_warnings(w)
    refs = {tuple(a["storage:refs"]) for a in data["assets"].values()}
    assert len(refs) == 1
    assert len(data["properties"]["storage:schemes"]) == 1


def test_different_buckets_get_different_schemes():
    assets = {
        "a": {"href": virtual("bk1", "x"), "storage:platform": "AWS"},
        "b": {"href": path("bk2", "x"), "storage:platform": "AWS"},
        "c": {"href": "s3://bk3/x", "storage:platform": "AWS"},
        "d": {"href": virtual("bk1", "y"), "storage:platform": "AWS"},
    }
    data = make_item(assets)
    migrate(data)
    schemes = data["properties"]["storage:schemes"]
    assert len(schemes) == 3
    buckets = {
        k: data["properties"]["storage:schemes"][data["assets"][k]["storage:refs"][0]][
            "bucket"
        ]
        for k in assets
    }
    assert buckets == {"a": "bk1", "b": "bk2", "c": "bk3", "d": "bk1"}
    assert data["assets"]["a"]["storage:refs"] == data["assets"]["d"]["storage:refs"]


def test_different_regions_same_bucket_not_shared():
    assets = {
        "a": {
            "href": virtual("bk", "x"),
            "storage:platform": "AWS",
            "storage:region": "us-west-2",
        },
        "b": {
            "href": virtual("bk", "x"),
            "storage:platform": "AWS",
            "storage:region": "eu-west-1",
        },
    }
    data = make_item(assets)
    migrate(data)
    assert data["assets"]["a"]["storage:refs"] != data["assets"]["b"]["storage:refs"]
    assert len(data["properties"]["storage:schemes"]) == 2


# ---------- collections ----------


def test_collection_https_equivalent_to_s3():
    def build(h1, h2):
        return make_collection(
            {
                "a": {
                    "href": h1,
                    "storage:platform": "AWS",
                    "storage:region": "us-west-2",
                },
                "b": {"href": h2, "storage:platform": "AWS"},
            }
        )

    c1 = build(virtual("bk-a", "x/y.tif"), path("bk.b", "z.tif", "s3.amazonaws.com"))
    c2 = build("s3://bk-a/x/y.tif", "s3://bk.b/z.tif")
    w = migrate(c1)
    migrate(c2)
    assert not parse_warnings(w)
    c1["assets"]["a"]["href"] = "s3://bk-a/x/y.tif"
    c1["assets"]["b"]["href"] = "s3://bk.b/z.tif"
    assert c1 == c2
    assert len(c1["storage:schemes"]) == 2


# ---------- non-S3 hrefs ----------

NON_S3 = [
    "https://example.com/data.tif",
    "https://example.com/my-bucket/data.tif",
    "https://my-bucket.blob.core.windows.net/c/data.tif",
    "https://storage.googleapis.com/my-bucket/data.tif",
    "https://my-bucket.s3.us-west-2.amazonaws.com.evil.com/data.tif",
    "https://s3.amazonaws.com.evil.com/my-bucket/data.tif",
    "https://evil.com/s3.amazonaws.com/my-bucket/data.tif",
    "https://my-bucket.notamazonaws.com/data.tif",
    "https://my-bucket.s3.us-west-2.example.com/data.tif",
    "https://ec2.us-west-2.amazonaws.com/my-bucket/data.tif",
    "gs://my-bucket/data.tif",
    "/local/path/data.tif",
    "data.tif",
    "",
]


@pytest.mark.parametrize("href", NON_S3)
def test_non_s3_href_left_unmigrated_with_warning(href):
    data, w = migrate_item_asset(href, **{"storage:region": "us-west-2"})
    assert parse_warnings(w)
    a = data["assets"]["data"]
    assert "storage:refs" not in a
    assert a["storage:platform"] == "AWS"
    assert a["href"] == href
    assert "storage:schemes" not in data["properties"]


def test_bad_asset_does_not_block_others():
    data = make_item(
        {
            "bad": {"href": "https://example.com/x.tif", "storage:platform": "AWS"},
            "good1": {"href": virtual("bk", "x.tif"), "storage:platform": "AWS"},
            "good2": {"href": path("bk2", "x.tif"), "storage:platform": "AWS"},
            "good3": {"href": "s3://bk3/x.tif", "storage:platform": "AWS"},
        }
    )
    w = migrate(data)
    assert parse_warnings(w)
    assert "storage:refs" not in data["assets"]["bad"]
    schemes = data["properties"]["storage:schemes"]
    got = {
        k: schemes[data["assets"][k]["storage:refs"][0]]["bucket"]
        for k in ("good1", "good2", "good3")
    }
    assert got == {"good1": "bk", "good2": "bk2", "good3": "bk3"}


def test_bad_asset_first_and_last_ordering():
    data = make_item(
        {
            "g1": {"href": virtual("bk", "x"), "storage:platform": "AWS"},
            "bad": {"href": "https://example.com/x", "storage:platform": "AWS"},
            "g2": {"href": path("bk", "y"), "storage:platform": "AWS"},
        }
    )
    migrate(data)
    assert data["assets"]["g1"]["storage:refs"] == data["assets"]["g2"]["storage:refs"]
    assert "storage:refs" not in data["assets"]["bad"]


def test_item_level_props_kept_when_some_asset_unmigrated():
    data = make_item(
        {
            "bad": {"href": "https://example.com/x"},
            "good": {"href": virtual("bk", "x")},
        },
        props={"storage:platform": "AWS", "storage:region": "us-west-2"},
    )
    w = migrate(data)
    assert parse_warnings(w)
    assert data["properties"]["storage:platform"] == "AWS"
    assert "storage:refs" in data["assets"]["good"]


# ---------- unchanged behaviour ----------


def test_s3_scheme_unchanged():
    data, w = migrate_item_asset(
        "s3://my-bucket/data.tif",
        **{"storage:region": "us-west-2", "storage:requester_pays": True},
    )
    assert not parse_warnings(w)
    assert data["assets"]["data"]["storage:refs"] == ["aws-us-west-2"]
    s = data["properties"]["storage:schemes"]["aws-us-west-2"]
    assert s["bucket"] == "my-bucket"
    assert s["region"] == "us-west-2"
    assert s["requester_pays"] is True
    assert s["platform"] == "https://{bucket}.s3.{region}.amazonaws.com"


def test_s3_without_region_key_is_aws():
    data, _ = migrate_item_asset("s3://my-bucket/data.tif")
    assert data["assets"]["data"]["storage:refs"] == ["aws"]


def test_s3_without_key_slash_still_unmigrated():
    data, w = migrate_item_asset("s3://my-bucket")
    assert parse_warnings(w)
    assert "storage:refs" not in data["assets"]["data"]


def test_azure_still_migrates():
    data = make_item(
        {
            "data": {
                "href": "https://acct.blob.core.windows.net/c/x.tif",
                "storage:platform": "AZURE",
            }
        }
    )
    w = migrate(data)
    assert not parse_warnings(w)
    s = scheme_of(data)
    assert s["account"] == "acct"
    assert data["assets"]["data"]["storage:refs"] == ["azure"]


def test_azure_bad_href_still_warns():
    data = make_item(
        {
            "data": {
                "href": "https://my-bucket.s3.amazonaws.com/x.tif",
                "storage:platform": "AZURE",
            }
        }
    )
    w = migrate(data)
    assert parse_warnings(w)
    assert "storage:refs" not in data["assets"]["data"]


def test_gcp_still_unsupported_even_with_s3_like_href():
    data = make_item(
        {"data": {"href": virtual("bk", "x"), "storage:platform": "GCP"}}
    )
    w = migrate(data)
    assert parse_warnings(w)
    assert "storage:refs" not in data["assets"]["data"]
    assert data["assets"]["data"]["storage:platform"] == "GCP"


def test_asset_without_platform_untouched():
    data = make_item({"data": {"href": virtual("bk", "x")}})
    migrate(data)
    assert "storage:refs" not in data["assets"]["data"]


def test_tier_still_warns_and_stays():
    data, w = migrate_item_asset(virtual("bk", "x"), **{"storage:tier": "Standard"})
    assert any("tier" in str(x.message) for x in parse_warnings(w))
    assert data["assets"]["data"]["storage:tier"] == "Standard"
    assert "storage:refs" in data["assets"]["data"]


# ---------- larger input ----------


def test_many_assets_mixed_styles():
    assets = {}
    expected = {}
    for i in range(150):
        bucket = f"bucket-{i % 25}.part{i % 3}"
        ep = ENDPOINTS[i % len(ENDPOINTS)]
        key = f"dir{i}/sub/file{i}.tif"
        href = [f"s3://{bucket}/{key}", virtual(bucket, key, ep), path(bucket, key, ep)][
            i % 3
        ]
        assets[f"a{i}"] = {
            "href": href,
            "storage:platform": "AWS",
            "storage:region": "us-west-2",
        }
        expected[f"a{i}"] = bucket
    data = make_item(assets)
    w = migrate(data)
    assert not parse_warnings(w)
    schemes = data["properties"]["storage:schemes"]
    for k, b in expected.items():
        assert schemes[data["assets"][k]["storage:refs"][0]]["bucket"] == b
    assert len(schemes) == len(set(expected.values()))
