import io

import progressbar


def test_popped_bar_is_labelled_once_when_added_again():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    bar = progressbar.ProgressBar(
        widgets=['body'], max_value=10, fd=io.StringIO()
    )
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']

    multi.pop('task')
    assert bar.widgets == ['body']

    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']
