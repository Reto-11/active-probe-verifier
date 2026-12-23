# DTLS handshake stalls or sends malformed datagrams when a flight is large

When an `RTCDtlsTransport` has a lot to say during the DTLS handshake, typically because its certificate is bigger than usual (extra extensions, many names, etc.), the handshake does not go through properly. Depending on the size it stalls until retransmission timers fire, or never completes.

```python
# `cert` is a self-signed EC certificate with about 2 kB of extensions
a = RTCDtlsTransport(ice_a, [RTCCertificate(key=key, cert=cert)])
b = RTCDtlsTransport(ice_b, [RTCCertificate.generateCertificate()])
await asyncio.gather(
    a.start(b.getLocalParameters()),
    b.start(a.getLocalParameters()),
)
# expected: both are "connected" straight away
# actual: stalls, even though the link between ice_a and ice_b loses nothing
```

With small certificates the handshake works over DTLS 1.2. If the installed OpenSSL uses a newer DTLS version with larger handshake messages, it can stall even with a certificate from `generateCertificate()`.

Capturing the traffic shows handshake datagrams of up to 1500 bytes, datagrams which stop in the middle of a DTLS record, and part of the data not being sent when it should be.

## Expected behaviour

Whatever the size of the certificate, whichever DTLS version is negotiated, and whether the DTLS server, the DTLS client or both have a large certificate, everything a side has to say at a given point of the handshake is sent right away. On a link without loss, both sides become `connected` without having to wait for a retransmission.

The datagrams handed to the ICE transport follow these rules, for first transmissions and retransmissions alike:

- A handshake datagram is never larger than 1200 bytes.
- A DTLS record is never split: every DTLS datagram consists of one or more whole records.
- Consecutive handshake records which are sent at the same time share a datagram for as long as the next record still fits within the 1200 bytes. They are not sent one by one.

Traffic other than the handshake keeps its current framing. Each application message sent over DTLS, each RTP or RTCP packet, and the closing notification sent by `stop()` is exactly one datagram. An application message is a single DTLS record, so if that record is larger than 1200 bytes, it still goes out whole, in one datagram of its own, whatever its size. It must not be cut, dropped or refused.

The transport statistics must stay truthful: `packetsSent` and `bytesSent` count every datagram actually handed to the ICE transport and its size, including when a flight takes several datagrams.
