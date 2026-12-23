from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s1_tab_indented_opening_line_opens_block():
    md = '\n'.join(['## A', '', '\t```', '## inside', '\t```', '', '## B', '', 'B body.'])
    assert select_sections(md, ['A']).markdown == '## A\n\n\t```\n## inside\n\t```'
