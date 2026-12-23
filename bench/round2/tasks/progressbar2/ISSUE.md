# Re-adding a bar to a `MultiBar` labels it a second time

I move progress bars in and out of a `MultiBar`. Once a bar has been rendered there, its `widgets` contain the label the `MultiBar` put in. When the bar leaves, that label stays behind, and when I add the bar again it gets another one.

```python
import io
import progressbar

multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
bar = progressbar.ProgressBar(widgets=['body'], max_value=10, fd=io.StringIO())

multi['task'] = bar
bar.start()
multi.render()
print(bar.widgets)   # ['task:', 'body']

multi.pop('task')
print(bar.widgets)   # ['task:', 'body'], expected ['body']

multi['task'] = bar
multi.render()
print(bar.widgets)   # ['task:', 'task:', 'body'], expected ['task:', 'body']
```

## Expected behaviour

A generated label belongs to the bar's stay in the `MultiBar`. As soon as the bar is no longer in it, `bar.widgets` should no longer contain any label that the `MultiBar` inserted, at the start or at the end. This holds however the bar left: I removed it with any of the usual dict operations, everything was cleared, another bar took its key, or the `MultiBar` itself dropped it because it had been finished for longer than `remove_finished`. It also holds if I changed `label_format`, `prepend_label` or `append_label` after the bar was labelled.

Only the inserted labels may go. All other widgets stay, in their order, including ones I added while the bar was a member and ones whose text happens to equal the label. If a bar was never labelled, or I already took the generated label out of `bar.widgets` by hand, leaving must not remove anything.

A bar that is added again is treated like a new one: at its next labelled render it gets one label at each enabled end, using the current key and settings. That is true for every repetition, for a different key, and for a different `MultiBar` that it joins after leaving the first.

Bars that stay in the `MultiBar` keep their single label. Assigning a bar again to the key it already has does not count as leaving, and removing or replacing one bar must not affect the labels of the others.
