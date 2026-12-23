# Contract: telegramify-markdown

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Every part of a split code block that has a language opens with exactly the unsplit block's <pre><code class="..."> and closes with </code></pre>, whatever the language string.
- S2. Unescaping and joining the code of the parts in order gives exactly the original code, including code that contains HTML tags, entities or blank lines.
- S3. Every part, tags included, stays within the byte limit in force, either the default 32768 or the byte_limit given to split_rich().
- S4. The same holds through telegramify_rich() and through split_rich() on richify() output, and for code blocks inside block quotes, nested ones included, with quote tags balanced in each message.
- S5. Code blocks without a language still split into <pre>...</pre> parts with no <code> tag and with their text preserved.
- S6. A message that fits the limit comes back as one message with unchanged HTML, and content around a split block stays in place and in order.

Left open (no label may depend on these):
- O1. Where the cuts fall inside the code, for example whether they prefer line boundaries.
- O2. What happens when the byte limit is too small to hold the wrapper tags and at least one character of code.
- O3. How hand-written HTML that richify() does not produce is split, such as <pre><code> without a class or <pre> with attributes.
- O4. Whether oversized code blocks inside list items are split at all.
- O5. How oversized ```math blocks, which are rendered as formulas, are handled.
