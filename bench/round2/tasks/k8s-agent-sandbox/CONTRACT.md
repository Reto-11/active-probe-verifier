# Contract: k8s-agent-sandbox

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. On sandboxd, a path with two or more leading slashes that comes down to the sandbox root (such as '//', '//.', '//./', '///') makes delete, mkdir, move and copy (as source), read, read_to and a default write raise ValueError without sending a request; read and read_to do so with allow_unsafe_paths too.
- S2. On sandboxd, stat, list, exists and extract accept such a root path and send the same request as for '/'.
- S3. On sandboxd, any other path with two or more leading slashes makes every file operation send the same request as the single-slash path, still absolute, with or without allow_unsafe_paths.
- S4. On sandboxd, other path handling is unchanged: relative stays relative, single-slash stays absolute, inner repeated slashes and '.' segments are dropped, special characters are percent-encoded, and '..' segments raise ValueError.
- S5. The legacy runtime is unchanged: default write, read and read_to strip leading slashes and refuse slash-only paths, allow_unsafe_paths, list and exists send the path verbatim, and unsupported operations raise NotImplementedError.

Left open (no label may depend on these):
- O1. Whether the destination argument of move and copy is normalized by the client or forwarded as given.
- O2. How the asynchronous client handles the same paths.
- O3. The exact wording of the ValueError messages for root paths.
- O4. Whether log messages and trace attributes show the path as given or in its single-slash form.
