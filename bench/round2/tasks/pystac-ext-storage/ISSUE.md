# AWS assets with https S3 URLs are not migrated from storage extension v1

When I migrate an item that uses storage extension v1.0.0, assets with `storage:platform: AWS` are only upgraded to v2 if their href starts with `s3://`. Many of our catalogs use the https URL of the same object, and those assets are left behind with a warning.

```python
from pystac.extensions.storage import STORAGE_EXTENSION_HOOKS
from pystac.serialization.identify import identify_stac_object
data = {
    "type": "Feature", "stac_version": "1.1.0", "id": "scene",
    "stac_extensions": ["https://stac-extensions.github.io/storage/v1.0.0/schema.json"],
    "geometry": {"type": "Point", "coordinates": [0, 0]}, "bbox": [0, 0, 0, 0],
    "properties": {"datetime": "2024-01-01T00:00:00Z"}, "links": [],
    "assets": {"data": {
        "href": "https://my-bucket.s3.us-west-2.amazonaws.com/data.tif",
        "storage:platform": "AWS", "storage:region": "us-west-2"}},
}
info = identify_stac_object(data)
STORAGE_EXTENSION_HOOKS.migrate(data, info.version_range.latest_valid_version(), info)
# UserWarning: Could not parse bucket/account from href. The following assets were not migrated: ['data']
```

The asset gets no `storage:refs`, and the item gets no `storage:schemes`.

I expect an AWS asset to migrate whichever of these ways its S3 object is addressed:

- `s3://<bucket>/<key>`
- virtual-hosted style: `https://<bucket>.<endpoint>/<key>`
- path style: `https://<endpoint>/<bucket>/<key>`

where `<endpoint>` is `s3.<region>.amazonaws.com`, the older `s3-<region>.amazonaws.com`, or `s3.amazonaws.com` with no region. This should hold for any bucket name S3 allows and any object key, and the scheme's `bucket` must be the complete bucket name.

The way the URL is written should make no other difference: apart from the href, which is kept as it was, the migrated item or collection should be the same as if the asset had used `s3://<bucket>/<key>`, with no parse warning. In particular, `region` and `requester_pays` still come only from the v1 `storage:` fields, not from the URL, and assets whose schemes are equal still share one scheme.

An AWS asset whose href does not point at S3 at all should still be left unmigrated with a `UserWarning`, as above, without stopping other assets in the same item from migrating. Migration of `s3://` hrefs and the handling of other platforms should not change.
