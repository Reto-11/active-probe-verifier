from sseclient import SSEClient


def test_s5_bom_after_comment_block_is_ordinary():
    stream = b': hello\n\n\xef\xbb\xbfdata: x\n\ndata: y\n\n'
    assert [e.data for e in SSEClient([stream]).events()] == ['y']
