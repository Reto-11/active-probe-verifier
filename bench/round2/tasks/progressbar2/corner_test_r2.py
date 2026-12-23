import io

import progressbar


def test_s3_own_equal_widget_kept_after_label_removed_by_hand():
    key = 'task'
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}')
    bar = progressbar.ProgressBar(
        widgets=[key, 'body'], max_value=10, fd=io.StringIO()
    )
    multi[key] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task', 'task', 'body']

    # Take the generated label (inserted at the start) out by hand.
    del bar.widgets[0]
    assert bar.widgets == ['task', 'body']

    # The generated label is already gone, so leaving removes nothing.
    multi.pop(key)
    assert bar.widgets == ['task', 'body']
