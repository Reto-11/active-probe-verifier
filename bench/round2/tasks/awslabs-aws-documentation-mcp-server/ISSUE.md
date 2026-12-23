# Sections and tables after a code sample in a list, definition or quote are mishandled

Converted AWS pages often have a code block that starts on the same line as a list, definition-list or blockquote marker. `select_sections` and `truncate_large_tables` then lose track of what is code: `#` lines in the sample are treated as sections, real headings further down are not found, and large tables further down are not truncated.

    md = '\n'.join(['## Setup', '', ':   ```', '    pip install x', '    ```', '', '## Cleanup', '', 'Bye.'])
    select_sections(md, ['Cleanup'])   # error: no matching section

I expect `## Cleanup` and its text. With `- ` in place of `:   `, a `## note` line in the sample must not be a section either.

**Where a code block starts.** A block opens on a line holding a run of three or more backticks or tildes, optionally followed by a language, with nothing before the run except indentation and any number and mix of container markers. The markers are `:`, `>`, `-`, `*`, `+`, and a number followed by `.` or `)`. Every marker except `>` needs a space or tab after it; otherwise the line is ordinary text. A run of backticks with another backtick later on the same line is inline code and opens nothing, with or without markers.

**Where it ends.** The block ends at the first line whose run uses the same character, is at least as long as the opening run, and sits inside the same number of `>` markers as the opening line. Apart from those `>` markers only indentation may come before the run, so a line with a list or definition marker does not end a block. After the run there may be only whitespace, or an anchor such as `<a name="x"></a>` directly after it and then whitespace, as published pages have. Any other line is still code.

How far the opening line, the code or the closing line is indented makes no difference.

**What that means for the results.** Both functions must agree on what is code. A `#` line in a block cannot be selected, is not offered as an available section and does not end the section around it. A table in a block is returned untouched, whatever its size. After the block ends, headings and large tables are handled as they are anywhere else on the page. Blocks without any marker follow the same rules, and the text of a page is never rewritten, apart from truncating large tables outside code.

I have no opinion on a quoted block whose quote stops before a closing line appears.
