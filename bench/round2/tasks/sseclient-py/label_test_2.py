import itertools

from sseclient import SSEClient

BOM = b'\xef\xbb\xbf'
ENDINGS = (b'\r', b'\n', b'\r\n')


def read(chunks):
    return [e.data for e in SSEClient(chunks).events()]


def full(chunks):
    return [(e.event, e.data, e.id, e.retry)
            for e in SSEClient(chunks).events()]


def logged(chunks, log):
    for c in chunks:
        log.append(c)
        yield c


def splits(stream, parts):
    n = len(stream)
    for cuts in itertools.combinations_with_replacement(range(n + 1), parts - 1):
        bounds = (0,) + tuple(cuts) + (n,)
        yield [stream[bounds[i]:bounds[i + 1]] for i in range(parts)]


STREAM_A = (BOM + b'data: a\r\ndata: b\r\rid: 1\revent: x\ndata: c\r\n\n'
            b':comment\r\ndata: d\n\r\ndata: \xef\xbb\xbfe\re\xe2\x80\xa8f\r\n\r')
EXPECTED_A = ['a\nb', 'c', 'd', '\ufeffe\ne\u2028f']

STREAM_B = (b'data: 1\r\n\r\n\r\ndata: 2\n\rdata: 3\r\r\nretry: 5\rdata: 4\n')
EXPECTED_B = ['1', '2', '3', '4']


def check_all_splits(stream, expected):
    whole = full([stream])
    assert [e[1] for e in whole] == expected
    for parts in (2, 3):
        for chunks in splits(stream, parts):
            assert full(chunks) == whole, chunks


def test_s1_crlf_is_one_ending():
    assert read([b'data: a\r\ndata: b\r\n\r\n']) == ['a\nb']


def test_s1_lf_then_cr_is_two_endings():
    assert read([b'data: a\n\rdata: b\n\n']) == ['a', 'b']


def test_s1_cr_then_crlf_is_two_endings():
    assert read([b'data: a\r\r\ndata: b\r\n']) == ['a', 'b']


def test_s1_lone_cr_stream():
    got = full([b'event: x\rdata: a\rdata: b\r\rdata: c\r\r'])
    assert [(e[0], e[1]) for e in got] == [('x', 'a\nb'), ('message', 'c')]


def test_s1_mixed_within_one_event():
    assert read([b'data: a\rdata: b\ndata: c\r\ndata: d\r\n\n']) == ['a\nb\nc\nd']


def test_s1_all_ending_pairs():
    for e1 in ENDINGS:
        for e2 in ENDINGS:
            if e1 == b'\r' and e2 == b'\n':
                continue
            stream = b'data: a' + e1 + e2 + b'data: b' + e1 + e2
            assert read([stream]) == ['a', 'b'], (e1, e2)


def test_s1_repeated_empty_lines():
    stream = b'\r\n\n\r\rdata: a\r\n\r\n\r\n\n\r\rdata: b\n\n\n'
    assert read([stream]) == ['a', 'b']




def test_s2_splits_stream_b():
    check_all_splits(STREAM_B, EXPECTED_B)




def test_s2_split_inside_crlf():
    chunks = [b'data: a\r', b'\ndata: b\r', b'\n\r', b'\ndata: c\n\n']
    assert read(chunks) == ['a\nb', 'c']


def test_s2_cr_lf_separated_by_empty_chunks():
    assert read([b'data: a\r', b'', b'', b'\n', b'data: b\r\n\r\n']) == ['a\nb']


def test_s2_iterator_source():
    chunks = [BOM[:1], BOM[1:], b'data: a\r', b'\n\r', b'\ndata: b\r', b'\r']
    assert read(iter(chunks)) == ['a', 'b']
    assert read(c for c in chunks) == ['a', 'b']


def test_s3_delivered_without_next_chunk():
    firsts = [b'data: a\n\n', b'data: a\r\r', b'data: a\r\n\r\n',
              b'data: a\n\r', b'data: a\r\n\r', b'data: a\r\r\n',
              BOM + b'data: a\r\r', b'data: a\n\r\n']
    for first in firsts:
        log = []
        it = SSEClient(logged([first, b'data: b\n\n'], log)).events()
        event = next(it)
        assert event.data == 'a', first
        assert len(log) == 1, first
        assert [e.data for e in it] == ['b'], first


def test_s3_empty_line_in_own_chunk():
    log = []
    it = SSEClient(logged([b'data: a\r', b'\r', b'\n', b'data: b\n\n'], log)).events()
    assert next(it).data == 'a'
    assert len(log) == 2
    assert [e.data for e in it] == ['b']


def test_s3_after_split_crlf():
    chunks = [b'data: a\r', b'\n', b'\r', b'\ndata: b\r\n\r\n']
    log = []
    it = SSEClient(logged(chunks, log)).events()
    assert next(it).data == 'a'
    assert len(log) == 3
    assert [e.data for e in it] == ['b']


def test_s4_bom_before_various_first_lines():
    cases = [
        (BOM + b':comment\ndata: a\n\n', ['a']),
        (BOM + b'\ndata: a\n\n', ['a']),
        (BOM + b'\r\ndata: a\r\n\r\n', ['a']),
        (BOM + b'\rdata: a\r\r', ['a']),
        (BOM + b'data:a\r\r', ['a']),
        (BOM + b'data: a', ['a']),
        (BOM + b'id: 7\rdata: a\r\r', ['a']),
        (BOM, []),
    ]
    for stream, expected in cases:
        assert read([stream]) == expected, stream


def test_s4_bom_split_across_chunks():
    rest = b'data: a\r\n\r\ndata: b\r\r'
    chunkings = [
        [b'\xef', b'\xbb\xbf' + rest],
        [b'\xef\xbb', b'\xbf' + rest],
        [b'\xef', b'\xbb', b'\xbf', rest],
        [b'\xef', b'', b'\xbb', b'', b'\xbf', b'', rest],
    ]
    for chunks in chunkings:
        assert read(chunks) == ['a', 'b'], chunks


def test_s4_bom_event_field():
    got = full([BOM + b'event: e\ndata: a\n\n'])
    assert [(e[0], e[1]) for e in got] == [('e', 'a')]


def test_s4_bom_with_empty_chunks():
    assert read([b'', BOM, b'']) == []
    assert read([b'', b'\xef', b'', b'\xbb\xbf', b'data: a\n\n']) == ['a']
    assert read([b'', b'', BOM + b'data: a\r\r']) == ['a']


def test_s4_short_first_chunks_not_lost():
    assert read([b'd', b'ata: a\n\n']) == ['a']
    assert read([BOM, b'd', b'ata: a\n\n']) == ['a']
    assert read([BOM + b'd', b'ata: a\n\n']) == ['a']
    assert read([b'data: a\r']) == ['a']


def test_s5_second_bom_makes_field_unknown():
    assert read([BOM + BOM + b'data: a\n\n']) == []
    assert read([BOM + BOM + b'data: a\r\n\r\ndata: b\r\n\r\n']) == ['b']


def test_s5_second_bom_split_across_chunks():
    chunks = [BOM, b'\xef', b'\xbb', b'\xbfdata: a\r\n\r\ndata: b\r\r']
    assert read(chunks) == ['b']
    assert read([b'\xef\xbb\xbf\xef', b'\xbb\xbfdata: a\n\n']) == []


def test_s5_bom_in_value_kept():
    assert read([b'data: \xef\xbb\xbfx\n\n']) == ['\ufeffx']
    assert read([b'data: \xef\xbb\xbf\r\r']) == ['\ufeff']
    assert read([BOM + b'data: \xef\xbb\xbf\r\r']) == ['\ufeff']


def test_s5_bom_at_later_line():
    assert read([BOM + b'data: a\n\xef\xbb\xbfdata: b\n\n']) == ['a']


def test_s5_bom_at_start_of_later_event():
    stream = b'data: a\n\n\xef\xbb\xbfdata: b\n\ndata: c\n\n'
    assert read([stream]) == ['a', 'c']
    assert read([b'data: a\n\n', BOM, b'data: b\n\ndata: c\n\n']) == ['a', 'c']


def test_s5_bom_after_leading_empty_line():
    assert read([b'\n\xef\xbb\xbfdata: a\n\n']) == []
    assert read([b'\r', BOM + b'data: a\r\r']) == []


def test_s5_bom_in_event_name():
    got = full([b'event: \xef\xbb\xbfx\rdata: a\r\r'])
    assert [(e[0], e[1]) for e in got] == [('\ufeffx', 'a')]


def test_s6_other_line_breaks_in_value():
    stream = (b'data: a\x0bb\x0cc\xc2\x85d\xe2\x80\xa8e\xe2\x80\xa9f'
              b'\x1cg\x1dh\x1ei\r\n\r\n')
    expected = ['a\x0bb\x0cc\x85d\u2028e\u2029f\x1cg\x1dh\x1ei']
    assert read([stream]) == expected
    assert read([stream[i:i + 1] for i in range(len(stream))]) == expected
    assert read([b'data: a\xc2\x85data: b\r\r']) == ['a\x85data: b']


def test_s6_other_line_breaks_in_field_name():
    stream = b'da\x0bta: x\r\rda\xe2\x80\xa8ta: y\n\ndata: z\n\n'
    assert read([stream]) == ['z']


def test_s6_data_lines_joined():
    assert read([b'data: a\rdata: b\r\ndata: c\ndata: d\r\r']) == ['a\nb\nc\nd']


def test_s6_comments_and_no_data_events():
    stream = (b':c1\r:c2\n\r:c3\r\n\r\nevent: x\rid: 3\r\r'
              b'retry: 10\n\ndata: y\r\r')
    assert read([stream]) == ['y']
    assert read([b':only\r\r:comments\r\n\r\n']) == []


def test_s6_unfinished_event_delivered():
    assert read([b'data: a\r\ndata: b']) == ['a\nb']
    assert read([b'data: a\rdata: b\r']) == ['a\nb']
    assert read([b'data: a\n\ndata: b\r\n']) == ['a', 'b']
    assert read([b'data: a\r', b'\n']) == ['a']


def test_s6_event_type_not_leaking():
    got = full([b'event: x\r\rdata: y\r\r'])
    assert [(e[0], e[1]) for e in got] == [('message', 'y')]
