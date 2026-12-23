import pytest

from awslabs.aws_documentation_mcp_server.util import (
    extract_content_from_html,
    select_sections,
    truncate_large_tables,
)


B_ONLY = '## B\n\nB body.'


def _page(block):
    return '\n'.join(['## A', ''] + block + ['', '## B', '', 'B body.'])


def _check_code(block):
    md = _page(block)
    assert select_sections(md, ['B']).markdown == B_ONLY
    assert select_sections(md, ['A']).markdown == '\n'.join(['## A', ''] + block).strip()
    assert select_sections(md, ['B', 'Inner']).missing == ['Inner']


def _rows(prefix, n=30):
    return ['| Name | Value |', '|---|---|'] + [
        f'| {prefix}row{i} | {prefix}val{i} |' for i in range(n)
    ]


def _truncate(md):
    return truncate_large_tables(md, max_rows=10, preview_rows=3)


# S1: opening runs after container markers


def test_s1_issue_example_definition_marker():
    md = '\n'.join(
        ['## Setup', '', ':   ```', '    pip install x', '    ```', '', '## Cleanup', '', 'Bye.']
    )
    assert select_sections(md, ['Cleanup']).markdown == '## Cleanup\n\nBye.'


def test_s1_issue_example_dash_marker_note_line():
    md = '\n'.join(
        ['## Setup', '', '- ```', '  ## note', '  ```', '', '## Cleanup', '', 'Bye.']
    )
    result = select_sections(md, ['Setup', 'note'])
    assert result.missing == ['note']
    assert result.markdown == '## Setup\n\n- ```\n  ## note\n  ```'
    assert select_sections(md, ['Cleanup']).markdown == '## Cleanup\n\nBye.'


@pytest.mark.parametrize('marker', [':   ', '* ', '+ ', '2) ', '-\t'])
def test_s1_marker_opens_block(marker):
    _check_code([marker + '```', '## Inner', '```'])


@pytest.mark.parametrize(
    'block',
    [
        ['1. - ```', '## Inner', '```'],
        ['+ :   ~~~', '## Inner', '~~~'],
    ],
)
def test_s1_mixed_markers_open_block(block):
    _check_code(block)


@pytest.mark.parametrize('opener', ['> ```', '>```'])
def test_s1_quote_marker_block_closes_then_later_block_works(opener):
    _check_code([opener, '> ## Quoted', '> ```', '', '```', '## Inner', '```'])


def test_s1_language_after_run_with_marker():
    _check_code(['- ```python', '## Inner', '```'])


# S2: closing lines


@pytest.mark.parametrize(
    'block',
    [
        ['- ```', '## Inner', '`````'],
        [':   ~~~~', '## Inner', '~~~~~~'],
        ['- ```', '## Inner', '          ```'],
        ['- ```', '## Inner', '```<a name="x"></a>  '],
        ['1. ```', '## Inner', '```  \t'],
        ['> > ```', '> > x', '> > ```', '', '```', '## Inner', '```'],
    ],
)
def test_s2_block_closes(block):
    _check_code(block)


# S3: lines that do not close


@pytest.mark.parametrize(
    'block',
    [
        ['````', '```', '## Inner', '````'],
        ['- ```', '~~~', '## Inner', '```'],
        ['```', '```python', '## Inner', '```'],
        ['- ```', '- ```', '## Inner', '```'],
        ['```', '> ```', '## Inner', '```'],
        ['```', '``` <a name="x"></a>', '## Inner', '```'],
    ],
)
def test_s3_line_is_still_code(block):
    _check_code(block)


# S4: lines that open nothing


@pytest.mark.parametrize(
    'line',
    ['```x``` text', '- ```x``` text', '```js `x`', '-```', '1.```', 'Run ```'],
)
def test_s4_line_opens_nothing(line):
    md = '\n'.join(
        ['## A', '', line, '', '## Inner', '', 'Inner body.', '', '```', '## Code', '```', '', '## B', '', 'B body.']
    )
    assert select_sections(md, ['Inner']).markdown == '## Inner\n\nInner body.\n\n```\n## Code\n```'
    result = select_sections(md, ['B', 'Code'])
    assert result.missing == ['Code']
    assert result.markdown == B_ONLY


# S5: both functions


def test_s5_table_in_marker_code_untouched():
    md = '\n'.join(['Intro', '', '1. ```'] + ['   ' + l for l in _rows('c')] + ['   ```', '', 'End.'])
    assert _truncate(md) == md


def test_s5_table_after_marker_code_truncated():
    code = ['- ```', '## Inner', '| a | b |', '```<a name="t"></a>']
    md = '\n'.join(code + [''] + _rows('') + ['', 'End.'])
    result = _truncate(md)
    assert result.startswith('\n'.join(code) + '\n')
    assert '| row2 | val2 |' in result
    assert '| row3 | val3 |' not in result
    assert '| row29 | val29 |' not in result
    assert 'End.' in result


def test_s5_unmarked_code_with_inner_run_and_text_keeps_table():
    code = ['```', '```js'] + _rows('c') + ['```']
    md = '\n'.join(code + [''] + _rows(''))
    result = _truncate(md)
    assert result.startswith('\n'.join(code) + '\n')
    assert '| crow29 | cval29 |' in result
    assert '| row2 | val2 |' in result
    assert '| row3 | val3 |' not in result


def test_s5_code_heading_not_offered():
    md = '\n'.join(['## Setup', '', '- ```', '## Inner', '```', '', '## Cleanup', '', 'Bye.'])
    with pytest.raises(ValueError) as excinfo:
        select_sections(md, ['Nothing'])
    message = str(excinfo.value)
    assert 'Inner' not in message
    assert 'Cleanup' in message
    assert 'Setup' in message


def test_s5_level_one_line_in_code_is_not_page_title():
    md = '\n'.join(['- ```', '# Fake', '```', '', '# Real Title', '', '## A', '', 'a.'])
    result = select_sections(md, ['Real Title'])
    assert result.whole_page is True
    assert result.markdown == md


def test_s5_page_converted_from_html():
    html = (
        '<html><body><main><h2>Before</h2><p>Before body.</p>'
        '<ul><li><pre>## Inner\nmore code\n</pre></li></ul>'
        '<h2>After</h2><p>After body.</p></main></body></html>'
    )
    md = extract_content_from_html(html)
    after = select_sections(md, ['After']).markdown
    assert after.startswith('## After')
    assert 'After body.' in after
    assert 'Inner' not in after
    assert select_sections(md, ['Before', 'Inner']).missing == ['Inner']


# S6: unmarked blocks and verbatim text


def test_s6_page_without_large_tables_verbatim():
    md = '\n'.join(
        [
            '# Title', '', '- ```', '| a | b |', '|---|---|', '| 1 | 2 |', '```', '',
            '> ```', '> ## q', '> ```', '', '| x | y |', '|---|---|', '| 3 | 4 |', '',
            ':   ~~~ sh', '    echo `hi`\t', '    ~~~', '  ',
        ]
    )
    assert _truncate(md) == md


def test_s6_block_at_page_start():
    md = '\n'.join(['- ```', '## Inner', '```', '', '## B', '', 'B body.'])
    result = select_sections(md, ['B', 'Inner'])
    assert result.markdown == B_ONLY
    assert result.missing == ['Inner']


def test_s6_block_at_page_end_verbatim():
    md = '\n'.join(['## A', '', 'a.', '', ':   ```', '## Inner', '```'])
    assert select_sections(md, ['A']).markdown == md


def test_s6_unmarked_indented_blocks():
    _check_code(['      ```', '## Inner', '```'])
    _check_code(['~~~', '## Inner', '   ~~~~'])
