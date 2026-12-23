import dns.exception
import dns.rdata
import pytest
from dns.rdtypes.IN.WKS import WKS


def test_s2_long_bitmap_of_zero_bytes():
    with pytest.raises(ValueError):
        WKS(dns.rdataclass.IN, dns.rdatatype.WKS, "10.0.0.1", 6, b"\x80" + b"\x00" * 8192)


def test_s3_leading_zeros():
    assert dns.rdata.from_text("IN", "WKS", "10.0.0.1 tcp 000080").bitmap == dns.rdata.from_text("IN", "WKS", "10.0.0.1 tcp 80").bitmap
