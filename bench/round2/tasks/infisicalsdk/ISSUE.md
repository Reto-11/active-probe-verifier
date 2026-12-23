# Agent Vault: database and SSH services can't be read

Our Agent Vault access bundles now contain Postgres, MySQL and SSH services next to the HTTP and MCP ones. As soon as a response includes one of them, the SDK can't read the response. The same happens with services carried by a session.

```python
from infisical_sdk.api_types import SingleAgentVaultAccessBundleResponse

SingleAgentVaultAccessBundleResponse.from_dict({"accessBundle": {
    "id": "b1", "name": "prod",
    "services": [{
        "id": "s1", "accessBundleId": "b1", "name": "orders-db", "type": "postgres",
        "description": "Orders replica", "host": "db.internal", "port": 5432, "database": "orders",
        "tls": {"enabled": True, "verify": True, "ca": None},
    }],
}})
# TypeError
```

If I add a dummy `hostPattern` to the data, it parses, but the connection details and the description are missing from the result.

## Expected

A service of any type (`http`, `mcp`, `postgres`, `mysql`, `ssh`) can be read wherever the API returns one: in an access bundle (`AgentVaultService`), and in a session that is fetched, listed or just created (`AgentVaultInlineService`).

- `host`, `port`, `database`, `tls` and `description` are available as attributes under those names, with the values the API sent. `description` can appear on a service of any type. The two service classes also accept these names as keyword arguments.
- The API only sends the fields that apply to a service. Whatever the type, only `id`, `name` and `type` are always there, plus `accessBundleId` for a service in an access bundle. Any other field that is left out, `hostPattern` included, reads as `None`.
- `tls` stays a plain dict exactly as the API returned it, including `False` and null entries inside it, like `credential` today.
- `to_dict()` and `to_json()` include the new fields under the same names, and still leave out a service's fields that are `None`. Reading that output back gives an equal service.

Everything else should stay as it is: HTTP and MCP services read and serialize as before, fields the SDK doesn't know are ignored, a service without one of the always-present fields is still an error, and code that builds either class with today's fields as positional arguments keeps working with the same meaning.
