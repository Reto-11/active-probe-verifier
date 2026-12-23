import io

import progressbar


def test_s3_hand_removed_plain_key_label_keeps_own_widget():
    key = 'spam'
    multi = progressbar.MultiBar(
        fd=io.StringIO(),
        prepend_label=True,
        append_label=False,
        label_format='{label}',
    )
    bar = progressbar.ProgressBar(
        widgets=['body', key], max_value=10, fd=io.StringIO()
    )
    multi[key] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['spam', 'body', 'spam']
    del bar.widgets[0]
    multi.pop(key)
    assert bar.widgets == ['body', 'spam']
