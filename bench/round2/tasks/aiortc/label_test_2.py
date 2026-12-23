import asyncio
import datetime
import time

import pytest
from aiortc import RTCCertificate, RTCDtlsTransport
from aiortc.rtp import RtcpRrPacket, RtpPacket
from aiortc.stats import RTCStatsReport
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

LIMIT = 1200
RETRANSMIT_DELAY = 0.95
GROUP_GAP = 0.25
LARGE = {'extension_size': 2000}


class FakeIce:
    def __init__(self, role, drop_group=None):
        self.role = role
        self.peer = None
        self.queue = asyncio.Queue()
        self.sent = []
        self.recv_count = 0
        self.phase = 'handshake'
        self.drop_group = drop_group
        self.group = -1
        self._last_count = None
        self._last_time = None

    async def _send(self, data):
        data = bytes(data)
        now = time.monotonic()
        if (
            self._last_count != self.recv_count
            or self._last_time is None
            or now - self._last_time > GROUP_GAP
        ):
            self.group += 1
        self._last_count = self.recv_count
        self._last_time = now
        self.sent.append((data, self.group, self.phase))
        if self.phase == 'handshake' and self.drop_group == self.group:
            return
        self.peer.queue.put_nowait(data)

    async def _recv(self):
        data = await self.queue.get()
        self.recv_count += 1
        return data

    def _get_stats(self, transport_id):
        return RTCStatsReport(), None


def make_certificate(extension_size=0, names=0):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'large')])
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
    )
    if extension_size:
        builder = builder.add_extension(
            x509.UnrecognizedExtension(
                x509.ObjectIdentifier('2.999.1'), bytes(extension_size)
            ),
            critical=False,
        )
    if names:
        builder = builder.add_extension(
            x509.SubjectAlternativeName(
                [x509.DNSName('host%04d.example.com' % i) for i in range(names)]
            ),
            critical=False,
        )
    return RTCCertificate(key=key, cert=builder.sign(key, hashes.SHA256()))


def cert_from(spec):
    if spec is None:
        return RTCCertificate.generateCertificate()
    return make_certificate(**spec)


def split_records(data):
    n = len(data)
    if n == 0:
        return None
    records = []
    pos = 0
    while pos < n:
        first = data[pos]
        if 20 <= first <= 25:
            if pos + 13 > n or data[pos + 1] != 0xFE:
                return None
            end = pos + 13 + int.from_bytes(data[pos + 11 : pos + 13], 'big')
        elif 0x20 <= first <= 0x3F:
            if first & 0x10:
                return None
            header = 1 + (2 if first & 0x08 else 1)
            if first & 0x04:
                header += 2
                if pos + header > n:
                    return None
                length = int.from_bytes(data[pos + header - 2 : pos + header], 'big')
                end = pos + header + length
            else:
                if pos + header > n:
                    return None
                end = n
        else:
            return None
        if end > n:
            return None
        records.append(data[pos:end])
        pos = end
    return records


def tx_stats(session):
    report = session._get_stats()
    for stats in report.values():
        if getattr(stats, 'type', None) == 'transport':
            return (stats.packetsSent, stats.bytesSent)
    raise AssertionError('no transport stats')


def ice_totals(ice):
    return (len(ice.sent), sum(len(entry[0]) for entry in ice.sent))


def make_pair(server_cert, client_cert, server_drop=None, client_drop=None):
    ice_s = FakeIce('controlling', server_drop)
    ice_c = FakeIce('controlled', client_drop)
    ice_s.peer, ice_c.peer = ice_c, ice_s
    server = RTCDtlsTransport(ice_s, [server_cert])
    client = RTCDtlsTransport(ice_c, [client_cert])
    return server, client, ice_s, ice_c


SCENARIOS = {
    'none': (None, None, None, None),
    'server': (LARGE, None, None, None),
    'client': (None, LARGE, None, None),
    'both': (LARGE, LARGE, None, None),
    'huge': ({'extension_size': 6000}, {'extension_size': 6000, 'names': 50}, None, None),
    'names': ({'names': 150}, {'names': 150}, None, None),
    'lossy_server': (LARGE, LARGE, 0, None),
    'lossy_client': (LARGE, LARGE, None, 1),
}
DROPS = {'lossy_server': ('server', 0), 'lossy_client': ('client', 1)}
_CACHE = {}


async def _scenario(server_spec, client_spec, server_drop, client_drop):
    server, client, ice_s, ice_c = make_pair(
        cert_from(server_spec), cert_from(client_spec), server_drop, client_drop
    )
    lossy = server_drop is not None or client_drop is not None
    started = time.monotonic()
    completed = True
    try:
        await asyncio.wait_for(
            asyncio.gather(
                server.start(client.getLocalParameters()),
                client.start(server.getLocalParameters()),
            ),
            timeout=8.0 if lossy else 5.0,
        )
    except (asyncio.TimeoutError, TimeoutError):
        completed = False
    elapsed = time.monotonic() - started
    states = (server.state, client.state)
    await asyncio.sleep(0.05)
    ice_s.phase = ice_c.phase = 'post'
    stats_hs = {
        'server': (tx_stats(server), ice_totals(ice_s)),
        'client': (tx_stats(client), ice_totals(ice_c)),
    }
    await server.stop()
    await client.stop()
    await asyncio.sleep(0.05)
    stats_end = {
        'server': (tx_stats(server), ice_totals(ice_s)),
        'client': (tx_stats(client), ice_totals(ice_c)),
    }
    return {
        'completed': completed,
        'elapsed': elapsed,
        'states': states,
        'sent': {'server': list(ice_s.sent), 'client': list(ice_c.sent)},
        'stats_hs': stats_hs,
        'stats_end': stats_end,
    }


def run_scenario(name):
    if name not in _CACHE:
        _CACHE[name] = asyncio.run(_scenario(*SCENARIOS[name]))
    return _CACHE[name]


def handshake_datagrams(result):
    return [
        d
        for side in ('server', 'client')
        for d, g, p in result['sent'][side]
        if p == 'handshake'
    ]


def all_datagrams(result):
    return [d for side in ('server', 'client') for d, g, p in result['sent'][side]]


async def connected_pair(spec=LARGE):
    server, client, ice_s, ice_c = make_pair(make_certificate(**spec), make_certificate(**spec))
    await asyncio.wait_for(
        asyncio.gather(
            server.start(client.getLocalParameters()),
            client.start(server.getLocalParameters()),
        ),
        timeout=5,
    )
    assert server.state == 'connected'
    assert client.state == 'connected'
    await asyncio.sleep(0.05)
    ice_s.phase = ice_c.phase = 'post'
    return server, client, ice_s, ice_c


async def close_pair(server, client):
    await server.stop()
    await client.stop()
    await asyncio.sleep(0.02)


async def capture(ice, coro):
    before = len(ice.sent)
    await coro
    return [entry[0] for entry in ice.sent[before:]]


def rtp_bytes(seq, size):
    return RtpPacket(
        payload_type=96,
        sequence_number=seq,
        timestamp=seq * 3000,
        ssrc=0x1234,
        payload=bytes(size),
    ).serialize()


class Collector:
    def __init__(self):
        self.data = []

    async def _handle_data(self, data):
        self.data.append(bytes(data))


ALL_HS = ['none', 'server', 'client', 'both', 'huge', 'lossy_server', 'lossy_client']


@pytest.mark.parametrize('scenario', ['none', 'server', 'client', 'both', 'huge', 'names'])
def test_s1_handshake_completes_without_retransmission(scenario):
    result = run_scenario(scenario)
    assert result['completed']
    assert result['states'] == ('connected', 'connected')
    assert result['elapsed'] < RETRANSMIT_DELAY


def test_s1_concurrent_and_repeated_handshakes():
    async def run():
        for _ in range(2):
            pairs = [
                make_pair(make_certificate(**LARGE), RTCCertificate.generateCertificate()),
                make_pair(RTCCertificate.generateCertificate(), make_certificate(**LARGE)),
            ]
            starts = []
            for server, client, _, _ in pairs:
                starts.append(server.start(client.getLocalParameters()))
                starts.append(client.start(server.getLocalParameters()))
            started = time.monotonic()
            await asyncio.wait_for(asyncio.gather(*starts), timeout=5)
            elapsed = time.monotonic() - started
            for server, client, _, _ in pairs:
                assert server.state == 'connected'
                assert client.state == 'connected'
            assert elapsed < RETRANSMIT_DELAY
            for server, client, _, _ in pairs:
                await close_pair(server, client)

    asyncio.run(run())


@pytest.mark.parametrize('scenario', ALL_HS)
def test_s2_handshake_datagrams_at_most_1200_bytes(scenario):
    result = run_scenario(scenario)
    assert handshake_datagrams(result)
    for datagram in all_datagrams(result):
        assert len(datagram) <= LIMIT
    if scenario in DROPS:
        side, drop = DROPS[scenario]
        groups = {g for d, g, p in result['sent'][side] if p == 'handshake'}
        assert max(groups) > drop


@pytest.mark.parametrize('scenario', ALL_HS)
def test_s3_datagrams_are_whole_records(scenario):
    result = run_scenario(scenario)
    datagrams = all_datagrams(result)
    assert datagrams
    for datagram in datagrams:
        records = split_records(datagram)
        assert records, datagram[:16].hex()
        assert b''.join(records) == datagram


@pytest.mark.parametrize('scenario', ALL_HS)
def test_s4_simultaneous_records_share_datagrams(scenario):
    result = run_scenario(scenario)
    for side in ('server', 'client'):
        hs = [(d, g) for d, g, p in result['sent'][side] if p == 'handshake']
        for (d1, g1), (d2, g2) in zip(hs, hs[1:]):
            if g1 != g2:
                continue
            records = split_records(d2)
            assert records
            assert len(d1) + len(records[0]) > LIMIT, (side, len(d1), len(records[0]))


@pytest.mark.parametrize('size', [1, 1300, 8000])
def test_s5_application_message_is_one_whole_datagram(size):
    async def run():
        server, client, ice_s, ice_c = await connected_pair()
        for transport, ice in ((server, ice_s), (client, ice_c)):
            new = await capture(ice, transport._send_data(b'm' * size))
            assert len(new) == 1
            records = split_records(new[0])
            assert records is not None and len(records) == 1
            assert len(new[0]) > size
        await close_pair(server, client)

    asyncio.run(run())


def test_s5_repeated_messages_each_one_datagram():
    async def run():
        server, client, ice_s, ice_c = await connected_pair()
        sizes = [10, 1500, 10, 2500, 10, 1199]
        before = len(ice_c.sent)
        for size in sizes:
            await client._send_data(b'r' * size)
        new = [entry[0] for entry in ice_c.sent[before:]]
        assert len(new) == len(sizes)
        for datagram, size in zip(new, sizes):
            records = split_records(datagram)
            assert records is not None and len(records) == 1
            assert len(datagram) > size
        await close_pair(server, client)

    asyncio.run(run())


def test_s5_application_messages_delivered():
    async def run():
        server, client, ice_s, ice_c = await connected_pair()
        at_server, at_client = Collector(), Collector()
        server._register_data_receiver(at_server)
        client._register_data_receiver(at_client)
        await server._send_data(b'x' * 1000)
        await server._send_data(b'y' * 1300)
        await client._send_data(b'z' * 1300)
        for _ in range(200):
            if len(at_client.data) >= 2 and len(at_server.data) >= 1:
                break
            await asyncio.sleep(0.01)
        assert at_client.data == [b'x' * 1000, b'y' * 1300]
        assert at_server.data == [b'z' * 1300]
        await close_pair(server, client)

    asyncio.run(run())




def test_s5_stop_sends_one_close_datagram():
    async def run():
        server, client, ice_s, ice_c = await connected_pair()
        new = await capture(ice_s, server.stop())
        assert len(new) == 1
        assert split_records(new[0])
        assert len(new[0]) <= LIMIT
        await client.stop()
        await asyncio.sleep(0.02)

    asyncio.run(run())


@pytest.mark.parametrize('scenario', ['both', 'huge', 'lossy_client'])
def test_s6_stats_count_every_handshake_datagram(scenario):
    result = run_scenario(scenario)
    for side in ('server', 'client'):
        stats, totals = result['stats_hs'][side]
        assert totals[0] >= 1
        assert stats == totals
        stats, totals = result['stats_end'][side]
        assert stats == totals


