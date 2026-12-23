from sseclient import SSEClient


def test_s5_bom_after_two_leading_empty_lines_is_not_ignored():
    stream = b'\n\n\xef\xbb\xbfdata: no\n\ndata: yes\n\n'
    assert [e.data for e in SSEClient([stream]).events()] == ['yes']
