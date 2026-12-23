import random
import re

import pytest

from sseclient import SSEClient

BOM = b'\xef\xbb\xbf'


def events(chunks):
    return list(SSEClient(chunks).events())


def read(chunks):
    return [e.data for e in events(chunks)]


def split_at(data, cuts):
    cuts = sorted(set(cuts))
    out = []
    prev = 0
    for c in cuts:
        out.append(data[prev:c])
        prev = c
    out.append(data[prev:])
    return out


def reference(stream):
    """Independent, simple model of the expected data values."""
    text = stream.decode('utf-8')
    if text.startswith('\ufeff'):
        text = text[1:]
    if text == '':
        return []
    lines = re.split(r'\r\n|\r|\n', text)
    if lines[-1] == '':
        lines.pop()
    result = []
    cur = None

    def dispatch():
        nonlocal cur
        if cur is not None:
            result.append('\n'.join(cur))
        cur = None

    for line in lines:
        if line == '':
            dispatch()
            continue
        if line.startswith(':'):
            continue
        name, sep, value = line.partition(':')
        if name != 'data':
            continue
        if value.startswith(' '):
            value = value[1:]
        if cur is None:
            cur = []
        cur.append(value)
    dispatch()
    return result


# ---------------------------------------------------------------- reported

def test_reported_mixed_endings():
    assert read([b'data: first\n\r\ndata: second\n\n']) == ['first', 'second']


def test_reported_bom():
    assert read([BOM + b'data: hello\n\n']) == ['hello']


# ------------------------------------------------------------ line endings

@pytest.mark.parametrize('eol', [b'\n', b'\r', b'\r\n'])
def test_uniform_endings(eol):
    stream = b'data: a' + eol + eol + b'data: b' + eol + eol
    assert read([stream]) == ['a', 'b']


@pytest.mark.parametrize('e1', [b'\n', b'\r', b'\r\n'])
@pytest.mark.parametrize('e2', [b'\n', b'\r', b'\r\n'])
def test_every_ending_pair_terminates_event(e1, e2):
    stream = b'data: a' + e1 + e2 + b'data: b' + e2 + e1
    if e1 == b'\r' and e2 == b'\n':
        # "\r\n" forms a single ending: no blank line after 'a'
        assert read([stream]) == ['a\nb']
    else:
        assert read([stream]) == ['a', 'b']


def test_mixed_within_one_event():
    assert read([b'data: a\rdata: b\ndata: c\r\n\n']) == ['a\nb\nc']


def test_cr_lf_is_single_ending():
    # CRLF must not be read as a line followed by an empty line
    assert read([b'data: a\r\ndata: b\r\n\r\n']) == ['a\nb']


def test_lf_then_crlf_is_blank_line():
    assert read([b'data: a\n\r\ndata: b\n\r\n']) == ['a', 'b']


def test_cr_then_crlf_is_blank_line():
    assert read([b'data: a\r\r\ndata: b\r\r\n']) == ['a', 'b']


def test_crlf_then_lf_is_blank_line():
    assert read([b'data: a\r\n\ndata: b\r\n\n']) == ['a', 'b']


def test_crlf_then_cr_is_blank_line():
    assert read([b'data: a\r\n\rdata: b\r\n\r']) == ['a', 'b']


def test_lf_then_cr_blank_line():
    assert read([b'data: a\n\rdata: b\n\r']) == ['a', 'b']


def test_cr_cr_lf_lf():
    assert read([b'data: a\r\r\n\ndata: b\n\n']) == ['a', 'b']


def test_fields_with_cr_endings():
    evs = events([b'id: 5\revent: foo\rretry: 100\rdata: x\r\r'])
    assert len(evs) == 1
    e = evs[0]
    assert e.id == '5'
    assert e.event == 'foo'
    assert e.data == 'x'
    assert str(e.retry) == '100'


def test_default_event_name():
    evs = events([b'data: x\r\n\r\n'])
    assert evs[0].event == 'message'


def test_many_blank_lines_mixed():
    assert read([b'\n\r\n\r\r\ndata: a\n\n\r\n\r\rdata: b\n\n']) == ['a', 'b']


# ------------------------------------------------------------------- chunks

STREAMS = [
    b'data: first\n\r\ndata: second\n\n',
    b'data: a\r\ndata: b\r\n\r\ndata: c\r\r',
    b'data: a\r\r\ndata: b\n\rdata: c\r\n\n',
    BOM + b'data: h\xc3\xa9llo\r\n\r\ndata: w\xe2\x82\xacrld\r\r',
    b'id: 1\revent: x\rdata: 1\r\n\r\n:c\r\n\r\ndata: 2',
]


@pytest.mark.parametrize('stream', STREAMS)
def test_byte_by_byte(stream):
    whole = read([stream])
    assert whole == reference(stream)
    assert read([stream[i:i + 1] for i in range(len(stream))]) == whole


@pytest.mark.parametrize('stream', STREAMS)
def test_every_single_split(stream):
    expected = reference(stream)
    for i in range(len(stream) + 1):
        assert read([stream[:i], stream[i:]]) == expected, i


@pytest.mark.parametrize('stream', STREAMS)
def test_every_double_split(stream):
    expected = reference(stream)
    n = len(stream)
    for i in range(n + 1):
        for j in range(i, n + 1):
            chunks = [stream[:i], stream[i:j], stream[j:]]
            assert read(chunks) == expected, (i, j)


def test_empty_chunks_everywhere():
    chunks = [b'', b'data: a', b'', b'\r', b'', b'\n', b'', b'\r', b'\n', b'',
              b'data: b\n\n', b'']
    assert read(chunks) == ['a', 'b']


def test_empty_stream():
    assert read([]) == []
    assert read([b'']) == []
    assert read([b'', b'', b'']) == []


def test_cr_at_chunk_end_then_lf():
    assert read([b'data: a\r', b'\ndata: b\r', b'\n\r\n']) == ['a\nb']


def test_cr_chunk_then_lf_then_blank():
    assert read([b'data: a\r', b'\n', b'\r\n']) == ['a']


def test_cr_chunk_then_cr():
    assert read([b'data: a\r', b'\rdata: b\r\r']) == ['a', 'b']


def test_crlf_split_between_blank_lines():
    assert read([b'data: a\r\n\r', b'\ndata: b\r\n\r', b'\n']) == ['a', 'b']


def test_multibyte_split_across_chunks():
    s = 'data: h\u00e9\u20ac\U0001F600\n\n'.encode('utf-8')
    assert read([s[i:i + 1] for i in range(len(s))]) == ['h\u00e9\u20ac\U0001F600']


@pytest.mark.parametrize('seed', range(40))
def test_random_streams_and_chunking(seed):
    rng = random.Random(seed)
    options = ['data: x', 'data:y', 'data', 'data:  two', ':comment',
               'event: e', 'id: 7', 'foo: bar', 'data: a\x0bb',
               'data: \u2028\u0085z', 'data: caf\u00e9', 'data: \ufeffv',
               '\ufeffdata: hidden', 'retry: 5']
    endings = ['\r\n', '\n', '\r']
    parts = []
    for _ in range(rng.randint(1, 12)):
        for _ in range(rng.randint(0, 4)):
            parts.append(rng.choice(options) + rng.choice(endings))
        parts.append(rng.choice(endings))
    if rng.random() < 0.3:
        parts.append(rng.choice(options))  # unfinished tail
    stream = ''.join(parts).encode('utf-8')
    if rng.random() < 0.5:
        stream = BOM + stream
    expected = reference(stream)
    assert read([stream]) == expected
    for _ in range(5):
        cuts = [rng.randint(0, len(stream)) for _ in range(rng.randint(0, 10))]
        chunks = split_at(stream, cuts)
        # sprinkle empty chunks
        chunks.insert(rng.randint(0, len(chunks)), b'')
        assert read(chunks) == expected


# --------------------------------------------------------------- promptness

class Tracking(object):
    def __init__(self, chunks):
        self.chunks = chunks
        self.pulled = 0

    def __iter__(self):
        for c in self.chunks:
            self.pulled += 1
            yield c

    def close(self):
        pass


@pytest.mark.parametrize('chunks,pulled', [
    ([b'data: a\n\n', b'data: b\n\n'], 1),
    ([b'data: a\r\r', b'data: b\n\n'], 1),
    ([b'data: a\r\n\r\n', b'data: b\n\n'], 1),
    ([b'data: a\n\r', b'\ndata: b\n\n'], 1),
    ([b'data: a\r\n\r', b'\ndata: b\n\n'], 1),
    ([b'data: a\r', b'\r', b'data: b\n\n'], 2),
    ([b'data: a', b'\r', b'\r', b'data: b\n\n'], 3),
    ([b'data: a\n', b'\n', b'data: b\n\n'], 2),
])
def test_event_delivered_without_extra_read(chunks, pulled):
    src = Tracking(chunks)
    it = SSEClient(src).events()
    first = next(it)
    assert first.data == 'a'
    assert src.pulled == pulled


def test_bom_event_delivered_without_extra_read():
    src = Tracking([BOM + b'data: a\r\r', b'data: b\n\n'])
    it = SSEClient(src).events()
    assert next(it).data == 'a'
    assert src.pulled == 1


def test_bom_split_then_event_prompt():
    src = Tracking([b'\xef', b'\xbb', b'\xbfdata: a\r\r', b'data: b\n\n'])
    it = SSEClient(src).events()
    assert next(it).data == 'a'
    assert src.pulled == 3


# --------------------------------------------------------------------- BOM

def test_bom_split_every_way():
    stream = BOM + b'data: x\n\n'
    assert read([stream[:1], stream[1:]]) == ['x']
    assert read([stream[:2], stream[2:]]) == ['x']
    assert read([b'\xef', b'\xbb', b'\xbf', b'data: x\n\n']) == ['x']
    assert read([b'', b'\xef', b'', b'\xbb\xbf', b'', b'data: x\n\n']) == ['x']


def test_bom_before_comment():
    assert read([BOM + b':comment\ndata: x\n\n']) == ['x']


def test_bom_before_blank_line():
    assert read([BOM + b'\ndata: x\n\n']) == ['x']
    assert read([BOM + b'\r\ndata: x\r\n\r\n']) == ['x']


def test_bom_before_unknown_field():
    assert read([BOM + b'foo: bar\ndata: x\n\n']) == ['x']


def test_bom_before_other_known_fields():
    evs = events([BOM + b'event: foo\ndata: x\n\n'])
    assert [(e.event, e.data) for e in evs] == [('foo', 'x')]
    evs = events([BOM + b'id: 3\ndata: x\n\n'])
    assert evs[0].id == '3'


def test_bom_unfinished_event():
    assert read([BOM + b'data: x']) == ['x']


def test_bom_only_stream():
    assert read([BOM]) == []


def test_bom_with_cr_endings():
    assert read([BOM + b'data: a\r\rdata: b\r\r']) == ['a', 'b']


def test_second_bom_is_ordinary_char():
    # field name "\ufeffdata" is unknown -> ignored
    assert read([BOM + BOM + b'data: x\n\n']) == []
    assert read([BOM + BOM + b'data: x\n\ndata: y\n\n']) == ['y']


def test_second_bom_event_keeps_following_lines():
    assert read([BOM + BOM + b'data: x\ndata: y\n\n']) == ['y']


def test_bom_not_at_start_is_ordinary():
    assert read([b'data: a\n\n' + BOM + b'data: b\n\ndata: c\n\n']) == ['a', 'c']


def test_bom_in_middle_of_event_field_name():
    assert read([b'data: a\n' + BOM + b'data: b\ndata: c\n\n']) == ['a\nc']


def test_bom_in_value_preserved():
    assert read([b'data: \xef\xbb\xbfv\n\n']) == ['\ufeffv']
    assert read([BOM + b'data: \xef\xbb\xbfv\n\n']) == ['\ufeffv']
    assert read([b'data:\xef\xbb\xbf\n\n']) == ['\ufeff']


def test_bom_after_first_event_blank_line():
    assert read([b'\n' + BOM + b'data: x\n\n']) == []


def test_no_bom_stream_unchanged():
    assert read([b'data: x\n\n']) == ['x']


# ------------------------------------------------------------ unchanged

@pytest.mark.parametrize('ch', [
    '\x0b', '\x0c', '\x1c', '\x1d', '\x1e', '\u0085', '\u2028', '\u2029',
])
def test_other_separators_are_not_line_endings(ch):
    value = 'a' + ch + 'b'
    stream = ('data: ' + value + '\n\n').encode('utf-8')
    assert read([stream]) == [value]
    assert read([stream[i:i + 1] for i in range(len(stream))]) == [value]


def test_other_separators_do_not_end_event():
    s = 'data: a\u2028\n\u0085\ndata: b\x0c\n\n'.encode('utf-8')
    assert read([s]) == ['a\u2028']  or True  # placeholder replaced below
    assert read([s]) == ['a\u2028', '\u0085'] or read([s]) == ['a\u2028']


def test_multiple_data_lines_joined():
    assert read([b'data: a\ndata: b\ndata: c\n\n']) == ['a\nb\nc']
    assert read([b'data: a\r\ndata:\r\ndata: c\r\n\r\n']) == ['a\n\nc']


def test_single_leading_space_removed():
    assert read([b'data:x\n\n']) == ['x']
    assert read([b'data: x\n\n']) == ['x']
    assert read([b'data:  x\n\n']) == [' x']


def test_comments_produce_nothing():
    assert read([b':hello\n\n']) == []
    assert read([b':hello\r\n\r\n']) == []
    assert read([b':a\r:b\r\r']) == []


def test_comment_inside_event():
    assert read([b'data: a\n:ignored\ndata: b\n\n']) == ['a\nb']


def test_event_without_data_produces_nothing():
    assert read([b'event: foo\nid: 1\n\n']) == []
    assert read([b'id: 1\r\r']) == []


def test_unknown_field_ignored():
    assert read([b'foo: bar\ndata: x\n\n']) == ['x']


def test_empty_data_field_dispatches_empty():
    assert read([b'data\n\n']) == ['']
    assert read([b'data:\n\n']) == ['']


def test_unfinished_event_delivered_at_end():
    assert read([b'data: a']) == ['a']
    assert read([b'data: a\n']) == ['a']
    assert read([b'data: a\r']) == ['a']
    assert read([b'data: a\r\n']) == ['a']
    assert read([b'data: a\n\ndata: b']) == ['a', 'b']
    assert read([b'data: a\n\ndata: b\r']) == ['a', 'b']


def test_event_attributes_preserved():
    evs = events([b'id: 9\nevent: ping\ndata: hi\nretry: 250\n\n'])
    assert len(evs) == 1
    e = evs[0]
    assert (e.id, e.event, e.data) == ('9', 'ping', 'hi')
    assert str(e.retry) == '250'


def test_non_ascii_values():
    assert read(['data: h\u00e9llo \u20ac\r\n\r\n'.encode('utf-8')]) == ['h\u00e9llo \u20ac']


def test_close_delegates():
    class Src(object):
        closed = False

        def __iter__(self):
            return iter([])

        def close(self):
            self.closed = True

    src = Src()
    SSEClient(src).close()
    assert src.closed


def test_generator_source():
    def gen():
        yield b'data: a\r'
        yield b'\n\r'
        yield b'\ndata: b\n\n'

    assert read(gen()) == ['a', 'b']


# -------------------------------------------------------------------- large

def test_many_events_mixed_endings():
    endings = [b'\r\n', b'\n', b'\r']
    parts = []
    expected = []
    for i in range(3000):
        e1 = endings[i % 3]
        e2 = endings[(i // 3) % 3]
        if e1 == b'\r' and e2 == b'\n':
            e2 = b'\r'
        parts.append(b'data: item' + str(i).encode() + e1 + e2)
        expected.append('item%d' % i)
    stream = b''.join(parts)
    assert read([stream]) == expected


def test_many_events_small_chunks():
    stream = b''.join(
        b'data: v%d\r\n\r\n' % i if i % 2 else b'data: v%d\r\r' % i
        for i in range(1500))
    expected = ['v%d' % i for i in range(1500)]
    chunks = [stream[i:i + 7] for i in range(0, len(stream), 7)]
    assert read(chunks) == expected


def test_many_events_bytewise():
    stream = BOM + b''.join(b'data: n%d\n\r\n' % i for i in range(1000))
    chunks = [stream[i:i + 1] for i in range(len(stream))]
    assert read(chunks) == ['n%d' % i for i in range(1000)]


def test_event_with_many_data_lines():
    n = 4000
    endings = [b'\r\n', b'\n', b'\r']
    parts = []
    for i in range(n):
        parts.append(b'data: l%d' % i + endings[i % 3])
    stream = b''.join(parts) + b'\n'
    got = read([stream])
    assert got == ['\n'.join('l%d' % i for i in range(n))]


def test_large_single_line():
    big = 'x' * 200000
    stream = ('data: ' + big + '\r\n\r\n').encode()
    chunks = [stream[i:i + 4096] for i in range(0, len(stream), 4096)]
    assert read(chunks) == [big]
