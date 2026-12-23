import io

import progressbar


def test_s1_label_removed_when_equal_widget_inserted_in_front():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    bar = progressbar.ProgressBar(
        widgets=['body'], max_value=10, fd=io.StringIO()
    )
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']
    bar.widgets.insert(0, 'task:')
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']
