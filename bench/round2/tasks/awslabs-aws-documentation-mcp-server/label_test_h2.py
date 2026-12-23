from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s4_colon_without_space_opens_nothing():
    md = '\n'.join(['## A', '', ':```', '', '## Inner', '', 'Inner body.', '', '## B', '', 'B body.'])
    assert select_sections(md, ['Inner']).markdown == '## Inner\n\nInner body.'
