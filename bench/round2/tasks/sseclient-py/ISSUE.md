# Events are merged or lost with mixed line endings or a leading BOM

I read event streams from several servers through `SSEClient(...).events()`. Some of them mix line endings, and one starts its output with a UTF-8 byte order mark. Both give me wrong events.

```python
from sseclient import SSEClient

[e.data for e in SSEClient([b'data: first\n\r\ndata: second\n\n']).events()]
# got:      ['first\nsecond']
# expected: ['first', 'second']

[e.data for e in SSEClient([b'\xef\xbb\xbfdata: hello\n\n']).events()]
# got:      []
# expected: ['hello']
```

What I expect:

- A line ends with CRLF, a lone LF or a lone CR. The three are equivalent and can be mixed freely within a stream, including within one event. A CR directly followed by an LF is always one line ending, never two. An empty line ends the current event, whichever endings are involved.
- How the bytes are divided into chunks never affects the resulting events. A chunk may stop anywhere, including inside a line ending or inside the byte order mark, and chunks may be empty.
- An event is delivered as soon as the bytes received so far complete its empty line, without reading another chunk first. A CR at the end of a chunk already ends its line; if the next byte turns out to be an LF, it belongs to that same line ending.
- One UTF-8 byte order mark at the very start of the stream is ignored, whatever the first line contains. Anywhere else, including a second one right after the first, U+FEFF is an ordinary character: it stays in values, and a field name that contains it is an unknown field, ignored as usual.

Everything else should stay as it is. In particular, no other character ends a line (vertical tab, form feed, U+0085, U+2028 and so on remain part of the value), several `data` lines are still joined with `\n`, comments and events without data still produce nothing, and an event still unfinished when the stream ends is still delivered.
