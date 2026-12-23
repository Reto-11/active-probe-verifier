# Contract: aiortc

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. On a loss-free link the handshake completes on both sides without waiting for a retransmission, whatever the certificate size, the negotiated DTLS version and whichever side (server, client or both) has the large certificate.
- S2. No handshake datagram is larger than 1200 bytes, for first transmissions and retransmissions alike.
- S3. Every DTLS datagram consists of one or more whole DTLS records; a record is never split across datagrams, including in retransmissions.
- S4. Consecutive handshake records sent at the same time share a datagram for as long as the next record still fits within 1200 bytes.
- S5. Each application message, RTP packet, RTCP packet and closing notification is exactly one datagram; an application record larger than 1200 bytes goes out whole in a single datagram.
- S6. packetsSent and bytesSent count every datagram handed to the ICE transport and its size, including flights of several datagrams.

Left open (no label may depend on these):
- O1. How a large handshake message is divided into DTLS records, and hence the exact number of datagrams in a flight.
- O2. How the receiving side delivers an application message larger than its 1500 byte read size.
- O3. What happens to the remaining datagrams of a flight if the ICE transport raises an error part way through sending it.
- O4. Whether the 1200 byte limit should be configurable or discovered from the path.
- O5. Whether an alert is sent to the peer when the handshake fails.
