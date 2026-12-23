# Splitting a long code block with a language produces broken HTML and shows a stray `</code>`

When a fenced code block that names a language is too long for one rich message, the messages it is split into are malformed, and the reader sees a literal `</code>` that was never in my code.

```python
from telegramify_markdown.rich import richify, split_rich

msg = richify("```python\n" + "print(1)\n" * 20 + "```")
for part in split_rich(msg, byte_limit=120):
    print(part.html)
```

Every part starts with `<pre><code class="language-python">` but ends with only `</pre>`, and the last one ends with `&lt;/code&gt;</pre>`. The same happens with `telegramify_rich()` once a block goes over the default limit of 32768 bytes.

## Expected behaviour

However a code block is split, each part should be a complete code block of the same kind as the original:

- If the block has a language, every part opens with exactly the `<pre><code class="...">` that the unsplit block has and closes with `</code></pre>`. This holds for whatever language string the fence carries, including ones with punctuation or characters that get escaped in the attribute.
- Unescaping the code in the parts and joining it in order gives back exactly the code of the original block. Nothing is added, dropped or changed, even if the code itself contains HTML tags, entities or blank lines.
- Every part, including its tags, stays within the byte limit in force (UTF-8 bytes), whether that is the default or the `byte_limit` given to `split_rich()`.

This applies to both `telegramify_rich()` and `split_rich()` on the output of `richify()`, and to code blocks inside block quotes (nested ones too) as well as top-level ones. In a quote, each message must also keep its quote tags balanced.

Blocks without a language already split correctly into `<pre>...</pre>` parts and should continue to do so, with no `<code>` tag introduced. A message that fits the limit should still come back as one message with its HTML unchanged, and content around a split block should stay in place and in order.
