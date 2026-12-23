import io

import progressbar


def test_s1_label_removed_after_widgets_list_rebound():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    bar = progressbar.ProgressBar(
        widgets=['body'], max_value=10, fd=io.StringIO()
    )
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']
    bar.widgets = bar.widgets + ['extra']
    multi.pop('task')
    assert bar.widgets == ['body', 'extra']
