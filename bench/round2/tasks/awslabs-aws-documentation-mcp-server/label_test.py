"""Code block tracking in select_sections and truncate_large_tables."""

import pytest
from awslabs.aws_documentation_mcp_server.util import (
    extract_content_from_html,
    select_sections,
    truncate_large_tables,
)


def table(name, rows=30):
    return ['| Name | Value |', '|---|---|'] + [f'| {name}{i} | v{i} |' for i in range(rows)]


def check(block):
    """The block belongs to section A, hides its content, and leaves what follows intact."""
    markdown = '\n'.join(['# Page', '', '## A', ''] + block + ['', '## B', '', 'B body.'])
    assert select_sections(markdown, ['B']).markdown == '## B\n\nB body.'
    section_a = '\n'.join(['## A', ''] + block).strip()
    assert select_sections(markdown, ['A']).markdown == section_a
    with pytest.raises(ValueError):
        select_sections(markdown, ['inside'])
    with pytest.raises(ValueError) as error:
        select_sections(markdown, ['Missing'])
    assert 'inside' not in str(error.value)

    after = table('after')
    result = truncate_large_tables(
        '\n'.join(block + [''] + after), max_rows=10, preview_rows=3
    )
    assert result.startswith('\n'.join(block + [''] + after[:5]) + '\n')
    assert '| after3 |' not in result
    assert result.count('Table truncated') == 1


@pytest.mark.parametrize(
    'opener, closer',
    [
        (':   ```', '    ```'),
        ('- ```', '  ```'),
        ('* ~~~', '  ~~~'),
        ('+ ```python', '  ```'),
        ('1. ```', '   ```'),
        ('12) ~~~', '    ~~~'),
        (':   :   ```json', '        ```'),
        (':   1. ```', '       ```'),
        ('  - :\t* ````text', '        ````'),
    ],
)
def test_s1_block_opens_after_list_and_definition_markers(opener, closer):
    check([opener, '  ## inside', 'x = 1', '## inside'] + table('code') + [closer])


@pytest.mark.parametrize(
    'block',
    [
        ['> ```', '> ## inside', '> ```'],
        ['>```', '> ## inside', '>```'],
        ['- > ```', '  > ## inside', '  > ```'],
        ['> - ~~~', '>   ## inside', '>   ~~~'],
    ],
)
def test_s1_block_opens_and_closes_in_a_quote(block):
    check(block)


@pytest.mark.parametrize(
    'opener, closer',
    [
        ('- ```', '  ```  \t'),
        ('- ```', '  `````'),
        ('- ```', '```\r'),
        ('```', '```<a name="b"></a>  '),
        (':   ~~~', '            ~~~'),
        ('      ```', '```'),
    ],
)
def test_s2_closing_line_forms(opener, closer):
    check([opener, '## inside'] + table('code') + [closer])


@pytest.mark.parametrize(
    'opener, line, closer',
    [
        ('- ```', '~~~', '  ```'),
        ('```', '```json', '```'),
        (':   ````', '    ```', '    ````'),
        ('- ```', '- ```', '  ```'),
        ('```', '1. ```', '```'),
        ('```', ':   ```', '```'),
        ('- ```', '> ```', '  ```'),
    ],
)
def test_s3_other_runs_are_code(opener, line, closer):
    check([opener, line, '## inside'] + table('code') + [closer])


@pytest.mark.parametrize('line', ['> > ```', '> - ```', '> ~~~'])
def test_s3_other_runs_in_a_quoted_block_are_code(line):
    check(['> ```', line, '> x', '> ```'])


@pytest.mark.parametrize('line', ['``` inline ```', '- ``` inline ```', '-```', 'text ```'])
def test_s4_lines_that_open_nothing(line):
    check([line])


@pytest.mark.parametrize(
    'before, after',
    [
        ('<dl><dt>JSON</dt><dd><dl><dd>', '</dd></dl></dd></dl>'),
        ('<ul><li>', '</li></ul>'),
        ('<blockquote>', '</blockquote>'),
    ],
)
def test_s5_converted_html(before, after):
    rows = ''.join(f'<tr><td>row{i}</td><td>v{i}</td></tr>' for i in range(30))
    markdown = extract_content_from_html(
        '<html><body><main><h1>Page</h1><h2>A</h2>'
        f'{before}<pre><code>## inside\nx = 1</code></pre>{after}'
        '<h2>B</h2><p>B body.</p>'
        f'<table><tr><th>Name</th><th>Value</th></tr>{rows}</table>'
        '</main></body></html>'
    )
    section_b = select_sections(markdown, ['B']).markdown
    assert section_b.startswith('## B')
    assert 'B body.' in section_b
    section_a = select_sections(markdown, ['A']).markdown
    assert 'x = 1' in section_a
    assert 'B body.' not in section_a
    with pytest.raises(ValueError):
        select_sections(markdown, ['inside'])
    result = truncate_large_tables(markdown, max_rows=10, preview_rows=3)
    assert 'row2 ' in result
    assert 'row3 ' not in result


@pytest.mark.parametrize('fence', ['```', '~~~'])
def test_s6_blocks_without_markers(fence):
    check([fence + 'python', '## inside'] + table('code') + [fence])


def test_s6_several_blocks_and_small_table_are_verbatim():
    markdown = '\n'.join(
        ['# Page', '', '## One', '', '- ```', '  ## inside', '  ```', '']
        + ['## Two', '', '- plain item', ': plain text', '> quote', '', '```', '## inside', '```']
        + ['', '## Three', '', ':   ~~~']
        + table('code')
        + ['    ~~~', '']
        + table('small', 4)
        + ['', '## Four', '', 'End.  ', '']
    )
    assert truncate_large_tables(markdown, max_rows=10, preview_rows=3) == markdown
    lines = markdown.split('\n')
    start, end = lines.index('## Two'), lines.index('## Three')
    expected = '\n'.join(lines[start:end]).strip()
    assert select_sections(markdown, ['Two']).markdown == expected
    assert select_sections(markdown, ['Four']).markdown == '## Four\n\nEnd.'
