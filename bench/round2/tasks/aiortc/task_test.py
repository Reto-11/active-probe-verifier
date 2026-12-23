import asyncio
import datetime

from aiortc import RTCCertificate, RTCDtlsTransport
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec


class FakeIce:
    def __init__(self, role):
        self.role = role
        self.peer = None
        self.queue = asyncio.Queue()
        self.sent = []

    async def _send(self, data):
        self.sent.append(bytes(data))
        self.peer.queue.put_nowait(bytes(data))

    async def _recv(self):
        return await self.queue.get()


def large_certificate():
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
            x509.UnrecognizedExtension(x509.ObjectIdentifier('2.999.1'), bytes(2000)),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return RTCCertificate(key=key, cert=cert)


def ends_on_record_boundary(data):
    pos = 0
    while pos < len(data):
        first = data[pos]
        if first & 0xE0 != 0x20:
            header = 13
        elif first & 0x04:
            header = 5 if first & 0x08 else 4
        else:
            return True
        pos += header + int.from_bytes(data[pos + header - 2 : pos + header], 'big')
    return pos == len(data)


def test_large_certificate_handshake():
    async def run():
        ice1, ice2 = FakeIce('controlling'), FakeIce('controlled')
        ice1.peer, ice2.peer = ice2, ice1
        session1 = RTCDtlsTransport(ice1, [large_certificate()])
        session2 = RTCDtlsTransport(ice2, [large_certificate()])
        await asyncio.wait_for(
            asyncio.gather(
                session1.start(session2.getLocalParameters()),
                session2.start(session1.getLocalParameters()),
            ),
            timeout=5,
        )
        assert session1.state == 'connected'
        assert session2.state == 'connected'
        for datagram in ice1.sent + ice2.sent:
            assert ends_on_record_boundary(datagram)
        await session1.stop()
        await session2.stop()

    asyncio.run(run())
