import time

import pytest

import dns.exception
import dns.rdata
import dns.rdataclass
import dns.rdatatype
import dns.wire
from dns.rdtypes.IN.WKS import WKS

IN = dns.rdataclass.IN
WKS_T = dns.rdatatype.WKS


def from_text(text):
    return dns.rdata.from_text("IN", "WKS", text)


def make(bitmap, address="10.0.0.1", protocol=6):
    return WKS(IN, WKS_T, address, protocol, bitmap)


def from_wire(bitmap, address=b"\x0a\x00\x00\x01", protocol=6):
    wire = address + bytes([protocol]) + bitmap
    return dns.rdata.from_wire("IN", "WKS", wire, 0, len(wire))


# ---------- reported case: text ----------

def test_text_65536_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 udp 65536")


def test_text_65536_tcp_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 65536")


def test_text_65537_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 65537")


def test_text_65544_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 65544")


def test_text_100000_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 100000")


def test_text_huge_rejected_quickly_without_allocating():
    start = time.time()
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 udp 4000000000")
    assert time.time() - start < 5


def test_text_very_huge_rejected_quickly():
    start = time.time()
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 udp 99999999999999999999999")
    assert time.time() - start < 5


def test_text_huge_among_valid_services_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 25 80 70000 443")


def test_text_huge_first_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 4000000000 25")


def test_text_huge_last_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 tcp 25 4000000000")


def test_text_numeric_protocol_with_big_service_rejected():
    with pytest.raises(dns.exception.SyntaxError):
        from_text("10.0.0.1 6 65536")


# ---------- text: boundaries that remain valid ----------

def test_text_65535_valid():
    r = from_text("10.0.0.1 udp 65535")
    assert len(r.bitmap) == 8192
    assert r.bitmap == b"\x00" * 8191 + b"\x01"


def test_text_65528_valid():
    r = from_text("10.0.0.1 tcp 65528")
    assert len(r.bitmap) == 8192
    assert r.bitmap[-1] == 0x80


def test_text_65527_valid_shorter():
    r = from_text("10.0.0.1 tcp 65527")
    assert len(r.bitmap) == 8191


def test_text_65535_roundtrip_text():
    r = from_text("10.0.0.1 tcp 65535")
    assert r.to_text() == "10.0.0.1 6 65535"
    assert from_text(r.to_text()) == r


def test_text_max_and_small_combined():
    r = from_text("10.0.0.1 tcp 0 65535")
    assert len(r.bitmap) == 8192
    assert r.bitmap[0] == 0x80
    assert r.bitmap[-1] == 0x01


# ---------- unchanged behaviour ----------

def test_ordinary():
    assert from_text("10.0.0.1 tcp 0 1 8").bitmap == b"\xc0\x80"


def test_service_zero():
    assert from_text("10.0.0.1 tcp 0").bitmap == b"\x80"


def test_service_seven_and_eight():
    assert from_text("10.0.0.1 tcp 7").bitmap == b"\x01"
    assert from_text("10.0.0.1 tcp 8").bitmap == b"\x00\x80"


def test_typical_services_to_text():
    r = from_text("10.0.0.1 tcp 25 80")
    assert r.to_text() == "10.0.0.1 6 25 80"
    assert r.protocol == 6
    assert r.address == "10.0.0.1"


def test_named_services():
    r = from_text("10.0.0.1 tcp 80")
    assert r.bitmap == from_text("10.0.0.1 tcp 80").bitmap
    assert r.bitmap[10] == 0x80 >> 0 or len(r.bitmap) == 11


def test_udp_protocol_number():
    assert from_text("10.0.0.1 udp 53").protocol == 17


def test_empty_services():
    r = from_text("10.0.0.1 tcp")
    assert r.bitmap == b""


def test_duplicate_services_ok():
    assert from_text("10.0.0.1 tcp 1 1 1").bitmap == b"\x40"


def test_text_roundtrip_wire():
    r = from_text("10.0.0.1 tcp 25 80 65535")
    wire = r.to_wire()
    r2 = dns.rdata.from_wire("IN", "WKS", wire, 0, len(wire))
    assert r == r2


# ---------- constructor ----------

def test_constructor_8193_rejected():
    with pytest.raises(ValueError):
        make(b"\x00" * 8193)


def test_constructor_8193_nonzero_rejected():
    with pytest.raises(ValueError):
        make(b"\x01" * 8193)


def test_constructor_large_rejected():
    with pytest.raises(ValueError):
        make(b"\x01" * 100000)


def test_constructor_8192_valid():
    r = make(b"\x00" * 8191 + b"\x01")
    assert len(r.bitmap) == 8192


def test_constructor_8192_all_ones_valid():
    r = make(b"\xff" * 8192)
    assert len(r.bitmap) == 8192


def test_constructor_8191_valid():
    assert len(make(b"\x01" * 8191).bitmap) == 8191


def test_constructor_empty_valid():
    assert make(b"").bitmap == b""


def test_constructor_small_valid():
    r = make(b"\xc0\x80")
    assert r.bitmap == b"\xc0\x80"
    assert r.to_text() == "10.0.0.1 6 0 1 8"


def test_constructor_accepts_bytearray_8192():
    r = make(bytearray(8192))
    assert len(r.bitmap) == 8192


def test_constructor_rejects_bytearray_8193():
    with pytest.raises(ValueError):
        make(bytearray(8193))


def test_constructor_other_validation_still_applies():
    with pytest.raises(Exception):
        make(b"\x01", protocol=256)
    with pytest.raises(Exception):
        make(b"\x01", address="not-an-address")


# ---------- wire ----------

def test_wire_8193_rejected():
    with pytest.raises(dns.exception.DNSException):
        from_wire(b"\x01" * 8193)


def test_wire_8193_zeros_rejected():
    with pytest.raises(dns.exception.DNSException):
        from_wire(b"\x00" * 8193)


def test_wire_large_rejected():
    with pytest.raises(dns.exception.DNSException):
        from_wire(b"\x01" * 20000)


def test_wire_8192_valid():
    bm = b"\x00" * 8191 + b"\x01"
    r = from_wire(bm)
    assert r.bitmap == bm


def test_wire_8191_valid():
    r = from_wire(b"\x00" * 8190 + b"\x01")
    assert len(r.bitmap) == 8191


def test_wire_small_valid():
    r = from_wire(b"\xc0\x80")
    assert r.bitmap == b"\xc0\x80"
    assert r.protocol == 6
    assert r.address == "10.0.0.1"


def test_wire_empty_bitmap_valid():
    assert from_wire(b"").bitmap == b""


def test_wire_via_parser_rejected():
    wire = b"\x0a\x00\x00\x01\x06" + b"\x01" * 8193
    with pytest.raises(dns.exception.DNSException):
        with dns.wire.Parser(wire) as _:
            WKS.from_wire_parser(IN, WKS_T, dns.wire.Parser(wire))


def test_wire_roundtrip_max():
    r = make(b"\x00" * 8191 + b"\x01")
    wire = r.to_wire()
    r2 = dns.rdata.from_wire("IN", "WKS", wire, 0, len(wire))
    assert r2 == r
    assert len(r2.bitmap) == 8192
