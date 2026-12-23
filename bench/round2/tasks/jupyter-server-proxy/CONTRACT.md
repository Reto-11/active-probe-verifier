# Contract: jupyter-server-proxy

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An HTTP request whose percent-decoded host contains, at any position, a character other than a letter or digit of any script, underscore, hyphen or dot gets a 403 and no backend is contacted.
- S2. Such a host is refused whatever host_allowlist says, whether it is a callable returning True or a list containing that exact string.
- S3. The refusal applies to all HTTP methods, event-stream requests, WebSocket connections (refused or closed with no backend contact), and both the plain and the absolute URL forms.
- S4. Hosts made only of permitted characters, including non-ASCII letters, underscores and permitted characters written percent-encoded, are still proxied when the allowlist accepts them.
- S5. The allowlist still decides about well-formed hosts and a callable receives the decoded host; /proxy/<port>/... and the path and query after the host and port are unaffected.

Left open (no label may depend on these):
- O1. Whether a callable host_allowlist is still invoked for a host that is refused because of its characters.
- O2. The wording of the 403 response body and of any log message.
- O3. Whether a WebSocket with a malformed host is refused during the handshake or closed right after it, and with which close code.
- O4. Which error status is returned when the percent-encoded bytes of the host are not valid UTF-8.
