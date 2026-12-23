import pytest

from awslabs.aws_documentation_mcp_server.util import select_sections


def test_s1_opener_with_cpp_language_opens_block():
    md = '\n'.join(['## A', '', '- ```c++', '## inside', 'int x;', '```', '', '## B', '', 'B body.'])
    assert select_sections(md, ['B']).markdown == '## B\n\nB body.'
    with pytest.raises(ValueError):
        select_sections(md, ['inside'])
