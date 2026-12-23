# Contract: axe-playwright-python

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A target entry that is a list of one or more selector strings is rendered as those selectors, verbatim and in order, joined by ' >>> '; a single-selector list is rendered as just that selector.
- S2. A target may mix string and list entries in any order; each entry is rendered by its own kind, and entries are joined by ', ' in their original order.
- S3. Targets made only of strings are rendered as before: the strings verbatim, joined by ', '.
- S4. The rendering applies to every node of every violation, in the full report and in a report filtered by violation ID, and the rest of the report (numbering, snippets, messages) is unchanged.
- S5. Generating a report does not modify the results data, and the violation count, snapshot and saved JSON are unchanged, with nested lists kept in the JSON.

Left open (no label may depend on these):
- O1. How a target entry nested more than one list deep should be rendered.
- O2. How an empty target or an empty list entry should be rendered.
- O3. Whether tuples or other non-list sequences are accepted as target entries.
- O4. Whether a selector that itself contains ' >>> ' or ', ' should be escaped or quoted to avoid ambiguity.
