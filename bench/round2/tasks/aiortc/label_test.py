import asyncio
import datetime
import functools

import pytest
from aiortc import RTCCertificate, RTCDtlsTransport
from aiortc.stats import RTCStatsReport
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

LIMIT = 1200

# (extra bytes in server certificate, extra bytes in client certificate)
SIZES = [
    (0, 0),
    (600, 600),
    (1000, 1000),
    (2000, 2000),
    (16000, 16000),
    (3000, 0),
    (0, 3000),
]

RTP_PACKET = bytes([0x80, 0, 0, 1]) + bytes(4) + bytes([0, 0, 4, 210])
RTCP_PACKET = bytes([0x80, 201, 0, 1, 0, 0, 4, 210])


class FakeIce:
    """In-memory ICE transport which logs what goes through it."""

    def __init__(self, role, drop=()):
        self.role = role
        self.drop = set(drop)
        self.peer = None
        self.queue = asyncio.Queue()
        self.sent = []
        # Datagrams sent, with None marking each reception.
        self.events = []
        self.timeouts = 0

    async def _send(self, data):
        data = bytes(data)
        index = len(self.sent)
        self.sent.append(data)
        self.events.append(data)
        if index not in self.drop:
            self.peer.queue.put_nowait(data)

    async def _recv(self):
        try:
            data = await self.queue.get()
        except asyncio.CancelledError:
            self.timeouts += 1
            raise
        self.events.append(None)
        return data

    def _get_stats(self, *args):
        return RTCStatsReport(), None


class Receiver:
    def __init__(self):
        self.messages = []

    async def _handle_data(self, data):
        self.messages.append(data)


@functools.lru_cache(maxsize=None)
def make_certificate(extra):
    if not extra:
        return RTCCertificate.generateCertificate()
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'large')])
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
            x509.UnrecognizedExtension(x509.ObjectIdentifier('2.999.1'), bytes(extra)),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return RTCCertificate(key=key, cert=cert)


def split_records(data):
    """Split a datagram into DTLS records, failing if it is not whole records."""
    assert data, 'empty datagram'
    records = []
    pos = 0
    while pos < len(data):
        first = data[pos]
        if first & 0xE0 == 0x20:
            # DTLS 1.3 encrypted record
            if first & 0x04:
                header = 5 if first & 0x08 else 4
            else:
                records.append(data[pos:])
                break
        else:
            assert 20 <= first <= 26, 'datagram does not start with a record'
            assert data[pos + 1 : pos + 2] == bytes([0xFE]), 'not a DTLS record'
            header = 13
        assert pos + header <= len(data), 'truncated record header'
        length = int.from_bytes(data[pos + header - 2 : pos + header], 'big')
        end = pos + header + length
        assert end <= len(data), 'truncated record'
        records.append(data[pos:end])
        pos = end
    return records


def largest_burst(events):
    """Return the largest group of datagrams sent without receiving anything."""
    bursts = [[]]
    for event in events:
        if event is None:
            bursts.append([])
        else:
            bursts[-1].append(event)
    return max(bursts, key=lambda burst: sum(len(x) for x in burst))


class Pair:
    def __init__(self, server_extra=0, client_extra=0, server_drop=(), client_drop=()):
        self.server_ice = FakeIce('controlling', server_drop)
        self.client_ice = FakeIce('controlled', client_drop)
        self.server_ice.peer = self.client_ice
        self.client_ice.peer = self.server_ice
        self.server = RTCDtlsTransport(
            self.server_ice, [make_certificate(server_extra)]
        )
        self.client = RTCDtlsTransport(
            self.client_ice, [make_certificate(client_extra)]
        )

    async def connect(self, timeout=3):
        await asyncio.wait_for(
            asyncio.gather(
                self.server.start(self.client.getLocalParameters()),
                self.client.start(self.server.getLocalParameters()),
            ),
            timeout=timeout,
        )
        assert self.server.state == 'connected'
        assert self.client.state == 'connected'

    async def stop(self):
        await self.server.stop()
        await self.client.stop()
        await asyncio.sleep(0.01)

    def side(self, name):
        if name == 'server':
            return self.server, self.server_ice, self.client
        return self.client, self.client_ice, self.server


def handshake(*args, timeout=3, **kwargs):
    """Perform a handshake and return the two ICE transports."""

    async def run():
        pair = Pair(*args, **kwargs)
        await pair.connect(timeout=timeout)
        # Snapshot before stopping, which cancels the pending reception.
        timeouts = pair.server_ice.timeouts + pair.client_ice.timeouts
        await asyncio.sleep(0.02)
        sent = [list(pair.server_ice.sent), list(pair.client_ice.sent)]
        events = [list(pair.server_ice.events), list(pair.client_ice.events)]
        await pair.stop()
        return sent, events, timeouts

    return asyncio.run(run())


@pytest.mark.parametrize('server_extra,client_extra', SIZES)
def test_s1_connects_without_retransmission(server_extra, client_extra):
    sent, _, timeouts = handshake(server_extra, client_extra)
    assert timeouts == 0
    assert sum(len(x) for x in sent[0]) > server_extra
    assert sum(len(x) for x in sent[1]) > client_extra


@pytest.mark.parametrize('server_extra,client_extra', SIZES)
def test_s2_handshake_datagram_size(server_extra, client_extra):
    sent, _, _ = handshake(server_extra, client_extra)
    for datagrams in sent:
        assert datagrams
        assert max(len(x) for x in datagrams) <= LIMIT


@pytest.mark.parametrize('server_extra,client_extra', SIZES)
def test_s3_handshake_whole_records(server_extra, client_extra):
    sent, _, _ = handshake(server_extra, client_extra)
    for datagrams in sent:
        assert datagrams
        for datagram in datagrams:
            split_records(datagram)


@pytest.mark.parametrize(
    'drops', [{'server_drop': (0, 1)}, {'client_drop': (1,)}], ids=['server', 'client']
)
def test_s2_s3_retransmitted_flight(drops):
    sent, _, _ = handshake(3000, 3000, timeout=8, **drops)
    for datagrams in sent:
        assert len(datagrams) > 2
        for datagram in datagrams:
            assert len(datagram) <= LIMIT
            split_records(datagram)


@pytest.mark.parametrize('server_extra,client_extra', SIZES)
def test_s4_records_share_datagrams(server_extra, client_extra):
    _, events, _ = handshake(server_extra, client_extra)
    for side_events in events:
        burst = largest_burst(side_events)
        assert burst
        for current, following in zip(burst, burst[1:]):
            assert len(current) + len(split_records(following)[0]) > LIMIT


@pytest.mark.parametrize('name', ['server', 'client'])
@pytest.mark.parametrize('size', [1, 1150, 1200, 1400])
def test_s5_application_message(name, size):
    async def run():
        pair = Pair()
        await pair.connect()
        await asyncio.sleep(0.02)
        sender, ice, remote = pair.side(name)
        receiver = Receiver()
        remote._register_data_receiver(receiver)
        before = len(ice.sent)
        messages = [bytes([i]) * size for i in range(3)]
        for message in messages:
            await sender._send_data(message)
        datagrams = ice.sent[before:]
        await asyncio.sleep(0.05)
        await pair.stop()
        assert len(datagrams) == 3
        for datagram in datagrams:
            assert len(datagram) > size
            assert len(split_records(datagram)) == 1
        assert receiver.messages == messages

    asyncio.run(run())


@pytest.mark.parametrize('size', [1600, 3000, 9000])
def test_s5_very_large_application_message_sent_whole(size):
    async def run():
        pair = Pair()
        await pair.connect()
        await asyncio.sleep(0.02)
        before = len(pair.client_ice.sent)
        await pair.client._send_data(bytes(size))
        datagrams = pair.client_ice.sent[before:]
        await pair.stop()
        assert len(datagrams) == 1
        assert len(datagrams[0]) > size
        assert len(split_records(datagrams[0])) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    'packet',
    [RTP_PACKET + bytes(100), RTP_PACKET + bytes(1250), RTCP_PACKET],
    ids=['rtp', 'large-rtp', 'rtcp'],
)
def test_s5_rtp_and_rtcp(packet):
    async def run():
        pair = Pair()
        await pair.connect()
        await asyncio.sleep(0.02)
        before = len(pair.server_ice.sent)
        await pair.server._send_rtp(packet)
        datagrams = pair.server_ice.sent[before:]
        await pair.stop()
        assert len(datagrams) == 1
        assert len(datagrams[0]) > len(packet)

    asyncio.run(run())


def test_s5_closing_notification():
    async def run():
        pair = Pair(3000, 3000)
        await pair.connect()
        await asyncio.sleep(0.02)
        before = len(pair.server_ice.sent)
        await pair.server.stop()
        await asyncio.sleep(0.05)
        datagrams = pair.server_ice.sent[before:]
        assert len(datagrams) == 1
        split_records(datagrams[0])
        assert pair.server.state == 'closed'
        assert pair.client.state == 'closed'
        await pair.client.stop()

    asyncio.run(run())


@pytest.mark.parametrize('extra', [0, 3000])
def test_s6_statistics(extra):
    def check(session, ice):
        stats = session._get_stats()[session._stats_id]
        assert stats.packetsSent == len(ice.sent)
        assert stats.bytesSent == sum(len(x) for x in ice.sent)

    async def run():
        pair = Pair(extra, extra)
        await pair.connect()
        await asyncio.sleep(0.02)
        check(pair.server, pair.server_ice)
        check(pair.client, pair.client_ice)

        await pair.server._send_data(bytes(100))
        await pair.server._send_data(bytes(1400))
        await pair.server._send_rtp(RTP_PACKET + bytes(100))
        await pair.client._send_data(bytes(3000))
        check(pair.server, pair.server_ice)
        check(pair.client, pair.client_ice)
        await pair.stop()

    asyncio.run(run())
