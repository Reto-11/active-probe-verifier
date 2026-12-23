"""Behavioural tests: code blocks opened after list, definition and quote markers.

Both select_sections and truncate_large_tables must agree on what is code.
"""

import pytest
from awslabs.aws_documentation_mcp_server.util import select_sections, truncate_large_tables


OPENERS = [
    '',
    '  ',
    '      ',
    '\t',
    '- ',
    '* ',
    '+ ',
    '1. ',
    '12) ',
    ':   ',
    ': ',
    '> ',
    '>',
    '>> ',
    '> > ',
    '- - ',
    ':   :   ',
    '> - ',
    '- > ',
    '  1. > : ',
    '-\t',
    '    - ',
]
RUNS = ['```', '~~~', '````']


def q_of(prefix):
    return prefix.count('>')


def body_prefix(prefix):
    return '> ' * q_of(prefix)


def closer(prefix, run='```', indent=''):
    return indent + '> ' * q_of(prefix) + run


def doc(prefix, code, run='```', info='', indent_close=''):
    return (
        ['## Setup', '', prefix + run + info]
        + [body_prefix(prefix) + c for c in code]
        + [closer(prefix, run, indent_close), '', '## Cleanup', '', 'Bye.']
    )


def sel(lines, titles):
    return select_sections('\n'.join(lines), titles)


def fails(lines, titles):
    with pytest.raises(Exception) as ei:
        select_sections('\n'.join(lines), titles)
    return str(ei.value)


def table(tag, n):
    return ['| Name | Value |', '|---|---|'] + [f'| {tag}{i} | v{i} |' for i in range(n)]


def trunc(lines):
    return truncate_large_tables('\n'.join(lines), max_rows=10, preview_rows=3)


# ---------------------------------------------------------------- select_sections


def test_issue_example():
    md = '\n'.join(['## Setup', '', ':   ```', '    pip install x', '    ```', '', '## Cleanup', '', 'Bye.'])
    result = select_sections(md, ['Cleanup'])
    assert result.markdown == '## Cleanup\n\nBye.'
    assert result.whole_page is False
    assert result.missing == []


def test_issue_example_with_dash_and_note_line():
    md = '\n'.join(['## Setup', '', '- ```', '## note', '    ```', '', '## Cleanup', '', 'Bye.'])
    assert select_sections(md, ['Cleanup']).markdown == '## Cleanup\n\nBye.'
    with pytest.raises(Exception):
        select_sections(md, ['note'])


def test_heading_after_block_found_for_all_openers():
    for prefix in OPENERS:
        for run in RUNS:
            d = doc(prefix, ['## note', '# c', 'x = 1'], run)
            assert sel(d, ['Cleanup']).markdown == '## Cleanup\n\nBye.', (prefix, run)


def test_code_heading_not_selectable_for_all_openers():
    for prefix in OPENERS:
        for run in RUNS:
            d = doc(prefix, ['## note', '### deeper'], run)
            for title in ('note', 'deeper'):
                with pytest.raises(Exception):
                    select_sections('\n'.join(d), [title])


def test_code_heading_not_offered_as_available():
    for prefix in OPENERS:
        d = doc(prefix, ['## note', '## other'])
        msg = fails(d, ['zzz'])
        assert '"Setup"' in msg and '"Cleanup"' in msg, prefix
        assert '"note"' not in msg and '"other"' not in msg, prefix


def test_code_heading_does_not_end_section():
    for prefix in OPENERS:
        d = doc(prefix, ['# c', '## note', '### deeper', 'text'])
        idx = d.index('## Cleanup')
        expected = '\n'.join(d[:idx]).strip()
        assert sel(d, ['Setup']).markdown == expected, prefix


def test_fake_heading_with_real_title_inside_code_is_ignored():
    for prefix in ['- ', ':   ', '1. ', '']:
        d = ['## A', '', prefix + '```', '## Cleanup', 'fake', '```', '', '## Cleanup', '', 'Bye.']
        assert sel(d, ['Cleanup']).markdown == '## Cleanup\n\nBye.', prefix


def test_fake_title_in_code_does_not_become_page_title():
    for prefix in ['- ', ':   ', '']:
        d = [prefix + '```', '# Fake', '```', '# Real', '', '## A', '', 'a text']
        result = sel(d, ['Real'])
        assert result.whole_page is True, prefix
        assert result.markdown == '\n'.join(d), prefix


def test_no_subsections_when_only_headings_are_in_code():
    for prefix in ['- ', ':   ', '> ', '']:
        d = ['# Title', '', prefix + '```', body_prefix(prefix) + '## note', closer(prefix), 'tail']
        msg = fails(d, ['x'])
        assert 'does not contain subsections' in msg, prefix


def test_missing_titles_reported_alongside_found_ones():
    d = doc('- ', ['## note'])
    result = sel(d, ['Cleanup', 'note'])
    assert result.markdown == '## Cleanup\n\nBye.'
    assert result.missing == ['note']


def test_multiple_sections_selected_around_block():
    d = doc(':   ', ['## note'])
    result = sel(d, ['Setup', 'Cleanup'])
    idx = d.index('## Cleanup')
    assert result.markdown == '\n'.join(d[:idx]).strip() + '\n\n## Cleanup\n\nBye.'


VALID_CLOSERS = [
    '```',
    '````',
    '`````',
    '   ```',
    '        ```',
    '\t```',
    '```   ',
    '```\t',
    '```<a name="x"></a>',
    '```<a name="anchor-1"></a>  ',
    '  ````<a name="x"></a>',
]


def test_valid_closers_end_block():
    for c in VALID_CLOSERS:
        d = ['## A', '', '- ```', 'code', c, '## B', '', 'B body']
        assert sel(d, ['B']).markdown == '## B\n\nB body', c


def test_valid_closers_end_block_without_marker():
    for c in VALID_CLOSERS:
        d = ['## A', '', '```py', 'code', c, '## B', '', 'B body']
        assert sel(d, ['B']).markdown == '## B\n\nB body', c


INVALID_CLOSERS = [
    '```python',
    '``` text',
    '```x',
    '``',
    '~~~',
    '~~~~',
    '- ```',
    '* ```',
    '+ ```',
    '1. ```',
    '2) ```',
    ': ```',
    '> ```',
    '> > ```',
    '```<a name="x"></a> tail',
    '```<a name="x"></a>x',
    'text ```',
]


def test_invalid_closers_stay_code():
    for c in INVALID_CLOSERS:
        d = ['## A', '', '- ```', 'code', c, '## inside', '```', '## B', '', 'B body']
        assert sel(d, ['B']).markdown == '## B\n\nB body', c
        with pytest.raises(Exception):
            select_sections('\n'.join(d), ['inside'])


def test_closer_shorter_than_opener_does_not_close():
    for prefix in ['', '- ', ':   ']:
        d = ['## A', '', prefix + '`````', '```', '## inside', '````', '## still', '`````', '## B', '', 'b']
        assert sel(d, ['B']).markdown == '## B\n\nb', prefix
        for t in ('inside', 'still'):
            with pytest.raises(Exception):
                select_sections('\n'.join(d), [t])


def test_longer_closer_closes_tilde_block():
    d = ['## A', '', '* ~~~', '## inside', '~~~~~~', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'
    with pytest.raises(Exception):
        select_sections('\n'.join(d), ['inside'])


def test_different_fence_character_does_not_close():
    d = ['## A', '', '- ~~~', '```', '## inside', '```', '~~~', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'
    d = ['## A', '', '- ```', '~~~', '## inside', '~~~', '```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'


def test_info_string_openers():
    cases = [
        ('- ```python', '```'),
        ('~~~ yaml', '~~~'),
        (': ```json', '```'),
        ('> ```sh', '> ```'),
        ('```c++', '```'),
        ('1. ~~~ a`b', '~~~'),
        ('- ~~~ a`b`', '~~~'),
    ]
    for opener, close in cases:
        d = ['## A', '', opener, '## inside', close, '## B', '', 'b']
        assert sel(d, ['B']).markdown == '## B\n\nb', opener
        with pytest.raises(Exception):
            select_sections('\n'.join(d), ['inside'])


def test_inline_backticks_open_nothing():
    lines = [
        '- ``` not code `x`',
        '``` a ``` b',
        ': ```x```',
        '> ```x``` y',
        '```x```',
        '1. ```a`',
        '- - ```a`b',
    ]
    for line in lines:
        d = ['## A', '', line, '', '## B', '', 'B body']
        assert sel(d, ['B']).markdown == '## B\n\nB body', line


def test_marker_without_space_is_ordinary_text():
    lines = ['-```', ':```', '1.```', '+```', '*```', '1```', 'x ```', '-- ```', '1.) ```', 'a> ```']
    for line in lines:
        d = ['## A', '', line, '## B', '', 'B body']
        assert sel(d, ['B']).markdown == '## B\n\nB body', line


def test_quote_marker_needs_no_space():
    d = ['## A', '', '>```', '> ## n', '>```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'
    d = ['## A', '', '>>```', '>> x', '>>```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'


def test_closing_needs_same_number_of_quote_markers():
    for opener, wrong, right in [
        ('> ```', ['> > ```', '```', '>> ```'], '> ```'),
        ('> > ```', ['> ```', '```', '>```'], '> > ```'),
        ('```', ['> ```', '> > ```'], '```'),
    ]:
        d = ['## A', '', opener, '> x'] + wrong + ['> y', right, '## B', '', 'b']
        assert sel(d, ['B']).markdown == '## B\n\nb', (opener, wrong)


def test_quote_closer_without_spaces_counts_markers():
    d = ['## A', '', '> > ```', '> > x', '>>```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'


def test_list_or_definition_marker_line_does_not_end_block():
    for opener in ['- ```', ':   ```', '1. ```']:
        for marked in ['- ```', ': ```', '* ```', '3. ```']:
            d = ['## A', '', opener, marked, '## inside', '```', '## B', '', 'b']
            assert sel(d, ['B']).markdown == '## B\n\nb', (opener, marked)


def test_unclosed_block_runs_to_end_of_page():
    for prefix in ['- ', ':   ', '']:
        d = ['## A', '', prefix + '```', '## B', '', 'B body']
        with pytest.raises(Exception):
            select_sections('\n'.join(d), ['B'])
        assert sel(d, ['A']).markdown == '\n'.join(d).strip()


def test_two_blocks_with_real_heading_between():
    d = [
        '## A', '', ': ```', '## x', '```', '## B', '', 'b',
        '- ~~~', '## y', '~~~', '## C', '', 'c',
    ]  # fmt: skip
    assert sel(d, ['B']).markdown == '## B\n\nb\n- ~~~\n## y\n~~~'
    assert sel(d, ['C']).markdown == '## C\n\nc'
    for t in ('x', 'y'):
        with pytest.raises(Exception):
            select_sections('\n'.join(d), [t])


def test_indentation_of_code_and_closer_is_irrelevant():
    for prefix in ['- ', ':   ', '']:
        for code_indent in ['', ' ', '    ', '        ', '\t']:
            for close_indent in ['', '  ', '      ', '\t']:
                d = ['## A', '', prefix + '```', code_indent + '## n', close_indent + closer(prefix), '## B', '', 'b']
                assert sel(d, ['B']).markdown == '## B\n\nb', (prefix, code_indent, close_indent)


def test_deeply_indented_opener():
    d = ['## A', '', '            - ```', '## n', '            ```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'


def test_blocks_without_marker_unchanged():
    d = ['## A', '', '```python', '# comment', '## note', '```', '## B', '', 'b']
    assert sel(d, ['B']).markdown == '## B\n\nb'
    with pytest.raises(Exception):
        select_sections('\n'.join(d), ['note'])
    assert sel(d, ['A']).markdown == '\n'.join(d[:6]).strip()


def test_plain_page_without_code_unchanged():
    d = ['# T', '', 'intro', '## A', '', 'a', '### A1', '', 'a1', '## B', '', 'b']
    assert sel(d, ['A']).markdown == '## A\n\na\n### A1\n\na1'
    assert sel(d, ['A1']).markdown == '### A1\n\na1'
    result = sel(d, ['T'])
    assert result.whole_page is True and result.markdown == '\n'.join(d)
    assert 'Available sections: "A", "B"' in fails(d, ['nope'])


def test_text_of_selected_section_is_not_rewritten():
    d = ['## A', '', '- ```', '  ## n', '    | a | b |', '```<a name="x"></a>', '', 'tail   text']
    assert sel(d, ['A']).markdown == '\n'.join(d).strip()


def test_large_block_select():
    code = []
    for i in range(3000):
        code += [f'## h{i}', '# x', '| a | b |', '```x', '- ```']
    d = doc('- ', code)
    assert sel(d, ['Cleanup']).markdown == '## Cleanup\n\nBye.'
    with pytest.raises(Exception):
        select_sections('\n'.join(d), ['h2999'])


def test_many_blocks_select():
    d = ['## Start', '']
    for i in range(300):
        d += [f': ```', f'## fake{i}', '```', f'## Real{i}', '', f'body{i}', '']
    result = sel(d, ['Real150', 'Real299'])
    assert result.markdown == '## Real150\n\nbody150\n\n## Real299\n\nbody299'
    with pytest.raises(Exception):
        select_sections('\n'.join(d), ['fake5'])


# ---------------------------------------------------------- truncate_large_tables


def test_reported_table_after_definition_code_truncated():
    d = ['JSON', ':   :   ```', '        {}', '        ```', ''] + table('r', 30)
    out = trunc(d)
    assert '| r2 | v2 |' in out
    assert '| r3 | v3 |' not in out
    assert '| r29 | v29 |' not in out
    assert 'Table truncated (showing 3 of 30 rows)' in out


def test_table_in_block_untouched_for_all_openers():
    for prefix in OPENERS:
        for run in RUNS:
            lines = [prefix + run] + [body_prefix(prefix) + t for t in table('c', 40)]
            lines += [closer(prefix, run), 'after']
            md = '\n'.join(lines)
            assert truncate_large_tables(md, max_rows=10, preview_rows=3) == md, (prefix, run)


def test_table_after_block_truncated_for_all_openers():
    for prefix in OPENERS:
        for run in RUNS:
            lines = [prefix + run] + [body_prefix(prefix) + t for t in table('c', 40)]
            lines += [closer(prefix, run), ''] + table('a', 30)
            out = trunc(lines)
            assert '| c39 | v39 |' in out, (prefix, run)
            assert '| a2 | v2 |' in out, (prefix, run)
            assert '| a3 | v3 |' not in out, (prefix, run)
            assert out.count('Table truncated') == 1, (prefix, run)


def test_table_before_block_still_truncated():
    d = table('b', 30) + ['', '- ```', 'x', '```'] + table('z', 5)
    out = trunc(d)
    assert '| b3 | v3 |' not in out and '| b2 | v2 |' in out
    assert '| z4 | v4 |' in out
    assert '- ```\nx\n```' in out


def test_tables_in_and_around_block_in_one_page():
    d = (
        table('b', 30) + ['', ': ```'] + table('c', 30) + ['```', ''] + table('a', 30)
        + ['', '> ```', '> | x | y |', '> ```', ''] + table('d', 12)
    )  # fmt: skip
    out = trunc(d)
    assert out.count('Table truncated') == 3
    assert '| c29 | v29 |' in out
    assert '| b3 | v3 |' not in out and '| a3 | v3 |' not in out and '| d3 | v3 |' not in out


def test_valid_closers_end_block_for_tables():
    for c in VALID_CLOSERS:
        d = ['- ```', 'x', c, ''] + table('a', 30)
        out = trunc(d)
        assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out, c


def test_invalid_closers_keep_table_in_code():
    for c in INVALID_CLOSERS:
        d = ['- ```', 'x', c] + table('c', 30) + ['```', ''] + table('a', 30)
        out = trunc(d)
        assert '| c29 | v29 |' in out, c
        assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out, c


def test_marker_without_space_does_not_open_block_for_tables():
    for line in ['-```', ':```', '1.```', '+```', '1```', 'x ```', '-- ```']:
        out = trunc([line, ''] + table('a', 30))
        assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out, line


def test_inline_backticks_do_not_open_block_for_tables():
    for line in ['- ``` a `x`', '``` a ``` b', ': ```x```', '> ```x``` y']:
        out = trunc([line, ''] + table('a', 30))
        assert '| a3 | v3 |' not in out, line


def test_quote_count_matters_for_table_truncation():
    d = ['> > ```', '> ```', '| h | h |', '|---|---|'] + [f'| c{i} | v |' for i in range(30)]
    d += ['> > ```', ''] + table('a', 30)
    out = trunc(d)
    assert '| c29 | v |' in out
    assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out


def test_unclosed_block_leaves_all_tables_alone():
    for prefix in ['- ', ':   ', '']:
        md = '\n'.join([prefix + '```', ''] + table('c', 50) + ['', 'text'] + table('d', 50))
        assert truncate_large_tables(md, max_rows=10, preview_rows=3) == md, prefix


def test_indentation_irrelevant_for_tables():
    for opener in ['    - ```', '\t```', '        ```']:
        for close in ['```', '       ```', '\t```']:
            d = [opener] + table('c', 30) + [close, ''] + table('a', 30)
            out = trunc(d)
            assert '| c29 | v29 |' in out, (opener, close)
            assert '| a3 | v3 |' not in out, (opener, close)


def test_boundary_row_counts_after_block():
    base = [': ```', 'x', '```', '']
    out10 = trunc(base + table('a', 10))
    assert 'Table truncated' not in out10 and '| a9 | v9 |' in out10
    out11 = trunc(base + table('a', 11))
    assert 'Table truncated (showing 3 of 11 rows)' in out11
    assert '| a3 | v3 |' not in out11


def test_url_hint_after_block():
    md = '\n'.join(['- ```', 'x', '```', ''] + table('a', 30))
    out = truncate_large_tables(md, url='https://example.com/p', max_rows=10, preview_rows=3)
    assert 'search_table(url="https://example.com/p"' in out


def test_text_outside_tables_preserved_exactly():
    lines = ['## A', '', '- ```', '## n', '```<a name="x"></a>', '', 'text   with  spaces', '', '## B']
    md = '\n'.join(lines)
    assert truncate_large_tables(md, max_rows=10, preview_rows=3) == md
    assert truncate_large_tables('') == ''


def test_blocks_without_marker_unchanged_for_tables():
    d = ['```', '', *table('c', 30), '```', ''] + table('a', 30)
    out = trunc(d)
    assert '| c29 | v29 |' in out
    assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out
    d = ['~~~sql'] + table('c', 30) + ['~~~'] 
    md = '\n'.join(d)
    assert truncate_large_tables(md, max_rows=10, preview_rows=3) == md


def test_large_block_tables_untouched_and_later_table_truncated():
    inner = []
    for i in range(2000):
        inner += table(f'k{i}_', 25)
    md = '\n'.join([': ```'] + inner + ['```', ''] + table('a', 30))
    out = truncate_large_tables(md, max_rows=10, preview_rows=3)
    assert '| k1999_24 | v24 |' in out
    assert '| a3 | v3 |' not in out and '| a2 | v2 |' in out
    assert out.count('Table truncated') == 1


# ------------------------------------------------------------------- agreement


def test_both_functions_agree_on_what_is_code():
    for prefix in OPENERS:
        for c in VALID_CLOSERS[:4] + ['```<a name="x"></a>']:
            if q_of(prefix):
                c = closer(prefix)
            d = (
                ['## A', '', prefix + '```']
                + [body_prefix(prefix) + '## note']
                + [body_prefix(prefix) + t for t in table('c', 25)]
                + [c, '', '## B', ''] + table('a', 25)
            )  # fmt: skip
            assert sel(d, ['B']).markdown.startswith('## B'), (prefix, c)
            with pytest.raises(Exception):
                select_sections('\n'.join(d), ['note'])
            out = trunc(d)
            assert '| c24 | v24 |' in out, (prefix, c)
            assert '| a3 | v3 |' not in out, (prefix, c)


def test_both_functions_agree_after_invalid_closer():
    for c in ['```python', '- ```', '> ```', '~~~', '```<a name="x"></a> tail']:
        d = ['## A', '', ': ```', c, '## n'] + table('c', 25) + ['```', '## B', ''] + table('a', 25)
        assert sel(d, ['B']).markdown.startswith('## B'), c
        with pytest.raises(Exception):
            select_sections('\n'.join(d), ['n'])
        out = trunc(d)
        assert '| c24 | v24 |' in out and '| a3 | v3 |' not in out, c
