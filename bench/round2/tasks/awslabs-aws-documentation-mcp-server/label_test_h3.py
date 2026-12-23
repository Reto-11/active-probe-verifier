from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s2_closing_line_with_hyphenated_anchor_ends_block():
    md = '\n'.join(
        ['## A', '', '- ```', '## inside', '```<a name="cli-configure-files"></a>', '', '## B', '', 'B body.']
    )
    assert select_sections(md, ['B']).markdown == '## B\n\nB body.'
