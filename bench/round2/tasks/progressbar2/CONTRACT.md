# Contract: progressbar2

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. As soon as a bar is no longer in the MultiBar, by any dict removal, clearing, replacement of its key or expiry through remove_finished, bar.widgets holds no label that the MultiBar inserted, at either end.
- S2. A bar added again after leaving gets exactly one label at each enabled end at its next labelled render, on every repetition, under the same or another key, and in the same or another MultiBar.
- S3. Leaving removes only the inserted labels: all other widgets stay in order, including ones added during membership and ones with the same text as the label, and nothing is removed if the bar was never labelled or the generated label was already taken out by hand.
- S4. Inserted labels are removed even if label_format, prepend_label or append_label changed after labelling, and a later re-add uses the current settings.
- S5. Bars that stay in the MultiBar keep their single label, including when a bar is assigned again to its own key or when another bar is removed or replaced.

Left open (no label may depend on these):
- O1. What happens to the labels of one bar that is stored under two keys at once, or added to a second MultiBar without leaving the first.
- O2. What happens when a bar is removed by one thread while another thread is in the middle of labelling or rendering it.
- O3. Whether other attributes the MultiBar set on the bar, such as label, fd, paused and print, are restored when it leaves.
- O4. Whether bar.widgets remains the same list object when the labels are taken out.
