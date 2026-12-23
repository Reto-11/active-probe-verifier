import asyncio
import datetime
import math
import time

import pytest
from aiortc import RTCCertificate, RTCDtlsTransport
from aiortc.rtcdtlstransport import RTCDtlsFingerprint, RTCDtlsParameters
from aiortc.rtp import RtcpRrPacket, RtpPacket
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

MAX_DATAGRAM = 1200


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
class Link:
    """Shared log of every datagram handed to an ICE transport."""

    def __init__(self):
        self.log = []  # (role, burst_id, data)
        self.burst = 0
        self.open = False

    def mark(self):
        if not self.open:
            self.open = True
            self.burst += 1
            asyncio.get_running_loop().call_soon(self._close)

    def _close(self):
        self.open = False


class FakeIce:
    def __init__(self, role, link, drop=None):
        self.role = role
        self.link = link
        self.drop = drop
        self.peer = None
        self.queue = asyncio.Queue()
        self.sent = []

    async def _send(self, data):
        data = bytes(data)
        self.link.mark()
        index = len(self.sent)
        self.sent.append(data)
        self.link.log.append((self.role, self.link.burst, data))
        if self.drop is not None and self.drop(index, data):
            return
        self.peer.queue.put_nowait(data)

    async def _recv(self):
        return await self.queue.get()


class Receiver:
    def __init__(self):
        self.items = []

    async def _handle_data(self, data):
        self.items.append(bytes(data))


def make_cert(size):
    if size is None:
        return RTCCertificate.generateCertificate()
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "large")])
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(
            x509.UnrecognizedExtension(x509.ObjectIdentifier("2.999.1"), bytes(size)),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return RTCCertificate(key=key, cert=cert)


def split_records(data):
    """Split a datagram into whole DTLS records, None if malformed/cut."""
    records = []
    pos = 0
    while pos < len(data):
        first = data[pos]
        if first & 0xE0 == 0x20:
            if first & 0x04:
                header = 5 if first & 0x08 else 4
                if pos + header > len(data):
                    return None
                end = pos + header + int.from_bytes(
                    data[pos + header - 2 : pos + header], "big"
                )
            else:
                end = len(data)
        else:
            if pos + 13 > len(data):
                return None
            end = pos + 13 + int.from_bytes(data[pos + 11 : pos + 13], "big")
        if end > len(data):
            return None
        records.append(data[pos:end])
        pos = end
    return records


def assert_rules(entries):
    for _role, _burst, data in entries:
        assert 0 < len(data) <= MAX_DATAGRAM, len(data)
        records = split_records(data)
        assert records, "datagram does not consist of whole DTLS records"
    for prev, nxt in zip(entries, entries[1:]):
        if prev[0] == nxt[0] and prev[1] == nxt[1]:
            first = split_records(nxt[2])[0]
            assert len(prev[2]) + len(first) > MAX_DATAGRAM, (
                "records sent together were not packed into one datagram"
            )


class Setup:
    pass


async def connect(size1=None, size2=None, drop1=None, drop2=None, timeout=15):
    link = Link()
    ice1 = FakeIce("controlling", link, drop1)
    ice2 = FakeIce("controlled", link, drop2)
    ice1.peer, ice2.peer = ice2, ice1
    s1 = RTCDtlsTransport(ice1, [make_cert(size1)])
    s2 = RTCDtlsTransport(ice2, [make_cert(size2)])
    t0 = time.monotonic()
    await asyncio.wait_for(
        asyncio.gather(
            s1.start(s2.getLocalParameters()),
            s2.start(s1.getLocalParameters()),
        ),
        timeout=timeout,
    )
    ctx = Setup()
    ctx.elapsed = time.monotonic() - t0
    ctx.link, ctx.ice1, ctx.ice2, ctx.s1, ctx.s2 = link, ice1, ice2, s1, s2
    ctx.handshake_entries = list(link.log)
    return ctx


async def close(ctx):
    for s in (ctx.s1, ctx.s2):
        try:
            await s.stop()
        except Exception:
            pass


async def transport_stats(s):
    report = s.getStats()
    if asyncio.iscoroutine(report):
        report = await report
    for value in report.values():
        if hasattr(value, "packetsSent"):
            return value
    raise AssertionError("no transport stats")


def run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------
# handshake
# --------------------------------------------------------------------------
def test_small_certificates_handshake():
    async def go():
        ctx = await connect()
        assert ctx.s1.state == "connected"
        assert ctx.s2.state == "connected"
        assert ctx.elapsed < 0.9
        assert_rules(ctx.handshake_entries)
        await close(ctx)

    run(go())


@pytest.mark.parametrize("size", [500, 1500, 2000, 5000, 30000])
@pytest.mark.parametrize("config", ["server", "client", "both"])
def test_large_certificate_handshake(config, size):
    size1 = size if config in ("server", "both") else None
    size2 = size if config in ("client", "both") else None

    async def go():
        ctx = await connect(size1, size2)
        assert ctx.s1.state == "connected"
        assert ctx.s2.state == "connected"
        # no retransmission timer needed on a lossless link
        assert ctx.elapsed < 0.9
        assert_rules(ctx.handshake_entries)
        # both sides actually sent something
        assert ctx.ice1.sent and ctx.ice2.sent
        await close(ctx)

    run(go())


def test_records_are_coalesced_in_normal_handshake():
    async def go():
        ctx = await connect()
        counts = [len(split_records(d)) for _, _, d in ctx.handshake_entries]
        assert max(counts) >= 2
        await close(ctx)

    run(go())


def test_large_flight_needs_several_datagrams_each_bounded():
    async def go():
        ctx = await connect(6000, None)
        server_sizes = [len(d) for d in ctx.ice1.sent]
        assert sum(server_sizes) > 6000
        assert len(server_sizes) >= math.ceil(6000 / MAX_DATAGRAM)
        assert max(server_sizes) <= MAX_DATAGRAM
        await close(ctx)

    run(go())


def test_handshake_with_loss_server_first_datagram_dropped():
    async def go():
        ctx = await connect(
            4000, 2000, drop1=lambda i, d: i == 0, drop2=None, timeout=20
        )
        assert ctx.s1.state == "connected"
        assert ctx.s2.state == "connected"
        assert_rules(ctx.handshake_entries)
        await close(ctx)

    run(go())


def test_handshake_with_loss_client_first_datagram_dropped():
    async def go():
        ctx = await connect(
            3000, 3000, drop1=None, drop2=lambda i, d: i == 0, timeout=20
        )
        assert ctx.s1.state == "connected"
        assert ctx.s2.state == "connected"
        # includes retransmissions
        assert_rules(ctx.handshake_entries)
        await close(ctx)

    run(go())


def test_state_changes_sequence():
    async def go():
        link = Link()
        ice1 = FakeIce("controlling", link)
        ice2 = FakeIce("controlled", link)
        ice1.peer, ice2.peer = ice2, ice1
        s1 = RTCDtlsTransport(ice1, [make_cert(2500)])
        s2 = RTCDtlsTransport(ice2, [make_cert(None)])
        states = []
        s1.on("statechange", lambda: states.append(s1.state))
        await asyncio.wait_for(
            asyncio.gather(
                s1.start(s2.getLocalParameters()),
                s2.start(s1.getLocalParameters()),
            ),
            timeout=5,
        )
        assert states[-1] == "connected"
        assert "failed" not in states
        await s1.stop()
        await s2.stop()

    run(go())


def test_fingerprint_mismatch_still_fails_with_large_cert():
    async def go():
        link = Link()
        ice1 = FakeIce("controlling", link)
        ice2 = FakeIce("controlled", link)
        ice1.peer, ice2.peer = ice2, ice1
        s1 = RTCDtlsTransport(ice1, [make_cert(2500)])
        s2 = RTCDtlsTransport(ice2, [make_cert(2500)])
        bad = RTCDtlsParameters(
            fingerprints=[
                RTCDtlsFingerprint(
                    algorithm="sha-256", value=":".join(["00"] * 32)
                )
            ]
        )
        await asyncio.wait_for(
            asyncio.gather(
                s1.start(bad),
                s2.start(s1.getLocalParameters()),
            ),
            timeout=5,
        )
        assert s1.state == "failed"
        await s2.stop()

    run(go())


# --------------------------------------------------------------------------
# application data
# --------------------------------------------------------------------------
@pytest.mark.parametrize("cert_size", [None, 2500])
@pytest.mark.parametrize("size", [1, 100, 1000, 1190, 1200, 1201, 1300, 3000, 10000])
def test_application_message_is_single_whole_datagram(size, cert_size):
    async def go():
        ctx = await connect(cert_size, cert_size)
        payload = bytes((i * 7) % 256 for i in range(size))
        before = len(ctx.ice1.sent)
        await ctx.s1._send_data(payload)
        new = ctx.ice1.sent[before:]
        assert len(new) == 1
        datagram = new[0]
        assert len(datagram) > size
        records = split_records(datagram)
        assert records is not None and len(records) == 1
        await close(ctx)

    run(go())


def test_application_messages_delivered_both_directions():
    async def go():
        ctx = await connect(2500, 2500)
        r1, r2 = Receiver(), Receiver()
        ctx.s1._data_receiver = r1
        ctx.s2._data_receiver = r2
        msgs = [b"a", b"hello" * 20, bytes(range(256)) * 4, b"z" * 1300]
        for m in msgs:
            await ctx.s1._send_data(m)
        await ctx.s2._send_data(b"reply" * 50)
        await asyncio.sleep(0.2)
        assert r2.items == msgs
        assert r1.items == [b"reply" * 50]
        await close(ctx)

    run(go())


def test_several_messages_one_datagram_each():
    async def go():
        ctx = await connect(None, None)
        sizes = [10, 1500, 50, 2500, 1195]
        before = len(ctx.ice2.sent)
        for n in sizes:
            await ctx.s2._send_data(b"q" * n)
        new = ctx.ice2.sent[before:]
        assert len(new) == len(sizes)
        for datagram, n in zip(new, sizes):
            assert len(datagram) > n
            assert len(split_records(datagram)) == 1
        await close(ctx)

    run(go())


@pytest.mark.parametrize("size", [50, 1000, 1400])
def test_rtp_packet_is_one_datagram(size):
    async def go():
        ctx = await connect(2500, None)
        packet = RtpPacket(
            payload_type=96,
            sequence_number=1,
            timestamp=1000,
            ssrc=0x1234,
            payload=bytes(size),
        ).serialize()
        before = len(ctx.ice1.sent)
        await ctx.s1._send_rtp(packet)
        new = ctx.ice1.sent[before:]
        assert len(new) == 1
        assert 128 <= new[0][0] < 192
        assert len(new[0]) >= len(packet)
        await close(ctx)

    run(go())


def test_rtcp_packet_is_one_datagram():
    async def go():
        ctx = await connect(None, 2500)
        packet = RtcpRrPacket(ssrc=0x1234, reports=[]).serialize()
        before = len(ctx.ice2.sent)
        await ctx.s2._send_rtp(packet)
        new = ctx.ice2.sent[before:]
        assert len(new) == 1
        assert 128 <= new[0][0] < 192
        await close(ctx)

    run(go())


# --------------------------------------------------------------------------
# stop
# --------------------------------------------------------------------------
@pytest.mark.parametrize("cert_size", [None, 3000])
def test_stop_sends_single_datagram_and_closes_peer(cert_size):
    async def go():
        ctx = await connect(cert_size, cert_size)
        before = len(ctx.ice1.sent)
        await ctx.s1.stop()
        new = ctx.ice1.sent[before:]
        assert len(new) == 1
        records = split_records(new[0])
        assert records is not None and len(records) >= 1
        assert ctx.s1.state == "closed"
        for _ in range(40):
            if ctx.s2.state == "closed":
                break
            await asyncio.sleep(0.05)
        assert ctx.s2.state == "closed"
        await ctx.s2.stop()

    run(go())


# --------------------------------------------------------------------------
# statistics
# --------------------------------------------------------------------------
@pytest.mark.parametrize("sizes", [(None, None), (4000, None), (None, 4000), (3000, 3000)])
def test_stats_count_every_datagram(sizes):
    async def go():
        ctx = await connect(*sizes)
        await asyncio.sleep(0.2)
        for s, ice, peer in ((ctx.s1, ctx.ice1, ctx.ice2), (ctx.s2, ctx.ice2, ctx.ice1)):
            stats = await transport_stats(s)
            assert stats.packetsSent == len(ice.sent)
            assert stats.bytesSent == sum(len(d) for d in ice.sent)
            assert stats.packetsReceived == len(peer.sent)
            assert stats.bytesReceived == sum(len(d) for d in peer.sent)
        await close(ctx)

    run(go())


def test_stats_include_application_data_and_stop():
    async def go():
        ctx = await connect(2500, None)
        await ctx.s1._send_data(b"x" * 1500)
        await ctx.s1._send_data(b"y" * 20)
        await ctx.s1._send_rtp(
            RtpPacket(
                payload_type=96, sequence_number=1, timestamp=1, ssrc=5, payload=bytes(300)
            ).serialize()
        )
        stats = await transport_stats(ctx.s1)
        assert stats.packetsSent == len(ctx.ice1.sent)
        assert stats.bytesSent == sum(len(d) for d in ctx.ice1.sent)
        await ctx.s1.stop()
        stats = await transport_stats(ctx.s1)
        assert stats.packetsSent == len(ctx.ice1.sent)
        assert stats.bytesSent == sum(len(d) for d in ctx.ice1.sent)
        await ctx.s2.stop()

    run(go())


def test_stats_with_retransmissions_count_all_datagrams():
    async def go():
        ctx = await connect(
            3000, None, drop1=lambda i, d: i == 0, drop2=None, timeout=20
        )
        stats = await transport_stats(ctx.s1)
        assert stats.packetsSent == len(ctx.ice1.sent)
        assert stats.bytesSent == sum(len(d) for d in ctx.ice1.sent)
        await close(ctx)

    run(go())
