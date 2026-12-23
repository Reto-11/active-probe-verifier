import dns.exception
import dns.rdata
import pytest


def test_too_large_a_service():
    with pytest.raises(dns.exception.SyntaxError):
        dns.rdata.from_text("IN", "WKS", "10.0.0.1 udp 65536")


def test_ordinary():
    assert dns.rdata.from_text("IN", "WKS", "10.0.0.1 tcp 0 1 8").bitmap == b"\xc0\x80"
