# Contract: awslabs-aws-documentation-mcp-server

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. S1: A run of three or more backticks or tildes opens a code block when only indentation and any number and mix of the markers ':', '>', '-', '*', '+', 'N.' and 'N)' come before it, with an optional language after it.
- S2. S2: A block ends at the first run of the same character that is at least as long, inside the same number of '>' markers, at any indentation, followed only by whitespace or by a directly attached <a name> anchor and whitespace.
- S3. S3: Any other line in a block is code, including a shorter run, a run of the other character, a run followed by text, a run after a list or definition marker, and a run at a different '>' depth.
- S4. S4: A backtick run with another backtick later on its line opens nothing, with or without markers, and neither does a run after a non-'>' marker that has no space or tab behind it, or after other text.
- S5. S5: select_sections and truncate_large_tables agree on what is code, also for pages converted from HTML: '#' lines in code are not selectable, not offered and do not end a section, tables in code are untouched, and later headings and large tables are handled normally.
- S6. S6: Blocks without markers follow the same rules, and page text is returned verbatim apart from the truncation of large tables outside code.

Left open (no label may depend on these):
- O1. What happens when a blockquote stops before the closing line of a code block opened inside it.
- O2. How a block that is never closed before the end of the page is treated.
- O3. Whether container markers not named in the issue, such as lettered list markers or very long numbers, can precede an opening run.
- O4. Whether anything other than a single <a name> anchor, such as several anchors or other HTML, may follow a closing run.
