# Contract: infisicalsdk

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Services of type postgres, mysql and ssh parse in access bundles and in fetched, listed and newly created sessions, and host, port, database, tls and description (the last on any service type) are exposed as attributes with the values sent and accepted as keyword arguments by both service classes.
- S2. For any service type, every field other than id, name, type (and accessBundleId for access bundle services) may be left out, including hostPattern, and then reads as None.
- S3. tls is kept as a plain dict exactly as returned, including False and null entries inside it.
- S4. to_dict() and to_json() include the new fields under the API's names, leave out a service's fields that are None, and reading the output back gives an equal service.
- S5. Existing behaviour stays: HTTP and MCP services read and serialize as before, unknown fields are ignored, missing always-present fields are still an error, and today's fields keep their positional argument order in both classes.

Left open (no label may depend on these):
- O1. Whether values are validated or coerced, such as a port sent as a string or an unknown service type.
- O2. Where the new fields come in the positional argument order after today's fields.
- O3. Which exception type or message is raised when an always-present field is missing.
- O4. Whether services passed when creating a session are checked on the client side, and how that is documented.
