"""Code blocks opened after definition-list markers."""

from awslabs.aws_documentation_mcp_server.util import select_sections, truncate_large_tables


BLOCK = ['JSON', ':   :   ```', '        {}', '        ```', '']


def test_heading_after_definition_list_code_is_found():
    markdown = '\n'.join(['## A', ''] + BLOCK + ['## B', '', 'B body.'])
    assert select_sections(markdown, ['B']).markdown == '## B\n\nB body.'


def test_table_after_definition_list_code_is_truncated():
    rows = [f'| row{i} | val{i} |' for i in range(30)]
    markdown = '\n'.join(BLOCK + ['| Name | Value |', '|---|---|'] + rows)
    result = truncate_large_tables(markdown, max_rows=10, preview_rows=3)
    assert '| row2 | val2 |' in result
    assert '| row3 | val3 |' not in result
