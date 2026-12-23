import pytest

from sseclient import SSEClient

BOM = b'\xef\xbb\xbf'
CR, LF, CRLF = b'\r', b'\n', b'\r\n'

# Every way to end a line and then an empty line. CR + LF is left out because
# together they are a single line ending.
PAIRS = [
    (a, b) for a in (CR, LF, CRLF) for b in (CR, LF, CRLF) if (a, b) != (CR, LF)
]


def parse(chunks):
    return [(e.id, e.event, e.data) for e in SSEClient(chunks).events()]


def msg(data):
    return (None, 'message', data)


def chunkings(content):
    yield [content]
    for i in range(1, len(content)):
        yield [content[:i], content[i:]]
        yield [content[:i], b'', content[i:]]
    single = [content[i:i + 1] for i in range(len(content))]
    yield single
    spaced = [b'']
    for byte in single:
        spaced.extend([byte, b''])
    yield spaced


def check_all_chunkings(content, expected):
    for chunks in chunkings(content):
        assert parse(chunks) == expected, chunks


def two_events(a, b):
    content = (b'id: 1\nevent: greeting\ndata: one' + a + b
               + b'id: 2\ndata: two' + a + b)
    return content, [('1', 'greeting', 'one'), ('2', 'message', 'two')]


@pytest.mark.parametrize('a, b', PAIRS)
def test_s1_empty_line_with_any_endings(a, b):
    content, expected = two_events(a, b)
    assert parse([content]) == expected


def test_s1_endings_mixed_within_one_event():
    content = (b'id: 1\revent: greeting\r\ndata: a\ndata: b\rdata: c\r\n\r'
               b'data: d\n\r\n')
    assert parse([content]) == [('1', 'greeting', 'a\nb\nc'), msg('d')]


def test_s1_crlf_is_a_single_ending():
    assert parse([b'data: a\r\ndata: b\r\n\r\n']) == [msg('a\nb')]


@pytest.mark.parametrize('a, b', PAIRS)
def test_s2_chunking_does_not_matter(a, b):
    content, expected = two_events(a, b)
    check_all_chunkings(content, expected)


def test_s2_split_crlf_between_fields_is_one_ending():
    check_all_chunkings(b'data: a\r\ndata: b\r\n\r\n', [msg('a\nb')])


def test_s2_split_crlf_with_empty_chunks_between():
    chunks = [b'data: a\r', b'', b'', b'\n', b'', b'data: b\n\n']
    assert parse(chunks) == [msg('a\nb')]


def test_s2_lf_completing_a_delivered_empty_line_is_not_a_new_line():
    chunks = [b'data: a\r\n\r', b'\ndata: b\r', b'\ndata: c\r', b'\n\r', b'\n']
    assert parse(chunks) == [msg('a'), msg('b\nc')]


@pytest.mark.parametrize('a, b', PAIRS)
def test_s3_delivered_before_next_chunk_is_read(a, b):
    def source():
        yield b'data: first' + a + b
        raise AssertionError('another chunk was read before delivery')

    assert next(SSEClient(source()).events()).data == 'first'


def test_s3_delivered_when_empty_line_arrives_in_its_own_chunk():
    def source():
        yield b'data: first\r'
        yield b'\n'
        yield b'\r'
        raise AssertionError('another chunk was read before delivery')

    assert next(SSEClient(source()).events()).data == 'first'


@pytest.mark.parametrize('body, expected', [
    (b'data: x\n\n', [msg('x')]),
    (b'id: 7\r\ndata: x\r\n\r\n', [('7', 'message', 'x')]),
    (b'event: greeting\rdata: x\r\r', [('greeting')]),
    (b': comment\ndata: x\n\n', [msg('x')]),
    (b'\r\ndata: x\n\n', [msg('x')]),
], ids=['data', 'id', 'event', 'comment', 'empty-line'])
def test_s4_leading_bom_is_ignored(body, expected):
    if expected == ['greeting']:
        expected = [(None, 'greeting', 'x')]
    check_all_chunkings(BOM + body, expected)


def test_s5_only_one_leading_bom_is_ignored():
    check_all_chunkings(BOM + BOM + b'data: no\ndata: yes\n\n', [msg('yes')])


def test_s5_bom_after_first_line_is_not_ignored():
    check_all_chunkings(b'\n' + BOM + b'data: no\n\n', [])
    check_all_chunkings(b'data: a\n' + BOM + b'data: no\n\n', [msg('a')])


def test_s5_bom_at_start_of_later_event_is_not_ignored():
    content = b'data: a\n\n' + BOM + b'data: no\n\ndata: c\n\n'
    check_all_chunkings(content, [msg('a'), msg('c')])


def test_s5_bom_is_kept_in_values():
    content = (b'data: ' + BOM + b'a' + BOM + b'\n\n'
               + b'data:' + BOM + b'b\n\n')
    expected = [msg('\ufeffa\ufeff'), msg('\ufeffb')]
    check_all_chunkings(content, expected)
    check_all_chunkings(BOM + content, expected)


def test_s6_other_characters_do_not_end_lines():
    text = 'a\x0bb\x0cc\x1cd\x1de\x1ef\x85g\u2028h\u2029i'
    content = ('data: ' + text + '\n\n').encode('utf-8')
    check_all_chunkings(content, [msg(text)])


def test_s6_comments_and_events_without_data_produce_nothing():
    content = b'data: a\n\n: note\n\nevent: x\n\n\n\ndata: b\n\n'
    assert parse([content]) == [msg('a'), msg('b')]


def test_s6_data_lines_are_joined_with_newline():
    content = b'data: a\r\ndata:\r\ndata: b  \r\n\r\n'
    assert parse([content]) == [msg('a\n\nb  ')]


@pytest.mark.parametrize('end', [b'', CR, LF, CRLF],
                         ids=['none', 'cr', 'lf', 'crlf'])
def test_s6_unfinished_event_is_delivered_at_end(end):
    content = b'data: a\r\n\r\ndata: b' + end
    check_all_chunkings(content, [msg('a'), msg('b')])
