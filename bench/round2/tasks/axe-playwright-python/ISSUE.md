# generate_report() crashes with TypeError when a violation is inside a shadow DOM

When a page has an accessibility violation on an element inside a shadow root, I can't get a readable report from the results. axe reports the location of such an element as a list of selectors nested inside the node's `target`, and `generate_report()` raises a `TypeError` on it.

```python
from axe_playwright_python.base import AxeResults

results = AxeResults({"violations": [{
    "id": "button-name",
    "impact": "critical",
    "description": "Ensure buttons have discernible text",
    "help": "Buttons must have discernible text",
    "helpUrl": "https://example.com/button-name",
    "tags": ["wcag2a"],
    "nodes": [{
        "target": [["#host", "button"]],
        "html": "<button></button>",
        "any": [{"message": "Element does not have inner text"}],
    }],
}]})
print(results.generate_report())  # TypeError
```

I expect the report to contain `Target: #host >>> button`.

In general, each entry of `target` is either a plain selector string or a list of one or more selector strings that leads from the outermost shadow host down to the element. A list entry should be shown as its selectors, in order and exactly as written, with ` >>> ` between neighbouring selectors, so a list holding a single selector is shown as just that selector. A string entry is shown as it is. One target can contain both kinds of entry in any order (for example, when frames are involved), and its entries are separated by `, ` in their original order, as they are today.

This should hold for every node of every violation, both in the full report and when I pass a violation ID. Reports for targets made only of strings should not change, and neither should anything else in the report, such as numbering, snippets and messages.

Only the readable report needs to change. Generating it must leave the results data untouched, and the violation count, the snapshot and the saved JSON file should stay as they are now, with the JSON keeping the nested lists.
