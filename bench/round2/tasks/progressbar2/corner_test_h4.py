import io

import progressbar


def test_s3_hand_removed_plain_key_label_keeps_own_widget():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}')
    bar = progressbar.ProgressBar(
        widgets=['spam', 'body'], max_value=10, fd=io.StringIO()
    )
    multi['spam'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['spam', 'spam', 'body']
    del bar.widgets[0]
    assert bar.widgets == ['spam', 'body']
    multi.pop('spam')
    assert bar.widgets == ['spam', 'body']
