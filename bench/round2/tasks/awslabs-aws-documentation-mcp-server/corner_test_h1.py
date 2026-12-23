from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s2_anchor_followed_by_text_does_not_close():
    md = '\n'.join(
        ['## A', '', '```', '```<a name="x"></a> # comment', '## Inner', '```', '', '## B', '', 'B body.']
    )
    assert select_sections(md, ['B']).markdown == '## B\n\nB body.'
