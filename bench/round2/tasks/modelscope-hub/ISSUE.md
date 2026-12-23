# Intra-cloud acceleration stays off for good after one failed region lookup

When I download from a machine inside the cloud, the client looks up the region and sends it as the `x-aliyun-region-id` header on download requests. The lookup has two steps: ask the endpoint (`/api/v1/repos/internalAccelerationInfo`) for a query address, then ask that address for the region name.

If the network has a hiccup during the first lookup, the header is missing from every later download made with the same `HubApi` object, even though the network recovers right away. Only creating a new client helps.

## Example

1. Create one `HubApi` and keep it for the whole session.
2. Download a file while the endpoint is briefly unreachable for the lookup. No region header is sent, which is fine.
3. The endpoint is reachable again. Download more files with the same object.
4. There is still no `x-aliyun-region-id` header, and no new lookup is made.

I also see this on a healthy but slightly slow network: an endpoint that needs a few hundred milliseconds to answer is treated as if it were not there.

## Expected behaviour

A lookup has failed when either of its two steps gets no answer (connection refused or dropped, or a timeout) or gets a 5xx response. A failed lookup says nothing about where the machine is, so it must not be remembered as "no region". The request goes ahead without the header, and the next time the same client needs the region it does the whole lookup again.

A broken route must not cost a lookup on every file, though. After two failed lookups, whichever step failed in each, that client stops looking and carries on without the header.

A step that answers within half a second is healthy, and the lookup must succeed even if both steps are that slow. A step that never answers must not hold things up: one lookup may take 5 seconds at most.

A lookup that completes is final for that client, including when it follows a failed one and when several threads need the region at once. This applies both when it yields a region and when the endpoint answers normally but gives no query address (no region). No further lookup is made.

The rest should stay as it is: a region I configure explicitly is sent without any lookup, turning intra-cloud acceleration off means no lookup and no header, and each client keeps its own lookup state.
