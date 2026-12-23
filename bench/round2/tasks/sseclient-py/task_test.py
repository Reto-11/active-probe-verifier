from sseclient import SSEClient


def read(chunks):
    return [event.data for event in SSEClient(chunks).events()]


def test_mixed_line_endings_separate_events():
    assert read([b'data: first\n\r\ndata: second\n\n']) == ['first', 'second']


def test_leading_bom_is_ignored():
    assert read([b'\xef\xbb\xbfdata: hello\n\n']) == ['hello']
