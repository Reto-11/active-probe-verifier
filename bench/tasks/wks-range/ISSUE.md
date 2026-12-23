# WKS records accept services that do not exist

A WKS record (RFC 1035) lists service numbers as a bitmap. Service numbers are
16-bit, so the bitmap has at most 8,192 bytes. dnspython accepts more:

    dns.rdata.from_text("IN", "WKS", "10.0.0.1 udp 65536")

gives a record with an 8,193-byte bitmap, and a large number such as
`4000000000` allocates hundreds of megabytes first.

A service above 65535 must be rejected: from text with
`dns.exception.SyntaxError` (without building the bitmap), and a bitmap longer
than 8,192 bytes passed to the `WKS` constructor, or read from wire format, must
not give a record (the constructor raises `ValueError`, wire reading a
`dns.exception.DNSException`). Everything up to and including 65535 and 8,192
bytes stays valid.
