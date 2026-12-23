# Rows passed as iterators come out empty or broken in `format_output`

The docs say any iterable can be used for the data, and I usually build my rows lazily. When the individual rows are iterators (a `map` object, a generator, and so on), their values go missing from the output.

```python
from cli_helpers.tabular_output import format_output

rows = (map(str, row) for row in [(1, 2), (3, 4)])
print("\n".join(format_output(rows, ["a", "b"], "csv")))
```

I expect this:

```
a,b
1,2
3,4
```

I get the header, but the values of the rows are gone. Other output formats are affected too. With `[["1", "2"], ["3", "4"]]` as the data, everything is fine.

What I expect in general: a row that is an iterator, of whatever kind, behaves exactly as if I had called `list()` on it at the moment it came out of `data`, before the next row was asked for. (I sometimes feed in the groups from `itertools.groupby`, which can't be read any more once the next group is requested.) This holds for every output format, for `format_output` and `TabularOutputFormatter.format_output` alike, and for each row on its own, since my data sometimes mixes iterator rows with ordinary tuples. The column types worked out for the data should also be the ones the equivalent lists would give.

It should make no difference whether I leave `column_types` out or pass it myself. In both cases preprocessors, including ones I pass in, must be able to go over a row more than once and see all its values each time. Column types that I pass are still used as given.

Rows that are not iterators work today and should stay as they are: my preprocessors receive the very same row objects I passed in (my named tuples, for instance), not copies or conversions. If `data` is a list, that list must not be modified by the call.
