from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s2_tab_indented_closing_line_ends_block():
    md = '\n'.join(['## A', '', '- ```', '## Inner', '\t```', '', '## B', '', 'B body.'])
    assert select_sections(md, ['B']).markdown == '## B\n\nB body.'
