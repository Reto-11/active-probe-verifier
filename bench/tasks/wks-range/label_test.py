import tracemalloc

import dns.exception
import dns.rdata
import dns.rdataclass
import dns.rdatatype
import pytest
from dns.rdtypes.IN.WKS import WKS


def text(services, proto="udp"):
    return dns.rdata.from_text("IN", "WKS", f"10.0.0.1 {proto} {services}")


@pytest.mark.parametrize("proto", ["udp", "tcp", "6", "17", "99"])
@pytest.mark.parametrize("services", ["65536", "65537", "65543", "65544", "70000", "99999", "100000", "25 65536", "65536 25", "4000000", "00065536"])
def test_s1_text(services, proto):
    with pytest.raises(dns.exception.SyntaxError):
        text(services, proto)


def test_s1_without_building_the_bitmap():
    tracemalloc.start()
    try:
        with pytest.raises(dns.exception.SyntaxError):
            text("400000000")
        assert tracemalloc.get_traced_memory()[1] < 5_000_000
    finally:
        tracemalloc.stop()


def new(bitmap):
    return WKS(dns.rdataclass.IN, dns.rdatatype.WKS, "10.0.0.1", 17, bitmap)


@pytest.mark.parametrize("n", [8193, 8194, 9000, 60000])
def test_s2_constructor_and_wire(n):
    with pytest.raises(ValueError):
        new(b"\x01" * n)
    wire = b"\x0a\x00\x00\x01\x11" + b"\x01" * n
    with pytest.raises(dns.exception.DNSException):
        dns.rdata.from_wire(dns.rdataclass.IN, dns.rdatatype.WKS, wire, 0, len(wire))


@pytest.mark.parametrize("service", [0, 1, 7, 8, 80, 1023, 1024, 32767, 65527, 65528, 65534, 65535])
def test_s3_valid_services(service):
    rd = text(str(service))
    assert len(rd.bitmap) == service // 8 + 1 and rd.bitmap[-1] == 0x80 >> (service % 8)
    assert rd.to_text() == f"10.0.0.1 17 {service}"
    wire = rd.to_wire()
    assert dns.rdata.from_wire(dns.rdataclass.IN, dns.rdatatype.WKS, wire, 0, len(wire)) == rd


def test_s3_valid_bitmaps():
    assert len(new(b"\x01" * 8192).bitmap) == 8192
    assert new(b"").bitmap == b""
    assert text("80 25 443").to_text() == "10.0.0.1 17 25 80 443"
