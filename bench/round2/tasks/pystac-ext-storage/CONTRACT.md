# Contract: pystac-ext-storage

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An AWS asset with a virtual-hosted https href migrates with the right bucket for the s3.<region>, s3-<region> and region-less s3 amazonaws.com endpoints.
- S2. An AWS asset with a path-style https href migrates with the right bucket for the same three endpoint forms.
- S3. The scheme's bucket is the complete bucket name for any name S3 allows, including names with dots, and for any object key, whatever text the key contains.
- S4. Apart from the unchanged href, the result for an item or collection equals that of the s3:// form: no parse warning, region and requester_pays only from the v1 fields, and equal schemes shared.
- S5. An AWS asset whose href does not point at S3 stays unmigrated with a UserWarning, while other assets in the same item still migrate.
- S6. Migration of s3:// hrefs and the handling of non-AWS platforms are unchanged.

Left open (no label may depend on these):
- O1. Whether plain http:// S3 URLs, or URLs with upper-case scheme or host, are recognised.
- O2. How dual-stack, FIPS, accelerate, website, access point and amazonaws.com.cn endpoints are treated.
- O3. What happens when the href names only a bucket, with no slash or object key after it.
- O4. Whether a mismatch between the region in the URL and storage:region should produce a warning.
