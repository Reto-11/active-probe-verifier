from sseclient import SSEClient


def test_s6_unknown_field_starting_with_0xef_byte_is_ignored():
    stream = '\uff01\ndata: a\n\n'.encode('utf-8')
    assert [e.data for e in SSEClient([stream]).events()] == ['a']
