import io

import progressbar


def test_s3_hand_removed_label_keeps_identical_user_widget():
    key = 'task'
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}')
    bar = progressbar.ProgressBar(
        widgets=[key, 'body'], max_value=10, fd=io.StringIO()
    )
    multi[key] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task', 'task', 'body']

    # take the generated label (inserted at the front) out by hand
    del bar.widgets[0]
    assert bar.widgets == ['task', 'body']

    multi.pop(key)
    assert bar.widgets == ['task', 'body']
